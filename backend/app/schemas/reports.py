from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.claims import ClaimResponse, Identifier, RelationResponse
from app.schemas.verification import Status

ReportText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80000)
]


class GenerateRequest(BaseModel):
    instruction: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
    ]
    document_ids: list[Identifier] = Field(min_length=1, max_length=50)


class AuditRequest(BaseModel):
    text: ReportText
    document_ids: list[Identifier] = Field(default_factory=list, max_length=50)


class GeneratedText(BaseModel):
    text: ReportText


class MaterialVersion(BaseModel):
    document_id: str
    filename: str
    version_id: str
    document_version: int
    content_hash: str


class GenerationEvidence(BaseModel):
    evidence_id: str
    document_id: str
    locator: dict
    excerpt: str


class ReportClaim(ClaimResponse):
    relations: list[RelationResponse]


class ReportResponse(BaseModel):
    report_id: str
    kind: Literal["generation", "audit"]
    text: str
    model: str
    claims: list[ReportClaim]
    material_versions: list[MaterialVersion]
    input_filename: str | None = None
    instruction: str | None = None
    generation_prompt_version: str | None = None
    generation_evidence: list[GenerationEvidence] = Field(default_factory=list)


class RunResponse(BaseModel):
    id: str
    report: ReportResponse


class VerificationProgress(BaseModel):
    id: str
    status: Status
    task: Literal["queued", "running", "failed", "complete"] | None
    error: str | None
