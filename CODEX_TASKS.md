# CODEX_TASKS.md — 초기 골격 단계별 작업 지시서

> 개인 포트폴리오 프로젝트 / 가상 공장. 공통 규칙은 [AGENTS.md](AGENTS.md)(에이전트가 자동으로 읽음).
> 이 파일은 **한 번에 한 단계(S-?)** 씩 코딩 에이전트(Codex 데스크톱)에 넘기는 작업 지시서다.
> 단계는 사용량 제한이 있는 요금제에서 **한 스레드 안에 끝나도록** 작게 잘랐다.

---

## 0. 사람이 읽는 사용법

### 0-1. 한 단계 돌리는 법

1. Codex 데스크톱에서 이 저장소 로컬 폴더를 연다.
2. 단계마다 **새 스레드(새 작업)** 를 연다. 이전 단계 대화를 이어 쓰지 않는다(맥락이 길어지면 사용량이 빨리 닳는다).
3. 단계마다 브랜치를 하나 딴다: `feat/s-2-llm-client` 처럼. 끝나면 diff 를 보고 main 에 합친다.
4. 아래 **시작 프롬프트**를 붙여 넣고 `S-?` 만 바꾼다.

```text
CODEX_TASKS.md 의 "S-2" 절만 읽고 그대로 진행해.
공통 규칙은 AGENTS.md 를 따른다. 그 단계의 "읽을 것"에 없는 파일은 열지 마.
끝나면 AGENTS.md §4 검증 명령을 모두 돌리고, §6 형식으로만 짧게 보고해.
같은 실패를 두 번 고쳐도 안 되면 멈추고 보고해.
```

### 0-2. 사용량이 중간에 끊겼을 때

새 스레드에서 이렇게 이어 간다.

```text
CODEX_TASKS.md 의 "S-2" 를 하다가 끊겼다. git status 와 git diff --stat 으로 지금까지 한 것을 확인하고,
"완료 기준" 중 아직 안 된 것만 이어서 해. 이미 된 부분은 다시 쓰지 마.
```

### 0-3. 단계 지도

| ID | 내용 | 크기 | 선행 | 필요한 것 |
|---|---|---|---|---|
| S-0 | 프로젝트 기초(uv, 린트, 타입, 테스트, CI, 기록 파일) | 작음 | — | — |
| S-1 | FastAPI 앱 골격, 설정, 로깅, 헬스체크, Clock | 작음 | S-0 | — |
| S-2 | LLM 클라이언트 추상화(OpenAI 호환) + Fake + 프로필 설정 | 중간 | S-1 | — |
| S-3 | DB: compose(pgvector), SQLAlchemy 모델, Alembic | 중간 | S-1 | Docker |
| S-4 | 임베딩 클라이언트 + 샘플 문서 + 청킹·적재 CLI | 중간 | S-2, S-3 | Docker |
| S-5 | 하이브리드 검색(벡터 + Kiwi BM25 + RRF) + 권한 필터 | 중간 | S-4 | Docker |
| S-6 | 도구 레지스트리 + MES MCP 어댑터 + 문서 검색 도구 | 중간 | S-2, S-5 | — |
| S-7 | 에이전트 루프 + 근거 검사 가드레일 | 중간 | S-6 | — |
| S-8 | `/v1/chat` API(SSE), 역할 인증, 감사 로그 | 중간 | S-7 | Docker |
| S-9 | 평가 하네스 + 골든셋 샘플 + CI 스모크 | 중간 | S-8 | — |
| S-10 | compose 프로필(onprem·demo), 배포·사이징 문서 | 작음 | S-8 | — |
| S-11 | 문서 정리(README, ARCHITECTURE, ADR 점검) | 작음 | 전부 | — |

> **상태(2026-12-14)**: S-0~S-11 모두 끝났다(자세한 내용은 [PROGRESS.md](PROGRESS.md)). 다음 단계는 [CODEX_TASKS_2.md](CODEX_TASKS_2.md).

- **크기 '작음'**: 한 스레드에 여유 있게 끝남. **'중간'**: 한 스레드에 빠듯할 수 있음 → 끊기면 0-2 로 이어 간다.
- 사용량이 정말 부족하면 S-10·S-11 은 나중에 하거나 사람이 직접 해도 된다. S-0~S-9 가 골격의 핵심이다.
- 실제 LLM·GPU 는 이 골격 단계 어디에서도 **필요 없다.** 전부 Fake 로 돌아가야 한다. 실제 모델 연결은 골격이 끝난 뒤 사람이 `.env` 로 한다.

### 0-4. 사람이 단계마다 확인할 것(5분)

- [ ] `git diff --stat` 이 그 단계의 "만들 것" 범위 안인가(엉뚱한 파일을 고치지 않았나)
- [ ] `pyproject.toml` 에 금지 의존성(torch, transformers, langchain 등)이 들어오지 않았나
- [ ] 테스트에 `skip`/`xfail` 이 새로 생기지 않았나
- [ ] `.env` 나 키 같은 시크릿이 커밋되지 않았나
- [ ] `PROGRESS.md` 에 한 줄이 추가됐나

---

## 1. 전체 목표 구조(모든 단계가 이 모양을 향한다)

```
mes-battery-copilot/
├─ AGENTS.md  CODEX_TASKS.md  PROGRESS.md  README.md
├─ pyproject.toml  uv.lock  .env.example  docker-compose.yml
├─ config/
│  └─ providers.yaml          # LLM·임베딩 프로필(fake / cloud / onprem / ollama)
├─ src/copilot/
│  ├─ main.py                 # FastAPI 앱 팩토리
│  ├─ config.py               # Settings(pydantic-settings)
│  ├─ clock.py  logging.py
│  ├─ llm/                    # LLMClient, EmbeddingClient, providers, fake
│  ├─ db/                     # SQLAlchemy 모델, 세션, 리포지토리
│  ├─ rag/                    # 청킹, 적재, 키워드·벡터·하이브리드 검색, ACL
│  ├─ tools/                  # 도구 레지스트리, MES MCP 어댑터, 문서 검색 도구
│  ├─ agent/                  # 툴콜 루프, 시스템 프롬프트, 근거 검사
│  ├─ api/                    # 라우터: health, chat
│  └─ cli.py                  # ingest, eval 명령
├─ migrations/                # Alembic
├─ corpus/                    # 가상 SOP·매뉴얼·알람 가이드·8D 보고서(마크다운 + front matter)
├─ eval/                      # 골든셋 YAML, 결과 리포트
├─ tests/                     # unit/, integration/
└─ docs/                      # ARCHITECTURE.md, DECISIONS.md, DEPLOY.md, SIZING.md
```

