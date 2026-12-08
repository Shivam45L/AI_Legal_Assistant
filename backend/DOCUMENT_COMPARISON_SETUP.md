# Step 7: document comparison

Choose two Ready documents belonging to the same user. The comparison job loads clauses from PostgreSQL and groups them by the existing `clause_type`; clauses of the same type are paired in stored page/clause order. Extra clauses in a type group are reported as removed from Document A or added in Document B. Each matched pair is sent to Groq for a changed/unchanged result, a short explanation, and which side it favors when the text supports that conclusion.

Results, statuses, and references are stored in the `document_comparisons` PostgreSQL table. Each result carries the source clause text, clause id, page number, and a link to that source PDF. The comparison flow does not use Chroma similarity search.

## API

- `GET /documents` lists this user's documents and processing statuses for the two selectors.
- `POST /comparisons` with `{"document_a_id":"...","document_b_id":"..."}` starts a background comparison or returns its saved result.
- `GET /comparisons/{comparison_id}` returns `Processing`, `Ready`, or `Error` and comparison entries.

Document A is the earlier/baseline side and Document B is the later/current side. Same-type clauses are paired in their order of appearance; clause type is the existing ingestion classifier's label.
