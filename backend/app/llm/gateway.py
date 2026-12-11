"""Gateway for tools and structured replies over the official OpenAI SDK."""
import json
import re
from dataclasses import dataclass, field
from time import perf_counter

from pydantic import ValidationError

from app.config import Config, Runtime, PRICES
from app.llm.mock_provider import MockProvider
from app.llm.openai_compat import OpenAICompatibleAdapter


@dataclass
class Usage:
    provider: str = "mock"
    model: str = "mock-crm"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    attempts: list[dict] = field(default_factory=list)


class GatewayError(RuntimeError):
    pass


class Gateway:
    def __init__(self, config: Config):
        self.config = config
        self.mock = MockProvider()

    def run(self, stage, data, runtime: Runtime, usage: Usage, override=None, *, tools=None, schema=None):
        for provider in self._chain(runtime, override):
            if provider == "mock":
                usage.provider, usage.model = "mock", "mock-crm"
                usage.attempts.append({"stage":stage,"provider":provider,"status":"ok"})
                return self.mock.run(stage, data, tools or {})
            try:
                key, url, candidates = self.config.provider(provider)
            except KeyError:
                continue
            if not key:
                usage.attempts.append({"stage":stage,"provider":provider,"status":"missing_key"})
                continue
            definitions = [{"type":"function","function":{"name":name,"parameters":definition.model_json_schema()}}
                           for name, definition in (tools or {}).items()]
            for model in candidates:
                effort = self.config.openrouter_reasoning_effort if provider.startswith("openrouter") else None
                adapter = OpenAICompatibleAdapter(key, url, self.config.llm_ttft_timeout_seconds, model, effort)
                messages = [{"role":"system","content":data["instructions"]},
                            {"role":"user","content":json.dumps({k:v for k,v in data.items()
                             if k not in {"instructions", "fallback_answer"}},ensure_ascii=False)}]
                with adapter.client:
                    for attempt in range(2):
                        trace = {"stage":stage, "provider":provider, "model":model}
                        usage.attempts.append(trace)
                        started = perf_counter()
                        try:
                            result = adapter.chat_completion(messages, tools=definitions,
                                response_format={"type":"json_object"} if schema else None,
                                temperature=runtime.temperature, max_tokens=runtime.max_output_tokens)
                            if result.usage:
                                p, c = result.usage.prompt_tokens, result.usage.completion_tokens
                                usage.prompt_tokens += p
                                usage.completion_tokens += c
                                rates = PRICES.get(model, (0,0))
                                usage.estimated_cost_usd += (p*rates[0]+c*rates[1])/1_000_000
                            msg = result.choices[0].message
                            if tools:
                                calls = msg.tool_calls or []
                                if len(calls) > 1:
                                    raise ValueError("Expected at most one call")
                                if not calls:
                                    output = None
                                else:
                                    name = calls[0].function.name
                                    output = (name, tools[name].model_validate_json(calls[0].function.arguments).model_dump())
                            elif schema:
                                cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", msg.content or "", flags=re.I)
                                output = schema.model_validate_json(cleaned).model_dump()
                            else:
                                output = msg.content or ""
                            usage.provider, usage.model = provider, result.model or model
                            trace["status"] = "ok"
                            return output
                        except (ValidationError, ValueError, KeyError, IndexError) as exc:
                            trace["status"] = type(exc).__name__
                            if not attempt:
                                messages.append({"role":"user","content":"Phản hồi sai hợp đồng. Hãy thử lại đúng schema."})
                        except Exception as exc:
                            trace["status"] = type(exc).__name__
                            break
                        finally:
                            trace["latency_ms"] = round((perf_counter() - started) * 1000, 2)
        raise GatewayError("Không có provider khả dụng")

    def _chain(self, runtime, override):
        chain = [override or runtime.default_provider]
        if runtime.auto_fallback:
            chain.extend(self.config.llm_provider_chain.split(","))
            chain.append("mock")
        normalized = ("nvidia" if name.strip() in ("nim", "nvidia_nim") else name.strip() for name in chain)
        return dict.fromkeys(name for name in normalized if name)

    def stream_answer(self, data, runtime, usage, override=None):
        messages = [{"role": "system", "content": data["instructions"]}, {
            "role": "user", "content": json.dumps(
                {key: value for key, value in data.items()
                 if key not in {"instructions", "fallback_answer"}}, ensure_ascii=False,
            ),
        }]
        for provider in self._chain(runtime, override):
            if provider == "mock":
                usage.provider, usage.model = "mock", "mock-crm"
                usage.attempts.append({"stage": "synthesize", "provider": "mock", "status": "ok"})
                yield from self.mock.stream(data, self.config.mock_stream_delay_seconds)
                return
            try:
                key, url, candidates = self.config.provider(provider)
            except KeyError:
                continue
            if not key:
                continue
            for model in candidates:
                effort = self.config.openrouter_reasoning_effort if provider.startswith("openrouter") else None
                adapter = OpenAICompatibleAdapter(key, url, self.config.llm_ttft_timeout_seconds, model, effort)
                trace = {"stage":"synthesize", "provider":provider, "model":model}
                usage.attempts.append(trace)
                started = perf_counter()
                emitted = False
                try:
                    with adapter.client, adapter.chat_completion_stream(
                        messages, runtime.temperature, runtime.max_output_tokens,
                    ) as stream:
                        for chunk in stream:
                            if chunk.usage:
                                prompt, completion = chunk.usage.prompt_tokens, chunk.usage.completion_tokens
                                usage.prompt_tokens += prompt
                                usage.completion_tokens += completion
                                input_rate, output_rate = PRICES.get(model, (0, 0))
                                usage.estimated_cost_usd += (prompt * input_rate + completion * output_rate) / 1_000_000
                            for choice in chunk.choices:
                                if choice.delta.content:
                                    emitted = True
                                    usage.provider, usage.model = provider, chunk.model or model
                                    yield choice.delta.content
                    if emitted:
                        trace["status"] = "ok"
                        return
                    trace["status"] = "empty"
                except Exception as exc:
                    trace["status"] = type(exc).__name__
                    if emitted:
                        raise GatewayError("Luồng trả lời bị gián đoạn.") from exc
                finally:
                    trace["latency_ms"] = round((perf_counter() - started) * 1000, 2)
        raise GatewayError("Không có provider khả dụng để tổng hợp.")