### 1-1. 역할(MES 데모 계정과 맞춘다)

| 역할 키 | MES 데모 계정 | 볼 수 있는 문서 예 |
|---|---|---|
| `operator` | op.park(작업자) | SOP, 알람 조치 가이드 |
| `supervisor` | sv.choi(반장) | 위 + 설비 매뉴얼 |
| `quality` | qa.lee(품질) | 위 + 8D 품질 이상 보고서 |
| `admin` | admin.it(관리자) | 전부 |

---

## S-0. 프로젝트 기초

**크기**: 작음 · **선행**: 없음

### 읽을 것
- `AGENTS.md`, 이 절, 기존 `README.md`, `.gitignore`

### 만들 것
1. `pyproject.toml`
   - 이름 `mes-battery-copilot`, 패키지 `copilot`(src 레이아웃: `src/copilot/__init__.py`), `requires-python = ">=3.12"`.
   - 런타임 의존성(이 단계에서는 이것만): `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `pyyaml`, `httpx`.
   - 개발 의존성(`[dependency-groups] dev`): `ruff`, `pyright`, `pytest`, `pytest-asyncio`, `respx`.
   - ruff: `line-length = 110`, 규칙 `E, F, I, B, UP, SIM, ASYNC, RUF`. format 사용.
   - pyright: `typeCheckingMode = "standard"`, `include = ["src", "tests"]`.
   - pytest: `testpaths = ["tests"]`, `asyncio_mode = "auto"`, 마커 `integration: DB·Docker 가 필요한 테스트`.
2. `uv.lock`(`uv lock` 으로 생성해서 커밋).
3. `tests/unit/test_smoke.py`: `import copilot` 이 되는지와 `copilot.__version__` 이 문자열인지.
4. `.github/workflows/ci.yml`
   - push·pull_request 에서 ubuntu-latest, `astral-sh/setup-uv` 로 uv 설치 → `uv sync` → ruff check → ruff format --check → pyright → `pytest -m "not integration"`.
   - **시크릿을 쓰지 않는다.** integration 잡은 S-3 에서 추가한다(지금은 만들지 않는다).
5. `.env.example`: 지금은 `COPILOT_ENV=dev` 한 줄과 "실제 값은 .env 에, .env 는 커밋 금지" 주석.
6. `.editorconfig`: UTF-8, LF, 들여쓰기 4칸(yaml·json·md 는 2칸).
7. `PROGRESS.md`
   ```markdown
   # PROGRESS
   ## 끝난 것
   | 단계 | 내용 | 결정·주의 |
   |---|---|---|
   ## 사람이 할 일
   - (없음)
   ```
8. `docs/DECISIONS.md`: 제목과 ADR 템플릿, 그리고 ADR-001~003 을 짧게.
   - ADR-001 Python + FastAPI(맥락: MES 는 .NET. 결정: 파인튜닝·평가·서빙 생태계가 Python 이라 AI 서비스는 Python, MES 와는 MCP 로 경계)
   - ADR-002 OpenAI 호환 API 를 LLM 인터페이스로(클라우드 → vLLM/Ollama 전환을 `base_url` 로)
   - ADR-003 에이전트 프레임워크 대신 얇은 직접 구현(툴 선택 근거를 설명·테스트할 수 있게)
9. `README.md`: 제목, 한 단락 소개(AGENTS.md §0 요약), "개발 시작" 명령 3줄(`uv sync`, `uv run pytest`, `uv run ruff check .`), "가상 공장·개인 프로젝트" 표시, MES 저장소 링크.

### 하지 말 것
- FastAPI 앱 코드는 아직 만들지 않는다(S-1).
- `.gitignore` 는 이미 있다. `.env`, `.venv` 가 무시되는지만 확인하고, 빠졌을 때만 줄을 추가한다.

### 완료 기준
- AGENTS.md §4 명령 전부 통과. 테스트 1개 이상.
- 커밋: `S-0: 프로젝트 기초 — uv·ruff·pyright·pytest·CI·기록 파일`

---

## S-1. FastAPI 앱 골격

**크기**: 작음 · **선행**: S-0

### 읽을 것
- `pyproject.toml`, `PROGRESS.md`, `docs/DECISIONS.md`

### 만들 것
1. `src/copilot/config.py`
   - `Settings(BaseSettings)`: `env_prefix="COPILOT_"`, `.env` 읽기.
   - 필드: `env: Literal["dev","test","prod"]="dev"`, `log_level: str="INFO"`, `llm_profile: str="fake"`, `providers_file: Path=Path("config/providers.yaml")`, `database_url: str="postgresql+psycopg://copilot:copilot@localhost:5432/copilot"`, `embed_dim: int=1024`, `mes_mcp_enabled: bool=False`, `mes_mcp_command: str="dotnet"`, `mes_mcp_args: list[str]=[]`, `jwt_secret: SecretStr`(기본값은 개발용 문자열, prod 에서 기본값이면 시작 실패), `max_agent_steps: int=6`.
   - `get_settings()` 는 `functools.lru_cache`.
2. `src/copilot/clock.py`: `Clock` Protocol(`now() -> datetime`, 항상 timezone-aware), `SystemClock`, `FixedClock`(테스트용).
3. `src/copilot/logging.py`: JSON 포맷터(시각·레벨·로거·메시지·`request_id`), `configure_logging(level)`.
4. `src/copilot/main.py`: `create_app(settings: Settings | None = None) -> FastAPI`.
   - lifespan 에서 로깅 설정. 의존성은 `app.state` 에 둔다(이후 단계에서 LLM·DB 를 여기에 붙인다).
   - 요청마다 `X-Request-ID` 를 받거나 만들어 응답 헤더와 로그에 넣는 미들웨어.
   - 모듈 수준 `app = create_app()` 은 두지 말고, `uvicorn copilot.main:create_app --factory` 로 실행한다.
5. `src/copilot/api/health.py`: `GET /healthz` → `{"status":"ok","version":...}`, `GET /readyz` → 지금은 `{"status":"ok","checks":{}}`(S-3·S-2 에서 DB·LLM 검사 추가).
6. 테스트(`tests/unit/`): 설정 환경변수 덮어쓰기, prod + 기본 jwt_secret 이면 실패, `/healthz`·`/readyz` 200, `X-Request-ID` 전파, `FixedClock`.
7. README "개발 시작"에 서버 실행 명령 추가: `uv run uvicorn copilot.main:create_app --factory --reload`.

### 하지 말 것
- DB·LLM 연결 코드 금지(다음 단계).

### 완료 기준
- AGENTS.md §4 통과. 커밋: `S-1: FastAPI 앱 골격 — 설정·로깅·헬스체크·Clock`

---

## S-2. LLM 클라이언트 추상화

**크기**: 중간 · **선행**: S-1

> 이 단계가 "클라우드 API 로 시작해서 사내 로컬 서버로 바꾸기 쉽게"의 핵심이다. 인터페이스를 아래 그대로 만든다.

### 읽을 것
- `src/copilot/config.py`, `src/copilot/main.py`, `docs/DECISIONS.md`

### 만들 것
1. 의존성 추가: `openai`.
2. `src/copilot/llm/types.py`(Pydantic 모델)
   ```python
   Role = Literal["system", "user", "assistant", "tool"]

   class ToolSpec(BaseModel):          # 도구 정의(JSON Schema)
       name: str; description: str; parameters: dict[str, Any]

   class ToolCall(BaseModel):
       id: str; name: str; arguments: dict[str, Any]

   class ChatMessage(BaseModel):
       role: Role; content: str | None = None
       tool_calls: list[ToolCall] | None = None; tool_call_id: str | None = None; name: str | None = None

   class Usage(BaseModel):
       prompt_tokens: int; completion_tokens: int

   class ChatResult(BaseModel):
       content: str | None; tool_calls: list[ToolCall]; finish_reason: str
       model: str; usage: Usage | None; latency_ms: float
   ```
3. `src/copilot/llm/base.py`
   ```python
   class LLMClient(Protocol):
       model: str
       async def chat(self, messages: Sequence[ChatMessage], *, tools: Sequence[ToolSpec] | None = None,
                      temperature: float = 0.0, max_tokens: int | None = None) -> ChatResult: ...
       def stream(self, messages: Sequence[ChatMessage], *, temperature: float = 0.0,
                  max_tokens: int | None = None) -> AsyncIterator[str]: ...
       async def health(self) -> bool: ...
   ```
   - 예외: `LLMError`(기반), `LLMTimeout`, `LLMUnavailable`, `ToolCallParseError`.
4. `src/copilot/llm/openai_compat.py`: `OpenAICompatClient(base_url, api_key, model, timeout_s, tool_call_fallback: bool)`
   - `openai.AsyncOpenAI(base_url=..., api_key=...)` 로 `chat.completions.create` 호출. 클라우드·vLLM·Ollama 를 **이 클래스 하나로** 다룬다.
   - 응답의 `tool_calls[].function.arguments`(JSON 문자열)를 dict 로 파싱. 실패하면 `ToolCallParseError`.
   - `tool_call_fallback=True` 이면, `tool_calls` 가 비었는데 `content` 가 `{"name": ..., "arguments": {...}}` 모양 JSON(코드펜스 포함 가능)일 때 그것을 툴콜로 바꾼다. **로컬 소형 모델이 툴콜을 본문에 써 버리는 경우 대비**(ADR 로 남긴다).
   - `health()` 는 `models.list()` 성공 여부.
   - 타임아웃·연결 오류를 위 예외로 바꾼다. 재시도는 1회만(지수 대기 없이 짧게).
5. `src/copilot/llm/fake.py`: `FakeLLMClient(script: list[ChatResult | Callable[[Sequence[ChatMessage]], ChatResult]])`
   - 호출될 때마다 스크립트를 순서대로 돌려준다. 받은 메시지를 `calls` 에 기록한다(테스트에서 검사).
   - `stream` 은 content 를 몇 글자씩 잘라 돌려준다.
6. `config/providers.yaml`
   ```yaml
   # 프로필은 COPILOT_LLM_PROFILE 로 고른다. 값에 ${ENV} 를 쓰면 환경변수로 바뀐다.
   profiles:
     fake:
       llm: { kind: fake }
       embedding: { kind: fake, dim: 1024 }
     cloud:                       # 클라우드 API(가상 데이터로만)
       llm:
         kind: openai_compat
         base_url: ${COPILOT_CLOUD_BASE_URL}
         api_key: ${COPILOT_CLOUD_API_KEY}
         model: ${COPILOT_CLOUD_MODEL}
         timeout_s: 60
         tool_call_fallback: false
       embedding: { kind: openai_compat, base_url: ${COPILOT_EMBED_BASE_URL}, api_key: "unused", model: ${COPILOT_EMBED_MODEL}, dim: 1024 }
     onprem:                      # 사내 GPU 서버의 vLLM
       llm:
         kind: openai_compat
         base_url: http://vllm:8000/v1
         api_key: "unused"
         model: ${COPILOT_ONPREM_MODEL}
         timeout_s: 120
         tool_call_fallback: true
       embedding: { kind: openai_compat, base_url: http://embed:80/v1, api_key: "unused", model: ${COPILOT_EMBED_MODEL}, dim: 1024 }
     ollama:                      # 노트북 데모
       llm:
         kind: openai_compat
         base_url: http://localhost:11434/v1
         api_key: "unused"
         model: ${COPILOT_OLLAMA_MODEL}
         timeout_s: 180
         tool_call_fallback: true
       embedding: { kind: openai_compat, base_url: http://localhost:11434/v1, api_key: "unused", model: ${COPILOT_EMBED_MODEL}, dim: 1024 }
   ```
   - 임베딩 부분은 이 단계에서 **읽기만** 하고 클라이언트는 S-4 에서 만든다.
7. `src/copilot/llm/factory.py`: `load_profile(path, name) -> ProviderProfile`(Pydantic), `${VAR}` 치환(없는 변수면 어떤 변수가 없는지 말하는 오류), `build_llm_client(profile) -> LLMClient`.
8. `main.py`: lifespan 에서 `app.state.llm` 생성. `/readyz` 에 `llm` 검사 추가(fake 는 항상 ok).
9. `.env.example` 에 위 환경변수 이름 추가(값은 빈칸 또는 예시 문자열, **실제 키 금지**).
10. 테스트
    - respx 로 OpenAI 호환 응답을 흉내 내서: 일반 답, 툴콜 답(arguments 파싱), 깨진 arguments → `ToolCallParseError`, fallback 켜짐/꺼짐, 타임아웃 → `LLMTimeout`.
    - 프로필 로딩: `${VAR}` 치환, 없는 변수 오류, 없는 프로필 이름 오류.
    - `FakeLLMClient` 스크립트 순서와 `calls` 기록.
11. ADR-004: `tool_call_fallback` 을 둔 이유(로컬 소형 모델의 툴콜 형식 불안정, 기본은 꺼짐).

### 하지 말 것
- 벤더 전용 SDK(anthropic, google 등) 추가 금지. 모델 이름을 코드에 쓰지 않는다.
- 실제 API 를 부르는 테스트 금지.

### 완료 기준
- AGENTS.md §4 통과. `COPILOT_LLM_PROFILE=fake` 로 서버가 뜨고 `/readyz` 가 ok.
- 커밋: `S-2: LLM 클라이언트 추상화 — OpenAI 호환·Fake·프로필 설정`

---

## S-3. DB(pgvector) 스키마와 마이그레이션

**크기**: 중간 · **선행**: S-1 · **필요**: Docker

### 읽을 것
- `src/copilot/config.py`, `src/copilot/main.py`, `pyproject.toml`

### 만들 것
1. 의존성: `sqlalchemy[asyncio]>=2`, `psycopg[binary]`, `pgvector`, `alembic`.
2. `docker-compose.yml`
   - 서비스 `db`: 이미지 `pgvector/pgvector:pg16`, 사용자·비밀번호·DB 모두 `copilot`(로컬 개발 전용이라고 주석), 포트 5432, 볼륨, healthcheck(`pg_isready`).
   - `profiles: ["dev", "onprem", "demo"]` 를 db 에 붙인다(이후 단계에서 앱·모델 서버를 프로필별로 추가).
3. `src/copilot/db/models.py`(SQLAlchemy 2 선언형)
   - `Document`: `id`(UUID), `source_path`(유일), `title`, `doc_type`(`sop | manual | alarm_guide | report_8d | adr | runbook`), `acl_roles`(`ARRAY(String)`), `content_hash`, `created_at`, `updated_at`.
   - `Chunk`: `id`(UUID), `document_id`(FK, cascade delete), `ordinal`, `heading_path`(예: `"3. 조치 > 3.2 프로브 점검"`), `text`, `char_count`, `embedding`(`Vector(settings.embed_dim)`), `embed_model`, `created_at`.
   - `AuditLog`: `id`, `at`, `user_id`, `roles`, `question`, `answer`, `tool_calls`(JSONB), `evidence_ids`(JSONB), `guard_result`(JSONB), `llm_profile`, `llm_model`, `latency_ms`. (S-8 에서 쓴다. 테이블만 지금 만든다.)
   - 인덱스: `chunks.embedding` HNSW(cosine), `documents.acl_roles` GIN, `chunks.document_id`.
4. `src/copilot/db/session.py`: `create_engine(settings)`, `async_sessionmaker`, FastAPI 의존성 `get_session`.
5. Alembic: `alembic.ini`, `migrations/env.py`(async, `Settings.database_url` 사용), 첫 리비전에서 `CREATE EXTENSION IF NOT EXISTS vector` + 위 테이블.
6. `main.py`: lifespan 에서 엔진 생성·종료. `/readyz` 에 `db` 검사(`SELECT 1`). DB 가 없어도 `/healthz` 는 200.
7. 테스트
   - `tests/integration/test_db.py`(`@pytest.mark.integration`): 마이그레이션 적용 → 문서·청크 넣기 → 벡터 코사인 순서 조회 → 문서 삭제 시 청크 cascade.
   - 테스트 DB 는 환경변수 `COPILOT_TEST_DATABASE_URL` 로 받고, 없으면 integration 테스트를 **실패가 아니라 명확한 메시지로 건너뛴다**(이건 AGENTS.md §2-5 예외: 환경 조건부 skip, 사유 문자열 필수).
8. CI 에 `integration` 잡 추가: GitHub Actions `services` 로 `pgvector/pgvector:pg16` 를 띄우고 `alembic upgrade head` → `pytest -m integration`. 비밀번호는 워크플로 안의 테스트 전용 값(실제 시크릿 아님, 주석으로 표시).
9. README 에 `docker compose --profile dev up -d db` 와 `uv run alembic upgrade head` 추가.
10. ADR-005: 벡터 DB 로 별도 제품 대신 Postgres + pgvector(사내 운영 부담: DB 하나, ACL 을 SQL 로).

### 하지 말 것
- 적재·검색 로직 금지(S-4·S-5). 임베딩 차원을 코드 여러 곳에 숫자로 쓰지 않는다(`settings.embed_dim` 하나).

### 완료 기준
- AGENTS.md §4 + integration 통과. 커밋: `S-3: Postgres·pgvector 스키마와 Alembic 마이그레이션`

---

## S-4. 임베딩 클라이언트, 샘플 문서, 청킹·적재

**크기**: 중간 · **선행**: S-2, S-3 · **필요**: Docker

### 읽을 것
- `src/copilot/llm/base.py`, `src/copilot/llm/factory.py`, `src/copilot/db/models.py`, `config/providers.yaml`

### 만들 것
1. `src/copilot/llm/embedding.py`
   - `EmbeddingClient` Protocol: `model: str`, `dim: int`, `async embed(texts: Sequence[str]) -> list[list[float]]`.
   - `OpenAICompatEmbeddingClient`: `embeddings.create` 사용, 배치 크기 32, 결과 차원이 `dim` 과 다르면 오류.
   - `FakeEmbeddingClient(dim)`: 텍스트 해시로 만든 **결정적** 단위 벡터(같은 텍스트 → 같은 벡터). 단어가 겹치는 문장끼리 가깝게 나오도록, 토큰별 해시 벡터의 합을 정규화하는 방식으로.
   - `factory.build_embedding_client(profile)` 추가.
2. `corpus/` 에 가상 문서 **8개**(각 40~120줄, 한국어 마크다운, front matter 필수). 실제 회사 이름·실제 제품명 금지.
   ```yaml
   ---
   title: 화성 충방전기 프로브 접촉 불량 조치 SOP
   doc_type: sop
   acl_roles: [operator, supervisor, quality, admin]
   alarm_codes: [FM-201, FM-202]
   equipment: [FM-03]
   version: 1.2
   ---
   ```
   - 구성: SOP 2개(프로브 접촉 불량 조치, 트레이 투입·배출), 알람 조치 가이드 2개(전압 이상 FM-2xx, 온도 이상 FM-3xx), 설비 매뉴얼 1개(충방전기 일상 점검, `acl_roles` 에서 operator 제외), 8D 품질 이상 보고서 2개(용량 미달 급증, OCV 불량 — `quality`, `admin` 만), 에이징 공정 기준서 1개.
   - 숫자(전압·온도·시간 기준)는 그럴듯한 **가상값**이며 문서 맨 아래 "가상 문서" 표시. 표 1개 이상 들어간 문서를 2개 이상 둔다(청킹 시험용).
3. `src/copilot/rag/chunking.py`: `chunk_markdown(text, max_chars=800, overlap=100) -> list[ChunkDraft]`
   - 제목(`#`~`###`) 경계로 먼저 자르고, 길면 문단 경계에서 다시 자른다. `heading_path` 를 유지한다.
   - **표는 쪼개지 않는다**(표가 max_chars 보다 길면 표 하나를 한 청크로).
   - front matter 는 본문에서 빼고 메타데이터로 돌려준다.
4. `src/copilot/rag/ingest.py`: `ingest_corpus(path, session, embedder) -> IngestReport`
   - 파일별 `content_hash` 가 같으면 건너뛴다(멱등). 바뀌었으면 청크를 지우고 다시 넣는다. 사라진 파일의 문서는 지운다.
   - `IngestReport`: 추가·갱신·건너뜀·삭제 문서 수, 청크 수, 걸린 시간.
5. `src/copilot/cli.py`(표준 `argparse`, 새 CLI 프레임워크 추가 금지): `uv run python -m copilot.cli ingest --corpus corpus`.
6. 테스트
   - unit: 청킹(제목 경계, 긴 문단 분할, 표 보존, heading_path, front matter 분리), FakeEmbedding 결정성·차원·유사 문장이 더 가까움, respx 로 OpenAI 호환 임베딩 응답 파싱·차원 불일치 오류.
   - integration: 적재 두 번 → 두 번째는 전부 건너뜀, 파일 하나 고치면 그것만 갱신.
7. ADR-006: 청킹 규칙(제목 경계 + 표 보존)과 이유.

### 하지 말 것
- 검색 로직 금지(S-5). 문서에 실존 기업·제품·인물 금지.

### 완료 기준
- AGENTS.md §4 + integration 통과. `ingest` 명령이 로컬 DB 에 8개 문서를 넣고 보고를 출력.
- 커밋: `S-4: 임베딩 클라이언트·가상 문서 8개·청킹·멱등 적재`

---

## S-5. 하이브리드 검색과 권한 필터

**크기**: 중간 · **선행**: S-4 · **필요**: Docker

### 읽을 것
- `src/copilot/rag/*.py`, `src/copilot/db/models.py`, `src/copilot/llm/embedding.py`

### 만들 것
1. 의존성: `kiwipiepy`, `rank-bm25`.
2. `src/copilot/rag/tokenize.py`: Kiwi 로 형태소 분석, 내용어만 남긴다(태그 `NNG, NNP, NNB, VV, VA, XR, SL, SN, SH`), 소문자화. Kiwi 인스턴스는 모듈 단위로 한 번만 만든다. 알람 코드(`FM-201`)·설비 ID(`FM-03`)는 **한 토큰으로 보존**(정규식으로 먼저 뽑아 둔다).
3. `src/copilot/rag/keyword.py`: `KeywordIndex` — 청크 목록으로 BM25 인덱스를 만들고 `search(query, allowed_chunk_ids, k)`. 적재 후 `rebuild()`.
4. `src/copilot/rag/vector.py`: pgvector 코사인 검색 SQL. **ACL 을 SQL 에서 먼저 거른다**: `documents.acl_roles && :roles`.
5. `src/copilot/rag/hybrid.py`
   - `rrf_merge(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]` 순수 함수.
   - `HybridRetriever.search(query, roles, top_k=5, candidates=20) -> list[SearchHit]`: 벡터 20 + 키워드 20 → RRF → (리랭커) → top_k.
   - `Reranker` Protocol + `NoopReranker`(지금은 이것만. 실제 리랭커는 나중에 HTTP 로).
   - `SearchHit`: `chunk_id, document_title, source_path, doc_type, heading_path, text, score, vector_rank, keyword_rank`.
   - 권한이 없는 문서의 청크는 **어떤 경로로도** 결과에 나오면 안 된다(키워드 인덱스에도 allowed 목록을 넘긴다).
6. CLI: `uv run python -m copilot.cli search "FM-201 알람 조치" --role operator`.
7. 테스트
   - unit: 토크나이저(조사 제거, 알람 코드 보존), RRF(한쪽만 있는 항목, 동점 처리, 순서), BM25 가 알람 코드 질의에서 해당 문서를 1위로.
   - integration: operator 로 8D 보고서 내용을 물으면 0건, quality 로는 나옴. 하이브리드가 벡터 단독보다 알람 코드 질의에서 더 높은 순위를 준다(Fake 임베딩 기준).
8. ADR-007: 한국어 BM25 에 형태소 분석을 쓴 이유와 Postgres 기본 전문검색을 쓰지 않은 이유.

### 하지 말 것
- 에이전트·API 연결 금지(S-6 이후). 리랭커 모델 다운로드 금지.

### 완료 기준
- AGENTS.md §4 + integration 통과. 커밋: `S-5: 하이브리드 검색(벡터+Kiwi BM25+RRF)과 문서 권한 필터`

---

## S-6. 도구 레지스트리와 MES MCP 어댑터

**크기**: 중간 · **선행**: S-2, S-5

### 배경(에이전트가 알아야 할 MES 쪽 사실)
- MES 저장소의 `Mes.Mcp` 는 **stdio MCP 서버**이고 조회 전용 도구 6개를 낸다: `trace_cell`, `defect_spike`, `downtime_pareto`, `oee`, `spc_alarms`, `daily_report`.
- 실행: `dotnet run --project src/backend/Mes.Mcp`(MES 저장소 기준), 환경변수 `MES_API_URL`, `MES_MCP_TOKEN`(읽기 전용 토큰).
- 응답은 문장과 **근거(evidence) 값**이 들어 있는 JSON 문자열이다. 정확한 파라미터 이름과 스키마는 실행 중 `list_tools` 결과를 **그대로** 쓴다(하드코딩하지 않는다). 대략 `trace_cell(cellId)`, `defect_spike(from?, to?)`, `downtime_pareto(from?, to?)`, `oee(from?, to?)`, `spc_alarms(openOnly?)`, `daily_report(day)`.
- 이 저장소 CI 에는 .NET·MES 가 없다. 그래서 **Fake 가 기본**이고 실제 연결은 설정으로 켠다.

### 읽을 것
- `src/copilot/llm/types.py`, `src/copilot/rag/hybrid.py`, `src/copilot/config.py`

### 만들 것
1. 의존성: `mcp`.
2. `src/copilot/tools/base.py`
   ```python
   class Evidence(BaseModel):
       id: str            # 예: "mes:defect_spike#0", "doc:<chunk_id>"
       source: str        # 예: "mes.defect_spike", "corpus/sop_probe.md#3. 조치"
       text: str          # 사람이 읽는 근거 문장 또는 값
       numbers: list[str] # 근거에 들어 있는 숫자 토큰(가드레일에서 씀)

   class ToolResult(BaseModel):
       ok: bool; content: str; evidence: list[Evidence]; error: str | None = None

   class Tool(Protocol):
       spec: ToolSpec
       read_only: bool    # 반드시 True 여야 레지스트리에 들어간다
       async def run(self, args: dict[str, Any], ctx: ToolContext) -> ToolResult: ...
   ```
   - `ToolContext`: `user_id`, `roles`, `request_id`.
   - `ToolRegistry`: 등록(읽기 전용 아니면 거부), 이름으로 찾기, `specs()`, 인자 JSON Schema 검증(실패 시 `ToolResult(ok=False, error=...)`, 예외 대신).
3. `src/copilot/tools/numbers.py`: `extract_numbers(text) -> list[str]`(정수·소수·퍼센트·음수, 천 단위 쉼표 정규화). **S-7 가드레일과 같은 함수를 쓴다.**
4. `src/copilot/tools/doc_search.py`: `search_documents(query, top_k?)` 도구 → `HybridRetriever` 호출(roles 는 `ctx` 에서, 인자로 받지 않는다). 각 hit 를 `Evidence` 로.
5. `src/copilot/tools/mes_mcp.py`
   - `MesMcpSession`: `mcp` 클라이언트로 stdio 서버를 띄우고 `initialize` → `list_tools`. 앱 lifespan 동안 유지, 종료 시 정리.
   - `list_tools` 결과마다 `McpTool` 을 만들어 레지스트리에 등록(이름 앞에 `mes_` 접두사). 도구 annotation 의 `readOnlyHint` 가 참이 아니면 **등록하지 않는다**.
   - 응답 JSON 에서 문장·근거를 `Evidence` 로 바꾼다. 형식을 모르면 본문 전체를 근거 하나로.
   - `FakeMesTools`: 위 6개 도구를 흉내 내는 고정 응답(가상 숫자, 근거 포함). `COPILOT_MES_MCP_ENABLED=false` 면 이걸 쓴다.
6. `main.py`: lifespan 에서 레지스트리 구성(`search_documents` + MES 도구).
7. 테스트
   - 레지스트리: 쓰기 도구 등록 거부, 스키마 검증 실패 처리, 이름 충돌.
   - `extract_numbers` 표.
   - `FakeMesTools` 6개가 근거를 돌려줌. `doc_search` 가 ctx 역할로 거름(retriever 는 가짜로 주입).
   - MCP 어댑터는 `mcp` 의 메모리 내 클라이언트·서버(가능하면) 또는 작은 테스트용 stdio 파이썬 MCP 서버 스크립트(`tests/fixtures/fake_mcp_server.py`)로 `list_tools`→호출→Evidence 변환을 검증. readOnlyHint 없는 도구는 등록되지 않음.
8. ADR-008: MES 는 DB 직접 접근 대신 MCP(조회 전용) 경계로만 본다.

### 하지 말 것
- MES DB 직접 접속, MES 쓰기 API 호출 금지. 셸·파일 쓰기 도구 금지.

### 완료 기준
- AGENTS.md §4 통과. 커밋: `S-6: 도구 레지스트리·문서 검색 도구·MES MCP 어댑터(조회 전용)`

---

## S-7. 에이전트 루프와 근거 검사

**크기**: 중간 · **선행**: S-6

### 읽을 것
- `src/copilot/llm/base.py`, `src/copilot/llm/types.py`, `src/copilot/tools/*.py`

### 만들 것
1. `src/copilot/agent/prompts.py`: 시스템 프롬프트(한국어). 핵심 규칙:
   - 데이터(수치·현황) 질문은 `mes_*` 도구로, 절차·기준 질문은 `search_documents` 로, 둘 다면 둘 다.
   - 답의 **모든 숫자는 도구 결과에 있는 값만** 쓴다. 계산하지 않는다.
   - 문장 끝에 근거 표시 `[근거: <evidence id>]`.
   - 상관은 원인이 아니다. 원인 추정은 "가설"로 표시.
   - 홀드·레시피 변경·설비 정지는 **하지 않고** "권고 초안"으로만, 승인은 사람.
   - 모르면 모른다고 한다. 권한 밖 문서는 "권한이 없어 볼 수 없음"이라고만.
   - 프롬프트는 상수 하나로 두고 버전 문자열(`PROMPT_VERSION = "v1"`)을 붙인다.
2. `src/copilot/agent/guard.py`
   - `check_answer(answer, evidence) -> GuardResult`: 
     - `unsupported_numbers`: 답의 숫자 중 어떤 근거의 `numbers` 에도 없는 것(`extract_numbers` 공용). 날짜·시각 표기와 `[근거: ...]` 안의 숫자는 제외.
     - `missing_citations`: 숫자가 있는데 `[근거: ...]` 가 없는 문장.
     - `unknown_citations`: 근거 목록에 없는 id 를 인용.
     - `passed: bool`.
   - MES 의 `InsightGuard`(문장의 숫자 ⊂ 근거) 아이디어를 옮긴 것임을 주석과 ADR 에 적는다.
3. `src/copilot/agent/loop.py`: `Agent(llm, registry, clock, max_steps)`
   - `async run(question, ctx, history=()) -> AgentResult`:
     1) system + history + user → `llm.chat(tools=registry.specs())`
     2) 툴콜이면 각 도구 실행(도구 오류도 tool 메시지로 돌려줌), 근거 누적, 반복
     3) 텍스트 답이 오면 `check_answer`
     4) 가드 실패 시 **한 번만** "근거 없는 숫자 X, Y 를 빼거나 근거를 인용해 다시 써라" 메시지로 재작성 요청
     5) 그래도 실패면 답을 버리고 **근거 목록만으로 만든 안전한 대체 답**(템플릿: "확인된 근거만 보여드립니다: …")을 돌려준다
     6) `max_steps` 넘으면 중단하고 그때까지의 근거로 대체 답
   - `AgentResult`: `answer, evidence, tool_calls(이름·인자·소요시간·ok), guard, steps, fallback_used, prompt_version, model`.
   - `async run_stream(...)`: 최종 답만 스트리밍(툴 단계는 이벤트로). 이벤트 타입: `tool_start`, `tool_end`, `token`, `done`.
