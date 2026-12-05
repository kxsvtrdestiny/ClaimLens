from fastapi import APIRouter, Request
from sqlalchemy import func, literal, select, text, union_all
from sqlalchemy.orm import Session

from app.db.models.claims import Claim, ClaimExtraction
from app.db.models.documents import Document
from app.db.models.reports import AuditRun, Generation
from app.schemas.dashboard import DashboardResponse, RecentReport

router = APIRouter(prefix="/api/v1", tags=["dashboard"])
OPEN_STATUSES = ("pending", "needs_reaudit", "unverifiable")


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(request: Request):
    with Session(request.app.state.engine) as session:
        session.execute(text("BEGIN"))
        by_status = dict(
            session.execute(
                select(Claim.verification_status, func.count()).group_by(Claim.verification_status)
            ).all()
        )
        runs = union_all(
            select(
                AuditRun.report_id,
                AuditRun.created_at,
                literal("audit").label("kind"),
                func.coalesce(
                    AuditRun.input_filename, func.substr(ClaimExtraction.text, 1, 100)
                ).label("title"),
            ).join(ClaimExtraction, ClaimExtraction.id == AuditRun.report_id),
            select(
                Generation.report_id,
                Generation.created_at,
                literal("generation"),
                func.substr(Generation.instruction, 1, 100),
            ),
        ).subquery()
        recent = session.execute(
            select(runs).order_by(runs.c.created_at.desc(), runs.c.report_id.desc()).limit(12)
        ).all()
        counts = {}
        for report_id, status, count in session.execute(
            select(Claim.report_id, Claim.verification_status, func.count())
            .where(Claim.report_id.in_([row.report_id for row in recent]))
            .group_by(Claim.report_id, Claim.verification_status)
        ):
            counts.setdefault(report_id, {})[status] = count

        return DashboardResponse(
            material_count=session.scalar(select(func.count()).select_from(Document)),
            audit_count=session.scalar(select(func.count()).select_from(AuditRun)),
            claim_count=sum(by_status.values()),
            pending_count=sum(by_status.get(status, 0) for status in OPEN_STATUSES),
            contradicted_count=by_status.get("contradicted", 0),
            recent_reports=[
                RecentReport(
                    id=row.report_id,
                    kind=row.kind,
                    title=row.title.splitlines()[0] if row.title.splitlines() else "审查报告",
                    created_at=row.created_at,
                    claim_count=sum(counts.get(row.report_id, {}).values()),
                    pending_count=sum(
                        counts.get(row.report_id, {}).get(status, 0) for status in OPEN_STATUSES
                    ),
                    contradicted_count=counts.get(row.report_id, {}).get("contradicted", 0),
                )
                for row in recent
            ],
        )
