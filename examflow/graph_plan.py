"""Grafo do plano: ask_plan (Claude) -> parse_plan -> persist_plan, com os mesmos mecanismos de pausa/incidente.

O prompt do plano depende do nível da prova (levels em config.yaml): PromptStore.plan() escolhe o arquivo."""
from __future__ import annotations

import json
import re
import sqlite3
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .errors import WebError, WebLimitReached
from .flow_common import CLEAN_OK, Deps, ensure_service_free, gemini_assist, human_gate, route, web_failure
from .jsonx import JSONExtractError, join_continuation, loads_lenient
from .models import flatten_plan, parse_plan

SENTINEL = re.compile(r'"fim_do_plano"\s*:\s*true', re.I)
PLAN_KEYS = ("secoes", "sections")


class PState(TypedDict, total=False):
    exam_id: int
    exam: dict
    raw: str
    parsed: dict
    trust: bool
    soft_retries: dict
    incident_id: int | None
    retry_node: str | None
    back_to: str | None
    resolution: dict | None
    next_node: str | None
    status: str
    qid: str | None


def build_plan_graph(d: Deps, checkpoint_path: str):
    max_cont = int(d.cfg.get("flow.plan_max_continuations", 0))  # 0 = continuação é manual (poupa a cota do Claude)
    max_chars = int(d.cfg.get("gemini.max_input_chars", 30000))

    def ask_plan(s: PState) -> dict:
        prompt = d.prompts.plan(s["exam"])
        ensure_service_free(d, "claude", "Claude")
        key = "plan"
        try:
            raw, _ = d.chats.ask("claude", key, prompt)
            d.chats.hold("claude", key)   # a conversa fica aberta até o plano ser salvo (você pode continuar nela)
            for i in range(max_cont):
                if SENTINEL.search(raw):
                    break
                d.db.log(s["exam_id"], None, "plan", f"plano sem marcador final; pedindo continuação {i + 1}/{max_cont}")
                more, _ = d.chats.ask("claude", key, d.prompts.continue_message())
                raw = join_continuation(raw, more)
        except WebLimitReached as e:
            return web_failure(d, s, "ask_plan", e, "claude", key, prompt_text=prompt)
        except WebError as e:
            # Sem retentativa automática e SEM conversa nova: a primeira etapa é a mais cara em cota do Claude.
            d.chats.hold("claude", key)
            inc = d.human.open_incident(s["exam_id"], None, "PLAN_MANUAL", "claude", str(e)[:500], {"node": "ask_plan"},
                                        prompt_text=prompt, shot=getattr(e, "shot", None))
            return {"incident_id": inc, "back_to": "ask_plan", "retry_node": None}
        return {**CLEAN_OK, "raw": raw, "soft_retries": {}}

    def parse_plan_node(s: PState) -> dict:
        raw = s["raw"]
        parsed, problems = None, []
        try:
            parsed = parse_plan(loads_lenient(raw, "object", PLAN_KEYS).obj)
            problems = parsed["errors"]
        except JSONExtractError as e:
            problems = [str(e)]
        if (parsed is None or problems) and len(raw) <= max_chars:
            fixed = gemini_assist(d, s, "reparo do plano", d.gemini.repair_json, raw, None, problems)
            if fixed is not None:
                try:
                    p2 = parse_plan(loads_lenient(fixed, "object", PLAN_KEYS).obj)
                except JSONExtractError:
                    p2 = None
                if p2 is not None and not p2["errors"]:
                    parsed, problems = p2, []
        if parsed is None or problems:
            inc = d.human.open_incident(s["exam_id"], None, "PLAN_INVALID", "claude", "; ".join(problems)[:500],
                                        {"node": "parse_plan"}, raw_text=raw)
            return {"incident_id": inc, "back_to": "parse_plan"}
        if not parsed["complete"] and not s.get("trust"):
            inc = d.human.open_incident(
                s["exam_id"], None, "PLAN_TRUNCATED", "claude",
                f"plano sem \"fim_do_plano\": true ({sum(len(x['questions']) for x in parsed['sections'])} questões lidas "
                f"em {len(parsed['sections'])} seções)", {"node": "parse_plan"}, raw_text=raw)
            return {"incident_id": inc, "back_to": "parse_plan", "parsed": parsed}
        return {**CLEAN_OK, "parsed": parsed}

    def persist_plan(s: PState) -> dict:
        parsed = s["parsed"]
        items = flatten_plan(parsed)
        exam = d.db.exam(s["exam_id"])
        meta = dict(exam["meta"])
        meta.update(sections=[x["title"] for x in parsed["sections"]], obs_redacao=parsed["obs_redacao"],
                    competencia=parsed["competencia"])
        d.db.upsert_exam(exam["slug"], exam["name"], meta)
        d.db.add_questions(s["exam_id"], items)
        d.db.set_exam(s["exam_id"], plan={"raw_ok": True, "parsed": parsed}, plan_status="DONE")
        plan_dir = d.cfg.data_dir / exam["slug"]
        plan_dir.mkdir(parents=True, exist_ok=True)
        (plan_dir / "plano.json").write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        (plan_dir / "plano_bruto.txt").write_text(s["raw"], encoding="utf-8")
        d.chats.release("claude", "plan")
        d.db.log(s["exam_id"], None, "plan", f"plano salvo: {len(items)} questões em {len(parsed['sections'])} seções")
        return {"status": "DONE"}

    def apply_resolution(s: PState) -> dict:
        res = s.get("resolution") or {"action": "retry"}
        a = res["action"]
        upd: dict = {"resolution": None, "incident_id": None}
        if a in ("abort", "skip"):
            d.chats.release("claude", "plan")
            upd.update(status="ABORTED", next_node="end")
        elif a == "accept":
            upd["next_node"] = "persist_plan"
        elif a == "paste":
            upd.update(raw=res.get("text", ""), trust=True, next_node="parse_plan")
        elif a == "reread":
            try:
                txt = d.chats.read_last("claude", "plan")
                upd.update(raw=txt, trust=False, next_node="parse_plan")
            except WebError as e:
                inc = d.human.open_incident(s["exam_id"], None, "PLAN_MANUAL", "claude",
                                            f"não consegui reler a conversa aberta: {e}"[:500], {"node": "reread"})
                upd.update(incident_id=inc, next_node="human_gate")
        else:  # retry: conversa NOVA (gasta cota; é a última opção)
            d.chats.release("claude", "plan")
            upd["next_node"] = "ask_plan"
        return upd

    g = StateGraph(PState)
    for name, fn in (("ask_plan", ask_plan), ("parse_plan", parse_plan_node), ("persist_plan", persist_plan),
                     ("human_gate", human_gate), ("apply_resolution", apply_resolution)):
        g.add_node(name, fn)
    g.add_edge(START, "ask_plan")
    g.add_conditional_edges("ask_plan", route("parse_plan"),
                            {"parse_plan": "parse_plan", "human_gate": "human_gate", "ask_plan": "ask_plan"})
    g.add_conditional_edges("parse_plan", route("persist_plan"),
                            {"persist_plan": "persist_plan", "human_gate": "human_gate"})
    g.add_edge("persist_plan", END)
    g.add_edge("human_gate", "apply_resolution")
    g.add_conditional_edges("apply_resolution", lambda s: s["next_node"],
                            {"ask_plan": "ask_plan", "parse_plan": "parse_plan", "persist_plan": "persist_plan",
                             "human_gate": "human_gate", "end": END})
    conn = sqlite3.connect(checkpoint_path, check_same_thread=False)
    return g.compile(checkpointer=SqliteSaver(conn))
