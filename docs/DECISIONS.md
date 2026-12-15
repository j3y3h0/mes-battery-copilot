# 설계 결정 기록

각 결정에는 맥락, 결정, 대안, 결과와 해당 코드 경로를 기록한다. 번호는 001~011 이며 003a 는 S-1 준비 단계에서 끼워 넣은 결정이다. 그림과 모듈 책임은 [ARCHITECTURE.md](ARCHITECTURE.md).

## ADR-001 · Python과 FastAPI

- 맥락: 기존 MES는 .NET이며 AI 서비스에는 모델 평가와 서빙 도구가 필요하다.
- 결정: AI 서비스는 Python과 FastAPI로 개발하고 MES에 MCP로 연결한다.
- 대안: 기존 .NET 서비스 안에 AI 모듈을 추가한다.
- 결과: 두 서비스를 별도로 배포하고 Python 평가 도구를 활용할 수 있다.
- 코드: `src/copilot/main.py`, `pyproject.toml`

## ADR-002 · OpenAI 호환 API

- 맥락: 클라우드에서 시작해 폐쇄망 모델 서버로 이전할 계획이다.
- 결정: OpenAI 호환 HTTP API를 사용하고 모델과 base_url은 설정에서 지정한다.
- 대안: 모델 제공자별 SDK를 각각 연동한다.
- 결과: 같은 호출 코드를 클라우드와 vLLM·Ollama 서버에 사용할 수 있다.
- 코드: `src/copilot/llm/openai_compat.py`, `src/copilot/llm/factory.py`, `config/providers.yaml`

## ADR-003 · 직접 구현하는 도구 호출 루프

- 맥락: 도구를 선택한 이유와 답변의 수치 근거를 재현할 수 있어야 한다.
- 결정: 도구 선택과 응답 검사를 명시적인 루프로 구현한다.
- 대안: 범용 에이전트 프레임워크에 실행을 위임한다.
- 결과: 고정 응답을 주입해 각 단계의 선택과 종료 조건을 테스트할 수 있다.
- 코드: `src/copilot/agent/loop.py`, `src/copilot/llm/fake.py`

## ADR-003a · Windows 로컬 더미 저장소

- 맥락: S-1 전에 DB 서버 없이 localhost에서 가상 데이터를 조회해야 한다.
- 결정: 로컬 데모만 표준 라이브러리 SQLite를 사용하고 운영 설정은 별도 예제로 제공한다.
- 대안: 메모리 더미는 재시작 때 상태를 잃고, PostgreSQL 컨테이너는 Docker가 필요하다.
- 결과: 로컬에서 설치 없이 데이터를 유지할 수 있다. 운영용 pgvector 검색은 S-3 이후 PostgreSQL에서 검증한다.
- 코드: `scripts/local_demo.py`

## ADR-004 · 본문 도구 호출

일부 로컬 모델은 호출 객체를 본문에 쓴다. 해당 프로필에서만 JSON 객체를 복원한다. 기본 프로필은 본문을 그대로 전달한다.

- 코드: `src/copilot/llm/openai_compat.py`(`tool_call_fallback`), `config/providers.yaml`

## ADR-005 · Postgres + pgvector

- 맥락: 사내 운영에서는 DB 를 하나 더 들이는 비용(백업·권한·모니터링)이 크다.
- 결정: 벡터 검색도 PostgreSQL 의 pgvector 로 한다. 문서 권한은 `documents.acl_roles` 배열을 SQL 로 거른다.
- 대안: 전용 벡터 DB(Qdrant 등).
- 결과: 운영 대상이 하나다. 수백만 청크 규모가 되면 전용 DB 를 다시 검토한다.
- 코드: `docker-compose.yml`(`db`), `src/copilot/db/models.py`, `migrations/`

## ADR-006 · 청킹 규칙: 제목 경계 + 표 보존

