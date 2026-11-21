"""Grafo (LangGraph) do ciclo individual de cada questão.

   ask_generate -> parse_question -> lint -> ask_validate -> parse_verdict -> format_forms -> publish
        ^                |             |                          |
        |                v             v                          v
        +------------- revise <--------+--------------------------+      (feedback; limite de tentativas)
                           |
                           v
                        escalate -> (incidente LOOP_EXCEEDED)

Qualquer nó pode desviar para human_gate (pausa com interrupt) -> apply_resolution -> nó de destino.
Falhas por tempo/cota levantam PauseUntil: o checkpoint fica antes do nó e a execução retoma sozinha."""
from __future__ import annotations

import json
import re
import sqlite3
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .compose import render_for_review, sanitize_question, to_json
from .errors import (FormsAuthError, FormsRejected, FormsTransient, GeminiError, PauseUntil, WebError)
from .flow_common import CLEAN_OK, Deps, human_gate, route, web_failure
from .forms_build import build_items, forms_lint
from .jsonx import JSONExtractError, loads_lenient, looks_cut_off
from .lint import lint_question
from .models import QuestionData, QuestionFormatError, normalize_question
from .util import norm_text, now, sha1, truncate


class QState(TypedDict, total=False):
    exam_id: int
    qid: str
    tipo: str
    spec: dict
    section: str
    section_idx: int
    materia_nivel: str
    obs_redacao: str
    entry: str
    attempt: int
    chat_url: str | None
    feedback: str | None
    fb_kind: str | None
    fb_hashes: list
    raw: str
    question: dict
    notes: list
    alerts: list
    lint_failed: bool
    vraw: str
    verdict: dict
    approved: bool
    verdict_retries: int
    format_retries: int
    soft_retries: dict
    escalate_reason: str | None
    items: list
    incident_id: int | None
    retry_node: str | None
    back_to: str | None
    resolution: dict | None
    next_node: str | None
    status: str


def _log(d: Deps, s: dict, level: str, msg: str) -> None:
    d.db.log(s.get("exam_id"), s.get("qid"), level, msg)


def _key_present(raw: str, key: str) -> bool:
    return bool(re.search(rf'"{key}"\s*:\s*true', raw, re.I))


