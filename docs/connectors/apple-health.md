# Apple Health — optional local source

Apple Health can carry workouts and some wellness data. Its export can have gaps and delays, so it is never a primary readiness source.

The optional Health Auto Export app's REST target requires the applicable paid feature; confirm current pricing, privacy and supported configuration before purchase. The kit has a local receiver, not a phone-only cloud endpoint. The receiver is loopback-only. A separate iPhone cannot connect directly to your Mac's loopback address. Do not open a LAN/public listener or bypass that boundary; direct phone export is deferred. Prefer a local manual import (`python3 scripts/health_endpoint.py --import-file /path/to/export.json`, after explicit consent) or selected manual summary. This path provides receipt metadata only, never coaching-ready recovery; leave the optional source disabled unless useful.

Claude may have native health integrations on some devices or accounts. Verify availability and permission on your own account and actual data dates; this does not establish a local dashboard feed or scheduled access. Project-only learners should use manual summaries if no verified connector is available.

No credentials, raw health export, symptoms or generated files belong in GitHub, project knowledge, or public hosting.
