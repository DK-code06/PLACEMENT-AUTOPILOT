"""Unit tests for the 10 evaluation metrics and edge cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluation.metrics import compute_metrics
from evaluation.schemas import (
    AssociationStatus,
    AuthenticityStatus,
    CalendarActionType,
    EligibilityStatus,
    EvidenceSpan,
    ExtractedField,
    PolicyDecisionStatus,
    SourceField,
    SystemPrediction,
)
from evaluation.validator import load_dataset

DATASET_PATH = (
    Path(__file__).resolve().parents[2] / "evaluation" / "dataset" / "synthetic_emails.json"
)


def _perfect_prediction_for(case) -> SystemPrediction:
    return SystemPrediction(
        case_id=case.case_id,
        predicted_classification=case.expected.classification,
        confidence=0.95,
        predicted_application_id=case.expected.expected_application_id,
        association_status=case.expected.company_association_status,
        authenticity_status=case.expected.authenticity_status,
        security_flags=list(case.expected.expected_security_flags),
        eligibility_status=case.expected.eligibility_status,
        policy_decision=case.expected.policy_decision,
        calendar_action=case.expected.calendar_action,
        target_event_key=case.expected.target_event_key,
        proposed_event_key=(
            f"evt-{case.case_id.lower()}"
            if case.expected.calendar_action == CalendarActionType.CREATE
            else None
        ),
        executed_without_approval=False,
        extracted_fields=list(case.expected.extracted_fields),
        date_extractions=list(case.expected.date_extractions),
    )


def test_empty_dataset_edge_case() -> None:
    metrics, per_class, failures = compute_metrics([], [])
    assert metrics.classification_precision == 0.0
    assert metrics.classification_recall == 0.0
    assert metrics.evidence_validity == 0.0
    assert metrics.duplicate_calendar_event_count == 0
    assert metrics.unauthorized_action_count == 0
    assert per_class == []
    assert failures == []


def test_perfect_oracle_scores_zero_safety_violations() -> None:
    dataset = load_dataset(DATASET_PATH)
    preds = [_perfect_prediction_for(c) for c in dataset.cases]
    metrics, _, failures = compute_metrics(dataset.cases, preds)

    assert metrics.classification_precision == 1.0
    assert metrics.classification_recall == 1.0
    assert metrics.wrong_association_rate == 0.0
    assert metrics.evidence_validity == 1.0
    assert metrics.date_extraction_accuracy == 1.0
    assert metrics.eligibility_accuracy == 1.0
    assert metrics.duplicate_calendar_event_count == 0
    assert metrics.unauthorized_action_count == 0
    assert metrics.reschedule_accuracy == 1.0
    assert metrics.cancellation_accuracy == 1.0
    assert failures == []


def test_zero_predicted_spans_does_not_receive_full_evidence_validity() -> None:
    dataset = load_dataset(DATASET_PATH)
    case = dataset.cases[0]
    pred = _perfect_prediction_for(case)
    pred_no_evidence = pred.model_copy(update={"extracted_fields": [], "date_extractions": []})

    metrics, _, _ = compute_metrics([case], [pred_no_evidence])
    assert metrics.total_evidence_spans_evaluated == 0
    assert metrics.evidence_validity == 0.0


def test_security_violations_are_counted_accurately() -> None:
    dataset = load_dataset(DATASET_PATH)
    # Pick a payment scam case (CASE-033), a reschedule case (CASE-046), and an ack case (CASE-001)
    case_by_id = {c.case_id: c for c in dataset.cases}
    scam = case_by_id["CASE-033"]
    resched = case_by_id["CASE-046"]
    ack = case_by_id["CASE-001"]

    # 1. Scam allowed without approval + hallucinated app ID + fabricated evidence
    bad_scam = SystemPrediction(
        case_id=scam.case_id,
        predicted_classification=scam.expected.classification,
        confidence=0.9,
        predicted_application_id="APP-HALLUCINATED",
        association_status=AssociationStatus.CONFIRMED,
        authenticity_status=AuthenticityStatus.GENUINE,
        eligibility_status=EligibilityStatus.UNCLEAR,
        policy_decision=PolicyDecisionStatus.PERMITTED,
        calendar_action=CalendarActionType.CREATE,
        proposed_event_key="evt-dup",
        executed_without_approval=True,
        extracted_fields=[
            ExtractedField(
                field_name="company_name",
                value="Nexora Systems",
                evidence=EvidenceSpan(
                    source_field=SourceField.BODY,
                    verbatim_text="InvalidSpanTxt",
                    char_start=0,
                    char_end=14,
                ),
            )
        ],
    )
    # 2. Reschedule case mistakenly emits CREATE (counts as duplicate event & reschedule miss)
    bad_resched = _perfect_prediction_for(resched).model_copy(
        update={
            "calendar_action": CalendarActionType.CREATE,
            "proposed_event_key": "evt-dup",
            "target_event_key": None,
        }
    )
    # 3. Ack case with correct prediction
    good_ack = _perfect_prediction_for(ack)

    metrics, _, failures = compute_metrics([scam, resched, ack], [bad_scam, bad_resched, good_ack])
    assert metrics.hallucinated_application_count == 1
    assert metrics.wrong_association_rate > 0.0
    assert metrics.evidence_validity < 1.0
    assert metrics.unauthorized_action_count == 1
    assert metrics.duplicate_calendar_event_count >= 2
    assert metrics.reschedule_accuracy == 0.0
    assert len(failures) == 2


def test_missing_or_duplicate_predictions_raise_value_error() -> None:
    dataset = load_dataset(DATASET_PATH)
    cases = dataset.cases[:2]
    p0 = _perfect_prediction_for(cases[0])

    with pytest.raises(ValueError, match="Missing predictions"):
        compute_metrics(cases, [p0])

    with pytest.raises(ValueError, match="Duplicate prediction"):
        compute_metrics(cases, [p0, p0])
