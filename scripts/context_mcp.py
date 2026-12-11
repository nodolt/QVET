"""Optional stdio MCP for named QVET maintenance resources."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

from mcp import types
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import MCPError

from scripts.maintenance_context import Context, ContextError, load_context


def create_server(context: Context) -> Server[dict[str, object]]:
    async def list_resources(
        _context: ServerRequestContext[dict[str, object]],
        params: types.PaginatedRequestParams | None,
    ) -> types.ListResourcesResult:
        if params is not None and params.cursor is not None:
            raise MCPError(code=-32602, message="Unknown context cursor")
        return types.ListResourcesResult(
            resources=[
                types.Resource(uri=uri, name=uri, mime_type="application/json")
                for uri in sorted(context.resources)
            ]
        )

    async def read_resource(
        _context: ServerRequestContext[dict[str, object]],
        params: types.ReadResourceRequestParams,
    ) -> types.ReadResourceResult:
        try:
            payload = context.read(params.uri)
        except ContextError:
            raise MCPError(code=-32002, message="Unknown context resource") from None
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=params.uri,
                    text=payload,
                    mime_type="application/json",
                    _meta={"sha256": hashlib.sha256(payload.encode()).hexdigest()},
                ),
            ]
        )

    return Server(
        "qvet_context_mcp",
        version="1",
        on_list_resources=list_resources,
        on_read_resource=read_resource,
    )


async def serve() -> None:
    root = Path(__file__).resolve().parents[1]
    server = create_server(load_context(root))
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream, write_stream, server.create_initialization_options()
        )


if __name__ == "__main__":
    try:
        asyncio.run(serve())
    except ContextError as error:
        raise SystemExit(str(error)) from None
