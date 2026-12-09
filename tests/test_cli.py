"""CLI de ponta a ponta em --dry-run (nada vai a navegador, API ou Google)."""
import json

import yaml

from examflow.cli import main

from conftest import EXAM


def write_exam(tmp_path, **over):
    path = tmp_path / "prova.yaml"
    path.write_text(yaml.safe_dump({**EXAM, **over}, allow_unicode=True), encoding="utf-8")
    return str(path)


def run(env, *args):
    return main(["--config", str(env.root / "config.yaml"), *args])


def test_dry_run_status_review_export(env, tmp_path, capsys):
    exam = write_exam(tmp_path)
    assert run(env, "run", exam, "--dry-run", "--fresh", "--no-wait", "--no-interactive") == 0
    out = capsys.readouterr().out
    assert "PUBLISHED=5" in out and "NEEDS_REVIEW=1" in out
    assert run(env, "status", exam, "--dry-run") == 0 and "q001" in capsys.readouterr().out
    assert run(env, "export", exam, "--dry-run") == 0
    exported = next((env.root / "data" / "dryrun").rglob("export.json"))
    assert len(json.loads(exported.read_text(encoding="utf-8"))) == 6
    assert run(env, "incidents", "--dry-run") == 0


def test_commands_report_exam_not_started(env, tmp_path, capsys):
    exam = write_exam(tmp_path, nome="Prova que nunca rodou")
    assert run(env, "status", exam, "--dry-run") == 0
    assert "ainda não foi iniciada" in capsys.readouterr().out
    assert run(env, "export", exam, "--dry-run") == 0
    assert "não iniciada" in capsys.readouterr().out


def test_doctor_lists_levels(env, capsys):
    run(env, "doctor")
    out = capsys.readouterr().out
    assert "basico: prompts/plan_basico.md" in out and "plan_intermediario.md" in out


def test_remove_exam_purges_only_local_exam_data(env, tmp_path, capsys):
    from examflow.db import DB
    from examflow.config import exam_slug

    exam = {"nome": "Prova Para Remover", "materia": "HTML", "nivel": "Básico", "observacoes": {}}
    exam_file = write_exam(tmp_path, **exam)
    slug = exam_slug(exam)
    db = DB(env.data_dir / "state.db")
    eid = db.upsert_exam(slug, exam["nome"], {"materia": "HTML"})
    db.add_questions(eid, [{"qid": "q001", "ord": 1, "section_idx": 0,
                            "section": "Seção", "tipo": "multipla_escolha", "spec": {}}])
    incident_id = db.create_incident(eid, "q001", "TEST", "chatgpt", "falha", {})
    db.log(eid, "q001", "test", "evento")
    db.cache_set("global-cache", "preservar")
    db.conn.close()

    incident_dir = env.incidents_dir / str(incident_id)
    incident_dir.mkdir(parents=True)
    (incident_dir / "README.md").write_text("artefato")
    exam_dir = env.data_dir / slug
    exam_dir.mkdir(parents=True)
    (exam_dir / "plano.json").write_text("{}")

    plan_db = env.data_dir / "checkpoints_plan.db"
    questions_db = env.data_dir / "checkpoints_questions.db"
    for path, rows in (
        (plan_db, [(f"plan:{eid}",), ("plan:999",)]),
        (questions_db, [(f"{eid}:q001:0",), ("999:q001:0",)]),
    ):
        conn = __import__("sqlite3").connect(path)
        conn.execute("CREATE TABLE checkpoints(thread_id TEXT)")
        conn.executemany("INSERT INTO checkpoints(thread_id) VALUES(?)", rows)
        conn.commit()
        conn.close()

    assert run(env, "remove", exam_file) == 1
    assert "acrescente --yes" in capsys.readouterr().out
    assert run(env, "remove", exam_file, "--yes") == 0
    out = capsys.readouterr().out
    assert "não foi alterado" in out

    db = DB(env.data_dir / "state.db")
    assert db.exam_id_by_slug(slug) is None
    assert db.cache_get("global-cache") == "preservar"
    assert db.q("SELECT * FROM events WHERE exam_id=?", (eid,)) == []
    assert not incident_dir.exists() and not exam_dir.exists()

    for path, remaining in ((plan_db, ["plan:999"]), (questions_db, ["999:q001:0"])):
        conn = __import__("sqlite3").connect(path)
        assert [r[0] for r in conn.execute("SELECT thread_id FROM checkpoints")] == remaining
        conn.close()
    db.conn.close()
