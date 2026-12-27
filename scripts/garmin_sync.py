#!/usr/bin/env python3
"""Read your own Garmin Connect data using Garmin's official Personal API.

Official contract:
https://developer.garmin.com/gc-developer-program/personal/personal-api/
https://github.com/garmin/connect-personal-api-python

This connector is read-only. It does not use consumer login, passwords, MFA,
or reverse-engineered workout upload. Garmin Personal API does not document
training readiness or workout creation in its reference client; unavailable
values stay unavailable. No account connection is inferred from a cache date.
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
import urllib.parse
import urllib.request

from common import Cache, Config, ConfigError, ConnectorResult, date_range, eprint
from connector_auth import ConnectorError, athlete_today, get_json, parse_observation_day, request

SOURCE = "garmin"
API_BASE = "https://personal.connectapi.garmin.com"
TOKEN_URL = API_BASE + "/personalapitoken-service/personal-api/personal-api-key/token"
ACTIVITIES_PATH = "/activitylist-service/activities/search/activities"
PAGE_SIZE = 40
MAX_PAGES = 100
ACTIVITY_HISTORY_DAYS = 70


class GarminPersonalClient:
    def __init__(self, access_token):
        self._token = access_token

    def get(self, path, params=None):
        query = ("?" + urllib.parse.urlencode(params)) if params else ""
        return get_json(API_BASE + path + query, self._token, name="Garmin Personal API")


def get_client(config):
    key = config.env_value("garmin", "api_key_env")
    if not key:
        raise ConfigError("Garmin Personal API key missing. Set connectors.garmin.api_key_env "
                          "to GARMIN_PERSONAL_API_KEY and enter your own key locally; legacy email/password login is not supported.")
    req = urllib.request.Request(TOKEN_URL, method="POST", data=b"",
        headers={"Authorization": f"ApiKey {key}", "Accept": "*/*"})
    # Garmin's first-party SDK confirms the token response is a bare JWT.
    token = request(req, name="Garmin token exchange", raw=True)
    if not token or len(token.split(".")) != 3 or any(c.isspace() for c in token):
        raise ConnectorError("Garmin token exchange did not return a usable bearer token.")
    return GarminPersonalClient(token)


def scalar(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def day_record(payload, expected_date, nested_key=None):
    if not isinstance(payload, dict):
        return None
    block = payload.get(nested_key) if nested_key and isinstance(payload.get(nested_key), dict) else payload
    # Date must actually come from the provider record; never use the requested date as proof.
    day = parse_observation_day(block.get("calendarDate")) or parse_observation_day(block.get("date"))
    return block if day == expected_date else None


def optional_read(client, path, params=None):
    try:
        return client.get(path, params)
    except ConnectorError as error:
        # An explicitly missing daily measurement is not an authorization/rate-limit failure.
        if getattr(error, "http_status", None) == 404:
            return None
        raise


def normalize_day(date, sleep, hrv, summary):
    date_str = date.isoformat()
    sleep_record = day_record(sleep, date_str, "dailySleepDTO")
    hrv_record = day_record(hrv, date_str, "hrvSummary")
    summary_record = day_record(summary, date_str)
    sleep_seconds = scalar(sleep_record.get("sleepTimeSeconds")) if sleep_record else None
    hrv_ms = scalar(hrv_record.get("lastNightAvg")) if hrv_record else None
    resting_hr = scalar(summary_record.get("restingHeartRate")) if summary_record else None
    if sleep_seconds is not None and sleep_seconds <= 0:
        sleep_seconds = None
    if hrv_ms is not None and hrv_ms <= 0:
        hrv_ms = None
    if resting_hr is not None and resting_hr <= 0:
        resting_hr = None
    observed = date_str if any(x is not None for x in (sleep_seconds, hrv_ms, resting_hr)) else None
    return {
        "date": date_str, "observation_date": observed,
        "sleep": {"dailySleepDTO": {"calendarDate": date_str, "sleepTimeSeconds": sleep_seconds}} if sleep_seconds is not None else None,
        "hrv": {"calendarDate": date_str, "lastNightAvg": hrv_ms} if hrv_ms is not None else None,
        "resting_hr": {"calendarDate": date_str, "restingHeartRate": resting_hr} if resting_hr is not None else None,
        "training_readiness": None,
    }


def summary_by_day(client, start, end):
    raw = client.get("/usersummary-service/v2/dailysummaries", {
        "startDate": start.isoformat(), "endDate": end.isoformat(),
    })
    if not isinstance(raw, list) or any(not isinstance(row, dict) for row in raw):
        raise ConnectorError("Garmin daily summaries returned an unexpected shape; no data accepted.")
    return {row.get("calendarDate"): row for row in raw if parse_observation_day(row.get("calendarDate"))}


def parse_activity(row, start, end):
    """Keep only history fields used by the coach; never infer pace or session intensity."""
    if not isinstance(row, dict):
        raise ConnectorError("Garmin activity page contained an unexpected record.")
    activity_id = row.get("activityId")
    stamp = row.get("startTimeLocal")
    if isinstance(activity_id, bool) or not isinstance(activity_id, (int, str)) or not str(activity_id).isdigit():
        raise ConnectorError("Garmin activity record lacks a stable ID.")
    if not isinstance(stamp, str):
        raise ConnectorError("Garmin activity record lacks local start time.")
    try:
        day = dt.date.fromisoformat(stamp[:10])
    except ValueError:
        raise ConnectorError("Garmin activity record has an invalid local start date.") from None
    if not start <= day <= end:
        # Do not imply known coverage when provider ignores the requested range.
        raise ConnectorError("Garmin returned an activity outside the requested date range.")
    duration = scalar(row.get("duration"))
    distance = scalar(row.get("distance"))
    if duration is None or duration < 0 or (distance is not None and distance < 0):
        raise ConnectorError("Garmin activity record has invalid duration or distance.")
    type_key = row.get("activityType")
    if isinstance(type_key, dict):
        type_key = {"typeKey": type_key.get("typeKey")} if isinstance(type_key.get("typeKey"), str) else None
    else:
        type_key = None
    return {
        "activityId": activity_id,
        "startTimeLocal": stamp,
        "startTimeGMT": row.get("startTimeGMT") if isinstance(row.get("startTimeGMT"), str) else None,
        "activityType": type_key,
        "duration": duration,
        "distance": distance,
    }


def pull_activities(client, start, end):
    activities = []
    seen = set()
    for page in range(MAX_PAGES):
        rows = client.get(ACTIVITIES_PATH, {
            "start": page * PAGE_SIZE, "limit": PAGE_SIZE,
            "startDate": start.isoformat(), "endDate": end.isoformat(),
        })
        if not isinstance(rows, list) or len(rows) > PAGE_SIZE:
            raise ConnectorError("Garmin activity pagination returned an unexpected page.")
        for row in rows:
            normalized = parse_activity(row, start, end)
            key = str(normalized["activityId"])
            if key in seen:
                raise ConnectorError("Garmin activity pages overlapped; refusing to claim complete history.")
            seen.add(key)
            activities.append(normalized)
        if len(rows) < PAGE_SIZE:
            return activities
    raise ConnectorError("Garmin activity history exceeded pagination safety bound; no complete coverage claimed.")


def pull(config, client, days, end):
    # Garmin's range endpoint accepts at most one month for summaries.
    start, end = date_range(days, end=end)
    summaries = summary_by_day(client, start, end)
    rows = []
    for offset in range(days):
        day = start + dt.timedelta(days=offset)
        day_str = day.isoformat()
        sleep = optional_read(client, "/sleep-service/sleep/dailySleep", {"date": day_str})
        hrv = optional_read(client, f"/hrv-service/hrv/{day_str}")
        rows.append(normalize_day(day, sleep, hrv, summaries.get(day_str)))
    activity_start = end - dt.timedelta(days=ACTIVITY_HISTORY_DAYS - 1)
    activities = pull_activities(client, activity_start, end)
    return {
        "provider": "garmin_personal_api", "sync_status": "ok",
        "observation_date": rows[-1]["observation_date"],
        "days": rows,
        "activities_start_date": activity_start.isoformat(),
        "activities_end_date": end.isoformat(),
        "activities": activities,
    }


def sync(config, days, *, cache=None):
    if not config.connector_enabled(SOURCE):
        return ConnectorResult.not_configured(SOURCE)
    try:
        end = athlete_today(config)
        if not 1 <= days <= 31:
            raise ConfigError("Garmin recovery history requires 1–31 days.")
        cache = cache or Cache()
    except (ConfigError, OSError) as error:
        return ConnectorResult.error_result(SOURCE, str(error))
    try:
        # A failed new pull must not leave the old same-day payload as if it succeeded.
        cache.write(SOURCE, end, {"provider": "garmin_personal_api", "sync_status": "error", "observation_date": None})
        payload = pull(config, get_client(config), days, end)
        cache.write(SOURCE, end, payload)
        return ConnectorResult.ok_result(SOURCE, payload)
    except (ConfigError, ConnectorError) as error:
        return ConnectorResult.error_result(SOURCE, str(error))


def verify(config):
    """Actual authenticated minimal read (does not push, write, or print data)."""
    end = athlete_today(config)
    client = get_client(config)
    # Confirm access to selected recovery and activity endpoints. Empty data is
    # a successful authorized read, but not evidence of a current recovery score.
    summaries = summary_by_day(client, end, end)
    sleep = optional_read(client, "/sleep-service/sleep/dailySleep", {"date": end.isoformat()})
    hrv = optional_read(client, f"/hrv-service/hrv/{end.isoformat()}")
    observed = normalize_day(end, sleep, hrv, summaries.get(end.isoformat()))["observation_date"]
    rows = client.get(ACTIVITIES_PATH, {
        "start": 0, "limit": 1, "startDate": (end - dt.timedelta(days=6)).isoformat(), "endDate": end.isoformat()
    })
    if not isinstance(rows, list):
        raise ConnectorError("Garmin activity verification returned an unexpected format.")
    if rows:
        parse_activity(rows[0], end - dt.timedelta(days=6), end)
    return "Authenticated recovery/activity reads confirmed; " + (
        "today's recovery metrics present (no official readiness score)." if observed else "no current recovery metrics yet."
    )


def main():
    parser = argparse.ArgumentParser(description="Read own Garmin Personal API recovery and activities.")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    try:
        result = sync(Config.load(), args.days)
    except ConfigError as error:
        eprint(f"Garmin config: {error}")
        return 1
    print(f"garmin sync: {result.status}")
    if result.status == "ok":
        print(f"  {len(result.data['activities'])} activity records; current recovery metrics: {'yes' if result.data['observation_date'] else 'unavailable'}")
    elif result.error:
        print(f"  {result.error}")
    return 0 if result.status in {"ok", "not_configured"} else 1


if __name__ == "__main__":
    sys.exit(main())
