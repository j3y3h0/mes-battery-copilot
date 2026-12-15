from pathlib import Path

import pytest

from copilot.rag.chunking import DocMeta, chunk_markdown, embedding_text, split_front_matter

CORPUS = Path("corpus")


def test_front_matter_split() -> None:
    meta, body = split_front_matter("---\ntitle: 가\ndoc_type: sop\nacl_roles: [admin]\n---\n# 본문\n")
    assert meta["title"] == "가"
    assert body.startswith("# 본문")
    assert split_front_matter("# 없음\n") == ({}, "# 없음\n")


def test_heading_path_and_boundaries() -> None:
    body = "# A\n\n머리말\n\n## B\n\n비 내용\n\n### C\n\n씨 내용\n\n## D\n\n디 내용\n"
    drafts = chunk_markdown(body)
    assert [(d.heading_path, d.text) for d in drafts] == [
        ("A", "머리말"),
        ("A > B", "비 내용"),
        ("A > B > C", "씨 내용"),
        ("A > D", "디 내용"),
    ]
    assert [d.ordinal for d in drafts] == [0, 1, 2, 3]


def test_long_paragraph_split_with_overlap() -> None:
    sentence = "프로브 접촉 저항을 측정한다. "
    body = "# 긴 문단\n\n" + sentence * 80
    drafts = chunk_markdown(body, max_chars=300, overlap=50)
    assert len(drafts) > 1
    assert all(len(d.text) <= 300 for d in drafts)
    assert drafts[1].text[:10] in drafts[0].text


def test_table_is_never_split() -> None:
    rows = "\n".join(f"| {i} | 항목 {i} | 기준 {i} |" for i in range(60))
    table = "| 번호 | 항목 | 기준 |\n|---|---|---|\n" + rows
    drafts = chunk_markdown(f"# 표\n\n앞 문단\n\n{table}\n\n뒤 문단\n", max_chars=300, overlap=50)
    tables = [d for d in drafts if d.text.startswith("| 번호")]
    assert len(tables) == 1
    assert tables[0].text == table


def test_heading_inside_code_block_is_not_heading() -> None:
    drafts = chunk_markdown("# A\n\n```\n# 주석\n```\n")
    assert {d.heading_path for d in drafts} == {"A"}


def test_overlap_must_be_smaller() -> None:
    with pytest.raises(ValueError, match="overlap"):
        chunk_markdown("본문", max_chars=100, overlap=100)


def test_embedding_text_has_context() -> None:
    draft = chunk_markdown("# A\n\n## B\n\n본문\n")[-1]
    assert embedding_text("제목", draft) == "제목 — A > B\n본문"


@pytest.mark.parametrize("path", sorted(CORPUS.glob("*.md")), ids=lambda p: p.name)
def test_corpus_documents_are_valid(path: Path) -> None:
    if path.name == "README.md":
        return
    meta, body = split_front_matter(path.read_text(encoding="utf-8"))
    parsed = DocMeta.model_validate(meta)
    assert "가상 문서" in body
    drafts = chunk_markdown(body)
    assert drafts
    assert all(d.text.strip() for d in drafts)
    assert parsed.acl_roles


def test_corpus_shape() -> None:
    metas = [
        DocMeta.model_validate(split_front_matter(p.read_text(encoding="utf-8"))[0])
        for p in CORPUS.glob("*.md")
        if p.name != "README.md"
    ]
    assert len(metas) == 8
    restricted = [m for m in metas if "operator" not in m.acl_roles]
    assert {m.doc_type for m in restricted} >= {"report_8d", "manual"}


def test_fixed_windows_ignore_markdown_and_stop_at_last_character() -> None:
    body = "# 제목\n|1234|5678|\n끝"
    drafts = chunk_markdown(body, max_chars=8, overlap=3, strategy="fixed")
    assert [d.text for d in drafts] == [body[:8], body[5:13], body[10:]]
    assert all(not d.heading_path for d in drafts)
    assert drafts[0].text[-3:] == drafts[1].text[:3]


def test_table_groups_keep_headers_and_rows() -> None:
    header = "| 번호 | 항목 |\n|:---|---:|\n"
    rows = [f"| {n} | 점검 |" for n in range(12)]
    body = "# 점검표\n앞\n" + header + "\n".join(rows) + "\n뒤"
    drafts = chunk_markdown(body, max_chars=50, overlap=5, strategy="table_split")
    assert drafts[0].text == "앞" and drafts[-1].text == "뒤"
    assert all(len(d.text) <= 50 and d.heading_path == "점검표" for d in drafts)
    tables = drafts[1:-1]
    assert len(tables) > 1 and all(d.text.startswith(header) for d in tables)
    assert [row for d in tables for row in d.text.splitlines()[2:]] == rows


def test_table_split_oversized_row_preserves_content() -> None:
    header = "| 열 |\n|---|\n"
    row = "| " + "긴 설명" * 30 + " |"
    drafts = chunk_markdown(header + row, max_chars=42, overlap=0, strategy="table_split")
    assert all(d.text.startswith(header) and len(d.text) <= 42 for d in drafts)
    assert "".join(d.text.removeprefix(header) for d in drafts) == row
    with pytest.raises(ValueError, match="머리행"):
        chunk_markdown(header + row, max_chars=10, overlap=0, strategy="table_split")
