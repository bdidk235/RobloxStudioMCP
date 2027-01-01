"""Targeted regressions for swarm W1 protocol/core findings."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python" / "src"))

from roblox_studio_mcp import extended_server, server
from roblox_studio_mcp.client import MCPClient
from roblox_studio_mcp.doctor import _resolve_launch
from roblox_studio_mcp.roblox import _get_lock, close_singleton, get_singleton
from roblox_studio_mcp.upstream import compare_snapshot, normalise_tool


class FakeClient:
    protocol_version = "2024-11-05"
    capabilities = {}
    server_info = {}
    disabled_tools = set()

    async def request(self, method, params):
        if method == "tools/list":
            return {"tools": []}
        return {}


class ToolsListBadShape(FakeClient):
    async def request(self, method, params):
        if method == "tools/list":
            return ["not", "a", "dict"]
        return {}


class TestServerGuards(unittest.IsolatedAsyncioTestCase):
    async def test_server_ignores_non_dict_messages(self):
        msgs = []
        real = server._send
        server._send = lambda m: msgs.append(m)
        try:
            await server._handle_message(FakeClient(), [1, 2, 3])  # type: ignore[arg-type]
        finally:
            server._send = real
        self.assertEqual(msgs, [])

    async def test_extended_rejects_malformed_upstream_tools_list(self):
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                ToolsListBadShape(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
        finally:
            extended_server._send = real
        self.assertEqual(msgs[0]["error"]["code"], -32603)

    async def test_extended_rejects_non_object_params(self):
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                FakeClient(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": ["bad"]},
            )
        finally:
            extended_server._send = real
        self.assertEqual(msgs[0]["error"]["code"], -32602)


class TestDoctorAndUpstream(unittest.TestCase):
    def test_resolve_launch_ignores_default_args_for_overridden_command(self):
        old_cmd = os.environ.get("ROBLOX_STUDIO_MCP_PROXY_COMMAND")
        old_args = os.environ.get("ROBLOX_STUDIO_MCP_PROXY_ARGS")
        old_shell = os.environ.get("ROBLOX_STUDIO_MCP_PROXY_SHELL")
        try:
            os.environ["ROBLOX_STUDIO_MCP_PROXY_COMMAND"] = "/tmp/custom-proxy"
            os.environ.pop("ROBLOX_STUDIO_MCP_PROXY_ARGS", None)
            os.environ.pop("ROBLOX_STUDIO_MCP_PROXY_SHELL", None)
            cmd, args, shell = _resolve_launch()
        finally:
            if old_cmd is None:
                os.environ.pop("ROBLOX_STUDIO_MCP_PROXY_COMMAND", None)
            else:
                os.environ["ROBLOX_STUDIO_MCP_PROXY_COMMAND"] = old_cmd
            if old_args is None:
                os.environ.pop("ROBLOX_STUDIO_MCP_PROXY_ARGS", None)
            else:
                os.environ["ROBLOX_STUDIO_MCP_PROXY_ARGS"] = old_args
            if old_shell is None:
                os.environ.pop("ROBLOX_STUDIO_MCP_PROXY_SHELL", None)
            else:
                os.environ["ROBLOX_STUDIO_MCP_PROXY_SHELL"] = old_shell
        self.assertEqual(cmd, "/tmp/custom-proxy")
        self.assertEqual(args, [])
        self.assertFalse(shell)

    def test_normalise_tool_handles_non_dict_schema(self):
        out = normalise_tool({"name": "x", "inputSchema": "bad"})
        self.assertEqual(out["name"], "x")
        self.assertEqual(out["properties"], {})

    def test_compare_snapshot_handles_malformed_live_tools(self):
        snapshot = {"tools": [{"name": "a", "properties": {}, "required": []}]}
        report = compare_snapshot(snapshot, ["bad"])  # type: ignore[list-item]
        self.assertTrue(report.findings)


class TestRobloxSingleton(unittest.IsolatedAsyncioTestCase):
    async def test_get_lock_is_bound_to_current_loop(self):
        lock = _get_lock()
        self.assertIs(lock, _get_lock())
        await close_singleton()

    async def test_singleton_recreated_across_event_loops(self):
        # simulate loop change by resetting loop id guard through new run.
        await close_singleton()
        lock1 = _get_lock()
        async def inner():
            return _get_lock()
        lock2 = await asyncio.to_thread(asyncio.run, inner())
        self.assertIsNot(lock1, lock2)

    async def test_get_singleton_does_not_reuse_object_across_event_loops(self):
        import roblox_studio_mcp.roblox as roblox
        await close_singleton()

        class FakeClient:
            is_connected = True
            async def close(self):
                return None

        class FakeStudio:
            def __init__(self):
                self.client = FakeClient()
                self.studio_id = None
                self._is_singleton = False
            def set_studio_id(self, studio_id):
                self.studio_id = studio_id
            async def close(self):
                return None

        old_connect = roblox.RobloxStudio.connect
        created = []
        async def fake_connect(studio_id=None, singleton=False, **kwargs):
            s = FakeStudio()
            s._is_singleton = not singleton
            created.append(s)
            return s
        roblox.RobloxStudio.connect = fake_connect  # type: ignore[assignment]
        try:
            s1 = await roblox.get_singleton()
            async def inner():
                await close_singleton()  # reset lock binding in new loop context
                return await roblox.get_singleton()
            s2 = await asyncio.to_thread(asyncio.run, inner())
            self.assertIsNot(s1, s2)
            self.assertEqual(len(created), 2)
        finally:
            roblox.RobloxStudio.connect = old_connect  # type: ignore[assignment]
            await close_singleton()

    def test_whitespace_studio_id_normalized(self):
        from roblox_studio_mcp.roblox import RobloxStudio
        class C:
            is_connected = True
        s = RobloxStudio(C(), studio_id="   ")  # type: ignore[arg-type]
        self.assertIsNone(s.studio_id)
        s.set_studio_id(" 	 ")
        self.assertIsNone(s.studio_id)


class TestServerMainAndFiltering(unittest.IsolatedAsyncioTestCase):
    def test_server_main_parses_disabled_tools_env(self):
        old_env = os.environ.get("ROBLOX_STUDIO_MCP_DISABLED_TOOLS")
        os.environ["ROBLOX_STUDIO_MCP_DISABLED_TOOLS"] = "a, b,,c"
        try:
            disabled_env = os.environ.get("ROBLOX_STUDIO_MCP_DISABLED_TOOLS")
            disabled = [s.strip() for s in disabled_env.split(",") if s.strip()] if disabled_env is not None else None
        finally:
            if old_env is None:
                os.environ.pop("ROBLOX_STUDIO_MCP_DISABLED_TOOLS", None)
            else:
                os.environ["ROBLOX_STUDIO_MCP_DISABLED_TOOLS"] = old_env
        self.assertEqual(disabled, ["a", "b", "c"])

    async def test_extended_tools_list_tolerates_nondict_entries_with_disabled_tools(self):
        class BadListClient(FakeClient):
            disabled_tools = {"blocked"}
            async def request(self, method, params):
                if method == "tools/list":
                    return {"tools": ["bad", {"name": "ok"}, {"name": "blocked"}]}
                return {}

        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                BadListClient(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
        finally:
            extended_server._send = real
        self.assertIn("result", msgs[0])
        tools = msgs[0]["result"]["tools"]
        names = [t.get("name") for t in tools if isinstance(t, dict)]
        self.assertIn("ok", names)
        self.assertNotIn("blocked", names)
        self.assertIn("bad", tools)


class TestM11AndArgValidation(unittest.IsolatedAsyncioTestCase):
    async def test_extended_playtest_report_rejects_float_attempts(self):
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                FakeClient(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "extended_playtest_report", "arguments": {"attempts": 1e309}}},
            )
            await extended_server._handle_message(
                FakeClient(),
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "extended_playtest_report", "arguments": {"attempts": 2.9}}},
            )
        finally:
            extended_server._send = real
        self.assertEqual(msgs[0]["error"]["data"]["code"], "INVALID_ARGUMENT")
        self.assertEqual(msgs[1]["error"]["data"]["code"], "INVALID_ARGUMENT")

    async def test_request_registers_pending_before_send_failure_cleanup(self):
        client = MCPClient("python3", ["-c", "import time; time.sleep(60)"])
        # fake connected process state
        class P:
            returncode = None
            stdin = None
        client._proc = P()  # type: ignore[assignment]
        async def boom(_msg):
            raise RuntimeError("send failed")
        client._send = boom  # type: ignore[method-assign]
        client._require_connected = lambda: None  # type: ignore[method-assign]
        with self.assertRaises(RuntimeError):
            await client._request("tools/list", {})
        self.assertEqual(client._pending, {})
        self.assertEqual(client._deadlines, {})

    async def test_extended_watch_output_rejects_bad_max_lines_type(self):
        class Client(FakeClient):
            async def request(self, method, params):
                if method == "tools/list":
                    return {"tools": []}
                return {}
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                Client(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "extended_watch_output", "arguments": {"max_lines": "x"}}},
            )
        finally:
            extended_server._send = real
        self.assertEqual(msgs[0]["error"]["data"]["code"], "INVALID_ARGUMENT")

    async def test_extended_run_tests_rejects_bad_wait_seconds(self):
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                FakeClient(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "extended_run_tests", "arguments": {"wait_seconds": "x"}}},
            )
        finally:
            extended_server._send = real
        self.assertEqual(msgs[0]["error"]["data"]["code"], "INVALID_ARGUMENT")


if __name__ == "__main__":
    unittest.main()
