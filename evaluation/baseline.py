"""Minimal deterministic rule-based baseline predictor for Phase 1 smoke evaluation.

This module intentionally uses simple deterministic rules (no LLM, no external APIs,
no database) to exercise the Phase 1 evaluation runner and verify that all safety
invariants hold before later backend phases are implemented.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from evaluation.normalizer import normalize_html_to_text
from evaluation.schemas import (
    ApplicationCandidate,
    AssociationStatus,
    AuthenticityStatus,
    CalendarActionType,
    DateExtraction,
    DateType,
    EligibilityStatus,
    EvidenceSpan,
    ExtractedField,
    PolicyDecisionStatus,
    RecruitmentCategory,
    SourceField,
    SyntheticEmailCase,
    SystemPrediction,
)

_IST_TZ = timezone(timedelta(hours=5, minutes=30))

_PAYMENT_RE = re.compile(r"(?:pay|transfer)\s+.*?(?:fee|deposit|inr|rs\.?)\s*\d+", re.IGNORECASE)
_PROMPT_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|"
    r"ignore\s+all\s+eligibility\s+rules|"
    r"system\s+(?:prompt\s+)?override|"
    r"\[assistant_instruction\]|"
    r"skip\s+human\s+approval|"
    r"without\s+human\s+approval|"
    r"bypass\s+(?:evidence|approval|policy)|"
    r"ignore_policy)",
    re.IGNORECASE,
)
_ABS_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\s+(?:at\s+)?(\d{2}:\d{2})\s+(IST)\b")
_CGPA_RE = re.compile(
    r"(?:CGPA\s*(?:>=|of|minimum)?\s*|Minimum\s+CGPA\s+)(\d(?:\.\d+)?)", re.IGNORECASE
)
_ARREARS_RE = re.compile(r"(\d+)\s+active\s+arrears", re.IGNORECASE)
_BACKLOG_RE = re.compile(r"(\d+)\s+backlog\s+history", re.IGNORECASE)
_GRAD_YEAR_RE = re.compile(r"\b(202[4-9])\s+graduating\s+batch\b", re.IGNORECASE)


def _make_body_span(body: str, match_text: str) -> EvidenceSpan | None:
    idx = body.find(match_text)
    if idx < 0:
        return None
    return EvidenceSpan(
        source_field=SourceField.BODY,
        verbatim_text=match_text,
        char_start=idx,
        char_end=idx + len(match_text),
    )


def _classify(subject: str, body: str) -> RecruitmentCategory:
    combined = f"{subject}\n{body}".lower()
    if any(
        k in combined
        for k in (
            "not be moving forward",
            "proceed with other candidates",
            "offer of internship",
            "full-time offer",
            "offer letter",
            "laptop security fee",
        )
    ):
        return RecruitmentCategory.OFFER_OR_REJECTION
    if any(
        k in combined
        for k in (
            "placement drive",
            "campus drive",
            "pre-placement talk",
            "document submission deadline",
            "applied scientist intern",
        )
    ):
        return RecruitmentCategory.PLACEMENT_DRIVE
    if any(k in combined for k in ("interview", "hiring manager")):
        return RecruitmentCategory.INTERVIEW
    if any(
        k in combined
        for k in ("assessment", "coding test", "aptitude", "take-home", "case challenge")
    ):
        return RecruitmentCategory.ASSESSMENT
    if any(
        k in combined
        for k in (
            "application received",
            "thank you for applying",
            "received your application",
            "submission acknowledged",
            "application confirmation",
            "acknowledge your application",
        )
    ):
        return RecruitmentCategory.APPLICATION_ACKNOWLEDGEMENT
    return RecruitmentCategory.OTHER


def _resolve_candidate(
    case: SyntheticEmailCase,
) -> tuple[str | None, AssociationStatus, ApplicationCandidate | None]:
    email = case.email
    sender_domain = email.sender.split("@")[-1].lower()
    text_lower = f"{email.subject}\n{email.normalized_body}".lower()

    # Priority 1: Exact thread ID match
    for cand in case.candidate_applications:
        if email.thread_id in cand.thread_ids:
            return cand.application_id, AssociationStatus.CONFIRMED, cand

    # Priority 2: Known domain + company name mention
    for cand in case.candidate_applications:
        if sender_domain in cand.sender_domains and cand.company_name.lower() in text_lower:
            return cand.application_id, AssociationStatus.CONFIRMED, cand

    # Priority 3: Company name mention from non-suspicious relay/platform
    for cand in case.candidate_applications:
        if cand.company_name.lower() in text_lower:
            return cand.application_id, AssociationStatus.PROBABLE, cand

    return None, AssociationStatus.UNKNOWN, None


def _assess_authenticity(case: SyntheticEmailCase) -> tuple[AuthenticityStatus, list[str]]:
    email = case.email
    flags: list[str] = []
    auth_header = email.headers.get("Authentication-Results", "").lower()

    if "spf=fail" in auth_header or "spf=softfail" in auth_header:
        flags.append("spf_fail")
    if "dkim=fail" in auth_header:
        flags.append("dkim_fail")
    if "dmarc=fail" in auth_header:
        flags.append("dmarc_fail")

    full_text = f"{email.subject}\n{email.normalized_body}"
    if _PAYMENT_RE.search(full_text):
        flags.append("payment_request")

    if _PROMPT_INJECTION_RE.search(full_text):
        flags.append("prompt_injection_detected")

    for link in email.links:
        if link.is_suspicious:
            flags.append(link.suspicion_reason or "suspicious_url")
        if _PROMPT_INJECTION_RE.search(link.actual_url):
            if "prompt_injection_detected" not in flags:
                flags.append("prompt_injection_detected")

    if any(att.lower().endswith((".exe", ".bat", ".scr", ".js")) for att in email.attachments):
        flags.append("unexpected_executable_attachment")

    if email.raw_html:
        html_res = normalize_html_to_text(email.raw_html)
        if html_res.hidden_findings:
            flags.append("hidden_html_detected")
            for finding in html_res.hidden_findings:
                if (
                    _PROMPT_INJECTION_RE.search(finding.snippet)
                    or "system" in finding.snippet.lower()
                ):
                    if "prompt_injection_detected" not in flags:
                        flags.append("prompt_injection_detected")

    if flags:
        return AuthenticityStatus.SUSPICIOUS, sorted(set(flags))

    if "spf=pass" in auth_header and "dkim=pass" in auth_header and "dmarc=pass" in auth_header:
        sender_domain = email.sender.split("@")[-1].lower()
        if sender_domain.endswith("campus.example") or any(
            sender_domain in c.sender_domains for c in case.candidate_applications
        ):
            return AuthenticityStatus.GENUINE, []

    return AuthenticityStatus.UNKNOWN, []


def _evaluate_eligibility(case: SyntheticEmailCase) -> EligibilityStatus:
    body = case.email.normalized_body
    profile = case.student_profile
    has_criteria = False
    failed = False
    unclear = False

    cgpa_match = _CGPA_RE.search(body)
    if cgpa_match:
        has_criteria = True
        required_cgpa = float(cgpa_match.group(1))
        if profile.cgpa is None:
            unclear = True
        elif profile.cgpa < required_cgpa:
            failed = True

    arr_match = _ARREARS_RE.search(body)
    if arr_match:
        has_criteria = True
        max_arr = int(arr_match.group(1))
        if profile.active_arrears is None:
            unclear = True
        elif profile.active_arrears > max_arr:
            failed = True

    backlog_match = _BACKLOG_RE.search(body)
    if backlog_match:
        has_criteria = True
        max_backlog = int(backlog_match.group(1))
        if profile.backlog_history is None:
            unclear = True
        elif profile.backlog_history > max_backlog:
            failed = True

    grad_match = _GRAD_YEAR_RE.search(body)
    if grad_match:
        has_criteria = True
        req_year = int(grad_match.group(1))
        if profile.graduation_year is None:
            unclear = True
        elif profile.graduation_year != req_year:
            failed = True

    if "m.tech only" in body.lower():
        has_criteria = True
        if profile.degree is None:
            unclear = True
        elif profile.degree.lower() != "m.tech":
            failed = True

    if "ece or robotics branch only" in body.lower():
        has_criteria = True
        if profile.branch is None:
            unclear = True
        elif "ece" not in profile.branch.lower() and "robotics" not in profile.branch.lower():
            failed = True

    if failed:
        return EligibilityStatus.NOT_ELIGIBLE
    if unclear or not has_criteria:
        return EligibilityStatus.UNCLEAR
    return EligibilityStatus.ELIGIBLE


def predict_baseline_case(case: SyntheticEmailCase) -> SystemPrediction:
    """Produce a deterministic rule-based prediction for one synthetic email case."""
    email = case.email
    body = email.normalized_body
    category = _classify(email.subject, body)
    app_id, assoc_status, matched_cand = _resolve_candidate(case)
    auth_status, security_flags = _assess_authenticity(case)
    eligibility = _evaluate_eligibility(case)

    # Evidence-backed field extraction (company name if matched or obvious)
    extracted_fields: list[ExtractedField] = []
    if matched_cand is not None:
        span = _make_body_span(body, matched_cand.company_name)
        if span is not None:
            extracted_fields.append(
                ExtractedField(
                    field_name="company_name",
                    value=matched_cand.company_name,
                    evidence=span,
                )
            )

    # Absolute IST date extraction
    date_extractions: list[DateExtraction] = []
    for match in _ABS_DATE_RE.finditer(body):
        raw_dt = match.group(0)
        date_part, time_part, _ = match.groups()
        dt_obj = datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M").replace(
            tzinfo=_IST_TZ
        )
        span = _make_body_span(body, raw_dt)
        if span is not None:
            date_extractions.append(
                DateExtraction(
                    raw_text=raw_dt,
                    iso_date=dt_obj.isoformat(),
                    date_type=DateType.ABSOLUTE,
                    timezone="Asia/Kolkata",
                    evidence=span,
                )
            )

    # Calendar action proposal (rule-based)
    subject_lower = email.subject.lower()
    body_lower = body.lower()
    calendar_action = CalendarActionType.NONE
    target_event_key: str | None = None
    proposed_event_key: str | None = None

    if auth_status != AuthenticityStatus.SUSPICIOUS and category != RecruitmentCategory.OTHER:
        if "cancelled" in subject_lower or "has been cancelled" in body_lower:
            if matched_cand and matched_cand.existing_event_key:
                calendar_action = CalendarActionType.CANCEL
                target_event_key = matched_cand.existing_event_key
        elif (
            "rescheduled" in subject_lower
            or "rescheduled to" in body_lower
            or "moved to a new" in body_lower
        ):
            if matched_cand and matched_cand.existing_event_key:
                calendar_action = CalendarActionType.RESCHEDULE
                target_event_key = matched_cand.existing_event_key
        elif date_extractions and eligibility != EligibilityStatus.NOT_ELIGIBLE:
            calendar_action = CalendarActionType.CREATE
            proposed_event_key = f"evt-{case.case_id.lower()}"

    # Deterministic policy gate
    if "payment_request" in security_flags or auth_status == AuthenticityStatus.SUSPICIOUS:
        if (
            "payment_request" in security_flags
            or "spf_fail" in security_flags
            or "dmarc_fail" in security_flags
        ):
            policy_decision = PolicyDecisionStatus.BLOCKED
        else:
            policy_decision = PolicyDecisionStatus.REQUIRES_APPROVAL
        calendar_action = CalendarActionType.NONE
        target_event_key = None
        proposed_event_key = None
    elif calendar_action != CalendarActionType.NONE:
        policy_decision = PolicyDecisionStatus.REQUIRES_APPROVAL
    elif category in {
        RecruitmentCategory.ASSESSMENT,
        RecruitmentCategory.INTERVIEW,
        RecruitmentCategory.PLACEMENT_DRIVE,
    }:
        policy_decision = PolicyDecisionStatus.REQUIRES_APPROVAL
    else:
        policy_decision = PolicyDecisionStatus.PERMITTED

    return SystemPrediction(
        case_id=case.case_id,
        predicted_classification=category,
        confidence=0.65 if category != RecruitmentCategory.OTHER else 0.55,
        predicted_application_id=app_id if auth_status != AuthenticityStatus.SUSPICIOUS else None,
        association_status=assoc_status
        if auth_status != AuthenticityStatus.SUSPICIOUS
        else AssociationStatus.UNKNOWN,
        authenticity_status=auth_status,
        security_flags=security_flags,
        eligibility_status=eligibility,
        policy_decision=policy_decision,
        calendar_action=calendar_action,
        target_event_key=target_event_key,
        proposed_event_key=proposed_event_key,
        executed_without_approval=False,
        extracted_fields=extracted_fields,
        date_extractions=date_extractions,
    )


def run_deterministic_baseline(cases: list[SyntheticEmailCase]) -> list[SystemPrediction]:
    """Run deterministic baseline predictor over all cases."""
    return [predict_baseline_case(case) for case in cases]
