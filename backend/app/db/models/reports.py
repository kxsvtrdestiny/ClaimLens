from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.models.documents import now


class Generation(Base):
    __tablename__ = "generations"

    id: Mapped[str] = mapped_column(primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("claim_extractions.id"), unique=True)
    instruction: Mapped[str] = mapped_column(Text)
    model: Mapped[str]
    prompt_version: Mapped[str]
    material_versions: Mapped[list] = mapped_column(JSON)
    evidence_used: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=now)


class AuditRun(Base):
    # Per-claim verification events have their own lifecycle.
    __tablename__ = "audit_runs"

    id: Mapped[str] = mapped_column(primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("claim_extractions.id"), unique=True)
    input_filename: Mapped[str | None]
    material_versions: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=now)
