<<<<<<< HEAD
# AI_Legal_Assistant
Build a document-focused legal AI assistant that uses RAG and agentic workflows to identify relevant  clauses, summarize contractual information, compare documents, flag potential issues, and provide  traceable answers grounded in the source documents.
=======
<<<<<<< HEAD
# Legal PDF RAG web app

The code is separated into `frontend/`, `backend/main.py`, and `backend/rag_pipeline.py`. The frontend talks to FastAPI. The backend saves PDFs and full clauses in PostgreSQL, indexes embedded chunks in ChromaDB, and asks Groq questions with page citations.

## 1. Create and connect PostgreSQL

Create a PostgreSQL database named `legal_ai` (or use another database name). Set `DATABASE_URL` to its SQLAlchemy URL. On first start, FastAPI creates the `documents` and `clauses` tables.

Create a private `.env` file in the project root (`Legal_AI/.env`) by copying `.env.example`:

```powershell
Copy-Item .env.example .env
```

Then edit `.env` and set your PostgreSQL password and your own Groq API key. Do not commit `.env`.
The checked-in `.env.example` contains placeholders only.

```env
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/legal_ai
GROQ_API_KEY=YOUR_GROQ_API_KEY
CHROMA_PATH=./chroma
LLM_MODEL=openai/gpt-oss-120b
TOP_K=6
```

Replace the example database user, password, and Groq key with your own values. Keep `.env` private.

## 2. Install and run

From the project root (`Legal_AI`), create/activate a Python environment, then run:

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

The backend reads `.env` from the project root even if the server is started from another working directory. If a required setting is missing, startup reports its name and the `.env` file to configure.

Open `http://127.0.0.1:8000`. FastAPI serves the frontend from `frontend/`, so browser requests use the same origin and do not need a separate CORS setup.

## 3. How the pieces connect

1. The browser sends the selected PDF as `multipart/form-data` to `POST /documents`.
2. FastAPI saves its bytes and metadata in PostgreSQL with `Processing` status, then starts ingestion in a background task.
3. The page checks `GET /documents/{document_id}` until status is `Ready`. Ingestion extracts text page by page, splits and labels clauses, saves full clauses in PostgreSQL, then stores chunk text, embeddings, page numbers, and ownership metadata in ChromaDB.
4. The browser sends `{ "document_id": "...", "question": "..." }` to `POST /questions`. FastAPI searches ChromaDB for six chunks scoped to that user and document, sends the question and chunks to Groq in one call, and validates returned citation IDs against retrieved chunk IDs.
5. The browser displays the answer and snippets. A citation requests `GET /documents/{document_id}/file` and opens the PDF at its cited page.

## Login identity

For this sample, the frontend sends `X-User-ID` and starts with `demo-user`. That value is only an example identity, not login or authentication. In your app, replace the `current_user_id` dependency in `backend/main.py` with the user ID from your authenticated session, and have the frontend send that session's cookie/token. Keep the same identity on upload, status, question, and PDF requests so document filtering works.

## Separate files

- `frontend/index.html`, `frontend/styles.css`, `frontend/app.js` — browser interface.
- `backend/main.py` — FastAPI routes and frontend serving.
- `backend/rag_pipeline.py` — PostgreSQL models, PDF ingestion, ChromaDB retrieval, Groq call, and citation validation.
- `app.py` — optional short entry point if you prefer running `uvicorn app:app --reload`.

## Pipeline endpoints

- `POST /documents` — upload one PDF; responds with the document ID and `Processing` status.
- `GET /documents/{document_id}` — read the current processing status.
- `POST /questions` — ask about a ready document and receive claims plus source snippets/page links.
- `GET /documents/{document_id}/file` — read the original PDF inline.

ChromaDB is persisted locally at `CHROMA_PATH`. Clause splitting uses numbered headings and paragraph boundaries; clause labels include payment, termination, liability, and other. Long clauses are divided into overlapping chunks.
=======
# AI_Legal_Assistant
Build a document-focused legal AI assistant that uses RAG and agentic workflows to identify relevant  clauses, summarize contractual information, compare documents, flag potential issues, and provide  traceable answers grounded in the source documents.
>>>>>>> e34a012be22b257a39ad3c43ad7412a74128d0fd
>>>>>>> d0c3f57 (Initial clean commit)
