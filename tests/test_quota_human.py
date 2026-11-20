import pytest
from examflow.errors import PauseUntil, SelectorFailed
from examflow.quota import QuotaManager


def test_quota_rotation_and_pause(make, env):
    d, _ = make()
    qm = QuotaManager(d.db, env)
    chain = env.get("gemini.tiers.simple")
    first, second = chain[0]["model"], chain[1]["model"]
    assert qm.pick("simple") == first
    qm.block_model(first, 3600, "teste")
    assert qm.pick("simple") == second
    qm.block_model(second, 3600, "teste")
    with pytest.raises(PauseUntil):
        qm.pick("simple")


def test_persistent_selector_failure_opens_incident_and_paste_resolves(make, env):
    d, R = make()
    d.chats.fail_next["chatgpt"] = [SelectorFailed("x", "chatgpt", None)] * 6
    s = R(only={"q001"}).run()
    inc = d.db.incidents(True)
    assert inc, s
    from examflow.fakes import sample_question, wrap
    import json
    f = env.incidents_dir / str(inc[0]["id"]) / "resposta.txt"
    f.write_text(wrap(sample_question("multipla_escolha"), "clean"), encoding="utf-8")
    d.human.resolve(inc[0]["id"], "paste")
    d.chats.fail_next["chatgpt"] = []
    s = R(only={"q001"}).run()
    assert s["por_status"].get("PUBLISHED") == 1
