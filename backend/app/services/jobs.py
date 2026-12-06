import logging
from datetime import timedelta
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session

from app.db.models.claims import Claim
from app.db.models.documents import now
from app.db.models.jobs import VerificationJob
from app.providers.deepseek import ProviderError
from app.services.documents import MaterialRevisionConflict
from app.services.verification import VerificationConflict, verify_claim

logger = logging.getLogger(__name__)


def enqueue(session, claim):
    job = session.get(VerificationJob, claim.id)
    if job is None:
        session.add(VerificationJob(claim_id=claim.id, state="queued"))
    elif job.state not in {"queued", "running"}:
        job.state = "queued"
        job.error = None
        job.token = None
        job.lease_until = None


def progress(session, report_id):
    rows = session.execute(
        select(Claim.id, Claim.verification_status, VerificationJob.state, VerificationJob.error)
        .outerjoin(VerificationJob, VerificationJob.claim_id == Claim.id)
        .where(Claim.report_id == report_id)
    )
    return [
        {"id": id_, "status": status, "task": state, "error": error}
        for id_, status, state, error in rows
    ]


def claim_job(engine):
    ready = (
        select(VerificationJob)
        .where(
            or_(
                VerificationJob.state == "queued",
                and_(VerificationJob.state == "running", VerificationJob.lease_until < now()),
            )
        )
        .order_by(VerificationJob.claim_id)
        .limit(1)
    )
    with Session(engine) as session:
        if session.scalar(ready) is None:
            return None
        session.rollback()
        session.execute(text("BEGIN IMMEDIATE"))
        job = session.scalar(ready)
        if job is None:
            return None
        token = uuid4().hex
        job.state = "running"
        job.token = token
        job.lease_until = now() + timedelta(minutes=5)
        claim_id = job.claim_id
        session.commit()
        return claim_id, token


def finish_failure(engine, claim_id, token, message):
    with Session(engine) as session, session.begin():
        session.execute(text("BEGIN IMMEDIATE"))
        entry = session.get(VerificationJob, claim_id)
        if entry is not None and entry.token == token:
            entry.state = "failed"
            entry.token = None
            entry.lease_until = None
            entry.error = message


class VerificationWorkers:
    def __init__(self, engine, provider, concurrency=3):
        self.stop = Event()
        self.threads = [
            Thread(target=self.run, args=(engine, provider), daemon=True)
            for _ in range(concurrency)
        ]

    def start(self):
        for thread in self.threads:
            thread.start()

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(timeout=0.5)

    def run(self, engine, provider):
        while not self.stop.is_set():
            try:
                job = claim_job(engine)
                if not job:
                    self.stop.wait(0.7)
                    continue
                claim_id, token = job
                try:
                    if verify_claim(engine, provider, claim_id, job_token=token) is None:
                        finish_failure(engine, claim_id, token, "未找到待核验主张。")
                except (MaterialRevisionConflict, VerificationConflict):
                    finish_failure(engine, claim_id, token, "材料或主张已更新，请重试。")
                except ProviderError as error:
                    finish_failure(engine, claim_id, token, str(error))
                except Exception:
                    logger.exception("Verification job failed")
                    finish_failure(engine, claim_id, token, "核验未完成，请重试。")
            except Exception:
                logger.exception("Verification queue unavailable")
                self.stop.wait(2)
