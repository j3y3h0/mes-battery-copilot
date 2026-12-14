from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.config import Settings
from copilot.db.models import Chunk, Document
from copilot.db.session import create_engine, run_db


@pytest.mark.integration
def test_vector_order_and_cascade(database_url: str) -> None:
    async def exercise() -> None:
        settings = Settings(database_url=database_url)
        engine = create_engine(settings)
        try:
            async with AsyncSession(engine) as session:
                doc = Document(
                    source_path=uuid4().hex,
                    title="검증",
                    doc_type="sop",
                    acl_roles=["admin"],
                    content_hash="test",
                )
                session.add(doc)
                await session.flush()
                query = [1.0] + [0.0] * (settings.embed_dim - 1)
                for n in range(2):
                    vector = query if n else list(reversed(query))
                    session.add(
                        Chunk(
                            document_id=doc.id,
                            ordinal=n,
                            text="가상",
                            heading_path="",
                            char_count=2,
                            embedding=vector,
                            embed_model="fake",
                        )
                    )
                await session.flush()
                order = (
                    select(Chunk.ordinal)
                    .where(Chunk.document_id == doc.id)
                    .order_by(Chunk.embedding.cosine_distance(query))
                )
                assert list(await session.scalars(order)) == [1, 0]
                await session.execute(delete(Document).where(Document.id == doc.id))
                assert (
                    await session.scalar(
                        select(func.count()).select_from(Chunk).where(Chunk.document_id == doc.id)
                    )
                    == 0
                )
        finally:
            await engine.dispose()

    run_db(exercise())
