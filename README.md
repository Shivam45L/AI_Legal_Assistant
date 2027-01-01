# JurisAI — AI Legal Assistant

A document-focused web application for uploading contracts, asking questions with source citations, generating summaries, reviewing potential risks, and comparing contract versions.

This is a learning and portfolio project. Core workflows have been tested with real services, but AI review accuracy needs improvement before use with real client documents.

## Features

- PDF upload, duplicate detection, processing status, retry and search-index rebuild.
- Conversational document Q&A with citations that open individual PDF pages.
- Redis memory for the last five question–answer pairs per user/document and a New Chat action.
- Document summaries with collapsible source references.
- Risk assessment from Client or Vendor perspectives with quoted evidence.
- Contract comparison, including changed, unchanged, added, removed and uncertain matches.
- Clause lookup and optional Gmail delivery with explicit send approval.
- Account login and document access scoped to the authenticated user.

## Quick start with Docker

Requirements: Docker Desktop running with Linux containers, Python 3 for the startup helper, a Groq API key, and internet access for the first build/model download.

From the project root, create a private `.env` with at least:

```dotenv
GROQ_API_KEY=your_groq_api_key
```

Keep an existing `.env`; do not replace its credentials. Start the application:

```powershell
python backend/docker/start.py
```

Open **http://127.0.0.1:8080** and sign up. FastAPI serves the frontend, so no separate frontend server is needed.

The helper generates a private `backend/docker/.env` containing a random PostgreSQL password and `APP_PORT=8080`, validates Compose, builds the image and starts the services. The first build and model download take longer than later starts.

**Docker uses a separate database and vector index.** Existing local accounts and documents are not migrated automatically or deleted. Reupload sample documents, or plan a separate migration to retain existing records.

### Useful commands

Run from the project root:

```powershell
# Validate configuration without starting containers
python backend/docker/start.py --validate-only

# Rebuild and start after code changes
python backend/docker/start.py

# Status and recent logs
docker compose --env-file .env --env-file backend/docker/.env -f backend/docker/compose.yaml ps
docker compose --env-file .env --env-file backend/docker/.env -f backend/docker/compose.yaml logs --tail 80 api celery-worker

# Stop containers while preserving stored data
docker compose --env-file .env --env-file backend/docker/.env -f backend/docker/compose.yaml down
```

Do not add `-v` to `down` unless you intend to delete the installation's volumes. Keep the generated Docker `.env`: changing its password does not update an already initialized PostgreSQL database.

The root `compose.yaml` is the older Redis/Celery-only setup. Use the helper above for the **full stack**. See the [Docker guide](backend/docker/README.md) or the [legacy Windows setup](backend/REDIS_CELERY_SETUP.md).

## Architecture and technology

| Component | Purpose |
| --- | --- |
| HTML, CSS, vanilla JavaScript | Browser interface served by FastAPI |
| FastAPI and SQLAlchemy | Authenticated endpoints and database access |
| PostgreSQL | Users, sessions, PDFs, clauses, job records and saved analyses |
| Redis | Task queues/results, answer caches, chat history and shared Groq request limiting |
| Celery | Background ingestion, summaries, risk reviews and comparison |
| ChromaDB | Chunks, embeddings and source metadata |
| Sentence Transformers | Local embedding generation |
| PDFium, PyPDF2, Tesseract | Text extraction, cited-page rendering and conditional OCR |
| Groq and LangChain | Generated answers and analysis |
| Gmail MCP | Optional approved email delivery through Google |

Docker runs `api`, `celery-worker`, `postgres`, `redis` and `chroma`. API and worker connect to the same Chroma HTTP server. PostgreSQL, Redis, Chroma and the embedding-model cache use persistent volumes. Groq and Gmail remain external services.

### Upload → processing → question → citation

1. An authenticated upload saves the PDF and fingerprint in PostgreSQL and queues a Celery job through Redis.
2. The worker extracts native text, uses OCR on pages with insufficient readable text, saves clauses, generates embeddings locally and indexes chunks in ChromaDB.
3. The document becomes Ready, or Error with a processing message. Status lookups defer loading PDF bytes.
4. A question searches the selected user's document. Recent chat provides conversational context; retrieved passages provide evidence for Groq.
5. Answers contain validated citation IDs and links to `/documents/{id}/pages/{n}`. The endpoint checks ownership and returns only the cited page.

Summaries, risk reviews and comparisons use PostgreSQL clauses rather than vector search. Their results are saved for reuse.

## Authentication, configuration and privacy

Login uses an HTTP-only session cookie backed by PostgreSQL, with an eight-hour expiry. The old `X-User-ID` demo authentication is no longer used.

Chat memory defaults to one hour after the last successfully saved exchange and retains five pairs. New Chat clears it. Starting a summary preserves chat history.

The root `.env` supplies application settings. Docker overrides service addresses, the Chroma host, OCR executable and local cookie settings. `backend/docker/.env` controls the container database password and application port. Never commit either file.

For Gmail, register `http://127.0.0.1:8080/gmail/callback` in your Google OAuth client, adjusting the port if changed. See the [Gmail setup guide](backend/GMAIL_SETUP.md).

Document text included in analysis requests is sent to Groq. Approved email content is sent to Google. Use only material you are authorized to share with these services.

## Tests and current limitations

Last recorded automated verification: **95 backend tests, 25 subtests and 7 frontend tests passed**. From the project root, with application dependencies and pytest installed (and Node.js for frontend tests):

```powershell
python -B -m pytest -q backend/tests
node --test frontend/tests/*.test.cjs
```

The complete dependency list used by Docker is [backend/docker/requirements.txt](backend/docker/requirements.txt). The older root requirements file omits some Gmail/MCP dependencies.

The manual [document-flow](backend/tests/live_document_flow.py) and [review-flow](backend/tests/live_review_flow.py) scripts use synthetic contracts, temporary accounts and real services. They require matching API/database/Redis settings and make real Groq requests; they are not automatic unit tests. Successful runs clean up their temporary records.

Live checks verified Docker startup, frontend delivery, upload, processing, questions, citations, chat persistence, ownership checks and comparison of sample contracts. **The complete AI review check has not passed:**

- Summaries can infer timing details absent from the source despite prompt constraints and targeted validation.
- Risk extraction sometimes omits source quotes required by the interest rule, causing a missed flag.
- Citations and quotes help verification; they do not prove every generated conclusion is correct.

Use sample contracts for demos. Before public/client deployment, resolve these accuracy issues, configure HTTPS and secure cookies, and verify backup and restore. The provided Compose configuration is for localhost development, not production deployment.

## Project guide

| Path | Contents |
| --- | --- |
| `frontend/` | Main interface, login/signup pages and frontend tests |
| `backend/main.py` | API routes and frontend serving |
| `backend/rag_pipeline.py` | Models, ingestion, retrieval and analysis |
| `backend/auth.py` | Password and session handling |
| `backend/tasks.py`, `backend/celery_app.py` | Background jobs and queue configuration |
| `backend/cache_service.py`, `backend/redis_client.py` | Caches and conversation memory |
| `backend/gmail_*.py` | Gmail connection, approval and delivery |
| `backend/docker/` | Full-stack Docker configuration, dependencies and startup helper |
| `backend/tests/` | Regression tests and manual live checks |

Feature guides: [summaries](backend/SUMMARIZATION_SETUP.md), [risk assessment](backend/ISSUE_FLAGGING_SETUP.md), [comparison](backend/DOCUMENT_COMPARISON_SETUP.md), [OCR](backend/OCR_SETUP.md), and [Docker](backend/docker/README.md).
