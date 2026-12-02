from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.api.routes import router
from backend.config import Settings
from backend.core.errors import (
    DisputeNotFound,
    IneligibleDispute,
    SourceConflict,
    StorageUnavailable,
)
from backend.database.neo4j import Neo4jRepository
from backend.database.repository import MemoryRepository


def create_app(repository: MemoryRepository | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        storage = repository if repository is not None else Neo4jRepository(Settings())
        app.state.repository = storage
        try:
            storage.initialize()
            yield
        finally:
            storage.close()

    app = FastAPI(title="MemoryMesh", version="0.1.0", lifespan=lifespan)
    app.include_router(router)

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

    return app


app = create_app()
