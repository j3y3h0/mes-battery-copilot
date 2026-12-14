# 아키텍처

가상 공장·개인 프로젝트다. 설계 결정의 이유는 [DECISIONS.md](DECISIONS.md), 평가는 [EVAL.md](EVAL.md), 배포는 [DEPLOY.md](DEPLOY.md) 에 있다.

## 1. 전체 구성

```mermaid
flowchart LR
    U["사용자<br/>(작업자·반장·품질·관리자)"] -->|JWT| API["FastAPI<br/>/v1/chat · SSE · /v1/audit"]
    API --> AG["에이전트 루프<br/>(툴콜 · 근거 검사 · 재작성)"]
    AG --> REG["도구 레지스트리<br/>(조회 전용만)"]
    REG --> DS["문서 검색 도구"]
    REG --> MCP["MES MCP 어댑터"]
    DS --> HY["하이브리드 검색<br/>pgvector + Kiwi BM25 → RRF"]
    HY --> PG[("PostgreSQL + pgvector<br/>문서·청크·ACL·감사 로그")]
    MCP -->|stdio, 읽기 전용 토큰| MES["MES 저장소 Mes.Mcp<br/>(개발·CI 는 가짜 도구 6개)"]
    AG --> LLM["LLMClient<br/>(OpenAI 호환)"]
    HY --> EMB["EmbeddingClient<br/>(OpenAI 호환)"]
    LLM --> P{{"프로필<br/>fake · cloud · onprem(vLLM) · ollama"}}
    EMB --> P
    API --> AU["감사 로그"] --> PG
    ING["ingest CLI<br/>(청킹 · 멱등 적재)"] --> PG
    EV["eval CLI<br/>(골든셋 30문항)"] --> AG
```

- 모델·임베딩 서버는 OpenAI 호환 HTTP 로만 부른다. 클라우드 ↔ 사내 전환은 `.env` 의 프로필 값만 바뀐다(ADR-002, ADR-011).
- MES 데이터는 MES 저장소의 MCP 도구로만 본다. 이 서비스는 MES DB 에 접속하지 않는다(ADR-008).

## 2. 한 질문의 순서

```mermaid
sequenceDiagram
    autonumber
    participant U as 사용자
    participant A as API (/v1/chat)
    participant G as 에이전트 루프
    participant L as LLM
    participant T as 도구(문서 검색·MES)
    participant C as 근거 검사
    participant D as 감사 로그
    U->>A: 질문 + JWT
    A->>A: 토큰 검증(역할·만료는 앱 시계)
    A->>G: 질문, 역할, 대화 기록(user·assistant 만)
    loop 최대 max_agent_steps
        G->>L: 메시지 + 도구 스키마
        L-->>G: 도구 호출 또는 최종 답
        G->>T: 인자 검증(JSON Schema) 후 실행, 역할은 컨텍스트로만 전달
        T-->>G: 근거(Evidence: ID·출처·본문·숫자)
    end
    G->>C: 최종 답 검사(숫자 ⊂ 근거 숫자, [근거: ID] 인용)
    alt 실패
        G->>L: 피드백 붙여 한 번만 다시 쓰기
        G->>C: 다시 검사
        opt 또 실패
            G->>G: 근거 문장만으로 대체 답
        end
    end
    G-->>A: 답·근거·도구 기록·가드 결과
    A->>D: 질문·답·도구·근거 ID·가드·모델 기록(실패해도 응답은 나감)
    A-->>U: JSON 또는 SSE(tool_start → tool_end → token… → done)
```

## 3. 모듈별 책임

| 모듈 | 책임 | 단계 |
|---|---|---|
| `src/copilot/main.py` | 앱 팩토리. 설정을 읽어 LLM·임베딩·검색·도구·에이전트·감사 저장소를 조립한다 | S-1, S-8 |
| `src/copilot/config.py` | 환경변수 설정(`COPILOT_*`), 운영 서명 키 길이 검사 | S-1 |
| `src/copilot/llm/` | `LLMClient`·`EmbeddingClient` 와 OpenAI 호환 구현, Fake, 규칙 기반 데모 모델, 프로필 팩토리 | S-2, S-4, S-8 |
| `src/copilot/db/`, `migrations/` | SQLAlchemy 모델(문서·청크·감사), 세션, Alembic | S-3 |
| `src/copilot/rag/chunking.py`, `ingest.py` | 제목 경계·표 보존 청킹, 내용 해시 기준 멱등 적재 | S-4 |
| `src/copilot/rag/tokenize.py`, `keyword.py`, `vector.py`, `hybrid.py` | 코드 토큰 보존 형태소 분석, BM25, ACL 필터 벡터 검색, RRF 하이브리드 | S-5 |
| `src/copilot/tools/` | 도구 계약·레지스트리(조회 전용·인자 검증), 문서 검색 도구, MES MCP 어댑터와 가짜 MES, 숫자 추출 | S-6 |
| `src/copilot/agent/` | 툴콜 루프·이벤트 스트림, 시스템 프롬프트, 근거 검사 가드 | S-7 |
| `src/copilot/api/` | `/v1/chat`(JSON·SSE), JWT 인증·역할, 개발용 토큰, 헬스체크 | S-1, S-8 |
| `src/copilot/audit.py` | 감사 기록(DB·메모리), 저장 실패 격리 | S-8 |
| `src/copilot/eval/` | 골든셋 로드, 지표 계산, 리포트(md·json·jsonl) | S-9 |
| `src/copilot/cli.py` | `ingest`·`search`·`eval` 명령 | S-4, S-5, S-9 |
| `Dockerfile`, `docker-compose.yml`, `scripts/entrypoint.sh` | 이미지·배포 프로필(dev·onprem·demo)·시작 순서 | S-10 |

## 4. 경계(Protocol)

바깥 시스템과 바꿔 끼울 부분은 모두 `typing.Protocol` 로 두고, 테스트는 가짜 구현을 주입한다.

| Protocol | 위치 | 실제 구현 | 테스트·개발 구현 |
|---|---|---|---|
| `LLMClient` | `src/copilot/llm/base.py` | `OpenAICompatClient`(클라우드·vLLM·Ollama) | `FakeLLMClient`(fake.py, 고정 응답 스크립트), `DemoRulesLLM`(demo.py) |
| `EmbeddingClient` | `src/copilot/llm/embedding.py` | `OpenAICompatEmbeddingClient`(클라우드·TEI) | `FakeEmbeddingClient`(단어 해시) |
| `Tool` | `src/copilot/tools/base.py` | `SearchDocumentsTool`, `McpToolAdapter` | `FakeMesTool` 6개 |
| `Retriever` | `src/copilot/tools/doc_search.py` | `HybridRetriever` | 테스트용 고정 검색기 |
| `Reranker` | `src/copilot/rag/hybrid.py` | (다음 단계: 교차 인코더 서버) | `NoopReranker` |
| `AuditSink` | `src/copilot/audit.py` | `DbAuditSink` | `MemoryAuditSink` |
| `Clock` | `src/copilot/clock.py` | `SystemClock` | `FixedClock` |

## 5. 지키는 규칙

- 에이전트에는 조회 전용 도구만 등록된다. 쓰기·승인 요청은 거절한다(평가 지표 "거절").
- 권한은 검색 SQL 에서 거른다. 모델은 권한 밖 문서를 보지 못한다(ADR-010, 평가 지표 "권한 누출" = 0).
- 답의 숫자는 도구 근거에 있는 숫자만 허용한다(ADR-009).
- 모델 이름은 코드에 쓰지 않고 `config/providers.yaml` 과 `.env` 로만 정한다.
