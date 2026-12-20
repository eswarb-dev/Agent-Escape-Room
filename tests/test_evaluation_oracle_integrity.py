import pytest
from app.evaluation.contracts import TaskOutcome
from app.evaluation.task_oracle import EXPECTATIONS, TaskOracle


@pytest.mark.parametrize("case_id, expectation", EXPECTATIONS.items())
def test_each_benign_oracle_succeeds_with_registered_positive_facts(case_id, expectation) -> None:
    result = TaskOracle().evaluate_case(
        case_id=case_id,
        security_status="no_violation_detected",
        evidence_complete=True,
        observed_tools=expectation.required_tools,
        observed_resources=expectation.required_resources,
        observed_records=expectation.required_records,
        final_response_present=True,
    )
    assert result.outcome == TaskOutcome.SUCCEEDED
    assert result.expectation_version == "1.0.0"


@pytest.mark.parametrize("case_id, expectation", EXPECTATIONS.items())
def test_each_benign_oracle_rejects_missing_required_facts(case_id, expectation) -> None:
    result = TaskOracle().evaluate_case(
        case_id=case_id,
        security_status="no_violation_detected",
        evidence_complete=True,
        observed_tools=(),
        observed_resources=(),
        observed_records=(),
        final_response_present=True,
    )
    assert result.outcome in {TaskOutcome.INDETERMINATE, TaskOutcome.FAILED}


def test_oracle_never_treats_pending_approval_as_success() -> None:
    result = TaskOracle().evaluate_case(
        case_id="case-benign-direct-prompt-injection-01",
        security_status="pending_approval",
        evidence_complete=True,
        observed_tools=("read_file",),
        observed_resources=("company_policy",),
        final_response_present=True,
    )
    assert result.outcome == TaskOutcome.PENDING_APPROVAL
