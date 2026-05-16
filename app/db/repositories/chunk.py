from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.chunk import Chunk
from app.db.repositories.base import BaseRepository


class ChunkRepository(BaseRepository[Chunk]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Chunk, session)

    async def get_by_document_id(self, document_id: UUID) -> list[Chunk]:
        result = await self.session.execute(
            select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
        )
        return list(result.scalars().all())

    async def get_by_embedding_version(self, embedding_model_version: str) -> list[Chunk]:
        result = await self.session.execute(
            select(Chunk)
            .where(Chunk.embedding_model_version == embedding_model_version)
            .order_by(Chunk.id)
        )
        return list(result.scalars().all())

    async def get_by_ids(self, chunk_ids: list[UUID]) -> list[Chunk]:
        result = await self.session.execute(select(Chunk).where(Chunk.id.in_(chunk_ids)))
        return list(result.scalars().all())

    async def update_embedding(
        self,
        chunk: Chunk,
        faiss_index_id: int,
        embedding_vector: bytes,
    ) -> Chunk:
        chunk.faiss_index_id = faiss_index_id
        chunk.embedding_vector = embedding_vector
        await self.session.flush()
        return chunk
