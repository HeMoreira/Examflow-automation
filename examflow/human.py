"""Intervenção humana: incidentes persistentes, notificação, guia passo a passo e resolução.

Fluxo: um nó do grafo detecta um problema que não se resolve sozinho -> abre um incidente (SQLite + pasta
data/incidents/<id>/ com README, prompt e screenshot) -> o grafo pausa (interrupt do LangGraph) -> você resolve
pelo terminal (modo interativo) ou depois com `python -m examflow resolve <id> --action ...` -> a execução retoma
exatamente do ponto em que parou."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from .db import DB
from .util import fmt_ts, now, truncate

ACTIONS = {
    "retry": "tentar novamente a etapa (depois de você corrigir o problema)",
    "paste": "você mesmo obteve a resposta (cole em resposta.txt ou use --file): o sistema segue com ela",
    "reread": "reler a última resposta da conversa que ficou aberta no Chrome (depois de você ajustá-la lá, sem gastar cota)",
    "skip": "pular esta questão (fica registrada como SKIPPED)",
    "accept": "aceitar a versão atual como está e seguir",
    "abort": "interromper toda a execução",
}

KINDS: dict[str, dict] = {
    "LOGIN_REQUIRED": {
        "title": "Login necessário", "allowed": ["retry", "skip", "abort"],
        "help": ("A janela do Chrome do serviço está aberta, mas sem sessão ativa.\n"
                 "1. Vá até a janela do Chrome do perfil indicado e faça login na conta dedicada (inclua verificação em duas etapas, se houver).\n"
                 "2. Confirme que a tela do chat aparece normalmente.\n3. Resolva com a ação 'retry'."),
    },
    "CAPTCHA": {
        "title": "Verificação anti-robô", "allowed": ["retry", "skip", "abort"],
        "help": ("O serviço pediu uma verificação humana (captcha / 'confirme que é humano').\n"
                 "1. Resolva a verificação na janela do Chrome do serviço.\n2. Aguarde o chat carregar.\n3. Resolva com 'retry'.\n"
                 "Se isso se repetir muito, aumente os intervalos em config.yaml (browser.delays)."),
    },
    "SELECTOR_FAILED": {
        "title": "Não encontrei um elemento da página", "allowed": ["retry", "paste", "skip", "abort"],
        "help": ("A interface do site mudou ou a página não carregou. Opções:\n"
                 "- Veja o screenshot desta pasta. Se a página está normal, atualize os seletores em config.yaml (seção services) e use 'retry'.\n"
                 "- Para não parar: copie o prompt (prompt.txt), cole no chat manualmente, copie a resposta para resposta.txt e use 'paste'.\n"
                 "Dica: rode `python -m examflow doctor` para testar os seletores."),
    },
    "RESPONSE_TIMEOUT": {
        "title": "A resposta demorou demais", "allowed": ["retry", "paste", "skip", "abort"],
        "help": ("O chat não terminou de responder no tempo limite.\n"
                 "- Se a resposta já apareceu na janela, copie-a para resposta.txt e use 'paste'.\n"
                 "- Se o chat travou, recarregue a página e use 'retry' (o prompt será reenviado).\n"
                 "- Se o limite de uso do plano gratuito acabou, aguarde a janela renovar e use 'retry'."),
    },
    "JSON_UNPARSEABLE": {
        "title": "Resposta ilegível mesmo após reparos", "allowed": ["paste", "retry", "skip", "abort"],
        "help": ("O reparo local, a API do Gemini e os pedidos de reformatação não produziram um JSON utilizável.\n"
                 "- Abra resposta_bruta.txt, corrija o JSON à mão (ou peça a qualquer IA) e salve em resposta.txt; use 'paste'.\n"
                 "- Ou use 'retry' para pedir tudo de novo ao chat."),
    },
    "PLAN_MANUAL": {
        "title": "Plano: preciso de você (a conversa do Claude continua aberta)",
        "allowed": ["paste", "reread", "retry", "abort"],
        "help": ("A geração automática do plano não deu certo. Para poupar a cota do Claude NÃO abri uma conversa nova.\n"
                 "A conversa continua aberta na janela do Chrome do Claude. Faça assim:\n"
                 "1. Na janela do Claude, veja a resposta. Se estiver incompleta ou errada, peça ali mesmo "
                 "(ex.: \"continue de onde parou\" ou \"reenvie só o JSON completo, em um bloco de código\").\n"
                 "   Se não houver conversa, cole o prompt de prompt.txt (desta pasta) no Claude.\n"
                 "2. Quando o JSON completo estiver na tela, escolha:\n"
                 "   - 'paste': copie o JSON (botão Copiar) e cole aqui (área de transferência ou terminal); ou\n"
                 "   - 'reread': o sistema lê sozinho a última resposta da janela aberta.\n"
                 "'retry' abre uma conversa NOVA e gasta cota: use só em último caso."),
    },
    "PLAN_TRUNCATED": {
        "title": "Plano possivelmente incompleto", "allowed": ["paste", "reread", "accept", "retry", "skip", "abort"],
        "help": ("O plano chegou sem o marcador final \"fim_do_plano\": true (resposta cortada ou incompleta).\n"
                 "- Se o plano estiver completo mesmo assim, use 'accept'.\n"
                 "- Se você tem o JSON completo, salve-o em resposta.txt e use 'paste'.\n- Ou 'retry' para pedir de novo."),
    },
    "PLAN_INVALID": {
        "title": "Plano com estrutura inválida", "allowed": ["paste", "reread", "retry", "skip", "abort"],
        "help": ("O plano foi lido, mas tem problemas estruturais (veja a mensagem). Corrija o JSON em resposta.txt e use "
                 "'paste', ou use 'retry' para pedir novamente."),
    },
    "LOOP_EXCEEDED": {
        "title": "Questão não foi aprovada após várias revisões", "allowed": ["accept", "retry", "skip", "abort"],
        "help": ("O ciclo ChatGPT <-> revisor atingiu o limite (ou o revisor repetiu o mesmo feedback).\n"
                 "- Leia última_versao.txt e feedback.txt desta pasta.\n"
                 "- 'accept' publica a versão atual; 'retry' recomeça com o contador zerado; 'skip' descarta."),
    },
    "FORMS_AUTH": {
        "title": "Autorização do Google necessária", "allowed": ["retry", "skip", "abort"],
        "help": ("Rode no terminal: python -m examflow auth-google\nDepois resolva com 'retry'.\n"
                 "Normal no modo de teste do OAuth: o token expira a cada 7 dias. Basta autorizar de novo."),
    },
    "FORMS_ERROR": {
        "title": "O Google Forms recusou a questão", "allowed": ["retry", "skip", "abort"],
        "help": ("A API do Forms retornou um erro (veja a mensagem). Corrija a causa (permissão, template, limite) e use "
                 "'retry', ou use 'skip' para pular."),
    },
    "FORMS_FORMAT": {
        "title": "Questão aprovada, mas não consegui formatá-la para o Forms", "allowed": ["paste", "retry", "skip", "abort"],
        "help": ("A verificação do payload do Forms encontrou problemas que nem o ajuste local nem a API do Gemini resolveram.\n"
                 "- Corrija o JSON da questão (veja ultima_versao.txt) e salve em resposta.txt; use 'paste'.\n"
                 "- Ou 'skip' para publicar essa questão manualmente depois."),
    },
    "SERVICE_DOWN": {
        "title": "Falhas consecutivas em vários itens", "allowed": ["retry", "abort"],
        "help": ("Várias questões seguidas falharam no mesmo ponto. Verifique conexão, login e os seletores (`doctor`) antes de "
                 "continuar com 'retry'."),
    },
}


def kind_meta(kind: str) -> dict:
    """Título, ações permitidas e ajuda do tipo de incidente (padrão seguro para tipos desconhecidos)."""
    return KINDS.get(kind) or {"title": kind, "allowed": ["retry", "skip", "abort"], "help": ""}


def read_clipboard() -> str:
    """Lê a área de transferência (Wayland: wl-paste; X11: xclip/xsel). Vazio se indisponível."""
    for cmd in (["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]):
        if shutil.which(cmd[0]):
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=10, check=False)
                if r.returncode == 0 and r.stdout.strip():
                    return r.stdout.decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                continue
    return ""


def read_multiline(end: str = "FIM") -> str:
    print(f"Cole o conteúdo e, em uma linha nova, digite {end} e ENTER (ou Ctrl-D):")
    lines = []
    while True:
        try:
            ln = input()
        except EOFError:
            break
        if ln.strip() == end:
            break
        lines.append(ln)
    return "\n".join(lines)


class Human:
    def __init__(self, cfg, db: DB, interactive: bool | None = None):
        self.cfg, self.db = cfg, db
        self.interactive = (sys.stdin.isatty() and bool(cfg.get("human.interactive", True))) if interactive is None else interactive

    # ---------- abrir ----------
    def open_incident(self, exam_id: int | None, qid: str | None, kind: str, service: str, message: str,
                      payload: dict | None = None, prompt_text: str | None = None, shot: str | None = None,
                      raw_text: str | None = None, extra_files: dict[str, str] | None = None) -> int:
        existing = self.db.open_incident_for(exam_id, qid, kind)
        if existing:
            return existing["id"]
        payload = dict(payload or {})
        inc_id = self.db.create_incident(exam_id, qid, kind, service, message, payload)
        folder = self.cfg.incidents_dir / str(inc_id)
        folder.mkdir(parents=True, exist_ok=True)
        meta = kind_meta(kind)
        cmd_base = f"python -m examflow resolve {inc_id} --action"
        lines = [
            f"# Incidente {inc_id}: {meta['title']}", "",
            f"- Quando: {fmt_ts(now())}", f"- Questão: {qid or '(plano / geral)'}", f"- Serviço: {service or '-'}",
            f"- Mensagem: {message}", "", "## O que fazer", meta["help"], "",
            "## Como resolver", *[f"- `{cmd_base} {a}`  → {ACTIONS[a]}" for a in meta["allowed"]], "",
            "Arquivos nesta pasta: " + ", ".join(sorted(
                (["prompt.txt"] if prompt_text else []) + (["resposta_bruta.txt"] if raw_text else []) +
                (["screenshot.png"] if shot else []) + list((extra_files or {}).keys()))),
            "Para a ação 'paste': escreva a resposta em `resposta.txt` nesta pasta (ou use --file caminho).",
        ]
        (folder / "README.md").write_text("\n".join(lines), encoding="utf-8")
        if prompt_text:
            (folder / "prompt.txt").write_text(prompt_text, encoding="utf-8")
        if raw_text:
            (folder / "resposta_bruta.txt").write_text(raw_text, encoding="utf-8")
        for name, content in (extra_files or {}).items():
            (folder / name).write_text(content, encoding="utf-8")
        if shot and Path(shot).exists():
            shutil.copy(shot, folder / "screenshot.png")
        self.db.log(exam_id, qid, "incident", f"#{inc_id} {kind}: {message}")
        self.notify(f"examflow: {meta['title']}", f"Incidente {inc_id}" + (f" ({qid})" if qid else "") + f": {truncate(message, 160)}")
        self.db.touch_incident_notified(inc_id)
        return inc_id

    # ---------- notificar ----------
    def notify(self, title: str, body: str) -> None:
        sys.stderr.write(f"\a\n[!] {title} — {body}\n")
        custom = self.cfg.get("human.notify_command")
        try:
            if custom:
                args = [a.replace("{title}", title).replace("{body}", body) for a in shlex.split(str(custom))]
                subprocess.run(args, timeout=15, check=False, capture_output=True)
            elif shutil.which("notify-send") and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                subprocess.run(["notify-send", "-u", "critical", title, body], timeout=10, check=False, capture_output=True)
        except Exception:  # noqa: BLE001  (notificação nunca pode derrubar o fluxo)
            pass

    def renotify_due(self) -> list[dict]:
        every = float(self.cfg.get("human.renotify_minutes", 30)) * 60
        due = []
        for inc in self.db.incidents(open_only=True):
            last = inc.get("notified") or inc["created"]
            if now() - last >= every:
                self.notify("examflow: incidente ainda aberto", f"#{inc['id']} {inc['kind']} ({inc.get('qid') or 'geral'})")
                self.db.touch_incident_notified(inc["id"])
                due.append(inc)
        return due

    # ---------- resolver ----------
    def resolve(self, inc_id: int, action: str, text: str | None = None, file: str | None = None) -> dict:
        inc = self.db.incident(inc_id)
        if inc["status"] != "OPEN":
            raise ValueError(f"incidente {inc_id} já foi resolvido")
        allowed = kind_meta(inc["kind"])["allowed"]
        if action not in allowed:
            raise ValueError(f"ação '{action}' não vale para {inc['kind']}. Permitidas: {', '.join(allowed)}")
        res: dict = {"action": action}
        if action == "paste":
            if text is None:
                p = Path(file) if file else self.cfg.incidents_dir / str(inc_id) / "resposta.txt"
                if not p.exists():
                    raise ValueError(f"escreva a resposta em {p} (ou use --file)")
                text = p.read_text(encoding="utf-8")
            if not text.strip():
                raise ValueError("a resposta colada está vazia")
            res["text"] = text
        self.db.resolve_incident(inc_id, res)
        self.db.log(inc.get("exam_id"), inc.get("qid"), "incident", f"#{inc_id} resolvido: {action}")
        return res

    def resolution(self, inc_id: int) -> dict | None:
        inc = self.db.incident(inc_id)
        return inc["resolution"] if inc["status"] == "RESOLVED" else None

    # ---------- terminal interativo ----------
    def ask_interactive(self, inc_id: int) -> dict | None:
        inc = self.db.incident(inc_id)
        meta = kind_meta(inc["kind"])
        print(f"\n=== INTERVENÇÃO NECESSÁRIA — incidente {inc_id}: {meta['title']} ===")
        print(f"Questão: {inc.get('qid') or '(geral)'}   Serviço: {inc.get('service') or '-'}")
        print(f"Mensagem: {inc['message']}\n\n{meta['help']}\n")
        keys: dict[str, str] = {}
        labels = []
        for a in meta["allowed"]:  # letra de atalho única (retry/reread começam igual)
            k = next((c for c in a if c not in keys), a[0])
            keys[k] = a
            labels.append(f"[{k}]{a.replace(k, '', 1)}" if a.startswith(k) else f"{a}[{k}]")
        while True:
            opts = " / ".join(labels)
            try:
                ans = input(f"Ação ({opts}) ou ENTER para resolver depois: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return None
            if not ans:
                return None
            action = keys.get(ans[0]) if ans[0] in keys else None
            if not action:
                print("Opção inválida.")
                continue
            try:
                if action == "paste":
                    clip = read_clipboard()
                    hint = f"[c] área de transferência ({len(clip)} caracteres)  " if clip else ""
                    how = input(f"Colar de onde? {hint}[t] colar aqui no terminal  [a] arquivo/resposta.txt: ").strip().lower()
                    if how.startswith("c") and clip:
                        return self.resolve(inc_id, "paste", text=clip)
                    if how.startswith("t"):
                        return self.resolve(inc_id, "paste", text=read_multiline())
                    f = input("Caminho do arquivo (ENTER = resposta.txt da pasta do incidente): ").strip() or None
                    return self.resolve(inc_id, "paste", file=f)
                return self.resolve(inc_id, action)
            except ValueError as e:
                print(f"Não foi possível: {e}")