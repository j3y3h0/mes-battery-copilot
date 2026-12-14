"""근거 검사: 답의 숫자는 근거에 있어야 하고, 숫자가 있는 문장은 근거를 인용해야 한다(ADR-009).

MES 의 `InsightGuard.UnsupportedNumbers`(문장의 숫자 ⊂ 근거 값)를 LLM 답 검사로 옮긴 것이다.
"""

import re
from collections.abc import Iterable, Sequence

from pydantic import BaseModel

from copilot.tools.base import Evidence
from copilot.tools.numbers import extract_numbers

CITATION = re.compile(r"\[근거:\s*([^\]]+)\]")
# 숫자로 세지 않는 것: 날짜·시각, 줄 머리의 목록 번호
_IGNORED = [
    re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:\d{2})?)?"),
    re.compile(r"\d{4}년\s*\d{1,2}월\s*\d{1,2}일"),
    re.compile(r"\d{1,2}월\s*\d{1,2}일"),
    re.compile(r"\b\d{1,2}:\d{2}\b"),
    re.compile(r"^\s*(?:[-*]\s*)?\d+[.)](?=\s|$)", re.M),
]
_LIST_MARKER = re.compile(r"(?:[-*]\s*)?\d+[.)]")
# "4. 품질 영향" 처럼 숫자 바로 뒤 마침표에서는 문장을 나누지 않는다(제목 번호·목록 번호).
_SENTENCE_END = re.compile(r"(?<=\D[.!?。])\s+|\n+")


class GuardResult(BaseModel):
    passed: bool
    unsupported_numbers: list[str] = []
    missing_citations: list[str] = []
    unknown_citations: list[str] = []

    def feedback(self) -> str:
        parts = []
        if self.unsupported_numbers:
            parts.append(f"근거에 없는 숫자: {', '.join(self.unsupported_numbers)}")
        if self.missing_citations:
            parts.append("숫자가 있는데 [근거: ...] 가 없는 문장: " + " / ".join(self.missing_citations))
        if self.unknown_citations:
            parts.append(f"없는 근거 ID: {', '.join(self.unknown_citations)}")
        return "; ".join(parts)


def _strip(text: str) -> str:
    text = CITATION.sub(" ", text)
    for pattern in _IGNORED:
        text = pattern.sub(" ", text)
    return text


def countable_numbers(text: str) -> list[str]:
    return extract_numbers(_strip(text))


def sentences(text: str) -> list[str]:
    """문장 나누기. 마침표 뒤에 따로 붙은 [근거: ...] 는 앞 문장에 붙인다."""
    out: list[str] = []
    pending = ""
    for piece in (p.strip() for p in _SENTENCE_END.split(text)):
        if not piece:
            continue
        if _LIST_MARKER.fullmatch(piece):  # "1." 은 다음 조각과 한 문장
            pending = f"{pending}{piece} "
            continue
        piece, pending = pending + piece, ""
        if out and CITATION.fullmatch(piece.rstrip(".")):
            out[-1] = f"{out[-1]} {piece}"
        else:
            out.append(piece)
    if pending:
        out.append(pending.strip())
    return out


def cited_ids(text: str) -> list[str]:
    return [i.strip() for group in CITATION.findall(text) for i in group.split(",") if i.strip()]


def check_answer(answer: str, evidence: Sequence[Evidence], allowed: Iterable[str] = ()) -> GuardResult:
    """allowed: 질문에 사용자가 직접 쓴 숫자처럼 근거 밖이어도 되는 숫자."""
    free = set(allowed)
    known = {n for e in evidence for n in e.numbers} | free
    ids = {e.id for e in evidence}
    unsupported = list(dict.fromkeys(n for n in countable_numbers(answer) if n not in known))
    missing = [s for s in sentences(answer) if set(countable_numbers(s)) - free and not CITATION.search(s)]
    unknown = list(dict.fromkeys(i for i in cited_ids(answer) if i not in ids))
    return GuardResult(
        passed=not (unsupported or missing or unknown),
        unsupported_numbers=unsupported,
        missing_citations=missing,
        unknown_citations=unknown,
    )
