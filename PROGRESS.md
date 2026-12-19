# PROGRESS

## 끝난 것

| 단계 | 내용 | 결정·주의 |
|---|---|---|
| S-0 | Python 패키지, 단위 테스트, CI 구성 | Python 3.12 기준, 의존성은 uv.lock으로 재현 |
| S-1 준비 | Windows localhost SQLite 설비 데모와 서버 설정 예제 | S-1 앱은 별도 진입점, 운영 DB는 PostgreSQL |
| S-1 | 앱 팩토리·설정·요청 추적·헬스체크 | 로컬 데모별 진입점 유지 |
| S-2 | OpenAI 호환 클라이언트와 스크립트 Fake, 프로필 | 외부 API 테스트는 모의 응답 사용 |
| S-3 | pgvector compose, SQLAlchemy 모델, Alembic 0001, CI integration 잡 | 임베딩 차원은 `COPILOT_EMBED_DIM` 하나(기본 1024) |
| S-4 | 임베딩 클라이언트(OpenAI 호환·Fake), 가상 문서 8개, 청킹, 멱등 적재 CLI | ADR-006. 내용 해시 또는 임베딩 모델이 바뀐 문서만 다시 적재. 문서 ID·알람 코드는 MES PLC_MAP 과 맞춤 |
| S-5 | 하이브리드 검색(pgvector + Kiwi BM25 + RRF), 문서 권한 필터(SQL + 결과 로드 2중), `search` CLI | ADR-007. 코드 질의어 3배 가중. 하이브리드 vs 벡터 단독 비교는 실제 임베딩으로 S-9 에서 측정(Fake 로는 의미 없음) |
| S-6 | 도구 레지스트리(조회 전용만, JSON Schema 인자 검증, 예외 대신 실패 결과), 숫자 추출 공용 함수, 문서 검색 도구, MES MCP 어댑터 + 가짜 MES 도구 6개 | ADR-008. MCP Python SDK 2.x(`mcp.Client`) 사용. 근거 ID: `doc:<청크 8자>`, `mes:<도구>#<문장 번호>` |
| S-7 | 툴콜 에이전트 루프(이벤트 스트림), 시스템 프롬프트 v1, 근거 검사 가드레일(숫자·인용·ID), 1회 재작성, 대체 답 | ADR-009. 스트리밍은 검사 통과 후 나눠 보냄. 계산 문장은 의도적으로 막힘 |
| S-8 | `/v1/chat`(JSON·SSE), JWT 역할 인증(만료는 앱 시계), 개발용 토큰 라우트(prod 에서 제거), 감사 로그(DB·메모리), `/v1/audit`(admin), `fake` 프로필용 규칙 기반 데모 모델 | ADR-010. 운영 서명 키 32자 이상 강제. 질문 2000자·대화 기록 20개·user/assistant 만 |
| S-9 | 골든셋 30문항, 평가 하네스(recall@5·도구 정확도·포함 충족·거절·권한 누출·가드·대체 답·p50/p95), `eval` CLI, 규칙 기준선 리포트 커밋, CI 스모크(누출 시 실패) | `docs/EVAL.md`. demo-rules 기준선: 도구 80.0 %, 포함 80.0 %, 누출 0(가상·규칙 기준선, 모델 성능 아님) |
| S-10 | Dockerfile(멀티스테이지·비루트·헬스체크), entrypoint(마이그레이션→적재→API), compose 프로필 dev·onprem(vLLM·TEI)·demo(Ollama), `${VAR:-기본값}` 프로필 치환, DEPLOY·SIZING 문서, CI docker 잡 | ADR-011. 로컬에서 이미지 빌드·컨테이너 healthy·readyz 확인. onprem 은 GPU 가 없어 문법만 검사 |
| S-11 | `docs/ARCHITECTURE.md`(구성도·순서도·모듈 책임·Protocol 경계), README 첫 화면, ADR 001~011 코드 경로 점검, 문서 링크·ADR 검사 테스트 | 골격(S-0~S-11) 완료. 다음 작업 지시서는 [CODEX_TASKS_2.md](CODEX_TASKS_2.md) |
| N-2 | 골든셋 100문항, 대화 기록 전달, 분포·근거·문서 권한 테스트 | [v2 규칙 기준선](eval/results/baseline-demo-rules-v2/report.md) |
| N-3a | 생성 모델 없이 검색 방식별 recall@1·recall@5·MRR@10 평가 | `eval-search`로 JSON·Markdown 출력 |
| N-4a | HTTP 리랭커와 원순서 복귀, API·CLI·평가 설정 연결 | 기본 꺼짐. 사내 모델 비교는 N-4b |
| N-8 | 개발 서버 동시 요청과 SSE 첫 토큰 지연 측정 | GPU 실측은 별도 진행 |
| N-6a | 제목·고정 길이·표 행 묶음 전략 선택 및 재적재 검사 | ADR-006, 기본 heading 유지 |
| N-9 | MES JWT 검증·역할 매핑, HS256·RS256 지원 | ADR-012. 외부 인증에서 개발용 토큰 발급 차단 |
| N-10 | [MES 웹 채팅 패널](https://github.com/j3y3h0/mes-battery-formation/commit/e3017da4b8bd8ce4f820a9f91e0fb0aeaf0010aa) · SSE·근거 원문 | 반장 OEE 조회, 작업자·품질 담당자 8D 권한 검증 |
| N-11 | 일반·SSE 채팅의 요청, 지연, 도구, 근거 검사, 대체 답, 토큰 집계 | ADR-013. [내부 수집과 경보 기준](docs/DEPLOY.md) |
| N-7a | [8D 구조화 실험](training/README.md) · 가상 보고서 300건 생성, LoRA 설정, JSON·필드 채점 | ADR-014. GPU 실측은 N-7b |
| D-1 | 로컬 메모리 채팅과 Formation 연동 | Docker·DB 없이 실행, ADR-015 |
| D-2 | 규칙 기반 데모의 쓰기·개인정보 요청 거절과 정상 조회 구분 | 메모리 모드 100문항 중 거절 대상 10건 도구 미호출, 정상 90건 오거절 없음. 답변 품질 평가는 별도 |
| D-3 | [메모리 BM25 100문항 평가](eval/results/baseline-memory-d3/report.md) | 거절 10/10, 정상 오거절 0/90, 권한 누출 0건. ADR-017 |
| D-4 | MCP 연결 중단·서비스 인증 오류 분리, 다음 요청 재연결 | 실패한 요청은 재전송하지 않으며 고정값으로 대체하지 않음. ADR-018 |
| D-5 | 설비 ID별 현황판 상태·활성 알람·통신 지연 조회 | 단독 가상 데이터는 CHG-03 한 건만 제공. ADR-019 |
| D-6 | 교대 인수인계 초안에 지정 설비와 전체 라인 품질을 구분해 인용 | 부분 실패는 항목에 명시하고 인증 오류는 답변 중단. ADR-020 |
| D-8 | 설비 현황판 조회 시각과 품질 집계 종료 시각 전달 | 통신 지연 시 마지막 기록으로 구분. ADR-021 |
| I-1 | ERP 계획·수신 실적과 MES 실행, 위치별 재고 통합 조회 | 읽기 전용, ADR-022 |


## 사람이 할 일

- 실제 모델 평가: `.env` 에 클라우드 또는 사내 모델 값을 채우고 `uv run python -m copilot.cli eval --profile cloud --out eval/results/cloud-<모델>-<날짜>` 실행, 리포트를 커밋한다.
- GPU 서버에서 `onprem` 프로필 실측: `docs/SIZING.md` 빈칸 채우기(모델·GPU·날짜·커밋 기록).
- 실제 MES 연결 시험: MES 저장소에서 API 를 띄우고 읽기 전용 토큰을 받은 뒤 `COPILOT_MES_MCP_ENABLED=true`, `COPILOT_MES_MCP_ARGS='["run","--project","<MES 경로>/src/backend/Mes.Mcp"]'`, `MES_API_URL`, `MES_MCP_TOKEN` 을 넣고 서버를 띄워 도구 6개가 등록되는지 본다.

## 다음 할 일

골격 이후 순서. 위에서부터 한다. 단계별 지시(Codex 단계와 사람 단계 구분)는 [CODEX_TASKS_2.md](CODEX_TASKS_2.md).

| 순서 | 할 일 | 왜 | 완료 기준 |
|---|---|---|---|
| N-1 | 실제 모델로 골든셋 평가(클라우드 1종 + 사내 후보 1종) | 지금 숫자는 규칙 기준선이라 모델 성능이 아니다 | `eval/results/<프로필>-<모델>-<날짜>/` 커밋, EVAL.md 비교표 |
| N-3b | 실제 임베딩으로 하이브리드 vs 벡터 단독 vs 키워드 단독 측정 | ADR-007 의 가정 검증(Fake 임베딩으로는 판단 불가) | recall@5·MRR 표, ADR-007 결과 갱신 |
| N-4b | 사내 리랭커 적용 전후 비교 | 상위 5개 정밀도 | 켜고 끈 평가 비교, 지연 증가량 기록 |
| N-5 | 오픈 모델 3~4종 비교(정확도·도구 호출 성공률·지연·VRAM·라이선스·출처 국가) | 사내 도입 후보 선정 근거, 출처 제한 정책 대응 | `docs/MODELS.md` 비교표, 추천과 이유 |
| N-6b | 실제 임베딩으로 청킹 전략 비교(현재 제목 경계 vs 고정 길이 vs 표 분리) | ADR-006 결과에 남긴 실험 | recall@5 비교, ADR-006 갱신 |
| N-7b | GPU에서 8D 추출 학습과 vLLM 어댑터 서빙 | 프롬프트·RAG·LoRA 비교 | [실측표](training/README.md)와 어댑터 경로 기록 |
