#!/bin/sh
# 컨테이너 시작: 마이그레이션 → 문서 적재(멱등) → API.
# COPILOT_INGEST_ON_START=false 로 적재를 건너뛸 수 있다(임베딩 서버가 아직 없을 때 등).
set -eu
alembic upgrade head
if [ "${COPILOT_INGEST_ON_START:-true}" = "true" ]; then
  python -m copilot.cli ingest --corpus corpus
fi
exec uvicorn copilot.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers
