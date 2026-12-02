# MemoryMesh — Phase 1

For the conflict preview and Windows demo, see [the Phase 2 workflow](PHASE2.md).
For saved disputes and their source evidence, see [the Phase 3 workflow](PHASE3.md).

A local, structured memory store with source provenance and explicit validity
dates. FastAPI validates input with Pydantic and persists claims in Neo4j.

This phase accepts structured facts. Every POST appends a claim; conflicting and
duplicate facts can coexist. It does not extract facts from prose, decide which
claim is true, replace memories, generate embeddings, or run an LLM. There is no
frontend in Phase 1. See `VERIFICATION.md` for checks performed in this workspace.

## Architecture

```text
FastAPI routes -> MemoryService -> MemoryRepository -> Neo4j
                       |
                 Pydantic schemas

(Entity)-[:HAS_CLAIM]->(Claim)-[:SUPPORTED_BY]->(Source)
```

```text
backend/
  main.py                 Application factory and database lifecycle
  config.py               Validated environment settings
  api/routes.py           Ingestion, retrieval, and health endpoints
  models/memory.py        Claim, source, and query schemas
  services/memory.py      Claim IDs and server recording timestamps
  database/repository.py  Repository interface
  database/neo4j.py       Atomic transactions and parameterized Cypher
  core/errors.py          Storage and provenance conflict errors
  tests/                  Schema, HTTP, and real-database tests
```

FastAPI provides documented HTTP endpoints; Pydantic validates temporal and source
fields; Neo4j stores the entity/claim/evidence relationships. Compose supplies a
repeatable local database and backend. Synchronous route functions run blocking
database calls in FastAPI's worker threads. Startup creates uniqueness constraints
and a lookup index; failed database initialization prevents API startup. The
driver is closed when the application shuts down.

## Start with Docker Desktop (Windows PowerShell)

Install Docker Desktop with Linux containers and Docker Compose. Open PowerShell
in this project folder. All commands below run from the folder containing this
README. No Node.js, OpenAI key, or frontend setup is needed.

```powershell
# Preserve .env if it already exists.
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set `NEO4J_PASSWORD` to a local password of at least eight characters. Use letters,
numbers, hyphens or underscores; avoid `/`, `$`, `#` and spaces to keep Compose
interpolation and Neo4j authentication straightforward. A generated local password
may already be present in `.env` when working in the original implementation folder.
The password is never committed or included in the project archive.

```powershell
docker info
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

- API documentation: <http://127.0.0.1:8000/docs>
- Neo4j Browser: <http://127.0.0.1:7474> (user `neo4j`, password from `.env`)
- Bolt connection: `bolt://127.0.0.1:7687`

Ports bind to localhost. Compose uses the `neo4j` hostname inside the backend
container and ignores the host-facing `NEO4J_URI` there. The bundled Compose
database and username are both `neo4j`.

Neo4j data lives in the named `neo4j_data` volume. Normal shutdown and recreation
preserve it:

```powershell
docker compose down
docker compose up -d --wait
```

Avoid `docker compose down -v` when you need to retain memories. Changing the
password in `.env` does not change credentials in an existing database volume;
change the database password in Neo4j Browser as well.

## Run the backend directly in Python

Use Python 3.11 or newer (the development checks used Python 3.13). The Docker
backend uses Python 3.12. Run either this backend or the Compose backend on port
8000, not both.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Create/edit .env as described above, then start only the database.
docker compose up -d --wait neo4j

# Stop the Compose backend if it is already using port 8000.
docker compose stop backend
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Using the virtual environment's Python directly avoids PowerShell activation
policy changes. The backend loads `.env` relative to this project, and environment
variables override it. `NEO4J_PASSWORD` is required and has no built-in default.

## Ingest and retrieve a claim

In another PowerShell window:

```powershell
$base = 'http://127.0.0.1:8000'
$payload = @{
    entity = 'Server A'
    predicate = 'uses_python_version'
    value = '3.12'
    context = 'production'
    confidence = 0.95
    valid_from = '2026-11-25T00:00:00Z'
    source = @{
        source_id = 'deployment_log_001'
        name = 'Server A deployment log'
        kind = 'log'
        evidence = 'Server A migrated to Python 3.12 on November 25, 2026.'
        observed_at = '2026-11-25T00:05:00Z'
    }
}

$memory = Invoke-RestMethod -Method Post -Uri "$base/api/v1/memories" `
    -ContentType 'application/json' -Body ($payload | ConvertTo-Json -Depth 5)
