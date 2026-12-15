# mes-battery-copilot

> **가상 공장 · 개인 포트폴리오 프로젝트.** 실제 회사·제품·인물과 관계없다. 모든 문서와 수치는 지어낸 것이다.

가상 2차전지 화성 공정의 [배터리 화성 MES](https://github.com/j3y3h0/mes-battery-formation) 조회 데이터와 사내 절차서를 근거로, 현장 질문에 **근거 ID 를 단 답**을 내는 사내용 AI 코파일럿(FastAPI · RAG · 툴콜 에이전트)이다. 조치 결정과 승인은 사람이 한다.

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
| [docs/DECISIONS.md](docs/DECISIONS.md) | 설계 결정 기록(ADR-001~014) |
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

## Windows 로컬 더미 실행(DB·Docker 없이)

S-1 이전부터 있던 최소 데모다. Python 에 포함된 SQLite 로 `.local/demo.sqlite3` 에 가상 설비 두 대를 만든다.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m uv sync --locked
python -m uv run uvicorn scripts.local_demo:create_demo --factory --host 127.0.0.1 --port 8000
```

[설비 목록](http://127.0.0.1:8000/demo/equipment)에서 FM-101(가동), FM-102(점검)를 확인한다. 서버 배포 환경변수는 `.env.server.example` 을 기준으로 한다.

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
