"""M-08: relay must not serialize long requests and must honor cancellation."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import unittest
from typing import Any

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_ROOT, "python", "src"))

from roblox_studio_mcp import server as base_server  # noqa: E402
from roblox_studio_mcp import extended_server as ext_server  # noqa: E402


class _SlowClient:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.calls: list[str] = []
        self.disabled_tools: set[str] = set()
        self.protocol_version = "2024-11-05"
        self.capabilities: dict[str, Any] = {}
        self.server_info: dict[str, Any] = {"name": "fake", "version": "0"}

    async def request(self, method: str, params: dict[str, Any] | None) -> dict[str, Any]:
        self.calls.append(method)
        if method == "tools/list":
            return {"tools": []}
        if method == "tools/call":
            name = (params or {}).get("name")
            if name == "slow":
                self.started.set()
                await self.release.wait()
                return {"content": [{"type": "text", "text": "slow-done"}], "isError": False}
            if name == "fast":
                return {"content": [{"type": "text", "text": "fast-done"}], "isError": False}
        return {"ok": True, "method": method}


class RelayConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def _run_relay(self, mod: Any, client: _SlowClient, lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
        stdin = asyncio.StreamReader()
        for line in lines:
            stdin.feed_data((json.dumps(line) + "\n").encode())
        stdin.feed_eof()

        sent: list[dict[str, Any]] = []
        real_send = mod._send
        mod._send = lambda message: sent.append(message)
        real_stdin = sys.stdin
        # _relay_loop reads sys.stdin.buffer.readline in executor. Simpler: feed by patching.
        class _FakeBuffer:
            def __init__(self, reader: asyncio.StreamReader):
                self._r = reader
            def readline(self):
                # run_in_executor calls this sync; use a thread-safe bridge.
                import asyncio as _a
                # not used in this test
                return b""

        # Instead of patching stdin buffer intricacies, call internal loop by driving _run_message-like behavior through a small custom loop.
        try:
            # Build a minimal loop using the same logic by monkeypatching stdin.buffer.readline.
            buf = []
            for line in lines:
                buf.append((json.dumps(line) + "\n").encode("utf-8"))
            buf.append(b"")
            it = iter(buf)
            class _Buf:
                def readline(self):
                    return next(it)
            class _S:
                buffer = _Buf()
            sys.stdin = _S()  # type: ignore[assignment]
            await mod._relay_loop(client)  # type: ignore[arg-type]
        finally:
            sys.stdin = real_stdin
            mod._send = real_send
        return sent

    async def test_base_relay_handles_fast_request_while_slow_request_is_inflight(self) -> None:
        client = _SlowClient()
        lines = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "slow", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fast", "arguments": {}}},
        ]
        task = asyncio.create_task(self._run_relay(base_server, client, lines))
        await asyncio.wait_for(client.started.wait(), timeout=2)
        # Fast request should complete before slow is released.
        for _ in range(50):
            # wait a bit for response
            await asyncio.sleep(0.02)
        client.release.set()
        sent = await asyncio.wait_for(task, timeout=2)
        by_id = {m.get("id"): m for m in sent if isinstance(m, dict)}
        self.assertIn(2, by_id)
        self.assertIn(1, by_id)
        self.assertEqual(by_id[2]["result"]["content"][0]["text"], "fast-done")
        self.assertEqual(by_id[1]["result"]["content"][0]["text"], "slow-done")
        # Ensure fast was answered before slow release would have mattered: both present; order check below.
        ids = [m.get("id") for m in sent if m.get("id") in (1, 2)]
        self.assertEqual(ids.index(2) < ids.index(1), True)

    async def test_base_relay_cancel_notification_cancels_pending_request(self) -> None:
        client = _SlowClient()
        lines = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "slow", "arguments": {}}},
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}},
        ]
        task = asyncio.create_task(self._run_relay(base_server, client, lines))
        # The request may be cancelled before it starts dispatching; either is valid.
        try:
            await asyncio.wait_for(client.started.wait(), timeout=0.5)
        except asyncio.TimeoutError:
            pass
        await asyncio.sleep(0.05)
        client.release.set()
        sent = await asyncio.wait_for(task, timeout=2)
        ids = [m.get("id") for m in sent]
        self.assertNotIn(1, ids, sent)

    async def test_extended_relay_handles_fast_request_while_slow_request_is_inflight(self) -> None:
        client = _SlowClient()
        lines = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "slow", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fast", "arguments": {}}},
        ]
        task = asyncio.create_task(self._run_relay(ext_server, client, lines))
        await asyncio.wait_for(client.started.wait(), timeout=2)
        await asyncio.sleep(0.05)
        client.release.set()
        sent = await asyncio.wait_for(task, timeout=2)
        by_id = {m.get("id"): m for m in sent if isinstance(m, dict)}
        self.assertEqual(by_id[2]["result"]["content"][0]["text"], "fast-done")
        ids = [m.get("id") for m in sent if m.get("id") in (1, 2)]
        self.assertTrue(ids.index(2) < ids.index(1), ids)


if __name__ == "__main__":
    unittest.main()
