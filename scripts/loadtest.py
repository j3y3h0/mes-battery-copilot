"""개발 서버에서 동시 사용자별로 한 요청씩 보내 응답 지연을 측정한다."""

import argparse
import asyncio
import json
import math
from itertools import cycle
from pathlib import Path
from time import perf_counter

import httpx


def percentiles(samples: list[float]) -> dict[str, float | None]:
    ordered = sorted(samples)
    return {
        f"p{p}": round(ordered[math.ceil(len(ordered) * p / 100) - 1], 2) if ordered else None
        for p in (50, 95, 99)
    }


def summarize(times: list[float], tokens: list[float], errors: int, elapsed: float) -> dict[str, object]:
    total = len(times) + errors
    return {
        "requests": total,
        "errors": errors,
        "error_rate": errors / total if total else None,
        "elapsed_s": round(elapsed, 3),
        "requests_per_s": round(total / elapsed, 3),
        "latency_ms": percentiles(times),
        "first_token_ms": percentiles(tokens),
    }


def questions(path: Path) -> list[str]:
    """저장소 골든셋의 한 줄짜리 큰따옴표 질문을 읽는다."""
    texts = [
        json.loads(line.partition(":")[2])
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("question:")
    ]
    if not texts or not all(isinstance(q, str) and q.strip() for q in texts):
        raise ValueError("골든셋 question 필드를 확인하세요")
    return texts


async def chat(client: httpx.AsyncClient, question: str, stream: bool, start: float) -> float | None:
    body = {"question": question, "stream": stream}
    if not stream:
        response = await client.post("/v1/chat", json=body)
        response.raise_for_status()
        if not response.json().get("answer"):
            raise ValueError("빈 답변")
        return None

    first = None
    event = ""
    async with client.stream("POST", "/v1/chat", json=body) as response:
        response.raise_for_status()
        async for line in response.aiter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
                if event == "error":
                    raise ValueError("서버 오류 이벤트")
                if event == "token" and first is None and data.get("text"):
                    first = (perf_counter() - start) * 1000
                if event == "done" and first is not None and data.get("answer"):
                    return first
    raise ValueError("스트리밍 응답 중단")


async def run(args: argparse.Namespace, texts: list[str]) -> dict[str, object]:
    times: list[float] = []
    tokens: list[float] = []
    errors = 0
    queue = cycle(texts)
    async with httpx.AsyncClient(base_url=args.url, timeout=60) as client:
        auth = await client.post("/v1/dev/token", json={"user_id": "loadtest", "roles": [args.role]})
        auth.raise_for_status()
        client.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
        begin = perf_counter()

        async def worker() -> None:
            nonlocal errors
            while perf_counter() - begin < args.duration:
                start = perf_counter()
                try:
                    first = await chat(client, next(queue), args.stream, start)
                except (httpx.HTTPError, ValueError, AttributeError):
                    errors += 1
                    await asyncio.sleep(0.1)
                    continue
                times.append((perf_counter() - start) * 1000)
                if first is not None:
                    tokens.append(first)

        await asyncio.gather(*(worker() for _ in range(args.users)))
        return summarize(times, tokens, errors, perf_counter() - begin)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--users", type=int, default=1)
    parser.add_argument("--duration", type=float, default=10)
    parser.add_argument("--question-file", type=Path, default=Path("eval/golden.yaml"))
    parser.add_argument("--role", default="supervisor")
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.users < 1 or not math.isfinite(args.duration) or args.duration <= 0:
        parser.error("동시 사용자 수와 실행 시간은 양수여야 합니다")
    stats = asyncio.run(run(args, questions(args.question_file)))
    stats.update(users=args.users, duration_s=args.duration, role=args.role, stream=args.stream)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print("지표 | 값\n---|---")
    for key, value in stats.items():
        if isinstance(value, dict):
            for name, number in value.items():
                if number is not None:
                    print(f"{key} {name} | {number}")
        else:
            print(f"{key} | {value}")
    return int(bool(stats["errors"]) or not stats["requests"])


if __name__ == "__main__":
    raise SystemExit(main())
