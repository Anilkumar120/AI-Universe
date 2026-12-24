"""SQLite persistence locally, or PostgreSQL when DATABASE_URL is configured."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4
from .config import settings

_lock = Lock()
_DB_PATH = settings.absolute_data_dir / "agent-jobs.sqlite3"


class _PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    def execute(self, query: str, parameters=()):
        return self._connection.execute(query.replace("?", "%s"), parameters)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _initialize_schema(connection, postgres: bool) -> None:
    if not postgres:
        connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_conversations_updated ON conversations(updated_at)")
    if not postgres:
        connection.execute("PRAGMA foreign_keys=ON")


@contextmanager
def _database():
    database_url = settings.database_url.strip()
    if database_url:
        import psycopg
        from psycopg.rows import dict_row

        connection = psycopg.connect(database_url, row_factory=dict_row, connect_timeout=10)
        adapter = _PostgresConnection(connection)
        try:
            with connection:
                _initialize_schema(adapter, postgres=True)
                yield adapter
        finally:
            connection.close()
        return

    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(_DB_PATH, timeout=20)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            _initialize_schema(connection, postgres=False)
            yield connection
    finally:
        connection.close()


def create_job(kind: str, prompt: str, **extra):
    now = _now()
    job = {
        "id": str(uuid4()), "kind": kind, "status": "preparing", "prompt": prompt,
        "created_at": now, "updated_at": now, "progress": 0,
        "result": None, "error": None, **extra,
    }
    with _lock, _database() as connection:
        connection.execute(
            "INSERT INTO jobs(id, payload, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (job["id"], json.dumps(job), now, now),
        )
    return job


def update_job(job_id: str, **changes):
    with _lock, _database() as connection:
        row = connection.execute("SELECT payload FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        job = json.loads(row["payload"])
        job.update(changes)
        job["updated_at"] = _now()
        connection.execute(
            "UPDATE jobs SET payload = ?, updated_at = ? WHERE id = ?",
            (json.dumps(job), job["updated_at"], job_id),
        )
        return job


def list_jobs(limit: int = 50):
    with _lock, _database() as connection:
        rows = connection.execute(
            "SELECT payload FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [json.loads(row["payload"]) for row in rows]


def get_job(job_id: str):
    with _lock, _database() as connection:
        row = connection.execute("SELECT payload FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return json.loads(row["payload"]) if row else None


def create_conversation(title: str = "New chat"):
    now = _now()
    conversation = {"id": str(uuid4()), "title": (title.strip() or "New chat")[:80],
                    "created_at": now, "updated_at": now}
    with _lock, _database() as connection:
        connection.execute(
            "INSERT INTO conversations(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (conversation["id"], conversation["title"], now, now),
        )
    return conversation


def list_conversations(limit: int = 100):
    with _lock, _database() as connection:
        rows = connection.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count "
            "FROM conversations c ORDER BY c.updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def get_conversation(conversation_id: str):
    with _lock, _database() as connection:
        row = connection.execute(
            "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            return None
        messages = connection.execute(
            "SELECT payload FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        ).fetchall()
        return {"conversation": dict(row), "messages": [json.loads(item["payload"]) for item in messages]}


def create_message(conversation_id: str, role: str, content: str, **extra):
    now = _now()
    message = {"id": str(uuid4()), "conversation_id": conversation_id, "role": role,
               "content": content, "created_at": now, "updated_at": now, **extra}
    with _lock, _database() as connection:
        exists = connection.execute("SELECT id FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if exists is None:
            return None
        connection.execute(
            "INSERT INTO messages(id, conversation_id, payload, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (message["id"], conversation_id, json.dumps(message), now, now),
        )
        connection.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
    return message


def update_message(conversation_id: str, message_id: str, **changes):
    with _lock, _database() as connection:
        row = connection.execute(
            "SELECT payload FROM messages WHERE id = ? AND conversation_id = ?",
            (message_id, conversation_id),
        ).fetchone()
        if row is None:
            return None
        message = json.loads(row["payload"])
        message.update(changes)
        message["updated_at"] = _now()
        connection.execute(
            "UPDATE messages SET payload = ?, updated_at = ? WHERE id = ?",
            (json.dumps(message), message["updated_at"], message_id),
        )
        connection.execute("UPDATE conversations SET updated_at = ? WHERE id = ?",
                           (message["updated_at"], conversation_id))
        return message


def delete_conversation(conversation_id: str) -> bool:
    with _lock, _database() as connection:
        connection.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        result = connection.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return result.rowcount > 0
