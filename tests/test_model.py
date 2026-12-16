import json
import unittest
from contextlib import contextmanager
from io import BytesIO
from urllib.request import Request

from freefall_omarchy.model import ModelClient, ModelError


class ModelTests(unittest.TestCase):
    def test_rejects_plain_http_remote_endpoint(self):
        with self.assertRaises(ModelError):
            ModelClient(base_url="http://example.com/v1", api_key="test-key")

    def test_rejects_credentials_embedded_in_endpoint(self):
        with self.assertRaises(ModelError):
            ModelClient(base_url="https://user:secret@example.com/v1", api_key="test-key")

    def test_allows_http_local_endpoint_without_key(self):
        client = ModelClient(base_url="http://127.0.0.1:11434/v1", api_key="", model="local-model")
        self.assertFalse(client.endpoint_is_remote)

    def test_sends_screenshot_to_openai_compatible_endpoint(self):
        captured = {}

        @contextmanager
        def opener(request: Request, timeout: int):
            captured["url"] = request.full_url
            captured["headers"] = dict(request.header_items())
            captured["payload"] = json.loads(request.data)
            captured["timeout"] = timeout
            yield BytesIO(b'{"choices":[{"message":{"content":"{\\"action\\":\\"done\\"}"}}]}')

        client = ModelClient(
            base_url="https://models.example/v1",
            api_key="test-key",
            model="vision-model",
            opener=opener,
        )
        response = client.next_action([{"role": "user", "content": "Do the task"}], b"fake png")
        self.assertEqual(response, '{"action":"done"}')
        self.assertEqual(captured["url"], "https://models.example/v1/chat/completions")
        self.assertEqual(captured["payload"]["model"], "vision-model")
        self.assertTrue(
            captured["payload"]["messages"][-1]["content"][1]["image_url"]["url"].startswith(
                "data:image/png;base64,"
            )
        )


if __name__ == "__main__":
    unittest.main()
