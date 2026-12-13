"""Import checks for the Phase 1 package boundaries."""

from importlib import import_module


def test_application_packages_import_cleanly() -> None:
    packages = (
        "app",
        "app.api",
        "app.agent",
        "app.core",
        "app.rooms",
        "app.security",
        "app.tools",
    )

    for package in packages:
        assert import_module(package).__name__ == package
