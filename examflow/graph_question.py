"""Grafo LangGraph do ciclo de questão: gerar, normalizar, validar, revisar, corrigir e publicar."""
from __future__ import annotations

import sqlite3
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .compose import render_for_review, sanitize_question, to_json
from .errors import FormsAuthError, FormsRejected, FormsTransient, PauseUntil, WebError
from .flow_common import (CLEAN_OK, Deps, ensure_service_free, gemini_assist, human_gate, route, web_failure)
from .forms_build import build_items, forms_lint
from .lint import lint_question
from .models import QuestionData
from .parsing import judge_verdict, parse_question_text, read_verdict
from .util import norm_text, now, sha1, truncate

RESCUE_NOTE = "reescrita pela API Gemini (resgate após reprovações seguidas do revisor)"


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
    alerts: list
    lint_failed: bool
    vraw: str
    verdict: dict
    approved: bool
    verdict_retries: int
    format_retries: int
    soft_retries: dict
    escalate_reason: str | None
    review_rejections: int       # reprovações do revisor (nesta rodada da questão)
    feedback_log: list           # todos os feedbacks (lint e revisor), do mais antigo ao mais recente
    to_rescue: bool              # revise -> gemini_rescue
    rescue_tried: bool           # o resgate só roda uma vez por rodada
    rescued: bool                # a versão atual foi escrita pela API Gemini
    items: list
    incident_id: int | None
    retry_node: str | None
    back_to: str | None
    resolution: dict | None
    next_node: str | None
    status: str


def _log(d: Deps, s: dict, level: str, msg: str) -> None:
    d.db.log(s.get("exam_id"), s.get("qid"), level, msg)


def _say(d: Deps, s: dict, level: str, msg: str) -> None:
    """Registra no banco E mostra no terminal (eventos do resgate pela API Gemini)."""
    _log(d, s, level, msg)
    d.echo(f"[{s.get('qid')}] {msg}")


def _question(s: dict) -> QuestionData:
    return QuestionData(**s["question"])


