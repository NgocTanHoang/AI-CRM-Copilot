"""Provider-agnostic chat contracts."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal, TypeVar

from pydantic import BaseModel

from src.config import ProviderName

Output = TypeVar("Output", bound=BaseModel)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: type[BaseModel]


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, object]


@dataclass(frozen=True)
class LLMRequest:
    stage: Literal["route", "sql", "policy", "answer"]
    instructions: str
    data: dict[str, object]
    tools: tuple[ToolSpec, ...] = ()
    response_schema: type[BaseModel] | None = None

    @property
    def data_json(self) -> str:
        return json.dumps(self.data, ensure_ascii=False)


@dataclass(frozen=True)
class LLMResponse:
    content: str
    tool_calls: tuple[ToolCall, ...]
    prompt_tokens: int
    completion_tokens: int
    model: str
    provider: ProviderName
    latency_ms: float
    structured: BaseModel | None = field(default=None)

    def output(self, schema: type[Output]) -> Output:
        """Return the validated output of a structured provider call."""
        if not isinstance(self.structured, schema):
            raise ValueError("Expected a validated structured response")
        return self.structured


class ProviderUnavailable(RuntimeError):
    """A provider cannot serve this request with the current configuration."""


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, request: LLMRequest) -> LLMResponse:
        """Call the provider and normalize the result."""
