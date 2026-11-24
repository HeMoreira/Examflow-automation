"""Compartilha dependências e regras de pausa, retentativa, incidentes e assistência Gemini entre os grafos."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from langgraph.types import interrupt

from .db import DB
from .errors import (CaptchaDetected, GeminiError, LoginRequired, PauseUntil, ResponseTimeout, SelectorFailed,
                     WebError, WebLimitReached)
from .human import Human
from .prompts import PromptStore
from .util import fmt_int, now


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
    echo: Callable[[str], None] = print   # linha de feedback no terminal (o Runner troca pelo seu `say`)


_KIND = {LoginRequired: "LOGIN_REQUIRED", CaptchaDetected: "CAPTCHA", SelectorFailed: "SELECTOR_FAILED",
         ResponseTimeout: "RESPONSE_TIMEOUT"}
_AUTO_RETRY = (SelectorFailed, ResponseTimeout)  # podem se resolver sozinhos (página não carregou, resposta lenta)


def ensure_service_free(deps: Deps, service: str, label: str) -> None:
    """Pausa por tempo (PauseUntil) se o site ainda estiver em período de limite de uso."""
    until = deps.db.service_blocked_until(service)
    if until > now():
        raise PauseUntil(until, f"limite do {label} ainda ativo", service)


def gemini_assist(deps: Deps, state: dict, what: str, call: Callable[..., str], *args: Any) -> str | None:
    """Chama uma tarefa auxiliar da API Gemini (reparo, ajuste, resgate). Devolve o texto, ou None quando a API não
    pode ajudar agora (não configurada, cota esgotada ou erro): o fluxo segue pelo caminho sem API, nunca trava."""
    qid, who = state.get("qid"), f"[{state.get('qid')}] " if state.get("qid") else ""
    if not deps.gemini.configured:
        deps.echo(f"{who}API Gemini não usada ({what}): GEMINI_API_KEY não definida no .env.")
        return None
    try:
        out = call(*args)
    except PauseUntil as p:
        msg = f"{what} por API adiado ({p.reason})"
        deps.db.log(state.get("exam_id"), qid, "quota", msg)
        deps.echo(f"{who}API Gemini: {msg}")
        return None
    except GeminiError as e:
        deps.db.log(state.get("exam_id"), qid, "warn", f"API Gemini indisponível para {what}: {e}")
        deps.echo(f"{who}API Gemini indisponível para {what}: {e}")
        return None
    deps.echo(f"{who}{usage_line(deps.gemini, what)}")
    return out


def usage_line(gemini, what: str) -> str:
    """'API Gemini · resgate · modelo · N tokens (entrada + saída) · hoje: ...' para a última chamada."""
    u = getattr(gemini, "last_usage", None) or {}
    if u.get("cached"):
        gasto = "resposta em cache, 0 tokens"
    else:
        gasto = (f"{fmt_int(u.get('total', 0))} tokens (entrada {fmt_int(u.get('prompt', 0))} "
                 f"+ saída {fmt_int(u.get('output', 0))})")
    today = gemini.today_line() if hasattr(gemini, "today_line") else ""
    return f"API Gemini · {what} · {u.get('model', '?')} · {gasto}" + (f" · {today}" if today else "")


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
