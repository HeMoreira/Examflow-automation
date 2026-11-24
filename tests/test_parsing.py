"""Funções puras extraídas do grafo: leitura da questão e do veredito do revisor."""
import json

import pytest

from examflow.compose import to_json
from examflow.fakes import sample_question
from examflow.models import TIPOS, QuestionData, question_fields
from examflow.parsing import judge_verdict, parse_question_text, read_verdict


def verdict(ver, problemas=(), fb=""):
    return {"veredito": ver, "problemas": list(problemas), "feedback": fb}


def test_read_verdict_json_and_textual_fallback():
    v = read_verdict('{"veredito": "REPROVADO", "problemas": [{"gravidade": "alta", "campo": "x"}], "feedback": "f"}')
    assert v["veredito"] == "REPROVADO" and len(v["problemas"]) == 1
    assert read_verdict("Análise... Veredito: APROVADA")["veredito"] == "APROVADO"
    assert read_verdict("primeiro REPROVADO, depois APROVADO")["veredito"] == "APROVADO"   # vale o último citado
    assert read_verdict("sem veredito nenhum") is None


def test_read_verdict_ignores_non_dict_problems():
    v = read_verdict('{"veredito": "APROVADO", "problemas": ["solto", {"gravidade": "baixa"}]}')
    assert v["problemas"] == [{"gravidade": "baixa"}]


def test_judge_approved_with_high_problem_is_rejected():
    ok, fb = judge_verdict(verdict("APROVADO", [{"gravidade": "alta", "campo": "c", "descricao": "d"}]))
    assert not ok and "c: d" in fb


def test_judge_rejected_with_only_low_problems_passes():
    assert judge_verdict(verdict("REPROVADO", [{"gravidade": "baixa"}])) == (True, "")


def test_judge_accepts_accented_severity_and_builds_feedback():
    ok, fb = judge_verdict(verdict("REPROVADO", [{"gravidade": "Média", "campo": "alt", "descricao": "ambígua"}], "Geral"))
    assert not ok and fb.startswith("Geral") and "Problemas apontados" in fb and "alt: ambígua" in fb


def test_judge_rejected_without_details_gets_a_default_message_and_is_capped():
    ok, fb = judge_verdict(verdict("REPROVADO"))
    assert not ok and "sem detalhar" in fb
    assert len(judge_verdict(verdict("REPROVADO", [], "x" * 5000))[1]) <= 1100


@pytest.mark.parametrize("tipo", TIPOS)
def test_parse_question_text_roundtrip(tipo):
    q = parse_question_text(json.dumps(sample_question(tipo)), tipo)
    assert isinstance(q, QuestionData) and q.tipo == tipo


def test_parse_question_text_reports_why_it_failed():
    errors = []
    assert parse_question_text("isto não é JSON", "multipla_escolha", errors) is None and errors
    cut = json.dumps(sample_question("multipla_escolha"))[:-30]
    errors = []
    assert parse_question_text(cut, "multipla_escolha", errors) is None and errors


@pytest.mark.parametrize("tipo", TIPOS)
def test_compact_json_keeps_only_the_fields_of_the_type(tipo):
    q = parse_question_text(json.dumps(sample_question(tipo)), tipo)
    keys = set(json.loads(to_json(q, compact=True)))
    assert keys <= set(question_fields(tipo)) and {"enunciado_contexto", "tipo"} <= keys
    assert len(keys) < len(json.loads(to_json(q)))   # os campos vazios dos outros tipos saíram
