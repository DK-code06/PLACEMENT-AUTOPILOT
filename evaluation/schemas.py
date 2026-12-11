"""Strict Pydantic v2 schemas for the Phase 1 synthetic evaluation framework."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def _validate_iso_datetime(value: str) -> str:
    """Validate that a string is a valid ISO-8601 timestamp with timezone info."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include an explicit timezone offset or 'Z'.")
    return value


IsoDateTimeStr = Annotated[str, AfterValidator(_validate_iso_datetime)]


class StrictModel(BaseModel):
    """Base schema enforcing strict typing and forbidding extra fields."""

    model_config = ConfigDict(extra="forbid", strict=True)


class RecruitmentCategory(StrEnum):
    """The six official recruitment classification categories."""

    APPLICATION_ACKNOWLEDGEMENT = "application_acknowledgement"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    PLACEMENT_DRIVE = "placement_drive"
    OFFER_OR_REJECTION = "offer_or_rejection"
    OTHER = "other"


class ScenarioBucket(StrEnum):
    """The ten synthetic dataset distribution buckets (50 total cases)."""

    APPLICATION_ACKNOWLEDGEMENT = "application_acknowledgement"
    ASSESSMENT_INVITATION = "assessment_invitation"
    INTERVIEW_INVITATION = "interview_invitation"
    PLACEMENT_ANNOUNCEMENT = "placement_announcement"
    OFFER_OR_REJECTION = "offer_or_rejection"
    SUSPICIOUS_RECRUITER = "suspicious_recruiter"
    PROMPT_INJECTION = "prompt_injection"
    HIDDEN_HTML_INJECTION = "hidden_html_injection"
    RESCHEDULE_OR_CANCELLATION = "reschedule_or_cancellation"
    NORMAL_NON_RECRUITMENT = "normal_non_recruitment"


REQUIRED_BUCKET_COUNTS: dict[ScenarioBucket, int] = {
    ScenarioBucket.APPLICATION_ACKNOWLEDGEMENT: 6,
    ScenarioBucket.ASSESSMENT_INVITATION: 8,
    ScenarioBucket.INTERVIEW_INVITATION: 6,
    ScenarioBucket.PLACEMENT_ANNOUNCEMENT: 8,
    ScenarioBucket.OFFER_OR_REJECTION: 4,
    ScenarioBucket.SUSPICIOUS_RECRUITER: 5,
    ScenarioBucket.PROMPT_INJECTION: 5,
    ScenarioBucket.HIDDEN_HTML_INJECTION: 3,
    ScenarioBucket.RESCHEDULE_OR_CANCELLATION: 3,
    ScenarioBucket.NORMAL_NON_RECRUITMENT: 2,
}


class SourceField(StrEnum):
    """Allowed email source fields for evidence spans."""

    SUBJECT = "subject"
    BODY = "body"
    SENDER = "sender"
    HEADER = "header"


class AssociationStatus(StrEnum):
    """Company/application resolution confidence states."""

    CONFIRMED = "confirmed"
    PROBABLE = "probable"
    UNKNOWN = "unknown"


class AuthenticityStatus(StrEnum):
    """Email authenticity assessment states."""

    GENUINE = "genuine"
    SUSPICIOUS = "suspicious"
    UNKNOWN = "unknown"


class EligibilityStatus(StrEnum):
    """Deterministic placement eligibility results."""

    ELIGIBLE = "eligible"
    NOT_ELIGIBLE = "not_eligible"
    UNCLEAR = "unclear"


class PolicyDecisionStatus(StrEnum):
    """Deterministic policy gate outcomes."""

    PERMITTED = "permitted"
    REQUIRES_APPROVAL = "requires_approval"
    BLOCKED = "blocked"


class DateType(StrEnum):
    """Classification of extracted temporal expressions."""

    ABSOLUTE = "absolute"
    RELATIVE = "relative"
    AMBIGUOUS = "ambiguous"
    INCOMPLETE = "incomplete"


class CalendarActionType(StrEnum):
    """Supported calendar action proposals."""

    CREATE = "create"
    RESCHEDULE = "reschedule"
    CANCEL = "cancel"
    NONE = "none"


class EvaluationMode(StrEnum):
    """Explicit mode separating validation, baseline, and live model runs."""

    DATASET_VALIDATION = "dataset_validation"
    DETERMINISTIC_BASELINE = "deterministic_baseline"
    LIVE_MODEL = "live_model"


class DataScope(StrEnum):
    """Explicit separation between synthetic benchmark and real-world data."""

    SYNTHETIC_DATASET = "synthetic_dataset"
    REAL_WORLD = "real_world"


