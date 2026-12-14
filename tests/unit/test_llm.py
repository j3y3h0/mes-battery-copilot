from pathlib import Path

import httpx
import pytest
import respx

from copilot.llm.base import LLMTimeout, ToolCallParseError
from copilot.llm.factory import load_profile
from copilot.llm.fake import FakeLLMClient
from copilot.llm.openai_compat import OpenAICompatClient
from copilot.llm.types import ChatResult


@pytest.mark.parametrize(
    ("content", "arguments", "fallback", "expected"),
    [
        ("일반 답", None, False, False),
        (None, '{"x":1}', False, True),
        ('```json\n{"name":"lookup","arguments":{}}\n```', None, True, True),
        ('{"name":"lookup","arguments":{}}', None, False, False),
        (None, "oops", False, False),
    ],
)
async def test_chat(
    respx_mock: respx.MockRouter, content: str | None, arguments: str | None, fallback: bool, expected: bool
) -> None:
    client = OpenAICompatClient("http://stub/v1", "fake", "test", 1, fallback)
    message = {
        "role": "assistant",
        "content": content,
        "tool_calls": [
            {"id": "abc", "type": "function", "function": {"name": "lookup", "arguments": arguments}}
        ]
        if arguments is not None
        else [],
    }
    respx_mock.post("http://stub/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "1",
                "object": "chat.completion",
                "created": 1,
                "model": "test",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            },
        )
    )
    try:
        if arguments == "oops":
            with pytest.raises(ToolCallParseError):
                await client.chat([])
        else:
            result = await client.chat([])
            assert bool(result.tool_calls) == expected
            if arguments:
                assert result.tool_calls[0].arguments == {"x": 1}
            if not expected:
                assert result.content == content
    finally:
        await client.close()


async def test_timeout(respx_mock: respx.MockRouter) -> None:
    client = OpenAICompatClient("http://stub/v1", "fake", "test", 1, False)
    route = respx_mock.post("http://stub/v1/chat/completions").mock(side_effect=httpx.ReadTimeout("timeout"))
    with pytest.raises(LLMTimeout):
        await client.chat([])
    assert route.call_count == 2
    await client.close()


def test_profiles(monkeypatch: pytest.MonkeyPatch) -> None:
    path = Path("config/providers.yaml")
    with pytest.raises(ValueError, match="없는 프로필"):
        load_profile(path, "unknown")
    monkeypatch.setenv("COPILOT_OLLAMA_MODEL", "local")
    monkeypatch.setenv("COPILOT_EMBED_MODEL", "")
    with pytest.raises(ValueError, match="COPILOT_EMBED_MODEL"):
        load_profile(path, "ollama")
    monkeypatch.setenv("COPILOT_EMBED_MODEL", "embed")
    assert load_profile(path, "ollama").llm.model_dump()["model"] == "local"


async def test_fake() -> None:
    r = ChatResult(
        content="하나", tool_calls=[], finish_reason="stop", model="fake", usage=None, latency_ms=0
    )
    client = FakeLLMClient([r, lambda _: r.model_copy(update={"content": "둘"})])
    assert (await client.chat([])).content == "하나"
    assert "".join([item async for item in client.stream([])]) == "둘"
    assert client.calls == [[], []]


def test_substitute_defaults() -> None:
    from copilot.llm.factory import substitute

    assert substitute("${A:-http://x}/v1", {}) == "http://x/v1"
    assert substitute("${A:-http://x}", {"A": "http://y"}) == "http://y"
    with pytest.raises(ValueError, match="환경변수 누락: B"):
        substitute("${B}", {})
