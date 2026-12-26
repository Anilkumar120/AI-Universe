import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app import main
from app.config import settings


class AgentStatusTests(unittest.TestCase):
    def test_status_reports_missing_model_configuration(self):
        with (
            patch.object(settings, "local_llm_base_url", ""),
            patch.object(settings, "local_llm_model", ""),
        ):
            result = asyncio.run(main.agent_status())

        self.assertFalse(result["configured"])
        self.assertFalse(result["reachable"])

    def test_full_chat_completions_url_checks_matching_models_route(self):
        request = httpx.Request("GET", "https://llm.example/v1/models")
        response = httpx.Response(200, json={"data": [{"id": "test-model"}]}, request=request)
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False
        client.get.return_value = response

        with (
            patch.object(settings, "local_llm_base_url", "https://llm.example/v1/chat/completions"),
            patch.object(settings, "local_llm_model", "test-model"),
            patch.object(settings, "local_llm_api_key", "not-needed"),
            patch.object(main.httpx, "AsyncClient", return_value=client),
        ):
            result = asyncio.run(main.agent_status())

        client.get.assert_awaited_once_with("https://llm.example/v1/models", headers={})
        self.assertTrue(result["configured"])
        self.assertTrue(result["reachable"])
        self.assertTrue(result["configured_model_matches"])

    def test_http_error_from_model_list_allows_chat_fallback(self):
        request = httpx.Request("GET", "https://llm.example/v1/models")
        response = httpx.Response(404, text="Not found", request=request)
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.__aexit__.return_value = False
        client.get.return_value = response

        with (
            patch.object(settings, "local_llm_base_url", "https://llm.example/v1"),
            patch.object(settings, "local_llm_model", "test-model"),
            patch.object(settings, "local_llm_api_key", "not-needed"),
            patch.object(main.httpx, "AsyncClient", return_value=client),
        ):
            result = asyncio.run(main.agent_status())

        self.assertTrue(result["configured"])
        self.assertTrue(result["reachable"])
        self.assertEqual(result["upstream_status"], 404)


if __name__ == "__main__":
    unittest.main()
