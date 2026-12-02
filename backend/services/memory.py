from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from backend.core.conflicts import compare_claims
from backend.core.errors import DisputeNotFound, IneligibleDispute
from backend.database.repository import MemoryRepository
from backend.models.conflict import ClaimComparison, ConflictOutcome, ConflictPreview, Dispute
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
        first = self.repository.get(first_id)
        second = self.repository.get(second_id)
        if first is None or second is None:
            raise DisputeNotFound("One or both claims were not found")
        if (first.entity, first.predicate) != (second.entity, second.predicate):
            raise IneligibleDispute("Claims must have the same entity and predicate")
        outcome, reason = compare_claims(first, second)
        if outcome != ConflictOutcome.DISPUTED:
            raise IneligibleDispute(f"{outcome.value}: {reason}")

        dispute = Dispute(
            dispute_id=uuid5(NAMESPACE_URL, f"urn:memorymesh:dispute:{first_id}:{second_id}"),
            reason=reason,
            recorded_at=datetime.now(UTC),
            claims=(first, second),
        )
        saved = self.repository.save_dispute(dispute)
        if saved is None:
            raise DisputeNotFound("One or both claims were not found")
        return saved

    def get_dispute(self, dispute_id: UUID) -> Dispute:
        dispute = self.repository.get_dispute(dispute_id)
        if dispute is None:
            raise DisputeNotFound("Dispute not found")
        return dispute
