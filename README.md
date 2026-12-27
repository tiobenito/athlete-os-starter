# Athlete OS

Your own AI training assistant, organized in a Claude Project. Start with a small sample and one read-only training source. Build a proposed session, check its evidence, and keep a private training log. You drive; automation is optional.

## Start here

1. [Open the course hub](https://courses.benbattles.co/athlete-os/index.html).
2. Create a private **Athlete OS** project in Claude; copy the [project instructions](PROJECT-INSTRUCTIONS.md). The [setup guide](docs/00-START-HERE.md) explains the folder and GitHub connection.
3. Work through the short sample task before connecting accounts. For the local engine, use your own clone in a folder you authorize, then open that folder in Claude Code.
4. Select [one supported data source](docs/connectors/README.md), verify its dated observations against your own app, and review one proposed session yourself.

You do not need to run code by hand. You do need to approve account access, file sharing, and any installations. No unattended training advice, watch upload, or notifications are enabled by default. The current Garmin connector uses the official read-only Personal API; watch push is not supported.

## Two paths

- **Project-only:** Claude chat/Cowork with project instructions, selected non-sensitive knowledge, manual input or a consented supported native connector. Review a plan in chat; no promised local dashboard, vault or device automation.
- **Project + local engine:** Desktop folder-linked Cowork Project where available; Claude Code opened separately on the same authorized clone for scripts, local dashboard, consented read-only integrations and optional tested scheduling. [Choose your setup](docs/01-choose-your-setup.md).

Both are personal, non-commercial use. Your subscriptions and wearable accounts are yours; a paid Claude plan is needed for Cowork and may be needed to run Code regularly. Paid Strava is required for the official Strava MCP connector. Other services may have their own subscriptions, eligibility, quotas, and costs; check before paying. The sample needs no wearable account.

## Privacy and safety

Source code can be backed up in your own private GitHub repository; secrets, logs, cache, dashboard data, and personal records stay out of Git. The file location is local; Claude still processes selected data remotely, as do authorized providers. Decide what to share. No hosted personal dashboard without verified authentication; use the local loopback viewer. Read [DISCLAIMER.md](DISCLAIMER.md) before following any advice. This is a training aid, not professional medical advice.

## What lives where

| Files | Purpose |
|---|---|
| [PROJECT-INSTRUCTIONS.md](PROJECT-INSTRUCTIONS.md), [CLAUDE.md](CLAUDE.md) | Project behavior and Code session entry |
| [docs/](docs/) | Setup, source choices, and optional how-to guides |
| [coach/](coach/) | Coach instructions, hard rules and session format |
| [dashboard/](dashboard/) | Sample and local visual output |
| [scripts/](scripts/) | Source reads, calculations and validation |
| [automation/](automation/), [telegram/](telegram/) | Optional local features after verification |
| `.env`, `config.json`, `vault/`, `cache/`, `logs/` | Private generated files; not committed |

For an existing clone, [update deliberately](docs/updating.md); review the changelog and treat a migration as separate consent for any runtime setting or data change.
