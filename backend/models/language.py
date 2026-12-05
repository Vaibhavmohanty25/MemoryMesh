import re
from datetime import UTC, date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from backend.models.memory import (
    Identifier,
    Memory,
    MemoryCreate,
    Schema,
    Source,
    Text,
    UtcDatetime,
)

ISO_DAY = re.compile(r"(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])")


class ExtractionRequest(Schema):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    source: Source
    mode: Literal["local", "groq"] = "local"


class ExtractedFact(Schema):
    entity: Identifier
    predicate: Identifier
    value: Text
    context: Text | None = None
    valid_from: UtcDatetime | None = None
    valid_to: UtcDatetime | None = None
    quote: Text


class ExtractedFacts(Schema):
    facts: list[ExtractedFact] = Field(max_length=8)


class ClaimDraft(Schema):
    claim: MemoryCreate
    quote: str


class Extraction(Schema):
    mode: Literal["local", "groq"]
    drafts: list[ClaimDraft]


class AskRequest(Schema):
    question: Text
    entity: Identifier | None = None
    predicate: Identifier | None = None
    context: Text | None = None
    as_of: UtcDatetime | None = None
    mode: Literal["semantic", "keyword"] = "semantic"
    limit: int = Field(default=5, ge=1, le=15)

    @model_validator(mode="after")
    def validate_question_date(self):
        if self.as_of is None:
            dates = set(ISO_DAY.findall(self.question))
            if len(dates) > 1:
                raise ValueError("Specify as_of when the question mentions multiple dates")
            if dates:
                self.as_of = datetime.combine(date.fromisoformat(dates.pop()), time.min, UTC)
        return self


class RankedClaim(Schema):
    claim_id: UUID
    entity: str
    predicate: str
    score: float


class Answer(Schema):
    status: Literal["answered", "disputed", "needs_review", "insufficient_evidence"]
    answer: str
    as_of: UtcDatetime
    mode: Literal["semantic", "keyword"]
    candidates_truncated: bool
    matches: list[RankedClaim]
    evidence: list[Memory]
