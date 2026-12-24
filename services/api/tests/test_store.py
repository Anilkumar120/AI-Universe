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
                conversation = store.create_conversation("Test chat")
                message = store.create_message(conversation["id"], "user", "Hello")
                detail = store.get_conversation(conversation["id"])

                self.assertEqual(detail["messages"], [message])
                self.assertTrue(store.delete_conversation(conversation["id"]))
                self.assertIsNone(store.get_conversation(conversation["id"]))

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
                conversation = store.create_conversation("Cloud chat")
                message = store.create_message(conversation["id"], "user", "Persist me")
                detail = store.get_conversation(conversation["id"])

            self.assertEqual(detail["messages"], [message])
            self.assertGreaterEqual(psycopg_module.connect.call_count, 3)
            self.assertTrue(all(
                "?" not in query
                for connection in connections
                for query in connection.executed_queries
            ))
            self.assertFalse((Path(temp_dir) / "should-not-use.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
