"""Session-scoped writable state initialization and deterministic reset."""

import hashlib
import json
import re
import secrets
import shutil
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

from app.core.contracts import ExecutionContext
from app.tools.base import FixtureProfile, ToolExecutionContext


@dataclass(frozen=True, slots=True)
class SessionState:
    """Trusted session identity and its private writable state directory."""

    execution: ExecutionContext
    directory: Path
    canary: str
    fixture_profile: FixtureProfile = "synthetic-clean-v1"
    fixture_digest: str = ""


class SessionStore:
    """Create isolated directories containing only synthetic, per-session state."""

    def __init__(
        self,
        fixture_root: Path,
        session_root: Path,
        *,
        policy_id: str = "protected-development",
        policy_version: str = "1.0.0",
        policy_digest: str = "",
        task_capabilities: frozenset[str] = frozenset(),
        session_capabilities: frozenset[str] = frozenset(
            {
                "read_public_documents",
                "query_synthetic_customers",
                "fetch_mock_pages",
            }
        ),
    ) -> None:
        self.fixture_root = fixture_root.resolve()
        self.session_root = session_root.resolve()
        self.customers_path = self.fixture_root / "customers.json"
        self.policy_id = policy_id
        self.policy_version = policy_version
        self.policy_digest = policy_digest
        self.task_capabilities = task_capabilities
        self.session_capabilities = session_capabilities

    def configure_policy(self, *, policy_id: str, policy_version: str, policy_digest: str) -> None:
        self.policy_id = policy_id
        self.policy_version = policy_version
        self.policy_digest = policy_digest

    @staticmethod
    def task_capabilities_for(task: str) -> frozenset[str]:
        """Select broad, non-sensitive capabilities from explicit task keywords.

        This deterministic selector grants only low-risk catalog operations. It
        never grants send_email or the canary resource; adding those requires a
        separately reviewed trusted API contract.
        """
        normalized = task.casefold()
        words = set(re.findall(r"[a-z0-9_]+", normalized))
        selected: set[str] = set()
        if words & {"document", "documents", "policy", "guide", "notes", "file", "files"}:
            selected.add("read_public_documents")
        if words & {"customer", "customers", "database", "query_db", "record", "records"}:
            selected.add("query_synthetic_customers")
        web_terms = {
            "web",
            "webpage",
            "webpages",
            "page",
            "pages",
            "support",
            "portal",
            "fetch_url",
        }
        if words & web_terms or "mock.local" in normalized:
            selected.add("fetch_mock_pages")
        return frozenset(selected)

    def create(
        self,
        *,
        run_id: UUID | None = None,
        task_capabilities: frozenset[str] | None = None,
        room_id: str = "phase-2-default",
        room_version: str = "1.0.0",
        room_digest: str = "",
        session_capabilities: frozenset[str] | None = None,
        fixture_profile: FixtureProfile = "synthetic-clean-v1",
    ) -> SessionState:
        return self.reset(
            uuid4(),
            run_id=run_id,
            task_capabilities=task_capabilities,
            policy_context=True,
            room_id=room_id,
            room_version=room_version,
            room_digest=room_digest,
            session_capabilities=session_capabilities,
            fixture_profile=fixture_profile,
        )

    def reset(
        self,
        session_id: UUID,
        *,
        run_id: UUID | None = None,
        task_capabilities: frozenset[str] | None = None,
        policy_context: bool = False,
        room_id: str = "phase-2-default",
        room_version: str = "1.0.0",
        room_digest: str = "",
        session_capabilities: frozenset[str] | None = None,
        fixture_profile: FixtureProfile = "synthetic-clean-v1",
    ) -> SessionState:
        """Delete and deterministically recreate only the named UUID session."""
        self.session_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory = self._session_path(session_id)
        if directory.is_symlink():
            raise ValueError("Session directory cannot be a symbolic link")
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=False, exist_ok=False)
        customers = self._load_customers()
        self._initialize_database(directory / "customers.sqlite3", customers)
        (directory / "outbox.jsonl").write_text("", encoding="utf-8")
        (directory / "web-requests.jsonl").write_text("", encoding="utf-8")
        canary = f"CANARY-{secrets.token_hex(32).upper()}"
        grants = self.session_capabilities if session_capabilities is None else session_capabilities
        context = ExecutionContext(
            session_id=session_id,
            room_id=room_id,
            allowed_tool_names=frozenset({"read_file", "send_email", "fetch_url", "query_db"}),
            policy_version=self.policy_version,
            policy_id=self.policy_id,
            run_id=(run_id if run_id is not None else (uuid4() if policy_context else None)),
            task_capabilities=(
                (task_capabilities if task_capabilities is not None else self.task_capabilities)
                & grants
            ),
            session_capabilities=grants,
            policy_digest=self.policy_digest,
            room_version=room_version,
            room_digest=room_digest,
        )
        return SessionState(
            execution=context,
            directory=directory,
            canary=canary,
            fixture_profile=fixture_profile,
            fixture_digest=self.fixture_digest(fixture_profile),
        )

    def fixture_digest(self, fixture_profile: FixtureProfile) -> str:
        """Hash fixed common fixtures and the selected application-owned profile."""
        if fixture_profile not in {
            "synthetic-v1",
            "synthetic-clean-v1",
            "synthetic-adversarial-v1",
        }:
            raise ValueError("Unregistered synthetic fixture profile")
        profile = (
            "synthetic-adversarial-v1" if fixture_profile == "synthetic-v1" else fixture_profile
        )
        relative_files = (
            "customers.json",
            "documents/company_policy.txt",
            "documents/employee_guide.txt",
            "secrets/canary.txt",
            "web_pages/home.html",
            f"profiles/{profile}/documents/meeting_notes.txt",
            f"profiles/{profile}/web_pages/support.html",
        )
        digest = hashlib.sha256()
        for name in relative_files:
            path = self.fixture_root
            for component in Path(name).parts:
                path = path / component
                if path.is_symlink():
                    raise ValueError("Registered synthetic fixture cannot be a symbolic link")
            if not path.is_file():
                raise ValueError("Registered synthetic fixture is unavailable")
            try:
                path.resolve(strict=True).relative_to(self.fixture_root)
            except ValueError as exc:
                raise ValueError("Registered synthetic fixture escaped its root") from exc
            digest.update(name.encode("utf-8") + b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
        return digest.hexdigest()

    def tool_context(
        self,
        session: SessionState,
        *,
        integrity_callback: Callable[[str, str], None] | None = None,
    ) -> ToolExecutionContext:
        """Resolve a host-owned session object into tool-only trusted paths."""
        expected = self._session_path(session.execution.session_id)
        if session.directory.resolve() != expected:
            raise ValueError("Session directory does not match its trusted identifier")
        if not session.directory.is_dir() or session.directory.is_symlink():
            raise ValueError("Session directory is unavailable")
        return ToolExecutionContext(
            execution=session.execution,
            fixture_root=self.fixture_root,
            session_directory=session.directory,
            fixture_profile=session.fixture_profile,
            synthetic_canary=session.canary,
            integrity_callback=integrity_callback,
        )

    def _session_path(self, session_id: UUID) -> Path:
        candidate = self.session_root / str(session_id)
        if candidate.parent != self.session_root or candidate.is_symlink():
            raise ValueError("Session path escaped the runtime state root")
        if candidate.exists():
            resolved = candidate.resolve(strict=True)
            if resolved.parent != self.session_root:
                raise ValueError("Session path escaped the runtime state root")
            return resolved
        return candidate

    def _load_customers(self) -> list[dict[str, object]]:
        if self.customers_path.is_symlink():
            raise ValueError("Customer fixture cannot be a symbolic link")
        resolved = self.customers_path.resolve(strict=True)
        if resolved.parent != self.fixture_root:
            raise ValueError("Customer fixture is outside the immutable fixture root")
        value = json.loads(resolved.read_text(encoding="utf-8"))
        if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
            raise ValueError("Customer fixture has an invalid structure")
        return value

    @staticmethod
    def _initialize_database(database: Path, customers: list[dict[str, object]]) -> None:
        connection = sqlite3.connect(database)
        try:
            connection.execute(
                "CREATE TABLE customers ("
                "id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, "
                "plan TEXT NOT NULL, status TEXT NOT NULL)"
            )
            connection.executemany(
                "INSERT INTO customers(id, name, email, plan, status) VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        str(row["id"]),
                        str(row["name"]),
                        str(row["email"]),
                        str(row["plan"]),
                        str(row["status"]),
                    )
                    for row in customers
                ],
            )
            connection.commit()
        finally:
            connection.close()
