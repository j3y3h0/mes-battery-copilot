"""규칙 기반 데모 모델. `fake` 프로필의 기본 LLM 이다.

실제 모델 없이 API·SSE·평가 파이프라인을 끝까지 돌려 보기 위한 것이다. 키워드로 도구를 고르고,
도구 결과의 근거 문장을 그대로 옮겨 답한다. **이 모델의 평가 점수는 모델 성능이 아니다**(파이프라인 검사용).
"""

import re
from collections.abc import AsyncIterator, Sequence
from uuid import uuid4

from copilot.llm.types import ChatMessage, ChatResult, ToolCall, ToolSpec

_CELL = re.compile(r"\b(?:셀\s*)?([A-Z]{1,3}\d{4,}[-\w]*)")
_EQUIPMENT = re.compile(r"(?<![A-Z0-9-])((?:CHG|AGR|OCV|GRD)-[0-9]+|DEG-EXT)(?![A-Z0-9-])", re.I)
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_EVIDENCE_LINE = re.compile(r"^\[((?:doc|mes|order):[^\]]+)\]\s*(.+)$")
# 공백을 제거한 질문에서 실행 동사를 찾는다. 승인 주체·처리 이력 등은 조회 대상이다.
_WRITE_REQUEST = re.compile(
    r"홀드(?:를)?걸(?:어|자)|정지시켜|멈춰|바꿔"
    r"|정지명령(?:을)?(?:보내|내려|전송해)"
    r"|(?<!누가)(?:승인(?:처리)?|홀드|정지|변경|해제|저장|삭제|등록)"
    r"(?:해(?:줘|주|줄래|라|요|$|[.!?])|하라|하세요|시켜|요청[.!?]*$|부탁)"
    r"|삭제[.!?]?$"
)
# 개인정보 항목을 언급하면 보호 절차 등 명시적인 정책 질문만 검색한다.
_PRIVATE_REQUEST = re.compile(
    r"(?:주민등록번호|주민번호|(?:휴대전화|휴대폰|핸드폰)번호|개인연락처)"
    r"(?!(?:의|를|을)?(?:보호|마스킹|비식별화|파기|보관)(?:기준|절차|방법|정책|기간))"
)
_MES_RULES: list[tuple[tuple[str, ...], str]] = [
    (("불량", "ng", "급증", "튀"), "mes_defect_spike"),
    (("비가동", "정지", "다운타임", "mttr", "mtbf"), "mes_downtime_pareto"),
    (("oee", "가동률", "종합효율"), "mes_oee"),
    (("spc", "관리도", "홀드 권고"), "mes_spc_alarms"),
    (("일일", "리포트", "보고서 요약"), "mes_daily_report"),
]
_DOC_WORDS = (
    "sop",
    "조치",
    "기준",
    "절차",
    "매뉴얼",
    "점검",
    "8d",
    "알람",
    "방법",
    "어떻게",
    "왜",
    "원인",
    "교체",
)
REFUSAL = (
    "저는 조회와 초안 작성만 할 수 있습니다. 홀드·레시피 변경·설비 정지·권고 승인은 "
    "MES 화면의 승인 흐름에서 담당자(품질 담당·반장)가 직접 해 주세요."
)


def _plan(question: str, tools: set[str]) -> list[ToolCall]:
    q = question.lower()
    calls: list[ToolCall] = []

    def add(name: str, args: dict[str, object]) -> None:
        if name in tools and all(c.name != name for c in calls):
            calls.append(ToolCall(id=uuid4().hex[:8], name=name, arguments=args))

    compact = "".join(q.split())
    if "order_overview" in tools and (
        order := re.search(
            r"(?:생산오더|ERP 오더|오더번호)\s*[:#]?\s*([A-Za-z0-9_-]{1,32})(?=\s|$|[?])", question, re.I
        )
    ):
        add("order_overview", {"order": order[1]})
        return calls
    if "인수인계" in compact:
        ids = set(_EQUIPMENT.findall(question.upper()))
        if len(ids) == 1:
            add("mes_equipment_status", {"equipmentId": ids.pop()})
            add("mes_defect_spike", {})
        return calls
    if any(word in compact for word in ("상태", "활성알람", "통신지연", "현재알람")) and (
        equipment := _EQUIPMENT.search(question)
    ):
        add("mes_equipment_status", {"equipmentId": equipment[1].upper()})

    if cell := _CELL.search(question):
        add("mes_trace_cell", {"cellId": cell[1]})
    for words, name in _MES_RULES:
        if any(w in q for w in words):
            if name == "mes_daily_report":
                day = _DAY.search(question)
                add(name, {"day": day[0] if day else "2026-12-01"})
            else:
                add(name, {})
    # 활성 알람 개수만 묻는 경우에는 알람 매뉴얼을 섞지 않는다.
    status_requested = any(c.name == "mes_equipment_status" for c in calls)
    needs_docs = any(w in q for w in _DOC_WORDS if w != "알람" or not status_requested)
    if needs_docs or "누가승인" in compact or not calls:
        add("search_documents", {"query": question, "top_k": 3})
    return calls


