"""SQLAlchemy ORM model linking collections to completed user documents."""

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class CollectionDocument(Base):
    """Many-to-many membership linking collections and documents."""

    __tablename__ = "collection_documents"

    collection_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("collections.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        index=True,
    )
    added_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    collection = relationship("Collection", back_populates="collection_documents")
    document = relationship("Document", back_populates="collection_documents")
