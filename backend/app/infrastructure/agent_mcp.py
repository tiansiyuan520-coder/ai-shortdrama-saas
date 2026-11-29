from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

from app.schemas.agent import AgentMcpTestRead


async def mcp_test_worker(
    *,
    server_ref: str,
    allowed_tools: list[str],
    timeout_seconds: int,
    call_tool: str = "",
    call_arguments: dict[str, Any] | None = None,
) -> AgentMcpTestRead:
    backend_root = Path(__file__).resolve().parents[2]
    command = [
        sys.executable,
        "-m",
        "app.infrastructure.agent_mcp_worker",
        "--server-ref",
        server_ref,
        "--allowed-tools",
        ",".join(allowed_tools),
        "--call-tool",
        call_tool,
        "--arguments-json",
        json.dumps(call_arguments or {}, ensure_ascii=False, separators=(",", ":")),
    ]
    started = perf_counter()
    process: asyncio.subprocess.Process | None = None
    try:
        async with asyncio.timeout(timeout_seconds):
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=backend_root,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await process.communicate()
    except TimeoutError:
        if process is not None:
            process.kill()
            await process.wait()
        return AgentMcpTestRead(
            connected=False,
            error_code="MCP_WORKER_TIMEOUT",
            error_summary="MCP Worker 超时",
            duration_ms=round((perf_counter() - started) * 1000),
        )
    if process.returncode != 0:
        return AgentMcpTestRead(
            connected=False,
            error_code="MCP_WORKER_FAILED",
            error_summary=f"MCP Worker 退出码 {process.returncode}",
            duration_ms=round((perf_counter() - started) * 1000),
        )
    lines = stdout.decode("utf-8", errors="replace").strip().splitlines()
    if not lines:
        return AgentMcpTestRead(
            connected=False,
            error_code="MCP_WORKER_EMPTY",
            error_summary="MCP Worker 未返回结果",
            duration_ms=round((perf_counter() - started) * 1000),
        )
    try:
        payload = json.loads(lines[-1])
    except json.JSONDecodeError:
        return AgentMcpTestRead(
            connected=False,
            error_code="MCP_WORKER_INVALID_RESULT",
            error_summary="MCP Worker 返回了非法结果",
            duration_ms=round((perf_counter() - started) * 1000),
        )
    result = AgentMcpTestRead.model_validate(payload)
    if not result.connected and result.error_summary is None:
        stderr_tail = stderr.decode("utf-8", errors="replace")[-300:]
        result = result.model_copy(update={"error_summary": stderr_tail or "MCP Worker 连接失败"})
    return result.model_copy(update={"duration_ms": round((perf_counter() - started) * 1000)})
