import csv
import json
from collections import defaultdict
from io import StringIO

from sqlalchemy import select

from app.db.models.audits import Audit
from app.services.verification import audit_response

CSV_FIELDS = (
    "report_id",
    "report_kind",
    "claim_id",
    "claim",
    "source_type",
    "current_status",
    "audit_id",
    "audit_status",
    "reviewed_at",
    "reason",
    "evidence",
    "rules",
    "model",
)


def audit_histories(session, report):
    rows = session.scalars(
        select(Audit)
        .where(Audit.claim_id.in_([claim.id for claim in report.claims]))
        .order_by(Audit.reviewed_at.desc(), Audit.id.desc())
    )
    history = defaultdict(list)
    for audit in rows:
        history[audit.claim_id].append(audit_response(audit).model_dump(mode="json"))
    return dict(history)


def safe_cell(value):
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


def report_csv(report, histories):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(CSV_FIELDS)
    filenames = {item.document_id: item.filename for item in report.material_versions}
    for claim in report.claims:
        for audit in histories.get(claim.id) or [None]:
            cited = (
                audit["citations"]
                if audit
                else [
                    {"quote": link.evidence.content, "evidence": link.evidence.model_dump()}
                    for link in claim.relations
                ]
            )
            evidence = [
                {
                    "file": filenames.get(item["evidence"]["document_id"]),
                    "document_id": item["evidence"]["document_id"],
                    "version": item["evidence"]["document_version"],
                    "locator": item["evidence"]["locator"],
                    "quote": item["quote"],
                }
                for item in cited
            ]
            fields = (
                report.report_id,
                report.kind,
                claim.id,
                claim.text,
                claim.source_type,
                claim.verification_status,
                audit["id"] if audit else None,
                audit["verification_status"] if audit else None,
                audit["reviewed_at"] if audit else None,
                audit["reason"] if audit else claim.source_rationale,
                json.dumps(evidence, ensure_ascii=False),
                json.dumps(audit["rule_results"] if audit else [], ensure_ascii=False),
                audit["model"] if audit else None,
            )
            writer.writerow(safe_cell(value) for value in fields)
    return buffer.getvalue().encode("utf-8-sig")
