"""문서 안 상대 링크와 코드 경로가 실제 파일을 가리키는지 검사한다."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md"), *(ROOT / "corpus").glob("README.md")])
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
CODE_LINE = re.compile(r"^- 코드: (.+)$", re.M)
BACKTICK = re.compile(r"`([^`]+)`")
FILE_SUFFIXES = (".py", ".yml", ".yaml", ".toml", ".sh", ".md")


def _strip_code_blocks(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.S)


def _relative_links(text: str) -> list[str]:
    links = []
    for target in LINK.findall(_strip_code_blocks(text)):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        links.append(target.split("#", 1)[0])
    return links


def test_docs_found() -> None:
    names = {p.name for p in DOCS}
    assert {"README.md", "PROGRESS.md", "ARCHITECTURE.md", "DECISIONS.md"} <= names


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_exist(doc: Path) -> None:
    missing = [t for t in _relative_links(doc.read_text(encoding="utf-8")) if not (doc.parent / t).exists()]
    assert missing == [], f"{doc.name}: 없는 링크 {missing}"


def _is_path(token: str) -> bool:
    return "/" in token or token == "Dockerfile" or token.endswith(FILE_SUFFIXES)


def test_adr_code_paths_exist() -> None:
    text = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    missing: list[str] = []
    for line in CODE_LINE.findall(text):
        folder = ""
        for token in filter(_is_path, BACKTICK.findall(line)):
            # `src/copilot/rag/tokenize.py`, `keyword.py` 처럼 앞 경로의 폴더를 이어 쓴 경우
            path = token if "/" in token or (ROOT / token).exists() else f"{folder}/{token}"
            if "/" in path.rstrip("/"):
                folder = path.rstrip("/").rsplit("/", 1)[0]
            if not (ROOT / path).exists():
                missing.append(path)
    assert missing == []


def test_adr_numbers_unique_and_have_code() -> None:
    text = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    sections = re.split(r"^## (ADR-\w+)", text, flags=re.M)[1:]
    numbers = sections[0::2]
    assert len(numbers) == len(set(numbers))
    main = [int(n[4:7]) for n in numbers]
    assert sorted(set(main)) == list(range(1, max(main) + 1))
    for number, body in zip(numbers, sections[1::2], strict=True):
        assert "- 코드:" in body, f"{number} 에 코드 경로가 없다"
