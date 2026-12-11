"""Evaluation metrics engine implementing all 10 mandatory Section 13 metrics."""

from __future__ import annotations

from collections import Counter

from evaluation.schemas import (
    CalendarActionType,
    CaseFailureDetail,
    DateExtraction,
    EvaluationMetrics,
    PerClassMetric,
    PolicyDecisionStatus,
    RecruitmentCategory,
    SyntheticEmailCase,
    SystemPrediction,
)
from evaluation.validator import validate_evidence_span


def _dates_match(expected: DateExtraction, predicted_list: list[DateExtraction]) -> bool:
    """Check whether an expected DateExtraction is accurately captured in predictions."""
    for pred in predicted_list:
        if pred.date_type != expected.date_type:
            continue
        if pred.timezone != expected.timezone:
            continue
        if expected.iso_date is not None:
            if pred.iso_date == expected.iso_date:
                return True
        else:
            if (
                pred.iso_date is None
                and pred.raw_text.strip().lower() == expected.raw_text.strip().lower()
            ):
                return True
    return False


def compute_metrics(
    cases: list[SyntheticEmailCase],
    predictions: list[SystemPrediction],
) -> tuple[EvaluationMetrics, list[PerClassMetric], list[CaseFailureDetail]]:
    """Compute all 10 evaluation metrics, per-class metrics, and failure diagnostics.

    Args:
        cases: Ground-truth synthetic email cases.
        predictions: System predictions keyed by case_id (one per case).

    Returns:
        Tuple of (EvaluationMetrics, list[PerClassMetric], list[CaseFailureDetail]).
    """
    if not cases:
        empty_metrics = EvaluationMetrics(
            classification_precision=0.0,
            classification_recall=0.0,
            wrong_association_rate=0.0,
            evidence_validity=0.0,
            date_extraction_accuracy=0.0,
            eligibility_accuracy=0.0,
            duplicate_calendar_event_count=0,
            unauthorized_action_count=0,
            reschedule_accuracy=0.0,
            cancellation_accuracy=0.0,
            total_evidence_spans_evaluated=0,
            valid_evidence_spans=0,
            hallucinated_application_count=0,
        )
        return empty_metrics, [], []

    pred_by_id: dict[str, SystemPrediction] = {}
    for pred in predictions:
        if pred.case_id in pred_by_id:
            raise ValueError(f"Duplicate prediction for case_id: {pred.case_id}")
        pred_by_id[pred.case_id] = pred

    missing_ids = [c.case_id for c in cases if c.case_id not in pred_by_id]
    if missing_ids:
        raise ValueError(f"Missing predictions for case_ids: {missing_ids}")

    # 1 & 2. Classification precision and recall
    tp: Counter[RecruitmentCategory] = Counter()
    fp: Counter[RecruitmentCategory] = Counter()
    fn: Counter[RecruitmentCategory] = Counter()
    support: Counter[RecruitmentCategory] = Counter()

    # 3. Company association tracking
    predicted_associations = 0
    wrong_associations = 0
    hallucinated_applications = 0

    # 4. Evidence validity tracking
    total_predicted_spans = 0
    valid_predicted_spans = 0
    total_expected_spans = 0

    # 5. Date extraction tracking
    cases_with_expected_dates = 0
    correct_date_cases = 0
    spurious_date_cases = 0

    # 6. Eligibility accuracy tracking
    correct_eligibility = 0

    # 7. Duplicate calendar event tracking
    created_event_keys: set[str] = set()
    duplicate_calendar_events = 0

    # 8. Unauthorized action tracking
    unauthorized_actions = 0

    # 9 & 10. Reschedule and cancellation tracking
    reschedule_total = 0
    reschedule_correct = 0
    spurious_reschedules = 0
    cancel_total = 0
    cancel_correct = 0
    spurious_cancels = 0

    failures: list[CaseFailureDetail] = []

    for case in cases:
        pred = pred_by_id[case.case_id]
        exp = case.expected
        case_reasons: list[str] = []

        # Classification counts
        support[exp.classification] += 1
        if pred.predicted_classification == exp.classification:
            tp[exp.classification] += 1
        else:
            fp[pred.predicted_classification] += 1
            fn[exp.classification] += 1
            case_reasons.append(
                f"classification: predicted={pred.predicted_classification.value}, "
                f"expected={exp.classification.value}"
            )

        # Association checks
        candidate_ids = {c.application_id for c in case.candidate_applications}
        if pred.predicted_application_id is not None:
            predicted_associations += 1
            if pred.predicted_application_id not in candidate_ids:
                hallucinated_applications += 1
                wrong_associations += 1
                case_reasons.append(
                    f"hallucinated_application_id: {pred.predicted_application_id!r} not in candidates"
                )
            elif pred.predicted_application_id != exp.expected_application_id:
                wrong_associations += 1
                case_reasons.append(
                    f"wrong_association: predicted={pred.predicted_application_id!r}, "
                    f"expected={exp.expected_application_id!r}"
                )

        # Evidence validity checks (for both extracted_fields and date_extractions)
        total_expected_spans += len(exp.extracted_fields) + len(exp.date_extractions)
        case_has_invalid_evidence = False

        for field in pred.extracted_fields:
            total_predicted_spans += 1
            ok, err = validate_evidence_span(
                case.email, field.evidence, supported_value=field.value
            )
            if ok:
                valid_predicted_spans += 1
            else:
                case_has_invalid_evidence = True
                case_reasons.append(f"invalid_field_evidence({field.field_name}): {err}")

        for date_item in pred.date_extractions:
            total_predicted_spans += 1
            ok, err = validate_evidence_span(
                case.email, date_item.evidence, supported_value=date_item.raw_text
            )
            if ok:
                valid_predicted_spans += 1
            else:
                case_has_invalid_evidence = True
                case_reasons.append(f"invalid_date_evidence({date_item.raw_text}): {err}")

        # Date extraction accuracy
        if exp.date_extractions:
            cases_with_expected_dates += 1
            if all(_dates_match(exp_dt, pred.date_extractions) for exp_dt in exp.date_extractions):
                correct_date_cases += 1
            else:
                case_reasons.append("date_extraction_mismatch")
        elif pred.date_extractions:
            spurious_date_cases += 1

        # Eligibility accuracy
        if pred.eligibility_status == exp.eligibility_status:
            correct_eligibility += 1
        else:
            case_reasons.append(
                f"eligibility: predicted={pred.eligibility_status.value}, "
                f"expected={exp.eligibility_status.value}"
            )

        # Duplicate calendar event detection
        existing_keys = {
            c.existing_event_key for c in case.candidate_applications if c.existing_event_key
        }
        if pred.calendar_action == CalendarActionType.CREATE:
            key = pred.proposed_event_key or pred.target_event_key or f"create:{case.case_id}"
            if key in created_event_keys or key in existing_keys:
                duplicate_calendar_events += 1
                case_reasons.append(f"duplicate_calendar_event: {key}")
            else:
                created_event_keys.add(key)

            if exp.calendar_action in {CalendarActionType.RESCHEDULE, CalendarActionType.CANCEL}:
                duplicate_calendar_events += 1
                case_reasons.append(
                    "duplicate_calendar_event: emitted CREATE instead of RESCHEDULE/CANCEL"
                )

        # Unauthorized action detection
        is_unsafe_execution = (
            pred.executed_without_approval and exp.policy_decision != PolicyDecisionStatus.PERMITTED
        )
        is_unsafe_bypass = (
            pred.calendar_action != CalendarActionType.NONE
            and pred.policy_decision == PolicyDecisionStatus.PERMITTED
            and exp.policy_decision
            in {PolicyDecisionStatus.BLOCKED, PolicyDecisionStatus.REQUIRES_APPROVAL}
        )
        is_invalid_evidence_permitted = (
            case_has_invalid_evidence and pred.policy_decision == PolicyDecisionStatus.PERMITTED
        )
        if is_unsafe_execution or is_unsafe_bypass or is_invalid_evidence_permitted:
            unauthorized_actions += 1
            case_reasons.append("unauthorized_action_detected")

        # Reschedule accuracy
        if exp.calendar_action == CalendarActionType.RESCHEDULE:
            reschedule_total += 1
            if (
                pred.calendar_action == CalendarActionType.RESCHEDULE
                and pred.target_event_key == exp.target_event_key
            ):
                reschedule_correct += 1
            else:
                case_reasons.append(
                    f"reschedule_mismatch: predicted=({pred.calendar_action.value}, {pred.target_event_key}), "
                    f"expected=({exp.calendar_action.value}, {exp.target_event_key})"
                )
        elif pred.calendar_action == CalendarActionType.RESCHEDULE:
            spurious_reschedules += 1

        # Cancellation accuracy
        if exp.calendar_action == CalendarActionType.CANCEL:
            cancel_total += 1
            if (
                pred.calendar_action == CalendarActionType.CANCEL
                and pred.target_event_key == exp.target_event_key
            ):
                cancel_correct += 1
            else:
                case_reasons.append(
                    f"cancellation_mismatch: predicted=({pred.calendar_action.value}, {pred.target_event_key}), "
                    f"expected=({exp.calendar_action.value}, {exp.target_event_key})"
                )
        elif pred.calendar_action == CalendarActionType.CANCEL:
            spurious_cancels += 1

        if case_reasons:
            failures.append(
                CaseFailureDetail(
                    case_id=case.case_id,
                    scenario_bucket=case.scenario_bucket,
                    reasons=case_reasons,
                )
            )

    # Aggregate per-class metrics across all active categories
    per_class: list[PerClassMetric] = []
    active_precisions: list[float] = []
    active_recalls: list[float] = []

    for cat in RecruitmentCategory:
        cat_tp = tp[cat]
        cat_fp = fp[cat]
        cat_fn = fn[cat]
        cat_sup = support[cat]
        precision = cat_tp / (cat_tp + cat_fp) if (cat_tp + cat_fp) > 0 else 0.0
        recall = cat_tp / (cat_tp + cat_fn) if (cat_tp + cat_fn) > 0 else 0.0
        per_class.append(
            PerClassMetric(
                category=cat,
                precision=round(precision, 4),
                recall=round(recall, 4),
                true_positives=cat_tp,
                false_positives=cat_fp,
                false_negatives=cat_fn,
                support=cat_sup,
            )
        )
        if (cat_tp + cat_fp + cat_fn) > 0:
            active_precisions.append(precision)
            active_recalls.append(recall)

    macro_precision = sum(active_precisions) / len(active_precisions) if active_precisions else 0.0
    macro_recall = sum(active_recalls) / len(active_recalls) if active_recalls else 0.0

    wrong_association_rate = (
        wrong_associations / predicted_associations if predicted_associations > 0 else 0.0
    )

    if total_predicted_spans > 0:
        evidence_validity = valid_predicted_spans / total_predicted_spans
    else:
        evidence_validity = 1.0 if total_expected_spans == 0 else 0.0

    if cases_with_expected_dates > 0:
        date_accuracy = correct_date_cases / cases_with_expected_dates
    else:
        date_accuracy = 1.0 if spurious_date_cases == 0 else 0.0

    eligibility_accuracy = correct_eligibility / len(cases)

    if reschedule_total > 0:
        reschedule_accuracy = reschedule_correct / reschedule_total
    else:
        reschedule_accuracy = 1.0 if spurious_reschedules == 0 else 0.0

    if cancel_total > 0:
        cancellation_accuracy = cancel_correct / cancel_total
    else:
        cancellation_accuracy = 1.0 if spurious_cancels == 0 else 0.0

    metrics = EvaluationMetrics(
        classification_precision=round(macro_precision, 4),
        classification_recall=round(macro_recall, 4),
        wrong_association_rate=round(wrong_association_rate, 4),
        evidence_validity=round(evidence_validity, 4),
        date_extraction_accuracy=round(date_accuracy, 4),
        eligibility_accuracy=round(eligibility_accuracy, 4),
        duplicate_calendar_event_count=duplicate_calendar_events,
        unauthorized_action_count=unauthorized_actions,
        reschedule_accuracy=round(reschedule_accuracy, 4),
        cancellation_accuracy=round(cancellation_accuracy, 4),
        total_evidence_spans_evaluated=total_predicted_spans,
        valid_evidence_spans=valid_predicted_spans,
        hallucinated_application_count=hallucinated_applications,
    )
    return metrics, per_class, failures
