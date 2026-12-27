# Choose one source

Start with one read-only source and verify its observations before adding anything else. The first sample needs none. The coach cannot infer missing activity/recovery data from a silent or failed connector. Use actual provider observation dates, not download dates.

| Source | Verified access path | Important boundary |
|---|---|---|
| [Strava](strava.md) | Official read-only MCP for a subscriber; authorize in your own Claude account | Activity history only; local import is distinct from chat access |
| [Garmin](garmin.md) | Official Connect Personal API on your local machine | Read-only. No proprietary readiness-score/auto workout upload promise |
| [Oura](oura.md) | Official local OAuth integration | PATs retired; no promise of native phone access |
| [Whoop](whoop.md) | Own local OAuth app | Requires explicit consent; no promise of native phone access |
| [Apple Health](apple-health.md) | Optional local export | Best effort; never use as primary readiness source |
| Manual | Athlete supplies a dated summary | No account needed; no claims of continuous recovery/history coverage |

If supported, confirm dates, distance and duration against the original app. If a field isn't actually provided, show it as unavailable. Missing recovery stays unavailable even if yesterday's score is high. API policy/eligibility may change; consult the linked official docs. Do not bypass security or turn on integrations as part of a sample. Keep credentials and raw provider data in local private storage, never in source or Project knowledge.
