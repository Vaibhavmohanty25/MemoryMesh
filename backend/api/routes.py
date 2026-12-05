from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from backend.core.extraction import extract
from backend.models.conflict import (
    ConflictPreview,
    Dispute,
    DisputeCreate,
    DisputeSummary,
    Resolution,
    ResolutionCreate,
)
from backend.models.dependency import (
    DEFAULT_DEPTH,
    MAX_DEPTH,
    Dependency,
    DependencyCreate,
    DependencyStatus,
    ResolutionImpact,
)
from backend.models.language import Answer, AskRequest, Extraction, ExtractionRequest
from backend.models.memory import Identifier, Memory, MemoryCreate, MemoryQuery
from backend.services.memory import MemoryService
from backend.services.retrieval import answer_question

router = APIRouter()


def memory_service(request: Request) -> MemoryService:
    return MemoryService(request.app.state.repository)


Service = Annotated[MemoryService, Depends(memory_service)]
Depth = Annotated[int, Query(ge=1, le=MAX_DEPTH)]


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


@router.post("/api/v1/memories/extract", response_model=Extraction, tags=["language"])
def extract_claims(body: ExtractionRequest, request: Request):
    return extract(body, request.app.state.groq_api_key, request.app.state.groq_model)


@router.post("/api/v1/memories/ask", response_model=Answer, tags=["language"])
def ask_memories(body: AskRequest, service: Service):
    return answer_question(service.repository, body)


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


@router.get("/api/v1/conflicts/disputes", response_model=list[DisputeSummary], tags=["conflicts"])
def list_disputes(
    service: Service,
    entity: Annotated[Identifier | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
):
    return service.repository.list_disputes(entity, limit, offset)


@router.put(
    "/api/v1/conflicts/disputes/{dispute_id}/resolution",
    response_model=Resolution,
    tags=["conflicts"],
)
def resolve_dispute(dispute_id: UUID, decision: ResolutionCreate, service: Service):
    return service.resolve_dispute(dispute_id, decision)


@router.get(
    "/api/v1/conflicts/disputes/{dispute_id}/resolution",
    response_model=Resolution,
    tags=["conflicts"],
)
def get_resolution(dispute_id: UUID, service: Service):
    return service.get_resolution(dispute_id)


@router.put(
    "/api/v1/memories/{claim_id}/dependencies/{required_claim_id}",
    response_model=Dependency,
    tags=["dependencies"],
)
def link_dependency(
    claim_id: UUID, required_claim_id: UUID, body: DependencyCreate, service: Service
):
    return service.repository.dependencies.link(claim_id, required_claim_id, body)


@router.get(
    "/api/v1/memories/{claim_id}/dependencies",
    response_model=DependencyStatus,
    tags=["dependencies"],
)
def dependency_status(claim_id: UUID, service: Service, max_depth: Depth = DEFAULT_DEPTH):
    return service.repository.dependencies.status(claim_id, max_depth)


@router.get(
    "/api/v1/conflicts/disputes/{dispute_id}/impact",
    response_model=ResolutionImpact,
    tags=["dependencies"],
)
def resolution_impact(dispute_id: UUID, service: Service, max_depth: Depth = DEFAULT_DEPTH):
    return service.repository.dependencies.impact(dispute_id, max_depth)
