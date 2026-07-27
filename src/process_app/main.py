from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from process_app.api.health import router as health_router
from process_app.api.approvals import router as approvals_router
from process_app.api.conversations import router as conversations_router
from process_app.api.logs import router as logs_router
from process_app.api.journeys import router as journeys_router
from process_app.api.documents import router as documents_router
from process_app.api.runtime import router as runtime_router
from process_app.api.runs import router as runs_router
from process_app.api.settings import router as settings_router
from process_app.api.tool_proposals import router as tool_proposals_router
from process_app.config import settings
from process_app.storage.paths import ensure_app_dirs


def create_app() -> FastAPI:
    ensure_app_dirs()
    app = FastAPI(title=settings.app_name)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(logs_router, prefix="/api/logs", tags=["logs"])
    app.include_router(journeys_router, prefix="/api/journeys", tags=["journeys"])
    app.include_router(documents_router, prefix="/api/logs", tags=["documents"])
    app.include_router(runtime_router, prefix="/api/runtime", tags=["runtime"])
    app.include_router(runs_router, prefix="/api/runs", tags=["runs"])
    app.include_router(conversations_router, prefix="/api/conversations", tags=["conversations"])
    app.include_router(settings_router, prefix="/api/settings", tags=["settings"])
    app.include_router(approvals_router, prefix="/api/approvals", tags=["approvals"])
    app.include_router(tool_proposals_router, prefix="/api/tool-proposals", tags=["tool-proposals"])
    return app


app = create_app()
