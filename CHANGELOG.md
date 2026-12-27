# Changelog

All notable changes to Athlete OS are recorded here, newest first. See `migrations/README.md` for how to move an existing clone between versions.

## 0.3.0, 2026-12-27

- Simplify the course into one Project-first guided setup and optional later follow-up.
- Add portable Project instructions and thin Code folder instructions; distinguish local files from model inference and cloud repository knowledge.
- Use official personal read-only Garmin access and Oura/Whoop OAuth (explicit authorization); keep unverified sources and all outbound effects off by default.
- Review-only local pipeline, current provider observation/freshness checks, verified activity import/coverage, and fail-closed validation. No watch upload; optional dry-run structured export only.
- Local private dashboard; no promise that a private source repo protects a hosted URL. Tests use fictional inputs.
- Read the [migration](migrations/0.2.0-to-0.3.0.md) before changing an existing install.

## 0.2.0, 2026-08-09

Setup and safety fixes found in a full audit of the kit before the first outside clone. No new features, just things that were broken or unsafe.

- Your Whoop token file is now gitignored. Before this, a plain `git add .` could commit a live OAuth token.
- The log file is no longer tracked in git. Logs are generated at runtime and stay local, same as before, they just do not accumulate in your git history anymore.
- The connector cache folder is now gitignored, so raw health data (sleep, HRV, heart rate) can no longer end up committed by accident.
- Fixed a contradiction in the setup docs: `config.json` and `.env` live in the kit root, not inside `setup/`. The example files and the setup walkthrough now agree with what the scripts actually read.
- Fixed the scheduled job checker so it recognizes the actual plist file names the kit ships (`com.athleteos.daily.plist` and `com.athleteos.weekly.plist`). Before this fix it could never report the schedule as installed.
- Setup now creates an empty `vault/insights.md` for you. Before this, the coach's first planning cycle could fail looking for a file setup never created.
- Fixed a setup doc that pointed at a dashboard file that does not exist. It now correctly points you at your chosen theme under `dashboard/themes/`.
- Fixed a scheduling doc that printed an unfinished placeholder path instead of a real command you could copy and run.
- The intake questionnaire is now copied into your private vault and filled in there. The tracked copy in the repo stays blank, so injury and medical history never lands in git history.
- Clarified the coach's own instructions so the athlete profile is unambiguously copied into the vault and filled in there, never edited in place in the shipped template.

### Versioning

- Added a `VERSION` file and this changelog.
- Added a `migrations/` folder with notes for moving between versions, starting with 0.1.0 to 0.2.0.
- Added a `schema_version` field to the `data.json` contract (schema, generator, and sample data all updated together).
