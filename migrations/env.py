from alembic import context
from sqlalchemy.engine import Connection

from copilot.config import Settings
from copilot.db.models import Base
from copilot.db.session import create_engine, run_db


def migrate(connection: Connection) -> None:
    if connection.dialect.name != "postgresql":
        raise ValueError("마이그레이션에는 PostgreSQL URL이 필요합니다")
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def online() -> None:
    engine = create_engine(Settings())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


run_db(online())
