"""Opt in with MEMORYMESH_INTEGRATION=1; uses the configured Neo4j database."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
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
                    "WHERE c.entity STARTS WITH $prefix WITH DISTINCT d "
                    "OPTIONAL MATCH (d)-[:RESOLVED_BY]->(r:Resolution) DETACH DELETE d, r",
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


def dispute_for(client, first, second):
    response = client.post(
        "/api/v1/conflicts/disputes", json={"claim_ids": [first["claim_id"], second["claim_id"]]}
    )
    assert response.status_code == 200, response.text
    return response.json()


def migration_claims(client, prefix):
    older = client.post(
        "/api/v1/memories",
        json=sample(
            prefix,
            value="3.10",
            valid_from="2026-11-01T00:00:00Z",
            valid_to="2026-12-10T00:00:00Z",
        ),
    ).json()
    newer = client.post("/api/v1/memories", json=sample(prefix)).json()
    return older, newer


def test_resolution_preserves_provenance_and_changes_as_of_at_effective_boundary(graph):
    client, prefix, settings = graph
    older, newer = migration_claims(client, prefix)
    dispute = dispute_for(client, older, newer)
    path = f"/api/v1/conflicts/disputes/{dispute['dispute_id']}/resolution"
    payload = {
        "winner_claim_id": newer["claim_id"],
        "effective_at": "2026-11-25T05:30:00+05:30",
        "reason": "Deployment log confirms the migration",
    }
    assert client.get(path).status_code == 404
    response = client.put(path, json=payload)
    assert response.status_code == 200, response.text
    audit = response.json()
    assert audit["effective_at"] == "2026-11-25T00:00:00Z"
    assert audit["recorded_at"] > audit["effective_at"]
    assert audit["previous_valid_to"] == "2026-12-10T00:00:00Z"
    assert audit["superseded_claim_id"] == older["claim_id"]
    assert audit["winner_claim_id"] == newer["claim_id"]
    assert (
        client.put(path, json={**payload, "effective_at": "2026-11-25T00:00:00Z"}).json() == audit
    )
    assert client.put(path, json={**payload, "reason": "Changed"}).status_code == 409

    for at, value in [("2026-11-24T23:59:59Z", "3.10"), ("2026-11-25T00:00:00Z", "3.12")]:
        listing = client.get("/api/v1/memories", params={"entity": older["entity"], "as_of": at})
        assert [claim["value"] for claim in listing.json()] == [value]
    saved_old = client.get(f"/api/v1/memories/{older['claim_id']}").json()
    assert saved_old == {
        **older,
        "valid_to": audit["effective_at"],
        "superseded_at": audit["recorded_at"],
    }
    assert client.get(f"/api/v1/memories/{newer['claim_id']}").json() == newer
    assert dispute_for(client, newer, older)["dispute_id"] == dispute["dispute_id"]
    with TestClient(create_app(repository=Neo4jRepository(settings))) as other_client:
        assert other_client.get(path).json() == audit


def test_invalid_resolution_does_not_change_claims(graph):
    client, prefix, _ = graph
    older, newer = migration_claims(client, prefix)
    dispute = dispute_for(client, older, newer)
    path = f"/api/v1/conflicts/disputes/{dispute['dispute_id']}/resolution"
    payload = {
        "winner_claim_id": newer["claim_id"],
        "effective_at": "2026-11-26T00:00:00Z",
        "reason": "Reviewed evidence",
    }
    assert client.put(path, json=payload).status_code == 409
    assert client.put(path, json={**payload, "winner_claim_id": str(uuid4())}).status_code == 409
    assert (
        client.put(path, json={**payload, "effective_at": "2026-11-26T00:00:00"}).status_code == 422
    )
    assert client.get(path).status_code == 404
    assert client.get(f"/api/v1/memories/{older['claim_id']}").json() == older


def test_competing_resolutions_cannot_rewrite_one_losing_claim_twice(graph):
    client, prefix, _ = graph
    older, newer = migration_claims(client, prefix)
    alternative = client.post(
        "/api/v1/memories", json=sample(prefix, value="3.11", valid_from="2026-11-26T00:00:00Z")
    ).json()
    candidates = [(dispute_for(client, older, claim), claim) for claim in (newer, alternative)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = [
            pool.submit(
                client.put,
                f"/api/v1/conflicts/disputes/{d['dispute_id']}/resolution",
                json={
                    "winner_claim_id": c["claim_id"],
                    "effective_at": c["valid_from"],
                    "reason": "Reviewed evidence",
                },
            )
            for d, c in candidates
        ]
        responses = [write.result(timeout=15) for write in writes]
    assert sorted(response.status_code for response in responses) == [200, 409]
    audit = next(response.json() for response in responses if response.status_code == 200)
    stored = client.get(f"/api/v1/memories/{older['claim_id']}").json()
    assert stored["valid_to"] == audit["effective_at"]


def test_pending_dispute_rechecks_claims_after_resolution(graph, monkeypatch):
    client, prefix, _ = graph
    older, newer = migration_claims(client, prefix)
    alternative = client.post(
        "/api/v1/memories", json=sample(prefix, value="3.11", valid_from="2026-11-26T00:00:00Z")
    ).json()
    dispute = dispute_for(client, older, newer)
    recording, proceed = Event(), Event()
    save_dispute = Neo4jRepository.save_dispute

    def pause_before_save(repository, *args):
        recording.set()
        assert proceed.wait(timeout=10)
        return save_dispute(repository, *args)

    monkeypatch.setattr(Neo4jRepository, "save_dispute", pause_before_save)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(
            client.post,
            "/api/v1/conflicts/disputes",
            json={"claim_ids": [older["claim_id"], alternative["claim_id"]]},
        )
        try:
            assert recording.wait(timeout=10)
            path = f"/api/v1/conflicts/disputes/{dispute['dispute_id']}/resolution"
            decision = client.put(
                path,
                json={
                    "winner_claim_id": newer["claim_id"],
                    "effective_at": newer["valid_from"],
                    "reason": "Confirmed deployment",
                },
            )
            assert decision.status_code == 200, decision.text
        finally:
            proceed.set()
        rejected = pending.result(timeout=10)
    assert rejected.status_code == 409
    assert rejected.json()["detail"].startswith("different_time")


def dependency_path(claim, required):
    return f"/api/v1/memories/{claim['claim_id']}/dependencies/{required['claim_id']}"


def dependency_claim(client, prefix, suffix):
    response = client.post(
        "/api/v1/memories",
        json=sample(
            prefix, entity=f"{prefix}-{suffix}", predicate="compatibility", value="supported"
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_resolution_flags_direct_and_indirect_dependents_without_mutating_claims(graph):
    client, prefix, _ = graph
    old, new = migration_claims(client, prefix)
    api = dependency_claim(client, prefix, "api")
    dashboard = dependency_claim(client, prefix, "dashboard")
    unrelated = dependency_claim(client, prefix, "unrelated")
    link = {"reason": "Compatibility assumes the upstream claim is valid"}
    for claim, required in ((api, old), (dashboard, api)):
        response = client.put(dependency_path(claim, required), json=link)
        assert response.status_code == 200, response.text
        assert response.json()["required_claim_id"] == required["claim_id"]
    status = f"/api/v1/memories/{dashboard['claim_id']}/dependencies"
    assert client.get(status).json()["status"] == "clear"
    dispute = dispute_for(client, old, new)
    base = f"/api/v1/conflicts/disputes/{dispute['dispute_id']}"
    assert client.get(f"{base}/impact").status_code == 404
    decision = client.put(
        f"{base}/resolution",
        json={
            "winner_claim_id": new["claim_id"],
            "effective_at": new["valid_from"],
            "reason": "Confirmed migration",
        },
    )
    assert decision.status_code == 200, decision.text

    flags = client.get(status).json()
    assert flags["status"] == "needs_review"
    assert flags["flags"] == [
        {
            "path": [dashboard["claim_id"], api["claim_id"], old["claim_id"]],
            "resolution": decision.json(),
        }
    ]
    assert flags["direct_dependencies"][0]["reason"] == link["reason"]
    assert client.get(status, params={"max_depth": 1}).json()["status"] == "incomplete"
    impact = client.get(f"{base}/impact").json()
    assert impact["resolution"] == decision.json()
    assert [item["claim_id"] for item in impact["affected"]] == [
        api["claim_id"],
        dashboard["claim_id"],
    ]
    assert impact["affected"][1]["path"] == flags["flags"][0]["path"]
    assert impact["truncated"] is False
    bounded = client.get(f"{base}/impact", params={"max_depth": 1}).json()
    assert [item["claim_id"] for item in bounded["affected"]] == [api["claim_id"]]
    assert bounded["truncated"] is True
    assert (
        client.get(f"/api/v1/memories/{unrelated['claim_id']}/dependencies").json()["status"]
        == "clear"
    )
    assert client.get(f"/api/v1/memories/{dashboard['claim_id']}").json() == dashboard


def test_dependency_retries_and_cycles_are_checked_atomically(graph):
    client, prefix, _ = graph
    first = dependency_claim(client, prefix, "first")
    second = dependency_claim(client, prefix, "second")
    reason = {"reason": "The service uses the upstream configuration"}
    assert client.put(dependency_path(first, first), json=reason).status_code == 409
    missing = f"/api/v1/memories/{first['claim_id']}/dependencies/{uuid4()}"
    assert client.put(missing, json=reason).status_code == 404
    paths = [dependency_path(first, second), dependency_path(second, first)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(client.put, path, json=reason) for path in paths]
        responses = [task.result(timeout=15) for task in pending]
    assert sorted(response.status_code for response in responses) == [200, 409]
    index = next(i for i, response in enumerate(responses) if response.status_code == 200)
    assert client.put(paths[index], json=reason).json() == responses[index].json()
    assert client.put(paths[index], json={"reason": "Altered"}).status_code == 409


def test_dependency_rejects_cycles_through_existing_chain(graph):
    client, prefix, _ = graph
    a, b, c = [dependency_claim(client, prefix, tag) for tag in ("a", "b", "c")]
    reason = {"reason": "Assumes downstream compatibility"}
    assert client.put(dependency_path(a, b), json=reason).status_code == 200
    assert client.put(dependency_path(b, c), json=reason).status_code == 200
    rejected = client.put(dependency_path(c, a), json=reason)
    assert rejected.status_code == 409
    assert "cycle" in rejected.json()["detail"]


def test_dashboard_lists_recent_disputes_with_resolution_and_entity_filter(graph):
    client, prefix, _ = graph
    older, newer = migration_claims(client, prefix)
    resolved = dispute_for(client, older, newer)
    base = "/api/v1/conflicts/disputes"
    decision = client.put(
        f"{base}/{resolved['dispute_id']}/resolution",
        json={
            "winner_claim_id": newer["claim_id"],
            "effective_at": newer["valid_from"],
            "reason": "Confirmed deployment",
        },
    )
    assert decision.status_code == 200
    another = client.post("/api/v1/memories", json=sample(prefix, value="3.15")).json()
    unresolved = dispute_for(client, newer, another)
    response = client.get(base, params={"entity": older["entity"], "limit": 1})
    assert response.status_code == 200, response.text
    assert [item["dispute_id"] for item in response.json()] == [unresolved["dispute_id"]]
    assert response.json()[0]["resolution"] is None
    older_page = client.get(
        base, params={"entity": older["entity"], "limit": 1, "offset": 1}
    ).json()
    assert older_page[0]["resolution"] == decision.json()
    assert client.get(base, params={"entity": prefix + "-absent"}).json() == []
