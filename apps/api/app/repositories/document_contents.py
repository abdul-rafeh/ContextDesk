from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_content import DocumentContent


class DocumentContentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> DocumentContent | None:
        result = await self.session.execute(
            select(DocumentContent).where(
                DocumentContent.organization_id == organization_id,
                DocumentContent.document_id == document_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert_for_document(
        self,
        *,
        content: DocumentContent,
    ) -> DocumentContent:
        statement = (
            insert(DocumentContent)
            .values(
                id=content.id,
                organization_id=content.organization_id,
                document_id=content.document_id,
                raw_text=content.raw_text,
                normalized_text=content.normalized_text,
                character_count=content.character_count,
                word_count=content.word_count,
                page_count=content.page_count,
                extraction_method=content.extraction_method,
                content_hash=content.content_hash,
                language=content.language,
                metadata_json=content.metadata_json,
            )
            .on_conflict_do_update(
                index_elements=[DocumentContent.document_id],
                set_={
                    "raw_text": content.raw_text,
                    "normalized_text": content.normalized_text,
                    "character_count": content.character_count,
                    "word_count": content.word_count,
                    "page_count": content.page_count,
                    "extraction_method": content.extraction_method,
                    "content_hash": content.content_hash,
                    "language": content.language,
                    "metadata_json": content.metadata_json,
                },
            )
            .returning(DocumentContent)
        )
        result = await self.session.execute(statement)
        await self.session.flush()
        return result.scalar_one()
