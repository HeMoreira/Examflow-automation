"""Resgate pela API Gemini: após N reprovações seguidas do revisor, UMA tentativa de correção antes de pular a questão."""
import json
from types import SimpleNamespace

import pytest

from examflow.errors import GeminiError, PauseUntil
from examflow.flow_common import gemini_assist
from examflow.gemini_api import GeminiAPI
from examflow.quota import QuotaManager


def question(d):
    return d.db.question(1, "q001")


def only_q001(R, d):
    """Roda só a q001 e devolve o status final dela."""
    R(only={"q001"}).run()
    return question(d)["status"]


# ------------------------------------------------------------------ no grafo
def test_three_rejections_then_rescue_approved_is_published(make):
    d, R = make({"q001": {"reject": 3}})
    st = only_q001(R, d)
    q = question(d)
    assert st == "PUBLISHED"
    assert d.chats.gen_count["q001"] == 3 and d.chats.val_count["q001"] == 4   # 3 versões do ChatGPT + 1 do resgate
    assert d.gemini.rescues == 1
    assert "[resgatado]" in q["final"]["enunciado_contexto"]
    assert "API Gemini" in q["notes"]                                           # fica visível no `status`
    assert len(d.gemini.last_rescue["feedbacks"]) == 3                          # recebeu os 3 feedbacks do revisor
    assert "enunciado_contexto" in d.gemini.last_rescue["question_json"]
    assert "pares" not in d.gemini.last_rescue["question_json"]                 # JSON compacto: só campos do tipo


def test_rescue_rejected_skips_the_question_like_before(make):
    d, R = make({"q001": {"reject": 99}})
    st = only_q001(R, d)
    assert st == "NEEDS_REVIEW"
    assert d.gemini.rescues == 1                                                # uma única tentativa
    assert d.chats.gen_count["q001"] == 3 and d.chats.val_count["q001"] == 4    # sem 4ª versão do ChatGPT
    inc = d.db.incidents(True)
    assert [i["kind"] for i in inc] == ["LOOP_EXCEEDED"] and "API Gemini" in inc[0]["message"]


def test_no_api_quota_keeps_the_original_behaviour(make):
    d, R = make({"q001": {"reject": 99}})
    d.gemini.rescue_available = False
    st = only_q001(R, d)
    assert st == "NEEDS_REVIEW"
    assert d.gemini.rescues == 0
    assert d.chats.gen_count["q001"] == 4 and d.chats.val_count["q001"] == 4    # 4 tentativas, como antes
    assert "limite de 4 tentativas" in d.db.incidents(True)[0]["message"]


def test_rescue_can_be_disabled_in_config(make):
    d, R = make({"q001": {"reject": 99}})
    d.cfg.data["flow"]["gemini_rescue_after"] = 0
    only_q001(R, d)
    assert d.gemini.rescues == 0 and d.chats.gen_count["q001"] == 4


def test_fewer_than_three_rejections_never_call_the_api(make):
    d, R = make({"q001": {"reject": 2}})
    st = only_q001(R, d)
    assert st == "PUBLISHED" and d.gemini.rescues == 0
    assert d.chats.gen_count["q001"] == 3 and "API Gemini" not in (question(d)["notes"] or "")


def test_threshold_is_configurable(make):
    d, R = make({"q001": {"reject": 1}})
    d.cfg.data["flow"]["gemini_rescue_after"] = 1
    only_q001(R, d)
    assert d.gemini.rescues == 1 and d.chats.gen_count["q001"] == 1


@pytest.mark.parametrize("mode", ["garbage", "bad"])
def test_unusable_rescue_falls_back_to_the_normal_loop(make, mode):
    """Resposta ilegível ou que viola o lint: descartada; a 4ª tentativa normal do ChatGPT continua valendo."""
    d, R = make({"q001": {"reject": 3}})
    d.gemini.rescue_mode = mode
    st = only_q001(R, d)
    assert st == "PUBLISHED"
    assert d.gemini.rescues == 1 and d.chats.gen_count["q001"] == 4
    assert "API Gemini" not in (question(d)["notes"] or "")
    assert "[resgatado]" not in json.dumps(question(d)["final"])


def test_lint_failures_alone_do_not_trigger_the_rescue(make):
    d, R = make({"q001": {"bad_first": True}})
    only_q001(R, d)
    assert d.gemini.rescues == 0


