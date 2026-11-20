"""Converte QuestionData em itens da Forms API (função pura, sem rede).

Regras do projeto:
  Múltipla Escolha     -> escolha (RADIO), 2 pts, explicação como feedback (certo e errado)
  Seleção Múltipla     -> caixas de seleção (CHECKBOX), 2 pts, explicação como feedback
  Relacionar Colunas   -> grade de múltipla escolha (linha = nome, coluna = letra do conceito), 1 pt por linha,
                          conceitos listados em itálico no enunciado, sem feedback (a grade não suporta)
  Ordenar Elementos    -> lista suspensa, 0 pts, aviso "IGNORE ESSA QUESTÃO" antes do enunciado
  Verdadeiro ou Falso  -> duas questões (verdadeira e falsa) de escolha Verdadeiro/Falso, 1 pt cada, ordem aleatória

Formatação: a Forms API só aceita texto puro em título/descrição/opções. Por isso negrito/itálico ficam como
marcadores Markdown (***x*** destaque, **x** negrito, *x* itálico), para você estilizar manualmente depois.
"""
from __future__ import annotations

import copy
import random
import string
from typing import Any

from .compose import enunciado_text, explicacao_text
from .models import QuestionData

DEFAULT_POINTS = {"multipla_escolha": 2, "selecao_multipla": 2, "verdadeiro_falso": 1,
                  "relacionar_colunas": 1, "ordenar_elementos": 0}

IGNORE_PREFIX = '**IGNORE ESSA QUESTÃO:** O tipo de questão "ordenar elementos" não é suportado pelo google forms.'


def _grading(points: int, correct: list[str], feedback: str | None) -> dict:
    g: dict[str, Any] = {"pointValue": int(points), "correctAnswers": {"answers": [{"value": c} for c in correct]}}
    if feedback:
        g["whenRight"] = {"text": feedback}
        g["whenWrong"] = {"text": feedback}
    return g


def _choice_item(title: str, kind: str, options: list[str], correct: list[str], points: int,
                 feedback: str | None, shuffle: bool, required: bool = True) -> dict:
    cq: dict[str, Any] = {"type": kind, "options": [{"value": o} for o in options]}
    if shuffle and kind in ("RADIO", "CHECKBOX"):
        cq["shuffle"] = True
    return {"title": title, "questionItem": {"question": {
        "required": required, "choiceQuestion": cq, "grading": _grading(points, correct, feedback)}}}


def build_items(q: QuestionData, qid: str, points: dict | None = None, required: bool = True) -> list[dict]:
    pts = {**DEFAULT_POINTS, **(points or {})}
    title = enunciado_text(q)
    fb = explicacao_text(q)
    t = q.tipo

    if t == "multipla_escolha":
        opts = [q.alternativa_correta or "", *q.alternativas_incorretas]
        return [_choice_item(title, "RADIO", opts, [opts[0]], pts[t], fb, True, required)]

    if t == "selecao_multipla":
        opts = [*q.afirmacoes_corretas, *q.afirmacoes_incorretas]
        return [_choice_item(title, "CHECKBOX", opts, list(q.afirmacoes_corretas), pts[t], fb, True, required)]

    if t == "ordenar_elementos":
        full = f"{IGNORE_PREFIX}\n\n{title}"
        # elementos ficam na ordem correta (gabarito preservado para a conversão manual posterior)
        return [_choice_item(full, "DROP_DOWN", list(q.elementos), [q.elementos[0]], pts[t], fb, False, required)]

    if t == "verdadeiro_falso":
        items = []
        for stmt, correct in ((q.afirmacao_verdadeira or "", "Verdadeiro"), (q.afirmacao_falsa or "", "Falso")):
            full = f'{title}\n\n*"{stmt}"*'
            items.append(_choice_item(full, "RADIO", ["Verdadeiro", "Falso"], [correct], pts[t], fb, False, required))
        random.Random(qid).shuffle(items)  # ordem aleatória, mas reprodutível ao reexecutar
        return items

    if t == "relacionar_colunas":
        n = len(q.pares)
        letters = list(string.ascii_uppercase[:n])
        concept_lines = "\n".join(f"*{L}: {p.conceito}*" for L, p in zip(letters, q.pares))
        full = f"{title}\n\n{concept_lines}"
        rows = []
        for L, p in zip(letters, q.pares):
            rows.append({
                "required": required,
                "rowQuestion": {"title": p.nome},
                "grading": {"pointValue": int(pts[t]), "correctAnswers": {"answers": [{"value": L}]}},
            })
        return [{"title": full, "questionGroupItem": {
            "questions": rows, "grid": {"columns": {"type": "RADIO", "options": [{"value": L} for L in letters]}}}}]

    raise ValueError(f"tipo desconhecido: {t}")