def build_question_graph(d: Deps, checkpoint_path: str):
    cfg = d.cfg
    max_attempts = int(cfg.get("flow.max_attempts", 4))
    max_format_retries = int(cfg.get("flow.max_format_retries", 2))
    resend_full = bool(cfg.get("flow.resend_full_prompt_on_feedback", True))
    on_exceed = str(cfg.get("flow.on_exceed", "defer"))
    points = cfg.get("forms.points", {}) or {}
    required = bool(cfg.get("forms.required", False))
    shuffle = bool(cfg.get("forms.shuffle_options", True))
    shuffle_grid_rows = bool(cfg.get("forms.shuffle_grid_rows", True))

    # ------------------------------------------------------------------ helpers de parsing
    def try_parse(text: str, tipo: str, errors: list[str]) -> QuestionData | None:
        try:
            res = loads_lenient(text, "object", ("enunciado_contexto", "enunciado_instrucao", "tipo"))
        except JSONExtractError as e:
            errors.append(str(e))
            return None
        if res.truncated and looks_cut_off(text):
            errors.append("a resposta parece ter sido cortada no meio (JSON incompleto)")
            return None
        try:
            return normalize_question(res.obj, tipo)
        except QuestionFormatError as e:
            errors.extend(e.problems)
            return None
        except Exception as e:  # noqa: BLE001
            errors.append(f"estrutura inesperada: {e}")
            return None

    # ------------------------------------------------------------------ nós
    def ask_generate(s: QState) -> dict:
        qid, attempt = s["qid"], int(s.get("attempt", 0))
        base = d.prompts.question(s["tipo"], s["materia_nivel"], s["spec"], s.get("obs_redacao", ""))
        fb, kind = s.get("feedback"), s.get("fb_kind")
        if fb and kind == "format":
            prompt = d.prompts.reformat_message(fb)
        elif fb:
            footer = d.prompts.feedback_footer(attempt, fb)
            prompt = (base + footer) if resend_full else footer
        else:
            prompt = base
        until = d.db.service_blocked_until("chatgpt")
        if until > now():
            raise PauseUntil(until, "limite do ChatGPT ainda ativo", "chatgpt")
        try:
            text, url = d.chats.ask("chatgpt", qid, prompt, s.get("chat_url"))
        except WebError as e:
            return web_failure(d, s, "ask_generate", e, "chatgpt", qid, prompt_text=prompt)
        new_attempt = attempt if kind == "format" else attempt + 1
        d.db.update_question(s["exam_id"], qid, chat_url=url, attempts=new_attempt, status="RUNNING")
        _log(d, s, "gen", f"resposta do ChatGPT recebida (tentativa {new_attempt}, {len(text)} caracteres)")
        return {**CLEAN_OK, "raw": text, "chat_url": url, "attempt": new_attempt, "feedback": None, "fb_kind": None,
                "soft_retries": {}}

    def parse_question(s: QState) -> dict:
        raw, tipo = s["raw"], s["tipo"]
        errors: list[str] = []
        q = try_parse(raw, tipo, errors)
        used_api = False
        if q is None and d.gemini.configured:
            try:
                fixed = d.gemini.repair_json(raw, tipo, list(errors))
                used_api = True
                errors2: list[str] = []
                q = try_parse(fixed, tipo, errors2)
                if q is None:
                    errors.append("reparo pela API Gemini também falhou: " + "; ".join(errors2[:3]))
            except PauseUntil as p:  # cota esgotada: não trava; pede reformatação ao ChatGPT
                _log(d, s, "quota", f"reparo por API adiado ({p.reason}); pedindo reformatação ao ChatGPT")
            except GeminiError as e:
                _log(d, s, "warn", f"API Gemini indisponível para reparo: {e}")
        if q is None:
            fr = int(s.get("format_retries", 0))
            motivo = "; ".join(dict.fromkeys(errors))[:400] or "formato não reconhecido"
            if fr < max_format_retries:
                _log(d, s, "format", f"reformatação {fr + 1}/{max_format_retries}: {motivo}")
                return {"feedback": motivo, "fb_kind": "format", "format_retries": fr + 1, "retry_node": "ask_generate",
                        "incident_id": None}
            inc = d.human.open_incident(s["exam_id"], s["qid"], "JSON_UNPARSEABLE", "chatgpt", motivo,
                                        {"node": "parse_question"}, raw_text=raw)
            return {"incident_id": inc, "back_to": "parse_question", "retry_node": None}
        q, notes = sanitize_question(q)
        if used_api:
            notes.append("JSON reparado pela API Gemini")
        return {**CLEAN_OK, "question": q.model_dump(), "notes": notes, "format_retries": 0}

    def lint(s: QState) -> dict:
        q = QuestionData(**s["question"])
        r = lint_question(q)
        alerts = list(r.warnings)
        if r.errors:
            _log(d, s, "lint", "reprovada no lint local: " + " | ".join(r.errors)[:300])
            return {"lint_failed": True, "feedback": r.feedback(), "fb_kind": "lint", "alerts": alerts}
        return {"lint_failed": False, "alerts": alerts}

    def ask_validate(s: QState) -> dict:
        q = QuestionData(**s["question"])
        prompt = d.prompts.validator(s["tipo"], s["materia_nivel"], s["spec"], s.get("alerts", []), render_for_review(q))
        key = f"{s['qid']}:val{s.get('attempt', 0)}"
        until = d.db.service_blocked_until("gemini")
        if until > now():
            raise PauseUntil(until, "limite do Gemini (web) ainda ativo", "gemini")
        try:
            text, _ = d.chats.ask("gemini", key, prompt)
        except WebError as e:
            return web_failure(d, s, "ask_validate", e, "gemini", key, prompt_text=prompt)
        finally:
            d.chats.close("gemini", key) if hasattr(d.chats, "close") else None
        return {**CLEAN_OK, "vraw": text}

    def parse_verdict(s: QState) -> dict:
        raw = s["vraw"]
        verdict = None
        try:
            res = loads_lenient(raw, "object", ("veredito", "problemas", "feedback"))
            o = {norm_text(k).replace(" ", "_"): v for k, v in res.obj.items()}
            ver = str(o.get("veredito", "")).upper()
            if "APROV" in ver or "REPROV" in ver:
                verdict = {"veredito": "REPROVADO" if "REPROV" in ver else "APROVADO",
                           "problemas": [p for p in (o.get("problemas") or []) if isinstance(p, dict)],
                           "feedback": str(o.get("feedback") or "")}
        except JSONExtractError:
            pass
        if verdict is None:  # fallback textual: último veredito mencionado
            hits = re.findall(r"\b(REPROVAD[OA]|APROVAD[OA])\b", raw.upper())
            if hits:
                verdict = {"veredito": "REPROVADO" if hits[-1].startswith("REPROV") else "APROVADO", "problemas": [],
                           "feedback": truncate(re.sub(r"\s+", " ", raw), 600)}
        if verdict is None:
            vr = int(s.get("verdict_retries", 0))
            if vr < 1:
                return {"verdict_retries": vr + 1, "retry_node": "ask_validate", "incident_id": None}
            inc = d.human.open_incident(s["exam_id"], s["qid"], "JSON_UNPARSEABLE", "gemini",
                                        "não consegui ler o veredito do revisor", {"node": "parse_verdict"}, raw_text=raw)
            return {"incident_id": inc, "back_to": "parse_verdict", "retry_node": None}

        sev = lambda p: str(p.get("gravidade", "")).lower().replace("é", "e")  # noqa: E731
        blocking = [p for p in verdict["problemas"] if sev(p) in ("alta", "media")]
        has_alta = any(sev(p) == "alta" for p in verdict["problemas"])
        if verdict["veredito"] == "APROVADO":
            approved = not has_alta
        else:
            approved = bool(verdict["problemas"]) and not blocking  # só problemas baixos: não bloqueia
        if approved:
            _log(d, s, "review", "aprovada pelo revisor" + (f" (ressalvas baixas: {len(verdict['problemas'])})" if verdict["problemas"] else ""))
            return {**CLEAN_OK, "verdict": verdict, "approved": True, "verdict_retries": 0}
        lines = [f"- {p.get('campo', '')}: {p.get('descricao', '')}".strip() for p in blocking]
        fb = (verdict["feedback"].strip() + ("\nProblemas apontados:\n" + "\n".join(lines) if lines else "")).strip()
        fb = truncate(fb or "O revisor reprovou a questão sem detalhar; revise todas as regras com atenção.", 1100)
        _log(d, s, "review", "reprovada pelo revisor: " + truncate(fb, 240))
        return {**CLEAN_OK, "verdict": verdict, "approved": False, "feedback": fb, "fb_kind": "review",
                "verdict_retries": 0}

    def revise(s: QState) -> dict:
        fb = s.get("feedback") or ""
        h = sha1(norm_text(fb))
        hashes = list(s.get("fb_hashes") or [])
        if int(s.get("attempt", 0)) >= max_attempts:
            return {"escalate_reason": f"limite de {max_attempts} tentativas atingido"}
        if h in hashes:
            return {"escalate_reason": "o mesmo feedback se repetiu: o modelo não está corrigindo o problema"}
        return {"fb_hashes": hashes + [h], "escalate_reason": None}

    def escalate(s: QState) -> dict:
        reason = s.get("escalate_reason") or "limite de revisões"
        q = QuestionData(**s["question"])
        d.db.update_question(s["exam_id"], s["qid"], status="NEEDS_REVIEW", final=q.model_dump(),
                             notes=f"{reason}. Último feedback: {truncate(s.get('feedback') or '', 300)}")
        d.chats.close_key(s["qid"])
        inc = d.human.open_incident(
            s["exam_id"], s["qid"], "LOOP_EXCEEDED", "chatgpt+gemini", reason, {"node": "escalate"},
            extra_files={"ultima_versao.txt": render_for_review(q), "feedback.txt": s.get("feedback") or ""})
        d.db.update_question(s["exam_id"], s["qid"], incident_id=inc)
        if on_exceed == "human":
            return {"incident_id": inc, "back_to": "escalate", "status": "NEEDS_REVIEW"}
        return {"status": "NEEDS_REVIEW", "incident_id": None}

    def format_forms(s: QState) -> dict:
        q, _ = sanitize_question(QuestionData(**s["question"]))
        items = build_items(q, s["qid"], points, required, shuffle, shuffle_grid_rows)
        errs = forms_lint(items)
        if errs and d.gemini.configured:
            try:
                out = d.gemini.fix_for_forms(to_json(q), errs)
                errs2: list[str] = []
                q2 = try_parse(out, s["tipo"], errs2)
                if q2 is not None:
                    q2, _ = sanitize_question(q2)
                    items2 = build_items(q2, s["qid"], points, required, shuffle, shuffle_grid_rows)
                    if not forms_lint(items2):
                        q, items, errs = q2, items2, []
                        _log(d, s, "forms", "formatação ajustada pela API Gemini")
            except PauseUntil as p:
                _log(d, s, "quota", f"ajuste por API adiado ({p.reason})")
            except GeminiError as e:
                _log(d, s, "warn", f"API Gemini indisponível para ajuste: {e}")
        if errs:
            inc = d.human.open_incident(s["exam_id"], s["qid"], "FORMS_FORMAT", "forms", "; ".join(errs)[:400],
                                        {"node": "format_forms"},
                                        extra_files={"ultima_versao.txt": to_json(q)})
            return {"incident_id": inc, "back_to": "format_forms", "question": q.model_dump()}
        d.chats.close_key(s["qid"])  # a conversa só é fechada depois da aprovação
        return {**CLEAN_OK, "items": items, "question": q.model_dump()}

    def publish(s: QState) -> dict:
        exam = d.db.exam(s["exam_id"])
        sections = (exam["meta"] or {}).get("sections") or []
        try:
            form_id = exam.get("form_id") or d.extra["ensure_form"](s["exam_id"])
            qrows = d.db.questions(s["exam_id"])
            me = next(r for r in qrows if r["qid"] == s["qid"])
            prior = [i for r in qrows if r["section_idx"] == s["section_idx"] and r["ord"] < me["ord"] and r["item_ids"]
                     for i in r["item_ids"]]
            res = d.forms.publish(form_id, s["section"], int(s["section_idx"]), sections, s["items"], prior,
                                  me["item_ids"])
        except FormsAuthError as e:
            inc = d.human.open_incident(s["exam_id"], s["qid"], "FORMS_AUTH", "forms", str(e), {"node": "publish"})
            return {"incident_id": inc, "back_to": "publish"}
        except FormsTransient as e:
            raise PauseUntil(now() + e.retry_after, str(e), "forms") from e
        except FormsRejected as e:
            inc = d.human.open_incident(s["exam_id"], s["qid"], "FORMS_ERROR", "forms", str(e), {"node": "publish"})
            return {"incident_id": inc, "back_to": "publish"}
        notes = "; ".join(res.warnings)
        d.db.update_question(s["exam_id"], s["qid"], status="PUBLISHED", final=s["question"], item_ids=res.item_ids,
                             notes=notes or None, resume_at=None, blocked_by=None)
        _log(d, s, "publish", f"publicada no Forms ({len(res.item_ids)} item(ns))" + (f" — {notes}" if notes else ""))
        return {**CLEAN_OK, "status": "PUBLISHED"}

    def skip(s: QState) -> dict:
        d.db.update_question(s["exam_id"], s["qid"], status="SKIPPED")
        d.chats.close_key(s["qid"])
        return {"status": "SKIPPED"}

    def abort(s: QState) -> dict:
        d.db.update_question(s["exam_id"], s["qid"], status="ABORTED")
        d.chats.close_key(s["qid"])
        return {"status": "ABORTED"}

    def apply_resolution(s: QState) -> dict:
        res = s.get("resolution") or {"action": "retry"}
        a, back = res["action"], s.get("back_to") or "ask_generate"
        upd: dict = {"resolution": None, "next_node": None, "incident_id": None}
        if a == "abort":
            upd["next_node"] = "abort"
        elif a == "skip":
            upd["next_node"] = "skip"
        elif a == "accept":
            upd["next_node"] = "format_forms"
        elif a == "paste":
            text = res.get("text", "")
            if back in ("ask_generate", "parse_question"):
                upd.update(raw=text, next_node="parse_question", format_retries=0)
            elif back in ("ask_validate", "parse_verdict"):
                upd.update(vraw=text, next_node="parse_verdict")
            elif back == "format_forms":
                errs: list[str] = []
                q = try_parse(text, s["tipo"], errs)
                if q is None:
                    inc = d.human.open_incident(
                        s["exam_id"], s["qid"], "FORMS_FORMAT", "forms",
                        "o JSON colado não é uma questão válida: " + "; ".join(errs[:3]), {"node": "format_forms"},
                        extra_files={"ultima_versao.txt": to_json(QuestionData(**s["question"]))})
                    upd.update(incident_id=inc, next_node="human_gate")
                else:
                    upd.update(question=q.model_dump(), next_node="format_forms")
            else:
                upd["next_node"] = back
        else:  # retry
            if back == "escalate":
                upd.update(attempt=0, feedback=None, fb_kind=None, fb_hashes=[], escalate_reason=None, soft_retries={},
                           next_node="ask_generate")
            else:
                upd["next_node"] = back
        return upd

    # ------------------------------------------------------------------ montagem
    g = StateGraph(QState)
    for name, fn in (("ask_generate", ask_generate), ("parse_question", parse_question), ("lint", lint),
                     ("ask_validate", ask_validate), ("parse_verdict", parse_verdict), ("revise", revise),
                     ("escalate", escalate), ("format_forms", format_forms), ("publish", publish), ("skip", skip),
                     ("abort", abort), ("human_gate", human_gate), ("apply_resolution", apply_resolution)):
        g.add_node(name, fn)

    g.add_conditional_edges(START, lambda s: s.get("entry") or "ask_generate",
                            {"ask_generate": "ask_generate", "format_forms": "format_forms"})
    g.add_conditional_edges("ask_generate", route("parse_question"),
                            {"parse_question": "parse_question", "human_gate": "human_gate", "ask_generate": "ask_generate"})
    g.add_conditional_edges("parse_question", route("lint"),
                            {"lint": "lint", "human_gate": "human_gate", "ask_generate": "ask_generate"})
    g.add_conditional_edges("lint", lambda s: "revise" if s.get("lint_failed") else "ask_validate",
                            {"revise": "revise", "ask_validate": "ask_validate"})
    g.add_conditional_edges("ask_validate", route("parse_verdict"),
                            {"parse_verdict": "parse_verdict", "human_gate": "human_gate", "ask_validate": "ask_validate"})
    g.add_conditional_edges("parse_verdict",
                            lambda s: ("human_gate" if s.get("incident_id") else s["retry_node"] if s.get("retry_node")
                                       else "format_forms" if s.get("approved") else "revise"),
                            {"human_gate": "human_gate", "ask_validate": "ask_validate", "format_forms": "format_forms",
                             "revise": "revise"})
    g.add_conditional_edges("revise", lambda s: "escalate" if s.get("escalate_reason") else "ask_generate",
                            {"escalate": "escalate", "ask_generate": "ask_generate"})
    g.add_conditional_edges("escalate", lambda s: "human_gate" if s.get("incident_id") else END,
                            {"human_gate": "human_gate", END: END})
    g.add_conditional_edges("format_forms", lambda s: "human_gate" if s.get("incident_id") else "publish",
                            {"human_gate": "human_gate", "publish": "publish"})
    g.add_conditional_edges("publish", lambda s: "human_gate" if s.get("incident_id") else END,
                            {"human_gate": "human_gate", END: END})
    g.add_edge("human_gate", "apply_resolution")
    g.add_conditional_edges("apply_resolution", lambda s: s["next_node"],
                            {n: n for n in ("ask_generate", "parse_question", "ask_validate", "parse_verdict", "format_forms",
                                            "publish", "escalate", "skip", "abort", "human_gate")})
    g.add_edge("skip", END)
    g.add_edge("abort", END)

    conn = sqlite3.connect(checkpoint_path, check_same_thread=False)
    return g.compile(checkpointer=SqliteSaver(conn))
