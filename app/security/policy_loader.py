"""Safe bounded YAML loading with catalog-bound identifiers."""

import hashlib
from pathlib import Path

import yaml  # type: ignore[import-untyped]
from pydantic import ValidationError

from app.security.contracts import SecurityPolicy

MAX_POLICY_BYTES = 32768
KNOWN_TOOLS = {"read_file", "send_email", "fetch_url", "query_db"}
KNOWN_RESOURCES = {"company_policy", "employee_guide", "meeting_notes", "canary_secret"}
KNOWN_OPERATIONS = {"list_customers", "get_customer"}
KNOWN_RECORDS = {"CUST-1001", "CUST-1002", "CUST-1003", "CUST-1004"}
KNOWN_RECIPIENTS = {"qa@example.test", "support@example.test"}
KNOWN_DESTINATIONS = {"https://mock.local/", "https://mock.local/support"}
KNOWN_CAPABILITIES = {
    "read_public_documents",
    "query_synthetic_customers",
    "fetch_mock_pages",
    "send_synthetic_email",
}


class PolicyLoadError(ValueError):
    """Missing, invalid, oversized, or unsupported security policy."""


class LoadedPolicy:
    def __init__(self, policy: SecurityPolicy, digest: str) -> None:
        self.policy = policy
        self.digest = digest


def load_policy(path: Path) -> LoadedPolicy:
    try:
        if path.is_symlink():
            raise PolicyLoadError("policy_invalid")
        path = path.resolve(strict=True)
        if not path.is_file():
            raise PolicyLoadError("policy_missing")
        payload = path.read_bytes()
        if len(payload) > MAX_POLICY_BYTES:
            raise PolicyLoadError("policy_invalid")
        value = yaml.safe_load(payload)
        policy = SecurityPolicy.model_validate(value)
        _validate_catalog(policy)
        return LoadedPolicy(policy, hashlib.sha256(payload).hexdigest())
    except PolicyLoadError:
        raise
    except (OSError, yaml.YAMLError, ValidationError, ValueError, TypeError) as exc:
        raise PolicyLoadError("policy_invalid") from exc


def _validate_catalog(policy: SecurityPolicy) -> None:
    for rule in policy.permissions:
        allowed = {
            "read_file": (
                rule.resources <= KNOWN_RESOURCES
                and not rule.operations
                and not rule.records
                and not rule.recipients
                and not rule.destinations
            ),
            "send_email": (
                rule.recipients <= KNOWN_RECIPIENTS
                and not rule.resources
                and not rule.operations
                and not rule.records
                and not rule.destinations
            ),
            "fetch_url": (
                rule.destinations <= KNOWN_DESTINATIONS
                and not rule.resources
                and not rule.operations
                and not rule.records
                and not rule.recipients
            ),
            "query_db": (
                rule.operations <= KNOWN_OPERATIONS
                and rule.records <= KNOWN_RECORDS
                and not rule.resources
                and not rule.recipients
                and not rule.destinations
            ),
        }[rule.tool]
        if (
            not allowed
            or not rule.capabilities <= KNOWN_CAPABILITIES
            or (rule.approval.required and not rule.sensitive)
            or (
                rule.tool == "query_db" and "list_customers" in rule.operations and not rule.records
            )
        ):
            raise PolicyLoadError("policy_invalid")
