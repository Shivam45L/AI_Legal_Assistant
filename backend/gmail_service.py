"""Send an explicitly approved saved summary through Google's Gmail MCP server."""

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from . import gmail_agent, gmail_auth, rag_pipeline



class GmailDelivery(rag_pipeline.Base):
    __tablename__ = "gmail_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    identifier: Mapped[str] = mapped_column(String(254), index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(32))
    encrypted_payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def report_preview(document_id: uuid.UUID, identifier: str) -> dict:
    summary = rag_pipeline.get_document_summary(document_id, identifier)
    if summary["status"] != "Ready" or not summary["points"]:
        raise ValueError("Generate a ready summary before emailing it.")
    lines = ["JurisAI document summary", ""]
    for index, point in enumerate(summary["points"], 1):
        pages = sorted({ref["page_number"] for ref in point["clause_refs"]})
        lines.append(f"{index}. {point['text']}")
        if pages:
            lines.append("Source pages: " + ", ".join(map(str, pages)))
        lines.append("")
    body = "\n".join(lines).strip()
    return {"subject": "JurisAI document summary", "body": body,
            "fingerprint": hashlib.sha256(body.encode()).hexdigest()}


def create_delivery(delivery_id: uuid.UUID, document_id: uuid.UUID, identifier: str,
                    recipient: str, subject: str, fingerprint: str) -> bool:
    preview = report_preview(document_id, identifier)
    if preview["fingerprint"] != fingerprint:
        raise ValueError("The summary changed. Open the preview again.")
    payload = gmail_agent.EmailArguments.model_validate(
        {"to": [recipient], "subject": subject, "body": preview["body"]}
    ).model_dump()
    with rag_pipeline.SessionLocal() as db:
        existing = db.get(GmailDelivery, delivery_id)
        if existing:
            if existing.identifier != identifier or existing.document_id != document_id:
                raise ValueError("Invalid delivery ID.")
            return False
        db.add(GmailDelivery(id=delivery_id, identifier=identifier, document_id=document_id,
                             status="Pending", encrypted_payload=gmail_auth.seal({"arguments": payload})))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise ValueError("Delivery already exists. Check its status.")
    return True


def create_email_delivery(request_id: uuid.UUID, identifier: str, arguments: dict) -> bool:
    """Save an approved standalone email once. Return False for an identical retry."""
    payload = gmail_agent.EmailArguments.model_validate(arguments).model_dump()
    fingerprint = hashlib.sha256(json.dumps(
        payload, sort_keys=True, ensure_ascii=False
    ).encode()).hexdigest()

    def matches(existing) -> bool:
        if existing.identifier != identifier or existing.document_id is not None:
            return False
        saved = gmail_auth.unseal(existing.encrypted_payload)
        return secrets.compare_digest(saved.get("request_fingerprint", ""), fingerprint)

    with rag_pipeline.SessionLocal() as db:
        existing = db.get(GmailDelivery, request_id)
        if existing:
            if matches(existing):
                return False
            raise ValueError("Request ID is unavailable or belongs to a different email.")
        db.add(GmailDelivery(
            id=request_id, identifier=identifier, document_id=None, status="Pending",
            encrypted_payload=gmail_auth.seal({
                "arguments": payload, "request_fingerprint": fingerprint,
            }),
        ))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.get(GmailDelivery, request_id)
            if existing and matches(existing):
                return False
            raise ValueError("Request ID is unavailable or belongs to a different email.")
    return True


def delivery_status(delivery_id: uuid.UUID, identifier: str) -> dict:
    with rag_pipeline.SessionLocal() as db:
        row = db.scalar(select(GmailDelivery).where(
            GmailDelivery.id == delivery_id, GmailDelivery.identifier == identifier
        ))
        if not row:
            raise LookupError("Email request not found.")
        result = {"delivery_id": str(row.id), "status": row.status}
        if row.status == "AwaitingApproval":
            approval = gmail_auth.unseal(row.encrypted_payload)["approval"]
            result["approval"] = {key: approval[key] for key in ("message", "question")}
        elif row.status in ("Failed", "Unknown"):
            result["error"] = gmail_auth.unseal(row.encrypted_payload).get("error") or "Gmail action failed."
        return result


def claim_approval(delivery_id: uuid.UUID, identifier: str, allow: bool) -> None:
    with rag_pipeline.SessionLocal() as db:
        row = db.scalar(select(GmailDelivery).where(
            GmailDelivery.id == delivery_id, GmailDelivery.identifier == identifier
        ).with_for_update())
        if not row or row.status != "AwaitingApproval":
            raise ValueError("This email is not awaiting approval.")
        # Recheck ownership before releasing the saved message to Google.
        if row.document_id is not None:
            rag_pipeline.get_document_summary(row.document_id, identifier)
        row.status = "Sending" if allow else "Cancelled"
        db.commit()



async def run_delivery(delivery_id: uuid.UUID, identifier: str, approved: bool = False) -> None:
    with rag_pipeline.SessionLocal() as db:
        row = db.scalar(select(GmailDelivery).where(
            GmailDelivery.id == delivery_id, GmailDelivery.identifier == identifier
        ).with_for_update())
        if not row or row.status != ("Sending" if approved else "Pending"):
            return
        payload = gmail_auth.unseal(row.encrypted_payload)
        document_id = row.document_id
        row.status = "Working"
        db.commit()

    try:
        if document_id is not None:
            rag_pipeline.get_document_summary(document_id, identifier)
        challenge = payload.get("approval") if approved else None
        if approved and not (challenge and challenge.get("digest")):
            result = {"status": "Failed"}
        else:
            result = await gmail_agent.send_approved_email(identifier, payload["arguments"], challenge)
    except Exception:
        result = {"status": "Failed"}

    with rag_pipeline.SessionLocal() as db:
        row = db.get(GmailDelivery, delivery_id)
        if row:
            row.status = result["status"]
            if row.status == "AwaitingApproval":
                payload["approval"] = result["approval"]
                saved = payload
            else:
                saved = {"error": result.get("error", "")}
                if "request_fingerprint" in payload:
                    saved["request_fingerprint"] = payload["request_fingerprint"]
            row.encrypted_payload = gmail_auth.seal(saved)
            db.commit()
