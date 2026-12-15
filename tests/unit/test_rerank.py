import json
import logging

import httpx
import pytest

from copilot.config import Settings
from copilot.rag.hybrid import NoopReranker, SearchHit
from copilot.rag.rerank import HttpReranker, build_reranker


def hits() -> list[SearchHit]:
    return [SearchHit(str(i), "", "", "", "", str(i), 0.0, None, None) for i in range(4)]


async def test_rerank_limits_payload_and_preserves_unscored_hits() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.path == "/service/rerank"
        assert json.loads(request.content) == {"model": "test", "texts": ["0", "1", "2"], "query": "질문"}
        return httpx.Response(
            200, json=[{"index": 1, "score": 0.4}, {"index": 3, "score": 9}, {"index": 2, "score": 0.8}]
        )

    reranker = HttpReranker(
        "https://example.test/service/", "test", 1, 3, transport=httpx.MockTransport(respond)
    )
    assert [h.chunk_id for h in await reranker.rerank("질문", hits())] == ["2", "1", "0", "3"]


@pytest.mark.parametrize("error", ["timeout", "http", "malformed"])
async def test_rerank_failure_preserves_order(error: str, caplog: pytest.LogCaptureFixture) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        if error == "timeout":
            raise httpx.ReadTimeout("읽기 시간 초과", request=request)
        return httpx.Response(503 if error == "http" else 200, json={"invalid": True})

    original = hits()
    reranker = HttpReranker("https://example.test", "test", 1, 3, transport=httpx.MockTransport(fail))
    with caplog.at_level(logging.WARNING):
        assert await reranker.rerank("질문", original) == original
    assert "기존 검색 순서" in caplog.text


def test_rerank_config(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(build_reranker(Settings(rerank_base_url="")), NoopReranker)
    monkeypatch.setenv("COPILOT_RERANK_BASE_URL", "https://example.test")
    monkeypatch.setenv("COPILOT_RERANK_CANDIDATES", "7")
    reranker = build_reranker(Settings())
    assert isinstance(reranker, HttpReranker) and reranker.top_n == 7
