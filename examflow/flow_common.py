"""Peças compartilhadas pelos grafos: dependências, conversão de exceções em pausa/retentativa/incidente."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from langgraph.types import interrupt

from .db import DB
from .errors import (CaptchaDetected, LoginRequired, PauseUntil, ResponseTimeout, SelectorFailed, WebError,
                     WebLimitReached)
from .human import Human
from .prompts import PromptStore
from .util import now


@dataclass
class Deps:
    cfg: Any
    db: DB
    human: Human
    chats: Any            # ChatPool ou FakeChats: ask(service, key, prompt, url=None) -> (texto, url)
    gemini: Any           # GeminiAPI ou FakeGemini
    forms: Any            # FormsBase
    prompts: PromptStore
    sleeper: Callable[[float], None] = time.sleep
    dry_run: bool = False
    extra: dict = field(default_factory=dict)


_KIND = {LoginRequired: "LOGIN_REQUIRED", CaptchaDetected: "CAPTCHA", SelectorFailed: "SELECTOR_FAILED",
         ResponseTimeout: "RESPONSE_TIMEOUT"}
_AUTO_RETRY = (SelectorFailed, ResponseTimeout)  # podem se resolver sozinhos (página não carregou, resposta lenta)


def web_failure(deps: Deps, state: dict, node: str, exc: WebError, service: str, key: str,
                prompt_text: str | None = None, raw_text: str | None = None) -> dict:
    """Decide o destino de uma falha web: pausa por limite, nova tentativa automática ou incidente humano."""
    if isinstance(exc, WebLimitReached):
        until = exc.resume_at or now() + 3600
        deps.db.service_block(service, until, str(exc))
        deps.db.log(state.get("exam_id"), state.get("qid"), "pause", f"{service}: {exc}")
        raise PauseUntil(until, str(exc), service) from exc

    retries = dict(state.get("soft_retries") or {})
    n = int(retries.get(node, 0))
    limit = int(deps.cfg.get("flow.auto_retries", 1))
    if isinstance(exc, _AUTO_RETRY) and n < limit:
        retries[node] = n + 1
        deps.db.log(state.get("exam_id"), state.get("qid"), "retry", f"{node}: {exc} (tentativa automática {n + 1}/{limit})")
        deps.chats.close_key(key)  # fecha a aba para reabrir limpa
        deps.sleeper(float(deps.cfg.get("flow.auto_retry_wait_seconds", 20)) * (n + 1))
        return {"soft_retries": retries, "retry_node": node, "incident_id": None}

    kind = next((v for t, v in _KIND.items() if isinstance(exc, t)), "SELECTOR_FAILED")
    inc = deps.human.open_incident(state.get("exam_id"), state.get("qid"), kind, service, str(exc),
                                   {"node": node}, prompt_text=prompt_text, shot=getattr(exc, "shot", None),
                                   raw_text=raw_text)
    return {"incident_id": inc, "back_to": node, "retry_node": None}


def route(ok_next: str, extra: dict[str, str] | None = None) -> Callable[[dict], str]:
    """Roteador padrão: incidente -> human_gate; retentativa -> o próprio nó; senão segue."""
    def _r(state: dict) -> str:
        if state.get("incident_id"):
            return "human_gate"
        if state.get("retry_node"):
            return state["retry_node"]
        if extra:
            for key, dest in extra.items():
                if state.get(key):
                    return dest
        return ok_next
    return _r


def human_gate(state: dict) -> dict:
    """Só pausa. É idempotente: ao retomar, o valor passado em Command(resume=...) vira a resolução."""
    res = interrupt({"incident_id": state["incident_id"]})
    return {"resolution": res, "incident_id": None, "retry_node": None}


CLEAN_OK = {"retry_node": None, "incident_id": None}
