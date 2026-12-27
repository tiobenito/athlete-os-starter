# Oura — OAuth (local)

Oura's personal access tokens were retired in December 2025. Use the official [API v2](https://cloud.ouraring.com/v2/docs) and [OAuth guide](https://cloud.ouraring.com/docs/authentication) with the athlete's own application and explicit user consent. The app's current eligibility/subscription terms apply.

1. Register your own OAuth app with Oura and set its callback to `http://localhost:8767/oura/callback` exactly (or the explicitly configured matching URI).
2. Enter `OURA_CLIENT_ID` and `OURA_CLIENT_SECRET` directly in local gitignored `.env`. Never paste them into chat. Configure `connectors.oura.client_id_env` and `client_secret_env` to those variable names, and enable Oura only once you choose to.
3. Run `python3 scripts/oura_sync.py --authorize` locally. Open the printed consent URL in your own browser; review the daily-read scope (PKCE OAuth) and sign in; the callback is local and the token is stored privately. Ordinary scheduled pulls do not start a login flow.
4. Run `python3 scripts/oura_sync.py --days 7`. Check actual observation date and values against the app. If authentication or current observations are missing, disable the source until reauthorized; never guess today's score.

The loopback callback flow follows OAuth documentation but acceptance by your specific newly registered account is not live-tested. If the provider refuses the redirect or registration, stop and use another supported source or manual review; do not use a shared relay. No promise of direct native Project-only Oura access. Use a manual dated summary for a phone-only setup unless the provider connection is independently verified.
