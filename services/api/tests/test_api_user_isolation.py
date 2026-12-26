import hashlib
import hmac
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app import main, store


class ApiUserIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_url = patch.object(store.settings, "database_url", "")
        self.database_url.start()
        self.db_path = patch.object(store, "_DB_PATH", Path(self.temp_dir.name) / "test.sqlite3")
        self.db_path.start()
        self.api_token = patch.object(main.settings, "api_auth_token", "test-api-token")
        self.api_token.start()
        self.shared_secret = patch.object(main.settings, "auth_shared_secret", "test-shared-auth-secret")
        self.shared_secret.start()
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        self.shared_secret.stop()
        self.api_token.stop()
        self.db_path.stop()
        self.database_url.stop()
        self.temp_dir.cleanup()

    def headers(self, user_id: str) -> dict[str, str]:
        timestamp = str(int(time.time()))
        secret = "test-shared-auth-secret"
        signature = hmac.new(
            secret.encode(), f"{user_id}:{timestamp}".encode(), hashlib.sha256
        ).hexdigest()
        return {
            "Authorization": "Bearer test-api-token",
            "X-User-Id": user_id,
            "X-User-Timestamp": timestamp,
            "X-User-Signature": signature,
        }

    def test_conversations_are_private_and_api_requires_signed_identity(self):
        missing_identity = self.client.get(
            "/api/conversations", headers={"Authorization": "Bearer test-api-token"}
        )
        self.assertEqual(missing_identity.status_code, 401)

        created = self.client.post(
            "/api/conversations",
            headers=self.headers("google-user-a"),
            json={"title": "Private"},
        )
        self.assertEqual(created.status_code, 200)
        conversation_id = created.json()["id"]

        other_user_list = self.client.get("/api/conversations", headers=self.headers("google-user-b"))
        other_user_detail = self.client.get(
            f"/api/conversations/{conversation_id}", headers=self.headers("google-user-b")
        )
        self.assertEqual(other_user_list.json()["items"], [])
        self.assertEqual(other_user_detail.status_code, 404)

    def test_agent_status_explains_remote_model_configuration(self):
        with (
            patch.object(main.settings, "local_llm_base_url", ""),
            patch.object(main.settings, "local_llm_model", ""),
        ):
            response = self.client.get(
                "/api/agent/status",
                headers={"Authorization": "Bearer test-api-token"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("API deployment environment", response.json()["message"])
        self.assertIn("reachable from the API server", response.json()["message"])

    def test_chat_is_unlimited_and_usage_reports_unlimited(self):
        with patch("app.main.chat", new=AsyncMock(return_value={"reply": "ok"})):
            for _ in range(8):
                response = self.client.post(
                    "/api/agent/chat",
                    headers=self.headers("google-user-a"),
                    json={"message": "Hello", "mode": "chat", "history": []},
                )
                self.assertEqual(response.status_code, 200)
            other_user = self.client.post(
                "/api/agent/chat",
                headers=self.headers("google-user-b"),
                json={"message": "Hello", "mode": "chat", "history": []},
            )
            usage = self.client.get("/api/agent/usage", headers=self.headers("google-user-a"))

        self.assertEqual(other_user.status_code, 200)
        self.assertEqual(usage.json(), {"unlimited": True, "limit": None, "remaining": None})


if __name__ == "__main__":
    unittest.main()
