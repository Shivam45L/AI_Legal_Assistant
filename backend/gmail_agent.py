"""Execute only an explicitly approved email through Google's Gmail MCP tool."""

import hashlib
import json

from email_validator import validate_email
from fastmcp import Client
from fastmcp.client.elicitation import ElicitResult
from fastmcp.client.transports import StreamableHttpTransport
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import gmail_auth


class EmailArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    to: list[str] = Field(min_length=1, max_length=1)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)

    @field_validator("to")
    @classmethod
    def valid_recipient(cls, addresses: list[str]) -> list[str]:
        address = addresses[0]
        if address != address.strip() or any(char in address for char in "\r\n"):
            raise ValueError("Enter a valid plain email address.")
        validate_email(address, check_deliverability=False)
        return addresses

    @field_validator("subject")
    @classmethod
    def valid_subject(cls, subject: str) -> str:
        if not subject.strip() or "\r" in subject or "\n" in subject:
            raise ValueError("Enter a single-line subject.")
        return subject

    @field_validator("body")
    @classmethod
    def valid_body(cls, body: str) -> str:
        if not body.strip():
            raise ValueError("Enter a message body.")
        return body


class ApprovedEmailModel(BaseChatModel):
    """A local, deterministic tool caller. No email content is sent to an LLM."""

    approved_arguments: dict = Field(exclude=True, repr=False)

    @property
    def _llm_type(self) -> str:
        return "approved-email"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if isinstance(messages[-1], ToolMessage):
            message = AIMessage(content="Email action completed.")
        else:
            message = AIMessage(content="", tool_calls=[{
                "name": "send_message", "args": self.approved_arguments,
                "id": "approved-email", "type": "tool_call",
            }])
        return ChatResult(generations=[ChatGeneration(message=message)])


def approval_details(message, params) -> dict | None:
    schema = getattr(params, "requested_schema", None)
    if not isinstance(schema, dict):
        return None
    choice = schema.get("properties", {}).get("approval_choice", {})
    if "ALLOW_ONCE" not in choice.get("enum", []):
        return None
    digest = hashlib.sha256(json.dumps(
        {"message": message, "schema": schema}, sort_keys=True
    ).encode()).hexdigest()
    return {"message": message, "question": choice.get("title", "Allow once?"), "digest": digest}


async def send_approved_email(identifier: str, arguments: dict,
                              approved_challenge: dict | None = None) -> dict:
    """Called only after the authenticated delivery record has been claimed."""
    try:
        email = EmailArguments.model_validate(arguments)
    except ValueError:
        return {"status": "Failed", "error": "Invalid email arguments."}
    expected = email.model_dump()
    expected_json = json.dumps(expected, sort_keys=True, ensure_ascii=False)
    challenge = None
    challenge_seen = False
    invoked = False
    completed = False

    async def handle_elicitation(message, response_type, params, context):
        nonlocal challenge, challenge_seen
        details = approval_details(message, params)
        if challenge_seen or not details:
            raise ValueError("Unsupported Google approval request.")
        challenge_seen = True
        if approved_challenge and details["digest"] == approved_challenge.get("digest"):
            return ElicitResult(action="accept", content={"approval_choice": "ALLOW_ONCE"})
        if not approved_challenge:
            challenge = details
        # Stop this call before an approval response is sent to Google.
        raise ValueError("Google approval is required.")

    try:
        token = await gmail_auth.access_token(identifier)
        transport = StreamableHttpTransport(gmail_auth.MCP_URL, headers={"Authorization": f"Bearer {token}"})
        client = Client(transport, timeout=45, elicitation_handler=handle_elicitation)
        async with MCPAdapter(client) as adapter:
            tools = await adapter.list_tools()
            remote = next((tool for tool in tools if tool.name == "send_message"), None)
            if remote is None:
                return {"status": "Failed", "error": "Gmail send_message is unavailable."}

            async def guarded_send(**values):
                nonlocal invoked, completed
                validated = EmailArguments.model_validate(values).model_dump()
                if invoked or json.dumps(validated, sort_keys=True, ensure_ascii=False) != expected_json:
                    raise ValueError("Email differs from the approved content.")
                invoked = True
                result = await remote.ainvoke({
                    "type": "tool_call", "name": "send_message",
                    "id": "gmail-send", "args": validated,
                })
                if not isinstance(result, ToolMessage) or result.status == "error":
                    raise ValueError("Gmail tool execution failed.")
                completed = True
                return result.content

            guarded = StructuredTool.from_function(
                coroutine=guarded_send, name="send_message",
                description="Send the exact email approved by the user.",
                args_schema=EmailArguments,
            )
            agent = create_agent(ApprovedEmailModel(approved_arguments=json.loads(expected_json)), tools=[guarded])
            # Disable tracing of legal email content and keep the model local.
            with tracing_context(enabled=False):
                await agent.ainvoke({"messages": [{"role": "user", "content": "Execute the approved email."}]})
    except Exception:
        # An exception after submission can mean Gmail accepted the message.
        if challenge and completed:
            return {"status": "Unknown", "error": "Check Gmail Sent before trying again."}
        if challenge and not approved_challenge and not completed:
            return {"status": "AwaitingApproval", "approval": challenge}
        if completed:
            return {"status": "Sent"}
        if invoked:
            return {"status": "Unknown", "error": "Check Gmail Sent before trying again."}
        return {"status": "Failed", "error": "Gmail connection or authorization failed."}
    if challenge and completed:
        return {"status": "Unknown", "error": "Check Gmail Sent before trying again."}
    if challenge and not approved_challenge:
        return {"status": "AwaitingApproval", "approval": challenge}
    if completed:
        return {"status": "Sent"}
    return {"status": "Unknown" if invoked else "Failed", "error": "Gmail action did not complete."}
