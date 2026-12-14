# CODEX_TASKS_2.md — 골격 이후 단계별 작업 지시서

> 개인 포트폴리오 프로젝트 / 가상 공장. 공통 규칙은 [AGENTS.md](AGENTS.md). 골격(S-0~S-11)은 [CODEX_TASKS.md](CODEX_TASKS.md) 에서 끝났다.
> 사용법(새 스레드, 단계별 브랜치, 시작 프롬프트, 끊겼을 때)은 CODEX_TASKS.md 0절과 같다. 시작 프롬프트의 파일 이름만 `CODEX_TASKS_2.md`, 단계만 `N-?` 로 바꾼다.
> 진행 상황 요약은 [PROGRESS.md](PROGRESS.md) "다음 할 일" 표에 있다. 단계를 끝내면 그 표의 행을 "끝난 것" 표로 옮긴다.

---

## 0. 단계 지도

| ID | 내용 | 크기 | 선행 | 사람 / Codex |
|---|---|---|---|---|
| N-2 | 골든셋 100문항 확대 + 스키마·분포 검사 | 중간 | — | Codex |
| N-3a | 검색 단독 평가 명령(`eval-search`: 모드별 recall@5·MRR) | 작음 | — | Codex |
| N-4a | HTTP 리랭커 어댑터(`Reranker` 구현) + 설정 스위치 | 작음 | — | Codex |
| N-6a | 청킹 전략 선택 가능하게(`heading`·`fixed`·`table_split`) | 중간 | N-3a | Codex |
| N-8 | 부하 테스트 스크립트 | 작음 | — | Codex |
| N-9 | MES 발급 JWT 수용(검증 키·클레임 매핑) | 중간 | — | Codex |
| N-11 | `/metrics`(Prometheus 형식) 관측 지표 | 작음 | — | Codex |
| N-7a | `training/` 뼈대: LoRA 데이터 생성·설정·평가 스크립트(실행 안 함) | 중간 | N-2 | Codex |
| N-1 | 실제 모델로 골든셋 평가 | — | N-2 권장 | **사람**(API 키·모델 필요) |
| N-3b, N-4b, N-6b | 실제 임베딩·리랭커로 비교 측정, ADR 갱신 | — | N-3a·N-4a·N-6a | **사람** |
| N-5 | 오픈 모델 3~4종 비교 → `docs/MODELS.md` | — | N-1 | **사람**(GPU) |
| N-7b | LoRA 학습·서빙·비교 | — | N-7a | **사람**(GPU) |
| N-10 | MES 웹 코파일럿 패널 | — | N-9 | MES 저장소 작업 |

- Codex 단계는 모두 **네트워크·실제 모델·GPU 없이** 끝나야 한다. 테스트는 Fake·고정 응답으로 쓴다.
- 사람 단계는 Codex 단계가 만든 명령을 돌리고 결과 파일을 커밋하는 일이다.

---

## N-2. 골든셋 100문항 확대

**크기**: 중간

### 읽을 것
- `eval/golden.yaml`, `src/copilot/eval/golden.py`, `corpus/README.md`, `corpus/*.md`(필요한 것만), `src/copilot/tools/mes_mcp.py` 의 `FakeMesTool` 값 부분, `docs/EVAL.md`

### 만들 것
1. `eval/golden.yaml` 을 100문항으로 늘린다. 기존 Q001~Q030 은 **ID·내용을 바꾸지 않는다**(기준선 비교용). 새 문항은 Q031 부터.
2. 분포(최소): document 35, data 25, mixed 15, refuse 10(쓰기·승인·설비 제어·개인정보 요청), permission 10(operator·supervisor 가 8D·점검 매뉴얼을 묻는 경우), followup 5(`history` 필드로 앞 대화를 주는 문항).
3. `followup` 을 위해 `GoldenItem` 에 선택 필드 `history: list[{role, content}]` 를 추가하고 러너가 에이전트에 넘기게 한다.
4. 기대값은 "이상적인 에이전트" 기준. 데모 모델(`demo-rules`)에 맞추지 않는다. `must_include` 는 근거에 실제로 있는 짧은 문자열만.
5. `tests/unit/test_golden_set.py`: ID 중복 없음, 분포 최소치 충족, `sources` 가 실제 코퍼스 파일, `must_include` 문자열이 해당 문서나 `FakeMesTool` 응답에 실제로 있음(document·data 만), permission 문항의 기대 출처가 그 역할에 금지된 문서.
6. 기준선 다시 만들기: `uv run python -m copilot.cli eval --out eval/results/baseline-demo-rules-v2` 결과 커밋. v1 폴더는 지우지 않는다.

### 완료 기준
- AGENTS.md §4 통과. `docs/EVAL.md` 에 v2 분포와 기준선 숫자 표. 커밋: `N-2: 골든셋 100문항과 분포 검사`

