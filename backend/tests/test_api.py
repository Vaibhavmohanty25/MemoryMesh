from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest


def test_ingest_roundtrip_returns_claim_and_original_evidence(client, claim):
    before = datetime.now(UTC)
    response = client.post("/api/v1/memories", json=claim)
    assert response.status_code == 201
    body = response.json()
    UUID(body["claim_id"])
    assert datetime.fromisoformat(body["recorded_at"].replace("Z", "+00:00")) >= before
    assert body["source"]["evidence"] == "Server A migrated to Python 3.12."
    assert body["superseded_at"] is None
    assert response.headers["location"] == f"/api/v1/memories/{body['claim_id']}"
    read = client.get(response.headers["location"])
    assert read.status_code == 200
    assert read.json() == body


def test_conflicting_claims_are_preserved_without_automatic_replacement(client, claim):
    first = client.post("/api/v1/memories", json=claim).json()
    second = client.post("/api/v1/memories", json={**claim, "value": "3.10"}).json()
    assert first["claim_id"] != second["claim_id"]
    assert {item["value"] for item in client.get("/api/v1/memories").json()} == {"3.10", "3.12"}
    assert client.get(f"/api/v1/memories/{first['claim_id']}").json() == first


def test_provenance_cannot_be_overwritten_by_reusing_source_id(client, claim):
    original = client.post("/api/v1/memories", json=claim).json()
    changed = {**claim, "source": {**claim["source"], "evidence": "Different evidence"}}
    assert client.post("/api/v1/memories", json=changed).status_code == 409
    assert client.get("/api/v1/memories").json() == [original]


def test_exact_filters_and_pagination(client, claim):
    client.post("/api/v1/memories", json=claim)
    latest = client.post("/api/v1/memories", json={**claim, "context": "development"}).json()
    assert client.get("/api/v1/memories", params={"entity": "Other"}).json() == []
    assert client.get("/api/v1/memories", params={"predicate": "other"}).json() == []
    assert client.get("/api/v1/memories", params={"context": "development"}).json() == [latest]
    assert client.get("/api/v1/memories", params={"limit": 1}).json() == [latest]
    assert len(client.get("/api/v1/memories", params={"offset": 1}).json()) == 1


def test_validity_uses_inclusive_start_and_exclusive_end(client, claim):
    client.post(
        "/api/v1/memories",
        json={**claim, "value": "3.10", "valid_from": None, "valid_to": "2026-11-25T00:00:00Z"},
    )
    client.post("/api/v1/memories", json=claim)
    for instant, expected in [("2026-11-24T23:59:59Z", "3.10"), ("2026-11-25T00:00:00Z", "3.12")]:
        items = client.get("/api/v1/memories", params={"as_of": instant}).json()
        assert [item["value"] for item in items] == [expected]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
        {"as_of": "2026-11-25T00:00:00"},
        {"entity": " "},
    ],
)
def test_invalid_query_is_422(client, params):
    assert client.get("/api/v1/memories", params=params).status_code == 422


def test_unknown_claim_is_404_and_bad_uuid_is_422(client):
    assert client.get(f"/api/v1/memories/{uuid4()}").status_code == 404
    assert client.get("/api/v1/memories/not-a-uuid").status_code == 422


def test_invalid_ingestion_is_422_without_a_write(client, claim):
    assert client.post("/api/v1/memories", json={**claim, "confidence": 5}).status_code == 422
    assert client.get("/api/v1/memories").json() == []


def test_database_outage_returns_503_but_liveness_survives(client, store, claim):
    assert client.get("/health/ready").status_code == 200
    store.unavailable = True
    assert client.get("/health/live").status_code == 200
    for response in [
        client.get("/health/ready"),
        client.get("/api/v1/memories"),
        client.get(f"/api/v1/memories/{uuid4()}"),
        client.post("/api/v1/memories", json=claim),
    ]:
        assert response.status_code == 503
        assert response.json() == {"detail": "Memory storage is unavailable"}
