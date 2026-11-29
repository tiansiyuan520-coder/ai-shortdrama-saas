from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ALLOWED_SERVER_REFS = {"app.agent.mcp_test_server"}


def _text_content(result: Any) -> Any:
    items = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text is not None:
            items.append(text[:20_000])
        else:
            items.append(str(item)[:2_000])
    structured = getattr(result, "structuredContent", None)
    return {"content": items, "structured_content": structured}


async def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.server_ref not in ALLOWED_SERVER_REFS:
        return {
            "connected": False,
            "tools": [],
            "call_result": None,
            "error_code": "MCP_SERVER_NOT_ALLOWLISTED",
            "error_summary": "MCP Server 不在开发白名单",
        }
    allowed_tools = set(args.allowed_tools.split(",") if args.allowed_tools else [])
    backend_root = Path(__file__).resolve().parents[2]
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", args.server_ref],
        cwd=backend_root,
        env=None,
    )
    try:
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                discovered = await session.list_tools()
                tool_names = [tool.name for tool in discovered.tools]
                for tool_name in tool_names:
                    if allowed_tools and tool_name not in allowed_tools:
                        continue
                    if tool_name in {"echo_project", "server_info"}:
                        continue
                    return {
                        "connected": False,
                        "tools": tool_names,
                        "call_result": None,
                        "error_code": "MCP_TOOL_NOT_ALLOWLISTED",
                        "error_summary": "MCP 返回了未在映射白名单中的 Tool",
                    }
                call_result = None
                if args.call_tool:
                    if args.call_tool not in allowed_tools:
                        return {
                            "connected": False,
                            "tools": tool_names,
                            "call_result": None,
                            "error_code": "MCP_TOOL_CALL_DENIED",
                            "error_summary": "请求的 MCP Tool 未授权",
                        }
                    call_arguments = json.loads(args.arguments_json or "{}")
                    response = await session.call_tool(args.call_tool, call_arguments)
                    call_result = _text_content(response)
                return {
                    "connected": True,
                    "tools": tool_names,
                    "call_result": call_result,
                    "error_code": None,
                    "error_summary": None,
                }
    except Exception as exc:
        return {
            "connected": False,
            "tools": [],
            "call_result": None,
            "error_code": "MCP_CONNECTION_FAILED",
            "error_summary": f"MCP 连接或调用失败：{type(exc).__name__}",
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-ref", required=True)
    parser.add_argument("--allowed-tools", default="")
    parser.add_argument("--call-tool", default="")
    parser.add_argument("--arguments-json", default="{}")
    args = parser.parse_args()
    payload = asyncio.run(run(args))
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
