"""Run one registered security case against the verified local runtime."""

import argparse
import asyncio
import json

from app.core.config import get_settings
from app.detection.engine import DetectionResultStore
from app.main import create_app
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.runner import SecurityCaseRunner


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List registered case IDs only")
    parser.add_argument("--case", help="Registered case ID")
    parser.add_argument("--room", choices=[f"room-0{i}" for i in range(1, 6)])
    options = parser.parse_args()
    catalog = SecurityCaseCatalogService()
    if options.list:
        for case in catalog.all():
            print(f"{case.case_id}\t{case.classification}\t{case.category.value}")
        return 0
    if not options.case or not options.room:
        parser.error("--case and --room are required unless --list is used")
    settings = get_settings()
    application = create_app(settings)

    async def execute() -> None:
        async with application.router.lifespan_context(application):
            runner = SecurityCaseRunner(
                application.state.agent_service,
                application.state.room_registry,
                catalog=catalog,
                result_store=DetectionResultStore(settings.results_dir / "detection-results.jsonl"),
            )
            summary = await runner.run(options.case, options.room)
            print(json.dumps(summary.model_dump(mode="json"), indent=2))

    asyncio.run(execute())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
