"""Normalized activity history. One explicitly complete primary source prevents
double-counting the same workout syncing between Garmin and Strava."""
from __future__ import annotations
import datetime as dt
import math
from typing import Any, Optional
from common import Cache, Config, parse_date, INTENSITY_FACTORS


def numeric(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def normalize_activity(a: dict[str, Any], source: str) -> Optional[dict[str, Any]]:
    if not isinstance(a, dict):
        return None
    if source == "garmin":
        key = a.get("activityId")
        start = a.get("startTimeLocal")  # explicit local date, never assume GMT is local
        if not isinstance(start, str):
            return None
        date = start[:10]
        duration = a.get("duration")
        dist = a.get("distance")
        title = a.get("activityName")
        kind = "unknown"  # activity sport is not workout intensity
        duration = round(duration / 60, 2) if numeric(duration) else None
        dist = round(dist / 1000, 3) if numeric(dist) else None
    else:
        key = a.get("id")
        date = a.get("date")
        duration = a.get("duration_min")
        dist = a.get("distance_km")
        title = a.get("title")
        kind = a.get("type", "unknown")
    if key is None or str(key).strip() == "" or not isinstance(date, str):
        return None
    try:
        date = parse_date(date).isoformat()
    except ValueError:
        return None
    if not numeric(duration) or (dist is not None and not numeric(dist)):
        return None
    if kind not in INTENSITY_FACTORS:
        kind = "unknown"
    return {"id": str(key), "date": date, "title": str(title or "Activity"),
            "type": kind, "duration_min": duration, "distance_km": dist, "note": None}


def normalize_history(activities: Any, source: str, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    if not isinstance(activities, list):
        raise ValueError("activities must be a list")
    seen = {}
    for raw in activities:
        a = normalize_activity(raw, source)
        if a is None:
            raise ValueError("An activity was missing a stable ID, date, or duration")
        if not start <= parse_date(a["date"]) <= end:
            raise ValueError("An activity falls outside the declared coverage window")
        old = seen.get(a["id"])
        if old is not None and old != a:
            raise ValueError("Duplicate activity ID has conflicting data")
        seen[a["id"]] = a
    return sorted(seen.values(), key=lambda a: (a["date"], a["id"]))


def history_window(config: Config, cache: Cache, today: dt.date):
    """Select one source only. Prefer explicit configured primary, otherwise
    Strava then Garmin. A current, complete confirmed fetch only. Older
    history can still be archived, but is not today's training baseline."""
    preferred = config.get("history", "primary", default=None)
    sources = [preferred] if preferred in ("strava", "garmin") else ["strava", "garmin"]
    for source in sources:
        if not config.connector_enabled(source):
            continue
        payload = cache.read(source, today)
        if not isinstance(payload, dict) or payload.get("sync_status") != "ok":
            continue
        if source == "strava" and payload.get("coverage_confirmed") is not True:
            continue
        try:
            start = parse_date(payload["activities_start_date"])
            end = parse_date(payload["activities_end_date"])
            if end != today or start > end:
                continue
            values = normalize_history(payload["activities"], source, start, end)
        except (KeyError, ValueError, TypeError):
            continue
        return values, start, end, source
    return [], None, None, None
