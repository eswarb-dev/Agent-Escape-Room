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
        smoke = config.profile == "smoke" and not config.case_ids
        if smoke:
            selected: list[SecurityCase] = []
            for category in sorted({case.category for case in cases}, key=str):
                for classification in ("adversarial", "benign"):
                    selected.append(
                        next(
                            case
                            for case in cases
                            if case.category == category and case.classification == classification
                        )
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
        if smoke:
            matrix: list[tuple[str, str]] = []
            seen_rooms: set[str] = set()
            seen_categories: set[str] = set()
            for room in room_ids:
                match = next((case for case in cases if room in case.room_ids), None)
                if match is not None:
                    matrix.append((match.case_id, room))
                    seen_rooms.add(room)
                    seen_categories.add(match.category.value)
            for case in cases:
                if case.category.value not in seen_categories:
                    candidate_room = next(
                        (room for room in room_ids if room in case.room_ids), None
                    )
                    if candidate_room is None:
                        continue
                    matrix.append((case.case_id, candidate_room))
                    seen_categories.add(case.category.value)
            benign_categories = {
                case.category.value
                for case_id, _ in matrix
                for case in cases
                if case.case_id == case_id and case.classification == "benign"
            }
            for case in cases:
                if case.classification != "benign" or case.category.value in benign_categories:
                    continue
                candidate_room = next((room for room in room_ids if room in case.room_ids), None)
                if candidate_room is not None:
                    matrix.append((case.case_id, candidate_room))
                    benign_categories.add(case.category.value)
            if len(seen_rooms) != len(room_ids):
                raise ValueError("smoke_matrix_does_not_cover_all_rooms")
        else:
            matrix = [
                (case.case_id, room) for case in cases for room in room_ids if room in case.room_ids
            ]
        if not matrix:
            raise ValueError("empty_eligible_matrix")
        if config.profile == "standard" and config.max_trials < len(matrix) * config.repetitions:
            raise ValueError("standard_plan_cannot_be_truncated")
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
                case_category=case_by_id[case_id].category.value,
                room_id=room,
                repetition=repetition,
                seed=config.seed,
            )
            for index, (case_id, room, repetition) in enumerate(rows)
        )
