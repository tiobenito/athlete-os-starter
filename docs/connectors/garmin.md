# Garmin Connect Personal API

Use Garmin's official, self-service [Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-api/) for personal, non-commercial use. See [FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/) and [SDK](https://github.com/garmin/connect-personal-api-python). It provides selected sleep, HRV, daily-summary and activity fields; exact supported fields vary. The official integration does not supply Garmin training-readiness scores or workout upload. An eligible current recovery reading is not guaranteed. **No automatic workout upload to a Garmin watch is implemented**; avoid unofficial login libraries and account-security bypasses.

## Local path only

1. Sign into Garmin Connect Web, open Settings → Personal API Key and create your own key after reviewing the terms. If the option is absent, stop; use another supported source or manual review.
2. Enter the generated key yourself into the gitignored local `.env`: `GARMIN_PERSONAL_API_KEY=...`. Never paste it into chat, project knowledge, or commit it. Use owner-only `.env` (`chmod 600 .env`, never a symlink), and avoid logging credentials.
3. In the local `config.json`, only after consent set `connectors.garmin.enabled` true and `api_key_env` to `GARMIN_PERSONAL_API_KEY` (see example).
4. From the kit root, use the local Code session to run `python3 scripts/garmin_sync.py --days 7`. Confirm the actual source dates and activity totals in Garmin Connect. The Personal API key expires; the athlete can revoke/replace it in Garmin Web. Do not treat a successful connection as evidence that a readiness metric or a complete training-history baseline exists.

Personal API use does not grant authorization to operate a shared service over other people's data. No commercial use is promised.
