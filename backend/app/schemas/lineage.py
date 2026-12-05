from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.claims import ClaimResponse, Identifier, ShortText
from app.schemas.documents import EvidenceResponse

ChangeKind = Literal["added", "deleted", "modified"]


class VersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_number: int
    content_hash: str
    change_summary: str | None
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class ChangeResponse(BaseModel):
    kind: ChangeKind
    before: EvidenceResponse | None
    after: EvidenceResponse | None


class ImpactResponse(BaseModel):
    version_number: int
    claim: ClaimResponse
    evidence_ids: list[str]
    upstream_ids: list[str]


class VersionChanges(BaseModel):
    version: VersionResponse
    identical: bool = False
    changes: list[ChangeResponse]
    affected: list[ImpactResponse]


class AddDependency(BaseModel):
    upstream_id: Identifier
    rationale: ShortText


class DependencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    upstream_id: str
    downstream_id: str
    rationale: str


class GraphNode(BaseModel):
    id: str
    kind: Literal["claim", "evidence"]
    label: str
    claim: ClaimResponse | None = None
    evidence: EvidenceResponse | None = None
    filename: str | None = None
    report_available: bool = False


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation: str
    rationale: str | None = None


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
