"""앱의 단일 이벤트 루프에서 동기적으로 갱신하고 읽는 Prometheus 지표."""

from collections import Counter
from math import inf

from fastapi import Response

from copilot.llm.types import Usage

BUCKETS = (0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, inf)


class ChatMetrics:
    def __init__(self) -> None:
        self.requests: Counter[tuple[str, str]] = Counter()
        self.tools: Counter[tuple[str, bool]] = Counter()
        self.guards: Counter[str] = Counter()
        self.tokens: Counter[str] = Counter()
        self.buckets: Counter[float] = Counter()
        self.seconds = 0.0
        self.fallbacks = 0

    def observe(self, roles: tuple[str, ...], result: str, seconds: float) -> None:
        self.requests["+".join(sorted(roles)), result] += 1
        if result == "fallback":
            self.fallbacks += 1
        self.seconds += seconds
        for limit in BUCKETS:
            if seconds <= limit:
                self.buckets[limit] += 1

    def usage(self, usage: Usage) -> None:
        self.tokens["prompt"] += max(0, usage.prompt_tokens)
        self.tokens["completion"] += max(0, usage.completion_tokens)

    async def scrape(self) -> Response:
        lines = ["# TYPE copilot_chat_requests_total counter"]
        for (role, result), count in sorted(self.requests.items()):
            lines.append(f'copilot_chat_requests_total{{role="{role}",result="{result}"}} {count}')
        duration = "copilot_chat_duration_seconds"
        lines.append(f"# TYPE {duration} histogram")
        for limit in BUCKETS:
            le = "+Inf" if limit == inf else str(limit)
            lines.append(f'{duration}_bucket{{le="{le}"}} {self.buckets[limit]}')
        lines.extend([f"{duration}_sum {self.seconds}", f"{duration}_count {self.requests.total()}"])
        lines.append("# TYPE copilot_tool_calls_total counter")
        for (name, ok), count in sorted(self.tools.items()):
            escaped = name.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            lines.append(f'copilot_tool_calls_total{{tool="{escaped}",ok="{str(ok).lower()}"}} {count}')
        lines.append("# TYPE copilot_guard_failures_total counter")
        for reason, count in sorted(self.guards.items()):
            lines.append(f'copilot_guard_failures_total{{reason="{reason}"}} {count}')
        lines.extend(["# TYPE copilot_fallbacks_total counter", f"copilot_fallbacks_total {self.fallbacks}"])
        lines.append("# TYPE copilot_llm_tokens_total counter")
        for kind, count in sorted(self.tokens.items()):
            lines.append(f'copilot_llm_tokens_total{{kind="{kind}"}} {count}')
        return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4; charset=utf-8")
