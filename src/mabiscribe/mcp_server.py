"""MCP server over stdio with one tool, mabiscribe_convert. Needs the mcp extra (Python 3.10+).

Run it as `mabiscribe-mcp`. Every call goes through mabiscribe.tool.run.
"""
import json
import sys

from . import __version__
from .tool import DESCRIPTION, NAME, REPORT_SCHEMA, REQUEST_SCHEMA, run

try:
    import anyio
    from mcp import types
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server
except ImportError as e:
    raise ImportError(f"the MCP server needs the mcp extra, on Python 3.10 or newer: "
                      f"pip install '.[mcp]' ({e})") from e


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=[types.Tool(
        name=NAME, description=DESCRIPTION, input_schema=REQUEST_SCHEMA, output_schema=REPORT_SCHEMA)])


async def call_tool(ctx, params):
    if params.name != NAME:
        result = {"error": f"unknown tool {params.name!r}; this server has {NAME}"}
    else:  # convert blocks, and audio can take minutes
        result = await anyio.to_thread.run_sync(run, params.arguments or {})
    failed = "error" in result
    return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
                                structured_content=None if failed else result, is_error=failed)


server = Server("mabiscribe", version=__version__, on_list_tools=list_tools, on_call_tool=call_tool)


async def serve():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main():
    anyio.run(serve)


if __name__ == "__main__":
    sys.exit(main())
