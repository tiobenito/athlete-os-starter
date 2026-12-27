"""Offline acceptance tests. All connector/model/Telegram network calls are
substituted with fixtures in an isolated temporary directory."""
from __future__ import annotations
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from common import Cache, Config, compute_load
from history import normalize_history, history_window
from build_data import compute_readiness, build_volume
from safety import load_envelope, delivery_gate


DAY = dt.date(2026, 12, 26)


def session(date, distance=2, kind="easy"):
    return {"date": str(date), "session": {"title": "Easy review draft" if kind != "rest" else "Rest review draft",
        "type": kind, "duration_min": 30 if kind != "rest" else 0, "distance_km": distance if kind != "rest" else None,
        "intensity": "Zone 2" if kind != "rest" else "None", "structure": ["Easy review only"] if kind != "rest" else [],
        "purpose": "Review", "rationale": "Synthetic fixture, not a plan", "pushed_to_watch": False}}


class Core(unittest.TestCase):
    def test_stale_provider_observation_even_with_fresh_download(self):
        stale = {"sync_status":"ok", "observation_date":str(DAY), "daily_readiness":{"data":[{"day":str(DAY-dt.timedelta(days=1)), "score":98}]}}
        result = compute_readiness(None, stale, None, DAY)
        self.assertIsNone(result["score"])
        self.assertNotEqual(result["verdict"], "GO")
        good = {"sync_status":"ok", "observation_date":str(DAY), "recovery":{"records":[{"observation_date":str(DAY),"score":{"recovery_score":73}}]}}
        self.assertEqual(compute_readiness(good, stale, None, DAY)["score"], 73)

    def test_garmin_sleep_not_a_fabricated_score(self):
        payload = {"sync_status":"ok", "observation_date":str(DAY), "days":[{"observation_date":str(DAY),
                   "sleep":{"dailySleepDTO":{"sleepTimeSeconds":28800}}}]}
        result = compute_readiness(None, None, payload, DAY)
        self.assertIsNone(result["score"])
        self.assertEqual(result["sources"]["sleep_hours"], 8)

    def test_complete_history_dedup_and_unknown_intensity(self):
        act = {"id":"a", "date":str(DAY), "title":"Run", "duration_min":30, "distance_km":10}
        rows = normalize_history([act, act], "strava", DAY-dt.timedelta(days=30), DAY)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "unknown")
        volume = build_volume(rows, 2, "mi", DAY, DAY-dt.timedelta(days=30), DAY)
        self.assertAlmostEqual(volume["weeks"][-1]["value"], 6.2)
        self.assertIsNone(compute_load(rows, DAY, DAY-dt.timedelta(days=30), DAY).ratio)
        self.assertIsNone(compute_load([], DAY).acute_7d)
        self.assertEqual(compute_load([], DAY, DAY-dt.timedelta(days=30), DAY).acute_7d, 0)

    def test_stale_draft_and_invalid_watch_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"draft.json"
            p.write_text(json.dumps(session(DAY-dt.timedelta(days=1))))
            with self.assertRaises(ValueError):
                load_envelope(p, DAY)
            invalid = session(DAY)
            invalid["session"]["pushed_to_watch"] = True
            p.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                load_envelope(p, DAY)

    def test_exact_structured_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"draft.json"
            value = session(DAY)
            value["steps"] = [{"duration_sec":600,"intensity":"easy","description":"warm up"},
                              {"duration_sec":1200,"intensity":"Zone 2","description":"steady"}]
            p.write_text(json.dumps(value))
            self.assertEqual(load_envelope(p, DAY)["steps"], value["steps"])
            value["steps"][0]["duration_sec"] = 601
            p.write_text(json.dumps(value))
            # More than one-second mismatch refuses.
            value["steps"][0]["duration_sec"] = 602
            p.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                load_envelope(p, DAY)


