from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from app.api.routes.documents import router
from app.api.upload_limit import UploadBodyLimit
from app.core.config import settings
from app.db.database import create_database


class HealthResponse(BaseModel):
    status: str


def create_app(data_dir=None, max_upload_bytes=None):
    configured_dir, configured_limit = settings()
    upload_limit = configured_limit if max_upload_bytes is None else max_upload_bytes

    @asynccontextmanager
    async def lifespan(app):
        directory = configured_dir if data_dir is None else data_dir
        (directory / "originals").mkdir(parents=True, exist_ok=True)
        app.state.directory = directory
        app.state.upload_limit = upload_limit
        app.state.engine = create_database(directory)
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="ClaimLens", version="0.1.0", lifespan=lifespan)
    app.include_router(router)
    app.add_middleware(UploadBodyLimit, max_file_bytes=upload_limit)

    @app.get("/api/v1/health", response_model=HealthResponse)
    def health():
        return HealthResponse(status="ok")

    return app


app = create_app()
