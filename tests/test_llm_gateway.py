"""Check ordered fallbacks, usage accounting and JSON validation offline."""

import json

import httpx
import pytest
from google import genai
from google.genai import types
from openai import OpenAI
from pydantic import SecretStr

from src.config import ProviderName, Settings
from src.llm.base import LLMProvider, LLMRequest, LLMResponse, ToolSpec
from src.llm.gateway import Gateway, Usage
from src.llm.gemini_provider import GeminiProvider
from src.llm.mock_provider import MockProvider
from src.llm.openai_provider import OpenAIProvider
from src.schemas import AnswerDraft, SearchPolicyInput

REQUEST = LLMRequest("answer", "Trả JSON", {"message": "Xin chào"}, response_schema=AnswerDraft)
ROUTE = LLMRequest("route", "Chọn công cụ", {"message": "Bảo hành bao lâu?"}, (
    ToolSpec("search_policy", "Tìm chính sách", SearchPolicyInput),
))


class StubProvider(LLMProvider):
    def __init__(self, provider: ProviderName, model: str, content: str | None) -> None:
        self.provider, self.model, self.content = provider, model, content

    def generate(self, request: LLMRequest) -> LLMResponse:
        if self.content is None:
            raise TimeoutError("details do not enter logs")
        return LLMResponse(self.content, (), 1000, 2000, self.model, self.provider, 5)


def configure(settings: Settings) -> Settings:
    return settings.model_copy(update={
        "primary_provider": "openai", "fallback_provider": "gemini",
        "openai_api_key": SecretStr(""), "gemini_api_key": SecretStr(""),
    })


def test_openai_timeout_gemini_succeeds(settings: Settings) -> None:
    gateway = Gateway(configure(settings), {
        "openai": StubProvider("openai", "gpt-5.4-mini", None),
        "gemini": StubProvider("gemini", "gemini-3.5-flash-lite", '{"answer":"Xin chào"}'),
        "mock": MockProvider(),
    })
    usage = Usage()
    response = gateway.generate(REQUEST, usage)
    assert response.output(AnswerDraft).answer == "Xin chào"
    assert response.provider == "gemini" and usage.fallback and usage.cost == pytest.approx(0.0053)
    assert [(entry.provider, entry.status) for entry in usage.attempts] == [("openai", "failed"), ("gemini", "ok")]
    assert usage.attempts[0].detail == "TimeoutError"


def test_gateway_missing_keys_falls_back_to_mock(settings: Settings) -> None:
    usage = Usage()
    response = Gateway(configure(settings)).generate(REQUEST, usage)
    assert response.provider == "mock" and usage.cost == 0 and usage.fallback
    assert [entry.provider for entry in usage.attempts] == ["openai", "gemini", "mock"]
    assert [entry.status for entry in usage.attempts] == ["failed", "failed", "ok"]


def test_account_tokens_when_invalid_structured_output_requires_fallback(settings: Settings) -> None:
    gateway = Gateway(configure(settings), {
        "openai": StubProvider("openai", "gpt-5.4-mini", '{"unexpected":true}'),
        "gemini": StubProvider("gemini", "unpriced-model", '{"answer":"OK"}'),
        "mock": MockProvider(),
    })
    usage = Usage()
    assert gateway.generate(REQUEST, usage).provider == "gemini"
    assert (usage.prompt, usage.completion) == (2000, 4000)
    assert usage.cost > 0 and not usage.priced


def test_openai_sdk_contract_with_mock_http(settings: Settings) -> None:
    model = "gpt-5.4-mini"

    def transport(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["model"] == model
        message = {"role": "assistant"}
        if "tools" in payload:
            assert payload["tools"][0]["function"]["name"] == "search_policy"
            message["tool_calls"] = [{"id": "call_1", "type": "function", "function": {
                "name": "search_policy", "arguments": '{"query":"Bảo hành"}',
            }}]
        else:
            assert payload["response_format"]["json_schema"]["strict"]
            message["content"] = '{"answer":"Xin chào"}'
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 1, "model": model,
            "choices": [{"index": 0, "finish_reason": "tool_calls" if "tools" in payload else "stop",
                         "message": message}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
        })

    provider = OpenAIProvider("", model, 1)
    with httpx.Client(transport=httpx.MockTransport(transport)) as http:
        provider.client = OpenAI(api_key="offline-placeholder", http_client=http, max_retries=0)
        gateway = Gateway(settings, {"openai": provider})
        assert gateway.generate(ROUTE, Usage(), "openai").tool_calls[0].name == "search_policy"
        assert gateway.generate(REQUEST, Usage(), "openai").output(AnswerDraft).answer == "Xin chào"


def test_gemini_sdk_contract_with_mock_http(settings: Settings) -> None:
    model = "gemini-3.5-flash-lite"

    def transport(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "tools" in payload:
            assert payload["tools"][0]["functionDeclarations"][0]["name"] == "search_policy"
            part = {"functionCall": {"name": "search_policy", "args": {"query": "Bảo hành"}}}
        else:
            assert payload["generationConfig"]["responseMimeType"] == "application/json"
            assert "answer" in payload["generationConfig"]["responseJsonSchema"]["properties"]
            part = {"text": '{"answer":"Xin chào"}'}
        return httpx.Response(200, json={
            "candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3, "thoughtsTokenCount": 2},
            "modelVersion": model,
        })

    provider = GeminiProvider("", model, 1)
    with httpx.Client(transport=httpx.MockTransport(transport)) as http:
        provider.client = genai.Client(api_key="offline-placeholder", http_options=types.HttpOptions(httpx_client=http))
        gateway = Gateway(settings, {"gemini": provider})
        assert gateway.generate(ROUTE, Usage(), "gemini").tool_calls[0].name == "search_policy"
        answer = gateway.generate(REQUEST, Usage(), "gemini")
        assert answer.output(AnswerDraft).answer == "Xin chào" and answer.completion_tokens == 5
