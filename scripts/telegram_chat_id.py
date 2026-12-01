"""List the chat IDs that have recently messaged your bot.

1. Open your bot in Telegram and send it any message (e.g. /start).
   For a staff group, add the bot to the group and send a message there.
2. Run:  TELEGRAM_BOT_TOKEN=... python scripts/telegram_chat_id.py

Put the IDs you trust in TELEGRAM_ALLOWED_CHAT_IDS (customer chats) and
TELEGRAM_ESCALATION_CHAT_ID (staff chat). The bot can only message chats on
that allow-list.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("Set TELEGRAM_BOT_TOKEN first.")
    token = token.strip().strip('"').strip("'")
    if ":" not in token:
        sys.exit(
            "That does not look like a bot token (format: 1234567890:ABC...). Copy it from @BotFather."
        )
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        reason = json.loads(exc.read() or b"{}").get("description", exc.reason)
        if exc.code == 401:
            sys.exit(
                f"Telegram rejected the token ({reason}). Copy it again from @BotFather."
            )
        if exc.code == 409:
            sys.exit(
                f"Telegram: {reason}. Remove the bot's webhook or stop other programs using it."
            )
        sys.exit(f"Telegram error {exc.code}: {reason}")
    if not data.get("ok"):
        sys.exit(f"Telegram error: {data.get('description')}")
    seen: dict[int, str] = {}
    for update in data["result"]:
        message = update.get("message") or update.get("channel_post") or {}
        chat = message.get("chat")
        if chat:
            name = chat.get("title") or " ".join(
                filter(None, [chat.get("first_name"), chat.get("last_name")])
            )
            seen[chat["id"]] = f"{chat.get('type')}: {name}"
    if not seen:
        print("No messages yet. Send the bot a message, then run this again.")
    for chat_id, label in seen.items():
        print(f"{chat_id}\t{label}")


if __name__ == "__main__":
    main()
