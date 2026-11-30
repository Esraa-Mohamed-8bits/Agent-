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
import urllib.request


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("Set TELEGRAM_BOT_TOKEN first.")
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    with urllib.request.urlopen(url, timeout=15) as response:
        data = json.load(response)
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
