from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.audits import Audit
from app.db.models.claims import Claim
from app.providers.deepseek import ProviderError, ProviderTimeout, ProviderUnavailable
from app.schemas.documents import ErrorResponse
from app.schemas.verification import VerificationResult
from app.services.documents import MaterialRevisionConflict
from app.services.verification import VerificationConflict, audit_response, verify_claim

router = APIRouter(prefix="/api/v1/claims/{claim_id}/verification", tags=["verification"])
NOT_FOUND = {404: {"model": ErrorResponse}}


@router.post(
    "",
    status_code=201,
    response_model=VerificationResult,
    responses={code: {"model": ErrorResponse} for code in (404, 409, 502, 503, 504)},
)
def verify(claim_id: str, request: Request):
    try:
        result = verify_claim(request.app.state.engine, request.app.state.claim_provider, claim_id)
    except (MaterialRevisionConflict, VerificationConflict) as error:
        raise HTTPException(409, str(error)) from error
    except ProviderUnavailable as error:
        raise HTTPException(503, str(error)) from error
    except ProviderTimeout as error:
        raise HTTPException(504, str(error)) from error
    except ProviderError as error:
        raise HTTPException(502, str(error)) from error

    if result is None:
        raise HTTPException(404, "Claim not found")
    return result


@router.get("", response_model=list[VerificationResult], responses=NOT_FOUND)
def history(claim_id: str, request: Request):
    with Session(request.app.state.engine) as session:
        if session.get(Claim, claim_id) is None:
            raise HTTPException(404, "Claim not found")
        rows = session.scalars(
            select(Audit)
            .where(Audit.claim_id == claim_id)
            .order_by(Audit.reviewed_at.desc(), Audit.id.desc())
        )
        return [audit_response(item) for item in rows]
