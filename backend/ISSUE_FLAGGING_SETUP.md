# Risk assessment

Use the [full Docker setup](docker/README.md). Analysis is scoped to a chosen `client` or `vendor` perspective. A Celery job reads PostgreSQL clauses in page/clause order, requests structured reviews in batches with smaller-batch fallback, and applies the Python rules below. It does not run a Chroma similarity query. Checkpoints track progress and support reuse of completed work on retry.

## Rules and checklist

- Unlimited liability is High when the selected party is identified as bearing that exposure.
- Auto-renewal with notice of seven days or less is Medium when it applies to the selected party.
- Interest above 18% annually is Medium when it applies to the selected party. An explicit monthly rate is multiplied by 12 for the simple annualized threshold, not compound interest. The quote must support both the rate and period.
- The missing-clause checklist checks confidentiality (Medium), data protection (Medium), and dispute resolution (Low) using simple keyword matching across extracted clause text.
- LLM issue candidates require a quoted string that appears in the clause after whitespace normalization. Extracted values used by rules also carry source quotes; a rule is stored only when its supporting quote is found in the clause.
- Duplicate titles in the same category are merged; the highest severity is kept and references are combined. Flags are ranked High, Medium, Low.

The rate and checklist thresholds are simple example rules in Python and can be adjusted in `backend/rag_pipeline.py` to match your review policy. A party's home jurisdiction is not collected, so the app does not label governing law as foreign.

## Storage and API

**Known limitation:** model responses sometimes omit value quotes, causing an interest flag to be missed even when the numeric rate is extracted. Ready means processing finished, not that the review is complete or legally correct. Verify findings against the source.

PostgreSQL tables are created on app startup:

- `issue_analyses`: status, perspective, and extracted per-clause JSON values.
- `issue_flags`: saved severity, reason, quoted evidence, and clause/page references.

Routes:

- `POST /documents/{document_id}/issues` with `{"perspective":"client"}` or `{"perspective":"vendor"}` starts the background analysis or returns the saved result.
- `GET /documents/{document_id}/issues?perspective=client` returns status, extracted values, and ranked flags.

The frontend shows the selected perspective, ranked flags, evidence quote, and a link to each cited PDF page. Missing-clause flags have no page link because no matching clause was detected.
