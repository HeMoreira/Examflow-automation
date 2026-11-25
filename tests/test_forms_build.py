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
    assert item["title"] == f"Contexto com quebra e caractere\\n{q.enunciado_instrucao}"
    assert "\n" not in item["title"]
    assert "\n" not in item["questionItem"]["question"]["choiceQuestion"]["options"][0]["value"]
    assert not forms_lint([item])


def test_multiple_choice_and_checkbox_semantic_fields_and_flags():
    mc = build_items(question("multipla_escolha"), "q1")[0]
    qmc = mc["questionItem"]["question"]
    qmc_data = question("multipla_escolha")
    assert mc["title"] == f"{qmc_data.enunciado_contexto}\\n{qmc_data.enunciado_instrucao}"
    assert "description" not in mc
    assert qmc["required"] is False
    assert qmc["choiceQuestion"]["shuffle"] is True

    ms = build_items(question("selecao_multipla"), "q2")[0]
    qms = ms["questionItem"]["question"]
    assert "description" not in ms
    qms_data = question("selecao_multipla")
    assert ms["title"] == f"{qms_data.enunciado_contexto}\\n{qms_data.enunciado_instrucao}"
    assert qms["required"] is False
    assert qms["choiceQuestion"]["shuffle"] is True


def test_true_false_statement_quoted_without_markdown_and_not_required():
    items = build_items(question("verdadeiro_falso"), "q3")
    assert len(items) == 2
    q = items[0]["questionItem"]["question"]
    assert q["required"] is False
    assert q["choiceQuestion"].get("shuffle") is not True
    qdata = question("verdadeiro_falso")
    assert items[0]["title"] == f"{qdata.enunciado_contexto}\\n{qdata.enunciado_instrucao}"
    assert '"' in items[0]["description"]
    statement = items[0]["description"]
    assert statement.startswith('"') and statement.endswith('"')
    assert qdata.enunciado_instrucao not in statement
    assert "**" not in statement and "*" not in statement


def test_matching_grid_displays_lettered_concepts_and_shuffles():
    item = build_items(question("relacionar_colunas"), "q4")[0]
    grid = item["questionGroupItem"]["grid"]
    assert grid["shuffleQuestions"] is True
    assert [o["value"] for o in grid["columns"]["options"]] == ["A", "B", "C", "D"]
    qdata = question("relacionar_colunas")
    assert item["title"] == f"{qdata.enunciado_contexto}\\n{qdata.enunciado_instrucao}"
    assert "A: Agrupa texto em um parágrafo." in item["description"]
    assert qdata.enunciado_instrucao not in item["description"]
    assert "*A:" not in item["description"]
    assert "**A:" not in item["description"]
    assert all(row["required"] is False for row in item["questionGroupItem"]["questions"])
    assert not forms_lint([item])


def test_ordering_question_is_reference_only_and_warning_precedes_context():
    item = build_items(question("ordenar_elementos"), "q5")[0]
    q = item["questionItem"]["question"]
    assert item["title"].startswith('**IGNORE ESSA QUESTÃO:** O tipo de questão "ordenar elementos"')
    qdata = question("ordenar_elementos")
    assert item["title"].endswith(f"{qdata.enunciado_contexto}\\n{qdata.enunciado_instrucao}")
    assert "description" not in item
    assert q["required"] is False
    assert "grading" not in q
    assert q["choiceQuestion"].get("shuffle") is not True
    assert not forms_lint([item])


def test_sanitizer_preserves_markdown_and_paragraphs_only_where_allowed():
    assert sanitize_forms_text("  **bold**\r\n\r\n*italic*  ", multiline=True) == "**bold**\n\n*italic*"
    assert sanitize_forms_text("one\n two\t three") == "one two three"


def test_question_title_uses_literal_newline_marker_without_actual_line_break():
    for tipo in ("multipla_escolha", "selecao_multipla", "verdadeiro_falso", "relacionar_colunas", "ordenar_elementos"):
        items = build_items(question(tipo), f"marker-{tipo}")
        for item in items:
            assert r"\n" in item["title"]
            assert "\n" not in item["title"]
            assert "\r" not in item["title"]
