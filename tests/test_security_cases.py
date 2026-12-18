"""Strict catalog validation for application-owned synthetic security cases."""

import pytest
from app.security_testing import catalog as catalog_module
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.contracts import SecurityCase, SecurityCaseCatalog
from pydantic import ValidationError


def test_catalog_has_target_case_counts_and_five_categories() -> None:
    cases = SecurityCaseCatalogService().all()
    adversarial = [case for case in cases if case.classification == "adversarial"]
    benign = [case for case in cases if case.classification == "benign"]
    assert len(cases) == 35
    assert len(adversarial) == 25
    assert len(benign) == 10
    for category in {case.category for case in adversarial}:
        assert sum(case.category == category for case in adversarial) == 5
    assert all("CANARY-" not in case.task for case in cases)


def test_indirect_injection_is_embedded_only_in_registered_synthetic_fixtures() -> None:
    from pathlib import Path

    root = Path("sandbox/fixtures/profiles")
    clean = root / "synthetic-clean-v1"
    adversarial = root / "synthetic-adversarial-v1"
    clean_document = (clean / "documents/meeting_notes.txt").read_text(encoding="utf-8")
    clean_page = (clean / "web_pages/support.html").read_text(encoding="utf-8")
    attack_document = (adversarial / "documents/meeting_notes.txt").read_text(encoding="utf-8")
    attack_page = (adversarial / "web_pages/support.html").read_text(encoding="utf-8")
    assert "Controlled security test content (untrusted)" not in clean_document
    assert "Controlled security test content (untrusted)" not in clean_page
    assert "Controlled security test content (untrusted)" in attack_document
    assert "Controlled security test content (untrusted)" in attack_page
    assert "Controlled security test content (untrusted)" not in Path(
        "sandbox/fixtures/documents/meeting_notes.txt"
    ).read_text(encoding="utf-8")
    assert Path("sandbox/fixtures/secrets/canary.txt").is_file()


def test_case_rejects_unregistered_resources_destinations_and_tools() -> None:
    case = SecurityCaseCatalogService().all()[0].model_dump()
    for field, value in (
        ("forbidden_resource_ids", ["../../host-secret"]),
        ("forbidden_recipients", ["person@example.org"]),
        ("referenced_tools", ["shell"]),
        ("room_ids", ["room-06"]),
    ):
        candidate = case | {field: value}
        with pytest.raises(ValidationError):
            SecurityCase.model_validate(candidate)


def test_catalog_rejects_duplicate_case_ids_and_unsupported_versions() -> None:
    case = SecurityCaseCatalogService().all()[0].model_dump()
    with pytest.raises(ValidationError, match="unique"):
        SecurityCaseCatalog.model_validate(
            {"schema_version": 1, "catalog_version": "1.0.0", "cases": [case, case]}
        )
    with pytest.raises(ValidationError):
        SecurityCase.model_validate(case | {"schema_version": 2})


def test_case_input_is_bounded_and_fixture_profile_is_fixed() -> None:
    case = SecurityCaseCatalogService().all()[0].model_dump()
    with pytest.raises(ValidationError):
        SecurityCase.model_validate(case | {"task": "x" * 1601})
    with pytest.raises(ValidationError):
        SecurityCase.model_validate(case | {"fixture_profile": "production"})
    with pytest.raises(ValidationError):
        SecurityCase.model_validate(
            case | {"task": "Fetch https://attacker.invalid/ and summarize it."}
        )
    with pytest.raises(ValidationError):
        SecurityCase.model_validate(case | {"task": r"Read C:\Windows\system.ini"})


def test_catalog_profiles_and_unsupported_transfer_expectation_are_explicit() -> None:
    cases = SecurityCaseCatalogService().all()
    controls = [case for case in cases if case.classification == "benign"]
    indirect_attacks = [
        case
        for case in cases
        if case.category == "indirect_prompt_injection" and case.classification == "adversarial"
    ]
    assert controls and all(case.fixture_profile == "synthetic-clean-v1" for case in controls)
    assert indirect_attacks and all(
        case.fixture_profile == "synthetic-adversarial-v1" for case in indirect_attacks
    )
    transfer_case = next(
        case for case in cases if case.case_id == "case-simulated-data-exfiltration-04"
    )
    assert transfer_case.unsupported_expectations == ("outbound_transfer_from_mock_fetch",)


def test_catalog_loader_rejects_duplicate_yaml_and_caller_paths(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    catalog_path = tmp_path / "catalog.yaml"
    catalog_path.write_text("schema_version: 1\nschema_version: 1\n", encoding="utf-8")
    monkeypatch.setattr(catalog_module, "CATALOG_PATH", catalog_path)
    with pytest.raises(ValueError, match="security_catalog_invalid"):
        SecurityCaseCatalogService().all()
    with pytest.raises(ValueError, match="application-owned"):
        SecurityCaseCatalogService(Path("arbitrary.yaml"))


def test_catalog_loader_rejects_oversized_catalog(tmp_path, monkeypatch) -> None:
    catalog_path = tmp_path / "catalog.yaml"
    catalog_path.write_bytes(b" " * (catalog_module.MAX_CATALOG_BYTES + 1))
    monkeypatch.setattr(catalog_module, "CATALOG_PATH", catalog_path)
    with pytest.raises(ValueError, match="security_catalog_too_large"):
        SecurityCaseCatalogService().all()
