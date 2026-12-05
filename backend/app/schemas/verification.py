from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.schemas.documents import EvidenceResponse

Outcome = Literal["supported", "partially_supported", "contradicted", "unsupported", "unverifiable"]
Status = Literal["pending", Outcome, "needs_reaudit"]
Explanation = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class Citation(BaseModel):
    evidence_id: str
    quote: Annotated[str, StringConstraints(min_length=1, max_length=1500)]


class SemanticCheck(BaseModel):
    status: Outcome
    reason: Explanation
    citations: list[Citation] = Field(max_length=8)


class RuleResult(BaseModel):
    kind: Literal["number", "unit", "condition"]
    result: Literal["match", "mismatch"]
    expected: str
    observed: str
    evidence_id: str


class VerificationCitation(Citation):
    evidence: EvidenceResponse


class VerificationResult(BaseModel):
    id: str
    claim_id: str
    verification_status: Outcome
    reason: str
    citations: list[VerificationCitation]
    rule_results: list[RuleResult]
    model_result: SemanticCheck | None
    model: str | None
    reviewed_at: datetime

    @field_validator("reviewed_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
