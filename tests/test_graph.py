import json
from examflow.errors import WebLimitReached
 
 
def statuses(d, exam_id):
    return {q["qid"]: q["status"] for q in d.db.questions(exam_id)}
 
 
def test_happy_path_and_order(make):
    d, R = make()
    r = R()
    s = r.run()
    assert s["por_status"] == {"PUBLISHED": 6}
    titles = d.forms.titles("form1")
    assert titles[0].startswith("T:") and sum(t.startswith("§") for t in titles) == 1  # 1ª seção textItem, 2ª pageBreak
 
 
def test_messy_scenarios(make):
    d, R = make({"q001": {"gen": ["prose"]}, "q002": {"gen": ["nofence"]}, "q003": {"gen": ["marker_typo"]},
                 "q004": {"bad_first": True}, "q005": {"reject": 1}, "q006": {"gen": ["alias"]}})
    s = R().run()
    assert s["por_status"] == {"PUBLISHED": 6}
    # lint local não gasta revisor: q004 teve 2 gerações e 1 validação
    assert d.chats.gen_count["q004"] == 2 and d.chats.val_count["q004"] == 1
    assert d.chats.gen_count["q005"] == 2 and d.chats.val_count["q005"] == 2
 
 
def test_garbage_triggers_reformat(make):
    d, R = make({"q001": {"garbage_first": True}})
    assert R(only={"q001"}).run()["por_status"]["PUBLISHED"] == 1
 
 
def test_loop_cap_defers_then_accept(make):
    d, R = make({"q002": {"reject": "always"}})
    s = R().run()
    assert s["por_status"]["NEEDS_REVIEW"] == 1 and s["por_status"]["PUBLISHED"] == 5
    inc = d.db.incidents(True)
    assert len(inc) == 1 and inc[0]["kind"] == "LOOP_EXCEEDED"
    d.human.resolve(inc[0]["id"], "accept")
    s = R().run()
    assert s["por_status"] == {"PUBLISHED": 6}
 
 
def test_loop_skip(make):
    d, R = make({"q002": {"reject": "always"}})
    R().run()
    d.human.resolve(d.db.incidents(True)[0]["id"], "skip")
    assert R().run()["por_status"] == {"PUBLISHED": 5, "SKIPPED": 1}
 
 
def test_web_limit_pauses_and_resumes(make):
    import time
    d, R = make()
    d.chats.fail_next["chatgpt"] = [WebLimitReached("limite", "chatgpt", resume_at=time.time() + 3600)]
    r = R()
    s = r.run()
    assert s["por_status"].get("PAUSED_TIME", 0) >= 1
    # simula passagem do tempo
    d.db.x("UPDATE questions SET resume_at=1 WHERE status='PAUSED_TIME'")
    d.db.x("DELETE FROM service_block")
    s = R().run()
    assert s["por_status"] == {"PUBLISHED": 6}
 
 
def test_plan_continuation(make):
    from examflow.fakes import PLAN
    d, R = make()
    d.cfg.data["flow"]["plan_max_continuations"] = 4   # continuação automática é opcional (padrão 0 = manual)
    txt = json.dumps(PLAN, ensure_ascii=False)
    cut = len(txt) // 2
    d.chats.plan_chunks = ["```json\n" + txt[:cut], txt[cut:] + "\n```"]
    assert R().run()["total"] == 6
 
 
def test_idempotent_rerun(make):
    d, R = make()
    R().run()
    n = len(d.forms.forms["form1"]["items"])
    R().run()
    assert len(d.forms.forms["form1"]["items"]) == n
 
 
def test_grid_grading_fallback(make):
    d, R = make()
    d.forms.reject_grid_grading = True
    s = R().run()
    assert s["por_status"] == {"PUBLISHED": 6}
 
 
def _claude_calls(d):
    return sum(1 for s, _ in d.chats.calls if s == "claude")
 
 
def test_plan_failure_goes_manual_without_new_conversation(make):
    from examflow.errors import ResponseTimeout
    from examflow.fakes import PLAN
    d, R = make()
    d.chats.fail_next["claude"] = [ResponseTimeout("lento", "claude", None)]
    R().run()
    inc = d.db.incidents(True)
    assert [i["kind"] for i in inc] == ["PLAN_MANUAL"]
    assert _claude_calls(d) == 1                      # sem retentativa automática
    d.human.resolve(inc[0]["id"], "paste", text=json.dumps(PLAN, ensure_ascii=False))
    s = R().run()
    assert s["por_status"] == {"PUBLISHED": 6} and _claude_calls(d) == 1
 
 
def test_plan_truncated_is_manual_and_reread(make):
    from examflow.fakes import PLAN
    d, R = make()
    txt = json.dumps(PLAN, ensure_ascii=False)
    d.chats.plan_chunks = ["```json\n" + txt[: len(txt) // 2]]   # cortado: sem continuação automática
    R().run()
    inc = d.db.incidents(True)
    assert inc and inc[0]["kind"] in ("PLAN_INVALID", "PLAN_TRUNCATED") and _claude_calls(d) == 1
    d.chats.reread_text = "```json\n" + txt + "\n```"        # você completou na janela aberta
    d.human.resolve(inc[0]["id"], "reread")
    assert R().run()["por_status"] == {"PUBLISHED": 6}
    assert _claude_calls(d) == 1