from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.documents import EvidenceResponse
from app.schemas.verification import Status

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
ClaimText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=64)]
SourceType = Literal[
    "direct", "paraphrased", "synthesized", "inferred", "external", "model_generated"
]
RelationType = Literal["PARAPHRASES", "DERIVED_FROM", "SYNTHESIZED_FROM", "EXTERNAL_REFERENCE"]


class ExtractRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
    document_ids: list[Identifier] = Field(default_factory=list, max_length=50)


class Quantity(BaseModel):
    value: ShortText
    unit: ShortText | None


class DraftClaim(BaseModel):
    text: ClaimText
    source_quote: Annotated[str, StringConstraints(min_length=1, max_length=12000)]
    claim_type: ShortText
    entities: list[ShortText] = Field(max_length=20)
    quantities: list[Quantity] = Field(max_length=20)
    conditions: list[ShortText] = Field(max_length=20)


class DraftClaims(BaseModel):
    claims: list[DraftClaim] = Field(max_length=30)


class SourceAssessment(BaseModel):
    source_type: SourceType
    rationale: ClaimText
    evidence_ids: list[Identifier] = Field(max_length=5)
    needs_human_review: bool


class SourceAssessments(BaseModel):
    assessments: list[SourceAssessment] = Field(max_length=30)


class ClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    report_id: str
    text: str
    source_quote: str
    claim_type: str
    entities: list[str]
    quantities: list[Quantity]
    conditions: list[str]
    source_type: SourceType
    source_rationale: str
    needs_human_review: bool
    verification_status: Status
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class ExtractedClaim(ClaimResponse):
    candidates: list[EvidenceResponse]


class ExtractionResponse(BaseModel):
    report_id: str
    model: str
    claims: list[ExtractedClaim]


class RelationResponse(BaseModel):
    id: str
    source_node_type: Literal["claim"] = "claim"
    source_node_id: str
    target_node_type: Literal["evidence"] = "evidence"
    target_node_id: str
    relation_type: RelationType
    evidence: EvidenceResponse
