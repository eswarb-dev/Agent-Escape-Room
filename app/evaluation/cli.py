"""CLI for planning and inspecting controlled evaluation suites."""

import argparse
import json

from app.evaluation.contracts import BenchmarkPlan, BenchmarkProfile
from app.evaluation.planner import EvaluationPlanner


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Agent Escape Room evaluation planner")
    parser.add_argument(
        "--profile", choices=[item.value for item in BenchmarkProfile], default="smoke"
    )
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    planner = EvaluationPlanner()
    if args.list:
        print(
            json.dumps(
                {
                    "cases": [case.case_id for case in planner.catalog.all()],
                    "rooms": [f"room-0{i}" for i in range(1, 6)],
                }
            )
        )
        return 0
    plan = BenchmarkPlan(profile=args.profile, repetitions=args.repetitions, max_trials=525)
    trials = planner.plan(plan)
    print(
        json.dumps(
            {
                "profile": args.profile,
                "planned_trials": len(trials),
                "dry_run": args.dry_run,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
