#!/usr/bin/env python3
"""
Proves your setup actually works — the "evidence, not vibes" check.

Plain-English version: this doesn't just check that files exist. It calls
your actual connectors (Garmin, Whoop, Oura) with real credentials, pings
your Telegram bot, and checks whether the daily schedule is installed. If
something's wrong, it tells you exactly what and why, in one table, instead
of you finding out three days from now that your coach never messaged you.

Run it any time you want to confirm things are working:
    python check_setup.py

Exits with a non-zero code if anything CRITICAL failed (so it's safe to use
in a script or a "did setup work" check), but non-critical issues (an
optional connector that's just not configured, a schedule that's not
installed yet) don't fail the whole run.
"""

from __future__ import annotations

import datetime as dt
import os
import stat
import json
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from common import CONFIG_PATH, ENV_PATH, Cache, Config, ConfigError, KIT_ROOT, eprint, load_env
from connector_auth import ConnectorError, athlete_today, get_json, request


@dataclass
class CheckResult:
    name: str
    ok: bool
    critical: bool
    detail: str


def check_config_and_env() -> tuple[list[CheckResult], Optional[Config]]:
    results = []
    if not CONFIG_PATH.exists():
        results.append(
            CheckResult(
                "config.json exists", False, True,
                f"Missing at {CONFIG_PATH}. Copy setup/config.example.json to config.json.",
            )
        )
        return results, None
    results.append(CheckResult("config.json exists", True, True, str(CONFIG_PATH)))

    if ENV_PATH.exists() or ENV_PATH.is_symlink():
        info = ENV_PATH.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            results.append(CheckResult(".env private", False, True, "Require owner-only regular file: chmod 600 .env; never use a symlink."))
            return results, None
        results.append(CheckResult(".env private", True, False, "owner-only local secrets"))
    else:
        results.append(CheckResult(".env exists", False, False, "not present; only needed for enabled credentialed connectors"))

    try:
        config = Config.load()
        athlete_today(config)
    except ConfigError as e:
        results.append(CheckResult("config.json valid", False, True, str(e)))
        return results, None
    results.append(CheckResult("config.json valid", True, True, "valid configuration and timezone"))

    return results, config


def check_vault(config: Config) -> CheckResult:
    vault = config.vault_path
    if vault.exists() and vault.is_dir():
        return CheckResult("vault path exists", True, False, str(vault))
    return CheckResult("vault path exists", False, False, f"{vault} not found — build_data.py may not have run yet, or paths.vault in config.json is wrong.")


def _check_provider(config, source, module):
    name = f"{source} connector"
    if not config.connector_enabled(source):
        return CheckResult(name, True, False, "disabled — skipped (not connected)")
    try:
        return CheckResult(name, True, True, module.verify(config))
    except (ConfigError, ConnectorError) as error:
        return CheckResult(name, False, True, str(error))
    except (OSError, ValueError, TypeError):
        return CheckResult(name, False, True, "private credentials unavailable or provider record invalid; no successful check")


def check_garmin(config: Config) -> CheckResult:
    import garmin_sync
    return _check_provider(config, "garmin", garmin_sync)


def check_oura(config: Config) -> CheckResult:
    import oura_sync
    return _check_provider(config, "oura", oura_sync)


def check_whoop(config: Config) -> CheckResult:
    import whoop_sync
    return _check_provider(config, "whoop", whoop_sync)


def check_strava(config: Config) -> CheckResult:
    name = "Strava history import"
    if not config.connector_enabled("strava"):
        return CheckResult(name, True, False, "disabled — skipped (not connected)")
    # The kit cannot authenticate Claude's official MCP from a separate Python
    # process. Verify the normalized imported history, not merely setup state.
    payload = Cache().read("strava", athlete_today(config))
    if not isinstance(payload, dict) or payload.get("sync_status") != "ok":
        return CheckResult(name, False, True, "No successful current history import. In your Project, verify the official Strava connection with a real activity, then import verified history.")
    sessions = payload.get("activities")
    if (payload.get("provider") != "strava_mcp_import" or payload.get("coverage_confirmed") is not True
        or not isinstance(sessions, list) or not payload.get("activities_start_date")
        or payload.get("activities_end_date") != athlete_today(config).isoformat()):
        return CheckResult(name, False, True, "Import lacks verified activity date coverage or records.")
    return CheckResult(name, True, True, "current history import present; live MCP auth must be checked in Claude's Project")


def check_apple_health(config: Config) -> CheckResult:
    name = "Apple Health receipt"
    if not config.connector_enabled("apple_health"):
        return CheckResult(name, True, False, "disabled — skipped (not connected)")
    payload = Cache().read("apple_health", athlete_today(config))
    if (not isinstance(payload, dict) or payload.get("sync_status") != "receipt_only"
        or not payload.get("last_received_at")):
        return CheckResult(name, False, True, "Not verified; no current authenticated export receipt. Receipt-only, not a usable recovery source.")
    return CheckResult(name, True, False, "authenticated/local export receipt only; no readiness or activity ingestion validated")


