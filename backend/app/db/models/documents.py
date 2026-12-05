from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def now():
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("file_type", "content_hash"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    filename: Mapped[str]
    file_type: Mapped[str]
    storage_path: Mapped[str]
    content_hash: Mapped[str]
    current_version: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now)


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_number"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    version_number: Mapped[int]
    content_hash: Mapped[str]
    storage_path: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)
    change_summary: Mapped[str | None]


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"))
    evidence_type: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    locator_json: Mapped[dict] = mapped_column(JSON)
    content_hash: Mapped[str]
    position: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)
