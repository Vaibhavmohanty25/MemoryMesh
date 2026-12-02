# MemoryMesh Phase 2 workflow

Phase 2 adds a read-only conflict preview for structured claims. It uses the
entity, predicate, validity period, context, value, and source fields from Phase 1.

## Run the demo on Windows

Open PowerShell in the MemoryMesh project folder and run:

```powershell
docker compose up --build -d --wait
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase2.ps1
```

The execution policy flag applies only to this PowerShell process. The demo
creates one baseline claim with a unique entity name on each run. It submits
three candidates to the preview endpoint and checks that the baseline claim is
still the only stored claim for that entity.

| Scenario | Baseline | Candidate | Expected outcome |
| --- | --- | --- | --- |
| Migration | Production used 3.10 until November 25 | Production uses 3.12 starting November 25 | `different_time` |
| Development | Production used 3.10 in November | Development uses 3.12 from November 1 | `different_context` |
| Dispute | Production used 3.10 until November 25 | Another source reports 3.12 in production starting November 10 | `disputed` |

The demo stops with an error if any outcome differs or if a preview adds a claim.

## Try the workflow manually

1. Open [the API docs](http://127.0.0.1:8000/docs).
2. Use `POST /api/v1/memories` to store a baseline claim with its source.
3. Submit a candidate to `POST /api/v1/conflicts/preview` using the same JSON
   structure. Use the same entity and predicate to compare it with the baseline.
4. Read each comparison's `outcome`, `reason`, and `existing.source`. The
   candidate's evidence is under `candidate.source`.
5. Query `GET /api/v1/memories?entity=...` to inspect the stored claims.
   Use the regular ingestion endpoint when you want to save a candidate.

The preview looks up exact entity and predicate matches in Neo4j. It compares
each match in this order:

1. Provably separate periods give `different_time`. An end timestamp is
   exclusive, so it can equal the next claim's start without overlap.
2. Different explicit contexts give `different_context`.
3. Equal values give `same_value`.
4. Different values with missing context give `needs_review` when the dates
   leave possible overlap.
5. Different values in the same explicit context give `disputed` when dates
   leave possible overlap. Missing dates alone do not establish separation.

Results are per stored claim. The API returns at most 20 comparisons by default
and accepts `limit` from 1 to 100. When `has_more` is true, preview the same
candidate again with `offset` increased by the page size. An empty array on the
first page means there were no stored claims with that entity and predicate.

The dispute is reported in the preview response with evidence from both claims.
Persisting dispute decisions and automatically superseding claims are separate
milestones. Source confidence and trust scores remain available as evidence for
the person reviewing the result.
