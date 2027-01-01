"""Manual live smoke check: synthetic data only; never collected by pytest.

Run from the project root: python -B backend/tests/live_document_flow.py
Requires the API on port 8000 and the configured PostgreSQL/Redis/Celery/Groq.
Creates temporary accounts and removes their data when the check finishes.
"""
import hashlib
import json
import os
import secrets
import sys
import time
from io import BytesIO
from pathlib import Path

import httpx
from dotenv import dotenv_values
from PyPDF2 import PdfReader, PdfWriter
from PyPDF2.generic import DecodedStreamObject, DictionaryObject, NameObject
from redis import Redis
from sqlalchemy import create_engine, text


def sample_pdf(sentences=None):
    writer = PdfWriter()
    for sentence in sentences or (
        "Payment is due within thirty days after receipt of an invoice.",
        "Either party may terminate with forty-seven days of written notice.",
    ):
        writer.add_blank_page(width=600, height=400)
        page = writer.pages[-1]
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 200 Td ({sentence}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def require(response, status):
    if response.status_code != status:
        raise AssertionError(f"{response.request.method} {response.request.url.path}: expected {status}, got {response.status_code}")
    return response


def run(reviews=False):
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parents[2]
    config = {**dotenv_values(root / ".env"), **os.environ}
    engine = create_engine(config["DATABASE_URL"], hide_parameters=True, connect_args={"connect_timeout": 5})
    redis = Redis.from_url(config.get("REDIS_URL") or "redis://127.0.0.1:6379/0", socket_timeout=5)
    clients = [httpx.Client(base_url=config.get("LIVE_BASE_URL", "http://127.0.0.1:8000"), timeout=180) for _ in range(2)]
    users = ["flowcheck_" + secrets.token_hex(6) for _ in clients]
    created = []
    documents = []
    jobs = []
    try:
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT 1")) == 1
        assert redis.ping()
        print("PostgreSQL and Redis connected", flush=True)
        for client, user in zip(clients, users):
            require(client.post("/auth/signup", json={"identifier": user, "password": secrets.token_urlsafe(24)}), 201)
            created.append(user)
            require(client.get("/auth/me"), 200)
        print("Temporary accounts authenticated", flush=True)
        owner, other = clients
        start = time.monotonic()
        if reviews:
            from live_review_flow import ORIGINAL, verify_reviews
        uploaded = require(owner.post("/documents", files={"file": ("synthetic-flow-check.pdf", sample_pdf(ORIGINAL if reviews else None), "application/pdf")}), 202).json()
        doc_id = uploaded["document_id"]
        documents.append(doc_id)
        jobs.append(uploaded["task_id"])
        print("Upload accepted", flush=True)
        deadline = time.monotonic() + 240
        previous = None
        while time.monotonic() < deadline:
            state = require(owner.get(f"/documents/{doc_id}"), 200).json()
            if state["status"] != previous:
                print("Document:", state["status"], flush=True)
                previous = state["status"]
            if state["status"] == "Error":
                raise AssertionError("Synthetic PDF processing failed: " + (state.get("processing_error") or "unknown"))
            if state["status"] == "Ready":
                break
            time.sleep(2)
        else:
            raise AssertionError("Processing did not finish within 240 seconds")
        with engine.connect() as conn:
            clauses = conn.scalar(text("SELECT count(*) FROM clauses WHERE document_id=CAST(:id AS uuid) AND user_id=:user"), {"id": doc_id, "user": users[0]})
        assert clauses >= 2
        print(f"Processing ready in {time.monotonic()-start:.1f}s; PostgreSQL clauses={clauses}", flush=True)
        # Unique account/document guarantees this answer cannot be an old cache hit.
        question_start = time.monotonic()
        answer = require(owner.post("/questions", json={"document_id": doc_id, "question": "How many days of written notice are required for termination?"}), 200).json()
        print("Groq answer:", answer.get("answer"), flush=True)
        assert any(term in answer["answer"].lower() for term in ("47", "forty-seven", "forty seven")), "Expected termination notice not found"
        assert answer["memory_saved"] is True
        citation = next(c for c in answer["citations"] if c["page_number"] == 2)
        page = require(owner.get(citation["page_url"]), 200)
        pdf = PdfReader(BytesIO(page.content))
        assert len(pdf.pages) == 1 and "forty-seven" in pdf.pages[0].extract_text()
        print(f"Question answered in {time.monotonic()-question_start:.1f}s; citation is the correct page", flush=True)
        history = require(owner.get(f"/documents/{doc_id}/chat"), 200).json()
        assert len(history["turns"]) == 1
        digest = lambda value: hashlib.sha256(value.encode()).hexdigest()
        key = f"jurisai:cache:v1:chat:{digest(users[0])}:{digest(doc_id)}:recent"
        assert len(json.loads(redis.get(key))["turns"]) == 1 and redis.ttl(key) > 0
        print("Redis contains the saved exchange with an active TTL", flush=True)
        for path in (f"/documents/{doc_id}", citation["page_url"], f"/documents/{doc_id}/chat"):
            require(other.get(path), 404)
        require(other.post("/questions", json={"document_id": doc_id, "question": "What is the notice?"}), 404)
        print("Cross-account document/question/citation access blocked", flush=True)
        if reviews:
            verify_reviews(owner, other, doc_id, documents, jobs, engine, redis, users[0])
        print("LIVE FLOW PASSED", flush=True)
    finally:
        # Remove only records created by this run, after workers have completed.
        cleanup_ok = True
        # Review jobs may still run after an HTTP timeout; never delete their inputs.
        for attempt in range(15):
            with engine.connect() as conn:
                pending = sum(conn.scalar(text("SELECT count(*) FROM background_jobs WHERE user_id=:user AND status NOT IN ('SUCCESS','FAILURE')"), {"user": user}) for user in created)
            if not pending:
                break
            time.sleep(2)
        if pending:
            print("Cleanup deferred: synthetic jobs still active for", created, flush=True)
            for client in clients:
                client.close()
            redis.close()
            engine.dispose()
            raise RuntimeError("Synthetic jobs are still active; cleanup must wait for completion")
        for doc_id in documents:
            try:
                state = clients[0].get(f"/documents/{doc_id}")
                if state.status_code == 200 and state.json()["status"] == "Processing":
                    cleanup_ok = False
                    print("Cleanup deferred: synthetic document still processing", flush=True)
                    continue
                require(clients[0].delete(f"/documents/{doc_id}"), 204)
            except Exception as exc:
                cleanup_ok = False
                print("Synthetic document cleanup failed:", type(exc).__name__, flush=True)
        if cleanup_ok:
            with engine.begin() as conn:
                for user in created:
                    conn.execute(text("DELETE FROM background_jobs WHERE user_id=:user"), {"user": user})
                    conn.execute(text("DELETE FROM user_sessions WHERE identifier=:user"), {"user": user})
                    conn.execute(text("DELETE FROM users WHERE identifier=:user"), {"user": user})
            backend = Redis.from_url(config.get("CELERY_RESULT_BACKEND") or config.get("REDIS_URL") or "redis://127.0.0.1:6379/0")
            for job in jobs:
                backend.delete("celery-task-meta-" + job)
            backend.close()
            print("Temporary accounts and documents cleaned up", flush=True)
        for client in clients:
            client.close()
        redis.close()
        engine.dispose()


if __name__ == "__main__":
    run()
