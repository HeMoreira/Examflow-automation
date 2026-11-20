"""Uso mínimo e econômico da API gratuita do Gemini: só reparo de JSON e ajuste de formatação para o Forms.

Economia: cache por hash do texto (sobrevive a reinícios), modelo mais barato primeiro (cadeia 'simple'),
temperatura 0, saída JSON, entrada truncada e nenhuma chamada quando o reparo local resolve."""
from __future__ import annotations

import time

from .db import DB
from .errors import GeminiError, PauseUntil
from .prompts import PromptStore
from .quota import QuotaManager
from .util import sha1


class GeminiAPI:
    def __init__(self, cfg, db: DB, quota: QuotaManager, prompts: PromptStore, client=None):
        self.cfg, self.db, self.quota, self.prompts = cfg, db, quota, prompts
        self._client_obj = client
        self.max_chars = int(cfg.get("gemini.max_input_chars", 30000))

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

    def _generate(self, tier: str, prompt: str, json_mode: bool = True) -> str:
        from google.genai import types  # noqa: WPS433

        tried: set[str] = set()
        for _ in range(len(self.quota.chain(tier)) + 2):
            model = self.quota.pick(tier, skip=tried)  # levanta PauseUntil se tudo estiver bloqueado
            cfg = types.GenerateContentConfig(temperature=0.0,
                                              response_mime_type="application/json" if json_mode else None)
            for attempt in range(3):
                try:
                    resp = self._client().models.generate_content(model=model, contents=prompt, config=cfg)
                    self.quota.record(model)
                    text = getattr(resp, "text", None) or ""
                    if not text.strip():
                        raise GeminiError(f"{model} devolveu resposta vazia")
                    return text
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

    # ---------- tarefas ----------
    def repair_json(self, raw: str, tipo: str | None, errors: list[str]) -> str:
        key = "repair:" + sha1(f"{tipo}|{raw[: self.max_chars]}")
        hit = self.db.cache_get(key)
        if hit:
            return hit
        out = self._generate("simple", self.prompts.repair(tipo, errors, raw, self.max_chars))
        self.db.cache_set(key, out)
        return out

    def fix_for_forms(self, question_json: str, errors: list[str]) -> str:
        key = "formsfix:" + sha1(question_json + "|".join(errors))
        hit = self.db.cache_get(key)
        if hit:
            return hit
        out = self._generate("simple", self.prompts.forms_fix(errors, question_json))
        self.db.cache_set(key, out)
        return out

    def list_models(self) -> list[str]:
        return sorted(m.name for m in self._client().models.list())
