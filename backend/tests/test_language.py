import io
import json

import pytest
from pydantic import SecretStr

from backend.core import extraction

TEXT = "/api/v1/memories/extract"
ASK = "/api/v1/memories/ask"
MEMORIES = "/api/v1/memories"


def test_text_migration_previews_two_claims_and_preserves_source(client, claim):
    note = "On 2026-11-25, Server A upgraded from Python 3.10 to Python 3.12 in production."
    response = client.post(TEXT, json={"text": note, "source": claim["source"]})
    assert response.status_code == 200, response.text
    drafts = response.json()["drafts"]
    old, new = [draft["claim"] for draft in drafts]
    assert (old["value"], old["valid_to"]) == ("3.10", "2026-11-25T00:00:00Z")
    assert (new["value"], new["valid_from"]) == ("3.12", "2026-11-25T00:00:00Z")
    assert all(d["quote"] in note for d in drafts)
    assert all(d["claim"]["source"] == old["source"] for d in drafts)
    assert old["source"]["source_id"] == claim["source"]["source_id"]
    assert client.get(MEMORIES).json() == []
    for draft in drafts:
        assert client.post(MEMORIES, json=draft["claim"]).status_code == 201

    for date, value in [("2026-11-24", "3.10"), ("2026-11-25", "3.12")]:
        result = client.post(
            ASK,
            json={
                "question": f"What Python version did Server A use on {date}?",
                "mode": "keyword",
                "context": "production",
            },
        )
        assert result.status_code == 200, result.text
        body = result.json()
        assert body["status"] == "answered"
        assert body["as_of"] == f"{date}T00:00:00Z"
        assert [item["value"] for item in body["evidence"]] == [value]
        assert body["evidence"][0]["source"]["source_id"] == old["source"]["source_id"]


def test_rank_limit_cannot_hide_an_overlapping_conflict(client, claim):
    for value in ("3.10", "3.12"):
        assert client.post(MEMORIES, json={**claim, "value": value}).status_code == 201
    response = client.post(
        ASK,
        json={
            "question": "What Python version does Server A use?",
            "as_of": "2026-11-25T00:00:00Z",
            "limit": 1,
            "mode": "keyword",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "disputed"
    assert {item["value"] for item in response.json()["evidence"]} == {"3.10", "3.12"}


def test_unsupported_text_and_unrelated_questions_do_not_invent_claims(client, claim):
    assert (
        client.post(TEXT, json={"text": "Please investigate.", "source": claim["source"]}).json()[
            "drafts"
        ]
        == []
    )
    assert client.post(MEMORIES, json=claim).status_code == 201
    result = client.post(
        ASK, json={"question": "How many architects work in finance?", "mode": "keyword"}
    )
    assert result.json()["status"] == "insufficient_evidence"
    assert result.json()["evidence"] == []


@pytest.mark.parametrize("text", ["2026-02-30", "2026-01-01 and 2026-02-01"])
def test_invalid_or_ambiguous_question_dates_require_explicit_as_of(client, text):
    assert (
        client.post(
            ASK, json={"question": f"What changed on {text}?", "mode": "keyword"}
        ).status_code
        == 422
    )


def test_groq_is_explicit_and_rejects_evidence_missing_from_note(client, claim, monkeypatch):
    note = "Release log: Server A runs Python 3.12."
    payload = {"text": note, "source": claim["source"], "mode": "groq"}
    assert client.post(TEXT, json=payload).status_code == 503
    client.app.state.groq_api_key = SecretStr("test-only")
    fact = {
        "entity": "Server A",
        "predicate": "uses_python_version",
        "value": "3.12",
        "quote": "Server A runs Python 3.12",
    }

    def response_to(request, timeout):
        assert json.loads(request.data)["messages"][1]["content"] == note
        assert claim["source"]["source_id"].encode() not in request.data
        return io.BytesIO(
            json.dumps(
                {"choices": [{"message": {"content": json.dumps({"facts": [fact]})}}]}
            ).encode()
        )

    monkeypatch.setattr(extraction, "urlopen", response_to)
    result = client.post(TEXT, json=payload)
    assert result.status_code == 200
    assert result.json()["drafts"][0]["claim"]["value"] == "3.12"
    fact["quote"] = "Server A runs Python 3.11"
    assert client.post(TEXT, json=payload).status_code == 502
    assert client.get(MEMORIES).json() == []
