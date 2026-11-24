"""Uso econômico da API gratuita do Gemini, só onde o código local não resolve:
  - reparar JSON que o parser tolerante não conseguiu ler;
  - ajustar a formatação de uma questão aprovada para o Forms;
  - resgate: depois de reprovações seguidas do revisor, uma tentativa de reescrever a questão (se ainda houver cota).

Economia: cache por hash do texto (sobrevive a reinícios), modelo mais barato primeiro, temperatura 0, saída JSON,
entrada truncada e nenhuma chamada quando o caminho local resolve. Cota esgotada nunca trava o fluxo."""
from __future__ import annotations

import time

from .db import DB
from .errors import GeminiError, PauseUntil
from .prompts import PromptStore
from .quota import QuotaManager
from .util import fmt_int, fmt_ts, pacific_day, sha1


class GeminiAPI:
    def __init__(self, cfg, db: DB, quota: QuotaManager, prompts: PromptStore, client=None):
        self.cfg, self.db, self.quota, self.prompts = cfg, db, quota, prompts
        self._client_obj = client
        self.max_chars = int(cfg.get("gemini.max_input_chars", 30000))
        self.last_usage: dict = {}   # última chamada: modelo, tokens (entrada/saída/total) e se veio do cache
        self.session: dict[str, dict] = {}   # tarefa -> chamadas/cache/tokens desta execução

    @property
    def configured(self) -> bool:
        return self._client_obj is not None or bool(self.cfg.env("GEMINI_API_KEY"))

    def _client(self):
        if self._client_obj is None:
            key = self.cfg.env("GEMINI_API_KEY")
            if not key:
                raise GeminiError("GEMINI_API_KEY não definida (.env).")
            from google import genai  # importado sob demanda
            self._client_obj = genai.Client(api_key=key)
        return self._client_obj

    def _generate(self, tier: str, prompt: str) -> tuple[str, dict]:
        from google.genai import types  # noqa: WPS433

        tried: set[str] = set()
        for _ in range(len(self.quota.chain(tier)) + 2):
            model = self.quota.pick(tier, skip=tried)  # levanta PauseUntil se tudo estiver bloqueado
            cfg = types.GenerateContentConfig(temperature=0.0, response_mime_type="application/json")
            for attempt in range(3):
                try:
                    resp = self._client().models.generate_content(model=model, contents=prompt, config=cfg)
                    self.quota.record(model)
                    text = getattr(resp, "text", None) or ""
                    if not text.strip():
                        raise GeminiError(f"{model} devolveu resposta vazia")
                    return text, self._usage(model, resp)
                except PauseUntil:
                    raise
                except GeminiError:
                    tried.add(model)
                    break
                except Exception as e:  # noqa: BLE001
                    kind, text = self._classify(e)
                    if kind == "quota":
                        self.quota.on_error(model, text)
                        tried.add(model)
                        break
                    if kind == "missing":
                        self.quota.block_model(model, 24 * 3600, "modelo indisponível (404)")
                        tried.add(model)
                        break
                    if kind == "fatal":
                        raise GeminiError(f"erro fatal na API Gemini: {text[:300]}") from e
                    if attempt == 2:  # transitório persistente
                        self.quota.block_model(model, 120, "erro transitório repetido")
                        tried.add(model)
                        break
                    time.sleep(4 * (attempt + 1))
        raise PauseUntil(time.time() + 300, "API Gemini indisponível no momento", "gemini_api")

    def _usage(self, model: str, resp) -> dict:
        """Tokens da chamada (usage_metadata da API) gravados no banco por modelo/dia."""
        um = getattr(resp, "usage_metadata", None)
        p = int(getattr(um, "prompt_token_count", 0) or 0)
        o = int(getattr(um, "candidates_token_count", 0) or 0)
        total = int(getattr(um, "total_token_count", 0) or 0) or p + o
        self.db.tokens_add(model, pacific_day(), p, o, total)
        return {"model": model, "prompt": p, "output": o, "total": total, "cached": False}

    @staticmethod
    def _classify(e: Exception) -> tuple[str, str]:
        text = f"{type(e).__name__}: {e}"
        code = getattr(e, "code", None) or getattr(e, "status_code", None)
        low = text.lower()
        if code == 429 or "resource_exhausted" in low or "quota" in low and "exceed" in low:
            return "quota", text
        if code == 404 or "not_found" in low or "is not found" in low:
            return "missing", text
        if code in (400, 401, 403) or "api_key_invalid" in low or "permission_denied" in low:
            return "fatal", text
        return "transient", text

    def _cached(self, prefix: str, key_text: str, tier: str, prompt: str) -> str:
        """Mesma entrada, mesma resposta: não gasta cota de novo (nem depois de reiniciar o programa)."""
        key = f"{prefix}:{sha1(key_text)}"
        hit = self.db.cache_get(key)
        if hit:
            self.last_usage = {"model": "(cache)", "prompt": 0, "output": 0, "total": 0, "cached": True}
        else:
            hit, self.last_usage = self._generate(tier, prompt)
            self.db.cache_set(key, hit)
        t = self.session.setdefault(prefix, {"calls": 0, "cached": 0, "tokens": 0})
        t["cached" if self.last_usage["cached"] else "calls"] += 1
        t["tokens"] += self.last_usage["total"]
        return hit

    # ---------- tarefas ----------
    def repair_json(self, raw: str, tipo: str | None, errors: list[str]) -> str:
        return self._cached("repair", f"{tipo}|{raw[: self.max_chars]}", "simple",
                            self.prompts.repair(tipo, errors, raw, self.max_chars))

    def fix_for_forms(self, question_json: str, errors: list[str]) -> str:
        return self._cached("formsfix", question_json + "|".join(errors), "simple",
                            self.prompts.forms_fix(errors, question_json))

    def _rescue_tier(self) -> str:
        """Nível 'rescue' (modelo mais forte, se configurado em gemini.tiers); senão o 'simple'."""
        return "rescue" if "rescue" in self.quota.tiers else "simple"

    def unavailable_reason(self) -> str | None:
        """Por que o resgate não pode rodar agora (None se pode): sem chave ou sem cota livre."""
        if not self.configured:
            return "GEMINI_API_KEY não definida no .env"
        try:
            self.quota.pick(self._rescue_tier())
        except PauseUntil as p:
            return f"{p.reason}; volta a liberar em {fmt_ts(p.resume_at)}"
        return None

    def can_rescue(self) -> bool:
        """Há API configurada e cota livre agora? O resgate só roda 'se ainda houver tokens'."""
        return self.unavailable_reason() is None

    def today_line(self) -> str:
        calls, tokens = self.db.usage_today(pacific_day())
        return f"hoje: {calls} chamada(s), {fmt_int(tokens)} tokens"

    def status_line(self) -> str:
        """Uma linha para o início da execução: a API está ativa e quanto já foi gasto hoje?"""
        after = int(self.cfg.get("flow.gemini_rescue_after", 3))
        if not self.configured:
            return "API Gemini: DESATIVADA (GEMINI_API_KEY não definida no .env): sem reparo de JSON nem resgate de questões."
        why = self.unavailable_reason()
        state = f"cota esgotada ({why})" if why else "ativa"
        rescue = f"resgate após {after} reprovação(ões)" if after > 0 else "resgate desligado"
        return f"API Gemini: {state} · {self.today_line()} · {rescue}"
    def rescue_question(self, tipo: str, materia_nivel: str, spec: dict, question_json: str,
                        feedbacks: list[str]) -> str:
        """Pede ao Gemini uma versão corrigida da questão, dada a última versão e os feedbacks do revisor."""
        return self._cached("rescue", f"{tipo}|{question_json}|" + "||".join(feedbacks), self._rescue_tier(),
                            self.prompts.rescue(tipo, materia_nivel, spec, question_json, feedbacks))

    def list_models(self) -> list[str]:
        return sorted(m.name for m in self._client().models.list())
