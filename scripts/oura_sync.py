#!/usr/bin/env python3
"""Read Oura recovery via official OAuth 2.0. PATs are no longer supported.

Register your own OAuth application with redirect http://localhost:8767/oura/callback.
Set OURA_CLIENT_ID and OURA_CLIENT_SECRET in your local .env and run:
    python scripts/oura_sync.py --authorize
Then normal pulls use the rotating private token:
    python scripts/oura_sync.py --days 7
https://cloud.ouraring.com/docs/authentication
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
import urllib.parse

from common import Cache, Config, ConfigError, ConnectorResult, KIT_ROOT, date_range, eprint
from connector_auth import ConnectorError, OAuthClient, athlete_today, get_json, parse_observation_day

SOURCE = "oura"
TOKEN_PATH = KIT_ROOT / ".oura_token.json"
AUTH_URL = "https://cloud.ouraring.com/oauth/authorize"
TOKEN_URL = "https://api.ouraring.com/oauth/token"
API_BASE = "https://api.ouraring.com/v2/usercollection"
SCOPES = "daily"  # No profile, email, detailed heart rate or unrelated health scopes.
DEFAULT_REDIRECT = "http://localhost:8767/oura/callback"
ENDPOINT_FIELDS = {
    "daily_readiness": "day,score",
    "daily_sleep": "day,score",
    "sleep": "day,type,total_sleep_duration",
}


def oauth(config):
    return OAuthClient(
        name="Oura", client_id=config.env_value(SOURCE, "client_id_env"),
        client_secret=config.env_value(SOURCE, "client_secret_env"),
        auth_url=AUTH_URL, token_url=TOKEN_URL,
        redirect_uri=config.connector(SOURCE).get("redirect_uri", DEFAULT_REDIRECT),
        scopes=SCOPES, path=TOKEN_PATH, pkce=True,
    )


def _api_get(token, endpoint, start, end):
    if endpoint not in ENDPOINT_FIELDS:
        raise ConnectorError("Unsupported Oura endpoint.")
    params = {"start_date": start.isoformat(), "end_date": end.isoformat(), "fields": ENDPOINT_FIELDS[endpoint]}
    records, seen_pages = [], set()
    for _ in range(100):
        url = f"{API_BASE}/{endpoint}?{urllib.parse.urlencode(params)}"
        payload = get_json(url, token, name=f"Oura {endpoint}")
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ConnectorError(f"Oura {endpoint}: unexpected response shape.")
        for row in payload["data"]:
            if not isinstance(row, dict):
                raise ConnectorError(f"Oura {endpoint}: unexpected record shape.")
            day = parse_observation_day(row.get("day"))
            if day is None or not start.isoformat() <= day <= end.isoformat():
                # Never assign a missing date using request or cache metadata.
                continue
            keys = ENDPOINT_FIELDS[endpoint].split(",")
            normalized = {key: row.get(key) for key in keys}
            normalized["observation_date"] = day
            records.append(normalized)
        next_token = payload.get("next_token")
        if not next_token:
            return {"data": sorted(records, key=lambda row: row["day"])}
        if not isinstance(next_token, str) or next_token in seen_pages:
            raise ConnectorError(f"Oura {endpoint}: invalid pagination token.")
        seen_pages.add(next_token)
        params["next_token"] = next_token
    raise ConnectorError(f"Oura {endpoint}: pagination safety bound reached.")


def records_for_day(payload, observation_date):
    day = parse_observation_day(observation_date)
    if not day or not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return []
    return [row for row in payload["data"] if isinstance(row, dict) and row.get("day") == day]


def readiness_score(payload, observation_date=None):
    """Return one confirmed daily score, never a previous day's value as current."""
    day = observation_date or dt.date.today().isoformat()
    scores = []
    for row in records_for_day(payload, day):
        score = row.get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool) and math.isfinite(score) and 0 <= score <= 100:
            scores.append(score)
    # Conflicting same-day records are not an unambiguous readiness observation.
    return scores[0] if scores and len(set(scores)) == 1 else None


def sleep_hours(payload, observation_date=None):
    """Use actual sleep periods (seconds); daily_sleep only carries a score."""
    day = observation_date or dt.date.today().isoformat()
    periods = []
    for row in records_for_day(payload, day):
        if row.get("type") in {"deleted", "rest"}:
            continue
        seconds = row.get("total_sleep_duration")
        if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and math.isfinite(seconds) and 0 < seconds <= 86400:
            periods.append(seconds)
    return round(max(periods) / 3600, 1) if periods else None


def pull_range(token, start, end):
    result = {endpoint: _api_get(token, endpoint, start, end) for endpoint in ENDPOINT_FIELDS}
    return {
        "provider": "oura_oauth", "sync_status": "ok",
        "observation_date": end.isoformat() if readiness_score(result["daily_readiness"], end.isoformat()) is not None else None,
        **result,
    }


def sync(config, days, *, authorize=False, cache=None):
    if not config.connector_enabled(SOURCE):
        return ConnectorResult.not_configured(SOURCE)
    try:
        end = athlete_today(config)
        if not 1 <= days <= 31:
            raise ConfigError("Oura recovery history requires 1–31 days.")
        cache = cache or Cache()
        cache.write(SOURCE, end, {"provider": "oura_oauth", "sync_status": "error", "observation_date": None})
        client = oauth(config)
        token = client.authorize() if authorize else client.access_token()
        start, end = date_range(days, end=end)
        payload = pull_range(token, start, end)
        cache.write(SOURCE, end, payload)
        return ConnectorResult.ok_result(SOURCE, payload)
    except (ConfigError, ConnectorError, OSError) as error:
        return ConnectorResult.error_result(SOURCE, str(error) if not isinstance(error, OSError) else "Oura: private credential/cache file unavailable.")


def verify(config):
    end = athlete_today(config)
    token = oauth(config).access_token()
    payload = pull_range(token, end, end)
    return "Authenticated Oura daily/sleep reads confirmed; " + (
        "today's readiness present." if payload["observation_date"] else "no current readiness yet."
    )


def main():
    parser = argparse.ArgumentParser(description="Read your own Oura recovery (OAuth).")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--authorize", action="store_true",
                        help="Explicit interactive consent in your own browser (never scheduled).")
    args = parser.parse_args()
    try:
        result = sync(Config.load(), args.days, authorize=args.authorize)
    except ConfigError as error:
        eprint(f"Oura config: {error}")
        return 1
    print(f"oura sync: {result.status}")
    if result.status == "ok":
        print(f"  current readiness: {'yes' if result.data['observation_date'] else 'unavailable'}")
    elif result.error:
        print(f"  {result.error}")
    return 0 if result.status in {"ok", "not_configured"} else 1


if __name__ == "__main__":
    sys.exit(main())