- 맥락: SOP·매뉴얼은 제목 단위로 절차가 끊기고, 기준값은 표에 몰려 있다. 표가 잘리면 "기준 → 조치" 행이 맥락을 잃는다.
- 결정: `#`~`###` 제목 경계로 먼저 자르고, 800자를 넘으면 문단 경계에서 다시 자른다(긴 문단만 100자 겹침). 표는 길어도 한 청크로 둔다. 임베딩 입력에는 문서 제목과 제목 경로를 앞에 붙인다.
- 대안: 고정 길이 토큰 창(구현은 쉽지만 표·절차가 잘린다).
- N-6a에서는 기본 heading의 표 보존과 기존 해시를 유지한다. 다른 전략이나 길이·겹침 설정은 문서 해시와 함께 SHA-256으로 기록한다. 기존 컬럼으로 변경을 감지하며 기본 설정으로 돌아올 때도 재적재한다. 실제 임베딩 비교는 N-6b에서 수행한다.
- 코드: `src/copilot/rag/chunking.py`, `src/copilot/rag/ingest.py`

## ADR-007 · 한국어 키워드 검색: Kiwi 형태소 + BM25, 코드 가중치

- 맥락: 현장 질문은 "CHG_CONTACT_NG 알람이 CHG-03에서 뜨면…"처럼 코드와 조사 붙은 한국어가 섞인다. Postgres 기본 전문검색(`to_tsvector('simple')`)은 조사를 떼지 못하고, `CHG-03에서` 를 한 덩어리로 본다.
- 결정: 알람 코드·설비 ID·레시피 코드를 정규식으로 먼저 한 토큰으로 뽑고, 나머지는 Kiwi 형태소 분석으로 내용어(명사·동사·형용사 어근·외국어·숫자)만 남긴다. BM25 는 메모리 인덱스(`rank-bm25`)로 두고 적재 후 다시 만든다. 질의의 코드 토큰은 3번 반복해 가중치를 준다(코드는 정밀한 단서인데 같은 문서 안 청크마다 반복돼 IDF 가 낮아지기 때문). 벡터와 키워드는 RRF(k=60)로 섞는다.
- 대안: Postgres `pg_bigm`·`pgroonga` 확장(사내 DB 에 확장 설치 승인이 필요), 형태소 없는 공백 분리(조사 때문에 재현율이 낮다).
- 결과: 청크가 수십만 개를 넘으면 메모리 BM25 를 DB 쪽 검색으로 옮겨야 한다. 하이브리드가 벡터 단독보다 나은지는 Fake 임베딩(단어 해시라 코드를 이미 잘 맞춤)으로는 판단할 수 없어, 실제 임베딩 모델로 S-9 평가에서 측정한다.
- N-4a: 권한 필터를 통과한 후보만 선택적으로 사내 HTTP 서버에 전송한다. 서버 오류 시 RRF 순서를 유지한다. 실제 모델의 효과와 지연은 N-4b에서 측정한다.
- 코드: `src/copilot/rag/tokenize.py`, `keyword.py`, `vector.py`, `hybrid.py`, `rerank.py`

## ADR-008 · MES 는 조회 전용 MCP 경계로만 본다

- 맥락: MES DB 를 직접 읽으면 MES 의 인증·권한·감사·조회 기간 제한을 우회하고, 숫자를 이 서비스가 다시 계산하게 된다.
- 결정: MES 는 MES 저장소의 `Mes.Mcp`(stdio, 읽기 전용 토큰) 도구로만 조회한다. 도구 목록과 인자 스키마는 `list_tools` 결과를 그대로 쓰고, `readOnlyHint` 가 참인 도구만 등록한다(레지스트리도 `read_only` 가 아니면 거부). MES 응답의 문장·근거(`McpAnswer`)를 `Evidence` 로 옮기며 숫자를 새로 만들지 않는다. 개발·CI 는 같은 응답 형식의 가짜 도구 6개를 쓴다(`COPILOT_MES_MCP_ENABLED=false`).
- 대안: MES DB 읽기 전용 계정, MES REST API 직접 호출.
- 결과: MES 쪽 권한·감사가 그대로 적용되고 두 저장소는 프로토콜로만 묶인다. 실제 MES 연결 시험은 사람이 MES 를 띄워 한다(PROGRESS "사람이 할 일").
- 코드: `src/copilot/tools/mes_mcp.py`, `src/copilot/tools/base.py`

## ADR-009 · 근거 검사 + 한 번 다시 쓰기 + 근거만으로 만든 대체 답

