"""Transforma questões canônicas em itens Google Forms e valida sua formatação localmente, sem rede."""
from __future__ import annotations

import copy
import random
import re
import string
import unicodedata
from typing import Any

from .models import QuestionData

DEFAULT_POINTS = {
    "multipla_escolha": 2,
    "selecao_multipla": 2,
    "verdadeiro_falso": 1,
    "relacionar_colunas": 1,
    "ordenar_elementos": 0,
}

IGNORE_PREFIX = '**IGNORE ESSA QUESTÃO:** O tipo de questão "ordenar elementos" não é suportado pelo google forms.'
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")


def sanitize_forms_text(value: str | None, *, multiline: bool = False) -> str:
    """Sanitiza exclusivamente texto destinado à Forms API.

    Títulos/opções ficam em uma linha; descrições e feedback preservam parágrafos.
    Markdown é mantido intencionalmente para estilização manual posterior.
    """
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text).replace("\u200b", "").replace("\ufeff", "")
    text = text.replace("\t", " ")
    if multiline:
        lines = [re.sub(r"[ \u00a0]+", " ", line).strip() for line in text.split("\n")]
        text = "\n".join(lines)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    else:
        text = re.sub(r"\s+", " ", text).strip()
    return text


def _question_title(context: str, instruction: str) -> str:
    """Mantém os dois parágrafos no título e marca a quebra para formatação manual."""
    parts = [sanitize_forms_text(x) for x in (context, instruction) if x]
    return r"\n".join(parts)


def _description(extra: str = "") -> str:
    """Monta somente conteúdos complementares que pertencem à descrição do Forms."""
    return sanitize_forms_text(extra, multiline=True) if extra else ""


def _grading(points: int, correct: list[str], feedback: str | None) -> dict:
    g: dict[str, Any] = {
        "pointValue": int(points),
        "correctAnswers": {"answers": [{"value": sanitize_forms_text(c)} for c in correct]},
    }
    feedback = sanitize_forms_text(feedback, multiline=True)
    if feedback:
        g["whenRight"] = {"text": feedback}
        g["whenWrong"] = {"text": feedback}
    return g


def _choice_item(title: str, description: str, kind: str, options: list[str], correct: list[str], points: int,
                 feedback: str | None, shuffle: bool, required: bool = False, grading: bool = True) -> dict:
    opts = [sanitize_forms_text(o) for o in options]
    cq: dict[str, Any] = {"type": kind, "options": [{"value": o} for o in opts]}
    if shuffle and kind in ("RADIO", "CHECKBOX"):
        cq["shuffle"] = True
    question: dict[str, Any] = {"required": bool(required), "choiceQuestion": cq}
    if grading:
        question["grading"] = _grading(points, correct, feedback)
    item: dict[str, Any] = {
        "title": sanitize_forms_text(title),
        "questionItem": {"question": question},
    }
    description = sanitize_forms_text(description, multiline=True)
    if description:
        item["description"] = description
    return item


