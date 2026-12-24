import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app import store


class _FakePostgresConnection:
    def __init__(self, path: Path):
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.executed_queries = []

    def execute(self, query, parameters=()):
        self.executed_queries.append(query)
        if "ADD COLUMN IF NOT EXISTS" in query:
            table, column = query.split("ALTER TABLE ", 1)[1].split(" ADD COLUMN IF NOT EXISTS ", 1)
            columns = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})").fetchall()}
            if column.split()[0] in columns:
                return self.connection.execute("SELECT 1")
            query = query.replace(" ADD COLUMN IF NOT EXISTS ", " ADD COLUMN ")
        return self.connection.execute(query.replace("%s", "?"), parameters)

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return self.connection.__exit__(exc_type, exc_value, traceback)

    def close(self):
        self.connection.close()


class StoreTests(unittest.TestCase):
    def test_sqlite_store_keeps_conversation_behavior(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(store.settings, "database_url", ""),
                patch.object(store, "_DB_PATH", Path(temp_dir) / "local.sqlite3"),
            ):
                conversation = store.create_conversation("user-a", "Test chat")
                message = store.create_message(conversation["id"], "user-a", "user", "Hello")
                detail = store.get_conversation(conversation["id"], "user-a")

                self.assertEqual(detail["messages"], [message])
                self.assertTrue(store.delete_conversation(conversation["id"], "user-a"))
                self.assertIsNone(store.get_conversation(conversation["id"], "user-a"))

    def test_configured_database_url_uses_postgres_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "postgres-test.sqlite3"
            connections = []

            def connect(*args, **kwargs):
                connection = _FakePostgresConnection(database_path)
                connections.append(connection)
                return connection

            rows_module = types.ModuleType("psycopg.rows")
            rows_module.dict_row = object()
            psycopg_module = types.ModuleType("psycopg")
            psycopg_module.__path__ = []
            psycopg_module.rows = rows_module
            psycopg_module.connect = Mock(side_effect=connect)
            with (
                patch.object(store.settings, "database_url", "postgresql://example.invalid/database"),
                patch.dict(sys.modules, {"psycopg": psycopg_module, "psycopg.rows": rows_module}),
                patch.object(store, "_DB_PATH", Path(temp_dir) / "should-not-use.sqlite3"),
            ):
                conversation = store.create_conversation("user-a", "Cloud chat")
                message = store.create_message(conversation["id"], "user-a", "user", "Persist me")
                detail = store.get_conversation(conversation["id"], "user-a")

            self.assertEqual(detail["messages"], [message])
            self.assertGreaterEqual(psycopg_module.connect.call_count, 3)
            self.assertTrue(all(
                "?" not in query
                for connection in connections
                for query in connection.executed_queries
            ))
            self.assertFalse((Path(temp_dir) / "should-not-use.sqlite3").exists())

    def test_records_are_isolated_by_owner_and_quota_is_atomic(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(store.settings, "database_url", ""),
                patch.object(store, "_DB_PATH", Path(temp_dir) / "local.sqlite3"),
            ):
                conversation = store.create_conversation("user-a", "Private chat")
                message = store.create_message(conversation["id"], "user-a", "user", "Private")
                job = store.create_job("image", "Private image", "user-a")
                store.register_upload("file-a.png", "user-a", "image/png")

                self.assertIsNone(store.get_conversation(conversation["id"], "user-b"))
                self.assertIsNone(store.create_message(conversation["id"], "user-b", "user", "Intrusion"))
                self.assertFalse(store.delete_conversation(conversation["id"], "user-b"))
                self.assertEqual(store.list_conversations("user-b"), [])
                self.assertIsNone(store.get_job(job["id"], "user-b"))
                self.assertEqual(store.list_jobs("user-b"), [])
                self.assertFalse(store.user_owns_upload("file-a.png", "user-b"))
                self.assertTrue(store.user_owns_upload("file-a.png", "user-a"))
                self.assertEqual(store.get_conversation(conversation["id"], "user-a")["messages"], [message])

                self.assertEqual([store.consume_chat_request("user-a", 5) for _ in range(5)], [1, 2, 3, 4, 5])
                self.assertIsNone(store.consume_chat_request("user-a", 5))
                self.assertEqual(store.chat_usage("user-a", 5)["remaining"], 0)
                self.assertEqual(store.consume_chat_request("user-b", 5), 1)

    def test_existing_unowned_records_are_migrated_but_not_exposed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "legacy.sqlite3"
            connection = sqlite3.connect(database_path)
            try:
                connection.execute(
                    "CREATE TABLE jobs (id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
                connection.execute(
                    "INSERT INTO conversations VALUES ('legacy-id', 'Old chat', '2025-01-01', '2025-01-01')"
                )
                connection.commit()
            finally:
                connection.close()

            with (
                patch.object(store.settings, "database_url", ""),
                patch.object(store, "_DB_PATH", database_path),
            ):
                created = store.create_conversation("user-a", "New chat")
                self.assertIsNone(store.get_conversation("legacy-id", "user-a"))
                self.assertEqual(store.list_conversations("user-a")[0]["id"], created["id"])


if __name__ == "__main__":
    unittest.main()
