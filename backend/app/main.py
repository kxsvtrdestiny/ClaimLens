from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from app.api.routes.claims import router as claims_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.documents import router
from app.api.routes.lineage import router as lineage_router
from app.api.routes.reports import AUDIT_IMPORT_LIMIT
from app.api.routes.reports import router as reports_router
from app.api.routes.verification import router as verification_router
from app.api.upload_limit import UploadBodyLimit
from app.core.config import environment, settings
from app.core.web import mount_web
from app.db.database import create_database
from app.providers.deepseek import DeepSeekProvider
from app.services.jobs import VerificationWorkers


class HealthResponse(BaseModel):
    status: str


def create_app(
    data_dir=None, max_upload_bytes=None, claim_provider=None, *, background_verification=None
):
    configured_dir, configured_limit = settings()
    upload_limit = configured_limit if max_upload_bytes is None else max_upload_bytes

    @asynccontextmanager
    async def lifespan(app):
        directory = configured_dir if data_dir is None else data_dir
        (directory / "originals").mkdir(parents=True, exist_ok=True)
        app.state.directory = directory
        app.state.upload_limit = upload_limit
        values = environment()
        app.state.claim_provider = (
            claim_provider
            if claim_provider is not None
            else DeepSeekProvider(
                (values.get("DEEPSEEK_API_KEY") or "").strip(),
                values.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com",
                values.get("DEEPSEEK_MODEL") or "deepseek-chat",
            )
        )
        app.state.engine = create_database(directory)
        enabled = (
            claim_provider is None if background_verification is None else background_verification
        )
        workers = (
            VerificationWorkers(app.state.engine, app.state.claim_provider) if enabled else None
        )
        if workers:
            workers.start()
        try:
            yield
        finally:
            if workers:
                workers.close()
            app.state.engine.dispose()

    app = FastAPI(title="ClaimLens", version="0.6.0", lifespan=lifespan)
    app.include_router(router)
    app.include_router(claims_router)
    app.include_router(reports_router)
    app.include_router(verification_router)
    app.include_router(lineage_router)
    app.include_router(dashboard_router)
    mount_web(app)
    app.add_middleware(
        UploadBodyLimit, max_file_bytes=upload_limit, path="/api/v1/documents/upload"
    )
    app.add_middleware(
        UploadBodyLimit,
        max_file_bytes=min(upload_limit, AUDIT_IMPORT_LIMIT),
        path="/api/v1/audits/import",
    )

    app.add_middleware(
        UploadBodyLimit,
        max_file_bytes=upload_limit,
        path=r"/api/v1/documents/[^/]+/(?:versions|check-changes)",
    )

    @app.get("/api/v1/health", response_model=HealthResponse)
    def health():
        return HealthResponse(status="ok")

    return app


app = create_app()
