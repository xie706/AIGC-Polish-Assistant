import asyncio
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


openai_stub = ModuleType("openai")


class DummyAsyncOpenAI:
    def __init__(self, *args, **kwargs):
        pass


class DummyOpenAIError(Exception):
    pass


openai_stub.AsyncOpenAI = DummyAsyncOpenAI
openai_stub.PermissionDeniedError = DummyOpenAIError
openai_stub.AuthenticationError = DummyOpenAIError
openai_stub.RateLimitError = DummyOpenAIError
sys.modules.setdefault("openai", openai_stub)

config_stub = ModuleType("app.config")
config_stub.settings = SimpleNamespace(
    OPENAI_API_KEY="test-key",
    OPENAI_BASE_URL="https://example.com/v1",
    OPENAI_WIRE_API="responses",
    DISABLE_RESPONSE_STORAGE=True,
    THINKING_MODE_ENABLED=True,
    THINKING_MODE_EFFORT="xhigh",
)
sys.modules.setdefault("app.config", config_stub)


from app.services.ai_service import AIService


class AsyncCallRecorder:
    def __init__(self, result=None, side_effect=None):
        self.result = result
        self.side_effect = side_effect
        self.calls = []

    async def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.side_effect is not None:
            raise self.side_effect
        return self.result

    def assert_awaited_once_with(self, *args, **kwargs):
        if len(self.calls) != 1:
            raise AssertionError(f"Expected 1 await, got {len(self.calls)}")
        actual_args, actual_kwargs = self.calls[0]
        if actual_args != args or actual_kwargs != kwargs:
            raise AssertionError(
                f"Awaited with {actual_args}, {actual_kwargs}; expected {args}, {kwargs}"
            )


def make_service(wire_api="responses"):
    service = AIService.__new__(AIService)
    service.model = "gpt-5.4"
    service.api_key = "test-key"
    service.base_url = "https://example.com/v1"
    service.raw_base_url = "https://example.com"
    service.wire_api = wire_api
    service.disable_response_storage = True
    service._enable_logging = False
    service.client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncCallRecorder()
            )
        )
    )
    return service


class AIServiceCompatibilityTests(unittest.TestCase):
    def test_complete_falls_back_to_responses_stream_when_non_stream_payload_is_empty(self):
        service = make_service("responses")
        service._responses_complete = AsyncCallRecorder(side_effect=Exception("Responses API returned empty text."))
        service._collect_stream_text_for_wire_api = AsyncCallRecorder(result="streamed response text")
        service._should_fallback_to_chat = lambda error: False

        result = asyncio.run(
            AIService.complete(
                service,
                [{"role": "user", "content": "请只回复ok"}],
                reasoning_effort="xhigh",
            )
        )

        self.assertEqual(result, "streamed response text")
        service._collect_stream_text_for_wire_api.assert_awaited_once_with(
            [{"role": "user", "content": "请只回复ok"}],
            temperature=0.7,
            max_tokens=None,
            reasoning_effort="xhigh",
            wire_api="responses",
        )

    def test_complete_falls_back_to_chat_stream_when_non_stream_chat_content_is_empty(self):
        service = make_service("chat.completions")
        service.client.chat.completions.create = AsyncCallRecorder(
            result=SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=None))],
                    id="resp_123",
                    model="gpt-5.4",
                    created=1776650757,
                    usage=None,
                )
        )
        service._collect_stream_text_for_wire_api = AsyncCallRecorder(result="streamed chat text")

        result = asyncio.run(
            AIService.complete(
                service,
                [{"role": "user", "content": "请只回复ok"}],
            )
        )

        self.assertEqual(result, "streamed chat text")
        service._collect_stream_text_for_wire_api.assert_awaited_once_with(
            [{"role": "user", "content": "请只回复ok"}],
            temperature=0.7,
            max_tokens=None,
            reasoning_effort=None,
            wire_api="chat.completions",
        )


if __name__ == "__main__":
    unittest.main()
