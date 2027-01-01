# Run the whole application with Docker

For the feature overview, architecture and project status, see the [project README](../../README.md). This guide is for the full stack; the root `compose.yaml` is the older Redis/Celery-only setup.

From `C:\Users\shiva\Legal_AI`, with Docker Desktop running:

```powershell
python backend/docker/start.py
```

Open **http://127.0.0.1:8080**. Sign up for an account in this Docker installation.
The first build installs Python packages, and first startup downloads the embedding model.
Later starts reuse the image and model cache.

Your existing root `.env` supplies `GROQ_API_KEY` and optional Gmail settings at runtime.
On a fresh checkout, create `Legal_AI/.env` with at least:

```dotenv
GROQ_API_KEY=your_groq_api_key
```

The startup script creates an ignored `backend/docker/.env` containing a random database
password and `APP_PORT=8080`. Keep that file: PostgreSQL keeps its original password once
its volume has been initialized. Do not commit either `.env` file.

## What runs

- `api`: FastAPI plus the existing HTML/CSS/JavaScript frontend.
- `celery-worker`: PDF processing, summaries, risk reviews and comparisons.
- `postgres`: users, sessions, PDFs, clauses and saved analyses.
- `redis`: task queues, cached answers and conversation memory.
- `chroma`: a shared vector database accessed over HTTP by API and worker.

Groq and Gmail remain external services and require their existing credentials.
For Gmail, register `http://127.0.0.1:8080/gmail/callback` in your Google OAuth client
(use your chosen APP_PORT if changed). The Docker environment sets this callback URL.

The stack has a separate Compose project name and named volumes. It starts with an
empty PostgreSQL database and vector index; it does **not** migrate or modify your
existing local PostgreSQL database, `chroma/` folder, or old Compose services.
Existing documents require a deliberate database migration and index rebuild, or reupload.
Only the API is published, on localhost. This is a local development setup; HTTPS and
secure cookies must be configured before public deployment.

## Commands from the project root

Validate without starting containers:

```powershell
python backend/docker/start.py --validate-only
```

After code changes, rerun `start.py`; it rebuilds the application image.

Status and logs:

```powershell
docker compose --env-file .env --env-file backend/docker/.env -f backend/docker/compose.yaml ps
docker compose --env-file .env --env-file backend/docker/.env -f backend/docker/compose.yaml logs --tail 80 api celery-worker
```

Stop containers while preserving database, Redis, Chroma and model volumes:

```powershell
docker compose --env-file .env --env-file backend/docker/.env -f backend/docker/compose.yaml down
```

Do not add `-v` unless you intend to delete the Docker installation's stored data.

The API waits for healthy PostgreSQL, Redis and Chroma services. The worker waits for
the API to finish creating tables and loading its model. See Docker's
[startup order documentation](https://docs.docker.com/compose/how-tos/startup-order/) and
Chroma's [client/server documentation](https://docs.trychroma.com/docs/run-chroma/client-server).

The Docker-specific dependency file includes Gmail/MCP packages absent from the older
root requirements file. The Linux image built successfully and the five services started.
Frontend delivery, upload, processing, questions, citations, chat persistence and account
isolation passed live checks. Automated checks passed: 99 backend tests, 31 subtests and
7 frontend tests. Summaries now publish selected original clauses with validated citations;
source-based interest checks no longer depend on model-provided quotes. Ambiguous interest
terms are flagged for manual review. OCR, source selection and other model-generated risk
judgments still need human verification.