def test_human_retry_resets_the_rescue_for_the_next_round(make):
    d, R = make({"q001": {"reject": 99}})
    d.cfg.data["flow"]["on_exceed"] = "human"
    only_q001(R, d)
    inc = d.db.incidents(True)
    assert d.gemini.rescues == 1 and [i["kind"] for i in inc] == ["LOOP_EXCEEDED"]
    d.human.resolve(inc[0]["id"], "retry")
    only_q001(R, d)
    assert d.gemini.rescues == 2          # contadores zerados: a nova rodada tem direito ao seu resgate


def test_other_questions_are_not_affected_by_a_rescue(make):
    d, R = make({"q002": {"reject": 3}})
    s = R().run()
    assert s["por_status"] == {"PUBLISHED": 6} and d.gemini.rescues == 1


# ------------------------------------------------------------------ gemini_assist
def deps_stub(configured=True):
    events, lines = [], []
    db = SimpleNamespace(log=lambda *a: events.append(a))
    d = SimpleNamespace(gemini=SimpleNamespace(configured=configured), db=db, echo=lines.append)
    d.lines = lines
    return d, events


def test_gemini_assist_returns_text_or_none_never_raises():
    d, events = deps_stub()
    assert gemini_assist(d, {}, "x", lambda: "ok") == "ok"

    def quota():
        raise PauseUntil(1.0, "cota")

    def broken():
        raise GeminiError("falhou")

    assert gemini_assist(d, {}, "resgate", quota) is None
    assert gemini_assist(d, {}, "resgate", broken) is None
    assert [e[2] for e in events] == ["quota", "warn"]
    off, _ = deps_stub(configured=False)
    assert gemini_assist(off, {}, "x", lambda: "nunca chamado") is None


# ------------------------------------------------------------------ GeminiAPI real, cliente falso
class FakeClient:
    def __init__(self, text='{"ok": true}'):
        self.text, self.calls = text, []
        self.models = SimpleNamespace(generate_content=self._gen)

    def _gen(self, model, contents, config):
        self.calls.append((model, contents))
        return SimpleNamespace(text=self.text)


@pytest.fixture
def api(make, env):
    d, _ = make()
    client = FakeClient()
    return GeminiAPI(env, d.db, QuotaManager(d.db, env), d.prompts, client=client), client, d


SPEC = {"tema": "DOCTYPE", "observacoes": "", "especificacoes": ""}


def test_rescue_prompt_has_question_feedbacks_and_rules(api):
    g, client, _ = api
    g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, '{"q": "ULTIMA-VERSAO"}', ["FB-UM", "FB-DOIS"])
    model, prompt = client.calls[0]
    assert "ULTIMA-VERSAO" in prompt and "1. FB-UM" in prompt and "2. FB-DOIS" in prompt
    assert "DOCTYPE" in prompt and "reprovada pelo revisor 2 vezes" in prompt
    assert "{{" not in prompt


def test_rescue_uses_the_rescue_tier_and_is_cached(api, env):
    g, client, d = api
    first_rescue_model = env.get("gemini.tiers.rescue")[0]["model"]
    a = g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["fb"])
    b = g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["fb"])
    assert a == b and len(client.calls) == 1 and client.calls[0][0] == first_rescue_model
    assert d.db.quota_count(first_rescue_model, __import__("examflow.util", fromlist=["x"]).pacific_day()) == 1
    g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["outro feedback"])
    assert len(client.calls) == 2                 # entrada diferente: nova chamada


def test_rescue_falls_back_to_simple_tier_when_not_configured(make, env):
    del env.data["gemini"]["tiers"]["rescue"]
    d, _ = make()
    client = FakeClient()
    g = GeminiAPI(env, d.db, QuotaManager(d.db, env), d.prompts, client=client)
    g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["fb"])
    assert client.calls[0][0] == env.get("gemini.tiers.simple")[0]["model"]


def test_can_rescue_follows_configuration_and_quota(api, env, monkeypatch):
    g, _, d = api
    assert g.can_rescue()
    for spec in env.get("gemini.tiers.rescue"):
        g.quota.block_model(spec["model"], 3600, "teste")
    assert not g.can_rescue()                                        # cota esgotada: nem tenta
    with pytest.raises(PauseUntil):
        g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["fb"])
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    unconfigured = GeminiAPI(env, d.db, g.quota, d.prompts)
    assert not unconfigured.can_rescue()


