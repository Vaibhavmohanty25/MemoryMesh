"""A database substitute for HTTP contract tests, never used by the application."""

import pytest
from fastapi.testclient import TestClient

from backend.core.errors import SourceConflict, StorageUnavailable
from backend.main import create_app


class MemoryStore:
    def __init__(self):
        self.claims = {}
        self.sources = {}
        self.unavailable = False

    def initialize(self):
        pass

    def close(self):
        pass

    def check(self):
        if self.unavailable:
            raise StorageUnavailable()

    def create(self, memory):
        self.check()
        source = memory.source
        if source.source_id in self.sources and self.sources[source.source_id] != source:
            raise SourceConflict()
        self.sources[source.source_id] = source
        self.claims[memory.claim_id] = memory
        return memory

    def get(self, claim_id):
        self.check()
        return self.claims.get(claim_id)

    def list(self, query):
        self.check()
        items = list(self.claims.values())
        for key in ("entity", "predicate", "context"):
            value = getattr(query, key)
            if value is not None:
                items = [m for m in items if getattr(m, key) == value]
        if query.as_of is not None:
            items = [
                m
                for m in items
                if (m.valid_from is None or m.valid_from <= query.as_of)
                and (m.valid_to is None or query.as_of < m.valid_to)
            ]
        items.sort(key=lambda m: (m.recorded_at, str(m.claim_id)), reverse=True)
        return items[query.offset : query.offset + query.limit]


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def client(store):
    with TestClient(create_app(repository=store)) as client:
        yield client


@pytest.fixture
def claim():
    return {
        "entity": "Server A",
        "predicate": "uses_python_version",
        "value": "3.12",
        "context": "production",
        "valid_from": "2026-11-25T00:00:00Z",
        "source": {
            "source_id": "deployment-001",
            "name": "Deployment log",
            "kind": "log",
            "evidence": "Server A migrated to Python 3.12.",
        },
    }
