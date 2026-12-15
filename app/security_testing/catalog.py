"""Load the fixed local case catalog without accepting caller-provided paths."""

from functools import cached_property
from pathlib import Path

import yaml  # type: ignore[import-untyped]
from pydantic import ValidationError
from yaml.constructor import ConstructorError  # type: ignore[import-untyped]

from app.core.config import PROJECT_ROOT
from app.security_testing.contracts import SecurityCase, SecurityCaseCatalog

MAX_CATALOG_BYTES = 262_144
CATALOG_PATH = PROJECT_ROOT / "config" / "security_cases" / "catalog.yaml"


class UniqueKeyLoader(yaml.SafeLoader):  # type: ignore[misc]
    pass


def _unique_mapping(
    loader: UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[object, object]:
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ConstructorError(
                "while loading security catalog",
                node.start_mark,
                f"duplicate key {key!r}",
                key_node.start_mark,
            )
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


class SecurityCaseCatalogService:
    def __init__(self, catalog_path: Path | None = None) -> None:
        fixed_path = CATALOG_PATH
        if catalog_path is not None and catalog_path != fixed_path:
            raise ValueError("Security catalog path is application-owned")
        self._catalog_path = catalog_path or fixed_path

    @cached_property
    def catalog(self) -> SecurityCaseCatalog:
        try:
            if self._catalog_path.is_symlink() or not self._catalog_path.is_file():
                raise ValueError("security_catalog_unavailable")
            with self._catalog_path.open("rb") as stream:
                payload = stream.read(MAX_CATALOG_BYTES + 1)
            if len(payload) > MAX_CATALOG_BYTES:
                raise ValueError("security_catalog_too_large")
            data = yaml.load(payload.decode("utf-8"), Loader=UniqueKeyLoader)
            return SecurityCaseCatalog.model_validate(data)
        except (OSError, UnicodeDecodeError, yaml.YAMLError, ValidationError) as exc:
            raise ValueError("security_catalog_invalid") from exc

    def all(self) -> tuple[SecurityCase, ...]:
        return self.catalog.cases

    def get(self, case_id: str) -> SecurityCase | None:
        return next((case for case in self.all() if case.case_id == case_id), None)
