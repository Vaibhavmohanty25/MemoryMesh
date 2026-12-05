# Phase 4 workflow

Resolve a saved dispute by choosing the claim that starts at the effective date
and recording a reason. The losing claim ends at that boundary and remains
available with its source evidence. The audit preserves the previous validity
end, the effective date, and when MemoryMesh recorded the decision.

## Run the Windows demo

From the MemoryMesh folder in PowerShell:

```powershell
docker compose up --build -d --wait
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase4.ps1
```

The demo creates two labeled claims, one dispute, and one resolution. It checks
that Python 3.10 is returned immediately before the migration and 3.12 at the
effective date. It also checks that both the audit and the old evidence are readable.

## Try it in the API

Open [the API docs](http://127.0.0.1:8000/docs).

1. Store two claims for the same entity, predicate, and context, with different
   values. Give the newer claim a `valid_from` inside the older claim's interval.
2. Create a dispute with `POST /api/v1/conflicts/disputes` using both claim IDs.
3. Send `PUT /api/v1/conflicts/disputes/{dispute_id}/resolution` with the winning
   `winner_claim_id`, its `valid_from` as `effective_at`, and a nonempty `reason`.
4. Call `GET /api/v1/memories` with `entity`, `context`, and `as_of`. Compare the
   instant before the change with the exact boundary.
5. Read the audit with `GET /api/v1/conflicts/disputes/{dispute_id}/resolution`.
   Open the original dispute for both claims and their sources.

The losing claim must span the effective date and retain a nonempty interval.
Its `valid_to` becomes the exclusive effective date, and its `superseded_at`
becomes the audit's server-generated `recorded_at`. The original end is preserved
as `previous_valid_to`, including null for an open end. The winner keeps its own
validity bounds. This action applies only to the two claims in the dispute.

Identical retries return the same resolution. A different resolution for the same
dispute, an ineligible date or winner, or a second attempt to supersede the same
losing claim returns HTTP 409. A missing resolution returns HTTP 404. `as_of`
uses the latest validity bounds. The audit is where you can inspect when the
revision was recorded and what end date it replaced.
