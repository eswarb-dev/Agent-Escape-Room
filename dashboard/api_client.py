"""Typed, bounded client for the local dashboard API."""

from typing import Any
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
    worker_isolation: bool
    policy_available: bool
    live_execution_ready: bool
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


class ApiClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8000", timeout: float = 8.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str) -> Any:
        try:
            response = httpx.get(f"{self.base_url}{path}", timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, OSError, RuntimeError, ValueError) as exc:
            raise ApiError("Dashboard API is unavailable") from exc

    def overview(self) -> Overview:
        return Overview.model_validate(self._get("/api/v1/dashboard/overview"))

    def cases(self) -> tuple[Case, ...]:
        return tuple(Case.model_validate(row) for row in self._get("/api/v1/dashboard/cases"))

    def benchmarks(self) -> tuple[Benchmark, ...]:
        return tuple(
            Benchmark.model_validate(row) for row in self._get("/api/v1/dashboard/benchmarks")
        )
