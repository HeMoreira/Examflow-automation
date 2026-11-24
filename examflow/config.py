"""Carrega YAML e ambiente, resolve caminhos e valida/identifica arquivos de prova."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from .util import slugify


class Cfg:
    """Acesso a config.yaml por caminho pontuado: cfg.get('gemini.tiers.simple')."""

    def __init__(self, data: dict, root: Path):
        self.data = data or {}
        self.root = Path(root)

    def get(self, path: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in path.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return default
        return cur

    def path(self, key: str, default: str) -> Path:
        p = Path(self.get(f"paths.{key}", default))
        return p if p.is_absolute() else self.root / p

    @property
    def data_dir(self) -> Path:
        d = self.path("data_dir", "data")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def prompts_dir(self) -> Path:
        return self.path("prompts_dir", "prompts")

    @property
    def secrets_dir(self) -> Path:
        d = self.path("secrets_dir", "secrets")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def profiles_dir(self) -> Path:
        d = self.path("profiles_dir", "data/profiles")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def incidents_dir(self) -> Path:
        d = self.data_dir / "incidents"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def shots_dir(self) -> Path:
        d = self.data_dir / "shots"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def env(self, name: str, default: str | None = None) -> str | None:
        return os.environ.get(name, default)


def load_config(path: str | os.PathLike | None = None) -> Cfg:
    p = Path(path) if path else Path.cwd() / "config.yaml"
    root = p.parent.resolve()
    try:
        from dotenv import load_dotenv

        load_dotenv(root / ".env")
    except ImportError:  # python-dotenv é opcional
        pass
    with open(p, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return Cfg(data, root)


def exam_slug(exam: dict) -> str:
    """Identificador da prova (chave no banco e nome da pasta de dados)."""
    return slugify(exam.get("slug") or exam["nome"])


def load_exam_file(path: str | os.PathLike) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    for k in ("nome", "materia", "nivel"):
        if not data.get(k):
            raise ValueError(f"Arquivo da prova '{path}' precisa do campo '{k}'.")
    data.setdefault("observacoes", {})
    return data
