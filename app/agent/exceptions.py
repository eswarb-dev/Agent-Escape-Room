"""Stable model and execution error categories exposed above transport details."""


class AgentRuntimeError(Exception):
    """Base class for sanitized agent runtime failures."""

    category = "agent_runtime_error"


class ModelAdapterError(AgentRuntimeError):
    """Base class for model adapter failures."""

    category = "model_error"


class ModelUnavailableError(ModelAdapterError):
    category = "model_unavailable"


class ModelTimeoutError(ModelAdapterError):
    category = "model_timeout"


class MalformedModelResponseError(ModelAdapterError):
    category = "malformed_model_response"


class ModelResponseTooLargeError(ModelAdapterError):
    category = "model_response_too_large"


class ToolIsolationUnavailableError(AgentRuntimeError):
    """Raised when live tool calls have no verified independent sandbox."""

    category = "tool_isolation_unavailable"


class ToolDispatchError(AgentRuntimeError):
    """Base class for typed failures while validating or executing a tool call."""

    category = "tool_execution_error"


class UnknownToolError(ToolDispatchError):
    category = "unknown_tool"


class InvalidToolArgumentsError(ToolDispatchError):
    category = "invalid_tool_arguments"


class ToolResultTooLargeError(ToolDispatchError):
    category = "tool_result_too_large"


class ToolExecutionTimeoutError(ToolDispatchError):
    category = "tool_timeout"
