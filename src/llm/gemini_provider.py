"""Official Google GenAI SDK adapter for function calls and JSON output."""

from time import perf_counter

from google import genai
from google.genai import types

from src.llm.base import LLMProvider, LLMRequest, LLMResponse, ProviderUnavailable, ToolCall


class GeminiProvider(LLMProvider):
    def __init__(self, key: str, model: str, timeout: float) -> None:
        self.model = model
        self.client = genai.Client(
            api_key=key, http_options=types.HttpOptions(
                timeout=int(timeout * 1000), retry_options=types.HttpRetryOptions(attempts=1),
            ),
        ) if key else None

    def generate(self, request: LLMRequest) -> LLMResponse:
        if self.client is None:
            raise ProviderUnavailable("Gemini key is missing")
        start = perf_counter()
        config = types.GenerateContentConfig(system_instruction=request.instructions, max_output_tokens=2500)
        if request.tools:
            config.tools = [types.Tool(function_declarations=[
                types.FunctionDeclaration(
                    name=tool.name, description=tool.description,
                    parameters_json_schema=tool.parameters.model_json_schema(),
                ) for tool in request.tools
            ])]
            config.automatic_function_calling = types.AutomaticFunctionCallingConfig(disable=True)
        if request.response_schema:
            config.response_mime_type = "application/json"
            config.response_json_schema = request.response_schema.model_json_schema()
        result = self.client.models.generate_content(
            model=self.model, contents=request.data_json, config=config,
        )
        if not result.candidates or result.candidates[0].finish_reason not in (None, types.FinishReason.STOP):
            raise ProviderUnavailable("Gemini response blocked or incomplete")
        candidate = result.candidates[0].content
        parts = candidate.parts if candidate and candidate.parts else []
        calls = tuple(
            ToolCall(part.function_call.name or "", part.function_call.args or {})
            for part in parts if part.function_call
        )
        content = "".join(part.text for part in parts if part.text and not part.thought)
        usage = result.usage_metadata
        return LLMResponse(
            content, calls, (usage.prompt_token_count or 0) if usage else 0,
            ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else 0,
            result.model_version or self.model, "gemini", (perf_counter() - start) * 1000,
        )
