# Document comparison

Use the [full Docker setup](docker/README.md). Choose two different Ready documents belonging to the same user. A Celery job loads PostgreSQL clauses and matches normalized exact text first, then uses headings and text similarity with a small clause-type preference. Ambiguous candidates remain unmatched rather than being forced into pairs.

Exact matches are unchanged without a Groq call. Changed pairs are reviewed in batches for an explanation and which side benefits when supported by the text. Remaining clauses are added, removed, or unmatched when similarity is uncertain.

Results, statuses, and references are stored in the `document_comparisons` PostgreSQL table. Each result carries the source clause text, clause id, page number, and a link to that source PDF. The comparison flow does not use Chroma similarity search.

## API

- `GET /documents` lists this user's documents and processing statuses for the two selectors.
- `POST /comparisons` with `{"document_a_id":"...","document_b_id":"..."}` starts a background comparison or returns its saved result.
- `GET /comparisons/{comparison_id}` returns `Processing`, `Ready`, or `Error` and comparison entries.

Document A is the baseline and Document B is the revised version. Completed comparisons are reused for the same ordered pair. Live sample checks identified three changed clauses, one removed clause and one added clause; this does not guarantee correct matching or interpretation for every contract. Review uncertain matches and source text.
