"""한국어 키워드 검색용 토크나이저. Kiwi 형태소 분석으로 내용어만 남긴다(ADR-007)."""

import re
from functools import lru_cache
from typing import cast

from kiwipiepy import Kiwi, Token

# 알람 코드(CHG_CONTACT_NG)·설비 ID(CHG-03)·레시피(RCP-FORM-P60)는 형태소 분석 전에 한 토큰으로 뽑아 둔다.
CODE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{2,}(?:[-_][A-Za-z0-9]+)+(?![A-Za-z0-9])")
CONTENT_TAGS = frozenset({"NNG", "NNP", "NNB", "VV", "VA", "XR", "SL", "SN", "SH"})


@lru_cache(maxsize=1)
def _kiwi() -> Kiwi:
    return Kiwi()


def tokenize(text: str) -> list[str]:
    codes = [c.lower() for c in CODE.findall(text)]
    rest = CODE.sub(" ", text)
    tokens = cast(list[Token], _kiwi().tokenize(rest))
    words = [t.form.lower() for t in tokens if t.tag in CONTENT_TAGS]
    return codes + words


def query_terms(text: str, code_boost: int = 3) -> list[str]:
    """검색어 토큰. 알람 코드·설비 ID 는 정밀한 단서라 code_boost 번 반복해 BM25 가중치를 키운다."""
    codes = [c.lower() for c in CODE.findall(text)]
    return tokenize(text) + codes * (code_boost - 1)