def build_items(q: QuestionData, qid: str, points: dict | None = None, required: bool = False,
                shuffle: bool = True, shuffle_grid_rows: bool = True) -> list[dict]:
    """Transforma a questão para o formato Forms sem alterar o objeto de domínio."""
    pts = {**DEFAULT_POINTS, **(points or {})}
    context = sanitize_forms_text(q.enunciado_contexto)
    instruction = sanitize_forms_text(q.enunciado_instrucao)
    title = _question_title(context, instruction)
    fb = sanitize_forms_text("\n\n".join(p for p in (q.explicacao_corpo1, q.explicacao_corpo2) if p), multiline=True)
    t = q.tipo

    if t == "multipla_escolha":
        opts = [q.alternativa_correta or "", *q.alternativas_incorretas]
        return [_choice_item(title, "", "RADIO", opts, [opts[0]], pts[t], fb, shuffle, required)]

    if t == "selecao_multipla":
        opts = [*q.afirmacoes_corretas, *q.afirmacoes_incorretas]
        return [_choice_item(title, "", "CHECKBOX", opts, list(q.afirmacoes_corretas),
                             pts[t], fb, shuffle, required)]

    if t == "ordenar_elementos":
        # Item de referência para conversão manual: sem obrigatoriedade, embaralhamento ou avaliação.
        ordering_title = f"{IGNORE_PREFIX} {title}" if title else IGNORE_PREFIX
        return [_choice_item(ordering_title, "", "DROP_DOWN", list(q.elementos), [], 0, None,
                             False, required, grading=False)]

    if t == "verdadeiro_falso":
        items = []
        for stmt, correct in ((q.afirmacao_verdadeira or "", "Verdadeiro"),
                             (q.afirmacao_falsa or "", "Falso")):
            extra = f'"{sanitize_forms_text(stmt)}"'
            desc = _description(extra)
            items.append(_choice_item(title, desc, "RADIO", ["Verdadeiro", "Falso"],
                                     [correct], pts[t], fb, False, required))
        random.Random(qid).shuffle(items)  # estável ao retomar a publicação
        return items

    if t == "relacionar_colunas":
        letters = list(string.ascii_uppercase[:len(q.pares)])
        concepts = "\n".join(f"{letter}: {sanitize_forms_text(pair.conceito)}"
                            for letter, pair in zip(letters, q.pares))
        description = _description(concepts)
        rows = [{
            "required": bool(required),
            "rowQuestion": {"title": sanitize_forms_text(pair.nome)},
            "grading": {"pointValue": int(pts[t]), "correctAnswers": {"answers": [{"value": letter}]}}
        } for letter, pair in zip(letters, q.pares)]
        group: dict[str, Any] = {
            "questions": rows,
            "grid": {
                "columns": {
                    "type": "RADIO",
                    "options": [
                        {"value": letter}
                        for letter in letters
                    ],
                },
                "shuffleQuestions": bool(shuffle_grid_rows),
            },
        }
        item = {"title": title, "questionGroupItem": group}
        if description:
            item["description"] = description
        return [item]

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
    """Validação local de payloads antes de enviar à API."""
    errs: list[str] = []
    if not items:
        return ["nenhum item gerado"]
    for n, it in enumerate(items, 1):
        ref = f"item {n}"
        title = it.get("title", "")
        description = it.get("description", "")
        if not isinstance(title, str) or not title.strip():
            errs.append(f"{ref}: título vazio ou inválido")
        if "\n" in title or "\r" in title:
            errs.append(f"{ref}: título contém quebra de linha")
        if len(title) > 4000:
            errs.append(f"{ref}: título muito longo ({len(title)} caracteres)")
        if not isinstance(description, str):
            errs.append(f"{ref}: descrição não é texto")
        if "questionItem" in it:
            qq = it["questionItem"].get("question", {})
            cq = qq.get("choiceQuestion", {})
            opts = [o.get("value", "") for o in cq.get("options", [])]
            if any(not isinstance(o, str) or not o.strip() for o in opts):
                errs.append(f"{ref}: opção vazia ou inválida")
            if any("\n" in o or "\r" in o for o in opts if isinstance(o, str)):
                errs.append(f"{ref}: opção contém quebra de linha")
            if len({o.strip().casefold() for o in opts if isinstance(o, str)}) != len(opts):
                errs.append(f"{ref}: opções duplicadas")
            if len(opts) > 200:
                errs.append(f"{ref}: opções demais")
            grading = qq.get("grading")
            if grading:
                corr = [a.get("value") for a in grading.get("correctAnswers", {}).get("answers", [])]
                if not corr or any(c not in opts for c in corr):
                    errs.append(f"{ref}: resposta correta fora da lista de opções")
        elif "questionGroupItem" in it:
            g = it["questionGroupItem"]
            rows = [r.get("rowQuestion", {}).get("title", "") for r in g.get("questions", [])]
            cols = [o.get("value", "") for o in g.get("grid", {}).get("columns", {}).get("options", [])]
            if not rows or any(not r.strip() for r in rows):
                errs.append(f"{ref}: linha da grade vazia")
            if any("\n" in r or "\r" in r for r in rows):
                errs.append(f"{ref}: linha contém quebra de linha")
            if len({r.strip().casefold() for r in rows}) != len(rows):
                errs.append(f"{ref}: linhas duplicadas na grade")
            if not cols or len(set(cols)) != len(cols):
                errs.append(f"{ref}: colunas vazias ou duplicadas")
            for r in g.get("questions", []):
                for a in r.get("grading", {}).get("correctAnswers", {}).get("answers", []):
                    if a.get("value") not in cols:
                        errs.append(f"{ref}: gabarito fora das colunas")
    return errs
