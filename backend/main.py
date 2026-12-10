"""FastAPI routes that connect the frontend to the RAG pipeline."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
import uuid

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import rag_pipeline

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    rag_pipeline.initialize()
    yield


app = FastAPI(title="Legal PDF RAG pipeline", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def current_user_id(x_user_id: Annotated[str, Header()]) -> str:
    """Replace this demo identity handoff with your authenticated login session."""
    if not x_user_id.strip():
        raise HTTPException(401, "Login required")
    return x_user_id


@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/dashboard", include_in_schema=False)
@app.get("/my-documents", include_in_schema=False)
@app.get("/document-analysis", include_in_schema=False)
@app.get("/legal-assistant", include_in_schema=False)
@app.get("/risk-assessment", include_in_schema=False)
@app.get("/document-comparison", include_in_schema=False)
def frontend_page():
    """Serve the frontend shell for each feature-specific UI route."""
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

    document_id = rag_pipeline.save_uploaded_pdf(file.filename, user_id, content)
    background_tasks.add_task(rag_pipeline.ingest_document, document_id)
    return {"document_id": str(document_id), "status": "Processing"}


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
