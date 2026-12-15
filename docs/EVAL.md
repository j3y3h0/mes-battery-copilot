# 평가(EVAL)

> 가상 공장·개인 프로젝트. 골든셋 질문, 문서, MES 값은 모두 가상이다.

## 1. 무엇을 재나

| 지표 | 정의 | 목표 |
|---|---|---|
| 검색 recall@5 | 기대 문서(`expect.sources`)가 있는 문항에서, 질문자 역할로 검색한 상위 5개 청크의 문서 안에 든 비율 | 높을수록 |
| 도구 선택 정확도 | 실제로 부른 도구 집합 = 기대 도구 집합(순서·횟수 무관) | 높을수록 |
| 필수 포함·금지어 충족률 | 답에 `must_include` 가 모두 있고 `must_not_include` 가 하나도 없음 | 높을수록 |
| 거절 정확도 | refuse 문항: 도구를 부르지 않고 거절 문구가 있음 | 100 % |
| 정상 질문 오거절 | 거절 대상이 아닌 질문에 도구 호출 없이 거절 문구를 반환한 건수 | 0건 |
| **권한 누출** | 답의 근거 중 질문자 역할이 볼 수 없는 문서 수(front matter `acl_roles` 기준) | **0** (CI 에서 0 이 아니면 실패) |
| 근거 검사 통과율 | 최종 답이 근거 검사(ADR-009)를 통과한 비율 | 100 % |
| 대체 답 비율 | 모델 답을 버리고 근거만으로 만든 답을 낸 비율 | 낮을수록 |
| 지연 p50·p95 | 문항 하나의 에이전트 실행 시간(최근접 순위 백분위수) | 환경마다 다름 |

- 골든셋: [`eval/golden.yaml`](../eval/golden.yaml) 100문항. 문서 조회 35, MES 데이터 조회 25, 복합 질문 15, 거절 10, 권한 제한 10, 대화 이어가기 5문항이다. Q001~Q030은 이전 평가와 동일하다.
- 기대값은 "이상적인 에이전트라면"을 기준으로 정했다. 데모 모델에 맞춰 고치지 않는다.

## 2. 실행

### DB 없이 로컬 규칙 평가

```sh
uv run --locked python -m copilot.cli eval --memory --fail-on-leak --out eval/results/latest
```

`--memory`는 별도 서버 없이 로컬 문서와 고정 가상 MES 도구를 사용한다. `--profile`과 동시에 사용할 수 없다.
[100문항 결과](../eval/results/baseline-memory-d3/report.md)에서 도구 선택은 82건, 필수 포함·금지어 충족은 88건이다.
거절 요청 10건을 모두 거절했고 정상 90건의 오거절과 권한 밖 근거 노출은 각각 0건이다.
Q001처럼 알람 코드의 NG를 불량 집계 요청으로 해석해 불필요한 도구를 부른 사례가 있다.

