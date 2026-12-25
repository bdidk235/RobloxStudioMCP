import asyncio
from roblox_studio_mcp import extended_server as ext_mod

class FakeClient:
    protocol_version = "2025-06-18"
    capabilities = {"resources": {"subscribe": True}, "prompts": {}, "tools": {"listChanged": True}}
    server_info = {"name": "upstream", "version": "1"}


def test_initialize_advertises_only_tools_capability():
    sent = []
    async def fake_send(msg):
        sent.append(msg)
    asyncio.run(ext_mod._handle_message(FakeClient(), {"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}, send=fake_send))
    assert sent[0]["result"]["capabilities"] == {"tools": {"listChanged": False}}


def test_wait_for_rejects_non_string_datamodel_type():
    import pytest

    class C:
        async def call_tool(self, name, arguments):
            raise AssertionError("should not call upstream")

    with pytest.raises(ext_mod.ToolError) as caught:
        asyncio.run(ext_mod._call_wait_for(C(), {"condition": "true", "datamodel_type": 123}))
    assert caught.value.code == "INVALID_ARGUMENT"
    assert "datamodel_type" in caught.value.message