class OfflineEntrypoint(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for folder in ("scripts","telegram","coach","vault","cache","dashboard"):
            (self.root/folder).mkdir()
        for name in ("common.py","build_data.py","history.py","safety.py","run_daily.py","daily_run.sh","import_activities.py","garmin_push.py"):
            shutil.copy(ROOT/"scripts"/name, self.root/"scripts"/name)
        shutil.copy(ROOT/"telegram"/"morning_message.py", self.root/"telegram"/"morning_message.py")
        # Explicitly fake network module and test its receipt through real notification entry.
        (self.root/"telegram"/"send_message.py").write_text(
            'from pathlib import Path\nimport os\ndef send_message(*args,**kwargs):\n p=Path(__file__).parent/"sent.count"\n p.write_text(str(int(p.read_text())+1) if p.exists() else "1")\n return [{"ok":True,"result":{"message_id":7,"chat":{"id":int(os.environ["TELEGRAM_CHAT_ID"])}}}]\n')
        for rel in ("coach/SKILL.md","coach/hard-rules.md","coach/workout-format.md","vault/athlete-profile.md"):
            (self.root/rel).write_text("Fictional prompt fixture only. No actual athlete data.")
        self.today = dt.datetime.now(dt.timezone.utc).date()
        self.config = {"athlete":{"name":"Fixture","sport":"running","timezone":"UTC","units":"metric"},
            "connectors":{"strava":{"enabled":True},"oura":{"enabled":False}},
            "safety":{"automations_enabled":False,"claude_data_consent":False,"telegram_enabled":False},
            "telegram":{"enabled":False}}
        self.save_config()
        start = self.today-dt.timedelta(days=55)
        activities = []
        # Complete weeks of baseline volume, one workout per calendar week.
        for i in range(1, 8):
            d = self.today-dt.timedelta(days=7*i)
            activities.append({"id":str(i),"date":str(d),"title":"Fixture","type":"easy","duration_min":50,"distance_km":10})
        export = self.root/"export.json"
        export.write_text(json.dumps({"coverage_confirmed":True,"coverage_start":str(start),"coverage_end":str(self.today),"activities":activities}))
        r = self.cmd(sys.executable, "scripts/import_activities.py", str(export))
        self.assertEqual(r.returncode, 0, r.stdout+r.stderr)
        self.draft = self.root/"draft.json"
        self.draft.write_text(json.dumps(session(self.today)))

    def tearDown(self):
        self.temp.cleanup()

    def save_config(self):
        (self.root/"config.json").write_text(json.dumps(self.config))

    def cmd(self, *args, env=None):
        child_env = {k:v for k,v in os.environ.items() if k not in ("TELEGRAM_BOT_TOKEN","TELEGRAM_CHAT_ID","CLAUDE_BIN","ANTHROPIC_API_KEY")}
        child_env.update(env or {})
        return subprocess.run(args,cwd=self.root,env=child_env,capture_output=True,text=True,timeout=30)

    def data(self):
        return json.loads((self.root/"dashboard/data.json").read_text())

    def test_review_from_project_no_live_model_no_effect(self):
        result = self.cmd("bash","scripts/daily_run.sh","--review","--draft",str(self.draft))
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIsNone(self.data()["readiness"]["score"])
        self.assertEqual(self.data()["today"]["title"], "Easy review draft")
        self.assertFalse(self.data()["today"]["pushed_to_watch"])
        self.assertFalse((self.root/"telegram/sent.count").exists())
        self.assertNotEqual(self.cmd(sys.executable,"scripts/garmin_push.py","--from-file",str(self.draft)).returncode,0)
        auto = self.cmd("bash","scripts/daily_run.sh")
        self.assertEqual(auto.returncode, 0)
        self.assertIn("disabled", auto.stdout)

    def test_stale_draft_deleted_after_failure(self):
        self.assertEqual(self.cmd("bash","scripts/daily_run.sh","--review","--draft",str(self.draft)).returncode,0)
        self.draft.write_text(json.dumps(session(self.today-dt.timedelta(days=1))))
        res = self.cmd("bash","scripts/daily_run.sh","--review","--draft",str(self.draft))
        self.assertNotEqual(res.returncode,0)
        self.assertIsNone(self.data()["today"]["title"])
        self.assertFalse((self.root/"cache/today-session.json").exists())

    def test_scheduled_fixture_dedup_and_failed_model_stops(self):
        self.config["connectors"]["oura"]["enabled"]=True
        self.config["safety"].update(automations_enabled=True,claude_data_consent=True,telegram_enabled=True)
        self.config["telegram"]["enabled"]=True
        self.save_config()
        date = str(self.today)
        (self.root/"scripts/oura_sync.py").write_text("from pathlib import Path\nimport json\nPath('cache/oura-"+date+".json').write_text(json.dumps("+repr({"sync_status":"ok","observation_date":date,"daily_readiness":{"data":[{"day":date,"score":84}]}})+"))\n")
        fake = self.root/"fake-claude"
        fake.write_text("#!/usr/bin/env python3\nimport sys\nassert '--tools' in sys.argv and '*' in sys.argv and '--no-session-persistence' in sys.argv\nassert 'Fictional prompt fixture' in sys.stdin.read()\nprint("+repr(json.dumps(session(self.today)))+")\n")
        fake.chmod(0o700)
        env={"CLAUDE_BIN":str(fake),"TELEGRAM_BOT_TOKEN":"fixture-only","TELEGRAM_CHAT_ID":"42"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(self.cmd,"bash","scripts/daily_run.sh",env=env) for _ in range(2)]
            for result in results:
                res=result.result()
                self.assertEqual(res.returncode,0,res.stdout+res.stderr)
        res=self.cmd("bash","scripts/daily_run.sh",env=env)
        self.assertEqual(res.returncode,0,res.stdout+res.stderr)
        self.assertEqual((self.root/"telegram/sent.count").read_text(),"1")
        fake.write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(1)\n")
        res=self.cmd("bash","scripts/daily_run.sh",env=env)
        self.assertNotEqual(res.returncode,0)
        self.assertIsNone(self.data()["today"]["title"])
        self.assertEqual((self.root/"telegram/sent.count").read_text(),"1")


if __name__ == "__main__":
    unittest.main()
