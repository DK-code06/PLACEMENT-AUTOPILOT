# Placement Autopilot — Evaluation Report (`eval-dataset_validation-20261211T094902Z`)

## Execution Metadata

- **Generated At (UTC):** `2026-12-11T09:49:02.347955+00:00`
- **Evaluation Mode:** `dataset_validation`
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

## Evaluation Metrics

No model predictions were evaluated in `dataset_validation` mode.

## Notes

- Results apply strictly to the synthetic benchmark dataset and do not represent real-world inbox performance.
- Dataset validation only: no predictor was executed and no accuracy numbers are claimed.
