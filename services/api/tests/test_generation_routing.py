import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from app import generation


class GenerationRoutingTests(unittest.TestCase):
    def setUp(self):
        self.job = {"id": "test-job", "kind": "image", "prompt": "A red fox in a forest"}

    def test_cpu_renderer_is_used_only_when_comfyui_is_not_configured(self):
        with (
            patch.object(generation.settings, "comfyui_base_url", ""),
            patch.object(generation.settings, "cpu_generation_enabled", True),
            patch.object(generation, "_queue_cpu_generation", return_value={"status": "queued"}) as cpu_queue,
        ):
            result = asyncio.run(generation.submit_generation_job(self.job, {}))

        self.assertEqual(result["status"], "queued")
        cpu_queue.assert_called_once_with(self.job, {})

    def test_disabled_cpu_fallback_requires_a_generative_engine(self):
        with (
            patch.object(generation.settings, "comfyui_base_url", ""),
            patch.object(generation.settings, "cpu_generation_enabled", False),
            patch.object(generation, "hosted_provider_for_kind", return_value=None),
            patch.object(generation, "update_job", return_value={"status": "needs_configuration"}) as update,
            patch.object(generation, "_queue_cpu_generation") as cpu_queue,
        ):
            result = asyncio.run(generation.submit_generation_job(self.job, {}))

        self.assertEqual(result["status"], "needs_configuration")
        self.assertIn("No generation engine is enabled", update.call_args.kwargs["error"])
        cpu_queue.assert_not_called()

    def test_configured_hosted_provider_takes_priority_over_cpu_renderer(self):
        with (
            patch.object(generation.settings, "comfyui_base_url", ""),
            patch.object(generation.settings, "openai_api_key", "test-key"),
            patch.object(generation.settings, "cpu_generation_enabled", True),
            patch.object(generation, "queue_hosted_generation", return_value={"status": "queued"}) as hosted_queue,
            patch.object(generation, "_queue_cpu_generation") as cpu_queue,
        ):
            result = asyncio.run(generation.submit_generation_job(self.job, {}))

        self.assertEqual(result["status"], "queued")
        hosted_queue.assert_called_once_with(self.job, {}, "OpenAI Images")
        cpu_queue.assert_not_called()

    def test_image_edit_without_reference_falls_back_to_prompt_generation(self):
        request_data = {"generation_mode": "image-to-image"}
        with (
            patch.object(generation.settings, "comfyui_base_url", ""),
            patch.object(generation, "hosted_provider_for_kind", return_value="OpenAI Images"),
            patch.object(generation, "queue_hosted_generation", return_value={"status": "queued"}) as hosted_queue,
        ):
            result = asyncio.run(generation.submit_generation_job(self.job, request_data))

        self.assertEqual(result["status"], "queued")
        hosted_queue.assert_called_once_with(
            self.job, {"generation_mode": "text-to-image"}, "OpenAI Images",
        )

    def test_video_edit_without_reference_falls_back_to_text_video(self):
        job = {**self.job, "kind": "video"}
        request_data = {"generation_mode": "image-to-video"}
        with (
            patch.object(generation.settings, "comfyui_base_url", ""),
            patch.object(generation, "hosted_provider_for_kind", return_value="Gemini Omni Video"),
            patch.object(generation, "queue_hosted_generation", return_value={"status": "queued"}) as hosted_queue,
        ):
            result = asyncio.run(generation.submit_generation_job(job, request_data))

        self.assertEqual(result["status"], "queued")
        hosted_queue.assert_called_once_with(
            job, {"generation_mode": "text-to-video"}, "Gemini Omni Video",
        )

    def test_missing_comfyui_workflow_does_not_return_procedural_output(self):
        with (
            patch.object(generation.settings, "comfyui_base_url", "http://comfyui"),
            patch.object(generation.settings, "cpu_generation_enabled", True),
            patch.object(generation, "_workflow_path", return_value=None),
            patch.object(generation, "update_job", return_value={"status": "needs_configuration"}) as update,
            patch.object(generation, "_queue_cpu_generation") as cpu_queue,
        ):
            result = asyncio.run(generation.submit_generation_job(self.job, {}))

        self.assertEqual(result["status"], "needs_configuration")
        cpu_queue.assert_not_called()
        self.assertIn("No ComfyUI workflow", update.call_args.kwargs["error"])

    def test_unreachable_comfyui_does_not_return_procedural_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            workflow_path = Path(temp_dir) / "image.json"
            workflow_path.write_text(json.dumps({"1": {"inputs": {"text": "{{PROMPT}}"}}}), encoding="utf-8")
            client = AsyncMock()
            client.__aenter__.return_value = client
            client.__aexit__.return_value = False
            client.post.side_effect = httpx.ConnectError(
                "ComfyUI is unavailable",
                request=httpx.Request("POST", "http://comfyui/prompt"),
            )
            with (
                patch.object(generation.settings, "comfyui_base_url", "http://comfyui"),
                patch.object(generation.settings, "cpu_generation_enabled", True),
                patch.object(generation, "_workflow_path", return_value=workflow_path),
                patch.object(generation.httpx, "AsyncClient", return_value=client),
                patch.object(generation, "update_job", return_value={"status": "failed"}) as update,
                patch.object(generation, "_queue_cpu_generation") as cpu_queue,
            ):
                result = asyncio.run(generation.submit_generation_job(self.job, {}))

        self.assertEqual(result["status"], "failed")
        cpu_queue.assert_not_called()
        self.assertIn("Cannot reach ComfyUI", update.call_args.kwargs["error"])


if __name__ == "__main__":
    unittest.main()
