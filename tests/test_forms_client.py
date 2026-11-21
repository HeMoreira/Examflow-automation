from examflow.fakes import FakeForms


def test_publish_second_section_preserves_template_base_items():
    forms = FakeForms()
    sections = ["Seção base", "Segunda seção", "Terceira seção"]
    base_items = [
        {"title": sections[0], "textItem": {}, "itemId": "base-marker"},
        *[{
            "title": f"Questão base {n}",
            "questionItem": {"question": {"required": False}},
            "itemId": f"base-q{n}",
        } for n in range(1, 5)],
    ]
    forms.forms["template-copy"] = {
        "formId": "template-copy", "info": {"title": "Template copy"},
        "items": base_items.copy(), "settings": {"quizSettings": {"isQuiz": True}},
    }
    question = {
        "title": "Contexto da questão",
        "description": "Instrução da questão",
        "questionItem": {"question": {
            "required": False,
            "choiceQuestion": {"type": "RADIO", "options": [{"value": "A"}, {"value": "B"}], "shuffle": True},
        }},
    }

    result = forms.publish("template-copy", sections[1], 1, sections, [question], [], None)
    items = forms.forms["template-copy"]["items"]

    assert len(result.item_ids) == 1
    assert items[:5] == base_items
    assert items[5]["title"] == sections[1] and "pageBreakItem" in items[5]
    assert items[6]["title"] == question["title"]
    assert items[6]["description"] == question["description"]
    assert items[6]["questionItem"]["question"]["required"] is False


def test_publish_grid_grading_fallback_is_narrow_and_warns():
    forms = FakeForms()
    forms.ensure_exam_form("test", None)
    forms.reject_grid_grading = True
    grid_item = {
        "title": "Relacionar",
        "questionGroupItem": {
            "questions": [{"required": False, "rowQuestion": {"title": "Linha"},
                           "grading": {"pointValue": 1, "correctAnswers": {"answers": [{"value": "A"}]}}}],
            "grid": {"columns": {"type": "RADIO", "options": [{"value": "A"}]}, "shuffleQuestions": True},
        },
    }
    result = forms.publish("form1", "Seção 2", 1, ["Seção 1", "Seção 2"], [grid_item], [], None)
    created = forms.forms["form1"]["items"][-1]
    assert result.item_ids
    assert result.warnings and "marque o gabarito manualmente" in result.warnings[0]
    assert "grading" not in created["questionGroupItem"]["questions"][0]
    assert created["questionGroupItem"]["grid"]["shuffleQuestions"] is True


def test_grid_fallback_does_not_mask_unrelated_api_rejection():
    from examflow.errors import FormsRejected

    class RejectUnrelated(FakeForms):
        def _batch(self, form_id, requests):
            if any("questionGroupItem" in r.get("createItem", {}).get("item", {}) for r in requests):
                raise FormsRejected("invalid item title")
            return super()._batch(form_id, requests)

    forms = RejectUnrelated()
    forms.ensure_exam_form("test", None)
    grid_item = {
        "title": "Relacionar",
        "questionGroupItem": {
            "questions": [{"rowQuestion": {"title": "Linha"},
                           "grading": {"pointValue": 1, "correctAnswers": {"answers": [{"value": "A"}]}}}],
            "grid": {"columns": {"type": "RADIO", "options": [{"value": "A"}]}}
        },
    }
    try:
        forms.publish("form1", "Seção 2", 1, ["Seção 1", "Seção 2"], [grid_item], [], None)
    except FormsRejected as exc:
        assert "invalid item title" in str(exc)
    else:
        raise AssertionError("rejeição não relacionada a grading deve ser propagada")
