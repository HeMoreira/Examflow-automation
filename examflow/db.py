"""Persistência SQLite do estado da prova, questões, incidentes, cache, cotas, eventos e uso da API."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .util import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS exams(
  id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE, name TEXT, meta TEXT,
  form_id TEXT, plan_json TEXT, plan_status TEXT DEFAULT 'PENDING', created REAL);
CREATE TABLE IF NOT EXISTS questions(
  exam_id INTEGER, qid TEXT, ord INTEGER, section_idx INTEGER, section TEXT, tipo TEXT,
  spec TEXT, status TEXT DEFAULT 'PENDING', run_no INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0,
  chat_url TEXT, final TEXT, notes TEXT, item_ids TEXT, resume_at REAL, blocked_by TEXT,
  incident_id INTEGER, updated REAL, PRIMARY KEY(exam_id, qid));
CREATE TABLE IF NOT EXISTS incidents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id INTEGER, qid TEXT, kind TEXT, service TEXT,
  message TEXT, payload TEXT, status TEXT DEFAULT 'OPEN', resolution TEXT,
  created REAL, resolved REAL, notified REAL);
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, value TEXT, created REAL);
CREATE TABLE IF NOT EXISTS quota(model TEXT, day TEXT, count INTEGER DEFAULT 0, PRIMARY KEY(model, day));
CREATE TABLE IF NOT EXISTS quota_block(model TEXT PRIMARY KEY, until REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS minute_log(model TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS token_usage(model TEXT, day TEXT, prompt INTEGER DEFAULT 0, output INTEGER DEFAULT 0,
  total INTEGER DEFAULT 0, PRIMARY KEY(model, day));
CREATE TABLE IF NOT EXISTS service_block(service TEXT PRIMARY KEY, until REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, exam_id INTEGER, qid TEXT, level TEXT, msg TEXT);
"""


