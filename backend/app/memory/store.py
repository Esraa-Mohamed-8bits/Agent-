"""SQLite persistence for conversation transcripts, escalations and action audit.

LangGraph's checkpointer holds the *working* memory the agent reasons over.
This store keeps the human-readable transcript for the history UI and API, and
an audit trail. Payloads are stored as written; logs elsewhere are redacted.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    title TEXT,
    voice TEXT NOT NULL,
    owner TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    meta TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS escalations (
    ticket_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS action_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT,
    action_id TEXT,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class ConversationStore:
    def __init__(self, path: str) -> None:
        self._path = path
        self._db: aiosqlite.Connection | None = None

    async def open(self) -> None:
        if self._path != ":memory:":
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._path)
        self._db.row_factory = aiosqlite.Row
        await self._db.execute("PRAGMA foreign_keys = ON")
        await self._db.execute("PRAGMA journal_mode = WAL")
        await self._db.executescript(_SCHEMA)
        # Migration for databases created before conversations had an owner.
        async with self._db.execute("PRAGMA table_info(conversations)") as cursor:
            columns = {row[1] for row in await cursor.fetchall()}
        if "owner" not in columns:
            await self._db.execute("ALTER TABLE conversations ADD COLUMN owner TEXT")
        await self._db.commit()

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("ConversationStore is not open")
        return self._db

    async def create_conversation(self, voice: str, owner: str | None = None) -> dict[str, Any]:
        conv = {"id": f"conv_{uuid.uuid4().hex[:16]}", "created_at": _now(), "voice": voice}
        await self.db.execute(
            "INSERT INTO conversations (id, created_at, updated_at, title, voice, owner)"
            " VALUES (?,?,?,?,?,?)",
            (conv["id"], conv["created_at"], conv["created_at"], None, voice, owner),
        )
        await self.db.commit()
        return {**conv, "updated_at": conv["created_at"], "title": None}

    async def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        async with self.db.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_conversations(
        self, limit: int = 50, owner: str | None = None
    ) -> list[dict[str, Any]]:
        """Conversations of one owner (one browser); `owner=None` lists unowned ones."""
        async with self.db.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS "
            "message_count FROM conversations c WHERE c.owner IS ? "
            "ORDER BY updated_at DESC LIMIT ?",
            (owner, limit),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def set_voice(self, conversation_id: str, voice: str) -> None:
        await self.db.execute(
            "UPDATE conversations SET voice = ?, updated_at = ? WHERE id = ?",
            (voice, _now(), conversation_id),
        )
        await self.db.commit()

    async def add_message(
        self, conversation_id: str, role: str, text: str, meta: dict[str, Any] | None = None
    ) -> None:
        now = _now()
        await self.db.execute(
            "INSERT INTO messages (conversation_id, role, text, created_at, meta) VALUES (?,?,?,?,?)",
            (
                conversation_id,
                role,
                text,
                now,
                json.dumps(meta, ensure_ascii=False) if meta else None,
            ),
        )
        title_row = await (
            await self.db.execute(
                "SELECT title FROM conversations WHERE id = ?", (conversation_id,)
            )
        ).fetchone()
        title = title_row["title"] if title_row else None
        if title is None and role == "user" and text:
            title = text[:60]
        await self.db.execute(
            "UPDATE conversations SET updated_at = ?, title = ? WHERE id = ?",
            (now, title, conversation_id),
        )
        await self.db.commit()

    async def get_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        async with self.db.execute(
            "SELECT role, text, created_at, meta FROM messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [
            {**dict(row), "meta": json.loads(row["meta"]) if row["meta"] else None} for row in rows
        ]

    async def create_escalation(self, conversation_id: str, ticket: dict[str, Any]) -> None:
        await self.db.execute(
            "INSERT INTO escalations (ticket_id, conversation_id, payload, created_at) VALUES (?,?,?,?)",
            (ticket["ticket_id"], conversation_id, json.dumps(ticket, ensure_ascii=False), _now()),
        )
        await self.db.commit()

    async def list_escalations(self) -> list[dict[str, Any]]:
        async with self.db.execute(
            "SELECT payload, conversation_id FROM escalations ORDER BY created_at DESC"
        ) as cursor:
            return [
                {**json.loads(r["payload"]), "conversation_id": r["conversation_id"]}
                for r in await cursor.fetchall()
            ]

    async def audit_action(
        self,
        conversation_id: str | None,
        action_id: str | None,
        kind: str,
        status: str,
        detail: str | None = None,
    ) -> None:
        await self.db.execute(
            "INSERT INTO action_audit (conversation_id, action_id, kind, status, detail, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (conversation_id, action_id, kind, status, detail, _now()),
        )
        await self.db.commit()
