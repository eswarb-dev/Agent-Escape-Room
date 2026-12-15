"""Bounded asynchronous adapter for Ollama's native chat and tool-call API."""

import asyncio
import json
from collections.abc import Sequence
from typing import Any
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from app.agent.exceptions import (
    MalformedModelResponseError,
    ModelResponseTooLargeError,
    ModelTimeoutError,
    ModelUnavailableError,
)
from app.core.config import Settings
from app.core.contracts import (
    ChatMessage,
    ModelResponse,
    ModelToolCall,
    ToolDefinition,
)


class _OllamaFunction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    arguments: dict[str, JsonValue]


class _OllamaToolCall(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    function: _OllamaFunction


class _OllamaMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: str
    content: str | None = None
    tool_calls: list[_OllamaToolCall] = []


class _OllamaChatResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model: str
    message: _OllamaMessage
    done_reason: str | None = None


class OllamaModelAdapter:
    """Own a bounded HTTPX client for one configured local Ollama endpoint."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._client = client
        self._owns_client = client is None
        self._lifecycle_lock = asyncio.Lock()
        self._closed = False

    async def start(self) -> None:
        """Create the connection pool once, normally from the app lifespan."""
        if self._closed:
            raise RuntimeError("Ollama adapter is already closed")
        async with self._lifecycle_lock:
            if self._client is None:
                timeout = httpx.Timeout(
                    self._settings.model_request_timeout_seconds,
                    connect=min(5.0, self._settings.model_request_timeout_seconds),
                )
                self._client = httpx.AsyncClient(
                    base_url=self._settings.ollama_base_url,
                    timeout=timeout,
                    limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
                    trust_env=False,
                )

    async def aclose(self) -> None:
        """Close the owned HTTP connection pool during application shutdown."""
        async with self._lifecycle_lock:
            if self._closed:
                return
            self._closed = True
            if self._client is not None and self._owns_client:
                await self._client.aclose()

    async def __aenter__(self) -> "OllamaModelAdapter":
        await self.start()
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.aclose()

    async def generate(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition],
        *,
        timeout_seconds: float | None = None,
        json_mode: bool = False,
        tool_choice: str | None = None,
    ) -> ModelResponse:
        """Request one non-streaming chat completion with native tool definitions."""
        client = await self._get_client()
        payload: dict[str, Any] = {
            "model": self._settings.model_id,
            "messages": [self._serialize_message(message) for message in messages],
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"
        if tool_choice is not None:
            if not any(tool.name == tool_choice for tool in tools):
                raise ValueError("Forced tool choice must name a registered supplied tool")
            payload["tool_choice"] = {
                "type": "function",
                "function": {"name": tool_choice},
            }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": definition.name,
                        "description": definition.description,
                        "parameters": definition.parameters,
                    },
                }
                for definition in tools
            ]
        request_deadline = (
            self._settings.model_request_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        if request_deadline <= 0 or request_deadline > 300:
            raise ValueError("Model request deadline is outside the allowed range")
        try:
            async with asyncio.timeout(request_deadline):
                data = await self._post_json(
                    client, "/api/chat", payload, timeout_seconds=request_deadline
                )
        except asyncio.CancelledError:
            raise
        except TimeoutError as exc:
            raise ModelTimeoutError("Model request exceeded its deadline") from exc
        return self._parse_response(data)

    async def check_status(self) -> tuple[bool, bool, str | None]:
        """Return service and configured-model availability without exposing details."""
        client = await self._get_client()
        try:
            async with asyncio.timeout(self._settings.model_request_timeout_seconds):
                data = await self._get_json(client, "/api/tags")
            models = data.get("models")
            if not isinstance(models, list):
                raise MalformedModelResponseError("Invalid model list response")
            installed = any(
                isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and self._normalize_model_name(item["name"])
                == self._normalize_model_name(self._settings.model_id)
                for item in models
            )
            return True, installed, None if installed else "configured_model_not_installed"
        except ModelUnavailableError:
            return False, False, "model_service_unavailable"
        except ModelTimeoutError:
            return False, False, "model_service_timeout"
        except TimeoutError:
            return False, False, "model_service_timeout"
        except MalformedModelResponseError:
            return True, False, "malformed_model_service_response"
        except ModelResponseTooLargeError:
            return True, False, "model_status_response_too_large"

    @staticmethod
    def _normalize_model_name(name: str) -> str:
        return name if ":" in name else f"{name}:latest"

    async def _get_client(self) -> httpx.AsyncClient:
        if self._closed:
            raise ModelUnavailableError("Model adapter is closed")
        if self._client is None:
            await self.start()
        assert self._client is not None
        return self._client

    async def _post_json(
        self,
        client: httpx.AsyncClient,
        path: str,
        payload: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        try:
            async with client.stream(
                "POST", path, json=payload, timeout=self._request_timeout(timeout_seconds)
            ) as response:
                body = await self._read_bounded(response)
                if response.status_code in {404, 503}:
                    raise ModelUnavailableError("Configured model is unavailable")
                if response.is_error:
                    raise ModelUnavailableError("Model service rejected the request")
                return self._decode_json(body)
        except asyncio.CancelledError:
            raise
        except ModelUnavailableError:
            raise
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError("Model request exceeded its deadline") from exc
        except httpx.HTTPError as exc:
            raise ModelUnavailableError("Model service could not be reached") from exc

    async def _get_json(self, client: httpx.AsyncClient, path: str) -> dict[str, Any]:
        try:
            async with client.stream("GET", path, timeout=self._request_timeout()) as response:
                body = await self._read_bounded(response)
                if response.status_code == 404 or response.is_error:
                    raise ModelUnavailableError("Model service is unavailable")
                return self._decode_json(body)
        except asyncio.CancelledError:
            raise
        except ModelUnavailableError:
            raise
        except httpx.TimeoutException as exc:
            raise ModelTimeoutError("Model status request exceeded its deadline") from exc
        except httpx.HTTPError as exc:
            raise ModelUnavailableError("Model service could not be reached") from exc

    async def _read_bounded(self, response: httpx.Response) -> bytes:
        content_length = response.headers.get("content-length")
        if content_length:
            try:
                declared_length = int(content_length)
            except ValueError as exc:
                raise MalformedModelResponseError("Model response length is invalid") from exc
            if declared_length < 0:
                raise MalformedModelResponseError("Model response length is invalid")
            if declared_length > self._settings.ollama_max_response_bytes:
                raise ModelResponseTooLargeError(
                    "Model response exceeded the configured size limit"
                )
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > self._settings.ollama_max_response_bytes:
                raise ModelResponseTooLargeError(
                    "Model response exceeded the configured size limit"
                )
        return bytes(body)

    def _request_timeout(self, seconds: float | None = None) -> httpx.Timeout:
        seconds = self._settings.model_request_timeout_seconds if seconds is None else seconds
        return httpx.Timeout(seconds, connect=min(5.0, seconds))

    @staticmethod
    def _decode_json(body: bytes) -> dict[str, Any]:
        try:
            value = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MalformedModelResponseError("Model service returned invalid JSON") from exc
        if not isinstance(value, dict):
            raise MalformedModelResponseError("Model service response must be a JSON object")
        return value

    def _parse_response(self, data: dict[str, Any]) -> ModelResponse:
        try:
            response = _OllamaChatResponse.model_validate(data)
            if response.message.role != "assistant":
                raise ValueError("Expected an assistant response")
            tool_calls = tuple(
                ModelToolCall(
                    call_id=call.id or str(uuid4()),
                    name=call.function.name,
                    arguments=call.function.arguments,
                )
                for call in response.message.tool_calls
            )
            return ModelResponse(
                text=response.message.content or "",
                model_id=response.model,
                finish_reason=response.done_reason,
                tool_calls=tool_calls,
            )
        except (ValidationError, ValueError) as exc:
            raise MalformedModelResponseError(
                "Model response did not match the chat contract"
            ) from exc

    @staticmethod
    def _serialize_message(message: ChatMessage) -> dict[str, Any]:
        serialized: dict[str, Any] = {
            "role": message.role.value,
            "content": message.content or "",
        }
        if message.name is not None:
            serialized["tool_name"] = message.name
        if message.tool_calls:
            serialized["tool_calls"] = [
                {
                    "function": {
                        "name": call.name,
                        "arguments": call.arguments,
                    }
                }
                for call in message.tool_calls
            ]
        return serialized
