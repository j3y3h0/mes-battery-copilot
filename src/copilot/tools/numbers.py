"""숫자 토큰 추출.

도구 근거와 에이전트 가드레일이 같은 함수를 써야 검사가 성립한다(MES InsightGuard 와 같은 원칙).
"""

import re

# 앞이 글자·숫자·점·하이픈이면 숫자로 보지 않는다: CHG-03, RCP-FORM-P60, D4 의 숫자는 코드의 일부다.
_NUMBER = re.compile(r"(?<![\w.\-])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


def extract_numbers(text: str) -> list[str]:
    """정수·소수·음수·천 단위 쉼표 숫자. 쉼표는 지운다. 퍼센트·단위 기호는 붙이지 않는다."""
    return [m.replace(",", "") for m in _NUMBER.findall(text)]
