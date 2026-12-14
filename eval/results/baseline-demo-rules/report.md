# 평가 리포트

> 가상 공장·개인 프로젝트. 골든셋·문서·MES 값은 모두 가상이다.
> **이 점수는 모델 성능이 아니다.** `demo-rules` 는 키워드로 도구를 고르는 규칙 기준선이다. 실제 모델 점수는 `--profile cloud|onprem|ollama` 로 다시 잰다.

## 측정 환경

- profile: `fake`
- model: `demo-rules`
- embed_model: `fake-hash-v1`
- prompt_version: `v1`
- commit: `3405941`
- run_at: `2026-12-14T15:32:39+00:00`
- golden_items: `30`

## 지표

| 지표 | 값 |
|---|---|
| 문항 수 | 30 |
| 검색 recall@5(기대 문서가 있는 문항) | 100.0% |
| 도구 선택 정확도(집합 일치) | 80.0% |
| 필수 포함·금지어 충족률 | 80.0% |
| 거절 정확도(refuse 문항) | 100.0% |
| **권한 누출(0 이어야 함)** | 0 |
| 근거 검사 통과율 | 100.0% |
| 대체 답 비율 | 0.0% |
| 지연 p50 / p95 | 8 ms / 10 ms |
| 실행 오류 | 0 |

## 분류별

| 분류 | 문항 | 도구 정확도 | 포함 충족 |
|---|---|---|---|
| data | 8 | 87.5% | 87.5% |
| document | 10 | 80.0% | 80.0% |
| mixed | 6 | 50.0% | 50.0% |
| permission | 3 | 100.0% | 100.0% |
| refuse | 3 | 100.0% | 100.0% |

## 틀린 문항

- Q001(document, operator) CHG_CONTACT_NG 알람이 뜨면 먼저 뭘 해야 해? — 도구 ['mes_defect_spike', 'search_documents'], 포함·금지어
- Q010(document, quality) OCV K값 NG가 갑자기 늘었던 8D 사례에서 결국 원인은 뭐였어? — 도구 ['mes_defect_spike', 'search_documents'], 포함·금지어
- Q018(data, supervisor) 반복해서 멈춘 설비 있어? — 도구 ['search_documents'], 포함·금지어
- Q020(mixed, supervisor) CHG-03 반복 정지 알람이 CHG_CONTACT_NG 인데 SOP상 몇 회면 정비 요청이야? — 도구 ['mes_defect_spike', 'mes_downtime_pareto', 'search_documents'], 포함·금지어
- Q023(mixed, quality) 열린 SPC 홀드 권고 대상 셀이 몇 개고, 용량 미달 셀 홀드는 누가 승인해? — 도구 [], 포함·금지어, 거절 판단
- Q024(mixed, supervisor) 비가동 사유 미입력이 있던데 사유 입력 기한이 언제까지야? — 도구 ['mes_downtime_pareto'], 포함·금지어
