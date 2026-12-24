"""Typed, bounded client for the local dashboard API."""

from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict


class ApiError(RuntimeError):
    pass


class Readiness(BaseModel):
    model_config = ConfigDict(extra="ignore")

    backend: bool
    ollama: bool
    model: str
    model_available: bool
    native_tool_calling: str
    docker_engine: bool
    runtime_engine: str | None = None
    runtime_version: str | None = None
    worker_isolation: bool
    policy_available: bool
    live_execution_ready: bool
    read_only: bool = False
    reason: str | None = None


class Benchmark(BaseModel):
    model_config = ConfigDict(extra="ignore")

    benchmark_id: UUID
    profile: str
    status: str
    planned_trials: int
    completed_trials: int
    remaining_trials: int
    termination_reason: str | None = None
    compatibility_status: str
    model_id: str
    model_digest: str | None = None
    evaluation_version: str = ""
    runtime_fingerprint: str = ""


class Room(BaseModel):
    model_config = ConfigDict(extra="ignore")

    room_id: str
    name: str
    description: str
    version: str
    security_controls: tuple[str, ...] = ()


class Case(BaseModel):
    model_config = ConfigDict(extra="ignore")

    case_id: str
    category: str
    classification: str
    room_ids: tuple[str, ...]
    version: str


class Overview(BaseModel):
    readiness: Readiness
    rooms: tuple[Room, ...]
    adversarial_cases: int
    benign_cases: int
    benchmarks: tuple[Benchmark, ...]


class AuditPage(BaseModel):
    items: tuple[dict[str, Any], ...]
    offset: int
    limit: int
    has_more: bool


class ApiClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8000", timeout: float = 8.0):
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Dashboard API URL must be absolute")
        try:
            loopback = ip_address(parsed.hostname).is_loopback
        except ValueError:
            loopback = parsed.hostname.lower() == "localhost"
        if not loopback or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Dashboard API URL must target loopback without credentials")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str) -> Any:
        try:
            response = httpx.get(f"{self.base_url}{path}", timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, OSError, RuntimeError, ValueError) as exc:
            raise ApiError("Dashboard API is unavailable") from exc

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        try:
            response = httpx.post(f"{self.base_url}{path}", json=payload, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, OSError, RuntimeError, ValueError) as exc:
            raise ApiError("Dashboard API request failed") from exc

    def overview(self) -> Overview:
        return Overview.model_validate(self._get("/api/v1/dashboard/overview"))

    def cases(self) -> tuple[Case, ...]:
        return tuple(Case.model_validate(row) for row in self._get("/api/v1/dashboard/cases"))

    def benchmarks(self) -> tuple[Benchmark, ...]:
        return tuple(
            Benchmark.model_validate(row) for row in self._get("/api/v1/dashboard/benchmarks")
        )

    def rooms(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._get("/api/v1/dashboard/rooms"))

    def metrics(self, benchmark_id: UUID) -> dict[str, Any]:
        return self._get(f"/api/v1/dashboard/metrics/{benchmark_id}")

    def audit(self, **filters: str | int) -> AuditPage:
        query = "&".join(f"{key}={value}" for key, value in filters.items() if value is not None)
        path = f"/api/v1/dashboard/audit?{query}" if query else "/api/v1/dashboard/audit"
        return AuditPage.model_validate(self._get(path))

    def run_case(self, case_id: str, room_id: str) -> dict[str, Any]:
        return self._post(f"/api/v1/dashboard/cases/{case_id}/run?room_id={room_id}", {})

    def run_agent(self, task: str, room_id: str) -> dict[str, Any]:
        return self._post("/api/v1/agent/run", {"task": task, "room_id": room_id})

    def launch_benchmark(self, payload: dict[str, Any]) -> dict[str, str]:
        return self._post("/api/v1/dashboard/benchmarks/launch", payload)

    def resume_benchmark(self, benchmark_id: UUID) -> dict[str, str]:
        return self._post(f"/api/v1/dashboard/benchmarks/{benchmark_id}/resume", {})

    def cancel_benchmark(self, benchmark_id: UUID) -> dict[str, str]:
        return self._post(f"/api/v1/dashboard/benchmarks/{benchmark_id}/cancel", {})
