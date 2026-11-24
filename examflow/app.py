"""Monta as dependências: modo real (Chrome + Gemini API + Google Forms) ou --dry-run (tudo simulado)."""
from __future__ import annotations

import shutil
import time

from .db import DB
from .flow_common import Deps
from .human import Human
from .levels import LevelRegistry
from .prompts import PromptStore
from .quota import QuotaManager

DRY_SCENARIO = {
    "q002": {"bad_first": True},                     # 1ª versão viola o lint -> feedback local, sem gastar o revisor
    "q003": {"gen": ["unclosed", "clean"]},          # JSON sem fechamento: reparo local
    "q004": {"reject": 1},                           # revisor reprova uma vez e depois aprova
    "q005": {"gen": ["alias"]},                      # nomes de campos diferentes
    "q006": {"reject": "always"},                    # feedback repetido -> escalona (LOOP_EXCEEDED)
}


def build_deps(cfg, dry_run: bool = False, interactive: bool | None = None, fresh: bool = False,
               scenario: dict | None = None) -> Deps:
    if dry_run:
        cfg.data.setdefault("paths", {})["data_dir"] = "data/dryrun"
        cfg.data.setdefault("flow", {})["auto_retry_wait_seconds"] = 0
        if fresh:
            shutil.rmtree(cfg.data_dir, ignore_errors=True)
    db = DB(cfg.data_dir / "state.db")
    human = Human(cfg, db, interactive)
    prompts = PromptStore(cfg.prompts_dir, LevelRegistry.from_cfg(cfg))
    quota = QuotaManager(db, cfg)
    if dry_run:
        from .fakes import FakeChats, FakeForms, FakeGemini
        return Deps(cfg, db, human, FakeChats(scenario if scenario is not None else DRY_SCENARIO), FakeGemini(),
                    FakeForms(cfg.data_dir / "forms_simulado.json"), prompts, time.sleep, True)
    from .browser import BrowserManager, ChatPool
    from .forms_client import GoogleFormsClient
    from .gemini_api import GeminiAPI
    bm = BrowserManager(cfg)
    d = Deps(cfg, db, human, ChatPool(cfg, bm), GeminiAPI(cfg, db, quota, prompts), GoogleFormsClient(cfg), prompts,
             time.sleep, False)
    d.extra["browser_manager"] = bm
    d.extra["quota"] = quota
    return d