class DB:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- genérico ----------
    def q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, args).fetchall()

    def x(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur

    def log(self, exam_id: int | None, qid: str | None, level: str, msg: str) -> None:
        self.x("INSERT INTO events(ts,exam_id,qid,level,msg) VALUES(?,?,?,?,?)", (now(), exam_id, qid, level, msg))

    # ---------- provas ----------
    def upsert_exam(self, slug: str, name: str, meta: dict) -> int:
        row = self.q("SELECT id FROM exams WHERE slug=?", (slug,))
        if row:
            self.x("UPDATE exams SET name=?, meta=? WHERE slug=?", (name, json.dumps(meta, ensure_ascii=False), slug))
            return row[0]["id"]
        cur = self.x(
            "INSERT INTO exams(slug,name,meta,created) VALUES(?,?,?,?)",
            (slug, name, json.dumps(meta, ensure_ascii=False), now()),
        )
        return int(cur.lastrowid)

    def delete_exam(self, exam_id: int) -> list[int]:
        """Remove uma prova e seus registros exclusivos, sem tocar em dados globais."""
        incident_rows = self.q("SELECT id FROM incidents WHERE exam_id=?", (exam_id,))
        incident_ids = [int(r["id"]) for r in incident_rows]
        with self.conn:
            self.conn.execute("DELETE FROM events WHERE exam_id=?", (exam_id,))
            self.conn.execute("DELETE FROM incidents WHERE exam_id=?", (exam_id,))
            self.conn.execute("DELETE FROM questions WHERE exam_id=?", (exam_id,))
            self.conn.execute("DELETE FROM exams WHERE id=?", (exam_id,))
        return incident_ids

    def exam_id_by_slug(self, slug: str) -> int | None:
        row = self.q("SELECT id FROM exams WHERE slug=?", (slug,))
        return int(row[0]["id"]) if row else None

    def exam(self, exam_id: int) -> dict:
        r = self.q("SELECT * FROM exams WHERE id=?", (exam_id,))[0]
        d = dict(r)
        d["meta"] = json.loads(d["meta"] or "{}")
        d["plan"] = json.loads(d["plan_json"]) if d.get("plan_json") else None
        return d

    def set_exam(self, exam_id: int, **fields: Any) -> None:
        for k, v in fields.items():
            if k == "plan":
                k, v = "plan_json", json.dumps(v, ensure_ascii=False)
            self.x(f"UPDATE exams SET {k}=? WHERE id=?", (v, exam_id))

    # ---------- questões ----------
    def add_questions(self, exam_id: int, items: list[dict]) -> None:
        for it in items:
            self.x(
                "INSERT OR IGNORE INTO questions(exam_id,qid,ord,section_idx,section,tipo,spec,updated) VALUES(?,?,?,?,?,?,?,?)",
                (exam_id, it["qid"], it["ord"], it["section_idx"], it["section"], it["tipo"],
                 json.dumps(it["spec"], ensure_ascii=False), now()),
            )

    def questions(self, exam_id: int, status: str | tuple | None = None) -> list[dict]:
        sql, args = "SELECT * FROM questions WHERE exam_id=?", [exam_id]
        if status:
            sts = (status,) if isinstance(status, str) else tuple(status)
            sql += f" AND status IN ({','.join('?' * len(sts))})"
            args += list(sts)
        sql += " ORDER BY ord"
        return [self._qrow(r) for r in self.q(sql, tuple(args))]

    def question(self, exam_id: int, qid: str) -> dict:
        rows = self.q("SELECT * FROM questions WHERE exam_id=? AND qid=?", (exam_id, qid))
        if not rows:
            raise KeyError(qid)
        return self._qrow(rows[0])

    @staticmethod
    def _qrow(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("spec", "final", "item_ids"):
            d[k] = json.loads(d[k]) if d.get(k) else None
        return d

    def update_question(self, exam_id: int, qid: str, **fields: Any) -> None:
        for k, v in fields.items():
            if k in ("spec", "final", "item_ids") and v is not None:
                v = json.dumps(v, ensure_ascii=False)
            self.x(f"UPDATE questions SET {k}=?, updated=? WHERE exam_id=? AND qid=?", (v, now(), exam_id, qid))

    # ---------- incidentes ----------
    def create_incident(self, exam_id: int | None, qid: str | None, kind: str, service: str, message: str,
                        payload: dict) -> int:
        cur = self.x(
            "INSERT INTO incidents(exam_id,qid,kind,service,message,payload,created) VALUES(?,?,?,?,?,?,?)",
            (exam_id, qid, kind, service, message, json.dumps(payload, ensure_ascii=False), now()),
        )
        return int(cur.lastrowid)

    def open_incident_for(self, exam_id: int | None, qid: str | None, kind: str) -> dict | None:
        rows = self.q(
            "SELECT * FROM incidents WHERE status='OPEN' AND kind=? AND IFNULL(exam_id,-1)=IFNULL(?, -1) AND IFNULL(qid,'')=IFNULL(?, '')",
            (kind, exam_id, qid),
        )
        return self._irow(rows[0]) if rows else None

    def incident(self, inc_id: int) -> dict:
        rows = self.q("SELECT * FROM incidents WHERE id=?", (inc_id,))
        if not rows:
            raise KeyError(inc_id)
        return self._irow(rows[0])

    def incidents(self, open_only: bool = True) -> list[dict]:
        sql = "SELECT * FROM incidents" + (" WHERE status='OPEN'" if open_only else "") + " ORDER BY id"
        return [self._irow(r) for r in self.q(sql)]

    @staticmethod
    def _irow(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d["payload"] or "{}")
        d["resolution"] = json.loads(d["resolution"]) if d.get("resolution") else None
        return d

    def resolve_incident(self, inc_id: int, resolution: dict) -> None:
        self.x("UPDATE incidents SET status='RESOLVED', resolution=?, resolved=? WHERE id=?",
               (json.dumps(resolution, ensure_ascii=False), now(), inc_id))

    def touch_incident_notified(self, inc_id: int) -> None:
        self.x("UPDATE incidents SET notified=? WHERE id=?", (now(), inc_id))

    # ---------- cache ----------
    def cache_get(self, key: str) -> str | None:
        r = self.q("SELECT value FROM cache WHERE key=?", (key,))
        return r[0]["value"] if r else None

    def cache_set(self, key: str, value: str) -> None:
        self.x("INSERT OR REPLACE INTO cache(key,value,created) VALUES(?,?,?)", (key, value, now()))

    # ---------- cota ----------
    def quota_count(self, model: str, day: str) -> int:
        r = self.q("SELECT count FROM quota WHERE model=? AND day=?", (model, day))
        return int(r[0]["count"]) if r else 0

    def quota_inc(self, model: str, day: str) -> None:
        self.x("INSERT INTO quota(model,day,count) VALUES(?,?,1) ON CONFLICT(model,day) DO UPDATE SET count=count+1",
               (model, day))
        self.x("INSERT INTO minute_log(model,ts) VALUES(?,?)", (model, now()))

    def tokens_add(self, model: str, day: str, prompt: int, output: int, total: int) -> None:
        self.x("INSERT INTO token_usage(model,day,prompt,output,total) VALUES(?,?,?,?,?) ON CONFLICT(model,day) DO UPDATE "
               "SET prompt=prompt+excluded.prompt, output=output+excluded.output, total=total+excluded.total",
               (model, day, prompt, output, total))

    def usage_today(self, day: str) -> tuple[int, int]:
        """(chamadas, tokens) gastos hoje na API Gemini, somando todos os modelos."""
        calls = self.q("SELECT SUM(count) AS n FROM quota WHERE day=?", (day,))[0]["n"] or 0
        tokens = self.q("SELECT SUM(total) AS n FROM token_usage WHERE day=?", (day,))[0]["n"] or 0
        return int(calls), int(tokens)

    def minute_hits(self, model: str, since: float) -> list[float]:
        return [r["ts"] for r in self.q("SELECT ts FROM minute_log WHERE model=? AND ts>=? ORDER BY ts", (model, since))]

    def quota_block(self, model: str, until: float, reason: str) -> None:
        self.x("INSERT OR REPLACE INTO quota_block(model,until,reason) VALUES(?,?,?)", (model, until, reason))

    def quota_blocked_until(self, model: str) -> float:
        r = self.q("SELECT until FROM quota_block WHERE model=?", (model,))
        return float(r[0]["until"]) if r else 0.0

    # ---------- bloqueio de serviços web ----------
    def service_block(self, service: str, until: float, reason: str) -> None:
        self.x("INSERT OR REPLACE INTO service_block(service,until,reason) VALUES(?,?,?)", (service, until, reason))

    def service_blocked_until(self, service: str) -> float:
        r = self.q("SELECT until FROM service_block WHERE service=?", (service,))
        return float(r[0]["until"]) if r else 0.0
