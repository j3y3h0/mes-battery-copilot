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

## 사람이 할 일

- 없음
