"""Official OpenAI SDK adapter for function calls and JSON schema responses."""

import json
from time import perf_counter
from typing import Any

from openai import OpenAI

from src.llm.base import LLMProvider, LLMRequest, LLMResponse, ProviderUnavailable, ToolCall


class OpenAIProvider(LLMProvider):
    def __init__(self, key: str, model: str, timeout: float) -> None:
        self.model = model
        self.client = OpenAI(api_key=key, timeout=timeout, max_retries=0) if key else None

    def generate(self, request: LLMRequest) -> LLMResponse:
        if self.client is None:
            raise ProviderUnavailable("OpenAI key is missing")
        start = perf_counter()
        options: dict[str, Any] = {}
        if self.model.startswith("gpt-5.4"):
            options["reasoning_effort"] = "none"
        if request.tools:
            options["tools"] = [
                {"type": "function", "function": {
                    "name": tool.name, "description": tool.description,
                    "parameters": tool.parameters.model_json_schema(),
                }}
                for tool in request.tools
            ]
            options["parallel_tool_calls"] = False
        if request.response_schema:
            options["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": request.response_schema.__name__, "strict": True,
                                "schema": request.response_schema.model_json_schema()},
            }
        result = self.client.chat.completions.create(
            model=self.model, store=False, max_completion_tokens=2500,
            messages=[{"role": "system", "content": request.instructions},
                      {"role": "user", "content": request.data_json}],
            **options,
        )
        choice = result.choices[0]
        message = choice.message
        if message.refusal or choice.finish_reason in {"length", "content_filter"}:
            raise ProviderUnavailable("OpenAI response refused or incomplete")
        calls = tuple(
            ToolCall(call.function.name, json.loads(call.function.arguments))
            for call in (message.tool_calls or []) if call.type == "function"
        )
        usage = result.usage
        return LLMResponse(
            message.content or "", calls, usage.prompt_tokens if usage else 0,
            usage.completion_tokens if usage else 0, result.model or self.model,
            "openai", (perf_counter() - start) * 1000,
        )
