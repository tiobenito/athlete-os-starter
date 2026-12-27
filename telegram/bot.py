#!/usr/bin/env python3
"""Optional private Telegram status bot; the Claude Project is the only coach."""
import os
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT_ROOT / "scripts"))
from common import Config, CACHE_DIR, athlete_today
from safety import load_dated_session


def main() -> int:
    config = Config.load()
    if config.get("telegram", "enabled") is not True or config.get("safety", "telegram_enabled") is not True:
        print("Telegram is disabled unless explicitly opted in.")
        return 1
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id.isdigit():
        print("Private bot credentials missing.")
        return 1
    from telegram.ext import Application, MessageHandler, filters

    async def reply(update, context):
        chat = update.effective_chat
        if not chat or chat.type != "private" or str(chat.id) != chat_id:
            return
        text = (update.effective_message.text or "").strip()
        if text.split(" ", 1)[0] in ("/today", "/status"):
            try:
                latest = athlete_today(config.timezone)
                load_dated_session(CACHE_DIR / "today-session.json", latest)
                answer = "A current draft is available in your local dashboard. Review it in your Claude Project."
            except (OSError, ValueError):
                answer = "No current validated draft. Open your Claude Project or refresh the local dashboard."
        else:
            answer = "For coaching, plan changes, and training history, open your private Claude Project. /today and /status only report draft availability here."
        await update.effective_message.reply_text(answer)

    app = Application.builder().token(token).build()
    app.add_handler(MessageHandler(filters.TEXT, reply))
    app.run_polling(drop_pending_updates=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
