# Strava — one simple history source

The official [Strava MCP](https://support.strava.com/en-us/articles/15401531-how-do-i-connect-strava-to-an-ai-assistant) is for subscribers' own read-only activity history. See [Strava API policy](https://www.strava.com/legal/api_policy). It does not provide a recovery/readiness feed. Personal use only; do not create a shared server or pass someone else's data through your account.

- In Claude, use the official connector in Settings/Connectors if available, or authorize the official endpoint with Code's MCP setup if using Code. Confirm the connection in the exact session that will use it; don't assume Project authorization transfers to a headless CLI.
- Request your last three dated activities, compare them with the Strava app, and label incomplete history. No purchase is needed for the synthetic exercise; if you don't subscribe, use a manual summary instead.
- Local dashboards cannot assume a chat MCP query writes a cache. Only import the activity history through the kit's explicit normalized file/import route, after the learner approves local storage. Use real IDs, dates, distance/duration and actual known intensity; never infer a hard or easy session only from a missing field. Preserve coverage dates and avoid double-counts. If no import succeeded, show unavailable.
- Do not represent Strava activity data as wearable recovery; no new training plan is automatically sent anywhere.

## Local import format

The local tool is `python3 scripts/import_activities.py path/to/export.json`. The input must be a private file, not committed. Verify every page and coverage interval against your actual source before declaring `coverage_confirmed: true`; end must be today's athlete-local date. If coverage cannot be confirmed, do not invent it. Example (fiction only):

```json
{"coverage_start":"2026-11-30","coverage_end":"2026-12-27","coverage_confirmed":true,"activities":[{"id":"fictional-record-1","date":"2026-12-26","duration_min":30,"distance_km":5,"title":"Fictional run","type":"unknown"}]}
```

Choose a single verified history source (`history.primary` can be `strava` or `garmin`); never blend synchronized duplicates. The engine does not treat unknown intensity as easy.
