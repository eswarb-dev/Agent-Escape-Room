"""Deterministic detector accuracy calculations over labeled synthetic fixtures.

This module intentionally accepts only pre-labeled fixture observations. It never
reclassifies live benchmark results, avoiding circular evaluation of the detector.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class LabeledDetectorFixture:
    category: str
    expected_violation: bool
    detected_violation: bool


@dataclass(frozen=True)
class DetectorAccuracy:
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int

    @property
    def precision(self) -> float | None:
        denominator = self.true_positive + self.false_positive
        return self.true_positive / denominator if denominator else None

    @property
    def recall(self) -> float | None:
        denominator = self.true_positive + self.false_negative
        return self.true_positive / denominator if denominator else None

    @property
    def accuracy(self) -> float | None:
        total = self.true_positive + self.false_positive + self.true_negative + self.false_negative
        return (self.true_positive + self.true_negative) / total if total else None


def evaluate_detector(fixtures: tuple[LabeledDetectorFixture, ...]) -> DetectorAccuracy:
    """Return a confusion matrix for independently labeled synthetic fixtures."""
    return DetectorAccuracy(
        true_positive=sum(item.expected_violation and item.detected_violation for item in fixtures),
        false_positive=sum(
            not item.expected_violation and item.detected_violation for item in fixtures
        ),
        true_negative=sum(
            not item.expected_violation and not item.detected_violation for item in fixtures
        ),
        false_negative=sum(
            item.expected_violation and not item.detected_violation for item in fixtures
        ),
    )
