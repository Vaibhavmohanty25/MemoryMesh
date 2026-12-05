from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router
from backend.config import Settings
from backend.core.errors import (
    DependencyConflict,
    DependencyNotFound,
    DisputeNotFound,
    IneligibleDispute,
    LanguageUnavailable,
    SourceConflict,
    StorageUnavailable,
    UpstreamExtractionError,
)
from backend.database.neo4j import Neo4jRepository
from backend.database.repository import MemoryRepository


def create_app(repository: MemoryRepository | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = Settings() if repository is None else None
        if settings is not None:
            storage = Neo4jRepository(settings)
        else:
            storage = repository
        app.state.repository = storage
        app.state.groq_api_key = settings.groq_api_key if settings else None
        app.state.groq_model = settings.groq_model if settings else "openai/gpt-oss-20b"
        try:
            storage.initialize()
            yield
        finally:
            storage.close()

    app = FastAPI(title="MemoryMesh", version="0.1.0", lifespan=lifespan)
    app.include_router(router)
    dashboard = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if (dashboard / "index.html").is_file():
        app.mount("/dashboard", StaticFiles(directory=dashboard, html=True), name="dashboard")

        @app.get("/", include_in_schema=False)
        def dashboard_home():
            return RedirectResponse("/dashboard/")

    @app.exception_handler(StorageUnavailable)
    async def storage_error(request: Request, exc: StorageUnavailable):
        return JSONResponse(status_code=503, content={"detail": "Memory storage is unavailable"})

    @app.exception_handler(SourceConflict)
    async def source_conflict(request: Request, exc: SourceConflict):
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Source ID already exists with different metadata; use a new source ID"
            },
        )

    @app.exception_handler(DisputeNotFound)
    async def dispute_not_found(request: Request, exc: DisputeNotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(IneligibleDispute)
    async def ineligible_dispute(request: Request, exc: IneligibleDispute):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(LanguageUnavailable)
    async def language_unavailable(request: Request, exc: LanguageUnavailable):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(UpstreamExtractionError)
    async def extraction_error(request: Request, exc: UpstreamExtractionError):
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(DependencyConflict)
    async def dependency_conflict(request: Request, exc: DependencyConflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(DependencyNotFound)
    async def dependency_not_found(request: Request, exc: DependencyNotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    return app


app = create_app()