- 맥락: 모델이 숫자를 지어내거나 반올림·계산하면 현장에서는 틀린 판단으로 이어진다. 프롬프트 규칙만으로는 막을 수 없다.
- 결정: 최종 답의 숫자를 모두 뽑아 도구 근거의 숫자와 대조한다(날짜·시각·목록 번호·질문에 사용자가 쓴 숫자는 제외). 숫자가 있는 문장은 `[근거: ID]` 를 달아야 하고, 없는 ID 를 인용하면 실패다. 실패하면 피드백을 붙여 **한 번만** 다시 쓰게 하고, 또 실패하거나 단계 상한(`max_agent_steps`)을 넘으면 근거 문장을 그대로 옮긴 대체 답을 낸다. 숫자 추출은 MES 응답을 근거로 바꿀 때와 같은 함수(`extract_numbers`)를 쓴다. 대화 기록에서는 user·assistant 텍스트만 받는다(system·tool 주입 차단).
- 대안: LLM 판정자(LLM-as-judge)로 사실성 검사(비결정적이고 비용이 든다), 검사 없이 출처만 표시.
- 결과: 모델이 이상해도 근거 밖 숫자는 나가지 않는다. 대신 "4.8% 는 1.1% 의 약 4배" 같은 계산 문장은 막힌다(의도한 제한). 스트리밍은 검사를 통과한 최종 답을 나눠 보낸다(첫 글자 지연이 생긴다). 대체 답 비율은 평가(S-9)에서 지표로 본다.
- 코드: `src/copilot/agent/guard.py`, `src/copilot/agent/loop.py`, `src/copilot/agent/prompts.py`

## ADR-010 · 권한은 검색 단계(SQL)에서 거르고 프롬프트에 맡기지 않는다

- 맥락: "operator 에게는 8D 내용을 말하지 마라" 같은 프롬프트 규칙은 우회(프롬프트 인젝션·모델 실수)될 수 있다.
- 결정: 역할은 JWT(`sub`, `roles`, `exp`) 에서만 오고, 문서 검색 도구는 역할을 인자로 받지 않는다(모델이 바꿀 수 없다). pgvector 검색 SQL 과 키워드 인덱스에서 `acl_roles` 로 먼저 거르고, 결과 로드 때 한 번 더 확인한다. 모델은 권한 밖 문서를 아예 보지 못한다. 토큰 만료도 앱 시계(Clock)로 검사한다. 개발용 토큰 발급 라우트는 `env=prod` 에서 붙이지 않는다. 감사 로그(질문·답·도구·근거 ID·가드 결과·모델)는 요청마다 남기되 저장 실패가 응답을 막지 않는다.
- 대안: 검색 후 프롬프트로 필터링 지시, 역할별 인덱스 분리(문서가 여러 역할에 걸치면 중복).
- 결과: 권한 누출은 평가(S-9)에서 0 이어야 하는 지표로 본다. 다음 단계: MES 가 발급한 JWT 를 그대로 받도록 검증 키·클레임을 맞춘다.
- 코드: `src/copilot/api/auth.py`, `src/copilot/rag/vector.py`, `src/copilot/rag/hybrid.py`, `src/copilot/audit.py`

## ADR-011 · 배포 프로필 3종과 전환 절차

- 맥락: 같은 코드가 개발(실제 모델 없음), 사내 GPU 서버(폐쇄망), 노트북 시연에서 돌아야 한다.
- 결정: compose 프로필 `dev`·`onprem`·`demo` 와 LLM 프로필 `fake`·`cloud`·`onprem`·`ollama` 를 분리한다. 프로필 값은 `${VAR:-기본값}` 으로 바꿀 수 있게 하고, 앱 이미지는 시작 시 마이그레이션·멱등 적재 후 API 를 띄운다. 모델 서버(vLLM)·임베딩 서버(TEI)는 가중치를 로컬 볼륨에서 읽고 `HF_HUB_OFFLINE=1` 로 둔다. 클라우드→사내 전환은 같은 골든셋 평가 두 번으로 판단한다(`docs/DEPLOY.md` 2절).
- 대안: 쿠버네티스 매니페스트(개인 포트폴리오 범위를 넘음), 모델 서버를 앱 안에 내장(ADR-002 와 충돌, 이미지가 무거워짐).
- 결과: CI 는 `dev` 프로필만 실제로 띄우고 나머지는 문법만 검사한다. GPU 구성은 `docs/SIZING.md` 의 틀을 실측으로 채워야 한다.
- 코드: `Dockerfile`, `docker-compose.yml`, `scripts/entrypoint.sh`, `config/providers.yaml`
