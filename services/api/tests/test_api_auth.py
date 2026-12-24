import asyncio
import hashlib
import hmac
import os
import time
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.config import settings
from app.main import require_api_token, require_user


class ApiAuthTests(unittest.TestCase):
    def test_vercel_requires_api_token_even_with_development_default(self):
        with (
            patch.object(settings, "api_auth_token", ""),
            patch.object(settings, "app_env", "development"),
            patch.dict(os.environ, {"VERCEL": "1"}),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_api_token(None))

        self.assertEqual(raised.exception.status_code, 503)

    def test_vercel_accepts_matching_configured_token(self):
        with (
            patch.object(settings, "api_auth_token", "test-token"),
            patch.object(settings, "app_env", "development"),
            patch.dict(os.environ, {"VERCEL": "1"}),
        ):
            asyncio.run(require_api_token("Bearer test-token"))

    def test_signed_user_identity_is_required_and_time_limited(self):
        secret = "test-shared-auth-secret"
        timestamp = str(int(time.time()))
        signature = hmac.new(secret.encode(), f"google-sub:{timestamp}".encode(), hashlib.sha256).hexdigest()
        with patch.object(settings, "auth_shared_secret", secret):
            self.assertEqual(
                asyncio.run(require_user("google-sub", timestamp, signature)),
                "google-sub",
            )
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_user("google-sub", timestamp, "bad-signature"))
        self.assertEqual(raised.exception.status_code, 401)

    def test_user_identity_fails_closed_when_shared_secret_is_missing(self):
        with patch.object(settings, "auth_shared_secret", ""):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_user("google-sub", str(int(time.time())), "unused"))
        self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
