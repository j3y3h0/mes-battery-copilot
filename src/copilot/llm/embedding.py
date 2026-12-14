"""임베딩 클라이언트. LLM 과 같이 OpenAI 호환 HTTP API 하나로 클라우드·TEI·Ollama 를 다룬다."""

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Protocol

from openai import AsyncOpenAI

from copilot.llm.base import LLMError
from copilot.llm.openai_compat import request

BATCH_SIZE = 32
_TOKEN = re.compile(r"[A-Za-z]+(?:[-_][A-Za-z0-9]+)+|[0-9]+(?:\.[0-9]+)?|\w+")


class EmbeddingError(LLMError):
    pass


class EmbeddingClient(Protocol):
    model: str
    dim: int

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...
    async def close(self) -> None: ...


class OpenAICompatEmbeddingClient:
    def __init__(self, base_url: str, api_key: str, model: str, dim: int, timeout_s: float = 60) -> None:
        self.sdk = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout_s, max_retries=0)
        self.model = model
        self.dim = dim

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = list(texts[start : start + BATCH_SIZE])
            reply = await request(lambda b=batch: self.sdk.embeddings.create(model=self.model, input=b))
            for item in sorted(reply.data, key=lambda d: d.index):
                if len(item.embedding) != self.dim:
                    raise EmbeddingError(
                        f"임베딩 차원 불일치: 설정 {self.dim}, 응답 {len(item.embedding)}. "
                        "모델이 바뀌었으면 COPILOT_EMBED_DIM·마이그레이션·재적재를 함께 바꾸세요"
                    )
                vectors.append(list(item.embedding))
        return vectors

    async def close(self) -> None:
        await self.sdk.close()


def _features(text: str) -> list[str]:
    """단어와 단어 안의 글자 2-gram. 조사가 붙은 한국어 단어끼리도 겹치게 한다."""
    features: list[str] = []
    for token in _TOKEN.findall(text.lower()):
        features.append(f"w:{token}")
        features.extend(f"b:{token[i : i + 2]}" for i in range(len(token) - 1))
    return features


class FakeEmbeddingClient:
    """해시 기반 결정적 임베딩. 같은 텍스트는 같은 벡터, 겹치는 말이 많을수록 가깝다. 의미 이해는 없다."""

    model = "fake-hash-v1"

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def vector(self, text: str) -> list[float]:
        values = [0.0] * self.dim
        for feature in _features(text):
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            weight = 1.0 if feature.startswith("w:") else 0.5
            values[index] += weight if digest[4] & 1 else -weight
        norm = math.sqrt(sum(v * v for v in values))
        if norm == 0:
            values[0] = 1.0
            return values
        return [v / norm for v in values]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.vector(t) for t in texts]

    async def close(self) -> None:
        pass
