from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class VerificationJob(Base):
    __tablename__ = "verification_jobs"

    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String(12), index=True)
    lease_until: Mapped[datetime | None]
    token: Mapped[str | None]
    error: Mapped[str | None]
