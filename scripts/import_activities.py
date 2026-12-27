#!/usr/bin/env python3
"""Import a user's verified, complete Strava history export, not a guessed list.
Provide coverage_start, coverage_end and activities with stable id, local date,
duration_min, distance_km (null if not distance-based), title and optional
athlete-confirmed type (otherwise unknown). The athlete/connector must confirm
all pages for the asserted date range, including rest days."""
from __future__ import annotations
import sys
import argparse
import json
from pathlib import Path
from common import Cache, Config, athlete_today, parse_date
from history import normalize_history


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        config = Config.load()
        raw = json.loads(args.file.read_text())
        if raw.get("coverage_confirmed") is not True:
            raise ValueError("coverage_confirmed must be true only when the complete source range was verified")
        start = parse_date(raw["coverage_start"])
        end = parse_date(raw["coverage_end"])
        today = athlete_today(config.timezone)
        if end != today or start > end:
            raise ValueError("coverage must end on the athlete-local current date")
        activities = normalize_history(raw["activities"], "strava", start, end)
        Cache().write("strava", today, {"sync_status": "ok", "provider": "strava_mcp_import", "coverage_confirmed": True, "activities_start_date": start.isoformat(),
                    "activities_end_date": end.isoformat(), "activities": activities})
        print(f"Imported {len(activities)} unique completed activities, {start} through {end}.")
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
