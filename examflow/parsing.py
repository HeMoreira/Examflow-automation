"""Leitura das respostas dos chats (funções puras, sem rede): a questão e o veredito do revisor."""
from __future__ import annotations

import re

from .jsonx import JSONExtractError, loads_lenient, looks_cut_off
from .models import QuestionData, QuestionFormatError, normalize_question
from .util import norm_text, truncate

QUESTION_KEYS = ("enunciado_contexto", "enunciado_instrucao", "tipo")
VERDICT_KEYS = ("veredito", "problemas", "feedback")


def parse_question_text(text: str, tipo: str, errors: list[str] | None = None) -> QuestionData | None:
    """Texto do chat -> QuestionData, ou None (os motivos são acrescentados em `errors`)."""
    errors = errors if errors is not None else []
    try:
        res = loads_lenient(text, "object", QUESTION_KEYS)
    except JSONExtractError as e:
        errors.append(str(e))
        return None
    if res.truncated and looks_cut_off(text):
        errors.append("a resposta parece ter sido cortada no meio (JSON incompleto)")
        return None
    try:
        return normalize_question(res.obj, tipo)
    except QuestionFormatError as e:
        errors.extend(e.problems)
    except Exception as e:  # noqa: BLE001
        errors.append(f"estrutura inesperada: {e}")
    return None


def read_verdict(raw: str) -> dict | None:
    """Resposta do revisor -> {'veredito', 'problemas', 'feedback'}; None se nem o texto indicar um veredito."""
    try:
        res = loads_lenient(raw, "object", VERDICT_KEYS)
        o = {norm_text(k).replace(" ", "_"): v for k, v in res.obj.items()}
        ver = str(o.get("veredito", "")).upper()
        if "APROV" in ver or "REPROV" in ver:
            return {"veredito": "REPROVADO" if "REPROV" in ver else "APROVADO",
                    "problemas": [p for p in (o.get("problemas") or []) if isinstance(p, dict)],
                    "feedback": str(o.get("feedback") or "")}
    except JSONExtractError:
        pass
    hits = re.findall(r"\b(REPROVAD[OA]|APROVAD[OA])\b", raw.upper())  # fallback textual: o último veredito citado
    if hits:
        return {"veredito": "REPROVADO" if hits[-1].startswith("REPROV") else "APROVADO", "problemas": [],
                "feedback": truncate(re.sub(r"\s+", " ", raw), 600)}
    return None


def _severity(problem: dict) -> str:
    return str(problem.get("gravidade", "")).lower().replace("é", "e")


def judge_verdict(verdict: dict) -> tuple[bool, str]:
    """Decide se a questão passa. Devolve (aprovada, feedback para o ChatGPT; vazio quando aprovada).

    Aprovado com problema 'alta' reprova; reprovado só com problemas 'baixa' não bloqueia."""
    problems = verdict["problemas"]
    blocking = [p for p in problems if _severity(p) in ("alta", "media")]
    if verdict["veredito"] == "APROVADO":
        approved = not any(_severity(p) == "alta" for p in problems)
    else:
        approved = bool(problems) and not blocking
    if approved:
        return True, ""
    lines = [f"- {p.get('campo', '')}: {p.get('descricao', '')}".strip() for p in blocking]
    fb = (verdict["feedback"].strip() + ("\nProblemas apontados:\n" + "\n".join(lines) if lines else "")).strip()
    return False, truncate(fb or "O revisor reprovou a questão sem detalhar; revise todas as regras com atenção.", 1100)
