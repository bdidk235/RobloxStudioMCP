

def test_initialize_advertises_only_tools_capability():
    import asyncio, json
    from roblox_studio_mcp import server as server_mod

    class FakeClient:
        protocol_version = "2025-06-18"
        capabilities = {"resources": {"subscribe": True}, "prompts": {}, "tools": {"listChanged": True}}
        server_info = {"name": "upstream", "version": "1"}

    sent = []
    async def fake_send(msg):
        sent.append(msg)

    asyncio.run(server_mod._handle_message(FakeClient(), {"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}, send=fake_send))
    assert sent[0]["result"]["capabilities"] == {"tools": {"listChanged": False}}
