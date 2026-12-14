"""pgvector 코사인 검색. 권한은 SQL 에서 먼저 거른다(ADR-005)."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.ext.asyncio import AsyncSession

from copilot.db.models import Chunk, Document


async def vector_search(
    session: AsyncSession, query: Sequence[float], roles: Sequence[str], k: int
) -> list[tuple[str, float]]:
    if not roles:
        return []
    distance = Chunk.embedding.cosine_distance(list(query))
    rows = await session.execute(
        select(Chunk.id, distance.label("distance"))
        .join(Document)
        .where(Document.acl_roles.overlap(array(list(roles))))
        .order_by(distance, Chunk.id)
        .limit(k)
    )
    return [(str(cid), 1.0 - float(dist)) for cid, dist in rows]
