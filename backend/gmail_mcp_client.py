"""Read-only Gmail MCP discovery using each JurisAI user's Google token."""

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
import httpx

from . import gmail_auth


class GmailMcpError(Exception):
    """A safe error message suitable for an API response."""


class GmailMcpAuthError(GmailMcpError):
    """The user needs to reconnect or check Google permissions."""


def _is_auth_error(error: BaseException) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in (401, 403)
    if isinstance(error, BaseExceptionGroup):
        return any(_is_auth_error(item) for item in error.exceptions)
    return error.__cause__ is not None and _is_auth_error(error.__cause__)


async def discover_tools(identifier: str) -> list[str]:
    """Open a fresh authenticated connection and close it after listing tools."""
    try:
        token = await gmail_auth.access_token(identifier)
    except ValueError as exc:
        raise GmailMcpAuthError(str(exc)) from exc
    except Exception as exc:
        raise GmailMcpError("Google authorization is temporarily unavailable.") from exc

    transport = StreamableHttpTransport(
        gmail_auth.MCP_URL, headers={"Authorization": f"Bearer {token}"}
    )
    try:
        async with Client(transport, timeout=30) as client:
            tools = await client.list_tools()
            names = [tool.name for tool in tools]
    except Exception as exc:
        # Transport errors can contain request details. Do not expose them.
        if _is_auth_error(exc):
            raise GmailMcpAuthError("Google denied Gmail MCP access. Reconnect or check permissions.") from exc
        raise GmailMcpError("Could not connect to Gmail MCP. Check authorization and try again.") from exc

    if "send_message" not in names:
        raise GmailMcpError("The Gmail MCP send_message tool is unavailable.")
    return names
