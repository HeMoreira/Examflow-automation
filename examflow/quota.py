"""Controle local de cota da API gratuita do Gemini, com cadeia de modelos por nível de tarefa.

Os limites reais por modelo não são publicados em tabela pública: confira no Google AI Studio e ajuste rpm/rpd
em config.yaml. O sistema também aprende com os erros 429 (lê o tempo de espera informado pela API)."""
from __future__ import annotations

import re

from .db import DB
from .errors import PauseUntil
from .util import next_pacific_midnight, now, pacific_day


class QuotaManager:
    def __init__(self, db: DB, cfg):
        self.db = db
        self.tiers: dict = cfg.get("gemini.tiers", {}) or {}

    def chain(self, tier: str) -> list[dict]:
        if tier not in self.tiers:
            raise KeyError(f"nível de modelo '{tier}' não configurado em gemini.tiers")
        return self.tiers[tier]

    def available_at(self, spec: dict) -> float:
        model = spec["model"]
        t = self.db.quota_blocked_until(model)
        rpd = spec.get("rpd")
        if rpd and self.db.quota_count(model, pacific_day()) >= int(rpd):
            t = max(t, next_pacific_midnight())
        rpm = spec.get("rpm")
        if rpm:
            hits = self.db.minute_hits(model, now() - 60)
            if len(hits) >= int(rpm):
                t = max(t, hits[-int(rpm)] + 61)
        return t

    def pick(self, tier: str, skip: set[str] | None = None) -> str:
        """Primeiro modelo disponível da cadeia; se todos estiverem bloqueados, PauseUntil no mais cedo."""
        earliest: float | None = None
        for spec in self.chain(tier):
            if skip and spec["model"] in skip:
                continue
            at = self.available_at(spec)
            if at <= now():
                return spec["model"]
            earliest = at if earliest is None else min(earliest, at)
        raise PauseUntil(earliest or now() + 300, f"cota da API Gemini esgotada (nível '{tier}')", "gemini_api")

    def has_capacity(self, tier: str) -> bool:
        """True se ainda há cota livre agora em algum modelo do nível (sem consumir nem pausar)."""
        try:
            self.pick(tier)
        except PauseUntil:
            return False
        return True

    def record(self, model: str) -> None:
        self.db.quota_inc(model, pacific_day())

    def on_error(self, model: str, err_text: str) -> float:
        """Registra bloqueio a partir de um 429/RESOURCE_EXHAUSTED. Devolve o instante de liberação."""
        low = err_text.lower()
        daily = "perday" in low.replace(" ", "").replace("_", "") or "per day" in low or "limit: 0" in low
        delay = None
        m = re.search(r"retrydelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)\s*s", low) or \
            re.search(r"retry (?:in|after)\s+(\d+(?:\.\d+)?)\s*s", low)
        if m:
            delay = float(m.group(1))
        until = next_pacific_midnight() if daily else now() + (delay + 2 if delay is not None else 65)
        self.db.quota_block(model, until, "429 diário" if daily else "429 por minuto")
        return until

    def block_model(self, model: str, seconds: float, reason: str) -> None:
        self.db.quota_block(model, now() + seconds, reason)

    def snapshot(self) -> list[dict]:
        out = []
        for tier, chain in self.tiers.items():
            for spec in chain:
                m = spec["model"]
                out.append({"tier": tier, "model": m, "hoje": self.db.quota_count(m, pacific_day()),
                            "rpd": spec.get("rpd"), "livre_em": max(0.0, self.available_at(spec) - now())})
        return out
