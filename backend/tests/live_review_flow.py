"""Manual real-service summary, risk and comparison check; uses synthetic PDFs.

Run from the project root: python -B backend/tests/live_review_flow.py
"""
import hashlib
import json
import time
from io import BytesIO

from PyPDF2 import PdfReader
from sqlalchemy import text
from live_document_flow import require, sample_pdf, run

ORIGINAL = (
    "1. Payment: Client pays invoices in 30 days. Late payments incur interest of 2% per month.",
    "2. Termination: Either party may terminate with forty-seven days of written notice.",
    "3. Liability: Vendor liability is unlimited for all claims under this agreement.",
    "4. Confidentiality: Both parties must keep non-public business information confidential.",
)
REVISED = (
    "1. Payment: Client pays invoices in 30 days. Late payments incur interest of 1% per month.",
    "2. Termination: Either party may terminate with sixty days of written notice.",
    "3. Liability: Vendor liability is limited to USD 10000 for all claims under this agreement.",
    "5. Governing law: This agreement is governed by the laws of California.",
)


def wait_ready(client, path, label, timeout=420):
    start = time.monotonic()
    previous = None
    while time.monotonic() - start < timeout:
        state = require(client.get(path), 200).json()
        if state["status"] != previous:
            print(label, state["status"], flush=True)
            previous = state["status"]
        if state["status"] == "Ready":
            print(label, f"completed in {time.monotonic()-start:.1f}s", flush=True)
            return state
        if state["status"] == "Error":
            raise AssertionError(f"{label}: {state.get('error') or state.get('processing_error')}")
        time.sleep(2)
    raise AssertionError(f"{label} did not finish within {timeout}s")


def verify_reviews(owner, other, doc_id, documents, jobs, engine, redis, user):
    opened = set()
    problems = []

    def check_ref(ref):
        url = ref["page_url"]
        if url not in opened:
            response = require(owner.get(url), 200)
            pdf = PdfReader(BytesIO(response.content))
            assert len(pdf.pages) == 1 and pdf.pages[0].extract_text()
            require(other.get(url), 404)
            opened.add(url)

    def start(path, **kwargs):
        state = require(owner.post(path, **kwargs), 202).json()
        if state.get("task_id"):
            jobs.append(state["task_id"])
        return state

    path = f"/documents/{doc_id}/summary"
    start(path)
    summary = wait_ready(owner, path, "Summary")
    if len(require(owner.get(f"/documents/{doc_id}/chat"), 200).json()["turns"]) != 1:
        problems.append("Starting the summary cleared the existing conversation")
        print("ISSUE:", problems[-1], flush=True)
    assert summary["points"], "Summary has no paragraphs"
    assert summary["mode"] == "extractive"
    with engine.connect() as conn:
        source = {str(row.id): row.full_text.strip() for row in conn.execute(
            text("SELECT id, full_text FROM clauses WHERE document_id=:doc AND user_id=:user"),
            {"doc": doc_id, "user": user})}
    for point in summary["points"]:
        assert len(point["clause_refs"]) == 1
        assert point["text"] == source[point["clause_refs"][0]["clause_id"]], "Summary added non-source wording"
    print("Summary wording matches cited PostgreSQL clauses exactly", flush=True)
    for point in summary["points"]:
        assert point["clause_refs"]
        for ref in point["clause_refs"]:
            check_ref(ref)
    assert "task_id" not in start(path), "Completed summary was unnecessarily queued again"
    assert require(owner.get(path), 200).json() == summary
    scope = hashlib.sha256(user.encode()).hexdigest()
    keys = list(redis.scan_iter(match=f"jurisai:cache:v1:summary:{scope}:*"))
    assert keys and all(redis.ttl(key) > 0 for key in keys), "Summary cache missing"
    require(other.get(path), 404)
    require(other.post(path), 404)
    print("Summary citations, saved result, Redis cache and ownership passed", flush=True)

    path = f"/documents/{doc_id}/issues"
    for perspective in ("client", "vendor"):
        start(path, json={"perspective": perspective})
        risk = wait_ready(owner, path + f"?perspective={perspective}", "Risk " + perspective)
        assert risk["progress"]["percent"] == 100
        assert len(risk["extracted_values"]) == 4
        print(perspective, "flags:", [f["title"] for f in risk["flags"]], flush=True)
        print(perspective, "payment values:", risk["extracted_values"][0]["values"], flush=True)
        if perspective == "vendor":
            if not any("unlimited" in f["title"].lower() for f in risk["flags"]):
                problems.append("Unlimited vendor liability was missed")
        if perspective == "client":
            if not any("interest" in f["title"].lower() for f in risk["flags"]):
                problems.append("Monthly interest threshold was missed")
        for flag in risk["flags"]:
            assert flag["severity"] in {"Low", "Medium", "High"}
            for ref in flag["references"]:
                check_ref(ref)
        assert "task_id" not in start(path, json={"perspective": perspective})
        require(other.get(path, params={"perspective": perspective}), 404)
        require(other.post(path, json={"perspective": perspective}), 404)
    require(owner.post(path, json={"perspective": "invalid"}), 422)
    print("Both risk perspectives, evidence links and ownership passed", flush=True)

    uploaded = start("/documents", files={"file": ("synthetic-revised.pdf", sample_pdf(REVISED), "application/pdf")})
    second = uploaded["document_id"]
    documents.append(second)
    wait_ready(owner, f"/documents/{second}", "Revised PDF")
    payload = {"document_a_id": doc_id, "document_b_id": second}
    comparison = start("/comparisons", json=payload)
    path = f"/comparisons/{comparison['comparison_id']}"
    result = wait_ready(owner, path, "Comparison")
    statuses = [r["status"] for r in result["results"]]
    print("Comparison statuses:", statuses, flush=True)
    assert statuses.count("changed") == 3 and "added" in statuses and "removed" in statuses
    for item in result["results"]:
        for key in ("document_a_clause", "document_b_clause"):
            if item.get(key):
                check_ref(item[key])
    assert "task_id" not in start("/comparisons", json=payload)
    require(other.get(path), 404)
    require(other.post("/comparisons", json=payload), 404)
    require(owner.post("/comparisons", json={"document_a_id": doc_id, "document_b_id": doc_id}), 422)
    with engine.connect() as conn:
        for table in ("document_summaries", "issue_analyses", "document_comparisons"):
            # Fixed internal table names; only the temporary user's rows are checked.
            assert conn.scalar(text(f"SELECT count(*) FROM {table} WHERE user_id=:user AND status='Ready'"), {"user": user}) > 0
    print("Summary, both risk perspectives and comparison persisted in PostgreSQL", flush=True)
    assert not problems, "; ".join(problems)
    print("LIVE REVIEWS PASSED", flush=True)


if __name__ == "__main__":
    run(reviews=True)
