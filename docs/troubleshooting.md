# Troubleshooting

| Symptom | Safe next step |
|---|---|
| Project can't see the repo or folder | Distinguish selected cloud knowledge from a connected folder. Sync/select only starter files or open the exact folder in Code. Don't authorize the whole home directory. |
| GitHub sync stale | Refresh selected project knowledge; check local clone's Git status separately. No private data in source. |
| Garmin key not available/expired | Use the official Personal API key flow, or a manual/other supported read-only source. Don't use unofficial login. |
| Oura PAT doesn't work | Oura retired PATs; use the explicit OAuth authorization guide. |
| Whoop/Oura callback mismatch/auth expired | Confirm registered loopback URI and use explicit local authorization. Real new-account callback acceptance is unverified; if rejected, select another supported source or manual review. Don't silently reauthorize or request broader scopes. |
| Strava reads in chat but dashboard empty | Check whether the explicit normalized local import ran and covers the date range. Do not assume chat access feeds local storage. |
| Score is old, absent or conflicting | Use provider observation date; don't show today's GO from yesterday. Keep unavailable and review-only. |
| Dashboard zeros, miles or workload wrong | Compare known dated activities, units, coverage and deduplicated counts to source; no data is not zero. |
| Local dashboard won't open | Serve only on loopback; don't deploy private data as a fix. See [dashboard guide](../dashboard/README.md). |
| Scheduled run failed or ended late | Disable outbound effects, inspect local logs without exposing secrets, confirm current dated output, permissions and machine availability. Do not skip permissions. |
| Telegram message didn't arrive | Leave off while testing; confirm approved private chat, current valid session and opt-in. No retry that risks duplicates. |
| Garmin workout absent | Automatic push is not supported in this kit. Review the proposed session and enter it manually if appropriate. |

When something breaks, don't give an unsafe workout to compensate. Explain the evidence gap and keep the smallest working version.
