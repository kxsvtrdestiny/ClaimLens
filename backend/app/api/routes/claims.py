from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.models.claims import Claim
from app.providers.deepseek import ProviderError, ProviderTimeout, ProviderUnavailable
from app.schemas.claims import ClaimResponse, ExtractionResponse, ExtractRequest, RelationResponse
from app.schemas.documents import ErrorResponse
from app.services.claims import UnknownDocuments, claim_relations, extract_claims
from app.services.documents import MaterialRevisionConflict

router = APIRouter(prefix="/api/v1/claims", tags=["claims"])
NOT_FOUND = {404: {"model": ErrorResponse}}


@router.post(
    "/extract",
    response_model=ExtractionResponse,
    status_code=201,
    responses={code: {"model": ErrorResponse} for code in (404, 409, 502, 503, 504)},
)
def extract(payload: ExtractRequest, request: Request):
    try:
        return extract_claims(request.app.state.engine, request.app.state.claim_provider, payload)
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


def require_claim(session, claim_id):
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(404, "Claim not found")
    return claim


@router.get("/{claim_id}", response_model=ClaimResponse, responses=NOT_FOUND)
def claim_detail(claim_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        return require_claim(session, claim_id)


@router.get("/{claim_id}/relations", response_model=list[RelationResponse], responses=NOT_FOUND)
def relations(claim_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        require_claim(session, claim_id)
        return claim_relations(session, claim_id)
