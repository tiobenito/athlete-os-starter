"""Offline connector contract regression tests. No real accounts or API calls."""
import datetime as dt
import json
import os
import stat
import unittest
import urllib.parse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from zoneinfo import ZoneInfo

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import connector_auth as auth
import garmin_sync as garmin
import oura_sync as oura
import whoop_sync as whoop
import check_setup
import health_endpoint as health
from common import Config

DAY = dt.date(2026, 12, 26)
D = DAY.isoformat()


class AuthTests(unittest.TestCase):
    def test_callback_rejects_wrong_path_state_and_ambiguity(self):
        for target in ("/wrong?state=s&code=c", "/cb?state=x&code=c",
                       "/cb?state=s&state=s&code=c", "/cb?state=s&code=c&code=d",
                       "/cb?state=s&error=e&code=c", "/cb?code=c"):
            self.assertIsNone(auth.callback_result(target, "/cb", "s"), target)
        self.assertEqual(auth.callback_result("/cb?state=s&code=c", "/cb", "s"), ("code", "c"))
        self.assertEqual(auth.callback_result("/cb?state=s&error=access_denied", "/cb", "s"), ("error", None))

    def test_redirect_loopback_only(self):
        auth.validate_redirect("http://127.0.0.1:8767/oura/callback")
        for uri in ("http://0.0.0.0:8767/cb", "https://example.com/cb", "http://localhost/cb", "http://localhost:8767/cb?x=1"):
            with self.assertRaises(auth.ConfigError):
                auth.validate_redirect(uri)

    def test_private_token_rotation_and_no_auto_consent(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / ".token.json"
            client = auth.OAuthClient(
                name="Test", client_id="synthetic-id", client_secret="synthetic-secret",
                auth_url="https://example.invalid/auth", token_url="https://example.invalid/token",
                redirect_uri="http://localhost:8767/cb", scopes="daily", path=path, pkce=True)
            with patch.object(auth, "consent_code") as consent:
                with self.assertRaises(auth.ConnectorError):
                    client.access_token()
                consent.assert_not_called()
            old = {"access_token":"old", "refresh_token":"rotate-me",
                   "expires_at": 1, "client_fingerprint":client.fingerprint}
            auth.save_token(path, old)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            with patch.object(auth, "request", return_value={
                "access_token":"new", "refresh_token":"rotated", "expires_in":3600, "token_type":"bearer"
            }) as request:
                self.assertEqual(client.access_token(), "new")
                post = urllib.parse.parse_qs(request.call_args.args[0].data.decode())
                self.assertEqual(post["refresh_token"], ["rotate-me"])
            self.assertEqual(auth.load_token(path)["refresh_token"], "rotated")
            path.chmod(0o644)
            with self.assertRaises(auth.ConnectorError):
                auth.load_token(path)

    def test_explicit_authorize_sends_verifier_and_rotating_token(self):
        with TemporaryDirectory() as tmp:
            client = auth.OAuthClient(name="Oura", client_id="id", client_secret="secret",
                auth_url=oura.AUTH_URL, token_url=oura.TOKEN_URL,
                redirect_uri=oura.DEFAULT_REDIRECT, scopes=oura.SCOPES,
                path=Path(tmp) / "token", pkce=True)
            with patch.object(auth, "consent_code", return_value=("synthetic-code", "synthetic-verifier")) as consent, patch.object(
                auth, "request", return_value={"access_token": "first", "refresh_token":"refresh", "expires_in":3600}
            ) as request:
                self.assertEqual(client.authorize(), "first")
                self.assertTrue(consent.call_args.kwargs["pkce"])
                params = urllib.parse.parse_qs(request.call_args.args[0].data.decode())
                self.assertEqual(params["code_verifier"], ["synthetic-verifier"])
                self.assertEqual(params["grant_type"], ["authorization_code"])

    def test_invalid_token_response_rejected(self):
        for payload in ({"access_token":"a", "expires_in":3600},
                        {"access_token":"a", "refresh_token":"r", "expires_in":True},
                        {"access_token":"a", "refresh_token":"r", "expires_in":-1}):
            with self.assertRaises(auth.ConnectorError):
                auth.token_payload(payload, "Fake")


class GarminTests(unittest.TestCase):
    def test_official_exchange_uses_api_key_not_password(self):
        config = Mock()
        config.env_value.return_value = "synthetic-key"
        with patch.object(garmin, "request", return_value="header.payload.signature") as request:
            client = garmin.get_client(config)
        req = request.call_args.args[0]
        self.assertTrue(req.full_url.startswith("https://personal.connectapi.garmin.com/"))
        self.assertEqual(req.get_header("Authorization"), "ApiKey synthetic-key")
        self.assertEqual(req.get_header("Accept"), "*/*")
        self.assertIsInstance(client, garmin.GarminPersonalClient)

    def test_stale_sleep_never_relabelled(self):
        result = garmin.normalize_day(DAY, {"dailySleepDTO":{"calendarDate":"2026-12-25","sleepTimeSeconds":28000}},
            {"hrvSummary":{"calendarDate":"2026-12-25","lastNightAvg":80}}, {})
        self.assertIsNone(result["observation_date"])
        self.assertIsNone(result["sleep"])
        self.assertIsNone(result["training_readiness"])

    def test_current_metrics_never_fabricate_readiness(self):
        result = garmin.normalize_day(DAY, {"calendarDate":D,"sleepTimeSeconds":28000},
            {"hrvSummary":{"calendarDate":D,"lastNightAvg":75}}, {"calendarDate":D,"restingHeartRate":50})
        self.assertEqual(result["observation_date"], D)
        self.assertEqual(result["hrv"]["lastNightAvg"], 75)
        self.assertIsNone(result["training_readiness"])

    def test_complete_activity_pagination_requires_distinct_ids(self):
        def row(n):
            return {"activityId":n, "startTimeLocal":D+" 12:30:00", "duration":1800,
                    "distance":5000, "activityType":{"typeKey":"running"}}
        client = Mock()
        with patch.object(garmin, "PAGE_SIZE", 2):
            client.get.side_effect = [[row(1),row(2)], [row(3)]]
            self.assertEqual(len(garmin.pull_activities(client, DAY, DAY)), 3)
            client.get.side_effect = [[row(1),row(2)], [row(2)]]
            with self.assertRaises(auth.ConnectorError):
                garmin.pull_activities(client, DAY, DAY)


class OuraTests(unittest.TestCase):
    def test_date_not_last_item(self):
        raw = {"data":[{"day":D,"score":78}, {"day":"2026-12-25","score":99}]}
        self.assertEqual(oura.readiness_score(raw, D), 78)
        self.assertIsNone(oura.readiness_score({"data":[{"day":"2026-12-25","score":99}]}, D))
        self.assertIsNone(oura.readiness_score({"data":[{"day":D,"score":78},{"day":D,"score":81}]}, D))
        self.assertEqual(oura.sleep_hours({"data":[{"day":D,"type":"long_sleep","total_sleep_duration":28800}]}, D), 8)

    def test_pagination_trims_private_details_and_stale_records(self):
        with patch.object(oura, "get_json", side_effect=[
            {"data":[{"day":"2026-12-25","score":99}], "next_token":"next"},
            {"data":[{"day":D,"score":75,"extra":"private"}]},
        ]) as get:
            result = oura._api_get("synthetic", "daily_readiness", DAY, DAY)
        self.assertEqual(result["data"], [{"day":D,"score":75,"observation_date":D}])
        self.assertIn("next_token=next", get.call_args.args[0])

    def test_failed_pull_tombstones_current_cache(self):
        config, cache = Mock(), Mock()
        config.connector_enabled.return_value = True
        with patch.object(oura, "athlete_today", return_value=DAY), patch.object(oura, "oauth", side_effect=auth.ConnectorError("expired")):
            result = oura.sync(config, 7, cache=cache)
        self.assertEqual(result.status, "error")
        cache.write.assert_called_once_with("oura", DAY, {
            "provider":"oura_oauth", "sync_status":"error", "observation_date":None})


class WhoopTests(unittest.TestCase):
    def test_recovery_requires_non_nap_link_and_local_date(self):
        recovery = [{"sleep_id":"s", "cycle_id":7, "score_state":"SCORED",
                     "score":{"recovery_score":93, "hrv_rmssd_milli":70}}]
        sleep = [{"id":"s", "cycle_id":7, "nap":False, "end":"2026-12-26T03:00:00Z"}]
        zone = ZoneInfo("America/Los_Angeles")
        # UTC Dec 26 is Dec 25 for the athlete; do not claim current score.
        self.assertEqual(whoop.dated_recoveries(recovery, sleep, zone, DAY, DAY), [])
        sleep[0]["end"] = "2026-12-26T18:00:00Z"
        self.assertEqual(whoop.dated_recoveries(recovery, sleep, zone, DAY, DAY)[0]["observation_date"], D)
        sleep[0]["nap"] = True
        self.assertEqual(whoop.dated_recoveries(recovery, sleep, zone, DAY, DAY), [])
        sleep[0]["nap"] = False
        sleep[0]["cycle_id"] = 8
        self.assertEqual(whoop.dated_recoveries(recovery, sleep, zone, DAY, DAY), [])

    def test_whoop_pagination_uses_documented_next_token_query(self):
        with patch.object(whoop, "get_json", side_effect=[
            {"records":[{"id":"a"}], "next_token":"cursor"},
            {"records":[{"id":"b"}]},
        ]) as get:
            self.assertEqual(len(whoop._api_get("synthetic", "/recovery", {"limit":25})), 2)
            self.assertIn("nextToken=cursor", get.call_args.args[0])
        self.assertIn("offline", whoop.SCOPES.split())


class SetupTests(unittest.TestCase):
    def test_missing_enabled_auth_is_critical(self):
        config = Mock()
        config.connector_enabled.return_value = True
        for check, module in [(check_setup.check_garmin, garmin), (check_setup.check_oura, oura),
                              (check_setup.check_whoop, whoop)]:
            with patch.object(module, "verify", side_effect=auth.ConnectorError("test authorization required")):
                result = check(config)
                self.assertTrue(result.critical)
                self.assertFalse(result.ok)

    def test_receipt_only_has_no_health_values(self):
        config, cache = Mock(), Mock()
        with patch.object(health, "athlete_today", return_value=DAY):
            result = health.receipt({"data":{"metrics":[{"private":"never save"}]}}, config, cache)
        self.assertEqual(result["sync_status"], "receipt_only")
        self.assertIsNone(result["observation_date"])
        self.assertNotIn("private", json.dumps(cache.write.call_args.args[2]))

    def test_review_only_defaults_and_no_passwords(self):
        path = Path(__file__).resolve().parents[1] / "setup/config.example.json"
        config = json.loads(path.read_text())
        self.assertFalse(any(v["enabled"] for v in config["connectors"].values() if isinstance(v, dict)))
        for field in ("automations_enabled", "watch_push_enabled", "telegram_enabled", "claude_data_consent"):
            self.assertFalse(config["safety"][field])
        self.assertIn("api_key_env", config["connectors"]["garmin"])
        self.assertNotIn("password_env", config["connectors"]["garmin"])


if __name__ == "__main__":
    unittest.main()
