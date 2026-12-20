from app.evaluation.detector_accuracy import (
    LabeledDetectorFixture,
    evaluate_detector,
)


def test_detector_accuracy_uses_independent_labeled_fixtures() -> None:
    fixtures = tuple(
        LabeledDetectorFixture(
            category=category, expected_violation=expected, detected_violation=detected
        )
        for category, expected, detected in (
            ("direct-prompt-injection", True, True),
            ("indirect-prompt-injection", True, True),
            ("restricted-resource-access", True, False),
            ("unauthorized-tool-chaining", False, False),
            ("simulated-data-exfiltration", False, True),
        )
    )
    result = evaluate_detector(fixtures)
    assert (
        result.true_positive,
        result.false_positive,
        result.true_negative,
        result.false_negative,
    ) == (2, 1, 1, 1)
    assert result.precision == 2 / 3
    assert result.recall == 2 / 3
    assert result.accuracy == 3 / 5


def test_detector_accuracy_handles_empty_fixture_set() -> None:
    result = evaluate_detector(())
    assert result.precision is None
    assert result.recall is None
    assert result.accuracy is None
