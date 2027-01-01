"""FastAPI routes that connect the frontend to the RAG pipeline."""

from contextlib import asynccontextmanager
import os
import logging
from pathlib import Path
from typing import Annotated
from typing import Literal
from urllib.parse import urlsplit
import uuid

from fastapi import APIRouter, BackgroundTasks, Body, Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from . import auth, cache_service, rag_pipeline, redis_client, tasks as celery_tasks
from . import gmail_agent, gmail_auth, gmail_mcp_client, gmail_security, gmail_service

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        gmail_auth.protect_access_logs()
        gmail_security.protect_diagnostic_logs()
        # Q&A embeds queries in the API process; Celery workers load their own model for ingestion.
        rag_pipeline.initialize(load_embedding_model=True)
        gmail_auth.GmailConnection.__table__.create(rag_pipeline.engine, checkfirst=True)
        gmail_auth.GmailOAuthState.__table__.create(rag_pipeline.engine, checkfirst=True)
        gmail_service.GmailDelivery.__table__.create(rag_pipeline.engine, checkfirst=True)
        with rag_pipeline.engine.begin() as connection:
            columns = inspect(connection).get_columns("gmail_deliveries")
            if any(column["name"] == "document_id" and not column["nullable"] for column in columns):
                connection.execute(text("ALTER TABLE gmail_deliveries ALTER COLUMN document_id DROP NOT NULL"))
        yield
    finally:
        await redis_client.close_redis_client()


app = FastAPI(title="Legal PDF RAG pipeline", lifespan=lifespan)
app.add_middleware(gmail_security.PrivateGmailMiddleware)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").strip().lower() != "false"


def current_user_id(request: Request) -> str:
    """Resolve the user only from a valid, unexpired session cookie."""
    identifier = auth.get_session_identifier(request.cookies.get(auth.SESSION_COOKIE_NAME))
    if not identifier:
        raise HTTPException(401, "Login required")
    return identifier


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=auth.SESSION_COOKIE_NAME,
        value=token,
        max_age=auth.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=auth.SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
    )


def require_page_session(request: Request) -> bool:
    return auth.get_session_identifier(request.cookies.get(auth.SESSION_COOKIE_NAME)) is not None


@app.get("/auth/me")
def current_user(user_id: Annotated[str, Depends(current_user_id)]):
    return {"identifier": user_id}


@app.get("/login", include_in_schema=False)
def login_page():
    return FileResponse(FRONTEND_DIR / "login.html")


@app.get("/signup", include_in_schema=False)
def signup_page():
    return FileResponse(FRONTEND_DIR / "signup.html")


@app.post("/auth/signup", status_code=201)
def signup(payload: Annotated[dict, Body()]):
    raw_identifier = payload.get("identifier")
    password = payload.get("password")
    if not isinstance(raw_identifier, str):
        raise HTTPException(422, "Enter a username or email address.")
    if not isinstance(password, str) or len(password) < 8:
        raise HTTPException(422, "Password must be at least 8 characters.")
    try:
        identifier = auth.normalize_identifier(raw_identifier)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    with rag_pipeline.SessionLocal() as db:
        user_exists = db.scalar(select(auth.User.identifier).where(auth.User.identifier == identifier))
        owns_documents = db.scalar(select(rag_pipeline.Document.id).where(
            rag_pipeline.Document.user_id == identifier
        ).limit(1))
        if user_exists or owns_documents:
            raise HTTPException(409, "Username or email not available")
        db.add(auth.User(identifier=identifier, password_hash=auth.hash_password(password)))
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, "Username or email not available") from exc

    token, _ = auth.create_session(identifier)
    response = JSONResponse(status_code=201, content={"message": "Account created"})
    set_session_cookie(response, token)
    return response


@app.post("/auth/login")
def login(payload: Annotated[dict, Body()]):
    raw_identifier = payload.get("identifier")
    password = payload.get("password")
    identifier = None
    if isinstance(raw_identifier, str):
        try:
            identifier = auth.normalize_identifier(raw_identifier)
        except ValueError:
            pass
    user = None
    if identifier and isinstance(password, str):
        with rag_pipeline.SessionLocal() as db:
            user = db.get(auth.User, identifier)
    if not user or not isinstance(password, str) or not auth.verify_password(user.password_hash, password):
        raise HTTPException(401, "Invalid username/email or password")

    token, _ = auth.create_session(user.identifier)
    response = JSONResponse(content={"message": "Logged in"})
    set_session_cookie(response, token)
    return response


