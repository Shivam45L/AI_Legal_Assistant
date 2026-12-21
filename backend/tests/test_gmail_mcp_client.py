import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx


class GmailMcpClientTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import gmail_mcp_client
        cls.service = gmail_mcp_client

    async def test_discovers_tools_with_user_token_and_closes_client(self):
        client = MagicMock()
        client.list_tools = AsyncMock(return_value=[SimpleNamespace(name="send_message")])
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=client)
        context.__aexit__ = AsyncMock(return_value=False)
        with patch.object(self.service.gmail_auth, "access_token", new_callable=AsyncMock,
                          return_value="alice-token") as token, \
                patch.object(self.service, "StreamableHttpTransport") as transport, \
                patch.object(self.service, "Client", return_value=context):
            self.assertEqual(await self.service.discover_tools("alice"), ["send_message"])
        token.assert_awaited_once_with("alice")
        transport.assert_called_once_with(self.service.gmail_auth.MCP_URL,
                                         headers={"Authorization": "Bearer alice-token"})
        context.__aexit__.assert_awaited_once()
        client.call_tool.assert_not_called()

    async def test_missing_send_tool_is_reported(self):
        client = MagicMock()
        client.list_tools = AsyncMock(return_value=[SimpleNamespace(name="search_threads")])
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=client)
        context.__aexit__ = AsyncMock(return_value=False)
        with patch.object(self.service.gmail_auth, "access_token", new_callable=AsyncMock, return_value="token"), \
                patch.object(self.service, "StreamableHttpTransport"), \
                patch.object(self.service, "Client", return_value=context):
            with self.assertRaisesRegex(self.service.GmailMcpError, "send_message"):
                await self.service.discover_tools("alice")
        context.__aexit__.assert_awaited_once()

    async def test_auth_failure_is_safe_and_client_closes(self):
        request = httpx.Request("POST", self.service.gmail_auth.MCP_URL)
        error = httpx.HTTPStatusError("secret", request=request, response=httpx.Response(403, request=request))
        client = MagicMock()
        client.list_tools = AsyncMock(side_effect=error)
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=client)
        context.__aexit__ = AsyncMock(return_value=False)
        with patch.object(self.service.gmail_auth, "access_token", new_callable=AsyncMock, return_value="token"), \
                patch.object(self.service, "StreamableHttpTransport"), \
                patch.object(self.service, "Client", return_value=context):
            with self.assertRaisesRegex(self.service.GmailMcpAuthError, "denied"):
                await self.service.discover_tools("alice")
        context.__aexit__.assert_awaited_once()

    async def test_expired_user_token_does_not_open_connection(self):
        with patch.object(self.service.gmail_auth, "access_token", new_callable=AsyncMock,
                          side_effect=ValueError("Reconnect Gmail.")), \
                patch.object(self.service, "Client") as client:
            with self.assertRaisesRegex(self.service.GmailMcpAuthError, "Reconnect"):
                await self.service.discover_tools("bob")
        client.assert_not_called()

    async def test_connection_failure_does_not_expose_token(self):
        context = MagicMock()
        context.__aenter__ = AsyncMock(side_effect=ConnectionError("secret-token"))
        with patch.object(self.service.gmail_auth, "access_token", new_callable=AsyncMock, return_value="token"), \
                patch.object(self.service, "StreamableHttpTransport"), \
                patch.object(self.service, "Client", return_value=context):
            with self.assertRaises(self.service.GmailMcpError) as error:
                await self.service.discover_tools("alice")
        self.assertNotIn("secret-token", str(error.exception))