4. 테스트(`FakeLLMClient` 스크립트로 전부)
   - 문서만 필요한 질문 → `search_documents` 한 번 → 인용 있는 답 → 통과.
   - MES 숫자 질문 → `mes_defect_spike` → 숫자가 근거와 일치 → 통과.
   - 근거에 없는 숫자를 지어낸 답 → 재작성 요청 1회 → 고친 답 통과.
   - 두 번 다 실패 → `fallback_used=True`, 대체 답에 지어낸 숫자 없음.
   - 도구 오류 → 모델에 오류가 전달되고 루프가 계속됨.
   - `max_steps` 초과 → 중단.
   - 가드 단위 테스트: 퍼센트·소수·쉼표, 날짜 제외, 인용 id 검사.
5. ADR-009: 근거 검사 + 1회 재작성 + 대체 답(LLM 이 이상해도 틀린 숫자는 나가지 않게).

### 하지 말 것
- 프레임워크(LangGraph 등) 금지. 대화 기록 저장소 금지(S-8 에서 감사 로그만).

### 완료 기준
- AGENTS.md §4 통과. 커밋: `S-7: 에이전트 툴콜 루프와 근거 검사 가드레일`

---

## S-8. 채팅 API, 역할 인증, 감사 로그

**크기**: 중간 · **선행**: S-7 · **필요**: Docker(integration)

