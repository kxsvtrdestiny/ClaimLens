import json
from pathlib import PurePosixPath
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.claims import Claim
from app.db.models.reports import AuditRun, Generation
from app.parsers import ParseError, parse_file
from app.providers.deepseek import ProviderError, ProviderTimeout, ProviderUnavailable
from app.schemas.documents import ErrorResponse
from app.schemas.reports import (
    AuditRequest,
    GenerateRequest,
    ReportResponse,
    RunResponse,
    VerificationProgress,
)
from app.services.claims import UnknownDocuments
from app.services.documents import MaterialRevisionConflict
from app.services.export import audit_histories, report_csv
from app.services.jobs import enqueue, progress
from app.services.reports import read_report, run_report

router = APIRouter(prefix="/api/v1", tags=["reports"])
AUDIT_IMPORT_LIMIT = 20 * 1024 * 1024
RUN_ERRORS = {code: {"model": ErrorResponse} for code in (404, 409, 502, 503, 504)}
NOT_FOUND = {404: {"model": ErrorResponse}}


def start_run(request, response, payload, filename=None):
    try:
        timings = {}
        result = run_report(
            request.app.state.engine,
            request.app.state.claim_provider,
            payload,
            filename,
            timings=timings,
        )
        response.headers["Server-Timing"] = ", ".join(
            f"{name};dur={duration * 1000:.1f}" for name, duration in timings.items()
        )
        return result
    except UnknownDocuments as error:
        raise HTTPException(404, str(error)) from error
    except MaterialRevisionConflict as error:
        raise HTTPException(409, str(error)) from error
    except ProviderUnavailable as error:
        raise HTTPException(503, str(error)) from error
    except ProviderTimeout as error:
        raise HTTPException(504, str(error)) from error
    except ProviderError as error:
        raise HTTPException(502, str(error)) from error


@router.post("/generations", response_model=RunResponse, status_code=201, responses=RUN_ERRORS)
def generate(payload: GenerateRequest, request: Request, response: Response):
    return start_run(request, response, payload)


@router.post("/audits", response_model=RunResponse, status_code=201, responses=RUN_ERRORS)
def audit(payload: AuditRequest, request: Request, response: Response):
    return start_run(request, response, payload)


@router.post(
    "/audits/import",
    response_model=RunResponse,
    status_code=201,
    responses={**RUN_ERRORS, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
)
def import_audit(
    request: Request,
    response: Response,
    file: UploadFile,
    document_ids: Annotated[list[str] | None, Form()] = None,
):
    filename = PurePosixPath((file.filename or "").replace(chr(92), "/")).name
    kind = PurePosixPath(filename).suffix.removeprefix(".").lower()
    if kind not in {"txt", "docx", "pdf"}:
        raise HTTPException(415, "Audit input must be TXT, DOCX or PDF")
    limit = min(AUDIT_IMPORT_LIMIT, request.app.state.upload_limit)
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Audit input exceeds {limit} bytes")
    try:
        text = "\n".join(fragment.content for fragment in parse_file(kind, data))
        payload = AuditRequest(text=text, document_ids=document_ids or [])
    except ParseError as error:
        raise HTTPException(422, str(error)) from error
    except ValidationError as error:
        raise HTTPException(
            422, "Audit input must be 1–80000 characters and select at most 50 materials"
        ) from error
    return start_run(request, response, payload, filename)


def get_run(request, model, run_id):
    with Session(request.app.state.engine) as session:
        run = session.get(model, run_id)
        if run is None:
            raise HTTPException(404, "Task not found")
        return RunResponse(id=run.id, report=read_report(session, run.report_id, run))


@router.get("/generations/{generation_id}", response_model=RunResponse, responses=NOT_FOUND)
def generation_detail(generation_id: str, request: Request):
    return get_run(request, Generation, generation_id)


@router.get("/audits/{audit_id}", response_model=RunResponse, responses=NOT_FOUND)
def audit_detail(audit_id: str, request: Request):
    return get_run(request, AuditRun, audit_id)


@router.get("/reports/{report_id}", response_model=ReportResponse, responses=NOT_FOUND)
def report_detail(report_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        report = read_report(session, report_id)
        if report is None:
            raise HTTPException(404, "Report not found")
        return report


@router.get("/reports/{report_id}/export", responses=NOT_FOUND)
def export_report(report_id: str, request: Request, format: Literal["json", "csv"] = "json"):
    with Session(request.app.state.engine) as session:
        session.execute(text("BEGIN"))
        report = read_report(session, report_id)
        if report is None:
            raise HTTPException(404, "Report not found")
        histories = audit_histories(session, report)

    headers = {
        "Content-Disposition": f'attachment; filename="claimlens-{report.report_id}.{format}"',
        "Cache-Control": "no-store",
    }
    if format == "csv":
        return Response(report_csv(report, histories), media_type="text/csv", headers=headers)
    payload = {"report": report.model_dump(mode="json"), "verification_history": histories}
    return Response(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        media_type="application/json",
        headers=headers,
    )


@router.get("/reports/{report_id}/verification-progress", response_model=list[VerificationProgress])
def verification_progress(report_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        return progress(session, report_id)


@router.post(
    "/reports/{report_id}/verification-progress", response_model=list[VerificationProgress]
)
def retry_pending(report_id: str, request: Request):
    with Session(request.app.state.engine) as session, session.begin():
        session.execute(text("BEGIN IMMEDIATE"))
        if not (
            session.scalar(select(AuditRun.id).where(AuditRun.report_id == report_id))
            or session.scalar(select(Generation.id).where(Generation.report_id == report_id))
        ):
            raise HTTPException(404, "Report not found")
        rows = session.scalars(
            select(Claim).where(
                Claim.report_id == report_id,
                Claim.verification_status.in_(("pending", "needs_reaudit")),
            )
        )
        for claim in rows:
            enqueue(session, claim)
        session.flush()
        return progress(session, report_id)