def check_telegram(config: Config) -> CheckResult:
    name = "telegram bot"
    if not config.get("telegram", "enabled", default=False):
        return CheckResult(name, True, False, "disabled — skipped (not connected)")
    bot_token = os.environ.get(config.get("telegram", "bot_token_env", default="TELEGRAM_BOT_TOKEN"), "")
    chat_id = os.environ.get(config.get("telegram", "chat_id_env", default="TELEGRAM_CHAT_ID"), "")
    # Telegram includes bot token in its documented URL path; restrict syntax
    # to prevent an arbitrary URL and never print the URL or provider body.
    if (not bot_token or ":" not in bot_token or not bot_token.replace(":", "", 1).replace("_", "").replace("-", "").isalnum()
        or not chat_id or not chat_id.lstrip("-").isdigit()):
        return CheckResult(name, False, True, "enabled but private bot token/chat ID are absent or malformed")
    import urllib.parse
    url = f"https://api.telegram.org/bot{bot_token}/getChat?{urllib.parse.urlencode({'chat_id': chat_id})}"
    try:
        body = request(urllib.request.Request(url), name="Telegram getChat")
        if isinstance(body, dict) and body.get("ok") and body.get("result", {}).get("id") == int(chat_id):
            return CheckResult(name, True, True, "verified configured chat via getChat; no message sent")
        return CheckResult(name, False, True, "Telegram did not confirm the configured chat")
    except ConnectorError as error:
        return CheckResult(name, False, True, str(error))


def check_data_json(config: Config) -> CheckResult:
    name = "dashboard/data.json"
    path = config.dashboard_data_path
    if not path.exists():
        return CheckResult(name, False, False, f"not found at {path} — run build_data.py.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return CheckResult(name, False, True, f"exists but isn't valid JSON: {e}")

    generated_at = data.get("generated_at")
    if not generated_at:
        return CheckResult(name, False, True, "exists but has no generated_at field")

    try:
        generated_dt = dt.datetime.fromisoformat(generated_at)
        age_hours = (dt.datetime.now().astimezone() - generated_dt).total_seconds() / 3600
    except (ValueError, TypeError):
        return CheckResult(name, False, False, "generated_at is not a timezone-aware timestamp")

    if age_hours < -0.1:
        return CheckResult(name, False, True, "dashboard timestamp is in the future")
    if age_hours > 30:
        return CheckResult(name, False, False, f"exists but is {age_hours:.0f}h old — daily_run.sh may not be running.")
    return CheckResult(name, True, False, f"fresh, generated {age_hours:.1f}h ago")


def check_scheduled_job() -> CheckResult:
    name = "scheduled daily job"
    # Tier A only checks this — Tier B uses Claude Cowork Scheduled Tasks,
    # which this script has no way to inspect from the athlete's machine.
    if sys.platform == "darwin":
        plist_dir = Path.home() / "Library" / "LaunchAgents"
        plist_names = ["com.athleteos.daily.plist", "com.athleteos.weekly.plist"]
        matches = [plist_dir / n for n in plist_names if (plist_dir / n).exists()] if plist_dir.exists() else []
        if not matches:
            return CheckResult(name, False, False, f"neither {' nor '.join(plist_names)} found in {plist_dir}, see docs for launchd setup.")
        try:
            loaded = subprocess.run(
                ["launchctl", "list"], capture_output=True, text=True, timeout=10
            ).stdout
        except (OSError, subprocess.SubprocessError):
            return CheckResult(name, False, False, f"found {matches[0].name} but couldn't query launchctl to confirm it's loaded.")
        label = matches[0].stem
        if label in loaded:
            return CheckResult(name, True, False, f"{matches[0].name} is installed and loaded")
        return CheckResult(name, False, False, f"{matches[0].name} exists but isn't loaded — run: launchctl load {matches[0]}")

    try:
        cron_check = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return CheckResult(name, False, False, "cron unavailable; use the optional supported scheduler for your platform.")
    if cron_check.returncode == 0 and "athlete-os" in cron_check.stdout:
        return CheckResult(name, True, False, "found an athlete-os entry in crontab")
    return CheckResult(name, False, False, "no athlete-os cron entry found — see docs for scheduling setup.")


def print_table(results: list[CheckResult]) -> bool:
    """Returns True if everything critical passed."""
    name_width = max(len(r.name) for r in results) + 2
    print(f"\n{'CHECK':<{name_width}} {'RESULT':<8} DETAIL")
    print("-" * 80)
    all_critical_ok = True
    for r in results:
        status = "PASS" if r.ok else ("FAIL" if r.critical else "warn")
        if r.critical and not r.ok:
            all_critical_ok = False
        print(f"{r.name:<{name_width}} {status:<8} {r.detail}")
    print()
    return all_critical_ok


def main() -> int:
    config_results, config = check_config_and_env()
    if config is None:
        print_table(config_results)
        eprint("\nCan't run further checks without a valid config.json — fix the above first.")
        return 1

    load_env()

    results = list(config_results)
    results.append(check_vault(config))
    results.append(check_garmin(config))
    results.append(check_oura(config))
    results.append(check_whoop(config))
    results.append(check_strava(config))
    results.append(check_apple_health(config))
    results.append(check_telegram(config))
    results.append(check_data_json(config))
    if config.get("safety", "automations_enabled", default=False):
        results.append(check_scheduled_job())
    else:
        results.append(CheckResult("automation", True, False, "disabled — review-only mode; no schedule required"))

    all_critical_ok = print_table(results)

    if all_critical_ok:
        print("All critical checks passed.")
        return 0
    print("Some critical checks failed — see FAIL rows above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
