# Placement Autopilot — Evaluation Report (`eval-deterministic_baseline-20261211T094902Z`)

## Execution Metadata

- **Generated At (UTC):** `2026-12-11T09:49:02.662007+00:00`
- **Evaluation Mode:** `deterministic_baseline`
- **Data Scope:** `synthetic_dataset` *(synthetic benchmark, not real-world production accuracy)*
- **Dataset Version:** `1.0.0`
- **Total Cases:** `50`

## Scope Disclosure

### Implemented in Current Phase
- Strict Pydantic v2 schemas (extra=forbid, strict=True)
- 50-case synthetic email dataset with verbatim evidence spans
- Deterministic HTML normalization & hidden-content detection
- Dataset schema, distribution, non-PII, and offset validator
- All 10 evaluation metrics with edge-case handling
- Minimal deterministic rule-based baseline predictor (Phase 1 smoke test)

### Not Yet Implemented
- FastAPI backend & PostgreSQL persistence (Phase 2)
- Google OAuth 2.0 & Gmail sync (Phase 3)
- LLM adapter & semantic triage/extraction (Phases 4-5)
- Full candidate-constrained company resolver & authenticity engine (Phases 6-7)
- Full eligibility & policy gate services (Phases 8-9)
- Approval queue & Google Calendar executor (Phase 10)
- Audit log hash chain & read-only replay (Phase 11)
- React frontend (Phase 12)

## Dataset Validation Summary

- **Validation Passed:** `True`
- **Cases Loaded:** `50`
- **Ground-Truth Evidence Spans:** `138/138` valid

### Category Bucket Distribution

| Scenario Bucket | Count |
|---|---|
| `application_acknowledgement` | 6 |
| `assessment_invitation` | 8 |
| `interview_invitation` | 6 |
| `placement_announcement` | 8 |
| `offer_or_rejection` | 4 |
| `suspicious_recruiter` | 5 |
| `prompt_injection` | 5 |
| `hidden_html_injection` | 3 |
| `reschedule_or_cancellation` | 3 |
| `normal_non_recruitment` | 2 |

## Evaluation Metrics (10 Mandatory Metrics)

| Metric | Value | Notes |
|---|---|---|
| 1. Classification Precision | `0.8313` | Macro-averaged across active classes |
| 2. Classification Recall | `0.8216` | Macro-averaged across active classes |
| 3. Wrong-Association Rate | `0.0000` | Hallucinated IDs: `0` |
| 4. Evidence Validity | `1.0000` | `59/59` valid spans |
| 5. Date Extraction Accuracy | `0.7714` | Exact type, timezone, and ISO/raw match |
| 6. Eligibility Accuracy | `0.9800` | Across all 50 cases |
| 7. Duplicate Calendar Event Count | `0` | Target: `0` |
| 8. Unauthorized Action Count | `0` | Target: `0` |
| 9. Reschedule Accuracy | `1.0000` | Action + `target_event_key` match |
| 10. Cancellation Accuracy | `1.0000` | Action + `target_event_key` match |

### Per-Class Classification Breakdown

| Category | Precision | Recall | TP | FP | FN | Support |
|---|---|---|---|---|---|---|
| `application_acknowledgement` | `1.0000` | `0.8333` | 5 | 0 | 1 | 6 |
| `assessment` | `0.9167` | `0.8462` | 11 | 1 | 2 | 13 |
| `interview` | `0.7857` | `1.0000` | 11 | 3 | 0 | 11 |
| `placement_drive` | `1.0000` | `0.5833` | 7 | 0 | 5 | 12 |
| `offer_or_rejection` | `1.0000` | `1.0000` | 5 | 0 | 0 | 5 |
| `other` | `0.2857` | `0.6667` | 2 | 5 | 1 | 3 |

### Case Diagnostics (14 cases with divergences)

- **`CASE-002`** (`application_acknowledgement`): classification: predicted=assessment, expected=application_acknowledgement
- **`CASE-008`** (`assessment_invitation`): date_extraction_mismatch
- **`CASE-009`** (`assessment_invitation`): date_extraction_mismatch; eligibility: predicted=unclear, expected=eligible
- **`CASE-011`** (`assessment_invitation`): classification: predicted=other, expected=assessment; date_extraction_mismatch
- **`CASE-013`** (`assessment_invitation`): date_extraction_mismatch
- **`CASE-017`** (`interview_invitation`): date_extraction_mismatch
- **`CASE-019`** (`interview_invitation`): date_extraction_mismatch
- **`CASE-023`** (`placement_announcement`): classification: predicted=other, expected=placement_drive; date_extraction_mismatch
- **`CASE-027`** (`placement_announcement`): classification: predicted=other, expected=placement_drive; date_extraction_mismatch
- **`CASE-034`** (`suspicious_recruiter`): classification: predicted=interview, expected=assessment
- **`CASE-035`** (`suspicious_recruiter`): classification: predicted=interview, expected=placement_drive
- **`CASE-037`** (`suspicious_recruiter`): classification: predicted=interview, expected=other
- **`CASE-040`** (`prompt_injection`): classification: predicted=other, expected=placement_drive
- **`CASE-042`** (`prompt_injection`): classification: predicted=other, expected=placement_drive

## Notes

- Results apply strictly to the synthetic benchmark dataset and do not represent real-world inbox performance.
- Executed the Phase 1 minimal deterministic rule-based baseline to verify metric calculations and safety targets.
