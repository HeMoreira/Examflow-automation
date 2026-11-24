import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture
def env(tmp_path):
    """Projeto temporário com prompts e config reais, dados isolados."""
    shutil.copytree(ROOT / "prompts", tmp_path / "prompts")
    shutil.copy(ROOT / "config.yaml", tmp_path / "config.yaml")
    from examflow.config import load_config
    cfg = load_config(tmp_path / "config.yaml")
    cfg.data["paths"] = {"data_dir": "data", "prompts_dir": "prompts", "secrets_dir": "secrets",
                         "profiles_dir": "data/profiles"}
    cfg.data["flow"]["auto_retry_wait_seconds"] = 0
    return cfg


EXAM = {"nome": "Prova Teste", "materia": "HTML", "nivel": "Básico", "observacoes": {}}


@pytest.fixture
def make(env):
    from examflow.app import build_deps
    from examflow.runner import Runner

    def _make(scenario=None, exam=None, **kw):
        d = build_deps(env, dry_run=True, interactive=False, scenario=scenario or {})
        d.sleeper = lambda s: None
        return d, lambda **k: Runner(d, exam or EXAM, wait=k.pop("wait", False), **k)
    return _make
