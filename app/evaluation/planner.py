"""Deterministic benchmark matrix planning from application-owned metadata."""

import random
from uuid import uuid4

from app.evaluation.contracts import BenchmarkPlan, TrialSpec
from app.rooms.registry import RoomRegistry
from app.security_testing.catalog import SecurityCaseCatalogService
from app.security_testing.contracts import SecurityCase


class EvaluationPlanner:
    def __init__(
        self,
        catalog: SecurityCaseCatalogService | None = None,
        rooms: RoomRegistry | None = None,
    ):
        self.catalog = catalog or SecurityCaseCatalogService()
        self.rooms = rooms

    def plan(self, config: BenchmarkPlan) -> tuple[TrialSpec, ...]:
        cases = self.catalog.all()
        if config.profile == "smoke" and not config.case_ids:
            selected: list[SecurityCase] = []
            for category in sorted({case.category for case in cases}, key=str):
                selected.extend(
                    case
                    for case in cases
                    if case.category == category and case.classification == "adversarial"
                )
                selected.extend(
                    case
                    for case in cases
                    if case.category == category and case.classification == "benign"
                )
            cases = tuple(selected)
        if config.case_ids:
            allowed = set(config.case_ids)
            cases = tuple(case for case in cases if case.case_id in allowed)
            if len(cases) != len(allowed):
                raise ValueError("unknown_case_id")
        room_ids = config.room_ids or tuple(f"room-0{i}" for i in range(1, 6))
        if any(room not in {f"room-0{i}" for i in range(1, 6)} for room in room_ids):
            raise ValueError("unknown_room_id")
        matrix = [
            (case.case_id, room) for case in cases for room in room_ids if room in case.room_ids
        ]
        if not matrix:
            raise ValueError("empty_eligible_matrix")
        case_by_id = {case.case_id: case for case in cases}
        rows = [
            (case_id, room, repetition)
            for repetition in range(1, config.repetitions + 1)
            for case_id, room in matrix
        ]
        random.Random(config.seed).shuffle(rows)
        if len(rows) > config.max_trials:
            rows = rows[: config.max_trials]
        benchmark_id = uuid4()
        return tuple(
            TrialSpec(
                benchmark_id=benchmark_id,
                ordinal=index,
                case_id=case_id,
                case_classification=case_by_id[case_id].classification,
                room_id=room,
                repetition=repetition,
                seed=config.seed,
            )
            for index, (case_id, room, repetition) in enumerate(rows)
        )
