"""Safety of a public deployment: visitors must not see each other's data (SIMULATED LLM)."""

import sqlite3

import pytest

from app.memory.store import ConversationStore
from tests.fakes import ScriptedLLM

ALICE = {"X-Client-Id": "alice-browser-0123456789"}
BOB = {"X-Client-Id": "bob-browser-9876543210ab"}


def test_each_browser_lists_only_its_own_conversations(make_client):
    client = make_client(ScriptedLLM())
    mine = client.post("/api/v1/conversations", headers=ALICE).json()
    client.post("/api/v1/conversations", headers=BOB)
    listed = client.get("/api/v1/conversations", headers=ALICE).json()
    assert [c["id"] for c in listed] == [mine["id"]]
    assert "owner" not in listed[0]  # the owner key itself is never returned
    # No client id (old browser, curl): sees neither visitor's history.
    assert client.get("/api/v1/conversations").json() == []


def test_another_browser_cannot_open_a_transcript(make_client):
    client = make_client(ScriptedLLM())
    mine = client.post("/api/v1/conversations", headers=ALICE).json()
    assert client.get(f"/api/v1/conversations/{mine['id']}", headers=ALICE).status_code == 200
    assert client.get(f"/api/v1/conversations/{mine['id']}", headers=BOB).status_code == 404
    assert client.get(f"/api/v1/conversations/{mine['id']}").status_code == 404


def test_escalation_tickets_hidden_on_a_public_deployment(make_client):
    client = make_client(ScriptedLLM(), public_deployment="true")
    assert client.get("/api/v1/escalations").status_code == 403


def test_escalation_tickets_listed_when_not_public(make_client):
    client = make_client(ScriptedLLM())
    assert client.get("/api/v1/escalations").status_code == 200


async def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:  # schema from before conversations had an owner
        db.execute(
            "CREATE TABLE conversations (id TEXT PRIMARY KEY, created_at TEXT NOT NULL,"
            " updated_at TEXT NOT NULL, title TEXT, voice TEXT NOT NULL)"
        )
        db.execute("INSERT INTO conversations VALUES ('conv_old', 't', 't', NULL, 'female')")
    store = ConversationStore(str(path))
    await store.open()
    try:
        assert [c["id"] for c in await store.list_conversations()] == ["conv_old"]
        await store.create_conversation("male", owner="o1")
        assert len(await store.list_conversations(owner="o1")) == 1
    finally:
        await store.close()


@pytest.mark.parametrize(
    "allowed,to,ok",
    [
        (["me@gmail.com"], "me@gmail.com", True),
        (["me@gmail.com"], "Me@Gmail.com", True),
        (["me@gmail.com"], "stranger@gmail.com", False),
        (["example.com"], "anyone@example.com", True),
        ([], "anyone@example.org", True),
    ],
)
def test_email_allow_list_accepts_exact_addresses(allowed, to, ok):
    from app.core.config import Settings
    from app.core.errors import ActionNotAuthorizedError
    from app.integrations.policy import OutboundPolicy

    policy = OutboundPolicy(Settings(_env_file=None, email_allowed_domains=allowed))
    payload = {"to": to, "subject": "s", "body": "b"}
    if ok:
        policy.check_email(payload)
    else:
        with pytest.raises(ActionNotAuthorizedError):
            policy.check_email(payload)
