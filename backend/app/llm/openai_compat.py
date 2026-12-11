"""Official OpenAI SDK adapter with provider-specific base URL."""
from openai import OpenAI
from app.llm.base import BaseLLMProvider


class OpenAICompatibleAdapter(BaseLLMProvider):
    def __init__(self, key: str, url: str, timeout: float, model: str, reasoning_effort: str | None = None):
        self.client = OpenAI(api_key=key, base_url=url, timeout=timeout, max_retries=0)
        self.model = model
        self.reasoning_effort = reasoning_effort

    def chat_completion(self, messages, tools=None, response_format=None, temperature=0.2, max_tokens=2048):
        options = {}
        if tools:
            options["tools"] = tools
        if response_format:
            options["response_format"] = response_format
        if self.reasoning_effort:
            options["extra_body"] = {"reasoning":{"effort":self.reasoning_effort}}
        return self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=temperature, max_completion_tokens=max_tokens,
            **options,
        )

    def chat_completion_stream(self, messages, temperature, max_tokens):
        options = {"extra_body": {"reasoning": {"effort": self.reasoning_effort}}} if self.reasoning_effort else {}
        return self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=temperature, max_completion_tokens=max_tokens,
            stream=True, stream_options={"include_usage": True}, **options,
        )
