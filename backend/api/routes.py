from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from backend.models.conflict import ConflictPreview, Dispute, DisputeCreate
from backend.models.memory import Memory, MemoryCreate, MemoryQuery
from backend.services.memory import MemoryService

router = APIRouter()


def memory_service(request: Request) -> MemoryService:
    return MemoryService(request.app.state.repository)


Service = Annotated[MemoryService, Depends(memory_service)]


@router.get("/health/live", tags=["health"])
def live():
    return {"status": "ok"}


@router.get("/health/ready", tags=["health"])
def ready(request: Request):
    request.app.state.repository.check()
    return {"status": "ok", "database": "neo4j"}


@router.post("/api/v1/memories", response_model=Memory, status_code=201, tags=["memories"])
def ingest(request: MemoryCreate, response: Response, service: Service):
    memory = service.ingest(request)
    response.headers["Location"] = f"/api/v1/memories/{memory.claim_id}"
    return memory


@router.get("/api/v1/memories", response_model=list[Memory], tags=["memories"])
def list_memories(query: Annotated[MemoryQuery, Query()], service: Service):
    return service.list(query)


@router.get("/api/v1/memories/{claim_id}", response_model=Memory, tags=["memories"])
def get_memory(claim_id: UUID, service: Service):
    memory = service.get(claim_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return memory


@router.post("/api/v1/conflicts/preview", response_model=ConflictPreview, tags=["conflicts"])
def preview_conflicts(
    candidate: MemoryCreate,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
):
    return service.preview_conflicts(candidate, limit, offset)


@router.post("/api/v1/conflicts/disputes", response_model=Dispute, tags=["conflicts"])
def record_dispute(request: DisputeCreate, response: Response, service: Service):
    dispute = service.record_dispute(request.claim_ids)
    response.headers["Location"] = f"/api/v1/conflicts/disputes/{dispute.dispute_id}"
    return dispute


@router.get("/api/v1/conflicts/disputes/{dispute_id}", response_model=Dispute, tags=["conflicts"])
def get_dispute(dispute_id: UUID, service: Service):
    return service.get_dispute(dispute_id)
