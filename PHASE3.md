# MemoryMesh Phase 3 workflow

Phase 3 lets you explicitly record a dispute between two stored claims and reopen
it by ID. Neo4j links the dispute to both claims and returns their existing source
evidence. Repeating the same claim pair, including in reverse order, returns the
same dispute ID and recording time.

## Run the Windows demo

From the MemoryMesh folder in PowerShell, run:

```powershell
docker compose up --build -d --wait
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase3.ps1
```

The demo seeds two contradictory production claims under a uniquely named entity,
records their dispute, retries in reverse order, and reads it back with both
sources. Each run saves two labeled demo claims and one dispute in your database.

## Try it in the API docs

Open [MemoryMesh API docs](http://127.0.0.1:8000/docs) and follow these steps.

1. Store a production Python 3.10 claim via `POST /api/v1/memories` and copy its ID.
2. Submit Python 3.12 with the same entity, predicate, and context and overlapping
   dates to `POST /api/v1/conflicts/preview`. Expect `disputed` for the stored claim.
3. Store Python 3.12 via `POST /api/v1/memories` with its own source and copy its ID.
4. Call `POST /api/v1/conflicts/disputes` with `{"claim_ids": ["first UUID", "second UUID"]}`.
   Expect HTTP 200 and a `dispute_id`, a reason, and two claims with their source metadata.
5. Call `GET /api/v1/conflicts/disputes/{dispute_id}` to reopen it. Either original
   claim can still be retrieved by its own ID.

The save endpoint rechecks eligibility using the Phase 2 rules. A missing claim
returns 404. Different entities, predicates, contexts, disjoint periods, equal
values, and comparisons needing context review return 409. Supplying the same
claim ID twice returns 422.

The saved dispute records a disagreement. Both claims retain their validity dates
and source evidence. Choosing a winning claim and superseding history are separate
steps for a later phase.
