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
