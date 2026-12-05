# Phase 6 workflow

Link a claim to another claim it depends on. When a dispute resolution supersedes
an upstream claim, MemoryMesh reports which direct and indirect dependents need
review. It shows one shortest dependency path and the original resolution audit.
The dependent claims keep their existing dates and source evidence.

## Run the Windows demo

From the MemoryMesh folder in PowerShell with the API running:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase6.ps1
```

On a fresh checkout, start the stack with `docker compose up --build -d --wait`.
If Docker reports an `invalid file request` in a OneDrive folder, build from a
local checkout outside the synced folder. If the image has already been built,
`docker compose up --no-build -d --wait` starts it without reading source files.

The demo saves four labeled claims, two dependencies, one dispute, and a resolution.
It links a dashboard claim to an API compatibility claim, then links the API claim
to Python 3.10. When the migration supersedes 3.10, both dependent claims appear
in the impact results. The demo checks that the dashboard's claim remains readable.

## Try it in the API

1. Store both the dependent claim and the required claim. Copy their IDs.
2. Use `PUT /api/v1/memories/{claim_id}/dependencies/{required_claim_id}` with
   `{"reason": "The API runtime assumes Python 3.10"}`. The first ID is the
   dependent claim, and the second is the exact claim version it relies on.
3. Read `GET /api/v1/memories/{claim_id}/dependencies` to see direct prerequisites
   and flags from upstream resolutions.
4. Follow the [Phase 4 workflow](PHASE4.md) to resolve a dispute that supersedes
   the required claim. Then read `GET /api/v1/conflicts/disputes/{dispute_id}/impact`
   to see affected claims and paths, or recheck each dependent's status.

Paths are listed in dependency order from the dependent back to the superseded
claim. An HTTP 409 rejects a self-link, a cycle, or a changed reason on an existing
link. Retrying the original request returns the existing link.

The status endpoint returns `clear` when the search is complete and found no
flags, `needs_review` when it found at least one, or `incomplete` when it hit a
search limit without finding a flag. Searches default to five hops, support
`max_depth=1` through `10`, and inspect up to 200 reachable claims. `truncated`
means there may be additional results beyond those limits.

Flags are derived from the graph and the saved resolution. They appear when the
decision is recorded, including for a scheduled change. A link added later can
still reveal an earlier resolution. The flag is a request to revalidate the claim;
MemoryMesh leaves the original dependency and evidence available for review.
