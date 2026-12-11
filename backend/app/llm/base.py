"""Interface for OpenAI-compatible chat transports."""
from typing import Protocol


class BaseLLMProvider(Protocol):
    def chat_completion(self, messages: list[dict], tools: list[dict] | None = None,
                        response_format: dict | None = None, temperature: float = 0.2,
                        max_tokens: int = 2048):
        """Return a provider chat completion."""