# ------------------------------------------------------------------ última chance antes de QUALQUER pulo
def test_repeated_feedback_gets_a_rescue_before_the_skip(make):
    """O caso comum em produção: o revisor repete o mesmo feedback na 2ª reprovação (antes pulava sem usar a API)."""
    d, R = make({"q001": {"reject": "always"}})
    st = only_q001(R, d)
    assert d.gemini.rescues == 1 and d.chats.gen_count["q001"] == 2 and st == "NEEDS_REVIEW"


def test_repeated_feedback_rescue_can_save_the_question(make):
    d, R = make({"q001": {"reject": 2}})
    d.cfg.data["flow"]["max_attempts"] = 2          # esgotaria as tentativas na 2ª reprovação
    st = only_q001(R, d)
    assert st == "PUBLISHED" and d.gemini.rescues == 1 and "API Gemini" in question(d)["notes"]


def test_rescue_unavailable_is_logged_and_skip_proceeds(make):
    d, R = make({"q001": {"reject": "always"}})
    d.gemini.rescue_available = False
    assert only_q001(R, d) == "NEEDS_REVIEW" and d.gemini.rescues == 0
    assert any("NÃO usado" in e["msg"] for e in d.db.q("SELECT msg FROM events WHERE level='rescue'"))


# ------------------------------------------------------------------ feedback no terminal
def test_terminal_shows_rescue_usage_with_tokens(make, capsys):
    d, R = make({"q001": {"reject": 3}})
    R(only={"q001"}).run()
    out = capsys.readouterr().out
    assert "API Gemini: simulada" in out                                   # linha de status no início
    assert "[q001] 3 feedback(s) sem correção: tentando corrigir pela API Gemini" in out
    assert "API Gemini · resgate · gemini-simulado · 1.200 tokens (entrada 1.000 + saída 200)" in out
    assert "hoje: 1 chamada(s), 1.200 tokens" in out
    assert "resgate: 1 chamada(s), 1.200 tokens" in out                    # resumo final
    assert "questões salvas pelo resgate: 1" in out


def test_terminal_explains_why_rescue_was_not_used(make, capsys):
    d, R = make({"q001": {"reject": 99}})
    d.gemini.rescue_available = False
    R(only={"q001"}).run()
    assert "[q001] resgate pela API Gemini NÃO usado: cota simulada esgotada" in capsys.readouterr().out


def test_terminal_shows_api_failures_in_gemini_assist():
    d, _ = deps_stub()

    def quota():
        raise PauseUntil(1.0, "cota")

    gemini_assist(d, {"qid": "q9"}, "resgate", quota)
    assert d.lines == ["[q9] API Gemini: resgate por API adiado (cota)"]
    off, _ = deps_stub(configured=False)
    gemini_assist(off, {"qid": "q9"}, "resgate", lambda: "x")
    assert "GEMINI_API_KEY" in off.lines[0]


def test_real_api_records_tokens_and_reports_cache(api):
    g, client, d = api
    client._gen = lambda model, contents, config: SimpleNamespace(
        text="{}", usage_metadata=SimpleNamespace(prompt_token_count=900, candidates_token_count=100, total_token_count=1000))
    client.models.generate_content = client._gen
    g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["fb"])
    assert g.last_usage["total"] == 1000 and not g.last_usage["cached"]
    assert g.today_line() == "hoje: 1 chamada(s), 1.000 tokens"
    g.rescue_question("multipla_escolha", "HTML — Básico", SPEC, "{}", ["fb"])      # cache: 0 tokens
    assert g.last_usage["cached"] and g.today_line() == "hoje: 1 chamada(s), 1.000 tokens"
    assert g.session["rescue"] == {"calls": 1, "cached": 1, "tokens": 1000}
    from examflow.flow_common import usage_line
    assert "cache, 0 tokens" in usage_line(g, "resgate")


def test_real_api_status_and_reason(api, env, monkeypatch):
    g, _, d = api
    assert g.status_line().startswith("API Gemini: ativa") and "resgate após 3" in g.status_line()
    for spec in env.get("gemini.tiers.rescue"):
        g.quota.block_model(spec["model"], 3600, "teste")
    assert "esgotada" in g.unavailable_reason() and "cota esgotada" in g.status_line()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    off = GeminiAPI(env, d.db, g.quota, d.prompts)
    assert "GEMINI_API_KEY" in off.unavailable_reason() and "DESATIVADA" in off.status_line()
