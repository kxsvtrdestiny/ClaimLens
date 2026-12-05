from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    file_type: Literal["pdf", "docx", "csv", "txt"]
    content_hash: str
    current_version: int
    size_bytes: int | None = None
    parse_status: Literal["parsed"] = "parsed"
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        # SQLite does not retain timezone information on persisted UTC timestamps.
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class UploadResponse(BaseModel):
    document: DocumentResponse
    duplicate: bool


class EvidenceResponse(BaseModel):
    evidence_id: str
    document_id: str
    document_version: int
    evidence_type: str
    content: str
    locator: dict
    content_hash: str


class ErrorResponse(BaseModel):
    detail: str