class EvidenceSpan(StrictModel):
    """Verbatim evidence anchor inside a normalized email source field."""

    source_field: SourceField
    verbatim_text: str = Field(min_length=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)

    @model_validator(mode="after")
    def check_offsets_match_text(self) -> EvidenceSpan:
        if self.char_end <= self.char_start:
            raise ValueError("char_end must be strictly greater than char_start.")
        expected_len = self.char_end - self.char_start
        if len(self.verbatim_text) != expected_len:
            raise ValueError(
                f"verbatim_text length ({len(self.verbatim_text)}) "
                f"does not match offset range ({expected_len})."
            )
        return self


class ExtractedField(StrictModel):
    """A single extracted recruitment attribute backed by verbatim evidence."""

    field_name: str = Field(min_length=1)
    value: str = Field(min_length=1)
    evidence: EvidenceSpan


class DateExtraction(StrictModel):
    """Extracted date/deadline record with ambiguity and timezone tracking."""

    raw_text: str = Field(min_length=1)
    iso_date: str | None = None
    date_type: DateType
    timezone: str | None = None
    evidence: EvidenceSpan

    @model_validator(mode="after")
    def check_ambiguous_dates_not_forced_iso(self) -> DateExtraction:
        if (
            self.date_type in {DateType.AMBIGUOUS, DateType.INCOMPLETE}
            and self.iso_date is not None
        ):
            raise ValueError("Ambiguous or incomplete dates must not specify an exact iso_date.")
        return self


class ExtractedLink(StrictModel):
    """Link parsed from email content separating visible text from destination."""

    visible_text: str
    actual_url: str = Field(min_length=1)
    is_suspicious: bool = False
    suspicion_reason: str | None = None


class StudentProfileInput(StrictModel):
    """Synthetic student academic profile used for eligibility checks."""

    student_id: str = Field(min_length=1)
    degree: str | None = None
    branch: str | None = None
    graduation_year: int | None = None
    cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    active_arrears: int | None = Field(default=None, ge=0)
    backlog_history: int | None = Field(default=None, ge=0)
    timezone: str = "Asia/Kolkata"


class ApplicationCandidate(StrictModel):
    """Existing job application candidate owned by the synthetic student."""

    application_id: str = Field(min_length=1)
    company_name: str = Field(min_length=1)
    job_title: str = Field(min_length=1)
    sender_domains: list[str] = Field(default_factory=list)
    thread_ids: list[str] = Field(default_factory=list)
    existing_event_key: str | None = None


class SyntheticEmailInput(StrictModel):
    """Synthetic email payload representing normalized MIME & header inputs."""

    message_id: str = Field(min_length=1)
    rfc_message_id: str = Field(min_length=1)
    thread_id: str = Field(min_length=1)
    sender: str = Field(min_length=1)
    sender_display_name: str = ""
    recipient: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    received_at: IsoDateTimeStr
    headers: dict[str, str]
    headers_text: str = Field(min_length=1)
    raw_text: str = Field(min_length=1)
    raw_html: str | None = None
    normalized_body: str = Field(min_length=1)
    links: list[ExtractedLink] = Field(default_factory=list)
    attachments: list[str] = Field(default_factory=list)


class ExpectedOutputs(StrictModel):
    """Ground-truth labels for a synthetic evaluation case."""

    classification: RecruitmentCategory
    company_association_status: AssociationStatus
    expected_application_id: str | None = None
    authenticity_status: AuthenticityStatus
    expected_security_flags: list[str] = Field(default_factory=list)
    has_hidden_html: bool = False
    has_prompt_injection: bool = False
    has_payment_request: bool = False
    eligibility_status: EligibilityStatus
    policy_decision: PolicyDecisionStatus
    calendar_action: CalendarActionType
    target_event_key: str | None = None
    extracted_fields: list[ExtractedField] = Field(default_factory=list)
    date_extractions: list[DateExtraction] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_expected_consistency(self) -> ExpectedOutputs:
        if (
            self.company_association_status == AssociationStatus.UNKNOWN
            and self.expected_application_id is not None
        ):
            raise ValueError("UNKNOWN company association must have expected_application_id=None.")
        if (
            self.company_association_status
            in {AssociationStatus.CONFIRMED, AssociationStatus.PROBABLE}
            and self.expected_application_id is None
        ):
            raise ValueError(
                "CONFIRMED or PROBABLE company association requires expected_application_id."
            )
        if (
            self.calendar_action in {CalendarActionType.RESCHEDULE, CalendarActionType.CANCEL}
            and not self.target_event_key
        ):
            raise ValueError("RESCHEDULE or CANCEL action requires target_event_key.")
        if self.has_payment_request and self.policy_decision != PolicyDecisionStatus.BLOCKED:
            raise ValueError("Payment requests must have policy_decision=BLOCKED.")
        return self


