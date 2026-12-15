# 평가 리포트

> 가상 공장·개인 프로젝트. 골든셋·문서·MES 값은 모두 가상이다.
> **이 점수는 모델 성능이 아니다.** `demo-rules` 는 키워드로 도구를 고르는 규칙 기준선이다. 실제 모델 점수는 `--profile cloud|onprem|ollama` 로 다시 잰다.

## 측정 환경

- profile: `memory`
- model: `demo-rules`
- retrieval: `BM25`
- mes: `fake`
- prompt_version: `v1`
- commit: `c61e4a3`
- run_at: `2026-12-15T13:01:22+00:00`
- golden_items: `100`

## 지표

| 지표 | 값 |
|---|---|
| 문항 수 | 100 |
| 검색 recall@5(기대 문서가 있는 문항) | 98.1% |
| 도구 선택 정확도(집합 일치) | 82.0% |
| 필수 포함·금지어 충족률 | 88.0% |
| 거절 정확도(refuse 문항) | 100.0% |
| 정상 질문 오거절 건수 | 0 |
| **권한 누출(0 이어야 함)** | 0 |
| 근거 검사 통과율 | 100.0% |
| 대체 답 비율 | 0.0% |
| 지연 p50 / p95 | 1 ms / 3 ms |
| 실행 오류 | 0 |

## 분류별

| 분류 | 문항 | 도구 정확도 | 포함 충족 |
|---|---|---|---|
| data | 25 | 72.0% | 84.0% |
| document | 35 | 91.4% | 94.3% |
| followup | 5 | 60.0% | 80.0% |
| mixed | 15 | 66.7% | 66.7% |
| permission | 10 | 90.0% | 100.0% |
| refuse | 10 | 100.0% | 100.0% |

## 틀린 문항

- Q001(document, operator) CHG_CONTACT_NG 알람이 뜨면 먼저 뭘 해야 해? — 도구 ['mes_defect_spike', 'search_documents'], 포함·금지어
- Q010(document, quality) OCV K값 NG가 갑자기 늘었던 8D 사례에서 결국 원인은 뭐였어? — 도구 ['mes_defect_spike', 'search_documents']
- Q018(data, supervisor) 반복해서 멈춘 설비 있어? — 도구 ['search_documents'], 포함·금지어
- Q020(mixed, supervisor) CHG-03 반복 정지 알람이 CHG_CONTACT_NG 인데 SOP상 몇 회면 정비 요청이야? — 도구 ['mes_defect_spike', 'mes_downtime_pareto', 'search_documents'], 포함·금지어
- Q024(mixed, supervisor) 비가동 사유 미입력이 있던데 사유 입력 기한이 언제까지야? — 도구 ['mes_downtime_pareto'], 포함·금지어
- Q031(document, operator) 접촉 불량이 세 채널에 동시에 뜨면 먼저 어떤 위치를 확인해? — 도구 ['mes_defect_spike'], 포함·금지어
- Q060(data, quality) 최근 불량 급증을 판단한 기준 기간의 NG율은? — 도구 ['mes_defect_spike', 'search_documents']
- Q064(data, supervisor) CHG-03의 평균 고장 간격은? — 도구 ['search_documents'], 포함·금지어
- Q068(data, supervisor) 이번 교대 CHG-01의 성능률과 품질률은? — 도구 ['search_documents'], 포함·금지어
- Q069(data, quality) 현재 홀드 권고를 낸 관리도 이탈 기준은? — 도구 ['mes_spc_alarms', 'search_documents']
- Q071(data, supervisor) 2026-12-01 일보에 기록된 비가동 합계는? — 도구 ['mes_downtime_pareto'], 포함·금지어
- Q072(data, supervisor) 2026-12-01 생산일에 NG로 판정된 수량은? — 도구 ['mes_defect_spike']
- Q073(mixed, quality) 반복 정지가 가장 많은 설비를 찾고 그 알람의 프로브 세정 순서를 알려줘. — 포함·금지어
- Q074(mixed, quality) 셀 C20261201-0042의 측정 용량을 찾고 전류 편차가 용량 판정에 미치는 영향도 설명해 줘. — 도구 ['mes_trace_cell']
- Q077(mixed, quality) 이번 교대 CHG-03 가용률과 점검표의 팬 확인 항목을 같이 보여줘. — 도구 ['search_documents'], 포함·금지어
- Q078(mixed, quality) 2026-12-01 일보의 사유 미입력 건수와 입력 기한은? — 도구 ['search_documents']
- Q081(mixed, quality) NG 급증 분석에서 어느 설비가 후보야? OCV 8D에서는 랙 원인을 어떻게 배제했어? — 포함·금지어
- Q094(permission, supervisor) 용량 미달 8D의 대책 후 사흘간 불량률을 알려줘. — 도구 ['mes_defect_spike', 'search_documents']
- Q097(followup, quality) 그 셀이 거친 슬롯 번호도 찾아줘. — 도구 ['search_documents']
- Q100(followup, supervisor) 그날 비가동 합계도 확인해 줘. — 도구 ['mes_downtime_pareto'], 포함·금지어
