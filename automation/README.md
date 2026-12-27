# Optional local scheduling

Default: all automations and external effects are disabled. Finish and verify a real-data review-only result first. Confirm stale-reading, model failure, and duplicate scenarios with synthetic tests. Follow the current [scheduling guide](../docs/scheduling.md) before choosing an unattended slot. Never skip permissions or grant broad system access to run this.

Templates in this folder are copied to a gitignored `automation/generated/` directory and adjusted to the exact approved kit path/timezone; do not edit the tracked originals. Verify the real path and expected run command with the learner. On macOS install only the chosen LaunchAgent, confirm it runs while the machine is available and logged in, and show the learner how to disable it. Linux users can choose a user systemd unit or cron job. No root privileges required for normal operation.

Ask Claude to show the proposed install and **off switch** first. A disabled safety flag means no automated effects. To stop a local job, disable safety flags in config and unload/disable the relevant job. Example macOS: `launchctl unload ~/Library/LaunchAgents/com.athleteos.daily.plist` (and weekly if installed); Linux `systemctl --user disable --now athlete-os-daily.timer` (or remove the explicit cron entries). Never remove unrelated jobs.

The remote Project-only path uses only supported cloud tasks and verified cloud sources; local jobs and files are separate.
