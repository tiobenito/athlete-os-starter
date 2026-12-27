"""
Shared foundation for every Athlete OS script.

Plain-English version: this file has no "main" of its own — you don't run it
directly. Every other script in this folder (garmin_sync.py, oura_sync.py,
build_data.py, etc.) imports pieces from here so they all agree on:

  - where config.json and .env live, and how to read them
  - how to write log lines (so logs/athlete-os.log has one consistent format)
  - how to cache raw API responses to disk (so a connector that fails doesn't
    wipe out yesterday's good data)
  - the training-load math (the same formula everywhere, no drift)
  - a shared "how did that connector call go" result shape

If you're an athlete reading this file to see what it does: nothing to run
here, this is scaffolding for the other scripts.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import math
import stat
import tempfile
from zoneinfo import ZoneInfo
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Optional

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

# scripts/ lives one level inside the kit; KIT_ROOT is the folder that holds
# config.json, .env, cache/, logs/, vault/, dashboard/.
SCRIPTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = SCRIPTS_DIR.parent

CONFIG_PATH = KIT_ROOT / "config.json"
CONFIG_EXAMPLE_PATH = KIT_ROOT / "setup" / "config.example.json"
ENV_PATH = KIT_ROOT / ".env"
CACHE_DIR = KIT_ROOT / "cache"
LOGS_DIR = KIT_ROOT / "logs"


# ---------------------------------------------------------------------------
# .env loading (no hard dependency on python-dotenv — hand-rolled fallback)
# ---------------------------------------------------------------------------

def load_env(env_path: Path = ENV_PATH) -> None:
    """Load KEY=VALUE lines from .env into os.environ if not already set.

    Tries python-dotenv first (handles quoting/escaping properly). Falls
    back to a small hand-rolled parser so the kit still works if the athlete
    hasn't run `pip install -r requirements.txt` yet for this one dependency.
    """
    if not env_path.exists():
        return
    mode = env_path.lstat()
    if not stat.S_ISREG(mode.st_mode) or mode.st_uid != os.getuid() or mode.st_mode & 0o077:
        raise ConfigError(".env must be a regular owner-only file (chmod 600 .env); refusing to load credentials.")

    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(dotenv_path=env_path, override=False)
        return
    except ImportError:
        pass

    # Hand-rolled fallback: KEY=VALUE per line, '#' comments, optional quotes.
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class ConfigError(RuntimeError):
    """Raised when config.json is missing or malformed. Never crash with a
    raw stack trace on a bad/missing config — callers should catch this and
    print an athlete-readable message instead."""


class Config:
    """Thin accessor over config.json. Load once per script run with
    `Config.load()`.
    """

    def __init__(self, data: dict[str, Any], path: Path):
        self._data = data
        self.path = path

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "Config":
        if not path.exists():
            raise ConfigError(
                f"config.json not found at {path}.\n"
                f"Copy setup/config.example.json to config.json and fill it in, "
                f"then run this again."
            )
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ConfigError(f"config.json is not valid JSON: {e}") from e
        load_env()
        return cls(data, path)

    def get(self, *keys: str, default: Any = None) -> Any:
        """Dotted-path style get: cfg.get('connectors', 'garmin', 'enabled')."""
        node: Any = self._data
        for key in keys:
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    def connector(self, name: str) -> dict[str, Any]:
        return self.get("connectors", name, default={}) or {}

    def connector_enabled(self, name: str) -> bool:
        return self.connector(name).get("enabled", False) is True

    def env_value(self, connector: str, env_key_field: str) -> Optional[str]:
        """Look up connector config's <env_key_field> (e.g. 'password_env'),
        then read that named env var. Returns None if either is missing."""
        env_var_name = self.connector(connector).get(env_key_field)
        if not env_var_name:
            return None
        return os.environ.get(env_var_name)

    @property
    def timezone(self) -> str:
        return self.get("athlete", "timezone", default="UTC")

    @property
    def vault_path(self) -> Path:
        raw = self.get("paths", "vault", default="./vault")
        return (self.path.parent / raw).resolve()

    @property
    def dashboard_data_path(self) -> Path:
        raw = self.get("paths", "dashboard_data", default="./dashboard/data.json")
        return (self.path.parent / raw).resolve()

    def raw(self) -> dict[str, Any]:
        return self._data


# ---------------------------------------------------------------------------
# Logging — every script logs to logs/athlete-os.log AND stdout
# ---------------------------------------------------------------------------

_LOGGING_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    """Return a logger that writes to both logs/athlete-os.log and stdout.
    Safe to call repeatedly (e.g. once per script) — configures the root
    handlers exactly once per process."""
    global _LOGGING_CONFIGURED

    if not _LOGGING_CONFIGURED:
        private_dir(LOGS_DIR)
        log_path = LOGS_DIR / "athlete-os.log"
        if log_path.is_symlink():
            raise ConfigError("Refusing symlinked log file")
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        os.fchmod(fd, 0o600)
        os.close(fd)

        formatter = logging.Formatter(
            fmt="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)

        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(formatter)

        root = logging.getLogger("athlete_os")
        root.setLevel(logging.INFO)
        root.addHandler(file_handler)
        root.addHandler(stream_handler)
        root.propagate = False

        _LOGGING_CONFIGURED = True

    return logging.getLogger(f"athlete_os.{name}")


# ---------------------------------------------------------------------------
# Cache — every connector writes its raw pull to cache/<source>-<date>.json
# ---------------------------------------------------------------------------

def private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise ConfigError(f"Refusing untrusted private directory: {path.name}")
    path.chmod(0o700)


class Cache:
    """Writes/reads raw connector pulls to cache/<source>-<date>.json.

    This is deliberately dumb (one file per source per day) so a human can
    open cache/garmin-2026-07-24.json in a text editor and see exactly what
    came back from the API.
    """

    def __init__(self, cache_dir: Path = CACHE_DIR):
        self.cache_dir = cache_dir
        private_dir(self.cache_dir)

    def _path(self, source: str, date: dt.date) -> Path:
        return self.cache_dir / f"{source}-{date.isoformat()}.json"

    def write(self, source: str, date: dt.date, payload: Any) -> Path:
        path = self._path(source, date)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.cache_dir, delete=False) as f:
            tmp = Path(f.name)
            json.dump(payload, f, indent=2, default=str, allow_nan=False)
        os.replace(tmp, path)
        return path

    def read(self, source: str, date: dt.date) -> Optional[Any]:
        path = self._path(source, date)
        if not path.exists() or path.is_symlink():
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return None

    def read_range(self, source: str, start: dt.date, end: dt.date) -> dict[str, Any]:
        """Read every cached day for `source` from start..end inclusive.
        Missing days are simply absent from the returned dict."""
        out: dict[str, Any] = {}
        d = start
        while d <= end:
            payload = self.read(source, d)
            if payload is not None:
                out[d.isoformat()] = payload
            d += dt.timedelta(days=1)
        return out

    def is_stale(self, source: str, max_age_days: int = 2) -> bool:
        """True if there is no cache entry for `source` within the last
        max_age_days. Used by build_data.py to mark a connector 'stale'
        instead of silently reusing old numbers forever."""
        today = dt.date.today()
        for offset in range(max_age_days + 1):
            if self.read(source, today - dt.timedelta(days=offset)) is not None:
                return False
        return True


# ---------------------------------------------------------------------------
# ConnectorResult — the shared shape every *_sync.py returns
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class ConnectorResult:
    """What every connector script's sync function returns. build_data.py
    reads these to fill in status.connectors in data.json, so the dashboard
    always reflects reality instead of a fabricated 'ok'.

    status: one of "ok" | "stale" | "error" | "not_configured"
    """

    source: str
    status: str
    data: Any = None
    error: Optional[str] = None

    VALID_STATUSES = ("ok", "stale", "error", "not_configured")

    def __post_init__(self) -> None:
        if self.status not in self.VALID_STATUSES:
            raise ValueError(
                f"ConnectorResult.status must be one of {self.VALID_STATUSES}, "
                f"got {self.status!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "status": self.status,
            "data": self.data,
            "error": self.error,
        }

    @classmethod
    def not_configured(cls, source: str) -> "ConnectorResult":
        return cls(source=source, status="not_configured", data=None, error=None)

    @classmethod
    def error_result(cls, source: str, message: str) -> "ConnectorResult":
        return cls(source=source, status="error", data=None, error=message)

    @classmethod
    def ok_result(cls, source: str, data: Any) -> "ConnectorResult":
        return cls(source=source, status="ok", data=data, error=None)

    @classmethod
    def stale_result(cls, source: str, data: Any, message: str) -> "ConnectorResult":
        return cls(source=source, status="stale", data=data, error=message)


# ---------------------------------------------------------------------------
# Training load math (shared formula — see KIT-FACTS.md)
# ---------------------------------------------------------------------------

# session load = duration_min * intensity_factor
INTENSITY_FACTORS: dict[str, float] = {
    "recovery": 0.5,
    "easy": 1.0,
    "long": 1.2,
    "tempo": 1.5,
    "intervals": 1.8,
    "race": 2.0,
    # Types in the data.json 'today.type' enum that aren't explicit load
    # sessions get a sane default rather than crashing the load calc.
    "rest": 0.0,
    "strength": 1.0,
    "cross": 1.0,
}

DEFAULT_INTENSITY_FACTOR = 1.0  # fallback for an unrecognized session type


def session_load(duration_min: float, session_type: str) -> float:
    """session load = duration_min * intensity_factor for that session type."""
    factor = INTENSITY_FACTORS.get(session_type, DEFAULT_INTENSITY_FACTOR)
    return round(duration_min * factor, 1)


def band_for_ratio(ratio: Optional[float]) -> Optional[str]:
    """detraining <0.8 | optimal 0.8-1.3 | spike >1.3"""
    if ratio is None:
        return None
    if ratio < 0.8:
        return "detraining"
    if ratio <= 1.3:
        return "optimal"
    return "spike"


@dataclasses.dataclass
class LoadResult:
    acute_7d: Optional[float]
    chronic_28d: Optional[float]
    ratio: Optional[float]
    band: Optional[str]


def compute_load(
    sessions: list[dict[str, Any]], as_of: dt.date,
    coverage_start: Optional[dt.date] = None, coverage_end: Optional[dt.date] = None,
) -> LoadResult:
    """Report intensity-weighted load only over an explicitly complete window.
    An unclassified imported workout is not an easy workout. Incomplete or
    unknown intensity data makes the corresponding number unavailable."""
    def window(days: int) -> Optional[float]:
        start = as_of - dt.timedelta(days=days - 1)
        if coverage_start is None or coverage_end is None or coverage_start > start or coverage_end < as_of:
            return None
        total = 0.0
        for s in sessions:
            try:
                date = dt.date.fromisoformat(s["date"])
            except (KeyError, TypeError, ValueError):
                return None
            if not start <= date <= as_of:
                continue
            duration = s.get("duration_min")
            kind = s.get("type")
            if (kind not in INTENSITY_FACTORS or not isinstance(duration, (int, float))
                or isinstance(duration, bool) or not math.isfinite(duration) or duration < 0):
                return None
            total += session_load(duration, kind)
        return round(total, 1)

    acute = window(7)
    chronic_sum = window(28)
    chronic = round(chronic_sum / 4, 1) if chronic_sum is not None else None
    ratio = round(acute / chronic, 2) if acute is not None and chronic and chronic > 0 else None
    return LoadResult(acute, chronic, ratio, band_for_ratio(ratio))


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

def parse_date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def date_range(days: int, end: Optional[dt.date] = None) -> tuple[dt.date, dt.date]:
    """Returns (start, end) inclusive, `days` days ending on `end`
    (defaults to today)."""
    end = end or dt.date.today()
    start = end - dt.timedelta(days=days - 1)
    return start, end


def athlete_today(tz_name: Optional[str] = None) -> dt.date:
    return dt.datetime.now(ZoneInfo(tz_name) if tz_name else None).date()


def now_iso(tz_name: Optional[str] = None) -> str:
    return dt.datetime.now(ZoneInfo(tz_name) if tz_name else None).astimezone(
        ZoneInfo(tz_name) if tz_name else None
    ).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Small CLI helper
# ---------------------------------------------------------------------------

def eprint(*args: Any, **kwargs: Any) -> None:
    print(*args, file=sys.stderr, **kwargs)
