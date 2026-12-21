import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class GmailAgentTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import gmail_agent
        cls.agent = gmail_agent

    def setUp(self):
        from langchain_core.messages import ToolMessage
        self.arguments = {"to": ["client@example.com"], "subject": "Contract", "body": "Approved text"}
        self.remote = MagicMock()
        self.remote.name = "send_message"
        self.remote.ainvoke = AsyncMock(return_value=ToolMessage(content="sent", tool_call_id="gmail-send"))
        self.adapter = MagicMock()
        self.adapter.__aenter__ = AsyncMock(return_value=self.adapter)
        self.adapter.__aexit__ = AsyncMock(return_value=False)
        self.adapter.list_tools = AsyncMock(return_value=[self.remote])
        patches = [
            patch.object(self.agent.gmail_auth, "access_token", new_callable=AsyncMock, return_value="token"),
            patch.object(self.agent, "StreamableHttpTransport"),
            patch.object(self.agent, "Client"),
            patch.object(self.agent, "MCPAdapter", return_value=self.adapter),
        ]
        self.mocks = [item.start() for item in patches]
        for item in patches:
            self.addCleanup(item.stop)

    async def test_invokes_only_approved_values(self):
        result = await self.agent.send_approved_email("alice", self.arguments)
        self.assertEqual(result["status"], "Sent")
        self.remote.ainvoke.assert_awaited_once_with({
            "type": "tool_call", "name": "send_message", "id": "gmail-send", "args": self.arguments,
        })
        self.mocks[0].assert_awaited_once_with("alice")
        self.adapter.__aexit__.assert_awaited_once()

    async def test_invalid_arguments_do_not_connect(self):
        result = await self.agent.send_approved_email("alice", {
            **self.arguments, "to": ["bad@example.com", "other@example.com"],
        })
        self.assertEqual(result["status"], "Failed")
        self.mocks[0].assert_not_awaited()
        self.remote.ainvoke.assert_not_awaited()

    async def test_changed_arguments_are_rejected(self):
        def altered_agent(model, tools):
            async def invoke(_):
                await tools[0].ainvoke({**self.arguments, "to": ["other@example.com"]})
            return SimpleNamespace(ainvoke=invoke)
        with patch.object(self.agent, "create_agent", side_effect=altered_agent):
            result = await self.agent.send_approved_email("alice", self.arguments)
        self.assertEqual(result["status"], "Failed")
        self.remote.ainvoke.assert_not_awaited()

    async def test_timeout_after_submission_is_unknown(self):
        self.remote.ainvoke.side_effect = TimeoutError()
        result = await self.agent.send_approved_email("alice", self.arguments)
        self.assertEqual(result["status"], "Unknown")
        self.remote.ainvoke.assert_awaited_once()

    async def test_google_challenge_requires_separate_approval(self):
        async def challenge(_):
            handler = self.mocks[2].call_args.kwargs["elicitation_handler"]
            params = SimpleNamespace(requested_schema={
                "type": "object", "properties": {"approval_choice": {"enum": ["ALLOW_ONCE"]}},
            })
            await handler("Review this email", None, params, None)
        self.remote.ainvoke.side_effect = challenge
        result = await self.agent.send_approved_email("alice", self.arguments)
        self.assertEqual(result["status"], "AwaitingApproval")
        self.assertIn("digest", result["approval"])

    async def test_only_matching_google_challenge_can_be_approved(self):
        params = SimpleNamespace(requested_schema={
            "type": "object", "properties": {"approval_choice": {"enum": ["ALLOW_ONCE"]}},
        })
        approval = self.agent.approval_details("Review this email", params)

        async def challenge(_):
            handler = self.mocks[2].call_args.kwargs["elicitation_handler"]
            response = await handler("Review this email", None, params, None)
            self.assertEqual(response.action, "accept")
            from langchain_core.messages import ToolMessage
            return ToolMessage(content="sent", tool_call_id="gmail-send")

        self.remote.ainvoke.side_effect = challenge
        result = await self.agent.send_approved_email("alice", self.arguments, approval)
        self.assertEqual(result["status"], "Sent")
        with self.assertRaises(ValueError):
            handler = self.mocks[2].call_args.kwargs["elicitation_handler"]
            await handler("Changed request", None, params, None)

    async def test_tool_error_is_never_reported_as_sent(self):
        from langchain_core.messages import ToolMessage
        self.remote.ainvoke.return_value = ToolMessage(
            content="Tool failed", tool_call_id="gmail-send", status="error"
        )
        result = await self.agent.send_approved_email("alice", self.arguments)
        self.assertEqual(result["status"], "Unknown")
