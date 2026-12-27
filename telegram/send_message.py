#!/usr/bin/env python3
"""
send_message.py — send a Telegram message from the athlete's own bot.

What this is for: every other script in this kit (the morning message, the
weekly review, anything daily_run.sh triggers) sends its output to the
athlete's phone through this one function. It exists so retries, message
splitting, and rate-limit handling only have to be written once.

Reads two things from the environment (normally loaded from .env by the
caller, or by this script itself when run standalone):
  TELEGRAM_BOT_TOKEN   — from @BotFather, see docs/telegram-setup.md
  TELEGRAM_CHAT_ID     — the athlete's own chat id, captured by setup_bot.py

Internal transport only: called by the validated draft-ready notice path.
For first-time verification run the interactive private-terminal setup_bot.py.

This script never prints the bot token, and never logs it. If you see the
token in your terminal output, that's a bug — file it.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TELEGRAM_API_BASE = "https://api.telegram.org"
MAX_MESSAGE_LEN = 4096
# Telegram allows ~30 msg/sec overall and ~1 msg/sec to a single chat.
# We only ever send to one chat, so this is the number that matters here.
MIN_SECONDS_BETWEEN_MESSAGES = 1.05


def _load_dotenv_if_present() -> None:
    """Best-effort .env loader so this script also works run standalone,
    not just imported from something that already loaded the environment.
    Does nothing if python-dotenv is installed and already ran, or if
    there's no .env file to find."""
    try:
        from dotenv import load_dotenv  # type: ignore

        # Walk up from this file looking for a .env, same as the rest of
        # the kit's scripts (kit root is the parent of telegram/).
        here = Path(__file__).resolve().parent
        for candidate in (here, here.parent):
            env_path = candidate / ".env"
            if env_path.exists():
                load_dotenv(env_path)
                return
    except ImportError:
        pass


def _get_credentials() -> tuple[str, str]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN and/or TELEGRAM_CHAT_ID are not set. "
            "Run telegram/setup_bot.py first, or check your .env file. "
            "See docs/telegram-setup.md."
        )
    return token, chat_id


def _split_message(text: str, limit: int = MAX_MESSAGE_LEN) -> list[str]:
    """Split text into chunks that fit Telegram's 4096-character limit,
    breaking on line boundaries where possible so a chunk never cuts a
    sentence in half if it doesn't have to."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        # Prefer to break at the last newline inside the limit.
        cut = remaining.rfind("\n", 0, limit)
        if cut <= 0:
            # No good newline — hard-cut at the limit.
            cut = limit
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


def _post(token: str, chat_id: str, text: str, parse_mode: str | None) -> dict:
    url = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    data = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post_with_retry(token: str, chat_id: str, text: str, parse_mode: str | None, max_retries: int = 3) -> dict:
    attempt = 0
    while True:
        try:
            return _post(token, chat_id, text, parse_mode)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if e.code == 429:
                try:
                    retry_after = json.loads(body).get("parameters", {}).get("retry_after", 5)
                except (json.JSONDecodeError, AttributeError):
                    retry_after = 5
                attempt += 1
                if attempt > max_retries:
                    raise RuntimeError(
                        f"Telegram kept rate-limiting us (429) after {max_retries} retries. "
                        "No automatic retry beyond the configured limit."
                    ) from None
                time.sleep(retry_after)
                continue
            # Not a rate limit — a bad token, bad chat_id, bot blocked, etc.
            # Never include the token in the raised error.
            raise RuntimeError(
                f"Telegram API returned HTTP {e.code} for sendMessage. "
                f"This usually means the bot token or chat_id is wrong, or the "
                "athlete blocked the bot."
            ) from None
        except urllib.error.URLError as e:
            raise RuntimeError("Could not reach Telegram (network issue).") from None


def send_message(
    text: str,
    parse_mode: str | None = "Markdown",
    token: str | None = None,
    chat_id: str | None = None,
) -> list[dict]:
    """Send `text` to the athlete's Telegram chat. Splits automatically if
    it's over Telegram's 4096-char limit, honors the ~1 msg/sec per-chat
    rate limit between chunks, and retries once on a 429 using the
    `retry_after` Telegram tells us to wait.

    Returns the list of Telegram API responses, one per chunk sent.
    Raises RuntimeError with a plain-language message on failure — never
    lets a raw stack trace with the token in it reach the caller.
    """
    if not text or not text.strip():
        raise ValueError("send_message: text is empty, nothing to send")

    if token is None or chat_id is None:
        _load_dotenv_if_present()
        env_token, env_chat_id = _get_credentials()
        token = token or env_token
        chat_id = chat_id or env_chat_id

    chunks = _split_message(text)
    responses = []
    for i, chunk in enumerate(chunks):
        responses.append(_post_with_retry(token, chat_id, chunk, parse_mode))
        if i < len(chunks) - 1:
            time.sleep(MIN_SECONDS_BETWEEN_MESSAGES)
    return responses


def main() -> int:
    print("Direct sending is disabled. Use the private setup test or the validated Athlete OS draft notification.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
