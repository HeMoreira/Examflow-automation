"""Extração tolerante de JSON a partir de respostas de chats web.

Problemas tratados sem gastar nenhuma chamada de API:
  - texto/explicação antes e depois do JSON; várias cercas ``` (inclusive sem fechar ou com "json" colado);
  - marcadores de início/fim faltando, sobrando ou trocados (``, ''', ~~~ ...);
  - chave/colchete final faltando (resposta cortada) -> detecta e sinaliza `truncated`;
  - vírgulas sobrando, aspas curvas, aspas simples, quebras de linha reais dentro de textos;
  - mais de um objeto na resposta (escolhe o mais completo para as chaves esperadas).
O que sobrar sem solução vai para o reparo por Gemini API e, por fim, para intervenção humana.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

try:  # biblioteca gratuita de reparo; opcional mas recomendada
    import json_repair as _json_repair
except ImportError:  # pragma: no cover
    _json_repair = None

_ZW = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)
_FENCE = re.compile(r"(?:```+|~~~+)[ \t]*[a-zA-Z0-9_+-]*[ \t]*\r?\n?(.*?)(?:```+|~~~+|\Z)", re.S)
_CURLY = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'"})


class JSONExtractError(ValueError):
    pass


@dataclass
class ParseResult:
    obj: Any
    method: str
    truncated: bool = False
    notes: list[str] = field(default_factory=list)


def clean(text: str) -> str:
    text = (text or "").translate(_ZW).replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    return text


def fenced_blocks(text: str) -> list[str]:
    return [m.group(1) for m in _FENCE.finditer(text) if m.group(1).strip()]


def _scan(text: str, start: int) -> tuple[int, bool]:
    """Fim (exclusivo) do valor JSON que começa em `start`. Devolve (fim, balanceado)."""
    stack: list[str] = []
    in_str = False
    esc = False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
        elif c in "}]":
            if stack and stack[-1] == c:
                stack.pop()
                if not stack:
                    return i + 1, True
            elif stack:  # fecho trocado: aceita como fecho do nível atual
                stack.pop()
                if not stack:
                    return i + 1, True
    return len(text), False


def balanced_spans(text: str) -> list[tuple[str, bool]]:
    spans: list[tuple[str, bool]] = []
    i = 0
    while i < len(text):
        if text[i] in "{[":
            end, ok = _scan(text, i)
            spans.append((text[i:end], ok))
            if not ok:
                break
            i = end
        else:
            i += 1
    return spans


def _attempts(span: str) -> Iterable[tuple[str, Any]]:
    yield "json", _loads(span, strict=True)
    yield "json_nonstrict", _loads(span, strict=False)
    if _json_repair is not None:
        yield "json_repair", _repair(span)
        yield "json_repair_curly", _repair(span.translate(_CURLY))


def _loads(s: str, strict: bool) -> Any:
    try:
        return json.loads(s, strict=strict)
    except Exception:
        return None


def _repair(s: str) -> Any:
    try:
        obj = _json_repair.loads(s)
    except Exception:
        return None
    return obj if obj not in ("", None) else None


def _score(obj: Any, expect: str | None, need: tuple[str, ...]) -> int:
    if expect == "object" and not isinstance(obj, dict):
        return -1
    if expect == "array" and not isinstance(obj, list):
        return -1
    if not isinstance(obj, (dict, list)) or not obj:
        return -1
    hits = 0
    if isinstance(obj, dict):
        keys = {str(k).lower() for k in obj}
        hits = sum(1 for k in need if k.lower() in keys)
    return hits * 1_000_000 + len(json.dumps(obj, ensure_ascii=False))


def loads_lenient(text: str, expect: str | None = "object", need_keys: Iterable[str] = ()) -> ParseResult:
    """Extrai o melhor objeto JSON do texto ou levanta JSONExtractError."""
    need = tuple(need_keys)
    text = clean(text)
    if not text.strip():
        raise JSONExtractError("resposta vazia")

    sources: list[tuple[str, str]] = [("fence", b) for b in fenced_blocks(text)] + [("text", text)]
    best: tuple[int, ParseResult] | None = None
    for origin, src in sources:
        spans = balanced_spans(src) or [(src.strip(), False)]
        for span, balanced in spans:
            for method, obj in _attempts(span):
                sc = _score(obj, expect, need)
                if sc < 0:
                    continue
                notes = [f"origem={origin}", f"método={method}"]
                if not balanced:
                    notes.append("trecho sem fechamento balanceado")
                res = ParseResult(obj=obj, method=method, truncated=not balanced, notes=notes)
                if best is None or sc > best[0]:
                    best = (sc, res)
                break  # primeiro método que funcionou para este trecho
        if best is not None and best[0] >= 1_000_000 * len(need) and need:
            break
    if best is None:
        raise JSONExtractError("nenhum JSON reconhecível na resposta")
    return best[1]


def join_continuation(a: str, b: str) -> str:
    """Junta a resposta cortada `a` com a continuação `b`, removendo cercas e trecho repetido na emenda."""
    a = clean(a)
    b = clean(b)
    a = re.sub(r"(?:```+|~~~+)\s*$", "", a.rstrip())
    b = re.sub(r"^\s*(?:```+|~~~+)[ \t]*[a-zA-Z0-9_+-]*[ \t]*\n?", "", b.lstrip("\n"), count=1)
    b = re.sub(r"(?:```+|~~~+)\s*$", "", b.rstrip())
    tail = a[-300:]
    for n in range(min(len(tail), len(b), 300), 11, -1):
        if b.startswith(tail[-n:]):
            b = b[n:]
            break
    return a + b


_CLEAN_END = re.compile(r'(?:["\]}]|[:,\[]\s*(?:true|false|null|-?\d+(?:\.\d+)?))\s*$')


def looks_cut_off(text: str) -> bool:
    """True se o texto parece cortado no meio (ex.: dentro de uma string). Faltar só `}` / `]` finais NÃO conta:
    esse é o erro comum de marcador, que o reparo local resolve sem perder conteúdo."""
    t = clean(text).rstrip()
    t = re.sub(r"(?:```+|~~~+)\s*$", "", t).rstrip()
    t = re.sub(r"[`']{1,2}\s*$", "", t).rstrip()  # marcador de fechamento digitado errado
    return not _CLEAN_END.search(t)
