# MemoryMesh

**Conflict-aware memory for AI agents.** Store claims with their sources, context,
and dates, then inspect disagreements without losing the evidence behind either claim.

[Quick start](#quick-start) · [Architecture](#architecture) · [Demo](#try-the-demo) · [API](#api-reference) · [Tests](#development-and-tests)

## The problem

An agent's memory can contain old facts, facts that apply to different environments,
and reports that genuinely disagree. A search for “What Python version does Server A
use?” might return both 3.10 and 3.12. The agent needs to know **when each claim
applies, where it applies, and who reported it** before it can use either answer.

| Situation | How MemoryMesh handles it |
| --- | --- |
| Python 3.10 was valid until the migration, and 3.12 became valid on the migration date. | Keeps both claims and uses their validity dates to distinguish the periods. |
| Production uses 3.12 and development uses 3.10. | Keeps both versions under their respective contexts. |
| Two sources report different production versions for overlapping dates. | Explains the disagreement and lets you save a dispute that links both claims and their evidence. |
| A report omits its context. | Preserves the missing context and flags the comparison for review when it cannot rule out a disagreement. |

**Current status:** Phase 3. The backend supports structured claim ingestion,
historical filtering, conflict previews, and saved disputes. The roadmap includes
dispute resolution, temporal supersession, natural-language ingestion, semantic search,
dependency tracking, and a dashboard.

## Quick start

You need **Git, Docker, and Docker Compose**. On Windows, start Docker Desktop
with Linux containers enabled. The Docker setup includes Python.

```powershell
git clone https://github.com/Vaibhavmohanty25/MemoryMesh.git
cd MemoryMesh
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set `NEO4J_PASSWORD` in `.env` to at least eight characters. Letters, numbers,
hyphens, and underscores work well with Compose. Keep `.env` local.

```powershell
docker compose config --quiet
docker compose up --build -d --wait
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

On macOS or Linux, use `cp -n .env.example .env` for the initial copy, edit it with
your preferred editor, and check readiness with `curl -fsS http://127.0.0.1:8000/health/ready`.
The Docker Compose commands are the same.

| Service | Local address |
| --- | --- |
| API and interactive Swagger docs | [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |
| Neo4j Browser | [http://127.0.0.1:7474](http://127.0.0.1:7474) · username `neo4j` |
| Neo4j Bolt | `bolt://127.0.0.1:7687` |

`docker compose down` stops the stack and preserves the named Neo4j data volume.

## Architecture

```mermaid
flowchart LR
    Client[Client or AI agent] --> API[FastAPI routes]
    API --> Schema[Pydantic schemas]
    Schema --> Service[Memory service]
    Service --> Rules[Conflict rules]
    Service --> Repo[Neo4j repository]
    Repo --> Graph[(Neo4j)]
```

FastAPI receives claims and queries. Pydantic validates the request. The memory
service evaluates disputes with deterministic rules, and the repository executes
parameterized Cypher queries and transactions. Docker Compose starts the API after
Neo4j passes its health check.

```mermaid
flowchart LR
    E[Entity] -->|HAS_CLAIM| A[Claim A]
    E -->|HAS_CLAIM| B[Claim B]
    A -->|SUPPORTED_BY| S1[Source A]
    B -->|SUPPORTED_BY| S2[Source B]
    D[Dispute] -->|INVOLVES| A
    D -->|INVOLVES| B
```

Each claim stores a value, optional context and validity dates, and a server-generated
recording timestamp. Sources preserve provenance and optional evidence. A saved
dispute links two stored claims and records why they conflict and when the dispute
was recorded.

## How it works

1. **Store a claim.** Submit an entity, predicate, value, and source to `POST /api/v1/memories`. Add context and validity dates where known.
2. **Retrieve relevant claims.** Filter by entity, predicate, context, or `as_of`. The validity window includes `valid_from` and excludes `valid_to`. Timestamps are normalized to UTC, and missing bounds stay open for filtering.
3. **Preview a candidate.** Submit the same claim structure to `POST /api/v1/conflicts/preview`. MemoryMesh compares it with stored claims for the same entity and predicate and explains each result. Preview is read-only.
4. **Save a dispute.** If the comparison is `disputed`, store the candidate and submit both claim IDs. Saving the same pair again returns the existing dispute, even if the IDs arrive in reverse order.
5. **Review the evidence.** Open the dispute by ID to see its reason, both claims, and their source details. Both claims remain available for historical queries.

## Try the demo

From the repository folder with the stack running, use PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase2.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase3.ps1
```

On macOS or Linux with PowerShell installed, run `pwsh -NoProfile -File ./demo-phase2.ps1`
and `pwsh -NoProfile -File ./demo-phase3.ps1`.

- **Phase 2** checks separate validity periods, different contexts, and overlapping disagreement. It saves one labeled baseline claim. [Conflict preview walkthrough](PHASE2.md)
- **Phase 3** previews a disagreement, stores both claims, saves the dispute, retries in reverse order, and reads back both sources. It saves two labeled claims and one dispute. [Saved dispute walkthrough](PHASE3.md)

### Example claim

Paste this into `POST /api/v1/memories` or `POST /api/v1/conflicts/preview` in the Swagger docs:

```json
{
  "entity": "Server A",
  "predicate": "uses_python_version",
  "value": "3.12",
  "context": "production",
  "valid_from": "2026-11-25T00:00:00Z",
  "source": {
    "source_id": "server-a-deployment-2026-11-25",
    "name": "Deployment log",
    "kind": "log",
    "evidence": "Server A migrated to Python 3.12."
  }
}
```

For an as-of query, filter by `entity=Server A`, `context=production`, and `as_of=2026-11-26T00:00:00Z`.

## API reference

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/memories` | Append a structured claim and its provenance. |
| `GET` | `/api/v1/memories` | List claims with exact-match filters, `as_of`, and pagination. |
| `GET` | `/api/v1/memories/{claim_id}` | Read a claim and its source. |
| `POST` | `/api/v1/conflicts/preview` | Preview and explain comparisons with a proposed claim. |
| `POST` | `/api/v1/conflicts/disputes` | Save or retrieve the dispute for a pair of stored claim IDs. |
| `GET` | `/api/v1/conflicts/disputes/{dispute_id}` | Read a saved dispute and both sources. |
| `GET` | `/health/live` | Check that the API process is up. |
| `GET` | `/health/ready` | Check that the API can query Neo4j. |

The preview returns `different_time`, `different_context`, `same_value`,
`needs_review`, or `disputed` for each comparison. Follow `has_more` with the
next `offset` to see additional comparisons. Reuse a `source_id` only when its
metadata matches the stored source. Use a new ID for revised evidence.

The API binds to localhost in Compose and is intended for local development.

## Tech stack

| Technology | Role |
| --- | --- |
| Python and Uvicorn | Backend runtime and ASGI server. The Docker image uses Python 3.12. |
| FastAPI | HTTP routes, OpenAPI schema, and Swagger UI. |
| Pydantic and Pydantic Settings | Claim and query validation, UTC normalization, and environment configuration. |
| Neo4j Community and Cypher | Persistent graph relationships linking claims, sources, and disputes. |
| Docker Compose | Local API and database setup with health checks and a persistent volume. |
| pytest and Ruff | API and database integration tests, linting, and formatting. |

### Project layout

```text
backend/
  api/        HTTP endpoints
  core/       Conflict rules and domain errors
  database/   Repository interface and Neo4j implementation
  models/     Claim, source, query, and dispute schemas
  services/   Ingestion, retrieval, conflict preview, and dispute recording
  tests/      Schema, API, and Neo4j integration tests
```

## Development and tests

Use Python 3.11 or newer. In Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
```

On macOS or Linux, use `python3 -m venv .venv` and `.venv/bin/python` for the
remaining Python commands. Use the opt-in flag to test against the running Neo4j service:

```powershell
docker compose up -d --wait neo4j
$env:MEMORYMESH_INTEGRATION = '1'
try {
    .\.venv\Scripts\python.exe -m pytest -q
} finally {
    Remove-Item Env:MEMORYMESH_INTEGRATION
}
```

To run the API in Python while keeping Neo4j in Docker, stop the Compose backend
with `docker compose stop backend`, then run
`.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload` from the project root.
The local backend reads the host-facing Neo4j settings from `.env`.

## Troubleshooting

- **Neo4j is `unhealthy`.** Check `docker compose logs --tail 100 neo4j backend`. Repeated authentication failures usually mean `.env` and the existing database password differ. Match the password in `.env` to the existing database. The data volume retains its credentials, so changing `.env` alone does not reset them.
- **Docker is unreachable.** Start Docker Desktop and wait for the Linux engine. Run `docker info` to check the connection.
- **A port is already in use.** Stop the other local process or change the host port in Compose and use it when making requests.
