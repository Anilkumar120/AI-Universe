import base64
import unittest
from unittest.mock import Mock, patch

from app import hosted_generation


class HostedGenerationTests(unittest.TestCase):
    def test_openai_image_dimensions_are_valid_for_custom_sizes(self):
        width, height = hosted_generation._image_dimensions({"width": 854, "height": 480})

        self.assertEqual(width % 16, 0)
        self.assertEqual(height % 16, 0)
        self.assertGreaterEqual(width * height, hosted_generation._MIN_IMAGE_PIXELS)
        self.assertLessEqual(width * height, hosted_generation._MAX_IMAGE_PIXELS)
        self.assertAlmostEqual(width / height, 16 / 9, delta=0.03)

    def test_video_duration_is_split_into_supported_paid_clips(self):
        durations = hosted_generation._video_segment_durations(300)

        self.assertEqual(len(durations), 20)
        self.assertEqual(sum(durations), 300)
        self.assertTrue(all(3 <= duration <= 15 for duration in durations))
        with self.assertRaises(ValueError):
            hosted_generation._video_segment_durations(301)

    def test_video_response_data_is_extracted_from_rest_steps(self):
        video = b"mp4-data"
        payload = {
            "steps": [{
                "type": "model_output",
                "content": [{
                    "type": "video",
                    "mime_type": "video/mp4",
                    "data": base64.b64encode(video).decode("ascii"),
                }],
            }],
        }

        self.assertEqual(hosted_generation._extract_video_bytes(payload), video)

    def test_openai_reference_edit_is_not_saved_as_provider_edit_state(self):
        image_bytes = b"\x89PNG\r\n\x1a\nexample"
        response = Mock()
        response.is_success = True
        response.json.return_value = {
            "data": [{"b64_json": base64.b64encode(image_bytes).decode("ascii")}],
        }
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.post.return_value = response
        with (
            patch.object(hosted_generation.settings, "openai_api_key", "test-key"),
            patch.object(hosted_generation.httpx, "Client", return_value=client),
        ):
            result = hosted_generation._openai_image(
                "Make this a cinematic illustration",
                {"width": 854, "height": 480, "quality": "hd"},
                reference=b"reference-png",
            )

        self.assertEqual(result, image_bytes)
        request = client.post.call_args
        self.assertTrue(request.args[0].endswith("/edits"))
        self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer test-key")
        body = request.kwargs["json"]
        self.assertFalse(body["store"])
        self.assertEqual(
            base64.b64decode(body["images"][0]["image_url"].split(",", 1)[1]),
            b"reference-png",
        )

    def test_gemini_request_sends_reference_and_requested_duration(self):
        video = b"video-data"
        response = Mock()
        response.is_success = True
        response.json.return_value = {
            "steps": [{
                "type": "model_output",
                "content": [{
                    "type": "video",
                    "mime_type": "video/mp4",
                    "data": base64.b64encode(video).decode("ascii"),
                }],
            }],
        }
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.post.return_value = response
        with (
            patch.object(hosted_generation.settings, "gemini_api_key", "test-key"),
            patch.object(hosted_generation.httpx, "Client", return_value=client),
        ):
            result = hosted_generation._request_gemini_video(
                "A cinematic scene",
                8,
                {"aspect_ratio": "9:16", "quality": "hd"},
                (b"reference-image", "image/png"),
            )

        self.assertEqual(result, video)
        request = client.post.call_args
        self.assertEqual(request.args[0], hosted_generation._GEMINI_INTERACTIONS_URL)
        self.assertEqual(request.kwargs["headers"]["x-goog-api-key"], "test-key")
        body = request.kwargs["json"]
        self.assertEqual(body["response_format"]["duration"], "8s")
        self.assertEqual(body["response_format"]["aspect_ratio"], "9:16")
        self.assertEqual(body["input"][0]["mime_type"], "image/png")
        self.assertEqual(base64.b64decode(body["input"][0]["data"]), b"reference-image")


if __name__ == "__main__":
    unittest.main()
