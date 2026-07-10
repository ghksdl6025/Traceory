from fastapi import FastAPI

from process_app.api.health import router as health_router
from process_app.api.logs import router as logs_router
from process_app.api.runtime import router as runtime_router
from process_app.api.runs import router as runs_router
from process_app.storage.paths import ensure_app_dirs


def create_app() -> FastAPI:
    ensure_app_dirs()
    app = FastAPI(title="Process Intelligence API")
    app.include_router(health_router)
    app.include_router(logs_router, prefix="/api/logs", tags=["logs"])
    app.include_router(runtime_router, prefix="/api/runtime", tags=["runtime"])
    app.include_router(runs_router, prefix="/api/runs", tags=["runs"])
    return app


app = create_app()
