from app.config import Runtime
from app.llm.gateway import Gateway, Usage, GatewayError
from app.schemas import DraftSQL
import pytest
from contextlib import nullcontext
from types import SimpleNamespace
from app.llm import gateway


def test_mock_fallback(client,monkeypatch):
    config=client.app.state.config
    monkeypatch.setattr(type(config),"provider",lambda *args: ("","https://example.test",["unused"]))
    usage=Usage()
    output=Gateway(config).run("sql",{"message":"Tồn kho","instructions":""},Runtime(default_provider="groq"),
                              usage,schema=DraftSQL)
    assert output["sql"].startswith("SELECT")
    assert usage.provider=="mock"
    assert usage.attempts[0]["status"]=="missing_key"
    with pytest.raises(GatewayError):
        Gateway(config).run("sql",{"message":"Tồn kho","instructions":""},
                             Runtime(default_provider="groq",auto_fallback=False),Usage(),schema=DraftSQL)


def test_structured_retry_counts_both_completions(client,monkeypatch):
    config=client.app.state.config
    monkeypatch.setattr(type(config),"provider",lambda *args: ("placeholder","https://example.test",["stub"]))
    requests = []

    class StubAdapter:
        client = nullcontext()

        def __init__(self, *args):
            pass

        def chat_completion(self, messages, **options):
            requests.append(options)
            text = '{"wrong":1}' if len(requests)==1 else '```json\n{"sql":"SELECT 1"}\n```'
            return SimpleNamespace(model="stub",usage=SimpleNamespace(prompt_tokens=3,completion_tokens=2),
                                   choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

    monkeypatch.setattr(gateway,"OpenAICompatibleAdapter",StubAdapter)
    usage=Usage()
    result=Gateway(config).run("sql",{"message":"Tồn kho","instructions":"Trả JSON"},
                                Runtime(default_provider="groq"),usage,schema=DraftSQL)
    assert result == {"sql":"SELECT 1"}
    assert len(requests)==2 and requests[0]["response_format"]=={"type":"json_object"}
    assert usage.prompt_tokens==6 and usage.completion_tokens==4
