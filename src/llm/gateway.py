"""Fallback, structured validation and per-request model accounting."""

from dataclasses import dataclass, field, replace
from time import perf_counter

from src.config import ProviderName, Settings
from src.llm.base import LLMProvider, LLMRequest, LLMResponse, ProviderUnavailable
from src.llm.gemini_provider import GeminiProvider
from src.llm.mock_provider import MockProvider
from src.llm.openai_provider import OpenAIProvider
from src.schemas import Metrics, ProviderAttempt


@dataclass
class Usage:
    attempts: list[ProviderAttempt] = field(default_factory=list)
    provider: ProviderName | None = None
    model: str | None = None
    prompt: int = 0
    completion: int = 0
    cost: float = 0.0
    fallback: bool = False
    priced: bool = True

    def metrics(self, started: float) -> Metrics:
        return Metrics(
            latency_ms=round((perf_counter() - started) * 1000, 2),
            prompt_tokens=self.prompt, completion_tokens=self.completion,
            estimated_cost_usd=round(self.cost, 8), provider=self.provider, model=self.model,
            fallback_used=self.fallback, pricing_complete=self.priced,
            provider_attempts=self.attempts,
        )


class Gateway:
    """Try the requested provider, configured fallback and local Mock in order."""

    def __init__(self, settings: Settings, providers: dict[ProviderName, LLMProvider] | None = None) -> None:
        self.settings = settings
        self.providers = providers if providers is not None else {
            "openai": OpenAIProvider(settings.openai_api_key.get_secret_value(), settings.openai_model,
                                     settings.llm_timeout_seconds),
            "gemini": GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model,
                                     settings.llm_timeout_seconds),
            "mock": MockProvider(),
        }

    def generate(self, request: LLMRequest, usage: Usage, override: ProviderName | None = None) -> LLMResponse:
        primary = override or self.settings.primary_provider
        chain = dict.fromkeys((primary, self.settings.fallback_provider, "mock"))
        for name in chain:
            try:
                response = self.providers[name].generate(request)
                self._account(usage, response)
                if request.response_schema:
                    response = replace(response, structured=request.response_schema.model_validate_json(response.content))
                if request.tools:
                    if len(response.tool_calls) > 1:
                        raise ValueError("Only one tool call is allowed")
                    tools = {tool.name: tool for tool in request.tools}
                    for call in response.tool_calls:
                        tools[call.name].parameters.model_validate(call.arguments)
                usage.provider, usage.model = response.provider, response.model
                usage.fallback |= name != primary
                usage.attempts.append(ProviderAttempt(stage=request.stage, provider=name, status="ok"))
                return response
            except Exception as error:
                status = getattr(error, "status_code", None) or getattr(error, "code", None)
                detail = type(error).__name__
                if isinstance(status, int):
                    detail += f" ({status})"
                usage.attempts.append(ProviderAttempt(
                    stage=request.stage, provider=name, status="failed", detail=detail,
                ))
        raise ProviderUnavailable("All configured providers failed")

    def _account(self, usage: Usage, response: LLMResponse) -> None:
        usage.prompt += response.prompt_tokens
        usage.completion += response.completion_tokens
        rate = self.settings.rate(response.provider, response.model)
        if rate is None:
            usage.priced = False
        else:
            usage.cost += (response.prompt_tokens * rate[0] + response.completion_tokens * rate[1]) / 1_000_000