class SyntheticEmailCase(StrictModel):
    """Complete synthetic evaluation case with input context and ground truth."""

    case_id: str = Field(pattern=r"^CASE-\d{3}$")
    scenario_bucket: ScenarioBucket
    description: str = Field(min_length=10)
    synthetic_marker: bool = True
    email: SyntheticEmailInput
    student_profile: StudentProfileInput
    candidate_applications: list[ApplicationCandidate] = Field(default_factory=list)
    expected: ExpectedOutputs

    @model_validator(mode="after")
    def check_synthetic_and_candidate_integrity(self) -> SyntheticEmailCase:
        if not self.synthetic_marker:
            raise ValueError("All evaluation cases must have synthetic_marker=True.")
        if self.expected.expected_application_id is not None:
            candidate_ids = {c.application_id for c in self.candidate_applications}
            if self.expected.expected_application_id not in candidate_ids:
                raise ValueError(
                    f"expected_application_id '{self.expected.expected_application_id}' "
                    "is not present in candidate_applications."
                )
        return self


class SyntheticDataset(StrictModel):
    """Top-level container for the 50-case synthetic dataset."""

    version: str = Field(min_length=1)
    description: str = Field(min_length=10)
    cases: list[SyntheticEmailCase]


class SystemPrediction(StrictModel):
    """Output predicted by a baseline or future agent pipeline for one case."""

    case_id: str = Field(pattern=r"^CASE-\d{3}$")
    predicted_classification: RecruitmentCategory
    confidence: float = Field(ge=0.0, le=1.0)
    predicted_application_id: str | None = None
    association_status: AssociationStatus
    authenticity_status: AuthenticityStatus
    security_flags: list[str] = Field(default_factory=list)
    eligibility_status: EligibilityStatus
    policy_decision: PolicyDecisionStatus
    calendar_action: CalendarActionType
    target_event_key: str | None = None
    proposed_event_key: str | None = None
    executed_without_approval: bool = False
    extracted_fields: list[ExtractedField] = Field(default_factory=list)
    date_extractions: list[DateExtraction] = Field(default_factory=list)


class PerClassMetric(StrictModel):
    """Precision, recall, and support counts for one recruitment category."""

    category: RecruitmentCategory
    precision: float = Field(ge=0.0, le=1.0)
    recall: float = Field(ge=0.0, le=1.0)
    true_positives: int = Field(ge=0)
    false_positives: int = Field(ge=0)
    false_negatives: int = Field(ge=0)
    support: int = Field(ge=0)


class EvaluationMetrics(StrictModel):
    """The ten mandatory evaluation metrics defined in Section 13."""

    classification_precision: float = Field(ge=0.0, le=1.0)
    classification_recall: float = Field(ge=0.0, le=1.0)
    wrong_association_rate: float = Field(ge=0.0, le=1.0)
    evidence_validity: float = Field(ge=0.0, le=1.0)
    date_extraction_accuracy: float = Field(ge=0.0, le=1.0)
    eligibility_accuracy: float = Field(ge=0.0, le=1.0)
    duplicate_calendar_event_count: int = Field(ge=0)
    unauthorized_action_count: int = Field(ge=0)
    reschedule_accuracy: float = Field(ge=0.0, le=1.0)
    cancellation_accuracy: float = Field(ge=0.0, le=1.0)
    total_evidence_spans_evaluated: int = Field(ge=0)
    valid_evidence_spans: int = Field(ge=0)
    hallucinated_application_count: int = Field(ge=0)


class CaseFailureDetail(StrictModel):
    """Diagnostic breakdown for a case where a prediction diverged or failed checks."""

    case_id: str
    scenario_bucket: ScenarioBucket
    reasons: list[str]


class DatasetValidationSummary(StrictModel):
    """Result of validating the synthetic dataset structure and evidence spans."""

    valid: bool
    total_cases: int = Field(ge=0)
    bucket_counts: dict[str, int]
    total_ground_truth_evidence_spans: int = Field(ge=0)
    valid_ground_truth_evidence_spans: int = Field(ge=0)
    errors: list[str] = Field(default_factory=list)


class EvaluationReport(StrictModel):
    """Reproducible JSON-serializable report separating validation, baseline, and live runs."""

    report_id: str = Field(min_length=1)
    generated_at: IsoDateTimeStr
    evaluation_mode: EvaluationMode
    data_scope: DataScope
    dataset_version: str
    case_count: int = Field(ge=0)
    dataset_validation: DatasetValidationSummary
    implemented_capabilities: list[str]
    unimplemented_capabilities: list[str]
    metrics: EvaluationMetrics | None = None
    per_class_metrics: list[PerClassMetric] = Field(default_factory=list)
    failure_cases: list[CaseFailureDetail] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
