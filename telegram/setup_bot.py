#!/usr/bin/env python3
"""
setup_bot.py — guided first-run setup for the athlete's Telegram bot.

What this is for: the athlete is not a developer. This script walks them
through the entire Telegram side in one sitting — create the bot with
BotFather, paste the token, message the bot once, and this script captures
the chat_id automatically instead of asking them to read raw JSON. It ends
by sending a real test message so they know it worked, and stores the credentials in an owner-only .env file after confirmation.

This is meant to be run once, interactively:
    python setup_bot.py
    python setup_bot.py --help

The token is entered privately and is never printed. It is stored only in the local owner-only .env file.
"""

import argparse
import getpass
import os
import secrets
import stat
import tempfile
from pathlib import Path
import json
import sys
import time
import urllib.error
import urllib.request

TELEGRAM_API_BASE = "https://api.telegram.org"
POLL_INTERVAL_SECONDS = 2
POLL_TIMEOUT_SECONDS = 180  # give the athlete 3 minutes to send the first message


BOTFATHER_STEPS = """
Step 1 — create your bot with BotFather
----------------------------------------
1. Open Telegram (phone or desktop) and search for "BotFather" — it has a
   blue verified checkmark. This is Telegram's own official bot for
   creating other bots.
2. Send it: /newbot
3. It will ask for a NAME for your bot — this is just the display name,
   e.g. "My Coach". Anything is fine.
4. It will ask for a USERNAME — this one has rules: it must be unique
   across all of Telegram and must end in "bot", e.g. "my_personal_coach_bot".
   If it's taken, try again with something more specific.
5. BotFather replies with a message containing a line like:
       Use this token to access the HTTP API:
       <your BotFather token>
   That long string is your bot token. Copy the whole thing.

Keep this token secret — anyone who has it can send messages as your bot
and read anything sent to it. It is not committed to git; it goes in your
.env file, which is gitignored.
""".strip()


def _api_get(token: str, method: str, params: dict | None = None) -> dict:
    url = f"{TELEGRAM_API_BASE}/bot{token}/{method}"
    if params:
        import urllib.parse

        url += "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Telegram API error calling {method}: HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise RuntimeError("Could not reach Telegram") from None


def verify_token(token: str) -> dict:
    """Confirm the token is real by calling getMe. Returns the bot's own
    info (username etc.) on success, raises RuntimeError on failure."""
    result = _api_get(token, "getMe")
    if not result.get("ok"):
        raise RuntimeError(
            f"That token doesn't look valid — Telegram said: {result.get('description', 'unknown error')}. "
            "Double check you copied the whole token from BotFather, with no extra spaces."
        )
    return result["result"]


def wait_for_first_message(token: str, challenge: str, timeout_seconds: int = POLL_TIMEOUT_SECONDS) -> tuple[int, str]:
    """Poll getUpdates until the athlete sends the bot a message, then
    return (chat_id, first_name). This is what makes setup not require the
    athlete to read raw JSON — we do it for them."""
    deadline = time.time() + timeout_seconds
    last_update_id = None

    while time.time() < deadline:
        params = {"timeout": 0}
        if last_update_id is not None:
            params["offset"] = last_update_id + 1
        result = _api_get(token, "getUpdates", params)

        if not result.get("ok"):
            raise RuntimeError(f"getUpdates failed: {result.get('description', 'unknown error')}")

        updates = result.get("result", [])
        for update in updates:
            last_update_id = update["update_id"]
            message = update.get("message")
            if message and "chat" in message:
                chat = message["chat"]
                if chat.get("type") == "private" and message.get("text") == challenge:
                    return chat["id"], chat.get("first_name", "there")

        time.sleep(POLL_INTERVAL_SECONDS)
        remaining = int(deadline - time.time())
        print(f"  ...still waiting for your message ({remaining}s left)", file=sys.stderr)

    raise TimeoutError(
        f"No message received in {timeout_seconds}s. Make sure you actually sent a message "
        "to your bot in Telegram (search its username and hit Start / send anything), then run this again."
    )


def send_test_message(token: str, chat_id: int) -> None:
    import urllib.parse

    url = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": (
            "This is a test message from your Athlete OS setup. "
            "If you're reading this on your phone, Telegram is wired up correctly."
        ),
    }
    data = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError(f"Test message failed to send: {result.get('description', 'unknown error')}")


def run_interactive() -> int:
    print(BOTFATHER_STEPS)
    print()
    if not sys.stdin.isatty():
        print("Run this yourself in a private Terminal. Never paste a bot token into an AI chat.", file=sys.stderr)
        return 1
    token = getpass.getpass("Step 2 — paste your bot token here (hidden): ").strip()

    if not token or ":" not in token:
        print(
            "\nThat doesn't look like a bot token (should look like "
            "123456789:AA...). Run this script again once you have it from BotFather.",
            file=sys.stderr,
        )
        return 1

    print("\nChecking your token with Telegram...")
    try:
        bot_info = verify_token(token)
    except RuntimeError as e:
        print(f"\n{e}", file=sys.stderr)
        return 1
    print(f"Token is valid — your bot is @{bot_info.get('username')}.")

    challenge = "ATHLETE-" + secrets.token_hex(4)
    print(f"\nStep 3 — privately message @{bot_info.get('username')} exactly: {challenge}")
    try:
        chat_id, first_name = wait_for_first_message(token, challenge)
    except TimeoutError as e:
        print(f"\n{e}", file=sys.stderr)
        return 1

    print(f"\nGot it — hi {first_name}. Your chat_id is {chat_id}.")
    if input("Send the one test message to this private chat? [y/N] ").strip().casefold() != "y":
        print("Cancelled; no test message or credentials saved.")
        return 1
    print("Sending a test message to confirm end to end...")
    try:
        send_test_message(token, chat_id)
    except Exception:
        print("\nTest message not confirmed; no credentials saved.", file=sys.stderr)
        return 1

    env = Path(__file__).resolve().parent.parent / ".env"
    previous = ""
    if env.exists():
        info = env.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            print("Refusing non-private .env; use chmod 600 .env, then rerun setup.", file=sys.stderr)
            return 1
        previous = env.read_text(encoding="utf-8")
    kept = [line for line in previous.splitlines()
            if line.partition("=")[0].strip() not in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")]
    kept.extend([f"TELEGRAM_BOT_TOKEN={token}", f"TELEGRAM_CHAT_ID={chat_id}"])
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=env.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write("\n".join(kept) + "\n")
    os.replace(tmp, env)
    print("Private bot credentials saved locally without displaying the token. Check your phone for the test.")
    print("Set telegram.enabled and safety.telegram_enabled only if you want Telegram notices.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Guided, interactive setup for the athlete's own Telegram bot: walks through "
            "BotFather, verifies the token, auto-captures your chat_id, and sends a test message."
        )
    )
    parser.parse_args()  # no flags today; --help still works via argparse
    try:
        return run_interactive()
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