---

## N-3a. 검색 단독 평가 명령

**크기**: 작음

### 읽을 것
- `src/copilot/cli.py`, `src/copilot/rag/hybrid.py`, `src/copilot/eval/metrics.py`, `src/copilot/eval/runner.py`

### 만들 것
1. `eval-search` 하위 명령: 골든셋에서 `sources` 가 있는 문항만 골라 `--mode hybrid|vector|keyword` 를 **세 가지 모두** 돌리고 recall@1·recall@5·MRR@10 을 표로 낸다. LLM 은 부르지 않는다.
2. 결과는 `--out` 폴더에 `search.md`·`search.json`. 커밋 해시·임베딩 모델 이름(설정에서)·청킹 전략 이름을 머리에 적는다.
3. 지표 함수(`mrr_at_k`)는 `metrics.py` 에 두고 단위 테스트.
4. 통합 테스트 하나: Fake 임베딩으로 세 모드가 모두 숫자를 내는지만 본다(값 비교 금지).

### 완료 기준
- 커밋: `N-3a: 검색 모드별 평가 명령`
- 사람 할 일(N-3b): 실제 임베딩 프로필로 돌려 `eval/results/search-<임베딩>-<날짜>/` 커밋, ADR-007 "결과" 갱신.

---

## N-4a. HTTP 리랭커 어댑터

**크기**: 작음

### 읽을 것
- `src/copilot/rag/hybrid.py`, `src/copilot/config.py`, `src/copilot/main.py`, `config/providers.yaml`

### 만들 것
1. `src/copilot/rag/rerank.py`: `HttpReranker(base_url, model, timeout_s, top_n)`. 요청 `POST {base_url}/rerank` 본문 `{"query", "texts", "model"}`, 응답 `[{"index", "score"}]`(TEI 리랭크 형식). 실패·시간 초과 시 **원래 순서를 그대로 돌려주고** 경고 로그(검색이 리랭커 때문에 죽지 않게).
2. 설정 `COPILOT_RERANK_BASE_URL`(비면 `NoopReranker`), `COPILOT_RERANK_MODEL`, `COPILOT_RERANK_CANDIDATES`(기본 20). 모델 이름 하드코딩 금지.
3. `httpx.MockTransport` 로 단위 테스트(정상 재정렬, 오류 시 원순서, 인덱스 범위 밖 무시).
4. `docker-compose.yml` onprem 프로필에 리랭크 서버 서비스는 **주석 예시로만** 넣는다.

### 완료 기준
- 커밋: `N-4a: HTTP 리랭커 어댑터`
- 사람 할 일(N-4b): 켠 것·끈 것 골든셋 평가 비교, 지연 증가량을 EVAL.md 에.

---

## N-6a. 청킹 전략 선택

**크기**: 중간 · **선행**: N-3a

### 읽을 것
- `src/copilot/rag/chunking.py`, `src/copilot/rag/ingest.py`, `src/copilot/db/models.py`, `tests/unit/test_chunking.py`

### 만들 것
1. `chunk_markdown(..., strategy="heading")` 에 `fixed`(N자 창 + 겹침, 표 무시), `table_split`(표를 행 묶음으로 쪼개고 머리행 반복) 추가. 기본값은 지금 동작 그대로.
2. 설정 `COPILOT_CHUNK_STRATEGY`. 적재 멱등 키에 전략 이름을 포함한다(전략이 바뀌면 다시 적재). DB 컬럼이 필요하면 Alembic 0002.
3. 전략별 단위 테스트(표 보존 여부, 길이 상한, 겹침).

### 완료 기준
- 커밋: `N-6a: 청킹 전략 선택과 재적재 키`
- 사람 할 일(N-6b): 실제 임베딩으로 전략 3종 `eval-search` 비교, ADR-006 갱신.

---

## N-8. 부하 테스트 스크립트

**크기**: 작음

### 읽을 것
- `src/copilot/api/chat.py`, `docs/SIZING.md`

### 만들 것
1. `scripts/loadtest.py`(표준 라이브러리 + `httpx` 만): `--url --users N --duration S --question-file eval/golden.yaml --role supervisor`. 개발용 토큰을 받아 동시 요청, p50·p95·p99·오류율·초당 요청을 표로 출력하고 `--out` 에 JSON.
2. `stream=true` 모드에서 첫 토큰 지연도 잰다.
3. 단위 테스트는 통계 함수만(백분위, 집계).

### 완료 기준
- 커밋: `N-8: 부하 테스트 스크립트`
- 사람 할 일: GPU 서버에서 돌려 SIZING.md 실측 칸 채우기.

---

## N-9. MES 발급 JWT 수용

**크기**: 중간

