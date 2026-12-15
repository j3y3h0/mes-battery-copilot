# mes-battery-copilot

> **가상 공장 · 개인 포트폴리오 프로젝트.** 실제 회사·제품·인물과 관계없다. 모든 문서와 수치는 지어낸 것이다.

가상 2차전지 화성 공정의 [배터리 화성 MES](https://github.com/j3y3h0/mes-battery-formation) 조회 데이터와 사내 절차서를 근거로, 현장 질문에 **근거 ID 를 단 답**을 내는 사내용 AI 코파일럿(FastAPI · RAG · 툴콜 에이전트)이다. 조치 결정과 승인은 사람이 한다.

## 로컬 더미 채팅부터 시작하기

Python 3.12와 uv가 필요하다. 저장소 루트에서 아래 명령을 실행하고 [로컬 채팅](http://127.0.0.1:5810/)을 연다.
처음에는 패키지를 내려받는다. Docker, DB, API 키, 모델 설치, 문서 적재 명령은 필요 없다.

```sh
uv run --locked uvicorn scripts.local_demo:create_demo --factory --host 127.0.0.1 --port 5810
```

1. 품질 담당자로 기본 질문을 전송하고 8D 원문을 펼친다. 작업자로 바꿔 다시 전송하면 해당 보고서가 제외된다.
2. “현재 교대 설비별 OEE 알려줘”를 입력하면 단독 모드에서는 고정된 가상 설비 값을 사용한다.
3. [준비 상태](http://127.0.0.1:5810/readyz)에서 `mode`가 `memory`인지 확인한다. 종료는 Ctrl+C다.

서버는 규칙 기반 모델, 로컬 문서 BM25 검색과 최근 1,000건의 메모리 감사 기록을 사용한다.
재시작하면 기록이 초기화된다. 로컬 데모 설정은 .env를 읽지 않는다. 개발 토큰을 발급하므로 외부에 공개하지 않는다.

**Formation 연동**은 위 단독 서버를 종료한 뒤 두 저장소를 같은 폴더에 나란히 놓고 Formation 루트에서 실행한다.
[실행 방법과 개발 계획](https://github.com/j3y3h0/mes-battery-formation/blob/main/docs/LOCAL_DEMO.md)을 참고한다.

```sh
python scripts/local_demo.py --copilot ../mes-battery-copilot
```

[Formation 웹](http://127.0.0.1:5300/login)에서 로그인하면 MES의 가상 이력을 MCP로 조회한다. 이때 독립 채팅 화면과 개발 토큰 발급은 비활성화된다.

## 무엇을 보여 주나

- **근거 검사**: 답의 숫자는 도구 근거에 있는 숫자만 허용하고, 숫자 문장마다 `[근거: ID]` 를 요구한다. 실패하면 한 번 다시 쓰고, 그래도 안 되면 근거 문장만으로 답한다([ADR-009](docs/DECISIONS.md)).
- **권한 필터**: 역할(JWT)별로 볼 수 있는 문서를 검색 SQL 단계에서 거른다. 모델은 권한 밖 문서를 보지 못한다([ADR-010](docs/DECISIONS.md)).
- **클라우드 ↔ 사내 전환**: LLM·임베딩을 OpenAI 호환 API 로만 불러, `.env` 프로필만 바꿔 클라우드·사내 vLLM·Ollama 로 옮긴다([DEPLOY.md](docs/DEPLOY.md)).
- **평가 하네스**: 골든셋 100문항으로 검색 recall@5, 도구 정확도, 거절, 권한 누출, 가드 통과율, 지연을 재고 리포트를 커밋한다([EVAL.md](docs/EVAL.md)).

## 30초 실행(실제 모델 없이)

Docker 만 있으면 된다. `fake` 프로필은 규칙 기반 데모 모델과 가짜 MES 도구를 쓴다.

```sh
docker compose --profile dev up --build -d --wait
```

```sh
TOKEN=$(curl -s -X POST localhost:8000/v1/dev/token -H 'content-type: application/json' -d '{"user_id":"sv.choi","roles":["supervisor"]}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
```

```sh
curl -s -X POST localhost:8000/v1/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{"question":"CHG-03 접촉 불량 알람 뜨면 뭐부터 확인해?"}'
```

데모 모델의 답 품질은 의미 없다. 흐름(검색 → 도구 → 근거 검사 → 감사 로그)을 보는 용도다.

## 문서 지도

| 문서 | 내용 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 전체 구성·질문 순서도, 모듈 책임, 경계(Protocol) |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 설계 결정 기록(ADR-001~018) |
| [training/README.md](training/README.md) | 가상 8D 보고서 구조화 실험과 채점 방법 |
| [docs/EVAL.md](docs/EVAL.md) | 골든셋·지표·기준선 결과 |
| [docs/DEPLOY.md](docs/DEPLOY.md) | 배포 프로필, 클라우드→사내 전환, 폐쇄망 반입 |
| [docs/SIZING.md](docs/SIZING.md) | GPU 사이징 계산식과 실측 칸 |
| [PROGRESS.md](PROGRESS.md) | 단계별 진행, 사람이 할 일, 다음 할 일 |
| [corpus/README.md](corpus/README.md) | 가상 사내 문서와 접근 역할 |
| [CODEX_TASKS_2.md](CODEX_TASKS_2.md) | 골격 이후 작업 지시서(N-1~N-11) |

## 개발

Python 3.12 와 uv 를 쓴다.

```sh
uv sync
uv run ruff check . && uv run pyright && uv run pytest
```

통합 테스트(`-m integration`)는 pgvector 가 있는 PostgreSQL 이 필요하다(`docker compose --profile dev up -d db`).

## DB 와 문서 적재(S-3·S-4)

```sh
docker compose --profile dev up -d db
COPILOT_DATABASE_URL=postgresql+psycopg://copilot:copilot@localhost:5432/copilot uv run alembic upgrade head
COPILOT_DATABASE_URL=postgresql+psycopg://copilot:copilot@localhost:5432/copilot uv run python -m copilot.cli ingest --corpus corpus
```

`corpus/` 에는 가상 사내 문서 8개(SOP·알람 가이드·설비 매뉴얼·8D 보고서·기준서)가 있다. 같은 내용을 다시 적재하면 건너뛰고, 내용이나 임베딩 모델이 바뀐 문서만 다시 만든다.

검색 시험(역할마다 볼 수 있는 문서가 다르다. 8D 보고서는 `quality`·`admin` 만):

```sh
COPILOT_DATABASE_URL=postgresql+psycopg://copilot:copilot@localhost:5432/copilot uv run python -m copilot.cli search "CHG_CONTACT_NG 알람 뜨면 뭐부터 확인해?" --role operator
```

## 채팅 API(S-8)

`COPILOT_LLM_PROFILE=fake` 이면 규칙 기반 데모 모델(`demo-rules`)이 키워드로 도구를 고르고 근거를 그대로 옮겨 답한다. 실제 모델 없이 API·SSE·감사 로그를 끝까지 볼 수 있다(데모 모델의 답 품질은 의미 없다).

```sh
COPILOT_DATABASE_URL=postgresql+psycopg://copilot:copilot@localhost:5432/copilot uv run uvicorn copilot.main:create_app --factory --port 8000
```

```sh
TOKEN=$(curl -s -X POST localhost:8000/v1/dev/token -H 'content-type: application/json' -d '{"user_id":"sv.choi","roles":["supervisor"]}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
```

```sh
curl -s -X POST localhost:8000/v1/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{"question":"어제 NG 왜 급증했어? 조치는?"}'
```

```sh
curl -sN -X POST localhost:8000/v1/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{"question":"OEE 알려줘","stream":true}'
```

- 응답: `answer`, `evidence`(근거 ID·출처·본문), `tool_calls`, `guard`(근거 검사 결과), `fallback_used`, `model`, `prompt_version`, `request_id`.
- SSE 이벤트: `tool_start` → `tool_end` → `token`… → `done`(위 응답 전체). 오류는 `error`.
- 역할: `operator`, `supervisor`, `quality`, `admin`. 8D 보고서는 `quality`·`admin` 만 검색된다. `GET /v1/audit` 는 `admin` 만.
- `/v1/dev/token` 은 운영 또는 외부 인증 설정에서 라우트가 없다.

## 컨테이너로 실행(S-10)

```sh
docker compose --profile dev up --build
```

마이그레이션 → 문서 적재 → API 순으로 뜬다. 사내 GPU 서버(`onprem`: vLLM + 임베딩 서버)와 노트북 시연(`demo`: Ollama) 프로필, 클라우드→사내 전환 체크리스트, 폐쇄망 반입 절차는 [docs/DEPLOY.md](docs/DEPLOY.md), GPU 사이징 틀은 [docs/SIZING.md](docs/SIZING.md).

### 설비 상태 확인

“CHG-03 현재 상태 알려줘”로 현황판 상태, 활성 알람 건수와 통신 지연 여부를 조회한다.
단독 데모는 고정된 CHG-03 한 건만 제공한다. Formation의 `equipment_status` 도구와 연동하면 선택한 가상 공장의 현황판을 조회한다.
통신이 지연되면 마지막으로 수집한 상태일 수 있다. 알람의 원인과 조치는 별도로 확인한다.

### 교대 인수인계 초안

규칙 모델에 “CHG-03 교대 인수인계 작성해줘”라고 질문한다. 설비 ID 하나를 지정해야 한다.
현재 설비 상태와 전체 라인의 최근 24시간 불량 집계를 출처별로 확인한다. 한 항목이 빠지면 별도 확인이 필요하다.
두 값은 순차 조회하므로 동일 시점의 스냅샷을 보장하지 않는다. 초안은 별도로 저장하거나 전송하지 않는다.
