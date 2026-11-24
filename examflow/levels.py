"""Níveis de prova (básico, intermediário...) e o prompt de plano de cada um.

O mapa vive em config.yaml (`levels`). Cada nível aponta para o arquivo de prompt de plano, relativo a `prompts/`.
Para liberar um nível novo basta criar o arquivo do prompt (a configuração já aponta para ele)."""
from __future__ import annotations

from dataclasses import dataclass

from .errors import ConfigError
from .util import norm_key

# Usado quando o config.yaml não tem a seção `levels` (instalações antigas): só o nível básico, como sempre foi.
DEFAULT_LEVELS = {"basico": {"plan_prompt": "plan_basico.md"}}


@dataclass(frozen=True)
class Level:
    key: str          # forma normalizada: "basico", "intermediario"
    plan_prompt: str  # arquivo relativo a prompts_dir


class LevelRegistry:
    def __init__(self, levels: dict | None = None):
        self._levels: dict[str, Level] = {}
        for name, spec in (levels or DEFAULT_LEVELS).items():
            plan = (spec or {}).get("plan_prompt")
            if not plan:
                raise ConfigError(f"levels.{name} em config.yaml precisa de 'plan_prompt' (arquivo dentro de prompts/).")
            key = norm_key(name)
            self._levels[key] = Level(key, str(plan))

    @classmethod
    def from_cfg(cls, cfg) -> "LevelRegistry":
        return cls(cfg.get("levels"))

    def resolve(self, nivel: str) -> Level:
        """'Básico', 'basico' e 'BÁSICO' são o mesmo nível. Nível desconhecido é erro (não cai no prompt básico)."""
        level = self._levels.get(norm_key(nivel or ""))
        if level is None:
            raise ConfigError(f"Nível '{nivel}' não configurado. Níveis disponíveis (config.yaml > levels): "
                              f"{', '.join(self._levels)}.")
        return level

    def all(self) -> list[Level]:
        return list(self._levels.values())