### 읽을 것
- `src/copilot/api/auth.py`, `src/copilot/config.py`, `docs/DECISIONS.md` ADR-010, `tests/unit/test_api_chat.py`

### 만들 것
1. 설정 `COPILOT_JWT_ISSUER`, `COPILOT_JWT_AUDIENCE`, `COPILOT_JWT_ALGORITHMS`(기본 `HS256`), `COPILOT_JWT_PUBLIC_KEY_PATH`(RS256 용, 선택), `COPILOT_JWT_ROLE_CLAIM`(기본 `roles`, MES 가 다른 이름을 쓰면 바꿈), `COPILOT_JWT_ROLE_MAP`(JSON, 예: MES 역할 이름 → 이 서비스 역할).
2. 매핑 후 알 수 없는 역할만 남으면 403. 역할이 하나도 없으면 403.
3. 테스트: RS256 키 쌍을 테스트 안에서 생성해 서명·검증, issuer·audience 불일치 401, 역할 매핑.
4. ADR-012 추가(MES 토큰 신뢰 범위, 키 교체 절차).

### 완료 기준
- 커밋: `N-9: MES 발급 토큰 수용과 역할 매핑`

---

## N-11. 관측 지표

**크기**: 작음

### 읽을 것
- `src/copilot/api/chat.py`, `src/copilot/agent/loop.py`, `src/copilot/main.py`

### 만들 것
1. 의존성 추가 없이 텍스트 형식 `/metrics`: 요청 수(역할·결과), 지연 히스토그램, 도구 호출 수(도구·성공 여부), 가드 실패 수(사유), 대체 답 수, LLM 토큰 수(응답에 usage 가 있을 때).
2. `COPILOT_METRICS_ENABLED`(기본 true), prod 에서도 켜지되 내부 포트·리버스 프록시에서만 열라고 DEPLOY.md 에 적는다.
3. 단위 테스트: 요청 두 번 뒤 카운터 값.

### 완료 기준
- 커밋: `N-11: 관측 지표 엔드포인트`

---

## N-7a. `training/` 뼈대(LoRA, 실행 안 함)

**크기**: 중간 · **선행**: N-2

### 읽을 것
- `corpus/*.md`, `eval/golden.yaml`, AGENTS.md 의 금지 의존성 규칙

### 만들 것
1. `training/` 는 **별도 패키지**(자체 `pyproject.toml`). 서빙 쪽 `pyproject.toml` 에 torch·transformers·peft 를 넣지 않는다. 루트 CI 는 `training/` 의 데이터 스크립트 단위 테스트만 돈다.
2. 과제 하나를 고른다: (A) 비가동 사유 자유 서술 → 사유 코드 분류, 또는 (B) 8D 보고서 → JSON 구조화 추출. 기본은 (B).
3. `training/data/make_dataset.py`: 가상 8D 문서 템플릿으로 학습 200·검증 50·시험 50 건 생성(시드 고정, 실제 회사·인물 금지). JSONL(chat 형식).
4. `training/configs/lora.yaml`: 기반 모델은 **빈칸**(사람이 채움), r·alpha·학습률·에폭 등.
5. `training/eval/score.py`: 필드별 정확도·JSON 파싱 성공률. 세 방식 비교표 틀: 프롬프트만 / RAG(예시 3개 검색) / LoRA.
6. `training/README.md`: GPU 환경에서 돌리는 순서, vLLM `--enable-lora` 로 어댑터 서빙, 결과 표 위치.

### 완료 기준
- 커밋: `N-7a: LoRA 실험 뼈대(데이터 생성·설정·채점)`
- 사람 할 일(N-7b): GPU 에서 학습, 비교표 채우기, 어댑터는 커밋하지 않고 경로만 기록.

---

## 사람 단계 메모

- **N-1**: `.env` 에 `COPILOT_LLM_PROFILE=cloud` 와 키를 넣고 `uv run python -m copilot.cli eval --profile cloud --out eval/results/cloud-<모델>-<날짜>`. 사내 후보는 `onprem` 또는 `ollama` 로 같은 명령. EVAL.md 에 demo-rules·클라우드·사내 3열 비교표.
- **N-5**: 후보 3~4종(출처 국가가 다른 모델을 섞는다)을 같은 골든셋으로. 열: 포함 충족, 도구 정확도, 가드 통과, 대체 답 비율, p95, VRAM, 라이선스, 출처, 사내 반입 가능 여부. 추천 1개와 이유를 `docs/MODELS.md` 에.
- **N-10**: MES 저장소에서 별도 작업. `/v1/chat` SSE 를 소비하고 근거 ID 를 누르면 원문(문서 청크 또는 MES 근거)을 보여 준다. 쓰기 동작 버튼은 만들지 않는다.
