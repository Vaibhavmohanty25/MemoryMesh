import pytest

PREVIEW = "/api/v1/conflicts/preview"
MEMORIES = "/api/v1/memories"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"valid_from": None, "valid_to": "2026-11-25T05:30:00+05:30"}, "different_time"),
        ({"context": "development"}, "different_context"),
        ({}, "disputed"),
        ({"context": None}, "needs_review"),
        ({"value": "3.12"}, "same_value"),
        ({"valid_from": None}, "disputed"),
    ],
)
def test_compares_candidate_to_stored_claim_and_preserves_evidence(
    client, claim, changes, expected
):
    old = {**claim, "value": "3.10", **changes}
    original = client.post(MEMORIES, json=old).json()
    candidate = {**claim, "source": {**claim["source"], "source_id": "new-log"}}
    result = client.post(PREVIEW, json=candidate)
    assert result.status_code == 200
    body = result.json()
    assert body["candidate"]["source"]["source_id"] == "new-log"
    assert body["comparisons"][0]["existing"] == original
    assert body["comparisons"][0]["outcome"] == expected
    assert body["comparisons"][0]["reason"]
    assert body["has_more"] is False
    assert client.get(MEMORIES).json() == [original]


def test_limits_comparisons_to_exact_entity_and_predicate_and_pages(client, claim):
    unrelated = [{"entity": "Server B"}, {"predicate": "uses_node_version"}]
    for extra in [*unrelated, {"value": "3.10"}, {"value": "3.11"}]:
        assert client.post(MEMORIES, json={**claim, **extra}).status_code == 201
    first = client.post(PREVIEW, params={"limit": 1}, json=claim).json()
    second = client.post(PREVIEW, params={"limit": 1, "offset": 1}, json=claim).json()
    assert first["has_more"] is True
    assert second["has_more"] is False
    assert [page["comparisons"][0]["existing"]["value"] for page in [first, second]] == [
        "3.11",
        "3.10",
    ]
    empty = client.post(PREVIEW, json={**claim, "entity": "Unseen server"}).json()
    assert empty["comparisons"] == []
    assert empty["has_more"] is False


def test_preview_rejects_invalid_input_and_reports_storage_outage(client, claim, store):
    assert client.post(PREVIEW, json={**claim, "value": " "}).status_code == 422
    assert client.post(PREVIEW, params={"limit": 101}, json=claim).status_code == 422
    store.unavailable = True
    assert client.post(PREVIEW, json=claim).status_code == 503
