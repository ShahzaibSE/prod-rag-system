from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.embedding_model import EmbeddingModelVersion
from app.db.repositories.base import BaseRepository


class EmbeddingModelRepository(BaseRepository[EmbeddingModelVersion]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(EmbeddingModelVersion, session)

    async def get_active_model(self) -> EmbeddingModelVersion | None:
        result = await self.session.execute(
            select(EmbeddingModelVersion).where(EmbeddingModelVersion.is_active == True)  # noqa: E712
        )
        return result.scalar_one_or_none()

    async def get_by_name_version(
        self, model_name: str, version: str
    ) -> EmbeddingModelVersion | None:
        result = await self.session.execute(
            select(EmbeddingModelVersion).where(
                EmbeddingModelVersion.model_name == model_name,
                EmbeddingModelVersion.version == version,
            )
        )
        return result.scalar_one_or_none()

    async def ensure_model_registered(
        self,
        model_name: str,
        version: str,
        dimension: int,
        is_active: bool = True,
    ) -> EmbeddingModelVersion:
        existing = await self.get_by_name_version(model_name, version)
        if existing:
            return existing
        return await self.create(
            model_name=model_name,
            version=version,
            dimension=dimension,
            is_active=is_active,
        )
