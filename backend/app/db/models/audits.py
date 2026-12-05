from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base
from app.db.models.documents import now


class Audit(Base):
    __tablename__ = "audits"

    id: Mapped[str] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    verification_status: Mapped[str]
    reason: Mapped[str] = mapped_column(Text)
    evidence_ids_json: Mapped[list] = mapped_column(JSON)
    citations_json: Mapped[list] = mapped_column(JSON)
    rule_results_json: Mapped[list] = mapped_column(JSON)
    model_result_json: Mapped[dict | None] = mapped_column(JSON)
    model: Mapped[str | None]
    reviewed_at: Mapped[datetime] = mapped_column(default=now)
