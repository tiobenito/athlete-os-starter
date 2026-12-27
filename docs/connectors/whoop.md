# Whoop — OAuth (local)

Use the [official developer platform](https://developer.whoop.com/docs/developing/getting-started/), your own registered OAuth app, and your own data. Confirm the provider's current eligibility and terms; no shared relay or pooled access.

1. Create your own app in the developer dashboard with matching loopback redirect `http://localhost:8766/whoop/callback`. Request only `read:recovery read:sleep offline`; review the consent screen. Recovery must correspond to the end of a recorded non-nap sleep.
2. Enter `WHOOP_CLIENT_ID` and `WHOOP_CLIENT_SECRET` directly into local gitignored `.env`, not in chat; set matching env-reference fields and `connectors.whoop.enabled` in your private config if you choose to connect.
3. Run `python3 scripts/whoop_sync.py --authorize` locally and authorize once. If approval fails, stop; do not broaden access or bypass authentication.
4. Run `python3 scripts/whoop_sync.py --days 7`. Compare dated observations with the Whoop app. A fresh download of yesterday's recovery is not today's recovery. Normal pulls never open a browser; reauthorize explicitly if needed.

Loopback callback registration acceptance has not been tested with a newly registered real account. If the provider refuses it, stop and use a different source or manual review; no shared relay. A phone-only Project does not run these local scripts. Use a confirmed connector or manual data, never a fabricated reading.
