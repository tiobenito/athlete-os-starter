# Local engine

This is the desktop/local implementation of Athlete OS, not a requirement for a Project-only learner.

- `garmin_sync.py`: athlete's official read-only Personal API.
- `oura_sync.py`, `whoop_sync.py`: explicit local OAuth via `--authorize`, then read-only pulls. No login flow during a scheduled job.
- `import_activities.py`: explicitly normalized, complete-coverage local Strava activity import; see [Strava guide](../docs/connectors/strava.md).
- `build_data.py`: dated observations and calculations from actual verified sources, never invents recovery or activity coverage.
- `daily_run.sh --refresh-only`: read-only local dashboard refresh without Claude inference.
- `daily_run.sh --review`: local review-only pipeline with explicit `safety.claude_data_consent=true` (no notification/watch upload); `--review --draft /path/to/private-draft.json` validates an athlete-provided private draft without CLI inference. Weekly reviews are manual in the Project.
- `daily_run.sh`: scheduled path is gated by safety opt-in, validated fresh output, verified current observations and coverage; no unrestricted permissions. A failure must not reuse yesterday's draft.
- `garmin_push.py --from-file cache/today-session.json --dry-run`: optional local export only, not a device upload.
- `check_setup.py`: checks real enabled sources, with missing/current/authorization state separate; a successful connection alone does not prove recommendation readiness.
- `python3 -m unittest discover -s tests`: synthetic regression checks; tests must not contact real accounts or send data.

Keep cache/logs/config/tokens/private athlete inputs and dashboard data outside Git. Follow [PROJECT-INSTRUCTIONS.md](../PROJECT-INSTRUCTIONS.md), [start guide](../docs/00-START-HERE.md) and [scheduling](../docs/scheduling.md). Do not tell learners to install or start anything unless they explicitly choose the local engine.