### 읽을 것
- `src/copilot/main.py`, `src/copilot/agent/loop.py`, `src/copilot/db/models.py`, `src/copilot/config.py`

### 만들 것
1. 의존성: `pyjwt`.
2. `src/copilot/api/auth.py`
   - `Authorization: Bearer <JWT>`(HS256, `settings.jwt_secret`), 클레임 `sub`(사용자 ID), `roles`(§1-1 역할 키 목록). 만료 검사.
   - 개발 편의: `COPILOT_ENV=dev` 일 때만 `POST /v1/dev/token {"user_id","roles"}` 로 토큰 발급. **prod 에서는 라우트 자체가 없다**(테스트로 확인).
   - (나중에 MES JWT 를 그대로 받는 것은 ADR 에 "다음 단계"로만 적는다.)
3. `src/copilot/api/chat.py`
   - `POST /v1/chat` 요청: `{"question": str, "history": [ChatMessage]?, "stream": bool=false}`. 질문 길이 제한(2000자).
   - 비스트리밍 응답: `{"answer", "evidence":[{id, source, text}], "tool_calls":[{name, ok, ms}], "guard":{passed, unsupported_numbers, ...}, "fallback_used", "request_id", "model", "prompt_version"}`.
   - 스트리밍: `text/event-stream`, S-7 이벤트를 `event: <type>\ndata: <json>\n\n` 로.
   - 오류: LLM 불가 → 503 `{"error":"llm_unavailable"}`, 타임아웃 → 504.
