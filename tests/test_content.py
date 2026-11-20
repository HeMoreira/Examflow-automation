import pytest
from examflow.fakes import bad_question, sample_question
from examflow.forms_build import build_items, forms_lint, has_grid_grading, strip_grid_grading
from examflow.lint import lint_question
from examflow.models import TIPOS, QuestionFormatError, normalize_question, norm_tipo


@pytest.mark.parametrize("t", TIPOS)
def test_samples_pass_lint(t):
    q = normalize_question(sample_question(t), t)
    assert not lint_question(q).errors


@pytest.mark.parametrize("t", TIPOS)
def test_bad_fails_lint(t):
    q = normalize_question(bad_question(t), t)
    assert lint_question(q).errors


def test_tipo_aliases():
    assert norm_tipo("Seleção Múltipla") == "selecao_multipla"
    assert norm_tipo("Relacionar Pares") == "relacionar_colunas"
    assert norm_tipo("Verdadeiro ou Falso") == "verdadeiro_falso"


def test_missing_fields_rejected():
    d = sample_question("multipla_escolha")
    d.pop("alternativa_correta")
    with pytest.raises(QuestionFormatError):
        normalize_question(d, "multipla_escolha")


def test_alias_fields():
    d = sample_question("multipla_escolha")
    d["resposta_correta"] = d.pop("alternativa_correta")
    assert normalize_question(d, "multipla_escolha").alternativa_correta


def test_build_each_type():
    pts = {"multipla_escolha": 2, "selecao_multipla": 2, "relacionar_colunas": 1, "ordenar_elementos": 0, "verdadeiro_falso": 1}
    for t in TIPOS:
        q = normalize_question(sample_question(t), t)
        items = build_items(q, "q001", pts)
        assert items and not forms_lint(items), (t, forms_lint(items))
        if t == "verdadeiro_falso":
            assert len(items) == 2
        if t == "ordenar_elementos":
            assert items[0]["title"].startswith("**IGNORE ESSA QUESTÃO:**")
            assert items[0]["questionItem"]["question"]["grading"]["pointValue"] == 0
        if t == "relacionar_colunas":
            assert has_grid_grading(items) and not has_grid_grading(strip_grid_grading(items))