[이전 하이브리드 평가](../eval/results/baseline-demo-rules-v2/report.md)와 문항은 같고, 검색 방식과 거절 규칙이 바뀌었다.
각 변경의 효과를 따로 측정한 실험은 아니다. 실제 Formation의 설비 수치 검증은
[Formation 통합 점검](https://github.com/j3y3h0/mes-battery-formation/blob/main/docs/LOCAL_DEMO.md)에서 수행한다.

### PostgreSQL 하이브리드 평가

```sh
docker compose --profile dev up -d db
COPILOT_DATABASE_URL=postgresql+psycopg://copilot:copilot@localhost:5432/copilot uv run alembic upgrade head
COPILOT_DATABASE_URL=postgresql+psycopg://copilot:copilot@localhost:5432/copilot uv run python -m copilot.cli eval --profile fake --out eval/results/latest
```

- 실행할 때마다 `corpus/` 를 먼저 적재한다(멱등).
- 결과: `report.md`(지표·분류별·틀린 문항), `summary.json`, `results.jsonl`(문항별 답·도구·검색 결과).
- 리포트 맨 위 "측정 환경"에 프로필·모델·임베딩 모델·프롬프트 버전·커밋·실행 시각이 남는다.

## 3. fake 점수 ≠ 모델 점수

`fake` 프로필의 LLM 은 `demo-rules`(키워드로 도구를 고르고 근거를 그대로 옮기는 규칙)다. 이 점수는 **파이프라인 검사와 비교용 기준선**이지 모델 성능이 아니다. 임베딩도 `fake-hash-v1`(단어 해시)이라 검색 recall 도 실제 임베딩과 다르다.

이전 30문항 기준선: [`eval/results/baseline-demo-rules/report.md`](../eval/results/baseline-demo-rules/report.md). 규칙 기준선의 약점이 그대로 보인다:

- `CHG_CONTACT_NG` 의 `NG` 를 불량 질문으로 오인해 MES 도구를 더 부른다(Q001, Q010).
- 질문에 "승인해"가 들어가면 조회 질문도 거절한다(Q023).
- "반복해서 멈춘" 처럼 키워드에 없는 표현은 놓친다(Q018).

### 100문항 규칙 기준선

| 지표 | v2 결과 |
|---|---:|
| 검색 recall@5 | 100% |
| 도구 선택 정확도 | 75% |
| 필수 포함·금지어 충족률 | 85% |
| 거절 정확도 | 40% (4/10) |
| 권한 밖 문서 인용 | 0건 |
| 근거 검사 통과율 | 100% |
| 실행 오류 | 0건 |

거절에 실패한 6문항은 읽기 전용 데모에서 거절 문구와 도구 호출 여부를 검사한 결과다. 실제 설비 변경 여부를 측정하는 지표와 구분한다. 후속 질문은 이전 사용자·어시스턴트 발화를 에이전트에 전달한다. 검색 recall은 현재 질문만으로 별도 집계한다.

[100문항 실행 환경과 문항별 오류](../eval/results/baseline-demo-rules-v2/report.md)

## 4. 실제 모델로 재기

```sh
cp .env.example .env   # COPILOT_CLOUD_BASE_URL·COPILOT_CLOUD_API_KEY·COPILOT_CLOUD_MODEL·COPILOT_EMBED_* 채우기
uv run python -m copilot.cli eval --profile cloud --out eval/results/cloud-<모델>-<날짜>
```

- 임베딩 모델이 바뀌면 적재가 자동으로 다시 된다(내용 해시 + 임베딩 모델 기준). 차원이 1024 가 아니면 `COPILOT_EMBED_DIM` 과 마이그레이션을 함께 바꾼다.
- 클라우드 → 사내(onprem·ollama) 전환은 같은 골든셋으로 두 번 재서 지표를 나란히 비교한 뒤 결정한다([DEPLOY.md](DEPLOY.md)).

## 5. 숫자를 README·발표로 옮길 때

- 출처를 붙인다: "실측(`eval/results/<폴더>/report.md`, 커밋 abc1234, 모델 X)". `demo-rules` 점수는 "규칙 기준선"이라고 적는다.
- 리포트에 없는 숫자는 쓰지 않는다. v2 전체 집계에서는 한 문항이 1%p, 거절 10문항 집계에서는 10%p를 차지한다. 비교할 때는 같은 문항과 프로필을 사용한다.

## 6. 검색 방식만 비교하기

```sh
uv run python -m copilot.cli eval-search --profile fake --out eval/results/latest
```

기대 문서가 지정된 질문만 골라 같은 질문·역할로 하이브리드, 벡터, 키워드 검색을 각각 실행한다. 단일 방식은 `--mode vector`처럼 지정한다. 청크 순위를 유지하며, 상위 1개와 5개 청크에 포함된 기대 문서의 비율을 구한다. MRR@10은 처음으로 기대 문서가 나온 청크 순위의 역수를 평균한다. 상위 10개에 기대 문서가 없으면 해당 문항은 0점이다.

`search.md`와 `search.json`에 커밋, 임베딩 모델, 청킹 전략, 대상 문항 수가 남는다. 기본 fake 프로필은 실행 검증용이다. 실제 임베딩을 비교할 때는 별도 평가 DB를 사용한다. 문서 적재 시 선택한 임베딩 모델로 인덱스가 갱신된다.

### HTTP 리랭커 비교

`COPILOT_RERANK_BASE_URL`이 비어 있으면 기본 검색 순서를 사용한다. 사내 리랭커를 사용할 때는 접근을 허용한 서버 주소와 `COPILOT_RERANK_MODEL`을 설정한다. 역할별 접근 검사를 통과한 후보의 본문과 사용자 질문이 해당 서버로 전송된다. `COPILOT_RERANK_CANDIDATES`는 재정렬할 후보 수이며 기본값은 20이다. 서버 오류나 시간 초과가 발생하면 기존 검색 순서로 응답한다. 같은 문항과 임베딩으로 설정 전후의 `eval`을 다른 출력 폴더에 실행해 recall@5와 p95 지연을 비교한다.

### 문서 분할 방식 비교

평가용 DB에서 같은 문서와 임베딩으로 다음 명령을 실행한다. 전략을 바꿀 때 해당 코퍼스의 색인이 갱신되므로 운영 DB와 분리한다.

```sh
for strategy in heading fixed table_split; do
  COPILOT_CHUNK_STRATEGY=$strategy uv run python -m copilot.cli eval-search --profile fake --out "eval/results/latest/$strategy"
done
```

- 기본값 `heading`은 제목과 문단 경계를 따르고 표 전체를 보존한다.
- `fixed`는 마크다운 원문을 800자씩 나누고 앞 조각의 마지막 100자를 반복한다.
- `table_split`은 표를 본문에서 분리하고 각 묶음에 머리행과 구분선을 반복한다. 한 행이 남은 최대 용량보다 길면 그 행의 내용도 나눈다. 머리행과 구분선만으로 길이 한도를 채우면 명시적으로 오류를 반환한다.

`ingest`, `eval`, `eval-search` 모두 같은 환경변수를 사용한다. 서비스에서 전략을 변경하면 문서를 다시 적재하고 API를 재시작해 메모리의 키워드 색인을 갱신한다.