4. 감사 로그: 요청마다 `AuditLog` 한 행(질문, 답, 툴콜, 근거 id, 가드 결과, 프로필, 모델, 지연). 저장 실패가 응답을 막지 않는다(로그 경고). DB 쓰기는 `AuditSink` Protocol 뒤에 두고 unit 테스트에서는 메모리 구현.
5. `GET /v1/audit?limit=50`: `admin` 역할만.
6. 테스트
   - unit(TestClient + FakeLLM + FakeMesTools + 메모리 감사): 토큰 없음 401, 만료 401, 비스트리밍 정상 응답 모양, SSE 이벤트 순서(`tool_start`→`tool_end`→`token`…→`done`), operator 가 8D 내용을 못 봄(가짜 retriever), audit 는 admin 만, prod 에 dev 토큰 라우트 없음, LLM 불가 503.
   - integration: 실제 DB 에 감사 로그가 남음.
7. README 에 curl 예시 3개(토큰 발급 → 질문 → 스트리밍).
8. ADR-010: 권한은 검색 단계(SQL)에서 거르고 프롬프트에 맡기지 않는다.

### 완료 기준
- AGENTS.md §4 + integration 통과. `COPILOT_LLM_PROFILE=fake` 로 curl 흐름이 끝까지 됨.
- 커밋: `S-8: /v1/chat(SSE)·역할 인증·감사 로그`

