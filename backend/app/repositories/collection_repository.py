"""SQLAlchemy repository for user-owned collections and document membership."""

from collections.abc import Sequence

from fastapi import status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.core.security import utc_now
from app.models.collection import Collection
from app.models.collection_document import CollectionDocument
from app.models.document import Document


class CollectionRepository:
    """Encapsulates strictly user-owned SQLite persistence for collections."""

    @staticmethod
    def get_by_id(db: Session, collection_id: str) -> Collection | None:
        return db.scalar(select(Collection).where(Collection.id == collection_id))

    @staticmethod
    def create(
        db: Session,
        *,
        user_id: str,
        name: str,
        description: str | None = None,
        document_ids: Sequence[str] = (),
    ) -> Collection:
        now = utc_now()
        collection = Collection(
            user_id=user_id,
            name=name,
            description=description,
            created_at=now,
            updated_at=now,
        )
        db.add(collection)
        db.flush()

        for doc_id in document_ids:
            db.add(
                CollectionDocument(
                    collection_id=collection.id,
                    document_id=doc_id,
                    added_at=now,
                )
            )

        db.commit()
        db.refresh(collection)
        return collection

    @staticmethod
    def list_for_user(
        db: Session,
        *,
        user_id: str,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
    ) -> tuple[list[tuple[Collection, int]], int]:
        filters = [Collection.user_id == user_id]
        if search:
            cleaned_search = search.strip().lower()
            if cleaned_search:
                filters.append(
                    or_(
                        func.lower(Collection.name).contains(cleaned_search),
                        func.lower(func.coalesce(Collection.description, "")).contains(
                            cleaned_search
                        ),
                    )
                )

        total = db.scalar(select(func.count(Collection.id)).where(*filters)) or 0
        offset = max(0, (page - 1) * page_size)

        doc_count_expr = func.count(Document.id).label("document_count")
        rows = db.execute(
            select(Collection, doc_count_expr)
            .outerjoin(CollectionDocument, Collection.id == CollectionDocument.collection_id)
            .outerjoin(
                Document,
                and_(
                    Document.id == CollectionDocument.document_id,
                    Document.user_id == user_id,
                    Document.processing_status != "DELETING",
                ),
            )
            .where(*filters)
            .group_by(Collection.id)
            .order_by(Collection.updated_at.desc(), Collection.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()

        return [(row[0], int(row[1] or 0)) for row in rows], int(total)

    @staticmethod
    def count_documents(db: Session, *, collection_id: str, user_id: str) -> int:
        count = db.scalar(
            select(func.count(Document.id))
            .join(CollectionDocument, CollectionDocument.document_id == Document.id)
            .join(Collection, Collection.id == CollectionDocument.collection_id)
            .where(
                Collection.id == collection_id,
                Collection.user_id == user_id,
                Document.user_id == user_id,
                Document.processing_status != "DELETING",
            )
        )
        return int(count or 0)

    @staticmethod
    def list_documents(
        db: Session,
        *,
        collection_id: str,
        user_id: str,
        search: str | None = None,
    ) -> list[Document]:
        filters = [
            Collection.id == collection_id,
            Collection.user_id == user_id,
            Document.user_id == user_id,
            Document.processing_status != "DELETING",
        ]
        if search:
            cleaned_search = search.strip().lower()
            if cleaned_search:
                filters.append(func.lower(Document.original_name).contains(cleaned_search))

        statement = (
            select(Document)
            .join(CollectionDocument, CollectionDocument.document_id == Document.id)
            .join(Collection, Collection.id == CollectionDocument.collection_id)
            .where(*filters)
            .order_by(CollectionDocument.added_at.desc(), Document.created_at.desc())
        )
        return list(db.scalars(statement).all())

    @staticmethod
    def update(
        db: Session,
        *,
        collection: Collection,
        update_name: bool,
        name: str | None,
        update_description: bool,
        description: str | None,
    ) -> Collection:
        if update_name and name is not None:
            collection.name = name
        if update_description:
            collection.description = description
        collection.updated_at = utc_now()
        db.add(collection)
        db.commit()
        db.refresh(collection)
        return collection

    @staticmethod
    def delete(db: Session, *, collection: Collection) -> None:
        db.delete(collection)
        db.commit()

    @staticmethod
    def add_document(
        db: Session,
        *,
        collection: Collection,
        document_id: str,
    ) -> None:
        existing = db.scalar(
            select(CollectionDocument).where(
                CollectionDocument.collection_id == collection.id,
                CollectionDocument.document_id == document_id,
            )
        )
        if existing is not None:
            raise AppException(
                status_code=status.HTTP_409_CONFLICT,
                error_code="DUPLICATE_COLLECTION_DOCUMENT",
                message="Document is already a member of this collection",
            )

        now = utc_now()
        db.add(
            CollectionDocument(
                collection_id=collection.id,
                document_id=document_id,
                added_at=now,
            )
        )
        collection.updated_at = now
        db.add(collection)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise AppException(
                status_code=status.HTTP_409_CONFLICT,
                error_code="DUPLICATE_COLLECTION_DOCUMENT",
                message="Document is already a member of this collection",
            ) from exc

    @staticmethod
    def remove_document(
        db: Session,
        *,
        collection: Collection,
        document_id: str,
    ) -> None:
        removed = (
            db.query(CollectionDocument)
            .filter(
                CollectionDocument.collection_id == collection.id,
                CollectionDocument.document_id == document_id,
            )
            .delete(synchronize_session=False)
        )
        if not removed:
            raise AppException(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="RESOURCE_NOT_FOUND",
                message="Document was not found in this collection",
            )

        collection.updated_at = utc_now()
        db.add(collection)
        db.commit()