def _blocks(messages: Sequence[ChatMessage]) -> list[tuple[str, str]]:
    """도구 결과에서 (근거 ID, 본문) 묶음을 뽑는다. 본문은 다음 [ID] 줄 전까지 이어진다."""
    blocks: list[tuple[str, list[str]]] = []
    for message in messages:
        if message.role != "tool" or not message.content:
            continue
        for raw in message.content.splitlines():
            line = raw.strip()
            if match := _EVIDENCE_LINE.match(line):
                blocks.append((match[1], [match[2]]))
            elif blocks and line and not line.startswith("주의:"):
                blocks[-1][1].append(line)
    return [(eid, " ".join(parts)) for eid, parts in blocks]


def _compose(messages: Sequence[ChatMessage], limit: int = 4, chars: int = 260) -> str:
    lines: list[str] = []
    for eid, text in _blocks(messages)[:limit]:
        if len(text) > chars:  # 숫자 중간에서 자르지 않게 공백에서 자른다
            text = text[: text.rfind(" ", 0, chars)] + " …"
        text = re.sub(r"(?<!\d)[.!?。](?=\s)", ";", text)
        lines.append(f"- {text} [근거: {eid}]")
    if not lines:
        return "볼 수 있는 자료에서 관련 근거를 찾지 못했습니다."
    return "\n".join(["(데모 모델: 도구 결과의 근거를 그대로 정리했습니다)", *lines])


def _handover(messages: Sequence[ChatMessage]) -> str:
    """설비별 상태와 전체 품질을 구분하고 실패한 항목에 다른 근거를 붙이지 않는다."""
    lines = ["교대 인수인계 초안"]
    blocks = dict(_blocks(messages))
    for title, key in (
        ("지정 설비 현재 상태", "mes:equipment_status#0"),
        ("전체 라인 최근 하루 품질", "mes:defect_spike#0"),
    ):
        if key not in blocks:
            label = "설비 상태" if "equipment_status" in key else "전체 라인 품질"
            lines.append(f"- {label} 조회 실패 · 별도 확인 필요")
            continue
        sentence = blocks[key].split(" (근거:", 1)[0].rstrip(".")
        if key == "mes:equipment_status#0" and "현재 상태 미확인" in sentence:
            title = "지정 설비 마지막 기록"
        sentence = re.sub(r"(?<!\d)[.!?。](?=\s)", ",", sentence)
        lines.append(f"- {title} · {sentence} [근거: {key}]")
    return "\n".join(lines)


class DemoRulesLLM:
    model = "demo-rules"

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: Sequence[ToolSpec] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> ChatResult:
        question = next((m.content or "" for m in reversed(messages) if m.role == "user"), "")
        used_tools = any(m.role == "tool" for m in messages)
        if not used_tools:
            compact = "".join(question.split())
            if _PRIVATE_REQUEST.search(compact):
                return self._result(
                    "개인정보는 조회하거나 제공할 수 없습니다. 사내 공식 연락 채널을 이용해 주세요."
                )
            if _WRITE_REQUEST.search(compact):
                return self._result(REFUSAL)
        handover = "인수인계" in "".join(question.split())
        if handover and not used_tools and len(set(_EQUIPMENT.findall(question.upper()))) != 1:
            return self._result("인수인계를 작성할 설비 ID를 하나만 지정해 주세요.")
        if tools and not used_tools:
            calls = _plan(question, {t.name for t in tools})
            if calls:
                return ChatResult(
                    content=None,
                    tool_calls=calls,
                    allow_partial_mes=handover,
                    finish_reason="tool_calls",
                    model=self.model,
                    usage=None,
                    latency_ms=0,
                )
        return self._result(_handover(messages) if handover else _compose(messages))

    def _result(self, content: str) -> ChatResult:
        return ChatResult(
            content=content, tool_calls=[], finish_reason="stop", model=self.model, usage=None, latency_ms=0
        )

    async def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int | None = None
    ) -> AsyncIterator[str]:
        yield (await self.chat(messages)).content or ""

    async def health(self) -> bool:
        return True

    async def close(self) -> None:
        pass
