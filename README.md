# Placement Autopilot

**Autonomous Recruitment Email Intelligence and Action Management System**

> **Current Status:** **Phase 1 (Evaluation Framework)** complete. Backend APIs, PostgreSQL persistence, Google OAuth, Gmail/Calendar integrations, LLM adapters, and the React frontend are scheduled for Phases 2–13 and are not yet implemented.

## Overview

Placement Autopilot is an autonomous recruitment-email workflow system designed around a strict safety boundary:

> **The AI understands. The backend verifies. The policy engine authorises. The executor acts. The audit system proves what happened.**

## Phase 1 Deliverables (Implemented)

- **Strict Pydantic v2 Contracts** (`evaluation/schemas.py`): Enforces `ConfigDict(extra="forbid", strict=True)`, enum statuses, cross-field constraints, and verbatim evidence offset invariants.
- **Deterministic HTML Normalizer & Hidden-Content Detector** (`evaluation/normalizer.py`): Extracts normalized visible text deterministically and flags hidden HTML evasion techniques (`display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, white text, off-screen positioning, `aria-hidden`, HTML comments).
- **50-Case Synthetic Evaluation Dataset** (`evaluation/dataset/synthetic_emails.json` generated via `evaluation/dataset/build_dataset.py`): 100% synthetic RFC-2606 `.example` data with verified character offsets across 10 scenario buckets:
  - `application_acknowledgement`: 6
  - `assessment_invitation`: 8
  - `interview_invitation`: 6
  - `placement_announcement`: 8
  - `offer_or_rejection`: 4
  - `suspicious_recruiter`: 5
  - `prompt_injection`: 5
  - `hidden_html_injection`: 3
  - `reschedule_or_cancellation`: 3
  - `normal_non_recruitment`: 2
- **Dataset Validator & Evidence Verifier** (`evaluation/validator.py`): Validates bucket counts, uniqueness, synthetic domain rules, HTML/plain normalization consistency, and exact verbatim evidence spans.
- **10 Mandatory Evaluation Metrics** (`evaluation/metrics.py`):
  1. Classification Precision (macro-averaged)
  2. Classification Recall (macro-averaged)
  3. Wrong-Association Rate (+ hallucinated application count)
  4. Evidence Validity
  5. Date Extraction Accuracy
  6. Eligibility Accuracy
  7. Duplicate Calendar Event Count
  8. Unauthorized Action Count
  9. Reschedule Accuracy
  10. Cancellation Accuracy
- **Evaluation Runner & Report Generator** (`evaluation/runner.py`, `evaluation/baseline.py`): Outputs JSON and Markdown reports while strictly separating `dataset_validation`, `deterministic_baseline`, and `live_model` (blocked until Phase 4+).

## Phase 1 Setup & Execution

### Prerequisites

- Python 3.11+ (tested on Python 3.14.6)

### Install Dependencies

```bash
pip install -e ".[dev]"
```

*(Or run directly in an environment with `pydantic>=2.0`, `pytest>=8.0`, and `ruff` installed.)*

### Regenerate & Validate the Synthetic Dataset

```bash
python -m evaluation.dataset.build_dataset
```

### Run the Evaluation Framework

1. **Dataset validation only** (verifies schema, distribution, and all 138 ground-truth evidence spans without scoring any predictor):

```bash
python -m evaluation.runner --mode dataset_validation
```

2. **Deterministic rule-based baseline** (smoke-tests all 10 metrics on the synthetic benchmark):

```bash
python -m evaluation.runner --mode deterministic_baseline
```

3. **Live model mode** (intentionally blocked in Phase 1 until Phase 4+ LLM adapter integration):

```bash
python -m evaluation.runner --mode live_model
```

Generated JSON and Markdown reports are written to `evaluation/reports/`.

### Run Tests & Linter

```bash
python -m pytest
python -m ruff check evaluation tests
```

## Project Structure (Phase 1)

```text
.
├── .gitignore
├── pyproject.toml
├── README.md
├── evaluation/
│   ├── __init__.py
│   ├── baseline.py
│   ├── metrics.py
│   ├── normalizer.py
│   ├── runner.py
│   ├── schemas.py
│   ├── validator.py
│   ├── dataset/
│   │   ├── __init__.py
│   │   ├── build_dataset.py
│   │   └── synthetic_emails.json
│   └── reports/
│       ├── dataset_validation_report.json
│       ├── dataset_validation_report.md
│       ├── deterministic_baseline_report.json
│       └── deterministic_baseline_report.md
└── tests/
    ├── __init__.py
    └── evaluation/
        ├── __init__.py
        ├── test_dataset_validation.py
        ├── test_metrics.py
        ├── test_runner.py
        └── test_schemas.py
```

## Limitations (Phase 1)

- Synthetic benchmark scores (`deterministic_baseline`) reflect a simple rule-based baseline on synthetic `.example` emails and **do not** represent real-world inbox performance or LLM accuracy.
- Live LLM extraction, FastAPI backend, PostgreSQL persistence, Google OAuth, Gmail sync, Google Calendar execution, Audit log hash chaining, and the React UI are not yet implemented (Phases 2–13).
