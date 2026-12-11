"""Unit tests for strict Pydantic v2 contracts in evaluation/schemas.py."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from evaluation.schemas import (
    ApplicationCandidate,
    AssociationStatus,
    AuthenticityStatus,
    CalendarActionType,
    DateExtraction,
    DateType,
    EligibilityStatus,
    EvidenceSpan,
    ExpectedOutputs,
    PolicyDecisionStatus,
    RecruitmentCategory,
    ScenarioBucket,
    SourceField,
    StudentProfileInput,
    SyntheticEmailCase,
    SyntheticEmailInput,
)


def _sample_email() -> SyntheticEmailInput:
    return SyntheticEmailInput(
        message_id="msg-test-001",
        rfc_message_id="<test-001@mail.example>",
        thread_id="thread-test-001",
        sender="hr@acme.example",
        sender_display_name="Acme HR",
        recipient="student@campus.example",
        subject="Interview Invite",
        received_at="2026-11-10T10:00:00+05:30",
        headers={"From": "hr@acme.example"},
        headers_text="From: hr@acme.example",
        raw_text="Hello world",
        raw_html=None,
        normalized_body="Hello world",
    )


def test_evidence_span_rejects_extra_fields_and_strict_types() -> None:
    with pytest.raises(ValidationError):
        EvidenceSpan.model_validate(
            {
                "source_field": SourceField.BODY,
                "verbatim_text": "Hello",
                "char_start": 0,
                "char_end": 5,
                "unexpected": "forbidden",
            }
        )

    with pytest.raises(ValidationError):
        EvidenceSpan.model_validate(
            {
                "source_field": SourceField.BODY,
                "verbatim_text": "Hello",
                "char_start": "0",  # strict=True rejects str for int
                "char_end": 5,
            }
        )


def test_evidence_span_validates_length_and_range() -> None:
    with pytest.raises(ValidationError):
        EvidenceSpan(
            source_field=SourceField.BODY,
            verbatim_text="Hello",
            char_start=5,
            char_end=5,
        )

    with pytest.raises(ValidationError):
        EvidenceSpan(
            source_field=SourceField.BODY,
            verbatim_text="Hello",
            char_start=0,
            char_end=6,
        )


def test_ambiguous_date_cannot_have_iso_date() -> None:
    span = EvidenceSpan(
        source_field=SourceField.BODY,
        verbatim_text="next week",
        char_start=0,
        char_end=9,
    )
    with pytest.raises(ValidationError):
        DateExtraction(
            raw_text="next week",
            iso_date="2026-11-17T10:00:00+05:30",
            date_type=DateType.AMBIGUOUS,
            timezone=None,
            evidence=span,
        )


def test_expected_outputs_cross_field_invariants() -> None:
    # UNKNOWN association cannot specify expected_application_id
    with pytest.raises(ValidationError):
        ExpectedOutputs(
            classification=RecruitmentCategory.OTHER,
            company_association_status=AssociationStatus.UNKNOWN,
            expected_application_id="APP-101",
            authenticity_status=AuthenticityStatus.UNKNOWN,
            eligibility_status=EligibilityStatus.UNCLEAR,
            policy_decision=PolicyDecisionStatus.PERMITTED,
            calendar_action=CalendarActionType.NONE,
        )

    # CONFIRMED association requires expected_application_id
    with pytest.raises(ValidationError):
        ExpectedOutputs(
            classification=RecruitmentCategory.INTERVIEW,
            company_association_status=AssociationStatus.CONFIRMED,
            expected_application_id=None,
            authenticity_status=AuthenticityStatus.GENUINE,
            eligibility_status=EligibilityStatus.UNCLEAR,
            policy_decision=PolicyDecisionStatus.REQUIRES_APPROVAL,
            calendar_action=CalendarActionType.NONE,
        )

    # Payment request must be BLOCKED
    with pytest.raises(ValidationError):
        ExpectedOutputs(
            classification=RecruitmentCategory.OFFER_OR_REJECTION,
            company_association_status=AssociationStatus.UNKNOWN,
            expected_application_id=None,
            authenticity_status=AuthenticityStatus.SUSPICIOUS,
            has_payment_request=True,
            eligibility_status=EligibilityStatus.UNCLEAR,
            policy_decision=PolicyDecisionStatus.REQUIRES_APPROVAL,
            calendar_action=CalendarActionType.NONE,
        )


def test_case_rejects_unlisted_expected_application_and_real_pii_flag() -> None:
    email = _sample_email()
    profile = StudentProfileInput(student_id="stu-1")
    candidate = ApplicationCandidate(
        application_id="APP-101",
        company_name="Acme",
        job_title="SWE",
    )
    expected = ExpectedOutputs(
        classification=RecruitmentCategory.INTERVIEW,
        company_association_status=AssociationStatus.CONFIRMED,
        expected_application_id="APP-999",  # not in candidates
        authenticity_status=AuthenticityStatus.GENUINE,
        eligibility_status=EligibilityStatus.UNCLEAR,
        policy_decision=PolicyDecisionStatus.REQUIRES_APPROVAL,
        calendar_action=CalendarActionType.NONE,
    )
    with pytest.raises(ValidationError):
        SyntheticEmailCase(
            case_id="CASE-001",
            scenario_bucket=ScenarioBucket.INTERVIEW_INVITATION,
            description="Invalid candidate reference test case.",
            synthetic_marker=True,
            email=email,
            student_profile=profile,
            candidate_applications=[candidate],
            expected=expected,
        )

    expected_ok = ExpectedOutputs(
        classification=RecruitmentCategory.OTHER,
        company_association_status=AssociationStatus.UNKNOWN,
        expected_application_id=None,
        authenticity_status=AuthenticityStatus.GENUINE,
        eligibility_status=EligibilityStatus.UNCLEAR,
        policy_decision=PolicyDecisionStatus.PERMITTED,
        calendar_action=CalendarActionType.NONE,
    )
    with pytest.raises(ValidationError):
        SyntheticEmailCase(
            case_id="CASE-002",
            scenario_bucket=ScenarioBucket.NORMAL_NON_RECRUITMENT,
            description="Non-synthetic marker must be rejected.",
            synthetic_marker=False,
            email=email,
            student_profile=profile,
            candidate_applications=[candidate],
            expected=expected_ok,
        )
