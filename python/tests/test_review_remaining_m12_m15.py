import unittest

from roblox_studio_mcp import extended_server, server
from roblox_studio_mcp.errors import JSONRPCError


class FakeClient:
    protocol_version = "2024-11-05"
    capabilities = {}
    server_info = {}
    disabled_tools = set()

    async def request(self, method, params):
        return {}


class ListCursorClient(FakeClient):
    async def request(self, method, params):
        if method == "tools/list":
            return {"tools": [{"name": "alpha"}], "nextCursor": "cursor-2"}
        return {}


class JsonRpcFailClient(FakeClient):
    async def request(self, method, params):
        raise JSONRPCError(-32602, "bad args", {"field": "name"})


class TestM12M15(unittest.IsolatedAsyncioTestCase):
    async def test_extended_tools_list_preserves_next_cursor(self):
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                ListCursorClient(),
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
        finally:
            extended_server._send = real
        result = msgs[0]["result"]
        names = [t.get("name") for t in result["tools"] if isinstance(t, dict)]
        self.assertIn("alpha", names)
        self.assertEqual(result["nextCursor"], "cursor-2")

    async def test_server_preserves_jsonrpc_error_code_and_data(self):
        msgs = []
        real = server._send
        server._send = lambda m: msgs.append(m)
        try:
            await server._handle_message(
                JsonRpcFailClient(),
                {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "x", "arguments": {}}},
            )
        finally:
            server._send = real
        err = msgs[0]["error"]
        self.assertEqual(err["code"], -32602)
        self.assertEqual(err["message"], "bad args")
        self.assertEqual(err["data"], {"field": "name"})

    async def test_extended_server_preserves_jsonrpc_error_code_and_data_for_relay(self):
        msgs = []
        real = extended_server._send
        extended_server._send = lambda m: msgs.append(m)
        try:
            await extended_server._handle_message(
                JsonRpcFailClient(),
                {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "script_read", "arguments": {}}},
            )
        finally:
            extended_server._send = real
        err = msgs[0]["error"]
        self.assertEqual(err["code"], -32602)
        self.assertEqual(err["message"], "bad args")
        self.assertEqual(err["data"], {"field": "name"})


if __name__ == "__main__":
    unittest.main()
