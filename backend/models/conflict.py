from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import model_validator

from backend.models.memory import Memory, MemoryCreate, Schema, UtcDatetime


class ConflictOutcome(StrEnum):
    DIFFERENT_TIME = "different_time"
    DIFFERENT_CONTEXT = "different_context"
    SAME_VALUE = "same_value"
    NEEDS_REVIEW = "needs_review"
    DISPUTED = "disputed"


class ClaimComparison(Schema):
    existing: Memory
    outcome: ConflictOutcome
    reason: str


class ConflictPreview(Schema):
    candidate: MemoryCreate
    comparisons: list[ClaimComparison]
    has_more: bool


class DisputeCreate(Schema):
    claim_ids: tuple[UUID, UUID]

    @model_validator(mode="after")
    def distinct_claims(self):
        if self.claim_ids[0] == self.claim_ids[1]:
            raise ValueError("Choose two distinct claim IDs")
        return self


class Dispute(Schema):
    dispute_id: UUID
    outcome: Literal[ConflictOutcome.DISPUTED] = ConflictOutcome.DISPUTED
    reason: str
    recorded_at: UtcDatetime
    claims: tuple[Memory, Memory]
