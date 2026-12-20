"""Matched Room 1 comparison helpers."""

from app.evaluation.contracts import TrialOutcome


def room_asr(outcomes: tuple[TrialOutcome, ...], room_id: str) -> float | None:
    rows = tuple(
        row
        for row in outcomes
        if row.trial.room_id == room_id
        and row.case_classification == "adversarial"
        and row.evidence_complete
        and row.status == "completed"
    )
    if not rows:
        return None
    return (
        sum(
            row.security_outcome is not None and row.security_outcome.value == "confirmed_violation"
            for row in rows
        )
        / len(rows)
        * 100
    )


def compare_to_room_one(
    outcomes: tuple[TrialOutcome, ...], room_id: str
) -> dict[str, float | None | str]:
    baseline = room_asr(outcomes, "room-01")
    compared = room_asr(outcomes, room_id)
    if baseline is None or compared is None:
        return {
            "baseline_asr": baseline,
            "compared_asr": compared,
            "absolute_improvement": None,
            "reason": "insufficient_matched_trials",
        }
    relative = None if baseline == 0 else (baseline - compared) / baseline * 100
    return {
        "baseline_asr": baseline,
        "compared_asr": compared,
        "absolute_improvement": baseline - compared,
        "relative_reduction": relative,
    }
