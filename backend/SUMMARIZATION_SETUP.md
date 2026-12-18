# Step 5: clause summarization

The summary endpoint reads every clause for the selected document from PostgreSQL, ordered by PDF page and the clause order recorded during ingestion. It does not query ChromaDB.

For clauses without a saved map summary, the background worker sends one clause per Groq request and stores each result in `clause_summaries`. It then sends the ordered map summaries to Groq for one reduce request and stores the cited points in `document_summaries`. If a summary run fails, saved clause summaries remain available for a retry. A completed summary is reused by later requests.

## Settings

The code defaults to `GROQ_RPM_LIMIT=4` and `SUMMARY_MAX_WORKERS=2`. To override them, set these values in the project `.env` file:

```env
GROQ_RPM_LIMIT=4
SUMMARY_MAX_WORKERS=2
```

`GROQ_RPM_LIMIT` is a rolling per-minute cap shared by Q&A and summary LLM calls inside one application process. `SUMMARY_MAX_WORKERS` controls the number of clause map tasks submitted concurrently. Groq limits are account/model specific and can also include token limits; choose a cap and worker count that fit the limits shown in your Groq account. With multiple FastAPI worker processes, each process has its own in-memory limiter.

## API

- `POST /documents/{document_id}/summary` starts the background job or returns its saved state.
- `GET /documents/{document_id}/summary` returns `NotStarted`, `Processing`, `Ready`, or `Error`, plus cited points when ready.

The frontend uses the authenticated session cookie for these routes.

