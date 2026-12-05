from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from backend.core.conflicts import compare_claims
from backend.core.errors import DisputeNotFound
from backend.database.repository import MemoryRepository
from backend.models.conflict import (
    ClaimComparison,
    ConflictPreview,
    Dispute,
    Resolution,
    ResolutionCreate,
)
from backend.models.memory import Memory, MemoryCreate, MemoryQuery


class MemoryService:
    def __init__(self, repository: MemoryRepository):
        self.repository = repository

    def ingest(self, request: MemoryCreate) -> Memory:
        memory = Memory(**request.model_dump(), claim_id=uuid4(), recorded_at=datetime.now(UTC))
        return self.repository.create(memory)

    def get(self, claim_id: UUID) -> Memory | None:
        return self.repository.get(claim_id)

    def list(self, query: MemoryQuery) -> list[Memory]:
        return self.repository.list(query)

    def preview_conflicts(
        self, candidate: MemoryCreate, limit: int, offset: int
    ) -> ConflictPreview:
        matches = self.repository.list(
            MemoryQuery(
                entity=candidate.entity,
                predicate=candidate.predicate,
                limit=limit + 1,
                offset=offset,
            )
        )
        comparisons = []
        for existing in matches[:limit]:
            outcome, reason = compare_claims(candidate, existing)
            comparisons.append(ClaimComparison(existing=existing, outcome=outcome, reason=reason))
        return ConflictPreview(
            candidate=candidate, comparisons=comparisons, has_more=len(matches) > limit
        )

    def record_dispute(self, claim_ids: tuple[UUID, UUID]) -> Dispute:
        first_id, second_id = sorted(claim_ids)
        dispute_id = uuid5(NAMESPACE_URL, f"urn:memorymesh:dispute:{first_id}:{second_id}")
        return self.repository.save_dispute(dispute_id, (first_id, second_id), datetime.now(UTC))

    def get_dispute(self, dispute_id: UUID) -> Dispute:
        dispute = self.repository.get_dispute(dispute_id)
        if dispute is None:
            raise DisputeNotFound("Dispute not found")
        return dispute

    def resolve_dispute(self, dispute_id: UUID, decision: ResolutionCreate) -> Resolution:
        return self.repository.resolve_dispute(dispute_id, decision, datetime.now(UTC))

    def get_resolution(self, dispute_id: UUID) -> Resolution:
        resolution = self.repository.get_resolution(dispute_id)
        if resolution is None:
            raise DisputeNotFound("Resolution not found")
        return resolution
