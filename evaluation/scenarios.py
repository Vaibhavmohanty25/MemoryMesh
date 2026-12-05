import re
from uuid import uuid4

from evaluation.runner import Case, Http

MEMORIES = "/api/v1/memories"
DISPUTES = "/api/v1/conflicts/disputes"
PREVIEW = "/api/v1/conflicts/preview"
START = "2026-11-01T00:00:00Z"
BEFORE = "2026-11-24T23:59:59Z"
HANDOFF = "2026-11-25T00:00:00Z"
OLD_END = "2026-12-10T00:00:00Z"
PREDICATE = "uses_python_version"


def same(actual, expected, label: str) -> None:
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def require(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


class Fixtures:
    def __init__(self, http: Http, run_id: str):
        self.http = http
        self.run_id = run_id

    def entity(self, label: str) -> str:
        return f"Eval {self.run_id} {label}"

    def claim(self, label: str, value: str, **overrides) -> dict:
        return {
            "entity": self.entity(label),
            "predicate": PREDICATE,
            "value": value,
            "context": "production",
            "valid_from": START,
            "source": {
                "source_id": f"eval-{self.run_id}-{uuid4().hex[:10]}",
                "name": f"Eval {label} evidence",
                "kind": "log",
                "evidence": f"The {label} record lists Python {value}.",
            },
            **overrides,
        }

    def save(self, claim: dict) -> dict:
        return self.http.request("POST", MEMORIES, body=claim, expected=201)

    def list(self, entity: str, **filters) -> list[dict]:
        return self.http.request("GET", MEMORIES, params={"entity": entity, **filters})

    def preview(self, candidate: dict) -> dict:
        return self.http.request("POST", PREVIEW, body=candidate)

    def dispute(self, first: dict, second: dict, *, expected=200) -> dict:
        return self.http.request(
            "POST",
            DISPUTES,
            expected=expected,
            body={"claim_ids": [first["claim_id"], second["claim_id"]]},
        )

    def migration(self, label: str) -> tuple[dict, dict, str, dict]:
        old = self.save(self.claim(label, "3.10", valid_to=OLD_END))
        new = self.save(self.claim(label, "3.12", valid_from=HANDOFF))
        dispute = self.dispute(old, new)
        path = f"{DISPUTES}/{dispute['dispute_id']}"
        decision = {
            "winner_claim_id": new["claim_id"],
            "effective_at": HANDOFF,
            "reason": "The deployment record confirms the migration date.",
        }
        return old, new, path, decision

    def ask(self, question: str, mode: str, **options) -> dict:
        return self.http.request(
            "POST", f"{MEMORIES}/ask", body={"question": question, "mode": mode, **options}
        )


def provenance(f: Fixtures) -> str:
    original = f.claim("Provenance", "3.12", context=None, valid_from="2026-11-25T05:30:00+05:30")
    saved = f.save(original)
    retrieved = f.http.request("GET", f"{MEMORIES}/{saved['claim_id']}")
    same(retrieved, saved, "Stored claim round trip")
    same(retrieved["valid_from"], HANDOFF, "Timezone normalization")
    same(retrieved["context"], None, "Unknown context")
    same(retrieved["source"]["evidence"], original["source"]["evidence"], "Original evidence")
    tampered = {**original, "source": {**original["source"], "evidence": "Changed evidence"}}
    f.http.request("POST", MEMORIES, body=tampered, expected=409)
    same(f.list(saved["entity"]), [saved], "Rows after the rejected write")
    return "Kept the evidence and unknown context, normalized UTC, and rejected a source overwrite."


def temporal_preview(f: Fixtures) -> str:
    earlier = f.save(f.claim("Temporal", "3.10", valid_to=HANDOFF))
    later = f.claim("Temporal", "3.12", valid_from=HANDOFF)
    preview = f.preview(later)
    same([row["outcome"] for row in preview["comparisons"]], ["different_time"], "Preview outcome")
    same(f.list(earlier["entity"]), [earlier], "Preview remains read-only")
    f.save(later)
    same([c["value"] for c in f.list(earlier["entity"], as_of=BEFORE)], ["3.10"], "Before boundary")
    same([c["value"] for c in f.list(earlier["entity"], as_of=HANDOFF)], ["3.12"], "At boundary")
    return "Adjacent dates coexist and the exclusive end changes the answer at the exact boundary."


def separate_contexts(f: Fixtures) -> str:
    production = f.save(f.claim("Context", "3.12"))
    development = f.claim("Context", "3.10", context="development")
    same(
        f.preview(development)["comparisons"][0]["outcome"],
        "different_context",
        "Context comparison",
    )
    f.save(development)
    for context, value in (("production", "3.12"), ("development", "3.10")):
        same(
            [c["value"] for c in f.list(production["entity"], context=context, as_of=HANDOFF)],
            [value],
            f"{context} retrieval",
        )
    return (
        "Stored overlapping values in separate contexts and retrieved the correct value for each."
    )


def disputed_pair(f: Fixtures) -> str:
    first = f.save(f.claim("Dispute", "3.10"))
    candidate = f.claim("Dispute", "3.12")
    preview = f.preview(candidate)
    same(preview["comparisons"][0]["outcome"], "disputed", "Dispute preview")
    same(f.list(first["entity"]), [first], "Preview remains read-only")
    second = f.save(candidate)
    original = f.dispute(first, second)
    same(f.dispute(second, first), original, "Reversed dispute retry")
    fetched = f.http.request("GET", f"{DISPUTES}/{original['dispute_id']}")
    same(
        {claim["source"]["source_id"] for claim in fetched["claims"]},
        {first["source"]["source_id"], second["source"]["source_id"]},
        "Both evidence sources",
    )
    return "Saved one dispute for the pair and reopened it with both sources."


def missing_context(f: Fixtures) -> str:
    first = f.save(f.claim("Unknown", "3.10"))
    candidate = f.claim("Unknown", "3.12", context=None)
    same(
        f.preview(candidate)["comparisons"][0]["outcome"],
        "needs_review",
        "Unknown context decision",
    )
    second = f.save(candidate)
    f.dispute(first, second, expected=409)
    same(len(f.list(first["entity"])), 2, "Claims remain after rejected dispute")
    return "Flagged the missing context for review and rejected recording it as a definite dispute."


def resolution_history(f: Fixtures) -> str:
    old, new, path, decision = f.migration("Resolution")
    route = f"{path}/resolution"
    f.http.request(
        "PUT", route, body={**decision, "effective_at": "2026-11-26T00:00:00Z"}, expected=409
    )
    same(
        f.http.request("GET", f"{MEMORIES}/{old['claim_id']}"),
        old,
        "Invalid decision causes no change",
    )
    audit = f.http.request("PUT", route, body=decision)
    same(f.http.request("PUT", route, body=decision), audit, "Repeated resolution")
    f.http.request("PUT", route, body={**decision, "reason": "Different decision"}, expected=409)
    same(f.http.request("GET", route), audit, "Persisted audit")
    same(audit["previous_valid_to"], OLD_END, "Historical end preserved")
    same(audit["winner_claim_id"], new["claim_id"], "Selected winner")
    for at, claim in ((BEFORE, old), (HANDOFF, new)):
        result = f.list(old["entity"], as_of=at)
        same([row["claim_id"] for row in result], [claim["claim_id"]], "Historical handoff")
        same(result[0]["source"], claim["source"], "Historical source is preserved")
    return (
        "Rejected an invalid handoff, resolved at the boundary, and kept the old end and evidence."
    )


def dependency_impact(f: Fixtures) -> str:
    old, _, path, decision = f.migration("Impact root")
    service = f.save(f.claim("Impact API", "supported", predicate="runtime_compatibility"))
    dashboard = f.save(f.claim("Impact Dashboard", "supported", predicate="api_compatibility"))
    upstream, middle, leaf = [claim["claim_id"] for claim in (old, service, dashboard)]
    reason = {"reason": "The compatibility claim relies on this upstream claim."}
    for child, parent in ((middle, upstream), (leaf, middle)):
        f.http.request("PUT", f"{MEMORIES}/{child}/dependencies/{parent}", body=reason)
    f.http.request("PUT", f"{MEMORIES}/{upstream}/dependencies/{leaf}", body=reason, expected=409)
    status_path = f"{MEMORIES}/{leaf}/dependencies"
    same(f.http.request("GET", status_path)["status"], "clear", "Status before resolution")
    f.http.request("PUT", f"{path}/resolution", body=decision)
    impact = f.http.request("GET", f"{path}/impact")
    expected_paths = [[middle, upstream], [leaf, middle, upstream]]
    same([item["path"] for item in impact["affected"]], expected_paths, "Impact paths")
    same(impact["truncated"], False, "Untruncated dependency search")
    status = f.http.request("GET", status_path)
    same(status["status"], "needs_review", "Downstream review status")
    same(status["flags"][0]["path"], expected_paths[1], "Review path proof")
    same(f.http.request("GET", f"{MEMORIES}/{leaf}"), dashboard, "Dependent claim stays intact")
    return "Flagged both dependents, rejected a cycle, and preserved the dependent claim."


def draft_review(f: Fixtures) -> str:
    entity = f.entity("Extraction")
    note = f"On 2026-11-25, {entity} migrated from Python 3.10 to Python 3.12 in production."
    source = {
        "name": "Evaluation deployment note",
        "kind": "log",
        "source_id": f"eval-{f.run_id}-draft",
    }
    result = f.http.request("POST", f"{MEMORIES}/extract", body={"text": note, "source": source})
    drafts = result["drafts"]
    same([item["claim"]["value"] for item in drafts], ["3.10", "3.12"], "Draft values")
    same(drafts[0]["claim"]["valid_to"], HANDOFF, "Historical draft end")
    same(drafts[1]["claim"]["valid_from"], HANDOFF, "New draft start")
    require(
        all(item["quote"] == note for item in drafts),
        "Draft quotes must come from the original note",
    )
    same(f.list(entity), [], "Extraction does not save drafts")
    for item in drafts:
        f.save(item["claim"])
    same(f.list(entity)[0]["source"]["evidence"], note, "Saved draft cites its original text")
    unsupported = f.http.request(
        "POST", f"{MEMORIES}/extract", body={"text": "Please investigate.", "source": source}
    )
    same(unsupported["drafts"], [], "Unsupported extraction abstains")
    return (
        "Extracted two grounded drafts, saved them explicitly, and abstained on unsupported text."
    )


def cited_answer(f: Fixtures, mode: str) -> str:
    label = f"Cited {mode} API"
    old = f.save(f.claim(label, "3.10", valid_to=HANDOFF))
    new = f.save(f.claim(label, "3.12", valid_from=HANDOFF))
    f.save(f.claim(label, "30 days", predicate="backup_retention"))
    entity = old["entity"]
    for day, claim in (("2026-11-24", old), ("2026-11-25", new)):
        answer = f.ask(
            f"Which Python runtime version was {entity} running on {day}?",
            mode,
            entity=entity,
            context="production",
            limit=1,
        )
        same(answer["status"], "answered", "Grounded historical answer")
        same(answer["as_of"], f"{day}T00:00:00Z", "Date selected from the question")
        same(
            [source["claim_id"] for source in answer["evidence"]],
            [claim["claim_id"]],
            "Top evidence",
        )
        same(answer["evidence"][0]["source"], claim["source"], "Citation source and quote")
    return (
        "Ranked Python ahead of a backup-policy claim and cited the correct source on both dates."
    )


def disputed_answer(f: Fixtures, mode: str) -> str:
    label = f"Contested {mode} API"
    first = f.save(f.claim(label, "3.10"))
    second = f.save(f.claim(label, "3.12"))
    entity = first["entity"]
    result = f.ask(
        f"What Python version does {entity} use?",
        mode,
        entity=entity,
        predicate=PREDICATE,
        context="production",
        as_of=HANDOFF,
        limit=1,
    )
    same(result["status"], "disputed", "Overlapping values are explicitly disputed")
    same(
        {item["claim_id"] for item in result["evidence"]},
        {first["claim_id"], second["claim_id"]},
        "Evidence includes both conflicting claims",
    )
    require(len(result["matches"]) <= 1, "Match response ignored the requested limit")
    return "Reported the conflict and both sources even with a one-match ranking limit."


def abstention(f: Fixtures, mode: str) -> str:
    entity = f.entity(f"Absent {mode}")
    result = f.ask(f"What Python version does {entity} use?", mode, entity=entity, as_of=HANDOFF)
    same(result["status"], "insufficient_evidence", "Absent entity status")
    same(result["evidence"], [], "Absent entity has no citations")
    return "Returned insufficient evidence for an entity with no matching records."


def dashboard(f: Fixtures) -> str:
    page = f.http.request("GET", "/dashboard/", raw=True)
    require(
        "MemoryMesh" in page and 'id="root"' in page,
        "Dashboard HTML did not contain the application mount",
    )
    assets = set(
        re.findall(r"""(?:src|href)=["'](/dashboard/assets/[\w.-]+\.(?:js|css))["']""", page)
    )
    for suffix, media in (
        (".js", ("text/javascript", "application/javascript")),
        (".css", ("text/css",)),
    ):
        paths = sorted(asset for asset in assets if asset.endswith(suffix))
        require(bool(paths), f"Dashboard {suffix} bundle URL is missing")
        for path in paths:
            require(
                bool(f.http.request("GET", path, raw=True, media=media)),
                f"Empty dashboard asset: {path}",
            )
    schema = f.http.request("GET", "/openapi.json")
    for path, method in (
        (DISPUTES, "get"),
        (f"{MEMORIES}/ask", "post"),
        (f"{DISPUTES}/{{dispute_id}}/impact", "get"),
    ):
        require(method in schema["paths"][path], f"Missing API operation: {method} {path}")
    return (
        "Fetched the dashboard HTML, JavaScript, and CSS and checked the core OpenAPI operations."
    )


def cases_for(mode: str) -> list[Case]:
    cases = [
        Case("provenance", "Provenance and immutable source IDs", provenance),
        Case("temporal", "Adjacent dates and read-only conflict preview", temporal_preview),
        Case("contexts", "Coexisting contexts", separate_contexts),
        Case("dispute", "Saved dispute and reversed retry", disputed_pair),
        Case("unknown", "Missing context goes to review", missing_context),
        Case("resolution", "Historical resolution and audit", resolution_history),
        Case("dependencies", "Direct and transitive dependency impact", dependency_impact),
        Case("extraction", "Draft extraction and explicit approval", draft_review),
    ]
    for method in ("keyword", "semantic") if mode == "both" else (mode,):
        cases.extend(
            [
                Case(
                    f"cited-{method}",
                    f"Historical answer with citation ({method})",
                    lambda f, m=method: cited_answer(f, m),
                ),
                Case(
                    f"disputed-{method}",
                    f"Conflicting answer with both sources ({method})",
                    lambda f, m=method: disputed_answer(f, m),
                ),
                Case(
                    f"abstain-{method}",
                    f"Insufficient evidence ({method})",
                    lambda f, m=method: abstention(f, m),
                ),
            ]
        )
    return [*cases, Case("dashboard", "Dashboard bundle and API contract", dashboard)]
