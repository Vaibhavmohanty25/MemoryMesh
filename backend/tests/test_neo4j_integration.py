"""Opt in with MEMORYMESH_INTEGRATION=1; uses the configured Neo4j database."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.database.neo4j import Neo4jRepository
from backend.main import create_app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("MEMORYMESH_INTEGRATION") != "1",
        reason="Set MEMORYMESH_INTEGRATION=1 to test a real Neo4j database",
    ),
]


@pytest.fixture
def graph():
    settings = Settings()
    repository = Neo4jRepository(settings)
    prefix = f"memorymesh-test-{uuid4()}"
    repository.initialize()
    try:
        with TestClient(create_app(repository=repository)) as client:
            yield client, prefix, settings
    finally:
        # A separate connection is needed because the app lifespan closes its driver.
        cleanup = Neo4jRepository(settings)
        try:
            with cleanup.session() as session:
                session.run(
                    "MATCH (d:Dispute)-[:INVOLVES]->(c:Claim) "
                    "WHERE c.entity STARTS WITH $prefix WITH DISTINCT d DETACH DELETE d",
                    prefix=prefix,
                ).consume()
                session.run(
                    "MATCH (e:Entity) WHERE e.name STARTS WITH $prefix "
                    "OPTIONAL MATCH (e)-[:HAS_CLAIM]->(c:Claim) DETACH DELETE e, c",
                    prefix=prefix,
                ).consume()
                session.run(
                    "MATCH (s:Source) WHERE s.source_id STARTS WITH $prefix "
                    "AND NOT EXISTS { MATCH (:Claim)-[:SUPPORTED_BY]->(s) } DELETE s",
                    prefix=prefix,
                ).consume()
        finally:
            cleanup.close()


def sample(prefix, **updates):
    return {
        "entity": prefix + "-server",
        "predicate": "uses_python_version",
        "value": "3.12",
        "context": "production",
        "valid_from": "2026-11-25T05:30:00+05:30",
        "confidence": 0.9,
        "source": {
            "source_id": prefix + "-log",
            "name": "Deployment log",
            "kind": "log",
            "evidence": "Migration completed",
            "observed_at": "2026-11-25T00:01:00Z",
        },
        **updates,
    }


def test_real_graph_roundtrip_provenance_and_reconnect(graph):
    client, prefix, settings = graph
    response = client.post("/api/v1/memories", json=sample(prefix))
    assert response.status_code == 201, response.text
    body = response.json()
    assert client.get(response.headers["location"]).json() == body
    new_connection = Neo4jRepository(settings)
    try:
        with new_connection.session() as session:
            result = session.run(
                "MATCH (e:Entity {name: $name})-[:HAS_CLAIM]->(c:Claim)"
                "-[:SUPPORTED_BY]->(s:Source) "
                "RETURN c.value AS value, s.evidence AS evidence, c.valid_from AS start",
                name=prefix + "-server",
            ).single(strict=True)
            assert result["value"] == "3.12"
            assert result["evidence"] == "Migration completed"
            assert result["start"].to_native().isoformat() == "2026-11-25T00:00:00+00:00"
        from uuid import UUID

        assert new_connection.get(UUID(body["claim_id"])).model_dump(mode="json") == body
    finally:
        new_connection.close()


def test_real_graph_source_reuse_and_conflict_rollback(graph):
    client, prefix, _ = graph
    payload = sample(prefix)
    assert client.post("/api/v1/memories", json=payload).status_code == 201
    assert client.post("/api/v1/memories", json=sample(prefix, value="3.10")).status_code == 201
    changed = sample(prefix, source={**payload["source"], "evidence": "Changed evidence"})
    assert client.post("/api/v1/memories", json=changed).status_code == 409
    claims = client.get("/api/v1/memories", params={"entity": prefix + "-server"}).json()
    assert len(claims) == 2
    assert {c["value"] for c in claims} == {"3.10", "3.12"}
    assert all(c["source"]["evidence"] == "Migration completed" for c in claims)


def test_real_graph_temporal_filters_and_parameterized_names(graph):
    client, prefix, _ = graph
    entity = prefix + "-' MATCH (n) DETACH DELETE n //"
    old = sample(
        prefix, entity=entity, value="3.10", valid_from=None, valid_to="2026-11-25T00:00:00Z"
    )
    assert client.post("/api/v1/memories", json=old).status_code == 201
    assert client.post("/api/v1/memories", json=sample(prefix, entity=entity)).status_code == 201
    for instant, expected in [
        ("2026-11-24T23:59:59Z", "3.10"),
        ("2026-11-25T00:00:00Z", "3.12"),
        ("2026-11-24T19:00:00-05:00", "3.12"),
    ]:
        response = client.get(
            "/api/v1/memories", params={"entity": entity, "as_of": instant, "context": "production"}
        )
        assert response.status_code == 200, response.text
        assert [m["value"] for m in response.json()] == [expected]
    assert (
        client.get("/api/v1/memories", params={"entity": entity, "predicate": "other"}).json() == []
    )
    assert client.get("/api/v1/memories", params={"entity": entity, "offset": 2}).json() == []
    assert len(client.get("/api/v1/memories", params={"entity": entity, "limit": 1}).json()) == 1


def test_real_graph_accepts_unicode_identifier_boundary_and_rejects_oversize(graph):
    client, prefix, _ = graph
    entity = prefix + "😀" * (200 - len(prefix))
    predicate = "😀" * 200
    response = client.post(
        "/api/v1/memories", json=sample(prefix, entity=entity, predicate=predicate)
    )
    assert response.status_code == 201, response.text
    result = client.get("/api/v1/memories", params={"entity": entity, "predicate": predicate})
    assert [m["value"] for m in result.json()] == ["3.12"]
    oversized = client.post("/api/v1/memories", json=sample(prefix, predicate="😀" * 201))
    assert oversized.status_code == 422


def test_save_dispute_is_idempotent_and_preserves_both_claims(graph):
    client, prefix, settings = graph
    first = client.post("/api/v1/memories", json=sample(prefix)).json()
    second = client.post(
        "/api/v1/memories",
        json=sample(
            prefix,
            value="3.10",
            source={
                "source_id": prefix + "-report",
                "name": "Inventory",
                "kind": "document",
                "evidence": "Inventory reports Python 3.10",
            },
        ),
    ).json()
    ids = [first["claim_id"], second["claim_id"]]
    path = "/api/v1/conflicts/disputes"
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [
            pool.submit(client.post, path, json={"claim_ids": pair}) for pair in (ids, ids[::-1])
        ]
        original, retry = [request.result(timeout=15) for request in requests]
    assert original.status_code == retry.status_code == 200, (original.text, retry.text)
    dispute = original.json()
    assert retry.json() == dispute
    assert dispute["outcome"] == "disputed"
    assert {c["value"]: c["source"]["name"] for c in dispute["claims"]} == {
        "3.10": "Inventory",
        "3.12": "Deployment log",
    }
    assert client.post(path, json={"claim_ids": ids[::-1]}).json() == dispute
    reader = Neo4jRepository(settings)
    with TestClient(create_app(repository=reader)) as other_client:
        assert other_client.get(f"{path}/{dispute['dispute_id']}").json() == dispute
        with reader.session() as session:
            topology = session.run(
                "MATCH (d:Dispute)-[r:INVOLVES]->(c:Claim) WHERE c.claim_id IN $ids "
                "RETURN count(DISTINCT d) AS disputes, count(r) AS links",
                ids=ids,
            ).single(strict=True)
            assert topology.data() == {"disputes": 1, "links": 2}
    for claim in (first, second):
        assert client.get(f"/api/v1/memories/{claim['claim_id']}").json() == claim


def test_save_dispute_rejects_ineligible_and_unknown_pairs(graph):
    client, prefix, _ = graph
    ids = []
    for payload in (
        sample(prefix),
        sample(prefix, value="3.10", context="development"),
        sample(prefix + "-other", value="3.10"),
    ):
        response = client.post("/api/v1/memories", json=payload)
        assert response.status_code == 201
        ids.append(response.json()["claim_id"])
    path = "/api/v1/conflicts/disputes"
    assert client.post(path, json={"claim_ids": [ids[0], ids[1]]}).status_code == 409
    assert client.post(path, json={"claim_ids": [ids[0], ids[2]]}).status_code == 409
    assert client.post(path, json={"claim_ids": [ids[0], ids[0]]}).status_code == 422
    assert client.post(path, json={"claim_ids": [ids[0], str(uuid4())]}).status_code == 404
    assert client.get(f"{path}/{uuid4()}").status_code == 404
