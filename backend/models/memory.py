"""Structured claims; timestamps supplied by callers must carry a timezone."""

from datetime import UTC
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
# Keep indexed identifiers well below Neo4j's range-index key byte limit,
# including pairs of fields containing four-byte Unicode characters.
Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Score = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(lambda value: value.astimezone(UTC))]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Schema):
    source_id: Identifier
    name: Text
    kind: Literal["document", "log", "user", "api", "other"]
    uri: Text | None = None
    evidence: Annotated[str, StringConstraints(min_length=1, max_length=20000)] | None = None
    observed_at: UtcDatetime | None = None
    trust_score: Score | None = None


class MemoryCreate(Schema):
    entity: Identifier
    predicate: Identifier
    value: Text
    context: Text | None = None
    confidence: Score | None = None
    valid_from: UtcDatetime | None = None
    valid_to: UtcDatetime | None = None
    source: Source

    @model_validator(mode="after")
    def ordered_validity(self):
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("valid_to must be later than valid_from")
        return self


class Memory(MemoryCreate):
    claim_id: UUID
    recorded_at: UtcDatetime
    superseded_at: UtcDatetime | None = None


class MemoryQuery(Schema):
    entity: Identifier | None = None
    predicate: Identifier | None = None
    context: Text | None = None
    as_of: UtcDatetime | None = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)

    def parameters(self) -> dict:
        return self.model_dump()
