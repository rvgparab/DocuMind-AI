"""SQLAlchemy ORM models package.

Importing models here ensures Alembic autogenerate discovers every table
attached to `Base.metadata`.
"""

from app.models.auth_session import AuthSession
from app.models.citation import Citation
from app.models.collection import Collection
from app.models.collection_document import CollectionDocument
from app.models.conversation import Conversation
from app.models.conversation_document import ConversationDocument
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage
from app.models.message import Message
from app.models.processing_job import ProcessingJob
from app.models.report_citation import ReportCitation
from app.models.report_document import ReportDocument
from app.models.research_report import ResearchReport
from app.models.user import User

__all__ = [
    "AuthSession",
    "Citation",
    "Collection",
    "CollectionDocument",
    "Conversation",
    "ConversationDocument",
    "Document",
    "DocumentChunk",
    "DocumentPage",
    "Message",
    "ProcessingJob",
    "ReportCitation",
    "ReportDocument",
    "ResearchReport",
    "User",
]
