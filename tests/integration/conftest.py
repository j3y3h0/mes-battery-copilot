import os

import pytest
from alembic import command
from alembic.config import Config


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.getenv("COPILOT_TEST_DATABASE_URL")
    if not url:
        pytest.skip("COPILOT_TEST_DATABASE_URL로 전용 PostgreSQL 테스트 DB를 지정하세요")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("COPILOT_DATABASE_URL", url)
        command.upgrade(Config("alembic.ini"), "head")
    return url
