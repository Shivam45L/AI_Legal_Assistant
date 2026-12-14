# Redis and Celery setup (Windows, no Docker)

## What runs where

- PostgreSQL remains the system of record for uploaded files, clauses, ownership, and processing states.
- ChromaDB remains the vector search index. Redis does not replace it.
- Redis database 0 stores short-lived, hashed-key response caches for RAG answers and completed summaries. Cache data is optional: if Redis is unavailable, API reads fall back to the existing PostgreSQL/RAG code.
- Celery sends long-running work to a worker through Redis. The API saves the PDF and its PostgreSQL record, enqueues a task, and returns the existing document state plus a task ID. The worker reuses the existing pipeline functions for PDF extraction, OCR, clause preparation, embeddings, Chroma ingestion, summary, risk review, and comparison.
- Queue messages contain only the opaque task ID. Task arguments and ownership are kept in PostgreSQL, and Celery results contain only a generic success marker; legal text and user identifiers are not placed in Redis keys, task arguments, results, or logs.
- `GET /tasks/{task_id}` returns status only to the authenticated owner. Progress may be absent if Redis result storage is unavailable; the document/analysis status endpoints remain authoritative.

Redis uses `REDIS_URL` by default. The example separates response cache, task broker, and task results into Redis databases 0, 1, and 2. These URLs may point to the same Redis service.

## Install Redis on Windows

Redis's Windows installation guide points Windows users to Memurai: [Redis installation guidance](https://redis.io/docs/latest/operate/oss_and_stack/install/install-redis/install-redis-on-windows/). Download the Memurai Developer Edition MSI from [Memurai downloads](https://www.memurai.com/get-memurai), then install it. Memurai installs as a Windows service and listens on port 6379 by default. The Developer Edition is intended for development/testing and requires a restart after 10 days; follow its current license and installation terms.

In an elevated PowerShell window, check/start the service:

```powershell
Get-Service Memurai
Start-Service Memurai
```

If the Memurai command-line client is on PATH, check the server with:

```powershell
memurai-cli ping
```

It should reply `PONG`. If the CLI is not on PATH, run `memurai-cli.exe` from the Memurai installation directory, commonly `C:\Program Files\Memurai`.

You can also use a remote Redis service. Set `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` to the provider's Redis URLs in your local `.env`. Do not commit that file.

## Install the Python project

Run these commands from the project root (`C:\Users\shiva\Legal_AI`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If `.env` already exists, do not overwrite it. Instead add the following settings to that file and preserve your existing database URL and Groq key:

```dotenv
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2
REDIS_CONNECT_TIMEOUT_SECONDS=1.5
REDIS_SOCKET_TIMEOUT_SECONDS=1.5
RAG_CACHE_TTL_SECONDS=3600
SUMMARY_CACHE_TTL_SECONDS=86400
CELERY_RESULT_TTL_SECONDS=86400
```

Redis server software is separate from the Python `redis` package. Installing requirements installs the client library and Celery, not a Redis server.

## Start the services

1. Start the Memurai service and confirm `memurai-cli ping` returns `PONG`.
2. In one PowerShell window, from the project root with the virtual environment active, start FastAPI:

   ```powershell
   python -m uvicorn backend.main:app --reload
   ```

3. In a second PowerShell window, activate the same virtual environment, change to the project root, and start the worker:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   Set-Location C:\Users\shiva\Legal_AI
   celery -A backend.celery_app:celery_app worker --loglevel=info --pool=solo
   ```

Celery's documentation says Windows is not an officially supported platform. The `--pool=solo` command above is a local development workaround requested for this Windows setup; it is single-process and does not make Windows an officially supported worker platform. For deployment, run the worker on a supported Linux host (without requiring Docker) or use a managed worker environment. See [Celery's introduction and platform notes](https://docs.celeryq.dev/en/v5.5.3/getting-started/introduction.html).

## Test background PDF processing

1. Sign in through the frontend and upload a PDF. The API response contains `document_id`, `status: "Processing"`, and `task_id`.
2. The Celery worker log should show the registered `backend.tasks.process_document` task.
3. Poll the task endpoint in a browser while signed in, or use the existing authenticated session in your API client:

   ```text
   GET http://127.0.0.1:8000/tasks/<task_id>
   ```

   The task status is `Queued`, `Processing`, `Success`, or `Error`; `progress` and `message` are populated when the worker reports progress. Check `GET /documents/<document_id>` for the persistent document status and processing error.
4. Once the document is `Ready`, ask a question and open its summary. Ask the same question again to exercise the RAG response cache. Read the same completed summary again to exercise the summary cache. A Redis outage should not stop those endpoints; it only removes the cache benefit.

## Tests

From the project root with dependencies installed:

```powershell
python -m unittest discover -s backend\tests -v
```

The tests use in-memory Redis fakes and mocks for Celery/pipeline work. They do not need a running Redis service, a Groq key, a real PDF, or live OCR/Chroma processing.

## Troubleshooting

- **Redis connection refused:** Check `Get-Service Memurai`, start the service, confirm port 6379, and verify the Redis URLs in `.env`.
- **API responds that background processing is unavailable:** The API cannot publish to the configured Redis broker. Start Redis and retry the document's existing Retry action.
- **Worker reports an unregistered task:** Start Celery from the project root with the command above and verify it uses the same virtual environment as FastAPI.
- **Task stays Queued:** Confirm the worker is running and connected to the same `CELERY_BROKER_URL` as the API.
- **Task shows Error:** Check the document or analysis status endpoint for its safe error text; inspect worker logs for the Python exception type. Do not log PDF content or credentials.
- **OCR executable not found:** Install Tesseract OCR separately, then set `TESSERACT_CMD` in `.env` to the full path to `tesseract.exe` and restart API and worker.
- **Celery on Windows behaves unexpectedly:** Windows is not officially supported by Celery. Keep this `solo` worker for development troubleshooting, or run the worker on a supported Linux machine.
