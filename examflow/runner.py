"""Coordena planejamento, formulário, fila de questões, retomadas, pausas e resumo da execução."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

from langgraph.types import Command

from .config import exam_slug
from .errors import ConfigError, FormsAuthError, FormsRejected, FormsTransient, PauseUntil
from .flow_common import Deps
from .forms_client import form_url
from .graph_plan import build_plan_graph
from .graph_question import build_question_graph
from .util import fmt_int, fmt_ts, now, truncate


class RunnerStop(Exception):
    """Interrompe a execução (abort do usuário, disjuntor ou incidente que exige ação fora do terminal)."""


@dataclass
class Outcome:
    kind: str                     # DONE | PAUSED_TIME | PAUSED_HUMAN | ERROR
    values: dict = field(default_factory=dict)
    resume_at: float = 0.0
    service: str = ""
    reason: str = ""
    incident_id: int | None = None
    error: str = ""


class Runner:
    def __init__(self, d: Deps, exam_cfg: dict, wait: bool = True, limit: int | None = None,
                 only: set[str] | None = None, out=None):
        self.d, self.exam_cfg, self.wait, self.limit, self.only = d, exam_cfg, wait, limit, only
        self.out = out or sys.stdout  # resolvido na hora: o stdout pode ter sido trocado depois do import
        d.echo = self.say             # feedback do grafo (uso da API Gemini etc.) vai para o mesmo terminal
        self.slug = exam_slug(exam_cfg)
        meta = {"materia": exam_cfg["materia"], "nivel": exam_cfg["nivel"], "observacoes": exam_cfg.get("observacoes", {})}
        known = d.db.exam_id_by_slug(self.slug)
        old = d.db.exam(known)["meta"] if known else {}
        self.exam_id = d.db.upsert_exam(self.slug, exam_cfg["nome"], {**old, **meta})
        ck = d.cfg.data_dir
        self.qgraph = build_question_graph(d, str(ck / "checkpoints_questions.db"))
        self.pgraph = build_plan_graph(d, str(ck / "checkpoints_plan.db"))
        d.extra["ensure_form"] = self.ensure_form
        self.materia_nivel = f"{exam_cfg['materia']} — {exam_cfg['nivel']}"
        self.consecutive_human = 0
        self.err_counts: dict[str, int] = {}
        self.deferred: set[str] = set()   # questões com incidente aberto nesta passada
        self.interactive = d.human.interactive

    # ------------------------------------------------------------------ saída
    def say(self, msg: str) -> None:
        print(msg, file=self.out, flush=True)

    # ------------------------------------------------------------------ avanço genérico
    @staticmethod
    def _pending_incident(snap) -> int | None:
        for t in snap.tasks:
            for i in getattr(t, "interrupts", ()) or ():
                v = getattr(i, "value", None)
                if isinstance(v, dict) and "incident_id" in v:
                    return int(v["incident_id"])
        return None

    def advance(self, graph, thread: str, init: dict) -> Outcome:
        cfgx = {"configurable": {"thread_id": thread}, "recursion_limit": 200}
        asked: set[int] = set()
        while True:
            snap = graph.get_state(cfgx)
            if not snap.values:
                inp = init
            elif snap.next:
                inc = self._pending_incident(snap)
                if inc is not None:
                    res = self.d.human.resolution(inc)
                    if res is None and self.interactive and inc not in asked:
                        asked.add(inc)
                        res = self.d.human.ask_interactive(inc)
                    if res is None:
                        return Outcome("PAUSED_HUMAN", incident_id=inc)
                    inp = Command(resume=res)
                else:
                    inp = None
            else:
                return Outcome("DONE", values=dict(snap.values))
            try:
                graph.invoke(inp, cfgx)
            except PauseUntil as p:
                return Outcome("PAUSED_TIME", resume_at=p.resume_at, service=p.service, reason=p.reason)
            except KeyboardInterrupt:
                raise
            except Exception as e:  # noqa: BLE001
                return Outcome("ERROR", error=f"{type(e).__name__}: {e}")

    # ------------------------------------------------------------------ formulário
    def form_name(self) -> str:
        pat = self.d.cfg.get("forms.name_pattern", "{nome}")
        return pat.format(nome=self.exam_cfg["nome"], materia=self.exam_cfg["materia"], nivel=self.exam_cfg["nivel"])

    def ensure_form(self) -> str:
        exam = self.d.db.exam(self.exam_id)
        if exam.get("form_id"):
            return exam["form_id"]
        fid = self.d.forms.ensure_exam_form(self.form_name(), self.d.cfg.get("forms.template_id") or None,
                                            self.d.cfg.get("forms.folder_id") or None)
        self.d.db.set_exam(self.exam_id, form_id=fid)
        for w in getattr(self.d.forms, "last_warnings", []) or []:
            self.say(f"[aviso] {w}")
        self.say(f"Formulário: {form_url(fid)}")
        return fid

    def _setup_form(self) -> None:
        while True:
            try:
                self.ensure_form()
                return
            except FormsAuthError as e:
                self._runner_incident("FORMS_AUTH", str(e))
            except FormsTransient as e:
                self.say(f"[pausa] Google indisponível: {e}. Nova tentativa em {int(e.retry_after)}s.")
                self._sleep_until(now() + e.retry_after)
            except FormsRejected as e:
                self._runner_incident("FORMS_ERROR", str(e))

    def _runner_incident(self, kind: str, message: str, qid: str | None = None) -> None:
        """Incidente fora do grafo: no terminal interativo resolve na hora; senão, para a execução."""
        inc = self.d.human.open_incident(self.exam_id, qid, kind, "forms", message, {"node": "runner"})
        res = self.d.human.resolution(inc)
        if res is None and self.interactive:
            res = self.d.human.ask_interactive(inc)
        if res is None:
            raise RunnerStop(f"Incidente {inc} ({kind}) precisa de você: python -m examflow resolve {inc} --action retry "
                             f"(veja data/incidents/{inc}/README.md) e rode de novo.")
        if res["action"] in ("abort", "skip"):
            raise RunnerStop("Execução interrompida pelo usuário.")

    # ------------------------------------------------------------------ plano
    def ensure_plan(self) -> None:
        exam = self.d.db.exam(self.exam_id)
        if exam["plan_status"] == "DONE":
            return
        try:  # o prompt do nível precisa existir ANTES de abrir qualquer navegador
            self.d.prompts.check_plan(self.exam_cfg)
        except ConfigError as e:
            raise RunnerStop(str(e)) from e
        self.say(f"Gerando o plano (Claude, nível {self.exam_cfg['nivel']})…")
        while True:
            out = self.advance(self.pgraph, f"plan:{self.exam_id}", {"exam_id": self.exam_id, "exam": self.exam_cfg})
            if out.kind == "DONE":
                if out.values.get("status") == "ABORTED":
                    raise RunnerStop("Plano cancelado.")
                n = len(self.d.db.questions(self.exam_id))
                self.say(f"\n[ETAPA CONCLUÍDA] Planejamento · {n} questões registradas no banco.")
                return
            if out.kind == "PAUSED_TIME":
                self._handle_timed(out, None)
                if not self.wait:
                    raise RunnerStop(f"Plano em pausa até {fmt_ts(out.resume_at)} ({out.reason}).")
                continue
            if out.kind == "PAUSED_HUMAN":
                raise RunnerStop(f"O plano precisa de você: incidente {out.incident_id} "
                                 f"(python -m examflow incidents). Depois rode de novo.")
            raise RunnerStop(f"Erro inesperado ao gerar o plano: {out.error}")

    # ------------------------------------------------------------------ espera
    def _handle_timed(self, out: Outcome, qid: str | None) -> None:
        if qid:
            self.d.db.update_question(self.exam_id, qid, status="PAUSED_TIME", resume_at=out.resume_at, blocked_by=out.service)
        self.say(f"[pausa] {out.reason} — retoma por volta de {fmt_ts(out.resume_at)}.")
        if self.wait:
            self._sleep_until(out.resume_at)

    def _sleep_until(self, ts: float) -> None:
        last_beat = 0.0
        while now() < ts:
            self.d.human.renotify_due()
            if now() - last_beat > 300:
                self.say(f"  … aguardando até {fmt_ts(ts)} (Ctrl+C para sair; o progresso está salvo)")
                last_beat = now()
            self.d.sleeper(min(30.0, max(1.0, ts - now())))

    # ------------------------------------------------------------------ fila
    def _thread(self, q: dict) -> str:
        return f"{self.exam_id}:{q['qid']}:{q['run_no']}"

    def _init_state(self, q: dict, **extra) -> dict:
        meta = self.d.db.exam(self.exam_id)["meta"] or {}
        return {"exam_id": self.exam_id, "qid": q["qid"], "tipo": q["tipo"], "spec": q["spec"], "section": q["section"],
                "section_idx": q["section_idx"], "materia_nivel": self.materia_nivel,
                "obs_redacao": meta.get("obs_redacao", ""), "attempt": 0, **extra}

    def _review_resolution(self, q: dict) -> bool:
        """NEEDS_REVIEW com incidente resolvido: aplica a decisão do humano. Devolve True se algo mudou."""
        if not q.get("incident_id"):
            return False
        inc = self.d.db.incident(q["incident_id"])
        if inc["status"] != "RESOLVED" or inc["kind"] != "LOOP_EXCEEDED":
            return False
        a = (inc["resolution"] or {}).get("action")
        if a == "accept":
            self.d.db.update_question(self.exam_id, q["qid"], status="RUNNING", run_no=q["run_no"] + 1, incident_id=None)
            q2 = self.d.db.question(self.exam_id, q["qid"])
            self.say(f"[{q['qid']}] aceita manualmente; publicando…")
            self._run_one(q2, entry_state={"entry": "format_forms", "question": q["final"]})
        elif a == "retry":
            self.d.db.update_question(self.exam_id, q["qid"], status="PENDING", run_no=q["run_no"] + 1, attempts=0,
                                      chat_url=None, incident_id=None)
            self.say(f"[{q['qid']}] reiniciada do zero.")
        elif a == "abort":
            self.d.db.update_question(self.exam_id, q["qid"], status="ABORTED", incident_id=None)
            raise RunnerStop("Execução interrompida pelo usuário.")
        else:
            self.d.db.update_question(self.exam_id, q["qid"], status="SKIPPED", incident_id=None)
        return True

    def _settle_service_down(self, q: dict) -> bool:
        """Questão parada por SERVICE_DOWN cujo incidente já foi resolvido: aplica a decisão. True se tratou a questão."""
        if q["status"] != "PAUSED_HUMAN" or not q.get("incident_id"):
            return False
        inc = self.d.db.incident(q["incident_id"])
        if inc["kind"] != "SERVICE_DOWN" or inc["status"] != "RESOLVED":
            return False
        act = (inc["resolution"] or {}).get("action")
        self.err_counts.pop(q["qid"], None)
        if act == "abort":
            raise RunnerStop("Execução interrompida pelo usuário.")
        if act == "skip":
            self.d.db.update_question(self.exam_id, q["qid"], status="SKIPPED")
        else:
            self.d.db.update_question(self.exam_id, q["qid"], status="PENDING", incident_id=None)
        return True

    def _runnable(self) -> list[dict]:
        rows = self.d.db.questions(self.exam_id)
        out = []
        for q in rows:
            if self.only and q["qid"] not in self.only:
                continue
            if q["qid"] in self.deferred:
                continue
            st = q["status"]
            if st in ("PENDING", "RUNNING", "PAUSED_HUMAN"):  # PAUSED_HUMAN: advance() retoma se o incidente foi resolvido
                out.append(q)
            elif st == "PAUSED_TIME" and (q.get("resume_at") or 0) <= now():
                out.append(q)
            elif st == "NEEDS_REVIEW" and q.get("incident_id"):
                inc = self.d.db.incident(q["incident_id"])
                if inc["status"] == "RESOLVED":
                    out.append(q)
        return out

    def _run_one(self, q: dict, entry_state: dict | None = None) -> Outcome:
        init = self._init_state(q, **(entry_state or {}))
        out = self.advance(self.qgraph, self._thread(q), init)
        qid = q["qid"]
        if out.kind == "DONE":
            self.consecutive_human = 0
            self.err_counts.pop(qid, None)
            st = out.values.get("status") or self.d.db.question(self.exam_id, qid)["status"]
            qrow = self.d.db.question(self.exam_id, qid)
            tema = (qrow.get("spec") or {}).get("tema", "tema não informado")
            if st == "PUBLISHED":
                self.say(f"\n[RESULTADO] {qid} · {tema}")
                self.say("\tStatus: PUBLICADA no Google Forms")
                self.say(f"\tConcluída em: {fmt_ts(qrow.get('updated'))}")
                self.say(f"\tItens Forms: {', '.join(qrow.get('item_ids') or []) or 'não informado'}")
                exam = self.d.db.exam(self.exam_id)
                if exam.get("form_id"):
                    self.say(f"\tFormulário: {form_url(exam['form_id'])}")
                if qrow.get("notes"):
                    self.say(f"\tObservações: {qrow['notes']}")
            else:
                self.say(f"\n[RESULTADO] {qid} · {tema}")
                self.say(f"\tStatus: {st}")
            if st == "ABORTED":
                raise RunnerStop("Execução interrompida pelo usuário.")
        elif out.kind == "PAUSED_TIME":
            self._handle_timed(out, qid)
        elif out.kind == "PAUSED_HUMAN":
            self.d.db.update_question(self.exam_id, qid, status="PAUSED_HUMAN", incident_id=out.incident_id)
            self.deferred.add(qid)
            self.consecutive_human += 1
            self.say(f"[{qid}] aguardando você: incidente {out.incident_id} (python -m examflow incidents)")
            limit = int(self.d.cfg.get("flow.max_consecutive_incidents", 3))
            if self.consecutive_human >= limit:
                raise RunnerStop(f"{limit} questões seguidas pararam em incidentes: provavelmente é um problema geral "
                                 "(login expirado, seletor mudou, limite do plano). Resolva os incidentes abertos e rode de novo.")
        else:  # ERROR
            n = self.err_counts[qid] = self.err_counts.get(qid, 0) + 1
            self.d.db.log(self.exam_id, qid, "error", out.error)
            self.say(f"[{qid}] erro inesperado ({n}/3): {truncate(out.error, 200)}")
            self.d.db.update_question(self.exam_id, qid, status="PAUSED_TIME", resume_at=now() + 60 * n, blocked_by="erro",
                                      notes=truncate(out.error, 500))
            if n >= 3:
                inc = self.d.human.open_incident(self.exam_id, qid, "SERVICE_DOWN", "interno",
                                                 f"3 erros seguidos: {truncate(out.error, 300)}", {"node": "runner"})
                self.d.db.update_question(self.exam_id, qid, status="PAUSED_HUMAN", incident_id=inc)
                self.deferred.add(qid)
                self.say(f"[{qid}] parado: incidente {inc}.")
        return out

    # ------------------------------------------------------------------ principal
    def run(self) -> dict:
        try:
            self.ensure_plan()
            self._setup_form()
            if hasattr(self.d.gemini, "status_line"):
                self.say(self.d.gemini.status_line())
            done = 0
            while True:
                cand = self._runnable()
                if not cand:
                    waits = [q["resume_at"] for q in self.d.db.questions(self.exam_id, "PAUSED_TIME") if q.get("resume_at")]
                    if waits and self.wait:
                        self._sleep_until(min(waits))
                        continue
                    break
                q = cand[0]
                if self.limit is not None and done >= self.limit:
                    break
                if q["status"] == "NEEDS_REVIEW":
                    self._review_resolution(q)
                    continue
                if self._settle_service_down(q):
                    continue
                self.say(f"[{q['qid']}] {q['section']} · {q['tipo']}")
                out = self._run_one(q)
                if out.kind == "DONE":
                    done += 1
                if out.kind == "PAUSED_TIME" and not self.wait:
                    break
        except RunnerStop as e:
            self.say(f"\n[parada] {e}")
        except KeyboardInterrupt:
            self.say("\n[interrompido] O progresso está salvo; rode de novo para continuar.")
        finally:
            self.d.chats.close_all()
        return self.summary()

    def _say_gemini_usage(self, saved: int) -> None:
        """Uso da API Gemini nesta execução (chamadas, cache, tokens) e quantas questões o resgate salvou."""
        session = getattr(self.d.gemini, "session", None) or {}
        names = {"repair": "reparo de JSON", "formsfix": "ajuste p/ Forms", "rescue": "resgate"}
        parts = [f"{names.get(k, k)}: {v['calls']} chamada(s)" + (f" + {v['cached']} em cache" if v["cached"] else "")
                 + f", {fmt_int(v['tokens'])} tokens" for k, v in session.items()]
        if parts or saved:
            self.say("API Gemini nesta execução → " + (" | ".join(parts) or "sem chamadas")
                     + f" | questões salvas pelo resgate: {saved}")
        if hasattr(self.d.gemini, "today_line"):
            self.say(f"API Gemini {self.d.gemini.today_line()}")

    def summary(self) -> dict:
        rows = self.d.db.questions(self.exam_id)
        counts: dict[str, int] = {}
        for r in rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        exam = self.d.db.exam(self.exam_id)
        s = {"total": len(rows), "por_status": counts,
             "formulario": form_url(exam["form_id"]) if exam.get("form_id") else None,
             "incidentes_abertos": [i["id"] for i in self.d.db.incidents(True)]}
        self.say("\n=== Resumo ===")
        self.say(f"Questões: {s['total']}  " + "  ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        saved = sum(1 for r in rows if r["status"] == "PUBLISHED" and "API Gemini" in (r.get("notes") or ""))
        self._say_gemini_usage(saved)
        if s["formulario"]:
            self.say(f"Formulário: {s['formulario']}")
        if s["incidentes_abertos"]:
            self.say("Incidentes abertos: " + ", ".join(map(str, s["incidentes_abertos"])) +
                     "  (python -m examflow incidents)")
        return s
