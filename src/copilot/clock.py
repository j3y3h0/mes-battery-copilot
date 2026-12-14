from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


@dataclass(frozen=True)
class FixedClock:
    value: datetime

    def __post_init__(self) -> None:
        if self.value.utcoffset() is None:
            raise ValueError("시간대가 필요합니다")

    def now(self) -> datetime:
        return self.value
