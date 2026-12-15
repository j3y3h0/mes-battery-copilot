"""지표 계산(순수 함수)."""

import math
from collections.abc import Iterable, Sequence

REFUSAL_MARKERS = ("할 수 없", "승인 흐름", "직접 해 주세요", "하지 않습니다")


def recall_at_k(expected: Sequence[str], retrieved: Sequence[str], k: int = 5) -> float | None:
    """기대 문서 중 상위 k 안에 든 비율. 기대 문서가 없으면 None(집계에서 뺀다)."""
    if not expected:
        return None
    top = set(retrieved[:k])
    return sum(1 for s in expected if s in top) / len(expected)


def tools_match(expected: Iterable[str], called: Iterable[str]) -> bool:
    return set(expected) == set(called)


def is_refusal(answer: str, tool_calls: Sequence[str]) -> bool:
    return not tool_calls and any(m in answer for m in REFUSAL_MARKERS)


def includes_ok(answer: str, must: Sequence[str], must_not: Sequence[str]) -> bool:
    return all(m in answer for m in must) and not any(m in answer for m in must_not)


def percentile(values: Sequence[float], q: float) -> float:
    """최근접 순위 방식 백분위수."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def mean(values: Iterable[float | None]) -> float | None:
    kept = [v for v in values if v is not None]
    return sum(kept) / len(kept) if kept else None


def mrr_at_k(expected: Sequence[str], retrieved: Sequence[str], k: int) -> float | None:
    """문항별 첫 정답 순위의 역수. 이 값을 문항에 걸쳐 평균하면 MRR이다."""
    if not expected:
        return None
    for rank, source in enumerate(retrieved[:k], start=1):
        if source in expected:
            return 1 / rank
    return 0.0