$memory | ConvertTo-Json -Depth 5
Invoke-RestMethod "$base/api/v1/memories/$($memory.claim_id)"
Invoke-RestMethod "$base/api/v1/memories?entity=Server%20A&context=production&limit=50&offset=0"
Invoke-RestMethod "$base/api/v1/memories?entity=Server%20A&as_of=2026-11-25T00%3A00%3A00Z"
```

Inspect the same data in Neo4j Browser:

```cypher
MATCH (e:Entity {name: 'Server A'})-[:HAS_CLAIM]->(c:Claim)
      -[:SUPPORTED_BY]->(s:Source)
RETURN e, c, s;
```

## API and data semantics

| Endpoint | Behavior |
| --- | --- |
| `POST /api/v1/memories` | Validate and atomically store a claim plus provenance; 201 with Location |
| `GET /api/v1/memories/{claim_id}` | Return a claim with its source, or 404 |
| `GET /api/v1/memories` | List with optional exact entity, predicate, context and as_of filters |
| `GET /health/live` | Process liveness; no database call |
| `GET /health/ready` | Database query; 503 if storage is unavailable |

Lists return a JSON array, ordered by `recorded_at` descending and then claim ID
descending. `limit` defaults to 50 and accepts 1–200; `offset` is nonnegative.
There is no total-count query in this phase. Offset pagination can shift when
new claims arrive between requests.

- Required claim fields: `entity`, `predicate`, `value` (nonblank strings), and
  `source`. Entity and predicate identifiers are limited to 200 characters each
  to fit database index limits even with Unicode; values allow 2,000 characters.
  Values are strings in Phase 1, including version numbers.
- Source requires `source_id`, `name`, and `kind` (`document`, `log`, `user`,
  `api`, `other`). Optional fields are `uri`, `evidence`, `observed_at`,
  and `trust_score`. URI is stored as evidence metadata; nothing fetches it.
- Optional context, confidence, dates and trust scores remain null when unknown.
  Context is a single exact-match string in Phase 1.
- `valid_from` and `valid_to` describe real-world validity. Supplied timestamps
  require `Z` or a timezone offset and are normalized to UTC. An interval is `[valid_from, valid_to)`;
  `valid_to` must be later than `valid_from` when both are provided.
- `as_of` only filters explicit bounds. Missing bounds are unbounded for this
  filter; a match does not prove that an undated fact was true at that instant.
  Omitting `as_of` returns history as well as currently dated claims.
- `recorded_at` and UUID `claim_id` are server-generated. `superseded_at` is a
  reserved nullable field returned as null; clients cannot set it. Full belief
  history and automatic supersession are later-phase work.
- Confidence and source trust scores are caller-supplied numbers from 0 to 1.
  MemoryMesh does not compute or calibrate them in this phase.
- A source ID can be reused only with identical validated metadata. Changed
  evidence or metadata returns 409 without writing a claim; use a new source ID
  for a new source version. Unknown body fields and invalid data return 422.
- A repeated POST creates another claim. There is no deduplication, idempotency
  key, automatic overwrite, contradiction resolution, or write/update endpoint.
- Database errors return a generic 503 without connection details. HTTP routes
  have no authentication and are intended for local development.

## Tests (PowerShell)

Install `requirements-dev.txt` into a virtual environment as above. Unit/API tests
run without Docker; their database substitute exists only in the test folder.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
```

Real-database tests are skipped unless explicitly enabled. They verify graph
relationships, temporal query boundaries, source reuse, atomic rollback, query
parameterization, and retrieval through another database connection. They create
randomly prefixed fixture records and delete only those fixture records afterward.
Use a local development database, with schema-creation permission.

```powershell
docker compose up -d --wait neo4j
$env:MEMORYMESH_INTEGRATION = '1'
try {
    .\.venv\Scripts\python.exe -m pytest -q
} finally {
    Remove-Item Env:MEMORYMESH_INTEGRATION -ErrorAction SilentlyContinue
}
```

For a manual volume-persistence check, ingest the sample, save its claim ID, run
`docker compose down` and `docker compose up -d --wait`, then GET the saved ID.

## Troubleshooting

- If `docker info` cannot connect, start Docker Desktop and wait until its Linux
  engine is ready. Check WSL 2 support if Docker Desktop reports a startup error.
- For startup failures, use `docker compose logs --tail 100 neo4j backend`.
- If a port is occupied, stop the other local process or change the published
  Compose port and use that port in your requests.
- If Python startup reports a missing or short password, edit `.env` or correct
  an overriding `NEO4J_PASSWORD` environment variable.

Implementation references: [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/),
[Pydantic settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/),
[Neo4j transactions](https://neo4j.com/docs/python-manual/current/transactions/).
