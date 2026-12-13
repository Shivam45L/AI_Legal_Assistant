"""FastAPI routes that connect the frontend to the RAG pipeline."""

from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Annotated
import uuid

from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import auth, rag_pipeline

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    rag_pipeline.initialize()
    yield


app = FastAPI(title="Legal PDF RAG pipeline", lifespan=lifespan)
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
        '<path d="M22 14h9v28h17v8H22z" fill="#fff"/>'
        '</svg>'
    )
    return Response(content=icon, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/documents", status_code=202)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    user_id: Annotated[str, Depends(current_user_id)],
    allow_duplicate: bool = False,
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Upload a PDF file")
    content = await file.read()
    try:
        from io import BytesIO
        from PyPDF2 import PdfReader
        PdfReader(BytesIO(content))
    except Exception as exc:
        raise HTTPException(400, "Invalid PDF") from exc

    fingerprint = rag_pipeline.fingerprint_pdf(content)
    if not allow_duplicate:
        existing = rag_pipeline.find_existing_pdf(user_id, fingerprint)
        if existing:
            return JSONResponse(status_code=409, content={
                "detail": "This PDF is already in your documents.",
                "existing_document": existing,
            })

    document_id = rag_pipeline.save_uploaded_pdf(file.filename, user_id, content)
    background_tasks.add_task(rag_pipeline.ingest_document, document_id)
    return {"document_id": str(document_id), "status": "Processing"}


@app.post("/documents/{document_id}/retry", status_code=202)
def retry_document_processing(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state = rag_pipeline.retry_document_ingestion(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotRetryable as exc:
        raise HTTPException(409, "Only failed documents can be retried") from exc
    background_tasks.add_task(rag_pipeline.ingest_document, document_id)
    return state


@app.post("/documents/{document_id}/rebuild-index", status_code=202)
def rebuild_document_search_index(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        rag_pipeline.prepare_document_index_rebuild(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Only Ready documents can rebuild their search index") from exc
    background_tasks.add_task(rag_pipeline.rebuild_document_index, document_id, user_id)
    return {"document_id": str(document_id), "status": "Processing", "processing_error": None}


@app.delete("/documents/{document_id}", status_code=204)
def remove_document(
    document_id: uuid.UUID,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        rag_pipeline.delete_document(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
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
    question: str
    document_id: uuid.UUID


@app.post("/questions")
def ask_question(payload: Question, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        return rag_pipeline.answer_question(payload.document_id, user_id, payload.question)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Document is not Ready") from exc


@app.post("/documents/{document_id}/summary", status_code=202)
def start_summary(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state, should_start = rag_pipeline.start_document_summary(document_id, user_id)
        if should_start:
            background_tasks.add_task(rag_pipeline.run_document_summary, document_id, user_id)
        return state
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc
    except rag_pipeline.DocumentNotReady as exc:
        raise HTTPException(409, "Document is not Ready") from exc


@app.get("/documents/{document_id}/summary")
def document_summary(document_id: uuid.UUID, user_id: Annotated[str, Depends(current_user_id)]):
    try:
        return rag_pipeline.get_document_summary(document_id, user_id)
    except rag_pipeline.DocumentNotFound as exc:
        raise HTTPException(404, "Document not found") from exc


class IssueAnalysisRequest(BaseModel):
    perspective: str


@app.post("/documents/{document_id}/issues", status_code=202)
def start_issue_analysis(
    document_id: uuid.UUID,
    payload: IssueAnalysisRequest,
    background_tasks: BackgroundTasks,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state, should_start = rag_pipeline.start_issue_analysis(document_id, user_id, payload.perspective)
        if should_start:
            background_tasks.add_task(
                rag_pipeline.run_issue_analysis, document_id, user_id, payload.perspective.casefold()
            )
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
def start_comparison(
    payload: DocumentComparisonRequest,
    background_tasks: BackgroundTasks,
    user_id: Annotated[str, Depends(current_user_id)],
):
    try:
        state, should_start = rag_pipeline.start_document_comparison(
            payload.document_a_id, payload.document_b_id, user_id
        )
        if should_start:
            background_tasks.add_task(
                rag_pipeline.run_document_comparison,
                uuid.UUID(state["comparison_id"]), user_id,
            )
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
