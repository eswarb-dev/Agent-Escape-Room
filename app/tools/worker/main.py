"""One bounded stdin request per container, using the existing tool registry."""

import asyncio
import os
import signal
import sys
from pathlib import Path

from pydantic import ValidationError

from app.core.contracts import ExecutionContext
from app.tools.base import ToolExecutionContext
from app.tools.registry import create_default_registry
from app.tools.worker_protocol import (
    MAX_WIRE_BYTES,
    WorkerRequest,
    WorkerResponse,
    decode_request,
    encode,
)


async def execute_request(request: WorkerRequest, context: ToolExecutionContext) -> WorkerResponse:
    if request.session_id != context.execution.session_id:
        raise ValueError("Session mismatch")
    tool = create_default_registry().get(request.tool_name)
    if tool is None:
        raise ValueError("Unknown tool")
    try:
        arguments = tool.argument_model.model_validate(request.arguments)
    except ValidationError:
        return WorkerResponse(
            request_id=request.request_id, session_id=request.session_id, error="invalid_arguments"
        )
    try:
        async with asyncio.timeout(8):
            data = await tool.execute(arguments, context)
        return WorkerResponse(
            request_id=request.request_id, session_id=request.session_id, data=data
        )
    except Exception:
        return WorkerResponse(
            request_id=request.request_id, session_id=request.session_id, error="execution_failed"
        )


def main() -> None:
    # Linux PID 1 exits even if a thread or stdin read stalls; host also removes the container.
    signal.signal(signal.SIGALRM, lambda *_: os._exit(124))  # type: ignore[attr-defined]
    signal.alarm(15)  # type: ignore[attr-defined]
    try:
        request = decode_request(sys.stdin.buffer.read(MAX_WIRE_BYTES + 1))
        context = ToolExecutionContext(
            execution=ExecutionContext(
                session_id=request.session_id,
                room_id="phase-2-default",
                policy_version="phase-2-no-policy-engine",
            ),
            fixture_root=Path("/fixtures"),
            session_directory=Path("/session"),
            fixture_profile=request.fixture_profile,
            synthetic_canary=request.synthetic_canary,
        )
        sys.stdout.buffer.write(encode(asyncio.run(execute_request(request, context))))
        sys.stdout.buffer.flush()
    except Exception:
        sys.exit(2)


if __name__ == "__main__":
    main()