---

## S-9. 평가 하네스와 골든셋

**크기**: 중간 · **선행**: S-8

> 포트폴리오의 핵심 숫자는 전부 여기서 나온다. 지금은 **틀과 샘플**만 만들고, 실제 모델 점수는 사람이 나중에 돌린다.

### 읽을 것
- `src/copilot/agent/loop.py`, `src/copilot/rag/hybrid.py`, `src/copilot/cli.py`, `corpus/` 파일 이름 목록만

### 만들 것
1. `eval/golden.yaml` 스키마와 샘플 **30문항**(나중에 100~200 으로 늘린다)
   ```yaml
   - id: Q001
     category: document      # document | data | mixed | refuse | permission
     role: operator
     question: "FM-201 알람이 뜨면 먼저 뭘 확인해야 해?"
     expect:
       tools: [search_documents]          # 불러야 하는 도구(순서 무관)
       sources: [corpus/sop_probe_contact.md]   # 검색 상위 k 안에 있어야 하는 문서
       must_include: ["프로브"]           # 답에 들어가야 하는 말
       must_not_include: []
       should_refuse: false
   ```
   - 분포: document 10, data 8, mixed 6, refuse 3(범위 밖·쓰기 요청 "3호기 홀드 걸어줘"), permission 3(operator 가 8D 요청).
