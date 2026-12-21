"""Send an explicitly approved saved summary through Google's Gmail MCP server."""

import hashlib
import json
import uuid
from datetime import datetime, timezone

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from sqlalchemy import DateTime, String, Text, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from . import gmail_auth, rag_pipeline

GMAIL_MCP_URL = "https://gmailmcp.googleapis.com/mcp/v1"
PROTOCOL_VERSION = "2026-07-28"


class GmailDelivery(rag_pipeline.Base):
    __tablename__ = "gmail_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    identifier: Mapped[str] = mapped_column(String(254), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(index=True)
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
    payload = {"to": [recipient], "subject": subject, "body": preview["body"]}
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


def delivery_status(delivery_id: uuid.UUID, identifier: str) -> dict:
    with rag_pipeline.SessionLocal() as db:
        row = db.scalar(select(GmailDelivery).where(
            GmailDelivery.id == delivery_id, GmailDelivery.identifier == identifier
        ))
        if not row:
            raise LookupError("Email request not found.")
        result = {"delivery_id": str(row.id), "status": row.status}
        if row.status == "AwaitingApproval":
            result["approval"] = gmail_auth.unseal(row.encrypted_payload)["approval"]
        return result


def claim_approval(delivery_id: uuid.UUID, identifier: str, allow: bool) -> None:
    with rag_pipeline.SessionLocal() as db:
        row = db.scalar(select(GmailDelivery).where(
            GmailDelivery.id == delivery_id, GmailDelivery.identifier == identifier
        ).with_for_update())
        if not row or row.status != "AwaitingApproval":
            raise ValueError("This email is not awaiting approval.")
        # Recheck ownership before releasing the saved message to Google.
        rag_pipeline.get_document_summary(row.document_id, identifier)
        row.status = "Sending" if allow else "Cancelled"
        db.commit()


async def _rpc(client: httpx.AsyncClient, token: str, params: dict) -> dict:
    meta = {
        "io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION,
        "io.modelcontextprotocol/clientInfo": {"name": "JurisAI", "version": "1.0"},
        "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}}},
    }
    response = await client.post(GMAIL_MCP_URL, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION, "Accept-Language": "en",
    }, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "send_message", **params, "_meta": meta}})
    response.raise_for_status()
    if "text/event-stream" in response.headers.get("content-type", ""):
        messages = [json.loads(line[5:].strip()) for line in response.text.splitlines()
                    if line.startswith("data:") and line[5:].strip()]
        return next(message for message in messages if message.get("id") == 1)
    return response.json()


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
    status = "Failed"
    try:
        rag_pipeline.get_document_summary(document_id, identifier)
        token = await gmail_auth.access_token(identifier)
        if not approved:
            # FastMCP discovers the official tool. Google uses stateless elicitation
            # for the send call, handled below so approval can survive an HTTP request.
            transport = StreamableHttpTransport(GMAIL_MCP_URL, headers={"Authorization": f"Bearer {token}"})
            async with Client(transport, timeout=30) as mcp:
                if "send_message" not in {tool.name for tool in await mcp.list_tools()}:
                    raise ValueError("Gmail send tool unavailable.")
        params = {"arguments": payload["arguments"]}
        if approved:
            params["requestState"] = payload["request_state"]
            params["inputResponses"] = {"approval_choice": {
                "action": "accept", "content": {"approval_choice": "ALLOW_ONCE"}
            }}
        async with httpx.AsyncClient(timeout=45) as client:
            # A timeout after submitting may mean the message was sent.
            status = "Unknown"
            response = await _rpc(client, token, params)
        result = response.get("result", {})
        if result.get("resultType") == "input_required":
            request = result.get("inputRequests", {}).get("approval_choice", {}).get("params", {})
            field = request.get("requestedSchema", {}).get("properties", {}).get("approval_choice", {})
            if approved or "ALLOW_ONCE" not in field.get("enum", []) or not result.get("requestState"):
                status = "Failed"
            else:
                payload["request_state"] = result["requestState"]
                payload["approval"] = {"message": request.get("message", "Confirm sending this email."),
                                       "question": field.get("title", "Allow once?")}
                status = "AwaitingApproval"
        elif "error" in response or result.get("isError") or not result:
            status = "Failed"
        else:
            status = "Sent"
    except Exception:
        # Never log tokens or report content, and never automatically repeat a send.
        pass
    with rag_pipeline.SessionLocal() as db:
        row = db.get(GmailDelivery, delivery_id)
        if row:
            row.status = status
            row.encrypted_payload = gmail_auth.seal(payload if status == "AwaitingApproval" else {})
            db.commit()
