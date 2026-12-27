# Optional Telegram notices

This is an optional local feature, not the learner's main interface. The private Claude Project is where the learner chats with the coach. Telegram can emit a draft-ready notice only after confirmed opt-in, valid current recovery and history, a safe local draft, and duplicate checks. No raw recovery or unsafe/stale plan should be sent.

See [Telegram setup](../docs/telegram-setup.md). Keep all tokens outside chat and GitHub, authorize exact private chat, preview with `--dry-run` first, and only send a real test with permission. `bot.py` handles fixed status commands; free text redirects the user to their Project. Do not expose broad local permissions through bot messages. Stop the bot and disable safety/Telegram flags to switch it off.
