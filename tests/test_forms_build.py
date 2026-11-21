from examflow.fakes import sample_question
from examflow.forms_build import build_items, forms_lint, sanitize_forms_text
from examflow.models import normalize_question


def question(tipo):
    return normalize_question(sample_question(tipo), tipo)


def test_forms_layer_sanitizes_text_without_mutating_domain_question():
    q = question("multipla_escolha")
    q.enunciado_contexto = "Contexto\r\ncom quebra\t e \u200b caractere"
    before = q.model_dump()
    item = build_items(q, "test-id")[0]
    assert q.model_dump() == before
    assert item["title"] == "Contexto com quebra e caractere"
    assert "\n" not in item["title"]
    assert "\n" not in item["questionItem"]["question"]["choiceQuestion"]["options"][0]["value"]
    assert not forms_lint([item])


def test_multiple_choice_and_checkbox_semantic_fields_and_flags():
    mc = build_items(question("multipla_escolha"), "q1")[0]
    qmc = mc["questionItem"]["question"]
    assert mc["title"] == question("multipla_escolha").enunciado_contexto
    assert mc["description"] == question("multipla_escolha").enunciado_instrucao
    assert qmc["required"] is False
    assert qmc["choiceQuestion"]["shuffle"] is True

    ms = build_items(question("selecao_multipla"), "q2")[0]
    qms = ms["questionItem"]["question"]
    assert qms["required"] is False
    assert qms["choiceQuestion"]["shuffle"] is True


def test_true_false_statement_quoted_without_markdown_and_not_required():
    items = build_items(question("verdadeiro_falso"), "q3")
    assert len(items) == 2
    q = items[0]["questionItem"]["question"]
    assert q["required"] is False
    assert q["choiceQuestion"].get("shuffle") is not True
    assert '"' in items[0]["description"]
    statement = items[0]["description"].split("\n\n", 1)[1]
    assert statement.startswith('"') and statement.endswith('"')
    assert "**" not in statement and "*" not in statement


def test_matching_grid_displays_lettered_concepts_and_shuffles():
    item = build_items(question("relacionar_colunas"), "q4")[0]
    grid = item["questionGroupItem"]["grid"]
    assert grid["shuffleQuestions"] is True
    assert [o["value"] for o in grid["columns"]["options"]] == ["A", "B", "C", "D"]
    assert "A: Agrupa texto em um parágrafo." in item["description"]
    assert "*A:" not in item["description"]
    assert "**A:" not in item["description"]
    assert all(row["required"] is False for row in item["questionGroupItem"]["questions"])
    assert not forms_lint([item])


def test_ordering_question_is_reference_only_and_warning_precedes_context():
    item = build_items(question("ordenar_elementos"), "q5")[0]
    q = item["questionItem"]["question"]
    assert item["title"].startswith('**IGNORE ESSA QUESTÃO:** O tipo de questão "ordenar elementos"')
    assert item["title"].endswith(question("ordenar_elementos").enunciado_contexto)
    assert q["required"] is False
    assert "grading" not in q
    assert q["choiceQuestion"].get("shuffle") is not True
    assert not forms_lint([item])


def test_sanitizer_preserves_markdown_and_paragraphs_only_where_allowed():
    assert sanitize_forms_text("  **bold**\r\n\r\n*italic*  ", multiline=True) == "**bold**\n\n*italic*"
    assert sanitize_forms_text("one\n two\t three") == "one two three"
