from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, field_validator


class RecentReport(BaseModel):
    id: str
    kind: Literal["audit", "generation"]
    title: str
    created_at: datetime
    claim_count: int
    pending_count: int
    contradicted_count: int

    @field_validator("created_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class DashboardResponse(BaseModel):
    material_count: int
    audit_count: int
    claim_count: int
    pending_count: int
    contradicted_count: int
    recent_reports: list[RecentReport]
