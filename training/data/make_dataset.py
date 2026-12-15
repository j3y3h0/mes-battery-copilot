"""가상 화성 공장 8D 보고서를 서로 겹치지 않는 채팅 JSONL로 만든다."""

import argparse
import json
import random
from itertools import product
from pathlib import Path

SPLITS = {"train": 200, "validation": 50, "test": 50}
CASES = (
    ("CHG", "용량 미달", "접촉 핀 마모", "접촉 핀 교체"),
    ("CHG", "용량 미달", "전류 센서 편차", "전류 센서 교정"),
    ("OCV", "OCV 오판정", "측정 단자 오염", "측정 단자 세척"),
    ("OCV", "OCV 오판정", "기준 전압 편차", "기준 전압 재교정"),
    ("CHG", "온도 경보", "필터 막힘", "흡기 필터 교체"),
    ("CHG", "온도 경보", "냉각 팬 고장", "냉각 팬 교체"),
)
PROMPT = (
    "8D 보고서에서 equipment(설비 ID), defect(불량명), held_cells(홀드 셀 수, 정수), "
    "root_cause(확정 원인), action(영구 대책)을 원문 그대로 추출해 JSON 객체 하나만 출력하세요."
)


def generate(output: Path, seed: int = 42) -> None:
    rng = random.Random(seed)
    cases = list(product(CASES, range(1, 21), range(10, 501)))
    samples = rng.sample(cases, sum(SPLITS.values()))
    output.mkdir(parents=True, exist_ok=True)
    for split, count in SPLITS.items():
        with (output / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
            for _ in range(count):
                (prefix, defect, cause, action), unit, held = samples.pop()
                equipment = f"{prefix}-{unit:02}"
                inspected = held + rng.randint(100, 900)
                issue = rng.choice(
                    [
                        f"{equipment} 검사 셀 {inspected}개 중 {defect} 발생.",
                        f"{defect} 증가 확인. 대상 설비 {equipment}, 검사량 {inspected}셀.",
                    ]
                )
                containment = rng.choice(
                    [
                        f"품질 승인 후 {held}셀 홀드.",
                        f"홀드 수량은 {held}개이며 추가 투입을 중단했다.",
                    ]
                )
                report = (
                    "D1 품질·설비 합동 조사팀\n"
                    f"D2 {issue}\nD3 {containment}\n"
                    f"D4 레시피 변경 가설 기각. 확정 원인: {cause}.\n"
                    f"D5 영구 대책: {action}.\nD6 재검사 {held}개 정상.\n"
                    "D7 일일 점검 항목 추가.\nD8 품질팀 검토 완료."
                )
                target = dict(
                    equipment=equipment, defect=defect, held_cells=held, root_cause=cause, action=action
                )
                messages = [
                    {"role": "system", "content": PROMPT},
                    {"role": "user", "content": report},
                    {"role": "assistant", "content": json.dumps(target, ensure_ascii=False)},
                ]
                stream.write(json.dumps({"messages": messages}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "generated")
    generate(parser.parse_args().output)
