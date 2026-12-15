"""시험 순서대로 저장한 모델 원문을 채점한다. 잘못된 응답도 분모에 포함한다."""

import argparse
import json
from pathlib import Path

FIELDS = ("equipment", "defect", "held_cells", "root_cause", "action")


def reject_constant(value: str) -> None:
    raise ValueError(value)


def score(reference: Path, predictions: Path) -> dict[str, float]:
    hits = dict.fromkeys(FIELDS, 0)
    parsed = total = 0
    with reference.open(encoding="utf-8") as gold, predictions.open(encoding="utf-8") as outputs:
        for row, line in zip(gold, outputs, strict=True):
            expected = json.loads(json.loads(row)["messages"][-1]["content"])
            raw = json.loads(line)["response"]
            if not isinstance(raw, str):
                raise ValueError("response는 모델 원문 문자열이어야 합니다.")
            total += 1
            try:
                answer = json.loads(raw, parse_constant=reject_constant)
            except ValueError:
                continue
            if not isinstance(answer, dict):
                continue
            parsed += 1
            for field in FIELDS:
                value = answer.get(field)
                if type(value) is type(expected[field]) and value == expected[field]:
                    hits[field] += 1
    if not total:
        raise ValueError("시험 데이터가 비어 있습니다.")
    return {"json_object_rate": parsed / total, **{key: n / total for key, n in hits.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("predictions", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(args.reference, args.predictions), indent=2))