def build_question_graph(d: Deps, checkpoint_path: str):
    cfg = d.cfg
    max_attempts = int(cfg.get("flow.max_attempts", 4))
    max_format_retries = int(cfg.get("flow.max_format_retries", 2))
    resend_full = bool(cfg.get("flow.resend_full_prompt_on_feedback", True))
    on_exceed = str(cfg.get("flow.on_exceed", "defer"))
    rescue_after = int(cfg.get("flow.gemini_rescue_after", 3))  # reprovações seguidas do revisor; 0 desativa
    points = cfg.get("forms.points", {}) or {}
    required = bool(cfg.get("forms.required", False))
    shuffle = bool(cfg.get("forms.shuffle_options", True))
    shuffle_grid_rows = bool(cfg.get("forms.shuffle_grid_rows", True))

    def items_for(q: QuestionData, qid: str) -> list[dict]:
        return build_items(q, qid, points, required, shuffle, shuffle_grid_rows)

    # ------------------------------------------------------------------ nós
    def ask_generate(s: QState) -> dict:
        qid, attempt = s["qid"], int(s.get("attempt", 0))
        _say(d, s, "gen", f"geração da questão iniciada (tentativa {attempt + 1})")
        base = d.prompts.question(s["tipo"], s["materia_nivel"], s["spec"], s.get("obs_redacao", ""))
        fb, kind = s.get("feedback"), s.get("fb_kind")
        if fb and kind == "format":
            prompt = d.prompts.reformat_message(fb)
        elif fb:
            footer = d.prompts.feedback_footer(attempt, fb)
            prompt = (base + footer) if resend_full else footer
        else:
            prompt = base
        ensure_service_free(d, "chatgpt", "ChatGPT")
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
        q = parse_question_text(raw, tipo, errors)
        if q is None:
            fixed = gemini_assist(d, s, "reparo", d.gemini.repair_json, raw, tipo, list(errors))
            if fixed is not None:
                errors2: list[str] = []
                q = parse_question_text(fixed, tipo, errors2)
                if q is None:
                    errors.append("reparo pela API Gemini também falhou: " + "; ".join(errors2[:3]))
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
        q, _ = sanitize_question(q)
        _say(d, s, "parse", "resposta interpretada e normalizada")
        return {**CLEAN_OK, "question": q.model_dump(), "format_retries": 0}

    def lint(s: QState) -> dict:
        r = lint_question(_question(s))
        alerts = list(r.warnings)
        if r.errors:
            _say(d, s, "lint", "questão reprovada nas verificações locais; feedback enviado para correção")
            _log(d, s, "lint", "reprovada no lint local: " + " | ".join(r.errors)[:300])
            return {"lint_failed": True, "feedback": r.feedback(), "fb_kind": "lint", "alerts": alerts,
                    "feedback_log": [*(s.get("feedback_log") or []), r.feedback()]}
        _say(d, s, "lint", "verificações locais concluídas" + (f" · {len(alerts)} aviso(s)" if alerts else " · sem alertas"))
        return {"lint_failed": False, "alerts": alerts}

    def ask_validate(s: QState) -> dict:
        _say(d, s, "review", "revisão pelo Gemini web iniciada")
        prompt = d.prompts.validator(s["tipo"], s["materia_nivel"], s["spec"], s.get("alerts", []),
                                     render_for_review(_question(s)))
        key = f"{s['qid']}:val{s.get('attempt', 0)}{'r' if s.get('rescued') else ''}"
        ensure_service_free(d, "gemini", "Gemini (web)")
        try:
            text, _ = d.chats.ask("gemini", key, prompt)
        except WebError as e:
            return web_failure(d, s, "ask_validate", e, "gemini", key, prompt_text=prompt)
        finally:
            d.chats.close("gemini", key)
        return {**CLEAN_OK, "vraw": text}

    def parse_verdict(s: QState) -> dict:
        raw = s["vraw"]
        verdict = read_verdict(raw)
        if verdict is None:
            vr = int(s.get("verdict_retries", 0))
            if vr < 1:
                return {"verdict_retries": vr + 1, "retry_node": "ask_validate", "incident_id": None}
            inc = d.human.open_incident(s["exam_id"], s["qid"], "JSON_UNPARSEABLE", "gemini",
                                        "não consegui ler o veredito do revisor", {"node": "parse_verdict"}, raw_text=raw)
            return {"incident_id": inc, "back_to": "parse_verdict", "retry_node": None}

        approved, fb = judge_verdict(verdict)
        if approved:
            n = len(verdict["problemas"])
            _say(d, s, "review", "questão APROVADA pelo revisor" + (f" · {n} ressalva(s) baixa(s)" if n else ""))
            _log(d, s, "review", "aprovada pelo revisor" + (f" (ressalvas baixas: {n})" if n else ""))
            return {**CLEAN_OK, "verdict": verdict, "approved": True, "verdict_retries": 0}
        _say(d, s, "review", "questão REPROVADA pelo revisor · correções necessárias; voltando à geração")
        _log(d, s, "review", "reprovada pelo revisor: " + truncate(fb, 240))
        return {**CLEAN_OK, "verdict": verdict, "approved": False, "feedback": fb, "fb_kind": "review",
                "verdict_retries": 0, "review_rejections": int(s.get("review_rejections", 0)) + 1,
                "feedback_log": [*(s.get("feedback_log") or []), fb]}

    def revise(s: QState) -> dict:
        if s.get("rescued"):  # a única tentativa da API Gemini também foi reprovada: pula, como sempre
            return {"escalate_reason": "a versão reescrita pela API Gemini também foi reprovada pelo revisor",
                    "to_rescue": False}
        fb = s.get("feedback") or ""
        h = sha1(norm_text(fb))
        hashes = list(s.get("fb_hashes") or [])
        reason = None
        if int(s.get("attempt", 0)) >= max_attempts:
            reason = f"limite de {max_attempts} tentativas atingido"
        elif h in hashes:
            reason = "o mesmo feedback se repetiu: o modelo não está corrigindo o problema"
        # Resgate pela API Gemini: uma tentativa quando as reprovações seguidas do revisor chegam ao limite OU
        # como última chance antes de pular a questão por qualquer motivo do ciclo de revisão.
        wants = (rescue_after > 0 and not s.get("rescue_tried")
                 and (reason is not None or (s.get("fb_kind") == "review"
                                             and int(s.get("review_rejections", 0)) >= rescue_after)))
        if wants:
            why = d.gemini.unavailable_reason()
            if why is None:
                return {"to_rescue": True, "escalate_reason": None}
            _say(d, s, "rescue", f"resgate pela API Gemini NÃO usado: {why}")
        if reason:
            return {"escalate_reason": reason, "to_rescue": False}
        return {"fb_hashes": hashes + [h], "escalate_reason": None, "to_rescue": False}

    def gemini_rescue(s: QState) -> dict:
        """Uma tentativa da API Gemini de corrigir a questão reprovada. Só adota o resultado se ele for legível e
        passar no lint local; nesse caso ele vai ao revisor. Qualquer falha devolve o fluxo ao caminho normal."""
        done = {"to_rescue": False, "rescue_tried": True}
        _say(d, s, "rescue", f"{len(s.get('feedback_log') or [])} feedback(s) sem correção: "
                             "tentando corrigir pela API Gemini antes de pular a questão")
        out = gemini_assist(d, s, "resgate", d.gemini.rescue_question, s["tipo"], s["materia_nivel"], s["spec"],
                            to_json(_question(s), compact=True), (s.get("feedback_log") or [])[-5:])
        if out is None:
            _say(d, s, "rescue", "resgate sem resultado: seguindo o fluxo normal")
            return done
        errors: list[str] = []
        q = parse_question_text(out, s["tipo"], errors)
        if q is None:
            _say(d, s, "rescue", "resgate descartado, resposta da API Gemini ilegível: " + "; ".join(errors[:3]))
            return done
        q, _ = sanitize_question(q)
        r = lint_question(q)
        if r.errors:
            _say(d, s, "rescue", "resgate descartado, versão reprovada no lint local: " + " | ".join(r.errors)[:300])
            return done
        _say(d, s, "rescue", "versão reescrita pela API Gemini enviada ao revisor")
        return {**done, "question": q.model_dump(), "alerts": list(r.warnings), "rescued": True}

    def escalate(s: QState) -> dict:
        reason = s.get("escalate_reason") or "limite de revisões"
        _say(d, s, "review", f"ciclo de revisão encerrado sem aprovação ({reason}); questão encaminhada para decisão humana")
        q = _question(s)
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
        _say(d, s, "forms", "preparando questão para o Google Forms")
        q, _ = sanitize_question(_question(s))
        items = items_for(q, s["qid"])
        errs = forms_lint(items)
        if errs:
            out = gemini_assist(d, s, "ajuste", d.gemini.fix_for_forms, to_json(q), errs)
            q2 = parse_question_text(out, s["tipo"]) if out is not None else None
            if q2 is not None:
                q2, _ = sanitize_question(q2)
                items2 = items_for(q2, s["qid"])
                if not forms_lint(items2):
                    q, items, errs = q2, items2, []
                    _log(d, s, "forms", "formatação ajustada pela API Gemini")
        if errs:
            inc = d.human.open_incident(s["exam_id"], s["qid"], "FORMS_FORMAT", "forms", "; ".join(errs)[:400],
                                        {"node": "format_forms"},
                                        extra_files={"ultima_versao.txt": to_json(q)})
            return {"incident_id": inc, "back_to": "format_forms", "question": q.model_dump()}
        d.chats.close_key(s["qid"])  # a conversa só é fechada depois da aprovação
        return {**CLEAN_OK, "items": items, "question": q.model_dump()}

    def publish(s: QState) -> dict:
        _say(d, s, "publish", "publicação no Google Forms iniciada")
        exam = d.db.exam(s["exam_id"])
        sections = (exam["meta"] or {}).get("sections") or []
        try:
            form_id = exam.get("form_id") or d.extra["ensure_form"]()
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
        notes = "; ".join([*res.warnings, *([RESCUE_NOTE] if s.get("rescued") else [])])
        d.db.update_question(s["exam_id"], s["qid"], status="PUBLISHED", final=s["question"], item_ids=res.item_ids,
                             notes=notes or None, resume_at=None, blocked_by=None)
        _say(d, s, "publish", f"publicação concluída · {len(res.item_ids)} item(ns) criado(s)")
        _log(d, s, "publish", f"publicada no Forms ({len(res.item_ids)} item(ns))" + (f" — {notes}" if notes else ""))
        return {**CLEAN_OK, "status": "PUBLISHED"}

    def finish(status: str):
        def _node(s: QState) -> dict:
            d.db.update_question(s["exam_id"], s["qid"], status=status)
            d.chats.close_key(s["qid"])
            return {"status": status}
        return _node

    def apply_resolution(s: QState) -> dict:
        res = s.get("resolution") or {"action": "retry"}
        a, back = res["action"], s.get("back_to") or "ask_generate"
        upd: dict = {"resolution": None, "next_node": None, "incident_id": None}
        if a in ("abort", "skip"):
            upd["next_node"] = a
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
                q = parse_question_text(text, s["tipo"], errs)
                if q is None:
                    inc = d.human.open_incident(
                        s["exam_id"], s["qid"], "FORMS_FORMAT", "forms",
                        "o JSON colado não é uma questão válida: " + "; ".join(errs[:3]), {"node": "format_forms"},
                        extra_files={"ultima_versao.txt": to_json(_question(s))})
                    upd.update(incident_id=inc, next_node="human_gate")
                else:
                    upd.update(question=q.model_dump(), next_node="format_forms")
            else:
                upd["next_node"] = back
        else:  # retry
            if back == "escalate":  # recomeça a questão do zero, com todos os contadores zerados
                upd.update(attempt=0, feedback=None, fb_kind=None, fb_hashes=[], escalate_reason=None, soft_retries={},
                           review_rejections=0, feedback_log=[], to_rescue=False, rescue_tried=False,
                           rescued=False, next_node="ask_generate")
            else:
                upd["next_node"] = back
        return upd

    # ------------------------------------------------------------------ montagem
    g = StateGraph(QState)
    for name, fn in (("ask_generate", ask_generate), ("parse_question", parse_question), ("lint", lint),
                     ("ask_validate", ask_validate), ("parse_verdict", parse_verdict), ("revise", revise),
                     ("gemini_rescue", gemini_rescue), ("escalate", escalate), ("format_forms", format_forms),
                     ("publish", publish), ("skip", finish("SKIPPED")), ("abort", finish("ABORTED")),
                     ("human_gate", human_gate), ("apply_resolution", apply_resolution)):
        g.add_node(name, fn)

    def edges(src: str, router, *dests: str) -> None:
        g.add_conditional_edges(src, router, {x: x for x in dests})

    edges(START, lambda s: s.get("entry") or "ask_generate", "ask_generate", "format_forms")
    edges("ask_generate", route("parse_question"), "parse_question", "human_gate", "ask_generate")
    edges("parse_question", route("lint"), "lint", "human_gate", "ask_generate")
    edges("lint", lambda s: "revise" if s.get("lint_failed") else "ask_validate", "revise", "ask_validate")
    edges("ask_validate", route("parse_verdict"), "parse_verdict", "human_gate", "ask_validate")
    edges("parse_verdict", route("revise", {"approved": "format_forms"}),
          "human_gate", "ask_validate", "format_forms", "revise")
    edges("revise", lambda s: ("escalate" if s.get("escalate_reason") else "gemini_rescue" if s.get("to_rescue")
                               else "ask_generate"), "escalate", "gemini_rescue", "ask_generate")
    edges("gemini_rescue", lambda s: "ask_validate" if s.get("rescued") else "revise", "ask_validate", "revise")
    edges("escalate", lambda s: "human_gate" if s.get("incident_id") else END, "human_gate", END)
    edges("format_forms", lambda s: "human_gate" if s.get("incident_id") else "publish", "human_gate", "publish")
    edges("publish", lambda s: "human_gate" if s.get("incident_id") else END, "human_gate", END)
    g.add_edge("human_gate", "apply_resolution")
    edges("apply_resolution", lambda s: s["next_node"], "ask_generate", "parse_question", "ask_validate",
          "parse_verdict", "format_forms", "publish", "escalate", "skip", "abort", "human_gate")
    g.add_edge("skip", END)
    g.add_edge("abort", END)

    conn = sqlite3.connect(checkpoint_path, check_same_thread=False)
    return g.compile(checkpointer=SqliteSaver(conn))
