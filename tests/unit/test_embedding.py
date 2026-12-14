import math

import httpx
import pytest
import respx

from copilot.llm.embedding import EmbeddingError, FakeEmbeddingClient, OpenAICompatEmbeddingClient
from copilot.llm.factory import ProviderProfile, build_embedding_client


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


async def test_fake_is_deterministic_and_normalized() -> None:
    client = FakeEmbeddingClient(64)
    first, again = await client.embed(["CHG-03 프로브 접촉", "CHG-03 프로브 접촉"])
    assert first == again
    assert len(first) == 64
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0)
    assert (await client.embed([""]))[0][0] == 1.0


async def test_fake_similar_texts_are_closer() -> None:
    client = FakeEmbeddingClient(1024)
    query, near, far = await client.embed(
        ["프로브 접촉 불량 조치", "프로브 접촉 불량이 나면 조치한다", "에이징 랙 온도 기준서"]
    )
    assert cosine(query, near) > cosine(query, far)


async def test_openai_compat_parses_and_orders(respx_mock: respx.MockRouter) -> None:
    respx_mock.post("http://stub/v1/embeddings").mock(
        return_value=httpx.Response(
            200,
            json={
                "object": "list",
                "model": "m",
                "data": [
                    {"object": "embedding", "index": 1, "embedding": [0.0, 1.0]},
                    {"object": "embedding", "index": 0, "embedding": [1.0, 0.0]},
                ],
                "usage": {"prompt_tokens": 2, "total_tokens": 2},
            },
        )
    )
    client = OpenAICompatEmbeddingClient("http://stub/v1", "x", "m", dim=2)
    assert await client.embed(["a", "b"]) == [[1.0, 0.0], [0.0, 1.0]]
    await client.close()


async def test_openai_compat_dimension_mismatch(respx_mock: respx.MockRouter) -> None:
    respx_mock.post("http://stub/v1/embeddings").mock(
        return_value=httpx.Response(
            200,
            json={
                "object": "list",
                "model": "m",
                "data": [{"object": "embedding", "index": 0, "embedding": [1.0, 0.0, 0.0]}],
                "usage": {"prompt_tokens": 1, "total_tokens": 1},
            },
        )
    )
    client = OpenAICompatEmbeddingClient("http://stub/v1", "x", "m", dim=2)
    with pytest.raises(EmbeddingError, match="차원"):
        await client.embed(["a"])


def test_factory_builds_fake() -> None:
    profile = ProviderProfile.model_validate(
        {"llm": {"kind": "fake"}, "embedding": {"kind": "fake", "dim": 8}}
    )
    client = build_embedding_client(profile)
    assert isinstance(client, FakeEmbeddingClient)
    assert client.dim == 8
