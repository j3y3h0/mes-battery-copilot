"""권한 검사를 통과한 검색 후보를 사내 HTTP 서버에서 재정렬한다."""

import logging
from math import isfinite

import httpx

from copilot.config import Settings
from copilot.llm.embedding import EmbeddingClient
from copilot.rag.hybrid import HybridRetriever, NoopReranker, Reranker, SearchHit, SessionFactory

logger = logging.getLogger(__name__)


class HttpReranker:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float,
        top_n: int,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.url = base_url.rstrip("/") + "/rerank"
        self.model = model
        self.timeout_s = timeout_s
        self.top_n = top_n
        self.transport = transport

    async def rerank(self, query: str, hits: list[SearchHit]) -> list[SearchHit]:
        candidates = hits[: self.top_n]
        if len(candidates) < 2:
            return hits
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s, transport=self.transport) as client:
                response = await client.post(
                    self.url,
                    json={"query": query, "texts": [hit.text for hit in candidates], "model": self.model},
                )
                response.raise_for_status()
                rows = response.json()
            if not isinstance(rows, list):
                raise ValueError("점수 목록이 필요합니다")
            scores: dict[int, float] = {}
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("점수 항목 형식 오류")
                index, score = row.get("index"), row.get("score")
                if type(index) is not int:
                    raise ValueError("후보 번호 형식 오류")
                if not 0 <= index < len(candidates):
                    continue
                if isinstance(score, bool) or not isinstance(score, (int, float)):
                    raise ValueError("숫자 점수가 필요합니다")
                if not isfinite(score) or index in scores:
                    raise ValueError("후보 점수 형식 오류")
                scores[index] = score
            if not scores:
                raise ValueError("유효한 점수가 없습니다")
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, OverflowError) as exc:
            logger.warning("리랭크 실패로 기존 검색 순서를 유지합니다 (%s)", type(exc).__name__)
            return hits
        ranked = sorted(scores, key=lambda i: (-scores[i], i))
        return [hits[i] for i in ranked] + [hit for i, hit in enumerate(hits) if i not in scores]


def build_reranker(settings: Settings) -> Reranker:
    if not settings.rerank_base_url:
        return NoopReranker()
    return HttpReranker(settings.rerank_base_url, settings.rerank_model, 3.0, settings.rerank_candidates)


def build_retriever(
    sessions: SessionFactory, embedder: EmbeddingClient, settings: Settings
) -> HybridRetriever:
    return HybridRetriever(
        sessions, embedder, reranker=build_reranker(settings), default_candidates=settings.rerank_candidates
    )
