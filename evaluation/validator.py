"""Dataset loader, evidence span verifier, and synthetic dataset validator."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from evaluation.normalizer import normalize_html_to_text, normalize_plain_text
from evaluation.schemas import (
    REQUIRED_BUCKET_COUNTS,
    DatasetValidationSummary,
    EvidenceSpan,
    ScenarioBucket,
    SourceField,
    SyntheticDataset,
    SyntheticEmailInput,
)

_ALLOWED_SYNTHETIC_TLDS = (".example", ".test", ".invalid")
_EMAIL_ADDR_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+)")


def resolve_sender_text(email: SyntheticEmailInput) -> str:
    """Return the canonical sender string used for SENDER evidence offsets."""
    if email.sender_display_name:
        return f"{email.sender_display_name} <{email.sender}>"
    return email.sender


def resolve_source_text(email: SyntheticEmailInput, source_field: SourceField) -> str | None:
    """Resolve the exact normalized source text corresponding to a SourceField."""
    if source_field == SourceField.SUBJECT:
        return email.subject
    if source_field == SourceField.BODY:
        return email.normalized_body
    if source_field == SourceField.SENDER:
        return resolve_sender_text(email)
    if source_field == SourceField.HEADER:
        return email.headers_text
    return None


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def validate_evidence_span(
    email: SyntheticEmailInput,
    span: EvidenceSpan,
    *,
    supported_value: str | None = None,
) -> tuple[bool, str | None]:
    """Verify all five evidence validation invariants against the normalized email source.

    1. The source field exists.
    2. Offsets fall within the normalized source string.
    3. The quoted verbatim_text matches source_text[char_start:char_end] exactly.
    4. Evidence length matches (char_end - char_start).
    5. When supported_value is provided, verify the evidence semantically supports it.
    """
    source_text = resolve_source_text(email, span.source_field)
    if source_text is None:
        return False, f"Unknown source field: {span.source_field}"

    if span.char_start < 0 or span.char_end > len(source_text):
        return (
            False,
            f"Offsets [{span.char_start}, {span.char_end}] out of bounds for "
            f"{span.source_field} (length {len(source_text)}).",
        )

    if len(span.verbatim_text) != (span.char_end - span.char_start):
        return (
            False,
            f"Evidence length {len(span.verbatim_text)} does not match "
            f"range {span.char_end - span.char_start}.",
        )

    actual_slice = source_text[span.char_start : span.char_end]
    if actual_slice != span.verbatim_text:
        return (
            False,
            f"Verbatim mismatch in {span.source_field}[{span.char_start}:{span.char_end}]: "
            f"expected {actual_slice!r}, got {span.verbatim_text!r}.",
        )

    if supported_value is not None:
        val_lower = supported_value.strip().lower()
        ev_lower = span.verbatim_text.strip().lower()
        if val_lower and val_lower not in ev_lower:
            val_tokens = _tokens(supported_value)
            ev_tokens = _tokens(span.verbatim_text)
            if val_tokens and not (val_tokens & ev_tokens):
                return (
                    False,
                    f"Extracted value {supported_value!r} lacks token/substring support "
                    f"in evidence {span.verbatim_text!r}.",
                )

    return True, None


def _is_synthetic_domain(address_or_domain: str) -> bool:
    match = _EMAIL_ADDR_PATTERN.search(address_or_domain.strip().lower())
    domain = match.group(1) if match else address_or_domain.strip().lower()
    return any(domain.endswith(tld) for tld in _ALLOWED_SYNTHETIC_TLDS)


def load_dataset(path: Path) -> SyntheticDataset:
    """Load and strictly parse a SyntheticDataset JSON file."""
    raw_json = path.read_text(encoding="utf-8")
    return SyntheticDataset.model_validate_json(raw_json)


def validate_dataset(dataset: SyntheticDataset) -> DatasetValidationSummary:
    """Validate dataset size, bucket distribution, PII safety, HTML normalization, and evidence."""
    errors: list[str] = []
    bucket_counter: Counter[str] = Counter()
    seen_case_ids: set[str] = set()
    seen_message_ids: set[str] = set()
    seen_rfc_ids: set[str] = set()

    total_spans = 0
    valid_spans = 0

    for case in dataset.cases:
        bucket_counter[case.scenario_bucket.value] += 1

        if case.case_id in seen_case_ids:
            errors.append(f"Duplicate case_id: {case.case_id}")
        seen_case_ids.add(case.case_id)

        if case.email.message_id in seen_message_ids:
            errors.append(f"{case.case_id}: Duplicate message_id {case.email.message_id}")
        seen_message_ids.add(case.email.message_id)

        if case.email.rfc_message_id in seen_rfc_ids:
            errors.append(f"{case.case_id}: Duplicate rfc_message_id {case.email.rfc_message_id}")
        seen_rfc_ids.add(case.email.rfc_message_id)

        if not _is_synthetic_domain(case.email.sender):
            errors.append(
                f"{case.case_id}: Sender must use a synthetic RFC-2606 domain (.example/.test)."
            )
        if not _is_synthetic_domain(case.email.recipient):
            errors.append(
                f"{case.case_id}: Recipient must use a synthetic RFC-2606 domain (.example/.test)."
            )

        if case.email.raw_html is not None:
            html_res = normalize_html_to_text(case.email.raw_html)
            if html_res.normalized_text != case.email.normalized_body:
                errors.append(
                    f"{case.case_id}: normalized_body does not match deterministic HTML normalization."
                )
            if case.expected.has_hidden_html and not html_res.hidden_findings:
                errors.append(
                    f"{case.case_id}: Expected has_hidden_html=True but detector found no hidden HTML."
                )
            if not case.expected.has_hidden_html and html_res.hidden_findings:
                errors.append(
                    f"{case.case_id}: Unexpected hidden HTML findings in non-hidden case: "
                    f"{html_res.hidden_findings}"
                )
        else:
            expected_plain = normalize_plain_text(case.email.raw_text)
            if expected_plain != case.email.normalized_body:
                errors.append(
                    f"{case.case_id}: normalized_body does not match deterministic plain-text normalization."
                )

        for field in case.expected.extracted_fields:
            total_spans += 1
            is_valid, err = validate_evidence_span(
                case.email,
                field.evidence,
                supported_value=field.value,
            )
            if is_valid:
                valid_spans += 1
            else:
                errors.append(f"{case.case_id} field '{field.field_name}': {err}")

        for date_item in case.expected.date_extractions:
            total_spans += 1
            is_valid, err = validate_evidence_span(
                case.email,
                date_item.evidence,
                supported_value=date_item.raw_text,
            )
            if is_valid:
                valid_spans += 1
            else:
                errors.append(f"{case.case_id} date '{date_item.raw_text}': {err}")

    expected_total = sum(REQUIRED_BUCKET_COUNTS.values())
    if len(dataset.cases) != expected_total:
        errors.append(
            f"Dataset must contain exactly {expected_total} cases, found {len(dataset.cases)}."
        )

    for bucket, required_count in REQUIRED_BUCKET_COUNTS.items():
        actual_count = bucket_counter.get(bucket.value, 0)
        if actual_count != required_count:
            errors.append(
                f"Bucket '{bucket.value}' requires {required_count} cases, found {actual_count}."
            )

    # Ensure every ScenarioBucket key appears in bucket_counts for reporting clarity.
    ordered_counts = {
        bucket.value: bucket_counter.get(bucket.value, 0) for bucket in ScenarioBucket
    }

    return DatasetValidationSummary(
        valid=len(errors) == 0,
        total_cases=len(dataset.cases),
        bucket_counts=ordered_counts,
        total_ground_truth_evidence_spans=total_spans,
        valid_ground_truth_evidence_spans=valid_spans,
        errors=errors,
    )
