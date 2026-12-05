from datetime import datetime

from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.models.documents import now


class EvidenceChange(Base):
    __tablename__ = "evidence_changes"

    id: Mapped[str] = mapped_column(primary_key=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"), index=True)
    before_id: Mapped[str | None] = mapped_column(ForeignKey("evidence.id"), index=True)
    after_id: Mapped[str | None] = mapped_column(ForeignKey("evidence.id"), index=True)
    kind: Mapped[str]


class ClaimDependency(Base):
    __tablename__ = "claim_dependencies"
    __table_args__ = (UniqueConstraint("upstream_id", "downstream_id"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    upstream_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    downstream_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    rationale: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class ClaimImpact(Base):
    __tablename__ = "claim_impacts"
    __table_args__ = (UniqueConstraint("version_id", "claim_id"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("document_versions.id"), index=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    evidence_ids: Mapped[list] = mapped_column(JSON)
    upstream_ids: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=now)
