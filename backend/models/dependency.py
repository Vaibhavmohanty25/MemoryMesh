from typing import Literal
from uuid import UUID

from backend.models.conflict import Resolution
from backend.models.memory import Schema, Text, UtcDatetime

DEFAULT_DEPTH = 5
MAX_DEPTH = 10


class DependencyCreate(Schema):
    reason: Text


class Dependency(DependencyCreate):
    claim_id: UUID
    required_claim_id: UUID
    recorded_at: UtcDatetime


class ReviewFlag(Schema):
    path: list[UUID]
    resolution: Resolution


class DependencyStatus(Schema):
    claim_id: UUID
    status: Literal["clear", "needs_review", "incomplete"]
    direct_dependencies: list[Dependency]
    flags: list[ReviewFlag]
    truncated: bool


class AffectedClaim(Schema):
    claim_id: UUID
    path: list[UUID]


class ResolutionImpact(Schema):
    resolution: Resolution
    affected: list[AffectedClaim]
    truncated: bool
