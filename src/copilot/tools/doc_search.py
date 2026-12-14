"""사내 문서 검색 도구. 역할은 인자로 받지 않고 요청한 사람의 권한(ctx)에서 온다."""

from collections.abc import Sequence
from typing import Any, Protocol

from copilot.llm.types import ToolSpec
from copilot.rag.hybrid import SearchHit
from copilot.tools.base import Evidence, ToolContext, ToolResult


class Retriever(Protocol):
    async def search(self, query: str, roles: Sequence[str], top_k: int = 5) -> list[SearchHit]: ...


def doc_evidence_id(chunk_id: str) -> str:
    return f"doc:{chunk_id.replace('-', '')[:8]}"


class SearchDocumentsTool:
    read_only = True
    spec = ToolSpec(
        name="search_documents",
        description=(
            "사내 문서(SOP·알람 조치 가이드·설비 매뉴얼·8D 품질 보고서·공정 기준서)를 검색한다. "
            "절차·기준값·조치 방법·과거 사례 질문에 쓴다. "
            "알람 코드나 설비 ID 가 있으면 검색어에 그대로 넣는다. "
            "요청한 사람이 볼 권한이 있는 문서만 나온다."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "description": "검색어(자연어, 코드 포함 가능)"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 8, "default": 5},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    )

    def __init__(self, retriever: Retriever) -> None:
        self.retriever = retriever

    async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        hits = await self.retriever.search(args["query"], ctx.roles, top_k=int(args.get("top_k", 5)))
        if not hits:
            return ToolResult(ok=True, content="검색 결과 없음(권한이 없거나 관련 문서가 없음).")
        evidence = [
            Evidence(
                id=doc_evidence_id(h.chunk_id),
                source=f"{h.source_path}#{h.heading_path}",
                text=f"{h.document_title} — {h.heading_path}\n{h.text}",
            )
            for h in hits
        ]
        content = "\n\n".join(f"[{e.id}] {e.text}" for e in evidence)
        return ToolResult(ok=True, content=content, evidence=evidence)
