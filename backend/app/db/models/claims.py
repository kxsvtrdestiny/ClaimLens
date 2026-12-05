from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.models.documents import now


class ClaimExtraction(Base):
    __tablename__ = "claim_extractions"

    id: Mapped[str] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    document_ids: Mapped[list] = mapped_column(JSON)
    model: Mapped[str]
    prompt_version: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("claim_extractions.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    source_quote: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[str]
    entities: Mapped[list] = mapped_column(JSON)
    quantities: Mapped[list] = mapped_column(JSON)
    conditions: Mapped[list] = mapped_column(JSON)
    source_type: Mapped[str]
    source_rationale: Mapped[str] = mapped_column(Text)
    needs_human_review: Mapped[bool]
    verification_status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now)


class Relation(Base):
    __tablename__ = "relations"
    __table_args__ = (UniqueConstraint("source_node_id", "target_node_id", "relation_type"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    source_node_type: Mapped[str] = mapped_column(default="claim")
    source_node_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    target_node_type: Mapped[str] = mapped_column(default="evidence")
    target_node_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"))
    relation_type: Mapped[str]
    metadata_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=now)
