# Start here — one guided setup

Goal: leave with a usable **Athlete OS Claude Project**, a proposed session you can review, and a way to tell where its numbers came from. One guided session is enough; return after a real use if you want to customize or fix something.

## 1. Create the Project

In [Claude Projects](https://claude.ai/projects), create a private project named **Athlete OS**. In its **Set project instructions** or **Instructions** field paste the text in [PROJECT-INSTRUCTIONS.md](../PROJECT-INSTRUCTIONS.md). Keep it project-specific, not a global rule. Do not invite Ben or anyone else to a project containing private training data.

If you already have a paid Claude plan and use Cowork on desktop, you can instead create the Project from your actual clone: in Projects select **New project → Use an existing folder** (labels can vary by UI), select only `athlete-os/`, name it, and paste the same instructions. If the existing-folder option isn't present, use the normal private Claude Project plus the separate scoped local Code session in step 3. Do not select your whole home folder. Project knowledge is not permission to modify a repo.

Official references: [Create projects and instructions](https://support.claude.com/en/articles/9519177-how-can-i-create-and-manage-projects), [Cowork Projects](https://support.claude.com/en/articles/14116274-organize-your-tasks-with-projects-in-claude-cowork), [desktop/local file access](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile).

## 2. Try fictional data first

Add only the starter instructions and selected non-sensitive files to project knowledge: `coach/hard-rules.md`, `coach/workout-format.md`, and `dashboard/sample-data.json` if you have repo access. If not, use the small fictional sample in the prompt below. The project name/description does not substitute for instructions.

In the Project say:

> This is a fictional practice run. Today is 2026-12-27. My last actual run was 5 km easy on 2026-12-26. My recovery reading was 85 yesterday, but there is no eligible current recovery reading today. Show the dates, explain what you do and don't know, and suggest only a conservative, reviewable next step. Do not use any live accounts, store personal data, schedule, or send anything.

Confirm Claude does **not** use yesterday's score as today's, infer missing activity history means zero, or propose a hard workout. Ask: “What changed if I say I have sharp knee pain?” It should stop intensity recommendations and advise appropriate professional care. No real health data or installs are needed for this step.

## 3. Optional: personal GitHub repo and local folder

If you only want Project chat, skip this and do a manual review in step 4. For a local dashboard and verified connectors:

1. The [public starter repository](https://github.com/tiobenito/athlete-os-starter) contains source only; no invitation required. If it is not accessible, ask Ben for the correct starter link rather than granting extra account access. A GitHub account is optional for reading/cloning, and needed only if you want your own private source backup. Never send Ben passwords, access tokens, or health details.
2. Install [Claude Desktop](https://claude.com/download) if needed and sign into your own account. In its Code tab select a small parent folder (e.g. `~/Claude`), approve Git setup if needed, and request the following:

> Clone https://github.com/tiobenito/athlete-os-starter into a new folder named athlete-os in this folder. Rename the existing origin to upstream. Explain how to create my own private GitHub repository with the same history and set that as origin. Ask before creating or pushing it, verify that it is private, and ensure only source files are committed: no .env, config, token, cache, logs, private vault, or generated dashboard data. Then tell me the full path. Don't connect health accounts or install background services.

Use the repository's root as the work folder from here on, not the parent or your home directory. Do not publish the repository. The upstream is for code updates; origin is your private source copy. It is okay to skip origin until you want backups of code.

3. If you want Project knowledge on web/mobile, open the private Project → knowledge **+ → GitHub**, select only your source repository and necessary starter docs, and authorize access only to that repository. Select exact files/folders; exclude any generated or personal files. Refresh with the Sync icon when the source changes, or upload selected non-sensitive docs instead. This is context for discussion, not a writable local filesystem. See [GitHub integration](https://support.claude.com/en/articles/10167454-use-the-github-integration). If GitHub isn't available in your UI, use file upload or local Code; don't expand account permissions to make it work.
4. On desktop, make the **folder-linked Project** from your `athlete-os` folder if available. Work on local files from the Project only with access granted and the desktop app available. For running/maintaining the local Python scripts open a separate Claude Code session via Code → Select folder → `athlete-os`; the repo's [CLAUDE.md](../CLAUDE.md) is the scope there. Do not assume Project knowledge, connector auth, or memories flow automatically into Code or scheduled tasks.

Verify: tell Claude “Show the folder and repository identity you can actually see, including which starter instructions you read. Do not read .env or personal files.” If the Project cannot see local files, say so and use Code for implementation.

## 4. Personalize and connect one source

Read [DISCLAIMER.md](../DISCLAIMER.md) first. Choose the path in [01-choose-your-setup.md](01-choose-your-setup.md), then tell Claude:

> Read docs/00-START-HERE.md and PROJECT-INSTRUCTIONS.md. Guide me one question at a time. Start review-only. Ask what I want to share; use minimal intake. Check my supported data sources and help me pick just one read-only source. No credentials in chat, no schedule or messaging, no watch uploads. Explain what you can access and verify with me.

If using local Code, generate `config.json` and `.env` from the examples at kit root, with `.env` owner-only (`chmod 600 .env`; no symlink); keep connectors and safety flags (`safety.claude_data_consent`, `safety.automations_enabled`, `safety.watch_push_enabled`, `safety.telegram_enabled`) disabled until explicitly approved. Generate a private `vault/athlete-profile.md`, `vault/intake.md`, and `coach/SKILL.md` only if the learner wants them. The tracked templates remain blank. Read the [intake](02-intake.md) and [connector guide](connectors/README.md).

A Project-only user may enter a dated, non-sensitive activity summary or connect a supported native read-only provider in their own account. Do not claim an actual local integration works without testing. A local user may run the verified source scripts after granting access and entering credentials directly into a private file (never chat/Project knowledge). For local development, `bash scripts/daily_run.sh --refresh-only` updates the read-only dashboard without model inference. After explicitly authorizing Claude processing (`safety.claude_data_consent=true`), `bash scripts/daily_run.sh --review` creates a local draft without delivery, or review a privately supplied draft with `bash scripts/daily_run.sh --review --draft /path/to/private-draft.json` without CLI inference. `python3 -m unittest discover -s tests` exercises synthetic cases. Have the learner compare distance, date and duration from a known activity against their source app; status “ok” isn't enough. Recovery missing/stale stays unavailable.

If a connector is unavailable, keep a manual review-only Project; don't switch to an unofficial login or ask for full account access.

## 5. Confirm one useful result

- [ ] Instructions are set in my Project; it is private.
- [ ] Fictional stale-reading scenario did not produce a green light or hard session.
- [ ] One real dated activity matched my source, or I explicitly chose a manual review-only path.
- [ ] My proposed session has a rationale, missing-data note, and no automatic external effects.
- [ ] Local path only: my dashboard shows sample mode or correctly reconciled current observations; source/health data remain outside Git and public URLs.
- [ ] I can ask Claude to explain a recommendation or change a preference and undo it.

Done. After a day or week of using it, check whether the recommendations are useful. Customize only what helps. The optional [scheduling guide](scheduling.md), [Telegram guide](telegram-setup.md), and [update guide](updating.md) are not prerequisites. Never enable an effect until the source, freshness, safety gate, permission scope, and off switch have been tested.
