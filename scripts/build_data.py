#!/usr/bin/env python3
"""
Builds dashboard/data.json — the one file the dashboard reads.

Plain-English version: this is the "put it all together" step. It doesn't
talk to Garmin/Whoop/Oura/Strava itself — it reads whatever those connector
scripts already saved to the cache/ folder, works out today's readiness
verdict, your training load, your volume trend, and your race countdown,
and writes one clean data.json file. The dashboard just displays that file
— it never calculates anything itself, so this script is the only place
those numbers come from.

Run it after the connector syncs:
    python build_data.py
    python build_data.py --validate     # check the output matches the schema, don't just trust it
    python build_data.py --today-session path/to/session.json   # feed in today's coached workout

If a connector's data is missing or old, this script never invents a
number — it writes null and marks that connector's status honestly in
status.connectors, and the dashboard is responsible for showing that as
"—" / "not connected" rather than a fake value.

INTEGRATION NOTE for whoever builds the coaching skill: this script expects
today's prescribed session (the "today" block — title/type/duration/etc.,
matching the KIT-FACTS data.json schema) as a JSON file. Default path is
cache/today-session.json; override with --today-session. If nothing is
found there, "today" is emitted as null and the dashboard should show
"no session planned yet."
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import tempfile
import sys
from pathlib import Path
from typing import Any, Optional

from common import (
    Cache,
    athlete_today,
    Config,
    ConfigError,
    KIT_ROOT,
    compute_load,
    eprint,
    get_logger,
    now_iso,
    parse_date,
)

from history import history_window
from safety import load_dated_session

log = get_logger("build_data")

DEFAULT_TODAY_SESSION_PATH = KIT_ROOT / "cache" / "today-session.json"

# Version of the data.json contract itself, not the kit version in VERSION.
# Bump only when the shape of data.json changes, and update
# dashboard/data.schema.json and dashboard/sample-data.json to match.
SCHEMA_VERSION = "1"

VALID_VERDICTS = ("GO", "EASY", "CAUTION")
VALID_TODAY_TYPES = (
    "easy",
    "long",
    "tempo",
    "intervals",
    "recovery",
    "rest",
    "race",
    "strength",
    "cross",
)
VALID_CONNECTOR_STATUSES = ("ok", "stale", "error", "not_configured")
VALID_BANDS = ("detraining", "optimal", "spike")
VALID_TRENDS = ("up", "flat", "down")

# Readiness score -> verdict. Documented here because it's the one piece of
# "judgment" in an otherwise mechanical script:
#   score >= 70            -> GO       (green light, planned session is fine)
#   40 <= score < 70        -> EASY     (dial back intensity, keep it light)
#   score < 40               -> CAUTION  (rest or very easy, flag if it persists)
READINESS_GO_THRESHOLD = 70
READINESS_EASY_THRESHOLD = 40


# ---------------------------------------------------------------------------
# Connector status helpers
# ---------------------------------------------------------------------------

def connector_status(config: Config, cache: Cache, name: str, today: dt.date) -> str:
    if not config.connector_enabled(name):
        return "not_configured"
    payload = cache.read(name, today)
    if not isinstance(payload, dict):
        return "stale"
    if payload.get("sync_status") == "error":
        return "error"
    if name == "strava":
        return "ok" if payload.get("activities_end_date") == today.isoformat() and payload.get("sync_status") == "ok" and payload.get("coverage_confirmed") is True else "stale"
    return "ok" if payload.get("observation_date") == today.isoformat() and payload.get("sync_status") == "ok" else "stale"


def current_recovery(cache: Cache, source: str, today: dt.date) -> Optional[dict[str, Any]]:
    """Do not infer observation freshness from download time or cache filename.
    Older caches lacking explicit provider observation dates are unavailable."""
    payload = cache.read(source, today)
    if (isinstance(payload, dict) and payload.get("sync_status") == "ok"
        and payload.get("observation_date") == today.isoformat()):
        return payload
    return None


def _score(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or not 0 <= value <= 100:
        return None
    return round(value)


def _record_for(records: Any, today: str, key: str = "observation_date") -> dict[str, Any]:
    if not isinstance(records, list):
        return {}
    return next((r for r in reversed(records) if isinstance(r, dict) and r.get(key) == today), {})


def compute_readiness(whoop: Optional[dict[str, Any]], oura: Optional[dict[str, Any]],
                      garmin: Optional[dict[str, Any]], today: dt.date) -> dict[str, Any]:
    date = today.isoformat()
    whoop = whoop if whoop and whoop.get("observation_date") == date and whoop.get("sync_status") == "ok" else {}
    oura = oura if oura and oura.get("observation_date") == date and oura.get("sync_status") == "ok" else {}
    garmin = garmin if garmin and garmin.get("observation_date") == date and garmin.get("sync_status") == "ok" else {}
    whoop_rec = _record_for((whoop.get("recovery") or {}).get("records"), date)
    whoop_score = _score((whoop_rec.get("score") or {}).get("recovery_score"))
    oura_rec = _record_for((oura.get("daily_readiness") or {}).get("data"), date, "day")
    oura_score = _score(oura_rec.get("score"))
    garmin_day = _record_for(garmin.get("days"), date)
    garmin_score = None  # Garmin Personal API has no verified composite score.
    # Never convert sleep duration into a fabricated readiness score.
    scores = [(v, name) for v, name in ((whoop_score, "WHOOP recovery"), (oura_score, "Oura readiness")) if v is not None]
    # On disagreement use the more conservative current score.
    score, source = min(scores, default=(None, None))
    if score is None:
        verdict, reason = "CAUTION", "Current readiness unavailable — review-only; no automatic workout delivery."
    else:
        verdict = "GO" if score >= READINESS_GO_THRESHOLD else ("EASY" if score >= READINESS_EASY_THRESHOLD else "CAUTION")
        reason = f"{source} for {date}: {score} — observed score, not medical clearance"
    oura_sleep = _record_for((oura.get("sleep") or {}).get("data"), date, "day")
    if not oura_sleep:
        oura_sleep = _record_for((oura.get("daily_sleep") or {}).get("data"), date, "day")
    seconds = oura_sleep.get("total_sleep_duration")
    if seconds is None:
        seconds = (garmin_day.get("sleep") or {}).get("dailySleepDTO", {}).get("sleepTimeSeconds")
    sleep_hours = round(seconds / 3600, 1) if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and math.isfinite(seconds) and 0 <= seconds <= 86400 else None
    hrv = (garmin_day.get("hrv") or {}).get("lastNightAvg")
    rhr = (garmin_day.get("resting_hr") or {}).get("restingHeartRate")
    return {"verdict": verdict, "score": score, "reason": reason, "sources": {
        "whoop_recovery": whoop_score, "oura_readiness": oura_score, "garmin_readiness": garmin_score,
        "sleep_hours": sleep_hours,
        "hrv_ms": hrv if isinstance(hrv, (int, float)) and not isinstance(hrv, bool) and math.isfinite(hrv) else None,
        "resting_hr": rhr if isinstance(rhr, (int, float)) and not isinstance(rhr, bool) and math.isfinite(rhr) else None,
    }}


# ---------------------------------------------------------------------------
# Today's session
#
# NOTE: the dashboard's own schema (dashboard/data.schema.json, owned by a
# different part of this kit) requires "today" to ALWAYS be a full object —
# never null — with every field present (individual fields may be null,
# but the object and its 9 keys must exist, additionalProperties: false).
# So even "nothing planned yet" is emitted as a real object with a "rest"
# placeholder type and nulled-out fields, never a bare null.
# ---------------------------------------------------------------------------

TODAY_SESSION_FIELDS = (
    "title", "type", "duration_min", "distance_km", "intensity",
    "structure", "purpose", "rationale", "pushed_to_watch",
)


def _empty_today_session() -> dict[str, Any]:
    return {
        "title": None,
        "type": "rest",  # schema's 'type' has no null option; 'rest' is the honest default for "nothing prescribed yet"
        "duration_min": None,
        "distance_km": None,
        "intensity": None,
        "structure": [],
        "purpose": None,
        "rationale": "no session has been prescribed for today yet",
        "pushed_to_watch": False,
    }


def load_today_session(path: Path, today: dt.date) -> dict[str, Any]:
    try:
        return load_dated_session(path, today)
    except (OSError, ValueError) as exc:
        log.warning("No valid current session: %s", type(exc).__name__)
        return _empty_today_session()


def build_recent(sessions: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    ordered = sorted(sessions, key=lambda s: s.get("date", ""), reverse=True)
    recent = []
    for s in ordered[:limit]:
        recent.append(
            {
                "date": s.get("date"),
                "title": s.get("title"),
                "type": s.get("type"),
                "duration_min": s.get("duration_min"),
                "distance_km": s.get("distance_km"),
                "note": s.get("note"),
            }
        )
    return recent


def build_volume(sessions: list[dict[str, Any]], weeks: int, unit: str,
                 today: dt.date, coverage_start: Optional[dt.date], coverage_end: Optional[dt.date]) -> dict[str, Any]:
    """Only show a total if the chosen primary source proves complete coverage."""
    current = today - dt.timedelta(days=today.weekday())
    starts = [current - dt.timedelta(weeks=w) for w in range(weeks - 1, -1, -1)]
    out = []
    for start in starts:
        end = min(start + dt.timedelta(days=6), today)
        covered = coverage_start is not None and coverage_end is not None and coverage_start <= start and coverage_end >= end
        total = sum(s.get("distance_km") or 0 for s in sessions
                    if start <= parse_date(s["date"]) <= end)
        if unit == "mi":
            total /= 1.609344
        out.append({"week_start": start.isoformat(), "value": round(total, 1) if covered else None,
                    "projected": start == current})
    return {"unit": unit, "weeks": out}


# ---------------------------------------------------------------------------
# Race
# ---------------------------------------------------------------------------

def build_race(config: Config, today: dt.date) -> Optional[dict[str, Any]]:
    """Race info isn't in the connector data — it's set by the athlete.
    Looked up from config.json's optional top-level "race" object
    ({"name","date","block"}), or from <vault>/race.json if config.json
    doesn't have one. Returns None (renders as "—" in the dashboard) if
    neither exists."""
    race = config.get("race", default=None)
    if not race:
        race_path = config.vault_path / "race.json"
        if race_path.exists():
            try:
                race = json.loads(race_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                race = None

    if not race or not race.get("date"):
        return None

    try:
        race_date = parse_date(race["date"])
    except ValueError:
        log.warning("race.date %r isn't a valid YYYY-MM-DD date — omitting race block.", race.get("date"))
        return None

    days_out = (race_date - today).days
    return {
        "name": race.get("name"),
        "date": race["date"],
        "days_out": days_out,
        "block": race.get("block"),
    }


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def build(config: Config, today_session_path: Path, today: Optional[dt.date] = None) -> dict[str, Any]:
    cache = Cache()
    today = today or athlete_today(config.timezone)
    whoop = current_recovery(cache, "whoop", today) if config.connector_enabled("whoop") else None
    oura = current_recovery(cache, "oura", today) if config.connector_enabled("oura") else None
    garmin = current_recovery(cache, "garmin", today) if config.connector_enabled("garmin") else None
    readiness = compute_readiness(whoop, oura, garmin, today)
    sessions, coverage_start, coverage_end, source = history_window(config, cache, today)
    load = compute_load(sessions, as_of=today, coverage_start=coverage_start, coverage_end=coverage_end)
    # No week-over-week trend without independent historical snapshots.
    trend = None
    today_session = load_today_session(today_session_path, today)

    units = config.get("athlete", "units", default="metric")
    if units not in ("metric", "imperial"):
        units = "metric"
    volume_unit = "km" if units == "metric" else "mi"

    data = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now_iso(config.timezone),
        "athlete": {
            "name": config.get("athlete", "name", default=""),
            "sport": config.get("athlete", "sport", default="running"),
            "units": units,
            "timezone": config.timezone,
        },
        "readiness": readiness,
        "today": today_session,
        "load": {
            "acute_7d": load.acute_7d,
            "chronic_28d": load.chronic_28d,
            "ratio": load.ratio,
            "band": load.band,
            "trend": trend,
        },
        "volume": build_volume(sessions, weeks=10, unit=volume_unit, today=today, coverage_start=coverage_start, coverage_end=coverage_end),
        "race": build_race(config, today),
        "recent": build_recent(sessions),
        "status": {
            "connectors": {
                "strava": connector_status(config, cache, "strava", today),
                "garmin": connector_status(config, cache, "garmin", today),
                "whoop": connector_status(config, cache, "whoop", today),
                "oura": connector_status(config, cache, "oura", today),
                "apple_health": connector_status(config, cache, "apple_health", today),
            },
            "last_error": None,
        },
    }

    errors = []
    for name, status in data["status"]["connectors"].items():
        if status == "error":
            errors.append(name)
    if errors:
        data["status"]["last_error"] = f"connector error(s): {', '.join(errors)} — review required"

    return data


# ---------------------------------------------------------------------------
# Validation — run with --validate to fail loudly on a schema mismatch
# ---------------------------------------------------------------------------

def validate(data: dict[str, Any]) -> list[str]:
    """Returns a list of problems (empty list == valid). Deliberately
    checks structure/enums, not exact values — this is a contract check,
    not a data-correctness check."""
    problems: list[str] = []

    def require(cond: bool, msg: str) -> None:
        if not cond:
            problems.append(msg)

    require(data.get("schema_version") == SCHEMA_VERSION, f"schema_version must be {SCHEMA_VERSION!r}")
    require("generated_at" in data, "missing generated_at")
    require(isinstance(data.get("athlete"), dict), "athlete must be an object")

    readiness = data.get("readiness")
    require(isinstance(readiness, dict), "readiness must be an object")
    if isinstance(readiness, dict):
        require(readiness.get("verdict") in VALID_VERDICTS, f"readiness.verdict must be one of {VALID_VERDICTS}")
        score = readiness.get("score")
        require(score is None or (isinstance(score, (int, float)) and 0 <= score <= 100), "readiness.score must be 0-100 or null")
        require(isinstance(readiness.get("sources"), dict), "readiness.sources must be an object")

    today = data.get("today")
    require(isinstance(today, dict), "today must always be an object (never null) per the dashboard schema")
    if isinstance(today, dict):
        require(set(today.keys()) == set(TODAY_SESSION_FIELDS), f"today must have exactly these keys: {TODAY_SESSION_FIELDS}")
        require(today.get("type") in VALID_TODAY_TYPES, f"today.type must be one of {VALID_TODAY_TYPES}")
        require(isinstance(today.get("structure"), list), "today.structure must be a list")
        require(isinstance(today.get("pushed_to_watch"), bool), "today.pushed_to_watch must be a boolean")

    load = data.get("load")
    require(isinstance(load, dict), "load must be an object")
    if isinstance(load, dict):
        band = load.get("band")
        require(band is None or band in VALID_BANDS, f"load.band must be one of {VALID_BANDS} or null")
        trend = load.get("trend")
        require(trend is None or trend in VALID_TRENDS, f"load.trend must be one of {VALID_TRENDS}")

    volume = data.get("volume")
    require(isinstance(volume, dict), "volume must be an object")
    if isinstance(volume, dict):
        require(isinstance(volume.get("weeks"), list), "volume.weeks must be a list")
        for w in volume.get("weeks", []):
            require(
                isinstance(w, dict) and "week_start" in w and "value" in w and "projected" in w,
                "each volume.weeks entry needs week_start + value + projected",
            )
            if isinstance(w, dict):
                require(isinstance(w.get("projected"), bool), "volume.weeks[].projected must be a boolean")

    require(isinstance(data.get("recent"), list), "recent must be a list")

    status = data.get("status")
    require(isinstance(status, dict), "status must be an object")
    if isinstance(status, dict):
        connectors = status.get("connectors")
        require(isinstance(connectors, dict), "status.connectors must be an object")
        if isinstance(connectors, dict):
            valid_names = {"strava", "garmin", "whoop", "oura", "apple_health"}
            for name, val in connectors.items():
                require(name in valid_names, f"status.connectors has an unexpected key: {name}")
                require(val in VALID_CONNECTOR_STATUSES, f"status.connectors.{name} must be one of {VALID_CONNECTOR_STATUSES}")
        require("last_error" in status, "status.last_error key must be present (string or null)")

    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Build dashboard/data.json from cached connector data.")
    parser.add_argument(
        "--today-session",
        default=str(DEFAULT_TODAY_SESSION_PATH),
        help="Path to a JSON file with today's prescribed session (default: cache/today-session.json).",
    )
    parser.add_argument("--validate", action="store_true", help="Validate the built output against the schema and exit non-zero on mismatch.")
    parser.add_argument("--out", default=None, help="Override the output path (default: paths.dashboard_data from config.json).")
    args = parser.parse_args()

    try:
        config = Config.load()
    except ConfigError as e:
        eprint(f"Config error: {e}")
        return 1

    data = build(config, Path(args.today_session))

    if args.validate:
        problems = validate(data)
        if problems:
            eprint("data.json failed validation:")
            for p in problems:
                eprint(f"  - {p}")
            return 1
        print("data.json passed validation.")

    out_path = Path(args.out) if args.out else config.dashboard_data_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=out_path.parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump(data, f, indent=2, allow_nan=False)
    os.replace(tmp, out_path)

    print(f"Wrote {out_path}")
    print(f"  readiness: {data['readiness']['verdict']} ({data['readiness']['score']})")
    print(f"  today: {data['today']['title'] or 'nothing planned yet'}")
    print(f"  connectors: {data['status']['connectors']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
