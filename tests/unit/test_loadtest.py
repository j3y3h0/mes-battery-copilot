from scripts.loadtest import percentiles, summarize


def test_nearest_rank() -> None:
    assert percentiles(list(reversed(range(1, 101)))) == {"p50": 50, "p95": 95, "p99": 99}
    assert percentiles([7.5])["p99"] == 7.5


def test_summary_counts_failures_separately() -> None:
    stats = summarize([10, 20], [3, 6], 2, 2.0)
    assert stats["requests"] == 4 and stats["requests_per_s"] == 2
    assert stats["error_rate"] == 0.5
    assert stats["first_token_ms"] == {"p50": 3, "p95": 6, "p99": 6}
    assert summarize([], [], 1, 1)["latency_ms"] == {"p50": None, "p95": None, "p99": None}
