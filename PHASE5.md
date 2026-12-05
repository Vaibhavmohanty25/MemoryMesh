# Phase 5 workflow

MemoryMesh can turn a note into claim drafts and answer a question using matching
stored claims and their sources. The key-free demo uses local extraction rules
and a local embedding model.

## Run the demo

From the MemoryMesh folder in Windows PowerShell:

```powershell
docker compose up --build -d --wait
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\demo-phase5.ps1
```

The first semantic question downloads the English BGE embedding model. Compose
keeps it in a named cache volume. The demo saves two migration claims and one
unrelated claim under a unique demo entity. It checks Python 3.10 on November 24
and Python 3.12 on November 25, along with the cited source. Use `-Mode keyword`
to run the same workflow without loading the model.

## Extract and approve claims

In [Swagger](http://127.0.0.1:8000/docs), submit `POST /api/v1/memories/extract`:

```json
{
  "text": "On 2026-11-25, Server A upgraded from Python 3.10 to Python 3.12 in production.",
  "source": {"source_id": "release-1125", "name": "Deployment note", "kind": "log"}
}
```

The preview returns two drafts with verbatim support from the note. Review each
draft and send the approved `claim` object to `POST /api/v1/memories`. The normal
conflict preview and resolution endpoints remain available during review.
The local parser supports English Python version statements and explicit dated
migrations in the form shown above. Unsupported text returns an empty draft list.

To extract from broader prose, set `GROQ_API_KEY` in `.env`, recreate the backend,
and request `"mode": "groq"`. Groq receives the note text. MemoryMesh attaches
source metadata locally, validates the response, and checks each quote against
the note. Review the draft for meaning before saving. `GROQ_MODEL` defaults to
`openai/gpt-oss-20b`. [Groq structured output docs](https://console.groq.com/docs/structured-outputs)

## Ask and inspect the evidence

Send `POST /api/v1/memories/ask`:

```json
{
  "question": "What Python runtime version was Server A running on 2026-11-24?",
  "context": "production"
}
```

Use optional `entity`, `predicate`, and `context` for exact filters. Supply
`as_of` for an exact timezone-aware instant. Otherwise a single ISO calendar
date in the question means midnight UTC, and a question without an ISO date
uses the current time. For relative dates and date ranges, pass `as_of` explicitly.

The service ranks up to 100 eligible claims by semantic similarity and reports
if the candidate pool was truncated. Keyword mode is available for offline use.
The response lists ranked matches and returns source evidence for the best
matching entity and predicate. It reviews that topic independently of the match
limit and reports disagreements within the same context as `disputed`. An ambiguous
context or more than 25 supporting claims yields `needs_review`. If none of the
ranked claims meets the relevance threshold, it returns `insufficient_evidence`.
The answer is assembled from stored values. Semantic ranking is approximate.
[FastEmbed model documentation](https://qdrant.github.io/fastembed/examples/Supported_Models/)
