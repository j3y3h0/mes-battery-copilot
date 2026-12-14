# AGENTS.md — 이 저장소에서 일하는 코딩 에이전트 공통 규칙

> 개인 포트폴리오 프로젝트 / 가상 공장. 실제 회사·실제 데이터가 아니다.
> 단계별 작업 지시는 [CODEX_TASKS.md](CODEX_TASKS.md) 에 있다. 이 파일은 모든 단계에 공통으로 적용된다.

## 0. 이 저장소가 무엇인가

`mes-battery-copilot` 은 가상 2차전지 화성 공장 MES([j3y3h0/mes-battery-formation](https://github.com/j3y3h0/mes-battery-formation))
위에 얹는 **사내(폐쇄망) 운영 코파일럿**이다.

- 반장·품질·설비 담당자가 자연어로 묻는다: "3호기 어제 NG 왜 튀었어? SOP 상 조치는?"
- 에이전트가 **MES 데이터(MCP 도구)** 와 **사내 문서(RAG)** 를 근거로 답한다.
- 답의 숫자는 모두 근거에 있어야 하고(근거 검사), 문장마다 출처를 단다.
- 조치(홀드·레시피 변경 등)는 하지 않는다. **초안까지만** 만들고 사람이 승인한다.
- LLM 은 처음엔 클라우드 API 로 쓰되, 설정만 바꾸면 사내 로컬 서버(vLLM·Ollama)로 바뀐다.

## 1. 기술 스택(바꾸지 않는다)

| 층 | 선택 |
|---|---|
| 언어·패키지 | Python 3.12, **uv**(`pyproject.toml` + `uv.lock` 커밋) |
| API | FastAPI + Pydantic v2 + pydantic-settings, 스트리밍은 `StreamingResponse`(SSE) |
| LLM·임베딩 호출 | `openai` 파이썬 SDK 를 **`base_url` 만 바꿔서** 사용(OpenAI 호환 API). 벤더 전용 SDK 금지 |
| 에이전트 | **직접 짠 얇은 툴콜 루프.** LangChain·LlamaIndex 등 프레임워크 금지 |
| MES 연동 | 공식 MCP Python SDK(`mcp`) 클라이언트, stdio |
| DB | PostgreSQL 16 + pgvector, SQLAlchemy 2.x, Alembic |
| 한국어 키워드 검색 | `kiwipiepy` 형태소 분석 + `rank-bm25` |
| 품질 도구 | ruff(lint+format), pyright(basic 이상), pytest, pytest-asyncio, respx |
| 실행 | docker compose(프로필: `dev`, `onprem`, `demo`) |

## 2. 하지 말 것(어기면 그 단계는 끝난 것이 아니다)

1. **무거운 의존성 금지**: `torch`, `transformers`, `sentence-transformers`, `vllm`, `langchain*`, `llama-index*` 를 기본 의존성에 넣지 않는다. 모델은 항상 **HTTP 로 호출**한다(로컬 서버든 클라우드든).
2. **테스트에서 네트워크 금지**: 단위 테스트는 외부 API·모델·인터넷 없이 돌아야 한다. LLM·임베딩은 `FakeLLMClient`/`FakeEmbeddingClient` 를 쓴다. DB 가 필요한 테스트는 `@pytest.mark.integration` 으로 표시한다.
3. **시크릿 금지**: API 키·비밀번호·토큰을 커밋하지 않는다. `.env.example` 에 **변수 이름과 가짜 값**만 적는다.
4. **범위 밖 작업 금지**: 지시받은 단계의 "만들 것"만 만든다. 다음 단계 일을 미리 하지 않는다. 관련 없는 파일을 고치거나 포맷만 바꾸지 않는다.
5. **테스트를 지우거나 건너뛰지 않는다**(`skip`, `xfail` 로 초록 만들기 금지). 린트·타입 규칙을 끄지 않는다.
6. **모델 이름을 코드에 박지 않는다**: 모델·URL 은 설정(`config/providers.yaml`, 환경변수)에서만 온다.
7. **쓰기 동작 금지**: MES 에 쓰는 도구, 셸 실행 도구, 파일 쓰기 도구를 에이전트에 주지 않는다. 에이전트 도구는 전부 조회 전용이다.

## 3. 코드 규칙

- 패키지 루트는 `src/copilot/`(src 레이아웃). import 는 `from copilot.xxx import ...`.
- 외부 경계(LLM, 임베딩, MCP, DB, 시계)는 **Protocol(인터페이스) 뒤에** 둔다. 구현은 생성 시 주입한다.
- 시간은 `Clock` 프로토콜로 주입한다(`datetime.now()` 직접 호출 금지, 테스트 결정성).
- 함수·클래스에 타입 힌트를 단다. `Any` 는 경계(외부 JSON)에서만.
- 설정은 `copilot.config.Settings`(pydantic-settings) 한 곳. 환경변수 접두사 `COPILOT_`.
- 로그는 표준 `logging` + JSON 포맷터. 프롬프트·답변 원문은 `DEBUG` 에서만 남긴다.
- 주석·문서·커밋 메시지는 **한국어**, 식별자는 영어.

## 4. 끝났다고 말하기 전에 반드시 돌릴 것

```bash
uv sync
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -m "not integration"
```

DB 가 필요한 단계는 추가로:

```bash
docker compose --profile dev up -d db
uv run pytest -m integration
```

하나라도 실패하면 고친다. **같은 실패를 두 번 고쳐도 안 되면 멈추고 보고한다**(아래 §6 형식). 추측으로 계속 파고들지 않는다.

## 5. 기록과 커밋

- 단계 하나가 끝나면 `PROGRESS.md` 의 "끝난 것" 표에 한 줄 추가한다: `| 단계 ID | 한 줄 내용 | 결정·주의 |`.
- 설계 판단을 했으면 `docs/DECISIONS.md` 에 ADR 한 개를 짧게 추가한다(맥락 / 결정 / 대안 / 결과, 각 1~3줄).
- 커밋 메시지는 단계 ID 로 시작한다. 예: `S-2: LLM 클라이언트 추상화와 Fake 구현`.
- 한 단계 = 커밋 1~3개. 거대한 커밋 하나에 여러 단계를 섞지 않는다.

## 6. 보고 형식(작업 끝에 이것만, 짧게)

```
## 결과: S-? (완료 | 부분 완료 | 막힘)
- 만든 것: (파일 경로 목록)
- 검증: ruff ✅ / pyright ✅ / pytest N개 통과 / integration (돌림 | 안 돌림, 이유)
- 결정한 것: (한두 줄, ADR 번호)
- 막힌 것 / 사람이 할 일: (없으면 "없음")
- 다음 단계 전에 알아야 할 것: (없으면 "없음")
```

## 7. 사용량 아끼기(이 저장소는 사용량 제한이 있는 요금제로 작업한다)

- 시작할 때 이 파일, `CODEX_TASKS.md` 의 **해당 단계 절만**, 그리고 그 단계가 "읽을 것"에 적은 파일만 읽는다. 저장소 전체를 훑지 않는다.
- 이미 있는 파일은 필요한 부분만 고친다. 통째로 다시 쓰지 않는다.
- 설명을 길게 쓰지 않는다. 결과는 §6 형식으로만 보고한다.
