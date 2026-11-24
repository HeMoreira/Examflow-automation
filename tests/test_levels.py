"""Níveis de prova: cada nível escolhe o seu prompt de plano; nível sem prompt para cedo e com mensagem clara."""
import io

import pytest

from examflow.errors import ConfigError
from examflow.levels import LevelRegistry
from examflow.prompts import PromptStore, _fill

from conftest import EXAM

INTER = {**EXAM, "nome": "Prova Intermediária", "nivel": "Intermediário"}


def write_inter_prompt(env, text="PLANO-INTERMEDIARIO {{MATERIA}} / {{NIVEL}} / {{LISTA_SECOES}}"):
    (env.prompts_dir / "plan_intermediario.md").write_text(text, encoding="utf-8")


def test_level_names_ignore_case_and_accents():
    reg = LevelRegistry({"basico": {"plan_prompt": "plan_basico.md"}, "intermediario": {"plan_prompt": "x.md"}})
    assert reg.resolve("Básico").key == "basico"
    assert reg.resolve("BASICO").plan_prompt == "plan_basico.md"
    assert reg.resolve("Intermediário").plan_prompt == "x.md"


def test_unknown_level_is_an_error_not_a_silent_fallback():
    with pytest.raises(ConfigError, match="Avançado.*basico"):
        LevelRegistry().resolve("Avançado")


def test_level_without_plan_prompt_is_rejected():
    with pytest.raises(ConfigError, match="plan_prompt"):
        LevelRegistry({"basico": {}})


def test_config_without_levels_section_keeps_basic_working(env):
    del env.data["levels"]
    store = PromptStore(env.prompts_dir, LevelRegistry.from_cfg(env))
    assert "NÍVEL BÁSICO" in store.plan(EXAM)


def test_shipped_config_declares_both_levels(env):
    reg = LevelRegistry.from_cfg(env)
    assert [lv.key for lv in reg.all()] == ["basico", "intermediario"]


def test_plan_prompt_follows_level(env):
    write_inter_prompt(env)
    store = PromptStore(env.prompts_dir, LevelRegistry.from_cfg(env))
    basic, inter = store.plan(EXAM), store.plan(INTER)
    assert "NÍVEL BÁSICO" in basic and "PLANO-INTERMEDIARIO" not in basic
    assert inter == "PLANO-INTERMEDIARIO HTML / Intermediário / (não informado)"


def test_check_plan_rejects_unknown_fields(env):
    write_inter_prompt(env, "Plano {{MATERIA}} {{CAMPO_QUE_NAO_EXISTE}}")
    store = PromptStore(env.prompts_dir, LevelRegistry.from_cfg(env))
    with pytest.raises(ConfigError, match="CAMPO_QUE_NAO_EXISTE"):
        store.check_plan(INTER)


def test_unknown_level_in_exam_stops_the_run(make):
    d, R = make(exam={**EXAM, "nivel": "Avançado"})
    out = io.StringIO()
    R(out=out).run()
    assert d.chats.calls == [] and "Avançado" in out.getvalue()


def test_intermediate_exam_runs_end_to_end_with_its_own_plan_prompt(make, env):
    write_inter_prompt(env)
    d, R = make(exam=INTER)
    assert R().run()["por_status"] == {"PUBLISHED": 6}
    claude_prompts = [p for s, _, p in d.chats.prompts_sent if s == "claude"]
    assert len(claude_prompts) == 1 and claude_prompts[0].startswith("PLANO-INTERMEDIARIO HTML / Intermediário")


def test_basic_exam_still_uses_the_original_plan_prompt(make):
    d, R = make()
    R().run()
    claude_prompts = [p for s, _, p in d.chats.prompts_sent if s == "claude"]
    assert "NÍVEL BÁSICO" in claude_prompts[0]


def test_existing_plan_does_not_need_the_prompt_again(make, env):
    """Retomar uma prova cujo plano já foi salvo não exige o arquivo do prompt de plano."""
    write_inter_prompt(env)
    d, R = make(exam=INTER)
    R(limit=1).run()
    (env.prompts_dir / "plan_intermediario.md").unlink()
    d2, R2 = make(exam=INTER)  # mesma pasta de dados: o plano já está DONE
    assert R2().run()["por_status"] == {"PUBLISHED": 6}
    assert not [1 for s, _, _ in d2.chats.prompts_sent if s == "claude"]  # o Claude nem foi consultado de novo


def test_observacoes_lista_secoes_reaches_the_plan_prompt(env):
    """Os YAMLs de prova usam 'lista_secoes'; antes só 'lista_de_secoes' era lida e o campo era perdido."""
    store = PromptStore(env.prompts_dir, LevelRegistry.from_cfg(env))
    for key in ("lista_secoes", "lista_de_secoes"):
        prompt = store.plan({**EXAM, "observacoes": {key: "Estrutura; Texto"}})
        assert "Lista de seções: Estrutura; Texto" in prompt


def test_fill_is_single_pass():
    assert _fill("{{A}} e {{B}}", {"A": "{{B}}", "B": "x"}) == "{{B}} e x"
    assert _fill("{{DESCONHECIDO}}", {}) == "{{DESCONHECIDO}}"


def test_every_prompt_template_is_fully_filled(env):
    from examflow.models import TIPOS
    store = PromptStore(env.prompts_dir, LevelRegistry.from_cfg(env))
    spec = {"tema": "T", "observacoes": "O", "especificacoes": "E"}
    texts = [store.plan({**EXAM, "observacoes": {"outras": "x"}}), store.continue_message(),
             store.feedback_footer(2, "fb"), store.reformat_message("motivo"),
             store.repair("multipla_escolha", ["e"], "texto"), store.repair(None, [], "texto"),
             store.forms_fix(["e"], "{}")]
    for t in TIPOS:
        texts += [store.question(t, "HTML — Básico", spec, "obs"), store.validator(t, "HTML — Básico", spec, ["a"], "Q"),
                  store.rescue(t, "HTML — Básico", spec, "{}", ["f1", "f2"])]
    import re
    assert not [t[:40] for t in texts if re.search(r"\{\{[A-Z_]+\}\}", t)]
