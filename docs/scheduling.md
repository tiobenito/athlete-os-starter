# Scheduling — optional only

You do not need a schedule to finish setup. Review one real result manually first and verify the stale-data and failure scenarios. Automatic external effects default off; do not install jobs or override approval prompts without explicit consent.

## Local engine

A local CLI/OS job runs in its own context. Open the exact clone in Code to verify `CLAUDE.md`, the coach instructions, current local connector auth, the configured time zone, and the scoped permissions. Running it manually is not proof it can run unattended. Any unverified dependency or unsupported current recovery requires a conservative review-only result or no output.

On macOS, [automation/README.md](../automation/README.md) describes launch agents and stopping them; Linux uses user-level cron/systemd. Work from generated copies, never edit the tracked templates. Local jobs require the machine available, a logged-in user where applicable, working permissions/credentials and a correctly configured schedule. A sleeping Mac can run late when it wakes; if the day changed the freshness gate must refuse stale output. Do not enable unrestricted permissions, full disk access or automatic login simply to make a job work.

After explicit opt-in, check the actual timestamp and log from a scheduled slot (not a manual run), and verify stale recovery, missing/failed Claude output, duplicate runs, and a blocked outbound effect. Show the user how to disable the configuration opt-in and unload/disable the installed job. A missing or invalid result must not trigger a message or watch upload. Watch upload is unsupported.

## Project-only

An optional remote Cowork scheduled review may use only the instructions, cloud files and connectors actually available to that task; it cannot assume access to a local folder. Local-folder tasks require the desktop computer/app available, and may not be available on every plan or UI. Review and explicitly schedule only after a user-approved test of the same source. Choose approval mode carefully and do not bypass permissions. Check the Scheduled run history and stop or pause the schedule there. No promise of Telegram, device writes, or local dashboard changes in the remote path.

See current [Claude scheduled task documentation](https://support.claude.com/en/articles/13854387-schedule-recurring-tasks-in-claude-cowork).

## Concrete local verification

`bash scripts/daily_run.sh --refresh-only` is the no-Claude local refresh. `bash scripts/daily_run.sh --review` is the local review-only pipeline (read-only connector pulls + draft; no delivery) and requires explicit `safety.claude_data_consent=true` for model inference. Alternatively `bash scripts/daily_run.sh --review --draft /path/to/private-draft.json` validates a private draft without CLI inference. Automated weekly reviews are intentionally deferred; ask the Project for a manual weekly review. Run `python3 -m unittest discover -s tests` on synthetic fixtures before enabling anything. Leave `safety.automations_enabled`, `safety.watch_push_enabled` and `safety.telegram_enabled` false in local config. A scheduled invocation without opt-in does not send. To choose the optional draft-ready Telegram notice later, the user must explicitly opt into both `safety.telegram_enabled` and `telegram.enabled`, after demonstrating trusted current dated recovery and complete prior history. No hard session, raw health details or stale/repeated messages go out. The default is to retain review-only mode.
