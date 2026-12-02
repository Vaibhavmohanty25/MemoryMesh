from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from backend.models.memory import MemoryCreate


def payload(**updates):
    return {
        "entity": "Server A",
        "predicate": "uses_python_version",
        "value": "3.12",
        "source": {"source_id": "log-1", "name": "Deployment log", "kind": "log"},
        **updates,
    }


def test_missing_context_time_and_confidence_remain_unknown():
    memory = MemoryCreate(**payload())
    assert memory.context is None
    assert memory.valid_from is None
    assert memory.confidence is None


@pytest.mark.parametrize(
    "updates",
    [
        {"entity": "  "},
        {"entity": "e" * 201},
        {"predicate": "p" * 201},
        {"predicate": ""},
        {"value": " "},
        {"confidence": -0.1},
        {"confidence": 1.1},
        {"valid_from": "2026-11-25T00:00:00"},
        {"valid_to": "2026-11-25T00:00:00"},
        {"valid_from": "2026-11-25T00:00:00Z", "valid_to": "2026-11-25T00:00:00Z"},
        {"valid_from": "2026-11-26T00:00:00Z", "valid_to": "2026-11-25T00:00:00Z"},
        {"recorded_at": "2026-11-25T00:00:00Z"},
        {"superseded_at": "2026-11-25T00:00:00Z"},
        {"source": {"source_id": "s", "name": "n", "kind": "log", "trust_score": 2}},
        {"source": {"source_id": "s", "name": "n", "kind": "log", "observed_at": "2026-11-25"}},
    ],
)
def test_invalid_claims_are_rejected(updates):
    with pytest.raises(ValidationError):
        MemoryCreate(**payload(**updates))


def test_timezone_offsets_preserve_the_actual_instant():
    memory = MemoryCreate(**payload(valid_from="2026-11-25T05:30:00+05:30"))
    assert memory.valid_from == datetime(2026, 11, 25, tzinfo=UTC)
    assert memory.valid_from.isoformat() == "2026-11-25T00:00:00+00:00"
