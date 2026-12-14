import pytest

from copilot.rag.hybrid import rrf_merge
from copilot.rag.keyword import IndexEntry, KeywordIndex
from copilot.rag.tokenize import tokenize


def test_tokenize_keeps_codes_and_drops_particles() -> None:
    tokens = tokenize("CHG_CONTACT_NG 알람이 CHG-03에서 뜨면 프로브를 확인해야 해? RCP-FORM-P60")
    assert {"chg_contact_ng", "chg-03", "rcp-form-p60"} <= set(tokens)
    assert {"알람", "프로브", "확인"} <= set(tokens)
    assert "를" not in tokens
    assert "이" not in tokens


def test_tokenize_empty() -> None:
    assert tokenize("") == []
    assert tokenize("?! ...") == []


def test_rrf_merge_orders_by_reciprocal_rank() -> None:
    merged = rrf_merge([["a", "b", "c"], ["b", "d"]], k=60)
    ids = [x for x, _ in merged]
    assert ids[0] == "b"  # 양쪽 다 상위
    assert set(ids) == {"a", "b", "c", "d"}
    assert merged[0][1] == pytest.approx(1 / 62 + 1 / 61)


def test_rrf_merge_ties_by_id_and_empty() -> None:
    assert [x for x, _ in rrf_merge([["z"], ["a"]])] == ["a", "z"]
    assert rrf_merge([[], []]) == []


def _index() -> KeywordIndex:
    return KeywordIndex(
        [
            IndexEntry("sop", frozenset({"operator", "quality"}), "CHG_CONTACT_NG 프로브 접촉 불량 조치"),
            IndexEntry("8d", frozenset({"quality"}), "CHG-03 용량 미달 8D 근본 원인 프로브"),
            IndexEntry("aging", frozenset({"operator"}), "에이징 온도 기준 AGR_TEMP_DEV"),
        ]
    )


def test_keyword_code_query_ranks_target_first() -> None:
    assert _index().search("CHG_CONTACT_NG 알람", ["operator"], 5)[0][0] == "sop"
    assert _index().search("AGR_TEMP_DEV", ["operator"], 5)[0][0] == "aging"


def test_keyword_respects_roles() -> None:
    index = _index()
    assert "8d" not in {cid for cid, _ in index.search("용량 미달 근본 원인", ["operator"], 5)}
    assert index.search("용량 미달 근본 원인", ["quality"], 5)[0][0] == "8d"
    assert index.search("프로브", [], 5) == []


def test_keyword_empty_index() -> None:
    assert KeywordIndex().search("프로브", ["admin"], 5) == []
    assert len(KeywordIndex()) == 0


def test_query_terms_boost_codes() -> None:
    from copilot.rag.tokenize import query_terms

    terms = query_terms("CHG_CONTACT_NG 확인", code_boost=3)
    assert terms.count("chg_contact_ng") == 3
    assert terms.count("확인") == 1
