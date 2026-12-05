# Phase 7 dashboard

Start MemoryMesh with `docker compose up --build -d --wait` and open the
[dashboard](http://127.0.0.1:8000/dashboard/). The dashboard and API share the
same local service. The Docker build bundles the frontend. Swagger remains at
[API docs](http://127.0.0.1:8000/docs).

## Walk through a migration

1. Select **Run demo**. This creates labeled Orion claims and their evidence,
   a resolved migration, an open disagreement, and a dependency. Subsequent runs
   reuse the demo records.
2. Open **Timeline**, set the entity to `Demo · Orion API`, and filter to
   `2026-11-24` to see Python 3.10, then `2026-11-25` to see Python 3.12.
3. Open **Knowledge graph** and select a claim node or its button to see its
   source. Clear the entity filter to include other recent entities. Inspect
   `Demo · Orion Dashboard` to see its dependency review flag.
4. Open **Disputes**. Select a resolved record to see the decision and its impact,
   or an open record to compare its two sources. The resolution form offers
   only claims with a valid temporal handoff.
5. Open **Playground**. Under **Extract claims**, use the example, extract drafts,
   and save a reviewed claim. Use **Ask a question** and the demo question to
   retrieve a dated answer with evidence.

The overview counts only the recent claims and disputes loaded by the dashboard.
The timeline has pagination and exact entity/context filters. The graph displays
up to 12 claims, with edges whose endpoints appear in the current view.

## Develop the dashboard

With the local API running, use Node.js 22.12 or newer:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173/dashboard/`. Vite forwards API requests to the local
backend. `npm run build` type-checks the project and writes the production output
to `frontend/dist`. Restart a Python-only backend after that build to serve the
dashboard from FastAPI.

On Windows, if a OneDrive checkout causes a Docker `invalid file request`, build
from a checkout of the source in a local folder outside OneDrive. An already-built
image can be started with `docker compose up -d --no-build --wait`.
