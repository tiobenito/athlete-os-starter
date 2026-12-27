#!/usr/bin/env python3
"""Optional draft-ready notice only. No health data or prescription sent."""
import argparse
import json
import os
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT_ROOT / "scripts"))
from common import Config, CACHE_DIR, athlete_today
from build_data import build
from safety import delivery_gate, load_dated_session

NOTICE = "Your Athlete OS draft is ready locally. Review it in your private Claude Project or dashboard before deciding what to train. No workout was sent to your watch."


def prepare_receipt(receipt: Path) -> bool:
    """Claim once, before sending. Unknown network outcome means no auto retry."""
    try:
        fd = os.open(receipt, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        json.dump({"status": "attempted_or_unknown"}, f)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print(NOTICE)
        return 0
    try:
        config = Config.load()
        if not all(x is True for x in [config.get("safety", "automations_enabled"),
                                       config.get("safety", "telegram_enabled"),
                                       config.get("telegram", "enabled")]):
            print("Telegram scheduled notifications not opted in.")
            return 1
        day = athlete_today(config.timezone)
        path = CACHE_DIR / "today-session.json"
        s = load_dated_session(path, day)
        data = build(config, path, day)
        if delivery_gate(s, data, config):
            print("Draft does not pass notification gates; no send.")
            return 1
        receipt = CACHE_DIR / f"telegram-notice-{day.isoformat()}.json"
        if not str(os.environ.get("TELEGRAM_CHAT_ID", "")).isdigit() or not os.environ.get("TELEGRAM_BOT_TOKEN"):
            print("Private Telegram destination is not configured.")
            return 1
        if not prepare_receipt(receipt):
            print("Today's Telegram notification was already attempted; no duplicate.")
            return 0
        from send_message import send_message
        result = send_message(NOTICE, parse_mode=None)
        if len(result) != 1 or result[0].get("ok") is not True:
            raise ValueError("Telegram acknowledgement missing")
        message = result[0].get("result") or {}
        if not message.get("message_id") or str((message.get("chat") or {}).get("id")) != os.environ.get("TELEGRAM_CHAT_ID"):
            raise ValueError("Telegram response did not verify destination")
        # Keep the attempt marker even if this write fails.
        receipt.write_text(json.dumps({"status": "confirmed", "message_id": message["message_id"]}), encoding="utf-8")
        print("Draft-ready message confirmed.")
        return 0
    except Exception:
        print("No confirmed notification; no automatic retry of an attempted message.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
