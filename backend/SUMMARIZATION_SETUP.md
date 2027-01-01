# Document summaries

The summary workflow reads every clause for the selected document from PostgreSQL, ordered by PDF page and the clause order recorded during ingestion. It does not query ChromaDB.

Use the [full Docker setup](docker/README.md). A Celery worker generates a direct cited overview for short documents without cached clause summaries. Larger documents use batched clause summaries followed by reduction into cited paragraphs. Intermediate results are stored in `clause_summaries`; final results are stored in `document_summaries`. Saved summaries can be reused while their prompt version remains current.

Before saving, the application replaces generated wording with complete original clauses for the selected citation IDs. It rebuilds page links from PostgreSQL and rejects unknown IDs. The displayed summary is therefore an extractive overview (selected original clauses), not a free-form paraphrase. It cannot introduce new wording beyond the extracted source, but may be longer than a rewritten summary. OCR errors and imperfect clause selection remain possible.

Supported generation failures use locally selected source clauses through the same validation. Results include `mode: extractive`. The updated summary version prevents older generated summaries from being reused.

Completed summaries are cached in Redis for 24 hours by default. Starting a summary clears only its summary cache and preserves conversation history and cached Q&A.

## Settings

The code defaults to `GROQ_RPM_LIMIT=4` and `SUMMARY_BATCH_CHARS=24000`. Override them in the project `.env`:

```env
GROQ_RPM_LIMIT=4
SUMMARY_BATCH_CHARS=24000
```

The application combines a per-process limiter with a Redis-backed Groq request limiter shared by processes using that Redis instance. Separate installations do not share this coordination. Groq can impose additional account/model limits. Restart/rebuild the relevant services after configuration changes; for Docker, rerun `python backend/docker/start.py` from the project root.

## API

- `POST /documents/{document_id}/summary` starts the background job or returns its saved state.
- `GET /documents/{document_id}/summary` returns `NotStarted`, `Processing`, `Ready`, or `Error`, plus cited points when ready.

The frontend uses the authenticated session cookie for these routes.