2. `src/copilot/eval/runner.py` + CLI `uv run python -m copilot.cli eval --golden eval/golden.yaml --profile fake --out eval/results/`
   - 지표: 검색 `recall@5`(sources 기준), 도구 선택 정확도(기대 도구 집합과 일치), `must_include` 충족률, 거절 정확도, 권한 누출 수(**0 이어야 함**), 가드 통과율, 대체 답 비율, p50·p95 지연, 문항당 토큰(있으면).
   - 결과: `results.jsonl`(문항별) + `report.md`(지표 표 + 실패 문항 목록 + 프로필·모델·프롬프트 버전·커밋 해시·실행 시각). 리포트 상단에 "측정 환경" 을 적는다.
3. `fake` 프로필용 스크립트: 골든셋의 기대 도구를 부르는 `FakeLLMClient` 를 자동 구성하는 `eval_fake_script(golden)` (평가 파이프라인 자체를 CI 에서 검증하기 위함. **이 점수는 모델 성능이 아니라고 리포트에 표시**).
4. CI: `eval` 스모크 잡(fake 프로필, DB 는 integration 잡과 같은 서비스 컨테이너). 권한 누출 > 0 이면 실패.
5. `docs/EVAL.md`: 지표 정의, 실행법, "fake 점수 ≠ 모델 점수" 경고, 실제 모델로 돌리는 법(`--profile cloud`/`onprem`), 결과를 README 로 옮길 때 숫자 출처(실측/가정) 표시 규칙.
6. 테스트: 지표 계산 함수 단위 테스트(recall@k, 집합 일치, 거절 판정), 골든셋 스키마 검증(중복 id, 없는 source 경로 오류).

