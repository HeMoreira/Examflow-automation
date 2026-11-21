"""Cliente do Google Forms/Drive. A lógica de seções e posição é independente da rede (FormsBase),
para ser testada com um Forms falso. A classe GoogleFormsClient só implementa chamadas HTTP."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from .errors import FormsAuthError, FormsRejected, FormsTransient
from .forms_build import has_grid_grading, strip_grid_grading
from .util import norm_text

SCOPES = ["https://www.googleapis.com/auth/forms.body", "https://www.googleapis.com/auth/drive"]
FORM_MIME = "application/vnd.google-apps.form"


def form_url(form_id: str) -> str:
    return f"https://docs.google.com/forms/d/{form_id}/edit"


@dataclass
class PublishResult:
    item_ids: list[str]
    warnings: list[str] = field(default_factory=list)
    already_there: bool = False


def _title(item: dict) -> str:
    return norm_text(item.get("title", ""))


def is_marker(item: dict, titles_norm: set[str]) -> bool:
    """Marcador de seção: pageBreakItem (seções 2+) ou textItem com o título de uma seção (seção 1)."""
    if "pageBreakItem" in item:
        return True
    return "textItem" in item and _title(item) in titles_norm


def find_marker(items: list[dict], title: str, titles_norm: set[str]) -> int | None:
    t = norm_text(title)
    for i, it in enumerate(items):
        if is_marker(it, titles_norm) and _title(it) == t:
            return i
    return None


def marker_insert_index(items: list[dict], sections: list[str], section_idx: int) -> int:
    """Onde criar o marcador da seção para manter a ordem do plano mesmo se as questões forem concluídas fora de ordem."""
    titles_norm = {norm_text(s) for s in sections}
    order = {norm_text(s): i for i, s in enumerate(sections)}
    for i, it in enumerate(items):
        if is_marker(it, titles_norm) and order.get(_title(it), -1) > section_idx:
            return i
    return len(items)


def question_insert_index(items: list[dict], marker_idx: int, titles_norm: set[str], prior_item_ids: set[str]) -> int:
    end = len(items)
    for j in range(marker_idx + 1, len(items)):
        if is_marker(items[j], titles_norm):
            end = j
            break
    pos = marker_idx
    for j in range(marker_idx + 1, end):
        if items[j].get("itemId") in prior_item_ids:
            pos = j
    return pos + 1


class FormsBase:
    """Operações de alto nível. Subclasses implementam _get, _batch, ensure_exam_form."""

    last_warnings: list[str]

    # ----- a implementar -----
    def _get(self, form_id: str) -> dict:  # pragma: no cover
        raise NotImplementedError

    def _batch(self, form_id: str, requests: list[dict]) -> dict:  # pragma: no cover
        raise NotImplementedError

    def ensure_exam_form(self, name: str, template_id: str | None, folder_id: str | None = None) -> str:  # pragma: no cover
        raise NotImplementedError

    # ----- lógica -----
    def publish(self, form_id: str, section_title: str, section_idx: int, sections: list[str],
                items: list[dict], prior_item_ids: list[str], own_item_ids: list[str] | None = None) -> PublishResult:
        form = self._get(form_id)
        cur = form.get("items", [])
        if own_item_ids and all(any(i.get("itemId") == x for i in cur) for x in own_item_ids):
            return PublishResult(list(own_item_ids), ["itens já existiam no formulário (nada foi duplicado)"], True)

        titles_norm = {norm_text(s) for s in sections}
        warnings: list[str] = []

        # garante a seção 1 (textItem) antes de qualquer outra, para nunca começar o formulário com quebra de página
        needed = [0] if section_idx == 0 else [0, section_idx]
        for sidx in needed:
            title = sections[sidx]
            if find_marker(cur, title, titles_norm) is None:
                at = marker_insert_index(cur, sections, sidx)
                marker = {"title": title, "textItem": {}} if sidx == 0 else {"title": title, "pageBreakItem": {}}
                self._batch(form_id, [{"createItem": {"item": marker, "location": {"index": at}}}])
                cur = self._get(form_id).get("items", [])

        m = find_marker(cur, section_title, titles_norm)
        assert m is not None
        idx = question_insert_index(cur, m, titles_norm, set(prior_item_ids))
        payload = items
        try:
            replies = self._send(form_id, payload, idx)
        except FormsRejected as e:
            # Só repetir sem grading quando a rejeição aponta explicitamente para grading de grade.
            # Outros erros da API não devem ser mascarados por uma segunda tentativa.
            message = str(e)
            grid_grading_error = has_grid_grading(items) and bool(
                re.search(r"grading|pontua(?:ção|r)|gabarito|correct.?answer", message, re.I)
            )
            if grid_grading_error:
                warnings.append(
                    "A Forms API recusou a pontuação da grade (%s). A questão foi criada SEM gabarito/pontos: "
                    "marque o gabarito manualmente (1 ponto por linha)." % message[:160])
                replies = self._send(form_id, strip_grid_grading(items), idx)
            else:
                raise
        ids = [r["createItem"]["itemId"] for r in replies.get("replies", []) if "createItem" in r]
        return PublishResult(ids, warnings)

    def _send(self, form_id: str, items: list[dict], idx: int) -> dict:
        reqs = [{"createItem": {"item": it, "location": {"index": idx + k}}} for k, it in enumerate(items)]
        return self._batch(form_id, reqs)


# ----------------------------------------------------------------------------------------------
# Cliente real
# ----------------------------------------------------------------------------------------------
def _q_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


class GoogleFormsClient(FormsBase):
    def __init__(self, cfg):
        self.cfg = cfg
        self._forms = None
        self._drive = None
        self.last_warnings = []

    # ---- autenticação ----
    def _credentials(self):
        try:
            from google.auth.exceptions import RefreshError
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
        except ImportError as e:  # pragma: no cover
            raise FormsAuthError("Instale as dependências do Google (pip install -r requirements.txt).") from e
        token = self.cfg.secrets_dir / "token.json"
        if not token.exists():
            raise FormsAuthError("Falta autorização do Google. Rode: python -m examflow auth-google")
        creds = Credentials.from_authorized_user_file(str(token), SCOPES)
        if not creds.valid:
            try:
                creds.refresh(Request())
                token.write_text(creds.to_json())
            except RefreshError as e:
                raise FormsAuthError(
                    "A autorização do Google expirou ou foi revogada. Rode: python -m examflow auth-google "
                    "(dica: publique o app OAuth como 'Em produção' para o token não expirar em 7 dias).") from e
        return creds

    def _services(self):
        if self._forms is None:
            from googleapiclient.discovery import build
            creds = self._credentials()
            self._forms = build("forms", "v1", credentials=creds, static_discovery=False,
                                discoveryServiceUrl="https://forms.googleapis.com/$discovery/rest?version=v1")
            self._drive = build("drive", "v3", credentials=creds, cache_discovery=False)
        return self._forms, self._drive

    @staticmethod
    def _convert(e: Exception):
        try:
            from googleapiclient.errors import HttpError
        except ImportError:  # pragma: no cover
            return e
        if isinstance(e, HttpError):
            status = getattr(e.resp, "status", 0)
            msg = ""
            try:
                msg = e.content.decode("utf-8", "ignore")
            except Exception:
                msg = str(e)
            m = re.search(r'"message":\s*"([^"]+)"', msg)
            short = m.group(1) if m else msg[:300]
            if status == 401 or (status == 403 and re.search(r"(insufficient|scope|auth|forbidden)", msg, re.I)
                                 and not re.search(r"(rate|quota)", msg, re.I)):
                return FormsAuthError(f"Google recusou o acesso ({status}): {short}")
            if status in (429, 500, 502, 503, 504) or (status == 403 and re.search(r"(rate|quota)", msg, re.I)):
                ra = 60.0
                try:
                    ra = float(e.resp.get("retry-after", 60))
                except Exception:
                    pass
                return FormsTransient(f"Google Forms/Drive indisponível ou limitado ({status}): {short}", max(ra, 30.0))
            return FormsRejected(f"HTTP {status}: {short}")
        return e

    def _exec(self, req):
        try:
            return req.execute()
        except Exception as e:  # noqa: BLE001
            conv = self._convert(e)
            if conv is e and isinstance(e, (TimeoutError, ConnectionError, OSError)):
                raise FormsTransient(f"falha de rede: {e}", 30.0) from e
            raise conv from e

    # ---- operações ----
    def _get(self, form_id: str) -> dict:
        forms, _ = self._services()
        return self._exec(forms.forms().get(formId=form_id))

    def _batch(self, form_id: str, requests: list[dict]) -> dict:
        forms, _ = self._services()
        body = {"requests": requests, "includeFormInResponse": False}
        return self._exec(forms.forms().batchUpdate(formId=form_id, body=body))

    def ensure_exam_form(self, name: str, template_id: str | None, folder_id: str | None = None) -> str:
        forms, drive = self._services()
        q = f"name = '{_q_escape(name)}' and mimeType = '{FORM_MIME}' and trashed = false"
        if folder_id:
            q += f" and '{_q_escape(folder_id)}' in parents"
        res = self._exec(drive.files().list(q=q, fields="files(id,name,modifiedTime)", orderBy="modifiedTime desc",
                                            pageSize=10, supportsAllDrives=True, includeItemsFromAllDrives=True))
        files = res.get("files", [])
        if files:
            if len(files) > 1:
                self.last_warnings.append(f"{len(files)} formulários com o nome '{name}'; usando o mais recente.")
            return files[0]["id"]
        if template_id:
            body: dict[str, Any] = {"name": name}
            if folder_id:
                body["parents"] = [folder_id]
            new = self._exec(drive.files().copy(fileId=template_id, body=body, supportsAllDrives=True, fields="id"))
            form_id = new["id"]
        else:
            created = self._exec(forms.forms().create(body={"info": {"title": name, "documentTitle": name}}))
            form_id = created["formId"]
            self.last_warnings.append("Sem template_id configurado: formulário criado do zero (sem suas configurações padrão).")
        self._ensure_quiz(form_id)
        return form_id

    def _ensure_quiz(self, form_id: str) -> None:
        form = self._get(form_id)
        if not form.get("settings", {}).get("quizSettings", {}).get("isQuiz"):
            self._batch(form_id, [{"updateSettings": {"settings": {"quizSettings": {"isQuiz": True}},
                                                      "updateMask": "quizSettings.isQuiz"}}])

    def check_access(self, template_id: str | None) -> list[str]:
        """Diagnóstico usado pelo comando doctor."""
        msgs = []
        forms, drive = self._services()
        if template_id:
            f = self._exec(drive.files().get(fileId=template_id, fields="id,name,mimeType", supportsAllDrives=True))
            msgs.append(f"template acessível: {f.get('name')} ({f.get('mimeType')})")
        else:
            msgs.append("template_id não configurado")
        return msgs
