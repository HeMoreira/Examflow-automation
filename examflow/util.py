"""Funções utilitárias para normalização, hashes, horários, formatação e espera."""
from __future__ import annotations

import hashlib
import random
import re
import time
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def now() -> float:
    return time.time()


def fmt_int(n: int) -> str:
    """12345 -> '12.345' (separador de milhar em português)."""
    return f"{int(n):,}".replace(",", ".")


def fmt_ts(ts: float | None) -> str:
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm_key(s: str) -> str:
    s = strip_accents(str(s)).lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", strip_accents(str(s)).lower()).strip()


def slugify(s: str) -> str:
    return norm_key(s) or "exam"


def jitter_sleep(lo: float, hi: float, sleeper=time.sleep) -> None:
    sleeper(random.uniform(lo, hi))


def pacific_day(ts: float | None = None) -> str:
    tz = ZoneInfo("America/Los_Angeles")
    return datetime.fromtimestamp(ts or time.time(), tz).strftime("%Y-%m-%d")


def next_pacific_midnight(ts: float | None = None, margin_min: int = 5) -> float:
    """Próxima meia-noite do Pacífico (reset das cotas diárias do Gemini) + margem."""
    tz = ZoneInfo("America/Los_Angeles")
    dt = datetime.fromtimestamp(ts or time.time(), tz)
    nxt = (dt + timedelta(days=1)).replace(hour=0, minute=margin_min, second=0, microsecond=0)
    return nxt.timestamp()


def truncate(s: str, n: int) -> str:
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"
