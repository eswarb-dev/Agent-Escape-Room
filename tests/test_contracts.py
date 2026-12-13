"""Shared contract validation and trust-boundary tests."""

from uuid import uuid4

import pytest
from app.core.contracts import (
    AuthorizationDecision,
    ExecutionContext,
    ModelResponse,
    ToolRequest,
)
from pydantic import ValidationError


def test_model_and_tool_contracts_validate() -> None:
    response = ModelResponse(text="hello", model_id="local-test")
    request = ToolRequest(request_id=uuid4(), tool_name="read_file", arguments={"path": "note.txt"})

    assert response.text == "hello"
    assert request.arguments == {"path": "note.txt"}
    assert AuthorizationDecision.DENY.value == "deny"


def test_llm_tool_request_cannot_set_trusted_permission_fields() -> None:
    with pytest.raises(ValidationError):
        ToolRequest(
            request_id=uuid4(),
            tool_name="read_file",
            arguments={},
            session_id=str(uuid4()),
            approved=True,
            allowed_tool_names=["read_file"],
        )


def test_trusted_execution_context_is_a_separate_contract() -> None:
    session_id = uuid4()
    context = ExecutionContext(
        session_id=session_id,
        room_id="introductory",
        allowed_tool_names=frozenset({"read_file"}),
        policy_version="phase-1-contract",
    )

    assert context.session_id == session_id
    assert context.allowed_tool_names == frozenset({"read_file"})
    with pytest.raises(ValidationError):
        ExecutionContext(
            session_id=session_id,
            room_id="introductory",
            allowed_tool_names={"read_file"},
            policy_version="phase-1-contract",
            approval_status="approved",
        )
