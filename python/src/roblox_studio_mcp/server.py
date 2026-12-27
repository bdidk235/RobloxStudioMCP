"""A transparent stdio MCP server that proxies the Roblox Studio MCP.

Claude Code (or any MCP client) can point at this server instead of launching
StudioMCP directly.  It presents the *same* tools and raw responses as StudioMCP,
but routes every request through :class:`~roblox_studio_mcp.client.MCPClient` so
the connection is owned and managed by this package — a single upstream process,
reused for the server's whole lifetime.

Launch it as a stdio server::

    python -m roblox_studio_mcp.server
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any, Dict, Iterable, Optional

from .client import MCPClient
from .errors import JSONRPCError
from .extended.errors import classify as _classify
from .roblox import default_args, default_command, default_shell


def _error_payload(exc: BaseException) -> Dict[str, Any]:
    """JSON-RPC error payload with a stable string code in data.code."""
    err = _classify(exc)
    return {
        "code": -32000,
        "message": err.message,
        "data": {"code": err.code, **err.data},
    }


async def serve(
    client: Optional[MCPClient] = None,
    disabled_tools: Optional[Iterable[str]] = None,
) -> None:
    """Run the stdio proxy until stdin closes.

    A connected ``client`` may be supplied (useful for tests); otherwise the
    default Studio MCP launch command is used and connected eagerly.

    ``disabled_tools`` names tools to hide from ``tools/list`` and refuse on
    ``tools/call``. It only applies when this function constructs the client; a
    supplied client carries its own set (``MCPClient(..., disabled_tools=...)``)
    and that is the one used.
    """
    owns_client = client is None
    if client is None:
        client = MCPClient(
            default_command(),
            default_args(),
            shell=default_shell(),
            disabled_tools=disabled_tools,
        )
        await client.connect()

    try:
        await _relay_loop(client)
    finally:
        if owns_client:
            await client.close()


async def _relay_loop(client: MCPClient) -> None:
    loop = asyncio.get_running_loop()
    stdin = sys.stdin.buffer
    pending: dict[Any, asyncio.Task[None]] = {}
    send_lock = asyncio.Lock()

    async def _send_locked(message: Dict[str, Any]) -> None:
        async with send_lock:
            _send(message)

    async def _run_message(message: Dict[str, Any]) -> None:
        try:
            await _handle_message(client, message, send=_send_locked)
        except asyncio.CancelledError:
            # Cancellation is requested by notifications/cancelled. Do not emit
            # a response for a cancelled request.
            return
        except Exception as exc:  # noqa: BLE001 - relay must survive handler bugs
            if "id" in message:
                await _send_locked(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": _error_payload(exc),
                    }
                )

    while True:
        raw = await loop.run_in_executor(None, stdin.readline)
        if not raw:
            break  # stdin closed
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(message, dict):
            # JSON-RPC requests are objects; ignore non-object noise rather than
            # crashing the relay.
            continue
        method = message.get("method")
        if method == "notifications/cancelled":
            params = message.get("params")
            if isinstance(params, dict):
                req_id = params.get("requestId", params.get("id"))
                task = pending.get(req_id)
                if task is not None and not task.done():
                    task.cancel()
            continue
        # Reap completed tasks opportunistically.
        done_ids = [rid for rid, t in pending.items() if t.done()]
        for rid in done_ids:
            task = pending.pop(rid, None)
            if task is not None and task.done() and not task.cancelled():
                exc = task.exception()
                if exc is not None:
                    # Should not happen: _run_message catches Exception.
                    pass
        if "id" in message and method not in ("notifications/initialized", "notifications/cancelled"):
            task = asyncio.create_task(_run_message(message))
            pending[message["id"]] = task
        else:
            await _run_message(message)

    # stdin closed: wait for in-flight request handlers to finish so their
    # responses are emitted (matches pre-concurrency behavior where EOF was
    # only observed after the current handler returned).
    if pending:
        await asyncio.gather(*pending.values(), return_exceptions=True)


async def _handle_message(client: MCPClient, message: Dict[str, Any], *, send: Any = None) -> None:
    async def _send_async(msg: Dict[str, Any]) -> None:
        _send(msg)
    send_fn = _send_async if send is None else send
    if not isinstance(message, dict) or "method" not in message:
        return  # not a request/notification; ignore

    method = message.get("method")
    has_id = "id" in message
    if not isinstance(method, str):
        if has_id:
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {"code": -32600, "message": "Invalid Request: method must be a string"},
                }
            )
        return

    if method == "initialize":
        if has_id:
            await send_fn(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "result": {
                        "protocolVersion": client.protocol_version,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": client.server_info,
                    },
                }
            )
        return

    if method in ("notifications/initialized", "notifications/cancelled"):
        return  # notifications: no response

    if method == "ping":
        if has_id:
            await send_fn({"jsonrpc": "2.0", "id": message["id"], "result": {}})
        return

    if method == "tools/list":
        params = message.get("params") or {}
        if not isinstance(params, dict):
            if has_id:
                await send_fn({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": "Invalid params: expected object"}})
            return
        try:
            result = await client.request(method, params)
        except JSONRPCError as exc:
            if has_id:
                await send_fn(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": exc.code, "message": exc.message, "data": exc.data},
                    }
                )
            return
        except Exception as exc:  # noqa: BLE001 - surface as a JSON-RPC error
            if has_id:
                await send_fn(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": -32000, "message": str(exc)},
                    }
                )
            return
        if has_id:
            # Honor client-side disabled_tools even though we proxy raw.
            disabled: set = getattr(client, "disabled_tools", set()) or set()
            if disabled and isinstance(result, dict) and isinstance(result.get("tools"), list):
                result = {
                    **result,
                    "tools": [t for t in result["tools"] if isinstance(t, dict) and t.get("name") not in disabled],
                }
            await send_fn({"jsonrpc": "2.0", "id": message["id"], "result": result})
        return

    if method == "tools/call":
        params = message.get("params") or {}
        if not isinstance(params, dict):
            if has_id:
                await send_fn({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": "Invalid params: expected object"}})
            return
        name = params.get("name")
        if not isinstance(name, str):
            if has_id:
                await send_fn({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": "Invalid params: tool name must be a string"}})
            return
        arguments = params.get("arguments")
        if arguments is not None and not isinstance(arguments, dict):
            if has_id:
                await send_fn({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": "Invalid params: arguments must be an object"}})
            return
        disabled = getattr(client, "disabled_tools", set()) or set()
        if isinstance(disabled, (set, frozenset)) and name in disabled:
            if has_id:
                await send_fn(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": -32602, "message": f"Tool {name!r} is disabled."},
                    }
                )
            return
        try:
            result = await client.request(method, params)
        except JSONRPCError as exc:
            if has_id:
                await send_fn(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": exc.code, "message": exc.message, "data": exc.data},
                    }
                )
            return
        except Exception as exc:  # noqa: BLE001 - surface as a JSON-RPC error
            if has_id:
                await send_fn(
                    {
                        "jsonrpc": "2.0",
                        "id": message["id"],
                        "error": {"code": -32000, "message": str(exc)},
                    }
                )
            return
        if has_id:
            await send_fn({"jsonrpc": "2.0", "id": message["id"], "result": result})
        return

    if has_id:
        await send_fn(
            {
                "jsonrpc": "2.0",
                "id": message["id"],
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        )


def _send(message: Dict[str, Any]) -> None:
    try:
        sys.stdout.buffer.write(
            (json.dumps(message, separators=(",", ":"), ensure_ascii=False) + "\n").encode(
                "utf-8"
            )
        )
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        return


def main() -> None:
    disabled_env = os.environ.get("ROBLOX_STUDIO_MCP_DISABLED_TOOLS")
    disabled = None
    if disabled_env is not None:
        disabled = [s.strip() for s in disabled_env.split(",") if s.strip()]
    try:
        asyncio.run(serve(disabled_tools=disabled))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
