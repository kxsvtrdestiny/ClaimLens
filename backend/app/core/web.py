from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import BACKEND


def mount_web(app):
    dist = BACKEND.parent / "frontend" / "dist"
    index = dist / "index.html"
    if not index.is_file():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    def frontend():
        return FileResponse(index)

    for path in (
        "/",
        "/claims",
        "/documents",
        "/write",
        "/review",
        "/documents/{id}",
        "/reports/{id}",
        "/lineage/{id}",
    ):
        app.add_api_route(path, frontend, methods=["GET"], include_in_schema=False)