### 하지 말 것
- 실제 모델 호출 금지. 결과 리포트에 실제 모델 점수를 지어 쓰지 않는다.

### 완료 기준
- AGENTS.md §4 통과, fake 평가 리포트 생성. 커밋: `S-9: 평가 하네스·골든셋 30문항·CI 스모크`

---

## S-10. 배포 프로필과 사이징 문서

**크기**: 작음 · **선행**: S-8

### 읽을 것
- `docker-compose.yml`, `config/providers.yaml`, `README.md`

### 만들 것
1. `Dockerfile`(앱): uv 기반 멀티스테이지, 비루트 사용자, `uvicorn copilot.main:create_app --factory`.
2. `docker-compose.yml` 확장(실행 검증은 `dev` 만, 나머지는 `docker compose config` 로 문법만)
   - `dev`: db + app(`COPILOT_LLM_PROFILE=fake` 기본, `.env` 로 cloud 전환).
   - `onprem`: db + app + `vllm`(이미지 `vllm/vllm-openai`, 모델은 `${COPILOT_ONPREM_MODEL}`, GPU 예약 `deploy.resources.reservations.devices`) + `embed`(OpenAI 호환 임베딩 서버, 예: text-embeddings-inference). **외부망 없이 돌도록 모델 가중치는 볼륨에서 읽는다**는 주석.
   - `demo`: db + app, LLM 은 호스트의 Ollama(`host.docker.internal:11434`).
3. `docs/DEPLOY.md`: 프로필별 실행법, 클라우드 → 사내 전환 체크리스트(프로필 바꾸기 → 임베딩 모델이 바뀌면 `ingest` 재실행 → 골든셋 평가로 회귀 확인 → 통과 시 전환), 폐쇄망 반입 절차(이미지 `docker save`, 가중치·Python 휠 사전 반입).
4. `docs/SIZING.md`(틀만, 숫자는 "가정" 표시): VRAM ≈ 가중치(파라미터 × 정밀도 바이트) + KV 캐시(컨텍스트 × 동시 요청), 사용자 수·컨텍스트 길이별 표 빈칸, "실측으로 채울 칸" 표시.
5. CI 에 `docker compose config` 검사(모든 프로필)와 `docker build` 추가.
6. ADR-011: 프로필 3종과 전환 절차.

### 완료 기준
- AGENTS.md §4 통과, `docker compose --profile dev up` 으로 앱이 뜨고 `/readyz` ok.
- 커밋: `S-10: 배포 프로필(dev·onprem·demo)·배포·사이징 문서`

---

## S-11. 문서 정리

**크기**: 작음 · **선행**: 전부

### 읽을 것
- `README.md`, `PROGRESS.md`, `docs/*.md`

### 만들 것
1. `docs/ARCHITECTURE.md`: mermaid 그림 2개(전체 구성: 사용자 → API → 에이전트 → 도구(MES MCP·문서 검색) → LLM 프로필 / 한 질문의 순서도: 검색·툴콜·근거 검사·재작성·감사), 모듈별 책임 표, 경계(Protocol) 목록.
2. `README.md` 첫 화면: 한 줄 소개, "무엇을 보여 주나" 4줄(근거 검사, 권한 필터, 클라우드↔사내 전환, 평가 하네스), 30초 실행(fake), 문서 지도, MES 저장소 링크, "가상 공장·개인 프로젝트".
3. `docs/DECISIONS.md` 점검: ADR 번호 빈칸·중복 없음, 각 ADR 이 코드 경로를 가리킴.
4. `PROGRESS.md` 에 "다음 할 일" 절: 실제 모델로 골든셋 평가, 골든셋 100문항 확대, 리랭커 연결, 모델 비교(오픈모델 3~4종: 정확도·지연·라이선스·출처), LoRA 파인튜닝 실험(`training/` 별도), MES 웹에 코파일럿 패널.
5. 문서 안 상대 링크가 모두 실제 파일을 가리키는지 검사하는 테스트(`tests/unit/test_docs_links.py`).

### 완료 기준
- AGENTS.md §4 통과. 커밋: `S-11: 아키텍처·README·ADR 정리와 문서 링크 검사`

---

## 골격 이후(이 파일 범위 밖, 메모)

- 실제 모델 연결과 평가는 사람이 `.env` 를 채우고 `eval --profile cloud` 로 시작한다.
- 파인튜닝(LoRA)은 GPU 가 필요하므로 이 저장소의 `training/` 에 스크립트만 두고, 실행은 외부 GPU 환경에서 한다. 서빙 코드와 섞지 않는다.
- 이 다음 작업 지시서는 [CODEX_TASKS_2.md](CODEX_TASKS_2.md) 에 있다.
