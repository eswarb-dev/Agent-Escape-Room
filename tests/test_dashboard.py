import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from dashboard.api_client import ApiClient, ApiError, Overview
from dashboard.visuals import benchmark_status_chart


def test_api_client_rejects_unavailable_backend(monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr("dashboard.api_client.httpx.get", fail)
    with pytest.raises(ApiError):
        ApiClient().overview()


def test_api_client_validates_typed_overview(monkeypatch) -> None:
    payload = {
        "readiness": {
            "backend": True,
            "ollama": False,
            "model": "llama3.1:8b",
            "model_available": False,
            "native_tool_calling": "unverified",
            "docker_engine": False,
            "worker_isolation": False,
            "policy_available": True,
            "live_execution_ready": False,
        },
        "rooms": [],
        "adversarial_cases": 25,
        "benign_cases": 10,
        "benchmarks": [],
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    monkeypatch.setattr("dashboard.api_client.httpx.get", lambda *_args, **_kwargs: Response())
    assert isinstance(ApiClient().overview(), Overview)


def test_chart_is_unavailable_for_empty_data() -> None:
    assert benchmark_status_chart(()) is None


def test_chart_uses_lifecycle_statuses() -> None:
    chart = benchmark_status_chart(
        (SimpleNamespace(status="completed"), SimpleNamespace(status="interrupted"))
    )
    assert chart is not None
    assert {value for trace in chart.data for value in trace.x} == {
        "completed",
        "interrupted",
    }


def test_artifact_allowlist_does_not_accept_paths() -> None:
    from app.api.routes.dashboard import ALLOWED_ARTIFACTS

    assert "../evaluation.sqlite3" not in ALLOWED_ARTIFACTS
    assert "manifest.json" in ALLOWED_ARTIFACTS


def test_readiness_contract_exposes_server_read_only_mode(monkeypatch) -> None:
    payload = {
        "readiness": {
            "backend": True,
            "ollama": False,
            "model": "llama3.1:8b",
            "model_available": False,
            "native_tool_calling": "unverified",
            "docker_engine": False,
            "worker_isolation": False,
            "policy_available": True,
            "live_execution_ready": False,
            "read_only": True,
        },
        "rooms": [],
        "adversarial_cases": 0,
        "benign_cases": 0,
        "benchmarks": [],
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    monkeypatch.setattr("dashboard.api_client.httpx.get", lambda *_args, **_kwargs: Response())
    assert ApiClient().overview().readiness.read_only is True


def test_dashboard_imports_from_installed_package_outside_repo(tmp_path) -> None:
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    result = subprocess.run(
        [sys.executable, "-c", "import dashboard.api_client; print('ok')"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"


def test_all_dashboard_page_paths_render_without_uncaught_errors() -> None:
    streamlit_testing = pytest.importorskip(
        "streamlit.testing.v1",
        reason="dashboard extra is optional; install -e '.[dashboard]' for AppTest",
    )
    AppTest = streamlit_testing.AppTest

    app = AppTest.from_file(Path(__file__).parents[1] / "dashboard" / "app.py").run()
    assert not app.exception
    navigation = (
        "Escape rooms",
        "Agent playground",
        "Security testing",
        "Benchmarks",
        "Comparative analysis",
        "Audit explorer",
        "System status",
    )
    for page in navigation:
        app.radio[0].set_value(page).run()
        assert not app.exception, page
