import json
from pathlib import Path

import pytest

from training.data.make_dataset import generate
from training.eval.score import FIELDS, score


def test_reproducible_disjoint_splits(tmp_path: Path) -> None:
    generate(tmp_path)
    generate(tmp_path / "repeat")
    seen: set[str] = set()
    for split, count in (("train", 200), ("validation", 50), ("test", 50)):
        path = tmp_path / f"{split}.jsonl"
        assert path.read_bytes() == (tmp_path / "repeat" / path.name).read_bytes()
        rows = path.read_text(encoding="utf-8").splitlines()
        assert len(rows) == count
        for row in rows:
            messages = json.loads(row)["messages"]
            assert [m["role"] for m in messages] == ["system", "user", "assistant"]
            target = messages[-1]["content"]
            assert target not in seen
            seen.add(target)
            fields = json.loads(target)
            assert set(fields) == set(FIELDS)
            assert isinstance(fields["held_cells"], int)
            assert all(str(v) in messages[1]["content"] for v in fields.values())


def test_score_invalid_partial_and_missing_rows(tmp_path: Path) -> None:
    generate(tmp_path)
    gold = tmp_path / "test.jsonl"
    outputs = tmp_path / "responses.jsonl"
    raw = [
        json.loads(line)["messages"][-1]["content"] for line in gold.read_text(encoding="utf-8").splitlines()
    ]
    raw[:4] = ["오류", "[]", '{"x":NaN}', json.dumps({**json.loads(raw[3]), "held_cells": "10"})]
    outputs.write_text("".join(json.dumps({"response": r}) + "\n" for r in raw), encoding="utf-8")
    result = score(gold, outputs)
    assert result["json_object_rate"] == result["equipment"] == 47 / 50
    assert result["held_cells"] == 46 / 50
    outputs.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="zip"):
        score(gold, outputs)
