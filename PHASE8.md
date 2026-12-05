# MemoryMesh evaluation and hackathon demo

MemoryMesh is a local reference app for storing claims with dates and evidence,
recording disagreements, and tracing what needs review when a claim changes.

## Verify the project

Start Docker Desktop, then run these from the project folder in PowerShell:

```powershell
docker compose up --build -d --wait
py -3 -m evaluation --json reports/evaluation.json --markdown reports/evaluation.md
```

The runner uses Python 3.11+ and the standard library. It checks the live Docker
API and Neo4j. Each run writes uniquely labeled synthetic claims and keeps them
in the local database for inspection. Run it against a separate development
database if you want an uncluttered dashboard. Reports are local files.

The default run checks both semantic and keyword retrieval. The first semantic
query may download the local embedding model. Use `--mode keyword` for a demo
machine without a cached model or network access. `--base-url` targets a local
stack on a different port. The runner exits with `0` when all scenarios pass,
`1` when a scenario fails, and `2` when readiness blocks the run.

The scorecard exercises evidence preservation, adjacent dates, separate contexts,
saved disagreements, missing context, the resolution audit, direct and transitive
dependency flags, text extraction, cited answers, and the production dashboard
bundle. It reports outcomes for fixed synthetic scenarios. Use a separate labeled
dataset to measure retrieval or extraction accuracy on broad real-world inputs.

If the source lives in OneDrive and Docker reports `invalid file request`, use a
checkout outside the synced folder for the build. Start an already-built image
with `docker compose up -d --no-build --wait`.

If port 8000 is occupied, set `MEMORYMESH_API_PORT=8010` in `.env`, recreate the
backend, and open `http://127.0.0.1:8010/dashboard/`. Pass
`--base-url http://127.0.0.1:8010` to the evaluation command.

## Three-minute judge walkthrough

Open the [dashboard](http://127.0.0.1:8000/dashboard/) and select **Run demo**.

| Time | What to show | What judges should see |
| --- | --- | --- |
| 0:00–0:25 | Introduce Orion API. Show the claim graph and its source nodes. | Several Python values can coexist. The date, context, and source explain how each value should be used. |
| 0:25–1:05 | Open **Timeline**, filter the entity to `Demo · Orion API`, and compare `2026-11-24` with `2026-11-25`. | Python 3.10 appears before the migration and 3.12 appears at the boundary. Click either claim to show its original evidence. |
| 1:05–1:50 | In **Disputes**, open the Orion 3.11 vs 3.12 report and then the resolved 3.10 vs 3.12 migration. | The open report preserves both sources. The resolved record explains the handoff and lists the dashboard claim that needs revalidation. |
| 1:50–2:30 | In **Playground → Ask a question**, use the demo question. Switch retrieval to **Keyword** if needed. | The answer cites the runtime inventory for Python 3.10. Change the date to `2026-11-25` to retrieve the deployment log for 3.12. |
| 2:30–3:00 | Show the evaluation scorecard. | The examples are reproducible with a single command, including cases where the correct result is to preserve uncertainty. |

**Opening line:** An agent can remember two different versions of the same fact.
MemoryMesh gives it the dates, context, and evidence to understand why they differ.

**If there is extra time:** Use **Playground → Extract claims → Use example** and
extract two drafts without saving them. Show the supporting quote and the two
adjacent validity intervals. For an API view, open [Swagger](http://127.0.0.1:8000/docs).
