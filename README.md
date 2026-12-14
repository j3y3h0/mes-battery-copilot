# mes-battery-copilot

가상 공장을 대상으로 한 개인 프로젝트입니다. [배터리 화성 MES](https://github.com/j3y3h0/mes-battery-formation)의 조회 데이터와 사내 절차서를 근거로 현장 질문에 답하는 운영 코파일럿을 개발합니다. 조치 초안은 사람이 검토하고 승인합니다.

## 개발 시작

Python 3.12와 uv를 사용합니다.

```sh
uv sync
uv run pytest
uv run ruff check .
```

## Windows 로컬 더미 실행

저장소 루트에서 PowerShell로 실행한다. Python에 포함된 SQLite를 사용하며 첫 실행 때 `.local/demo.sqlite3`에 가상 설비 두 대를 등록한다.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m uv sync --locked
python -m uv run uvicorn scripts.local_demo:create_demo --factory --host 127.0.0.1 --port 8000
```

[설비 목록](http://127.0.0.1:8000/demo/equipment)에서 FM-101(가동), FM-102(점검)를 확인한다. Ctrl+C로 종료한다. 재실행해도 설비가 중복되지 않는다. uv를 독립 실행 파일로 설치했다면 `python -m uv` 대신 `uv`를 사용한다.

## 서버 설정과 S-1 인계

서버에는 `.env.server.example`을 기준으로 환경변수를 배포하거나 서버 전용 `.env`를 만든다. `COPILOT_DATABASE_URL`에는 실제 PostgreSQL URL(`postgresql+psycopg://`), `COPILOT_JWT_SECRET`에는 서버 전용 비밀값을 주입한다. 로컬 DB 파일과 실제 .env는 커밋하지 않는다.

현재 실행 대상은 로컬 전용 더미 API다. S-1은 별도의 앱 팩토리 `copilot.main:create_app`을 추가하고 같은 환경변수를 읽는다. 운영 앱의 DB 연결 및 pgvector 검증은 S-3에서 수행한다.

S-1 앱 실행: `uv run uvicorn copilot.main:create_app --factory --reload`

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
- `/v1/dev/token` 은 `COPILOT_ENV=prod` 에서 라우트가 없다.

## 컨테이너로 실행(S-10)

```sh
docker compose --profile dev up --build
```

마이그레이션 → 문서 적재 → API 순으로 뜬다. 사내 GPU 서버(`onprem`: vLLM + 임베딩 서버)와 노트북 시연(`demo`: Ollama) 프로필, 클라우드→사내 전환 체크리스트, 폐쇄망 반입 절차는 [docs/DEPLOY.md](docs/DEPLOY.md), GPU 사이징 틀은 [docs/SIZING.md](docs/SIZING.md).
