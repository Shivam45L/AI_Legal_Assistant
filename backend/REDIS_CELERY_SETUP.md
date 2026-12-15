# Redis and Celery on Windows with Docker Desktop

## Architecture

- PostgreSQL remains the system of record; ChromaDB remains the vector index.
- Compose runs Redis and the Celery worker. FastAPI and PostgreSQL stay on Windows.
- The host API connects to Redis at `localhost:6379`; the worker connects using Compose DNS at `redis:6379`.
- The worker gets task arguments and ownership from PostgreSQL. Redis queue messages contain only opaque task IDs.
- `Dockerfile.worker` installs Tesseract OCR. The Chroma directory and Hugging Face model cache are mounted/persisted.

## Configure

Install/start Docker Desktop for Windows and wait for its engine. From `C:\Users\shiva\Legal_AI`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Keep your existing `.env` and Groq key. Add `DATABASE_URL_DOCKER` using the same PostgreSQL database credentials, but address the Windows host as `host.docker.internal`. Keep `DATABASE_URL` for the Windows FastAPI process. Example:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/legal_ai
DATABASE_URL_DOCKER=postgresql+psycopg://postgres:YOUR_PASSWORD@host.docker.internal:5432/legal_ai
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2
REDIS_CONNECT_TIMEOUT_SECONDS=1.5
REDIS_SOCKET_TIMEOUT_SECONDS=1.5
RAG_CACHE_TTL_SECONDS=3600
SUMMARY_CACHE_TTL_SECONDS=86400
CELERY_RESULT_TTL_SECONDS=86400
```

Use your real database credentials locally. Do not commit `.env`.

## Start services

```powershell
docker compose up --build -d redis celery-worker
docker compose ps
docker compose exec redis redis-cli ping
docker compose logs -f celery-worker
```

The Redis command should return `PONG`. Redis is bound to `127.0.0.1` on the host. In a separate PowerShell window, start FastAPI:

```powershell
Set-Location C:\Users\shiva\Legal_AI
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload
```

Upload a PDF from the app. The worker logs should show `backend.tasks.process_document`. The upload response includes a `task_id`; while authenticated, check `GET http://127.0.0.1:8000/tasks/<task_id>` and `GET /documents/<document_id>`.

Ask the same question again for the same account and document to exercise the RAG cache. Read the completed summary again to exercise summary caching. Cache keys are hashed and scoped to user/document/configuration; Redis outages fall back to uncached work.

## Stop services

```powershell
docker compose down
```

This keeps named volumes. To remove cached Redis/model data too, explicitly run `docker compose down -v`.

## Tests

```powershell
python -m unittest discover -s backend\tests -v
```

The tests use fake Redis and mocked Celery/pipeline operations; they do not require the containers or Groq.

## Troubleshooting

- **Docker command not found/engine unavailable:** Install and start Docker Desktop; confirm `docker compose version` works.
- **Redis unreachable from FastAPI:** Check `docker compose ps`, Redis health, and `docker compose exec redis redis-cli ping`. The host app uses `localhost:6379`.
- **Worker cannot connect to PostgreSQL:** Check `DATABASE_URL_DOCKER` uses `host.docker.internal` and PostgreSQL accepts host TCP connections.
- **Task stays queued:** Check `docker compose logs -f celery-worker` and ensure the API and worker use the same Compose Redis service.
- **OCR executable not found:** The worker image installs Tesseract. Rebuild it with `docker compose up --build -d celery-worker` after Dockerfile changes.
