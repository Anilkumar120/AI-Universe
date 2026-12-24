import asyncio
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.config import settings
from app.main import require_api_token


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


if __name__ == "__main__":
    unittest.main()
