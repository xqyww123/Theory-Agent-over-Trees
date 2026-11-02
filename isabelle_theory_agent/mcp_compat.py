"""What TAT's MCP server does differently on the installed `mcp` major,
1 or 2 (MODULE_STRUCTURE §4.6): registering TAT's two handlers, reading
a request that reaches them, building the session manager.  Nothing
else in TAT's code depends on the major."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from importlib.metadata import version
from typing import Any, NamedTuple

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.lowlevel import server as _lowlevel
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings

MCP_MAJOR = int(version("mcp").split(".")[0])

# Only one major is installed, so a type checker sees the other's names as
# errors; they are reached through `Any`.
_types: Any = types
_server: Any = _lowlevel
_Manager: Any = StreamableHTTPSessionManager


class Request(NamedTuple):
    """What TAT reads of a request reaching its handlers: the client's
    `clientInfo`, None when the request states none; the request's
    protocol revision; its `_meta` in the wire form, None when it carries
    none."""
    client: types.Implementation | None
    protocol_version: str | None
    meta: Mapping[str, Any] | None


def read_request(context: Any) -> Request:
    """The request whose context is `context`: on mcp 2 the handler's
    argument, on mcp 1 the SDK's `request_ctx`."""
    params = context.session.client_params
    if MCP_MAJOR >= 2:
        return Request(None if params is None else params.client_info, context.protocol_version,
                       (context.params or {}).get("_meta"))
    return Request(None if params is None else params.clientInfo,
                   None if params is None else str(params.protocolVersion),
                   None if context.meta is None else context.meta.model_dump(by_alias=True, exclude_none=True))


List_Tools = Callable[[Request], Awaitable[list[types.Tool]]]
Call_Tool = Callable[[Request, str, dict[str, Any]], Awaitable[types.CallToolResult]]


def register(server: Server, list_tools: List_Tools, call_tool: Call_Tool,
             input_schema: Callable[[str], Mapping[str, Any] | None]) -> None:
    """`tools/list` and `tools/call` on `server`, each handler handed the
    request `read_request` reads; the SDK checks no call's arguments.
    `input_schema` serves mcp 2's check of a 2026-07-28 call's
    `Mcp-Param` headers, which without it runs `tools/list` inside the
    call."""
    app: Any = server
    if MCP_MAJOR >= 2:
        async def on_list_tools(context: Any, _: Any) -> Any:
            return _types.ListToolsResult(tools=await list_tools(read_request(context)))

        async def on_call_tool(context: Any, params: Any) -> types.CallToolResult:
            return await call_tool(read_request(context), params.name, params.arguments or {})

        app.add_request_handler("tools/list", _types.PaginatedRequestParams, on_list_tools)
        app.add_request_handler("tools/call", _types.CallToolRequestParams, on_call_tool)
        app.get_tool_input_schema = input_schema
        return

    async def listed() -> list[types.Tool]:
        return await list_tools(read_request(_server.request_ctx.get()))

    async def called(name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        return await call_tool(read_request(_server.request_ctx.get()), name, arguments)

    app.list_tools()(listed)
    app.call_tool(validate_input=False)(called)


def session_manager(server: Server, security: TransportSecuritySettings) -> StreamableHTTPSessionManager:
    """The session manager serving `server`; on mcp 2 a handshake-era
    session lives until its client ends it or TAT stops, as on mcp 1."""
    if MCP_MAJOR >= 2:
        return _Manager(server, security_settings=security, session_idle_timeout=None)
    return StreamableHTTPSessionManager(server, security_settings=security)
