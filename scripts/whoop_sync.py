#!/usr/bin/env python3
"""Read WHOOP recovery via official OAuth v2 and associated sleep records.

Setup: register your own app, exact redirect http://localhost:8766/whoop/callback,
set WHOOP_CLIENT_ID + WHOOP_CLIENT_SECRET privately, and run --authorize once.
Unattended sync never launches a browser or falls back to collecting credentials.
https://developer.whoop.com/docs/developing/oauth/
https://developer.whoop.com/api/
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
import urllib.parse
from zoneinfo import ZoneInfo

from common import Cache, Config, ConfigError, ConnectorResult, KIT_ROOT, date_range, eprint
from connector_auth import ConnectorError, OAuthClient, athlete_today, get_json

SOURCE = "whoop"
TOKEN_PATH = KIT_ROOT / ".whoop_token.json"
AUTH_URL = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"
API_BASE = "https://api.prod.whoop.com/developer/v2"
SCOPES = "read:recovery read:sleep offline"
DEFAULT_REDIRECT = "http://localhost:8766/whoop/callback"


def oauth(config):
    return OAuthClient(
        name="WHOOP", client_id=config.env_value(SOURCE, "client_id_env"),
        client_secret=config.env_value(SOURCE, "client_secret_env"),
        auth_url=AUTH_URL, token_url=TOKEN_URL,
        redirect_uri=config.connector(SOURCE).get("redirect_uri", DEFAULT_REDIRECT),
        scopes=SCOPES, path=TOKEN_PATH, refresh_scope="offline", state_length=8,
    )


def get_access_token(config):
    return oauth(config).access_token()


def _api_get(token, path, params):
    if path not in {"/recovery", "/activity/sleep"}:
        raise ConnectorError("Unsupported WHOOP path.")
    params = dict(params)
    rows, seen = [], set()
    for _ in range(100):
        url = f"{API_BASE}{path}?{urllib.parse.urlencode(params)}"
        result = get_json(url, token, name=f"WHOOP {path}")
        if not isinstance(result, dict) or not isinstance(result.get("records"), list):
            raise ConnectorError("WHOOP returned an unexpected record collection.")
        if any(not isinstance(row, dict) for row in result["records"]):
            raise ConnectorError("WHOOP returned an unexpected record shape.")
        rows.extend(result["records"])
        token_next = result.get("next_token")
        if not token_next:
            return rows
        if not isinstance(token_next, str) or token_next in seen:
            raise ConnectorError("WHOOP repeated an invalid pagination token.")
        seen.add(token_next)
        params["nextToken"] = token_next  # official v2 request parameter
    raise ConnectorError("WHOOP pagination safety bound reached.")


def checked_number(value, minimum, maximum):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and minimum <= value <= maximum:
        return value
    return None


def sleep_end_day(sleep, timezone):
    if sleep.get("nap") is not False:
        return None
    end = sleep.get("end")
    if not isinstance(end, str):
        return None
    try:
        timestamp = dt.datetime.fromisoformat(end.replace("Z", "+00:00"))
        return timestamp.astimezone(timezone).date().isoformat() if timestamp.tzinfo else None
    except ValueError:
        return None


def dated_recoveries(recovery, sleeps, timezone, start, end):
    """Recovery's physiological cycle may span two days. Date it only by a
    matching non-nap sleep's recorded end, never by pull timestamp."""
    by_id = {}
    ambiguous = set()
    for sleep in sleeps:
        identifier = sleep.get("id")
        if not isinstance(identifier, str) or not identifier:
            continue
        if identifier in by_id and by_id[identifier] != sleep:
            ambiguous.add(identifier)
        by_id[identifier] = sleep
    records = []
    for raw in recovery:
        sleep_id = raw.get("sleep_id")
        linked = by_id.get(sleep_id) if isinstance(sleep_id, str) and sleep_id not in ambiguous else None
        if not linked or raw.get("cycle_id") is None or raw.get("cycle_id") != linked.get("cycle_id"):
            continue
        day = sleep_end_day(linked, timezone)
        if not day or not start.isoformat() <= day <= end.isoformat():
            continue
        score = raw.get("score")
        if raw.get("score_state") != "SCORED" or not isinstance(score, dict):
            continue
        readiness = checked_number(score.get("recovery_score"), 0, 100)
        if readiness is None:
            continue
        records.append({
            "cycle_id": raw["cycle_id"],
            "observation_date": day,
            "sleep_end": linked["end"],
            "score_state": "SCORED",
            "score": {
                "recovery_score": readiness,
                "resting_heart_rate": checked_number(score.get("resting_heart_rate"), 1, 300),
                "hrv_rmssd_milli": checked_number(score.get("hrv_rmssd_milli"), 1, 1000),
            },
        })
    return sorted(records, key=lambda row: row["observation_date"])


