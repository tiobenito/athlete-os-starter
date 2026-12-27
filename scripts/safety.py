"""Fail-closed structural and conservative training gates for local drafts.
This cannot establish clinical safety or interpret every exercise phrase.
Every draft remains a suggestion for the athlete to review."""
from __future__ import annotations
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

FIELDS = {"title", "type", "duration_min", "distance_km", "intensity", "structure", "purpose", "rationale", "pushed_to_watch"}
KINDS = {"easy", "long", "tempo", "intervals", "recovery", "rest", "race", "strength", "cross"}
CONSERVATIVE = {"easy", "recovery", "rest"}


def _number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0


def load_envelope(path: Path, today: dt.date) -> dict:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) - {"date", "session", "steps"} or raw.get("date") != today.isoformat():
        raise ValueError("session must have today's athlete-local date")
    s = raw.get("session")
    if not isinstance(s, dict) or set(s) != FIELDS:
        raise ValueError("session requires exactly the dashboard workout fields")
    for key in ("title", "intensity", "purpose", "rationale"):
        if not isinstance(s[key], str) or not s[key].strip() or len(s[key]) > 1000:
            raise ValueError(f"invalid {key}")
    if s["type"] not in KINDS or not _number(s["duration_min"]) or s["duration_min"] > 1440:
        raise ValueError("invalid type or duration")
    if s["distance_km"] is not None and not _number(s["distance_km"]):
        raise ValueError("invalid distance")
    if not isinstance(s["structure"], list) or any(not isinstance(x, str) or not x.strip() or len(x) > 1000 for x in s["structure"]):
        raise ValueError("invalid structure")
    if s["pushed_to_watch"] is not False:
        raise ValueError("coach cannot claim a watch push")
    if s["type"] == "rest":
        if s["duration_min"] != 0 or s["distance_km"] not in (None, 0):
            raise ValueError("rest has no exercise duration/distance")
    elif s["duration_min"] <= 0 or not s["structure"]:
        raise ValueError("exercise draft requires positive duration and structure")
    if "steps" in raw:
        steps = raw["steps"]
        if not isinstance(steps, list) or not steps:
            raise ValueError("structured steps must be a nonempty list")
        total = 0.0
        for step in steps:
            if not isinstance(step, dict) or set(step) != {"duration_sec", "intensity", "description"}:
                raise ValueError("structured step requires exact duration_sec, intensity and description")
            if not _number(step["duration_sec"]) or step["duration_sec"] <= 0:
                raise ValueError("invalid structured step duration")
            if not all(isinstance(step[k], str) and step[k].strip() for k in ("intensity", "description")):
                raise ValueError("invalid structured step text")
            total += step["duration_sec"]
        if abs(total - s["duration_min"] * 60) > 1:
            raise ValueError("structured step durations do not match the session")
    return raw


def load_dated_session(path: Path, today: dt.date) -> dict:
    return load_envelope(path, today)["session"]


def review_gate(s: dict, data: dict) -> list[str]:
    """No hard session when missing recovery, low recovery or incomplete load;
    do not prescribe through pain from automated text. All hard drafts require
    human review, even when the measurements are current."""
    problems = []
    verdict = data["readiness"]["verdict"]
    if s["type"] not in CONSERVATIVE and (verdict != "GO" or data["load"]["ratio"] is None):
        problems.append("Hard workout needs a current eligible recovery score and reliable load; review manually.")
    if data["load"]["ratio"] is not None and data["load"]["ratio"] > 1.3 and s["type"] not in CONSERVATIVE:
        problems.append("Load spike: no hard workout draft.")
    return problems


def delivery_gate(s: dict, data: dict, config: Any) -> list[str]:
    problems = review_gate(s, data)
    if data["readiness"]["score"] is None:
        problems.append("Current scored recovery unavailable.")
    if any(status not in ("ok", "not_configured") for status in data["status"]["connectors"].values()):
        problems.append("At least one enabled source is stale or failed.")
    if s["type"] not in CONSERVATIVE:
        problems.append("Hard/unknown-intensity workouts require manual review.")
    if s["type"] != "rest" and s["intensity"].strip().casefold() not in {"zone 1", "zone 2", "easy", "recovery", "conversational", "very easy"}:
        problems.append("Nonconservative or ambiguous intensity.")
    # Require enough distance history to know today's proposed increase. Rest
    # still needs coverage/current recovery for an unattended notification.
    weeks = data["volume"]["weeks"]
    prior = [w["value"] for w in weeks[-5:-1]]
    current = weeks[-1]["value"] if weeks else None
    if len(prior) < 3 or current is None or any(v is None for v in prior):
        problems.append("Incomplete recent weekly activity coverage.")
    elif s["type"] != "rest":
        baseline = sum(prior) / len(prior)
        multiplier = config.get("safety", "max_weekly_increase", default=0.1)
        if not _number(multiplier) or multiplier > 0.1:
            multiplier = 0.1
        distance = s["distance_km"]
        if distance is None:
            problems.append("No distance estimate: cannot verify weekly distance cap.")
        else:
            if data["volume"]["unit"] == "mi":
                distance /= 1.609344
            if current + distance > baseline * (1 + multiplier):
                problems.append("Proposed distance exceeds recent baseline by more than the configured cap.")
    return problems