@app.post("/auth/logout")
def logout(request: Request):
    auth.delete_session(request.cookies.get(auth.SESSION_COOKIE_NAME))
    response = JSONResponse(content={"message": "Logged out"})
    clear_session_cookie(response)
    return response


@app.get("/")
def home(request: Request):
    if not require_page_session(request):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/dashboard", include_in_schema=False)
@app.get("/my-documents", include_in_schema=False)
@app.get("/document-analysis", include_in_schema=False)
@app.get("/find-clause", include_in_schema=False)
@app.get("/legal-assistant", include_in_schema=False)
@app.get("/risk-assessment", include_in_schema=False)
@app.get("/document-comparison", include_in_schema=False)
def frontend_page(request: Request):
    """Serve protected feature pages only to a signed-in user."""
    if not require_page_session(request):
        return RedirectResponse("/login", status_code=303)
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """Serve a small brand mark for browsers that request /favicon.ico."""
    icon = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="14" fill="#173c35"/>'
        '<path d="M23 14h11v27c0 11-6 17-17 17-7 0-12-3-16-8l7-7c2 3 5 5 9 5 4 0 6-2 6-7V14z" fill="#fff"/>'
        '</svg>'
    )
    return Response(content=icon, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/documents", status_code=202)
async def upload_pdf(
    file: Annotated[UploadFile, File()],
    user_id: Annotated[str, Depends(current_user_id)],
    allow_duplicate: bool = False,
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Upload a PDF file")
    content = await file.read()
    try:
        await run_in_threadpool(rag_pipeline.read_validated_pdf, content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    fingerprint = await run_in_threadpool(rag_pipeline.fingerprint_pdf, content)
    if not allow_duplicate:
        existing = await run_in_threadpool(rag_pipeline.find_existing_pdf, user_id, fingerprint)
        if existing:
            return JSONResponse(status_code=409, content={
                "detail": "This PDF is already in your documents.",
                "existing_document": existing,
            })

    document_id = await run_in_threadpool(rag_pipeline.save_uploaded_pdf, file.filename, user_id, content)
    try:
        task_id = await run_in_threadpool(celery_tasks.enqueue_task,
            celery_tasks.process_document_task,
            [str(document_id), user_id],
            user_id=user_id,
            document_id=str(document_id),
            task_type="pdf_ingestion",
        )
    except celery_tasks.TaskQueueUnavailable as exc:
        await run_in_threadpool(
            celery_tasks.mark_document_error,
            str(document_id), user_id,
            "Background processing could not be queued. Check Redis and the Celery worker.",
        )
        raise HTTPException(503, "Background processing is unavailable; the saved document is marked Error.") from exc
    return {"document_id": str(document_id), "status": "Processing", "task_id": task_id}


@app.post("/documents/{document_id}/retry", status_code=202)
async def retry_document_processing(
    document_id: uuid.UUID,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state = await run_in_threadpool(rag_pipeline.retry_document_ingestion, document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotRetryable as exc:
        raise HTTPException(409, "Only failed documents can be retried") from exc
    await cache_service.invalidate_document_cache(user_id, str(document_id))
    try:
        task_id = await run_in_threadpool(celery_tasks.enqueue_task,
            celery_tasks.process_document_task, [str(document_id), user_id],
            user_id=user_id, document_id=str(document_id), task_type="pdf_ingestion_retry",
        )
    except celery_tasks.TaskQueueUnavailable as exc:
        await run_in_threadpool(celery_tasks.mark_document_error, str(document_id), user_id,
                                "Retry could not be queued. Check Redis and the Celery worker.")
        raise HTTPException(503, "Retry could not be queued; the document is marked Error.") from exc
    return {**state, "task_id": task_id}


@app.post("/documents/{document_id}/rebuild-index", status_code=202)
async def rebuild_document_search_index(
    document_id: uuid.UUID,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        await run_in_threadpool(rag_pipeline.prepare_document_index_rebuild, document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Only Ready documents can rebuild their search index") from exc
    await cache_service.invalidate_document_cache(user_id, str(document_id))
    try:
        task_id = await run_in_threadpool(celery_tasks.enqueue_task,
            celery_tasks.rebuild_document_index_task, [str(document_id), user_id],
            user_id=user_id, document_id=str(document_id), task_type="index_rebuild",
        )
    except celery_tasks.TaskQueueUnavailable as exc:
        await run_in_threadpool(celery_tasks.mark_document_error, str(document_id), user_id,
                                "Index rebuild could not be queued. Check Redis and the Celery worker.")
        raise HTTPException(503, "Index rebuild could not be queued; the document is marked Error.") from exc
    return {"document_id": str(document_id), "status": "Processing", "processing_error": None, "task_id": task_id}


@app.delete("/documents/{document_id}", status_code=204)
async def remove_document(
    document_id: uuid.UUID,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        await run_in_threadpool(rag_pipeline.delete_document, document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    await cache_service.invalidate_document_cache(user_id, str(document_id))
    return Response(status_code=204)


@app.get("/documents/{document_id}")
def document_status(document_id: uuid.UUID, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        return rag_pipeline.get_document_status(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc


@app.get("/documents")
def list_documents(user_id: Annotated[str, Depends(current_user_id)]):
    return rag_pipeline.list_documents(user_id)


class Question(BaseModel):
    question: str = Field(min_length=1)
    document_id: uuid.UUID

    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value):
        return value.strip() if isinstance(value, str) else value


@app.api_route("/documents/{document_id}/chat", methods=["GET", "DELETE"])
async def document_chat(document_id: uuid.UUID, request: Request, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        await run_in_threadpool(rag_pipeline.get_document_status, document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    key = cache_service.chat_key(user_id, document_id)
    if request.method == "DELETE":
        if not await cache_service.reset_chat(key):
            raise HTTPException(503, "Could not clear chat. Try again.")
        return Response(status_code=204)
    chat = await cache_service.read_chat(key)
    if chat is None:
        raise HTTPException(503, "Chat memory is unavailable.")
    return JSONResponse({"turns": chat["turns"]}, headers={"Cache-Control": "no-store"})


@app.post("/questions")
async def ask_question(payload: Question, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        fingerprint = await run_in_threadpool(
            rag_pipeline.get_document_cache_version, payload.document_id, user_id
        )
        memory_key = cache_service.chat_key(user_id, payload.document_id)
        chat = await cache_service.read_chat(memory_key)
        history = [
            {"question": turn["question"], "answer": turn["answer"]}
            for turn in chat["turns"]
        ] if chat else []
        key = cache_service.rag_cache_key(
            user_id,
            str(payload.document_id),
            payload.question,
            model=rag_pipeline.LLM_MODEL,
            top_k=rag_pipeline.TOP_K,
            embedding_model=rag_pipeline.EMBEDDING_MODEL,
            source_fingerprint=fingerprint,
            history=history,
        )
        # Validate ownership and readiness even on a cache hit; Redis is only an accelerator.
        document_state = await run_in_threadpool(
            rag_pipeline.get_document_status, payload.document_id, user_id
        )
        if document_state["status"] != "Ready":
            raise rag_pipeline.DocumentNotReady
        answer = await cache_service.get_json(key)
        if answer is None:
            answer = await run_in_threadpool(
                rag_pipeline.answer_question, payload.document_id, user_id, payload.question, history
            )
            await cache_service.set_json(key, answer, cache_service.RAG_CACHE_TTL_SECONDS)
        saved = chat is not None and await cache_service.append_turn(memory_key, chat, payload.question, answer)
        return {**answer, "memory_saved": saved}
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Document is not Ready") from exc
    except rag_pipeline.GroqRateLimitError as exc:
        raise HTTPException(429, str(exc), headers={"Retry-After": "60"}) from exc
    except rag_pipeline.GroqTemporaryError as exc:
        raise HTTPException(503, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Document question failed (%s)", type(exc).__name__)
        raise HTTPException(500, "Could not answer this question. Please try again or check the API logs.") from exc


@app.post("/documents/{document_id}/summary", status_code=202)
async def start_summary(
    document_id: uuid.UUID,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state, should_start = await run_in_threadpool(rag_pipeline.start_document_summary, document_id, user_id)
        if should_start:
            await cache_service.invalidate_document_cache(user_id, str(document_id), kinds=("summary",))
            try:
                task_id = await run_in_threadpool(celery_tasks.enqueue_task,
                    celery_tasks.summarize_document_task, [str(document_id), user_id],
                    user_id=user_id, document_id=str(document_id), task_type="document_summary",
                )
            except celery_tasks.TaskQueueUnavailable as exc:
                await run_in_threadpool(
                    celery_tasks.mark_summary_error, str(document_id), user_id,
                    "Summary job could not be queued. Check Redis and the Celery worker.",
                )
                raise HTTPException(503, "Summary could not be queued; its status is Error.") from exc
            return {**state, "task_id": task_id}
        return state
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Document is not Ready") from exc


@app.get("/documents/{document_id}/summary")
async def document_summary(document_id: uuid.UUID, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        version = await run_in_threadpool(rag_pipeline.get_document_cache_version, document_id, user_id)
        key = cache_service.summary_cache_key(
            user_id, str(document_id), version, model=rag_pipeline.LLM_MODEL
        )
        cached = await cache_service.get_json(key)
        if cached is not None and cached.get("status") == "Ready":
            return cached
        state = await run_in_threadpool(rag_pipeline.get_document_summary, document_id, user_id)
        if state.get("status") == "Ready":
            await cache_service.set_json(key, state, cache_service.SUMMARY_CACHE_TTL_SECONDS)
        return state
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc


class IssueAnalysisRequest(BaseModel):
    perspective: str


@app.post("/documents/{document_id}/issues", status_code=202)
async def start_issue_analysis(
    document_id: uuid.UUID,
    payload: IssueAnalysisRequest,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state, should_start = await run_in_threadpool(
            rag_pipeline.start_issue_analysis, document_id, user_id, payload.perspective
        )
        if should_start:
            try:
                task_id = await run_in_threadpool(celery_tasks.enqueue_task,
                    celery_tasks.review_document_issues_task,
                    [str(document_id), user_id, payload.perspective.casefold()],
                    user_id=user_id, document_id=str(document_id), task_type="risk_review",
                )
            except celery_tasks.TaskQueueUnavailable as exc:
                await run_in_threadpool(
                    celery_tasks.mark_issue_error, str(document_id), user_id,
                    payload.perspective.casefold(),
                    "Risk review could not be queued. Check Redis and the Celery worker.",
                )
                raise HTTPException(503, "Risk review could not be queued; its status is Error.") from exc
            return {**state, "task_id": task_id}
        return state
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Document is not Ready") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/documents/{document_id}/issues")
def issue_analysis_status(
    document_id: uuid.UUID,
    perspective: str,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        return rag_pipeline.get_issue_analysis(document_id, user_id, perspective)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class DocumentComparisonRequest(BaseModel):
    document_a_id: uuid.UUID
    document_b_id: uuid.UUID


@app.post("/comparisons", status_code=202)
async def start_comparison(
    payload: DocumentComparisonRequest,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state, should_start = await run_in_threadpool(
            rag_pipeline.start_document_comparison,
            payload.document_a_id, payload.document_b_id, user_id,
        )
        if should_start:
            comparison_id = state["comparison_id"]
            try:
                task_id = await run_in_threadpool(celery_tasks.enqueue_task,
                    celery_tasks.compare_documents_task, [comparison_id, user_id],
                    user_id=user_id, document_id=None, task_type="document_comparison",
                )
            except celery_tasks.TaskQueueUnavailable as exc:
                await run_in_threadpool(
                    celery_tasks.mark_comparison_error, comparison_id, user_id,
                    "Comparison could not be queued. Check Redis and the Celery worker.",
                )
                raise HTTPException(503, "Comparison could not be queued; its status is Error.") from exc
            return {**state, "task_id": task_id}
        return state
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Both documents must belong to this user") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Both documents must be Ready before comparison") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/comparisons/{comparison_id}")
def comparison_status(
    comparison_id: uuid.UUID,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        return rag_pipeline.get_document_comparison(comparison_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Comparison not found") from exc


@app.get("/tasks/{task_id}")
async def task_status(task_id: str, user_id: Annotated[str, Depends(current_user_id)]):
    state = await run_in_threadpool(celery_tasks.task_status_response, task_id, user_id)
    if state is None:
        raise HTTPException(404, "Task not found")
    return state


@app.get("/documents/{document_id}/file")
def original_pdf(document_id: uuid.UUID, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        filename, pdf_bytes = rag_pipeline.get_original_pdf(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@app.get("/documents/{document_id}/pages/{page_number}")
def original_pdf_page(
    document_id: uuid.UUID,
    page_number: int,
    user_id: Annotated[str, Depends(current_user_id)],
):
    """Return only the cited source page, rather than the complete PDF."""
    try:
        _, pdf_bytes = rag_pipeline.get_original_pdf(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc

    from io import BytesIO
    from PyPDF2 import PdfReader, PdfWriter

    reader = PdfReader(BytesIO(pdf_bytes))
    if page_number < 1 or page_number > len(reader.pages):
        raise HTTPException(404, "Page not found")
    writer = PdfWriter()
    writer.add_page(reader.pages[page_number - 1])
    output = BytesIO()
    writer.write(output)
    return Response(
        content=output.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="source-page.pdf"'},
    )


def require_gmail_origin(request: Request) -> None:
    try:
        _, _, redirect, _ = gmail_auth.settings()
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, "Gmail OAuth is not configured.") from exc
    url = urlsplit(redirect)
    if request.headers.get("origin") != f"{url.scheme}://{url.netloc}":
        raise HTTPException(403, "Invalid request origin.")


@app.get("/gmail/connect")
def gmail_connect(request: Request, user_id: Annotated[str, Depends(current_user_id)]):
    if request.headers.get("sec-fetch-site") not in (None, "same-origin", "none"):
        raise HTTPException(403, "Invalid request origin.")
    try:
        url, state = gmail_auth.start_authorization(user_id, request.cookies.get(auth.SESSION_COOKIE_NAME, ""))
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, "Gmail OAuth is not configured.") from exc
    response = RedirectResponse(url, status_code=303)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.set_cookie(gmail_auth.STATE_COOKIE, state, max_age=600, httponly=True,
                        secure=COOKIE_SECURE, samesite="lax", path="/gmail/callback")
    return response


@app.get("/gmail/callback")
async def gmail_callback(request: Request, user_id: Annotated[str, Depends(current_user_id)],
                         code: str = "", state: str = "", error: str = ""):
    cookie = request.cookies.get(gmail_auth.STATE_COOKIE, "")
    try:
        if error or not code or not state or not cookie:
            raise ValueError("Authorization cancelled.")
        await gmail_auth.exchange_code(
            code, state, cookie, user_id, request.cookies.get(auth.SESSION_COOKIE_NAME, "")
        )
        response = RedirectResponse("/document-analysis?gmail=connected", status_code=303)
    except Exception:
        response = RedirectResponse("/document-analysis?gmail=error", status_code=303)
    response.delete_cookie(gmail_auth.STATE_COOKIE, path="/gmail/callback")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/gmail/status")
def gmail_status(user_id: Annotated[str, Depends(current_user_id)]):
    return {"connected": gmail_auth.connected(user_id)}


@app.get("/gmail/tools")
async def gmail_tools(user_id: Annotated[str, Depends(current_user_id)]):
    try:
        tools = await gmail_mcp_client.discover_tools(user_id)
    except gmail_mcp_client.GmailMcpAuthError as exc:
        raise HTTPException(409, str(exc)) from exc
    except gmail_mcp_client.GmailMcpError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"tools": tools, "send_message_available": "send_message" in tools}


@app.post("/gmail/disconnect")
def gmail_disconnect(request: Request, user_id: Annotated[str, Depends(current_user_id)]):
    require_gmail_origin(request)
    gmail_auth.disconnect(user_id)
    return {"connected": False}


class EmailReportRequest(BaseModel):
    delivery_id: uuid.UUID
    recipient: str = Field(min_length=1, max_length=254)
    subject: str = Field(min_length=1, max_length=200, pattern=r"^[^\r\n]+$")
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: Literal[True]


class EmailApprovalRequest(BaseModel):
    allow: StrictBool


@app.get("/gmail/reports/{document_id}/preview")
def gmail_report_preview(document_id: uuid.UUID, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        return gmail_service.report_preview(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found.") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/gmail/reports/{document_id}/send", status_code=202)
def gmail_send(document_id: uuid.UUID, payload: EmailReportRequest, request: Request,
               background: BackgroundTasks, user_id: Annotated[str, Depends(current_user_id)]):
    require_gmail_origin(request)
    if not gmail_auth.connected(user_id):
        raise HTTPException(409, "Connect Gmail first.")
    try:
        created = gmail_service.create_delivery(
            payload.delivery_id, document_id, user_id, str(payload.recipient),
            payload.subject, payload.fingerprint,
        )
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found.") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if created:
        background.add_task(gmail_service.run_delivery, payload.delivery_id, user_id)
    return {"delivery_id": str(payload.delivery_id)}


@app.get("/gmail/deliveries/{delivery_id}")
def gmail_delivery_status(delivery_id: uuid.UUID, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        return gmail_service.delivery_status(delivery_id, user_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/gmail/deliveries/{delivery_id}/approval", status_code=202)
def gmail_approval(delivery_id: uuid.UUID, payload: EmailApprovalRequest, request: Request,
                   background: BackgroundTasks, user_id: Annotated[str, Depends(current_user_id)]):
    require_gmail_origin(request)
    try:
        gmail_service.claim_approval(delivery_id, user_id, payload.allow)
    except (ValueError, rag_pipeline.DocumentNotFound) as exc:
        raise HTTPException(409, "Email approval is no longer available.") from exc
    if payload.allow:
        background.add_task(gmail_service.run_delivery, delivery_id, user_id, True)
    return {"delivery_id": str(delivery_id)}


class EmailSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: uuid.UUID
    recipient: str = Field(min_length=1, max_length=254)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    confirmed: StrictBool

    @field_validator("recipient")
    @classmethod
    def validate_recipient(cls, value: str) -> str:
        return gmail_agent.EmailArguments.valid_recipient([value])[0]

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        return gmail_agent.EmailArguments.valid_subject(value)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        return gmail_agent.EmailArguments.valid_body(value)

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation is required.")
        return value


class EmailRequestRoute(APIRoute):
    """Keep email endpoint errors in a consistent, non-sensitive format."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                errors = [
                    {"field": ".".join(map(str, error["loc"][1:])), "message": error["msg"]}
                    for error in exc.errors()
                ]
                return JSONResponse(status_code=422, content={
                    "success": False, "message": "Invalid email request.", "errors": errors,
                })
            except HTTPException as exc:
                return JSONResponse(status_code=exc.status_code, content={
                    "success": False, "message": str(exc.detail),
                }, headers=exc.headers)

        return handle


email_router = APIRouter(route_class=EmailRequestRoute)


@email_router.post("/api/email/send", status_code=202)
async def send_email(payload: EmailSendRequest, request: Request, background: BackgroundTasks,
                     user_id: Annotated[str, Depends(current_user_id)]):
    require_gmail_origin(request)
    if not await run_in_threadpool(gmail_auth.connected, user_id):
        raise HTTPException(409, "Connect Gmail first.")
    arguments = {"to": [payload.recipient], "subject": payload.subject, "body": payload.body}
    try:
        created = await run_in_threadpool(
            gmail_service.create_email_delivery, payload.request_id, user_id, arguments
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

    if created:
        background.add_task(gmail_service.run_delivery, payload.request_id, user_id)
        return JSONResponse(status_code=202, content={
            "success": True, "message": "Email request accepted.",
            "request_id": str(payload.request_id), "status": "Pending",
            "status_url": f"/gmail/deliveries/{payload.request_id}",
        })
    delivery = await run_in_threadpool(gmail_service.delivery_status, payload.request_id, user_id)
    return JSONResponse(content={
        "success": delivery["status"] not in ("Failed", "Unknown", "Cancelled"),
        "message": "Existing email request returned.",
        "request_id": str(payload.request_id),
        "status_url": f"/gmail/deliveries/{payload.request_id}", **delivery,
    })


app.include_router(email_router)


class ClauseLookupRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    include_briefs: bool = True

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a clause type or topic.")
        return value.strip()


@app.post("/documents/{document_id}/clauses/find")
async def find_clauses(document_id: uuid.UUID, payload: ClauseLookupRequest,
                       user_id: Annotated[str, Depends(current_user_id)]):
    try:
        return await run_in_threadpool(
            rag_pipeline.find_document_clauses, document_id, user_id, payload.query, payload.include_briefs
        )
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Select a ready document first.") from exc
    except rag_pipeline.GroqRateLimitError as exc:
        raise HTTPException(429, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Clause lookup could not complete. Please try again.") from exc
