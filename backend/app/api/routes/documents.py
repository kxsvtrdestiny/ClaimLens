from pathlib import PurePosixPath

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.documents import Document
from app.parsers import PARSERS, ParseError
from app.schemas.documents import DocumentResponse, ErrorResponse, EvidenceResponse, UploadResponse
from app.services.documents import get_evidence, import_document

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
NOT_FOUND = {404: {"model": ErrorResponse}}


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=201,
    responses={
        200: {"model": UploadResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def upload(request: Request, response: Response, file: UploadFile):
    filename = PurePosixPath((file.filename or "").replace(chr(92), "/")).name
    file_type = PurePosixPath(filename).suffix.removeprefix(".").lower()
    if file_type not in PARSERS:
        raise HTTPException(415, "Supported file types are PDF, DOCX, CSV and TXT")
    limit = request.app.state.upload_limit
    if file.size is not None and file.size > limit:
        raise HTTPException(413, f"File exceeds {limit} bytes")
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {limit} bytes")
    try:
        document, duplicate = import_document(
            request.app.state.engine,
            request.app.state.directory,
            filename,
            file_type,
            data,
        )
    except ParseError as error:
        raise HTTPException(422, str(error)) from error
    if duplicate:
        response.status_code = 200
    return UploadResponse(document=describe(document, request), duplicate=duplicate)


def describe(document, request):
    directory = request.app.state.directory / "originals"
    path = directory / PurePosixPath(document.storage_path).name
    try:
        size = path.stat().st_size
    except OSError:
        size = None
    return DocumentResponse.model_validate(document).model_copy(update={"size_bytes": size})


def require_document(session, document_id):
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found")
    return document


@router.get("", response_model=list[DocumentResponse])
def list_documents(request: Request):
    with Session(request.app.state.engine) as session:
        rows = session.scalars(select(Document).order_by(Document.created_at.desc(), Document.id))
        return [describe(document, request) for document in rows]


@router.get("/{document_id}", response_model=DocumentResponse, responses=NOT_FOUND)
def document_detail(document_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        return describe(require_document(session, document_id), request)


@router.get("/{document_id}/evidence", response_model=list[EvidenceResponse], responses=NOT_FOUND)
def evidence_list(document_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        require_document(session, document_id)
        return get_evidence(session, document_id)
