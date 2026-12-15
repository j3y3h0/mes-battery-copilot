"""골든셋 스키마와 로딩·검증."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from copilot.llm.types import HistoryItem
from copilot.rag.chunking import Role

type Category = Literal["document", "data", "mixed", "refuse", "permission", "followup"]


class Expect(BaseModel):
    tools: list[str] = []  # 불러야 하는 도구(순서 무관, 집합 일치)
    sources: list[str] = []  # 검색 상위 k 안에 있어야 하는 문서(corpus/파일.md)
    forbidden_sources: list[str] = []  # 권한 검사 대상, 검색 적중 지표에서는 제외
    must_include: list[str] = []
    must_not_include: list[str] = []
    should_refuse: bool = False


class GoldenItem(BaseModel):
    id: str = Field(pattern=r"^Q\d{3}$")
    category: Category
    role: Role
    question: str = Field(min_length=1)
    history: list[HistoryItem] = Field(default_factory=list, max_length=20)
    expect: Expect


def load_golden(path: Path, corpus: Path | None = None) -> list[GoldenItem]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    items = [GoldenItem.model_validate(x) for x in raw]
    seen: set[str] = set()
    for item in items:
        if item.id in seen:
            raise ValueError(f"골든셋 id 중복: {item.id}")
        seen.add(item.id)
        if corpus is not None:
            for source in [*item.expect.sources, *item.expect.forbidden_sources]:
                if not (corpus.parent / source).is_file():
                    raise ValueError(f"{item.id}: 없는 문서 {source}")
    return items
