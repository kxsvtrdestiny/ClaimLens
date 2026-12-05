from pathlib import PurePosixPath
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.parsers import PARSERS, ParseError
from app.schemas.documents import ErrorResponse
from app.schemas.lineage import (
    AddDependency,
    DependencyResponse,
    GraphResponse,
    ImpactResponse,
    VersionChanges,
    VersionResponse,
)
from app.services.lineage import (
    MissingRecord,
    VersionConflict,
    add_dependency,
    describe_version,
    graph_for_claim,
    impact_rows,
    list_versions,
    process_version,
    require_document_record,
)

router = APIRouter(prefix="/api/v1", tags=["lineage"])
NOT_FOUND = {404: {"model": ErrorResponse}}
CONFLICT = {**NOT_FOUND, 409: {"model": ErrorResponse}}
UPLOAD_ERRORS = {**CONFLICT, **{code: {"model": ErrorResponse} for code in (413, 415, 422)}}


@router.get("/documents/{id}/versions", response_model=list[VersionResponse], responses=NOT_FOUND)
def versions(id: str, request: Request):
    with Session(request.app.state.engine) as session:
        try:
            require_document_record(session, id)
            return list_versions(session, id)
        except MissingRecord as error:
            raise HTTPException(404, str(error)) from error


@router.get("/documents/{id}/versions/{number}", response_model=VersionChanges, responses=NOT_FOUND)
def version_detail(id: str, number: int, request: Request):
    with Session(request.app.state.engine) as session:
        try:
            return describe_version(session, id, number)
        except MissingRecord as error:
            raise HTTPException(404, str(error)) from error


def handle_file(request, id, file, summary, *, preview):
    kind = PurePosixPath(file.filename or "").suffix.removeprefix(".").lower()
    if kind not in PARSERS:
        raise HTTPException(415, "Supported file types are PDF, DOCX, CSV and TXT")
    limit = request.app.state.upload_limit
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {limit} bytes")
    try:
        return process_version(
            request.app.state.engine,
            request.app.state.directory,
            id,
            kind,
            data,
            summary,
            preview=preview,
        )
    except MissingRecord as error:
        raise HTTPException(404, str(error)) from error
    except VersionConflict as error:
        raise HTTPException(409, str(error)) from error
    except ParseError as error:
        raise HTTPException(422, str(error)) from error


@router.post(
    "/documents/{id}/versions",
    response_model=VersionChanges,
    status_code=201,
    responses={**UPLOAD_ERRORS, 200: {"model": VersionChanges}},
)
def update_version(
    id: str,
    request: Request,
    response: Response,
    file: UploadFile,
    change_summary: Annotated[str | None, Form(max_length=300)] = None,
):
    result = handle_file(request, id, file, change_summary, preview=False)
    if result.get("identical"):
        response.status_code = 200
    return result


@router.post(
    "/documents/{id}/check-changes", response_model=VersionChanges, responses=UPLOAD_ERRORS
)
def check_changes(id: str, request: Request, file: UploadFile):
    return handle_file(request, id, file, None, preview=True)


@router.get(
    "/documents/{id}/affected-claims", response_model=list[ImpactResponse], responses=NOT_FOUND
)
def affected_claims(id: str, request: Request):
    with Session(request.app.state.engine) as session:
        try:
            require_document_record(session, id)
        except MissingRecord as error:
            raise HTTPException(404, str(error)) from error
        return impact_rows(session, id)


@router.post(
    "/claims/{id}/dependencies",
    response_model=DependencyResponse,
    status_code=201,
    responses=CONFLICT,
)
def attach_dependency(id: str, payload: AddDependency, request: Request):
    try:
        return add_dependency(request.app.state.engine, id, payload.upstream_id, payload.rationale)
    except MissingRecord as error:
        raise HTTPException(404, str(error)) from error
    except VersionConflict as error:
        raise HTTPException(409, str(error)) from error


@router.get("/claims/{id}/lineage", response_model=GraphResponse, responses=NOT_FOUND)
def lineage(id: str, request: Request):
    with Session(request.app.state.engine) as session:
        try:
            return graph_for_claim(session, id)
        except MissingRecord as error:
            raise HTTPException(404, str(error)) from error
