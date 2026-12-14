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

## 사람이 할 일

- 실제 모델 평가: `.env` 에 클라우드 또는 사내 모델 값을 채우고 `uv run python -m copilot.cli eval --profile cloud --out eval/results/cloud-<모델>-<날짜>` 실행, 리포트를 커밋한다.
- GPU 서버에서 `onprem` 프로필 실측: `docs/SIZING.md` 빈칸 채우기(모델·GPU·날짜·커밋 기록).
- 실제 MES 연결 시험: MES 저장소에서 API 를 띄우고 읽기 전용 토큰을 받은 뒤 `COPILOT_MES_MCP_ENABLED=true`, `COPILOT_MES_MCP_ARGS='["run","--project","<MES 경로>/src/backend/Mes.Mcp"]'`, `MES_API_URL`, `MES_MCP_TOKEN` 을 넣고 서버를 띄워 도구 6개가 등록되는지 본다.
