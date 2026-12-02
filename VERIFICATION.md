# Verification — December 2, 2026

## Automated tests

`python -m pytest -q -W error` with `MEMORYMESH_INTEGRATION=1`:
34 tests passed, including four tests against the real Neo4j Docker container.
Tests ran on Windows with Python 3.13.7. The suite covers schema validation,
provenance, API error responses, filtering and pagination, validity boundaries,
UTC normalization, parameterized queries, atomic source-conflict rollback,
and reads through a new database connection. Without the integration flag,
30 tests run and the four database tests are skipped.

Ruff lint and formatting checks passed. `pip check` found no dependency conflicts.
Code review identified a possible Unicode index-key overflow; indexed identifiers
are now limited to 200 characters, with a real-database boundary regression test.

## Docker and HTTP checks

- `docker compose config --quiet` passed.
- `docker compose up --build -d --wait` built the Python 3.12 backend and started
  it with Neo4j 5.26 Community. Both services reported healthy.
- HTTP calls to `/health/live` and `/health/ready` succeeded.
- An HTTP POST created a demonstration claim, and GET returned its source evidence
  and UTC-normalized validity timestamp.
- After `docker compose down` and `docker compose up -d --wait`, GET returned the
  same claim ID and evidence, confirming named-volume persistence after container
  recreation. The demo is named `Server A (Phase 1 demo)`.
- The stack was left running on localhost: API 8000, Neo4j Browser 7474, Bolt 7687.

## Blockers and limits

No unresolved implementation or verification blockers remain. Initial dependency
downloads and local test connections required access beyond the restricted
execution environment; they succeeded when rerun with that access. Docker
Desktop was started for verification.

Python 3.11 was not separately tested. The container verifies Python 3.12 startup
and HTTP behavior; the full test suite ran on Python 3.13. This phase does not
implement contradiction resolution, semantic retrieval, LLM extraction, a frontend,
or automatic supersession. Confidence and trust scores are stored as supplied.