def strip_grid_grading(items: list[dict]) -> list[dict]:
    out = copy.deepcopy(items)
    for it in out:
        for sq in it.get("questionGroupItem", {}).get("questions", []):
            sq.pop("grading", None)
    return out


def has_grid_grading(items: list[dict]) -> bool:
    return any("grading" in sq for it in items for sq in it.get("questionGroupItem", {}).get("questions", []))


def forms_lint(items: list[dict]) -> list[str]:
    """Verificação do payload final (barata, local). Erros indicam ruído de formatação a corrigir."""
    errs: list[str] = []
    if not items:
        return ["nenhum item gerado"]
    for n, it in enumerate(items, 1):
        ref = f"item {n}"
        title = it.get("title", "")
        if not title.strip():
            errs.append(f"{ref}: título vazio")
        for label in ("ENUNCIADO:", "EXPLICAÇÃO:", "ALTERNATIVAS:", "AFIRMAÇÃO VERDADEIRA:", "AFIRMAÇÃO FALSA:"):
            if label.lower() in title.lower():
                errs.append(f"{ref}: rótulo '{label}' presente no título")
        if len(title) > 4000:
            errs.append(f"{ref}: título muito longo ({len(title)} caracteres)")
        if "questionItem" in it:
            qq = it["questionItem"]["question"]
            opts = [o["value"] for o in qq["choiceQuestion"]["options"]]
            if any(not o.strip() for o in opts):
                errs.append(f"{ref}: opção vazia")
            if len({o.strip().lower() for o in opts}) != len(opts):
                errs.append(f"{ref}: opções duplicadas")
            if len(opts) > 200:
                errs.append(f"{ref}: opções demais")
            corr = [a["value"] for a in qq.get("grading", {}).get("correctAnswers", {}).get("answers", [])]
            if not corr or any(c not in opts for c in corr):
                errs.append(f"{ref}: resposta correta fora da lista de opções")
            for o in opts:
                for label in ("ALTERNATIVA", "AFIRMAÇÃO", "EXPLICAÇÃO"):
                    if o.strip().upper().startswith(label + ":"):
                        errs.append(f"{ref}: opção com rótulo '{label}:'")
        elif "questionGroupItem" in it:
            g = it["questionGroupItem"]
            rows = [r["rowQuestion"]["title"] for r in g["questions"]]
            cols = [o["value"] for o in g["grid"]["columns"]["options"]]
            if not rows or any(not r.strip() for r in rows):
                errs.append(f"{ref}: linha da grade vazia")
            if len({r.strip().lower() for r in rows}) != len(rows):
                errs.append(f"{ref}: linhas duplicadas na grade")
            if len(set(cols)) != len(cols):
                errs.append(f"{ref}: colunas duplicadas")
            for r in g["questions"]:
                for a in r.get("grading", {}).get("correctAnswers", {}).get("answers", []):
                    if a["value"] not in cols:
                        errs.append(f"{ref}: gabarito fora das colunas")
    return errs
