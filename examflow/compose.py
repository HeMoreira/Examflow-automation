"""Sanitização cosmética e composição de textos finais a partir de QuestionData."""
from __future__ import annotations

import json
import re

from .models import QuestionData, TIPO_NOME

_LABEL = re.compile(
    r"^\s*(?:ENUNCIADO|EXPLICA[ÇC][ÃA]O|ALTERNATIVAS?|AFIRMA[ÇC][ÃA]O(?:\s+(?:VERDADEIRA|FALSA))?|PARES|ELEMENTOS)\s*:\s*",
    re.I,
)
_OPT_PREFIX = re.compile(r"^\s*(?:\(?[A-Ja-j][\)\.\:]\s+|\d{1,2}[\)\.\:]\s+|[-•–]\s+)")
_QUOTES = "\"'“”‘’«»"


def _strip_label(s: str) -> str:
    return _LABEL.sub("", s or "")


def _one_line(s: str) -> str:
    """Troca quebras simples por espaço; preserva parágrafo duplo (o lint sinaliza)."""
    parts = re.split(r"\n\s*\n", s.strip())
    parts = [re.sub(r"\s*\n\s*", " ", p).strip() for p in parts]
    return "\n\n".join(p for p in parts if p)


def _opt(s: str) -> str:
    return _OPT_PREFIX.sub("", _strip_label(s)).strip()


def _unquote(s: str) -> str:
    s = s.strip()
    while len(s) >= 2 and s[0] in _QUOTES and s[-1] in _QUOTES:
        s = s[1:-1].strip()
    return s


def sanitize_question(q: QuestionData) -> tuple[QuestionData, list[str]]:
    """Corrige ruídos cosméticos (rótulos, numeração de opções, aspas externas, crases) sem custo de IA."""
    notes: list[str] = []
    d = q.model_dump()

    def note(msg: str) -> None:
        if msg not in notes:
            notes.append(msg)

    for k in ("enunciado_contexto", "enunciado_instrucao"):
        new = _one_line(_strip_label(d[k]))
        if new != d[k].strip():
            note(f"{k}: rótulo/quebras ajustados")
        d[k] = new
    for k in ("explicacao_corpo1", "explicacao_corpo2"):
        new = _strip_label(d[k]).strip()
        if new != d[k].strip():
            note(f"{k}: rótulo removido")
        d[k] = new

    def clean_list(items: list[str], what: str) -> list[str]:
        out = [_opt(x) for x in items]
        if out != [x.strip() for x in items]:
            note(f"{what}: numeração/rótulos removidos")
        return [x for x in out if x]

    if d["alternativa_correta"]:
        d["alternativa_correta"] = _opt(d["alternativa_correta"])
    d["alternativas_incorretas"] = clean_list(d["alternativas_incorretas"], "alternativas")
    d["afirmacoes_corretas"] = clean_list(d["afirmacoes_corretas"], "afirmações")
    d["afirmacoes_incorretas"] = clean_list(d["afirmacoes_incorretas"], "afirmações")
    d["elementos"] = clean_list(d["elementos"], "elementos")
    d["pares"] = [{"nome": _opt(p["nome"]), "conceito": _opt(p["conceito"])} for p in d["pares"]]
    for k in ("afirmacao_verdadeira", "afirmacao_falsa"):
        if d[k]:
            new = _unquote(_strip_label(d[k]))
            if new != d[k].strip():
                note(f"{k}: aspas/rótulo externos removidos")
            d[k] = new

    def nobt(x):
        if isinstance(x, str):
            return x.replace("`", "") if "`" in x else x
        if isinstance(x, list):
            return [nobt(i) for i in x]
        if isinstance(x, dict):
            return {a: nobt(b) for a, b in x.items()}
        return x

    cleaned = nobt(d)
    if cleaned != d:
        note("crases removidas (formatação de código não é permitida)")
    return QuestionData(**cleaned), notes


def enunciado_text(q: QuestionData) -> str:
    return f"{q.enunciado_contexto.strip()}\n\n{q.enunciado_instrucao.strip()}"


def explicacao_text(q: QuestionData) -> str:
    parts = [q.explicacao_corpo1.strip(), q.explicacao_corpo2.strip()]
    return "\n\n".join(p for p in parts if p)


def to_json(q: QuestionData) -> str:
    return json.dumps(q.model_dump(exclude_none=True), ensure_ascii=False, indent=2)


def render_for_review(q: QuestionData) -> str:
    """Versão legível enviada ao revisor (Gemini web)."""
    L = [f"TIPO: {TIPO_NOME[q.tipo]}", "", "ENUNCIADO (parágrafo 1, contexto):", q.enunciado_contexto, "",
         "ENUNCIADO (parágrafo 2, instrução):", q.enunciado_instrucao, ""]
    if q.tipo == "multipla_escolha":
        L.append("ALTERNATIVAS (a primeira é a CORRETA; a plataforma embaralha depois):")
        L += [f"- {x}" for x in [q.alternativa_correta, *q.alternativas_incorretas]]
    elif q.tipo == "selecao_multipla":
        L.append("AFIRMAÇÕES CORRETAS (a marcar):")
        L += [f"- {x}" for x in q.afirmacoes_corretas]
        L.append("AFIRMAÇÕES INCORRETAS (a não marcar):")
        L += [f"- {x}" for x in q.afirmacoes_incorretas]
    elif q.tipo == "relacionar_colunas":
        L.append("PARES (gabarito: o nome N corresponde ao conceito N):")
        L += [f"{i}. {p.nome}  <->  {p.conceito}" for i, p in enumerate(q.pares, 1)]
    elif q.tipo == "ordenar_elementos":
        L.append("ELEMENTOS (já na ORDEM CORRETA; a plataforma embaralha depois):")
        L += [f"- {x}" for x in q.elementos]
    elif q.tipo == "verdadeiro_falso":
        L.append("AFIRMAÇÃO VERDADEIRA (uma versão da questão):")
        L.append(q.afirmacao_verdadeira or "")
        L.append("AFIRMAÇÃO FALSA (a outra versão da questão):")
        L.append(q.afirmacao_falsa or "")
        L.append("(alternativas: Verdadeiro / Falso; o enunciado e a explicação são únicos para as duas versões)")
    L += ["", "EXPLICAÇÃO (corpo 1):", q.explicacao_corpo1, "", "EXPLICAÇÃO (corpo 2):", q.explicacao_corpo2]
    return "\n".join(L)
