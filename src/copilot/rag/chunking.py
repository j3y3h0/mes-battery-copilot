"""마크다운을 제목 경계, 고정 길이 또는 표의 행 묶음으로 나눈다(ADR-006)."""

import re
from dataclasses import dataclass, field
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from copilot.config import ChunkStrategy

type Role = Literal["operator", "supervisor", "quality", "admin"]
type DocType = Literal["sop", "manual", "alarm_guide", "report_8d", "adr", "runbook"]
ROLES: tuple[Role, ...] = ("operator", "supervisor", "quality", "admin")

_FRONT = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")


class DocMeta(BaseModel):
    title: str = Field(min_length=1)
    doc_type: DocType
    acl_roles: list[Role] = Field(min_length=1)
    alarm_codes: list[str] = []
    equipment: list[str] = []
    version: str = "1.0"


@dataclass(frozen=True)
class ChunkDraft:
    ordinal: int
    heading_path: str
    text: str


@dataclass
class _Section:
    heading_path: str
    lines: list[str] = field(default_factory=list)


def split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    match = _FRONT.match(text)
    if not match:
        return {}, text
    meta = yaml.safe_load(match[1]) or {}
    if not isinstance(meta, dict):
        raise ValueError("front matter 는 YAML 객체여야 합니다")
    return meta, text[match.end() :]


def _sections(body: str) -> list[_Section]:
    stack: list[str] = []
    sections = [_Section("")]
    in_code = False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        heading = None if in_code else _HEADING.match(line)
        if heading:
            level = len(heading[1])
            stack = [*stack[: level - 1], heading[2]]
            sections.append(_Section(" > ".join(stack)))
        else:
            sections[-1].lines.append(line)
    return sections


def _blocks(lines: list[str]) -> list[tuple[str, bool]]:
    """빈 줄로 나눈 블록 목록. (텍스트, 표 여부). 표 줄은 빈 줄 없이 붙어 있으면 한 블록."""
    blocks: list[tuple[str, bool]] = []
    current: list[str] = []
    table = False

    def flush() -> None:
        nonlocal current
        if current and any(x.strip() for x in current):
            blocks.append(("\n".join(current).strip("\n"), table))
        current = []

    for line in lines:
        is_table = line.lstrip().startswith("|")
        if not line.strip():
            flush()
            table = False
            continue
        if current and is_table != table:
            flush()
        table = is_table
        current.append(line)
    flush()
    return blocks


def _split_long(text: str, max_chars: int, overlap: int) -> list[str]:
    """긴 문단을 문장 경계 근처에서 자른다. 이어지는 조각은 앞 조각의 끝 overlap 글자로 시작한다."""
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            cut = max(text.rfind(s, start + max_chars // 2, end) for s in (". ", "다. ", "\n", "。"))
            if cut > start:
                end = cut + 1
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [p for p in pieces if p]


def _table_groups(text: str, max_chars: int) -> list[str]:
    """머리행과 구분선을 반복하고 행 순서를 보존한다."""
    lines = text.splitlines()
    if len(text) <= max_chars:
        return [text]
    if len(lines) < 3 or not re.fullmatch(r"(?:\|\s*:?-+:?\s*)+\|?", lines[1].strip()):
        return _split_long(text, max_chars, 0)
    header = "\n".join(lines[:2]) + "\n"
    capacity = max_chars - len(header)
    if capacity < 1:
        raise ValueError("표 머리행과 구분선을 담을 수 있도록 max_chars를 늘리세요")
    groups: list[str] = []
    group = ""
    for row in lines[2:]:
        if group and len(group) + 1 + len(row) > capacity:
            groups.append(header + group)
            group = ""
        # 행 하나가 길이 제한을 넘을 때만 행 내부를 나눈다.
        for start in range(0, len(row), capacity):
            part = row[start : start + capacity]
            if start + capacity < len(row):
                groups.append(header + part)
            else:
                group = f"{group}\n{part}" if group else part
    if group:
        groups.append(header + group)
    return groups


def chunk_markdown(
    body: str, max_chars: int = 800, overlap: int = 100, strategy: ChunkStrategy = "heading"
) -> list[ChunkDraft]:
    if not 0 <= overlap < max_chars:
        raise ValueError("overlap 은 max_chars 보다 작아야 합니다")
    drafts: list[ChunkDraft] = []

    def emit(path: str, text: str) -> None:
        drafts.append(ChunkDraft(len(drafts), path, text))

    if strategy == "fixed":
        for start in range(0, len(body), max_chars - overlap):
            window = body[start : start + max_chars]
            if window.strip():
                emit("", window)
            if start + max_chars >= len(body):
                break
        return drafts
    if strategy not in ("heading", "table_split"):
        raise ValueError(f"지원하지 않는 청킹 전략: {strategy}")

    for section in _sections(body):
        buffer = ""
        for text, is_table in _blocks(section.lines):
            if is_table and strategy == "table_split":
                if buffer:
                    emit(section.heading_path, buffer)
                    buffer = ""
                for group in _table_groups(text, max_chars):
                    emit(section.heading_path, group)
                continue
            if is_table or len(text) <= max_chars:
                if buffer and len(buffer) + 2 + len(text) > max_chars:
                    emit(section.heading_path, buffer)
                    buffer = ""
                if is_table and len(text) > max_chars:
                    emit(section.heading_path, text)
                    continue
                buffer = f"{buffer}\n\n{text}" if buffer else text
                continue
            if buffer:
                emit(section.heading_path, buffer)
                buffer = ""
            for piece in _split_long(text, max_chars, overlap):
                emit(section.heading_path, piece)
        if buffer:
            emit(section.heading_path, buffer)
    return drafts


def embedding_text(title: str, draft: ChunkDraft) -> str:
    """임베딩·키워드 검색에 쓰는 글: 문서 제목과 제목 경로를 앞에 붙여 맥락을 준다."""
    head = f"{title} — {draft.heading_path}" if draft.heading_path else title
    return f"{head}\n{draft.text}"
