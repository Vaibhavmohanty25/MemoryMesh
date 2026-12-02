"""Compare structured claims about the same entity and predicate."""

from backend.models.conflict import ConflictOutcome
from backend.models.memory import MemoryCreate


def ends_before(left: MemoryCreate, right: MemoryCreate) -> bool:
    return (
        left.valid_to is not None
        and right.valid_from is not None
        and left.valid_to <= right.valid_from
    )


def compare_claims(candidate: MemoryCreate, existing: MemoryCreate) -> tuple[ConflictOutcome, str]:
    if ends_before(candidate, existing) or ends_before(existing, candidate):
        return ConflictOutcome.DIFFERENT_TIME, "The supplied validity periods do not overlap."

    if candidate.context and existing.context and candidate.context != existing.context:
        return ConflictOutcome.DIFFERENT_CONTEXT, "The claims apply to different explicit contexts."

    if candidate.value == existing.value:
        return ConflictOutcome.SAME_VALUE, "Both claims report the same value."

    if candidate.context is None or existing.context is None:
        return ConflictOutcome.NEEDS_REVIEW, "At least one claim is missing its context."

    return (
        ConflictOutcome.DISPUTED,
        "The claims report different values for the same context and their dates do not rule out "
        "overlap. Review both sources before choosing a value.",
    )