def pull_range(token, start, end, timezone):
    # UTC bounds derived from athlete-local midnight, not the host's timezone.
    # Include an extra day so the sleep intersecting the first local date is visible.
    before = dt.datetime.combine(start - dt.timedelta(days=1), dt.time.min, timezone)
    after = dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, timezone)
    params = {
        "start": before.astimezone(dt.timezone.utc).isoformat(),
        "end": after.astimezone(dt.timezone.utc).isoformat(),
        "limit": 25,
    }
    recovery = _api_get(token, "/recovery", params)
    sleep = _api_get(token, "/activity/sleep", params)
    records = dated_recoveries(recovery, sleep, timezone, start, end)
    current = [row for row in records if row["observation_date"] == end.isoformat()]
    # Ambiguous same-day records are not a reliable current recovery observation.
    is_current = len(current) == 1 or (current and all(row == current[0] for row in current))
    return {
        "provider": "whoop_oauth", "sync_status": "ok",
        "observation_date": end.isoformat() if is_current else None,
        "recovery": {"records": records},
    }


def sync(config, days, *, authorize=False, cache=None):
    if not config.connector_enabled(SOURCE):
        return ConnectorResult.not_configured(SOURCE)
    try:
        end = athlete_today(config)
        if not 1 <= days <= 31:
            raise ConfigError("WHOOP recovery history requires 1–31 days.")
        cache = cache or Cache()
        cache.write(SOURCE, end, {"provider": "whoop_oauth", "sync_status": "error", "observation_date": None})
        client = oauth(config)
        token = client.authorize() if authorize else client.access_token()
        start, end = date_range(days, end=end)
        payload = pull_range(token, start, end, ZoneInfo(config.timezone))
        cache.write(SOURCE, end, payload)
        return ConnectorResult.ok_result(SOURCE, payload)
    except (ConfigError, ConnectorError, OSError) as error:
        return ConnectorResult.error_result(SOURCE, str(error) if not isinstance(error, OSError) else "WHOOP: private credential/cache file unavailable.")


def verify(config):
    end = athlete_today(config)
    payload = pull_range(get_access_token(config), end, end, ZoneInfo(config.timezone))
    return "Authenticated WHOOP recovery/sleep reads confirmed; " + (
        "today's scored recovery linked to sleep." if payload["observation_date"] else "no unambiguous current scored recovery yet."
    )


def main():
    parser = argparse.ArgumentParser(description="Read your own WHOOP recovery (OAuth).")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--authorize", action="store_true",
                        help="Explicit interactive consent in your own browser (never scheduled).")
    args = parser.parse_args()
    try:
        result = sync(Config.load(), args.days, authorize=args.authorize)
    except ConfigError as error:
        eprint(f"WHOOP config: {error}")
        return 1
    print(f"whoop sync: {result.status}")
    if result.status == "ok":
        print(f"  current recovery: {'yes' if result.data['observation_date'] else 'unavailable'}")
    elif result.error:
        print(f"  {result.error}")
    return 0 if result.status in {"ok", "not_configured"} else 1


if __name__ == "__main__":
    sys.exit(main())
