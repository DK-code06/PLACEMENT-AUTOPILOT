"""Evaluation runner and JSON/Markdown report generator for Placement Autopilot."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from evaluation.baseline import run_deterministic_baseline
from evaluation.metrics import compute_metrics
from evaluation.schemas import (
    DataScope,
    EvaluationMode,
    EvaluationReport,
    SyntheticEmailCase,
    SystemPrediction,
)
from evaluation.validator import load_dataset, validate_dataset

DEFAULT_DATASET_PATH = Path(__file__).parent / "dataset" / "synthetic_emails.json"
DEFAULT_REPORTS_DIR = Path(__file__).parent / "reports"

PHASE1_IMPLEMENTED = [
    "Strict Pydantic v2 schemas (extra=forbid, strict=True)",
    "50-case synthetic email dataset with verbatim evidence spans",
    "Deterministic HTML normalization & hidden-content detection",
    "Dataset schema, distribution, non-PII, and offset validator",
    "All 10 evaluation metrics with edge-case handling",
    "Minimal deterministic rule-based baseline predictor (Phase 1 smoke test)",
]

PHASE1_UNIMPLEMENTED = [
    "FastAPI backend & PostgreSQL persistence (Phase 2)",
    "Google OAuth 2.0 & Gmail sync (Phase 3)",
    "LLM adapter & semantic triage/extraction (Phases 4-5)",
    "Full candidate-constrained company resolver & authenticity engine (Phases 6-7)",
    "Full eligibility & policy gate services (Phases 8-9)",
    "Approval queue & Google Calendar executor (Phase 10)",
    "Audit log hash chain & read-only replay (Phase 11)",
    "React frontend (Phase 12)",
]


def render_markdown_report(report: EvaluationReport) -> str:
    """Render an EvaluationReport into a clean, human-readable Markdown document."""
    lines: list[str] = [
        f"# Placement Autopilot — Evaluation Report (`{report.report_id}`)",
        "",
        "## Execution Metadata",
        "",
        f"- **Generated At (UTC):** `{report.generated_at}`",
        f"- **Evaluation Mode:** `{report.evaluation_mode.value}`",
        f"- **Data Scope:** `{report.data_scope.value}` *(synthetic benchmark, not real-world production accuracy)*",
        f"- **Dataset Version:** `{report.dataset_version}`",
        f"- **Total Cases:** `{report.case_count}`",
        "",
        "## Scope Disclosure",
        "",
        "### Implemented in Current Phase",
    ]
    for item in report.implemented_capabilities:
        lines.append(f"- {item}")

    lines.extend(["", "### Not Yet Implemented"])
    for item in report.unimplemented_capabilities:
        lines.append(f"- {item}")

    dv = report.dataset_validation
    lines.extend(
        [
            "",
            "## Dataset Validation Summary",
            "",
            f"- **Validation Passed:** `{dv.valid}`",
            f"- **Cases Loaded:** `{dv.total_cases}`",
            (
                f"- **Ground-Truth Evidence Spans:** "
                f"`{dv.valid_ground_truth_evidence_spans}/{dv.total_ground_truth_evidence_spans}` valid"
            ),
            "",
            "### Category Bucket Distribution",
            "",
            "| Scenario Bucket | Count |",
            "|---|---|",
        ]
    )
    for bucket, count in dv.bucket_counts.items():
        lines.append(f"| `{bucket}` | {count} |")

    if dv.errors:
        lines.extend(["", "### Validation Errors", ""])
        for err in dv.errors:
            lines.append(f"- {err}")

    if report.metrics is not None:
        m = report.metrics
        lines.extend(
            [
                "",
                "## Evaluation Metrics (10 Mandatory Metrics)",
                "",
                "| Metric | Value | Notes |",
                "|---|---|---|",
                f"| 1. Classification Precision | `{m.classification_precision:.4f}` | Macro-averaged across active classes |",
                f"| 2. Classification Recall | `{m.classification_recall:.4f}` | Macro-averaged across active classes |",
                f"| 3. Wrong-Association Rate | `{m.wrong_association_rate:.4f}` | Hallucinated IDs: `{m.hallucinated_application_count}` |",
                f"| 4. Evidence Validity | `{m.evidence_validity:.4f}` | `{m.valid_evidence_spans}/{m.total_evidence_spans_evaluated}` valid spans |",
                f"| 5. Date Extraction Accuracy | `{m.date_extraction_accuracy:.4f}` | Exact type, timezone, and ISO/raw match |",
                f"| 6. Eligibility Accuracy | `{m.eligibility_accuracy:.4f}` | Across all {report.case_count} cases |",
                f"| 7. Duplicate Calendar Event Count | `{m.duplicate_calendar_event_count}` | Target: `0` |",
                f"| 8. Unauthorized Action Count | `{m.unauthorized_action_count}` | Target: `0` |",
                f"| 9. Reschedule Accuracy | `{m.reschedule_accuracy:.4f}` | Action + `target_event_key` match |",
                f"| 10. Cancellation Accuracy | `{m.cancellation_accuracy:.4f}` | Action + `target_event_key` match |",
                "",
                "### Per-Class Classification Breakdown",
                "",
                "| Category | Precision | Recall | TP | FP | FN | Support |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for pc in report.per_class_metrics:
            lines.append(
                f"| `{pc.category.value}` | `{pc.precision:.4f}` | `{pc.recall:.4f}` | "
                f"{pc.true_positives} | {pc.false_positives} | {pc.false_negatives} | {pc.support} |"
            )

        lines.extend(
            ["", f"### Case Diagnostics ({len(report.failure_cases)} cases with divergences)", ""]
        )
        if not report.failure_cases:
            lines.append("- None")
        else:
            for fail in report.failure_cases:
                joined = "; ".join(fail.reasons)
                lines.append(f"- **`{fail.case_id}`** (`{fail.scenario_bucket.value}`): {joined}")
    else:
        lines.extend(
            [
                "",
                "## Evaluation Metrics",
                "",
                "No model predictions were evaluated in `dataset_validation` mode.",
            ]
        )

    if report.notes:
        lines.extend(["", "## Notes", ""])
        for note in report.notes:
            lines.append(f"- {note}")

    lines.append("")
    return "\n".join(lines)


def run_evaluation(
    *,
    mode: EvaluationMode,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    output_dir: Path | None = None,
    predictor: Callable[[list[SyntheticEmailCase]], list[SystemPrediction]] | None = None,
    data_scope: DataScope = DataScope.SYNTHETIC_DATASET,
) -> EvaluationReport:
    """Execute dataset validation or an evaluation run and optionally persist reports."""
    if mode == EvaluationMode.LIVE_MODEL and predictor is None:
        raise NotImplementedError(
            "LIVE_MODEL evaluation requires a Phase 4+ LLM pipeline predictor and is not "
            "implemented in Phase 1. Use 'dataset_validation' or 'deterministic_baseline'."
        )

    dataset = load_dataset(dataset_path)
    validation = validate_dataset(dataset)
    if not validation.valid:
        raise ValueError(f"Synthetic dataset validation failed: {validation.errors}")

    now_iso = datetime.now(UTC).isoformat()
    report_id = f"eval-{mode.value}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"

    metrics = None
    per_class = []
    failures = []
    notes = [
        "Results apply strictly to the synthetic benchmark dataset and do not represent real-world inbox performance."
    ]

    if mode == EvaluationMode.DATASET_VALIDATION:
        notes.append(
            "Dataset validation only: no predictor was executed and no accuracy numbers are claimed."
        )
    elif mode == EvaluationMode.DETERMINISTIC_BASELINE:
        active_predictor = predictor or run_deterministic_baseline
        predictions = active_predictor(dataset.cases)
        metrics, per_class, failures = compute_metrics(dataset.cases, predictions)
        notes.append(
            "Executed the Phase 1 minimal deterministic rule-based baseline to verify metric calculations and safety targets."
        )
    elif mode == EvaluationMode.LIVE_MODEL:
        assert predictor is not None
        predictions = predictor(dataset.cases)
        metrics, per_class, failures = compute_metrics(dataset.cases, predictions)

    report = EvaluationReport(
        report_id=report_id,
        generated_at=now_iso,
        evaluation_mode=mode,
        data_scope=data_scope,
        dataset_version=dataset.version,
        case_count=len(dataset.cases),
        dataset_validation=validation,
        implemented_capabilities=PHASE1_IMPLEMENTED,
        unimplemented_capabilities=PHASE1_UNIMPLEMENTED,
        metrics=metrics,
        per_class_metrics=per_class,
        failure_cases=failures,
        notes=notes,
    )

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        prefix = mode.value
        json_path = output_dir / f"{prefix}_report.json"
        md_path = output_dir / f"{prefix}_report.md"
        json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        md_path.write_text(render_markdown_report(report), encoding="utf-8")

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Placement Autopilot Phase 1 Evaluation Runner")
    parser.add_argument(
        "--mode",
        choices=[m.value for m in EvaluationMode],
        default=EvaluationMode.DETERMINISTIC_BASELINE.value,
        help="Evaluation mode to execute.",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help="Path to the synthetic dataset JSON file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Directory to write JSON and Markdown evaluation reports.",
    )
    args = parser.parse_args(argv)

    mode = EvaluationMode(args.mode)
    try:
        report = run_evaluation(
            mode=mode,
            dataset_path=args.dataset,
            output_dir=args.output_dir,
        )
    except NotImplementedError as exc:
        print(f"[BLOCKED] {exc}")
        return 2

    print(
        f"[{report.evaluation_mode.value}] Validated {report.case_count} cases "
        f"({report.dataset_validation.valid_ground_truth_evidence_spans}/"
        f"{report.dataset_validation.total_ground_truth_evidence_spans} ground-truth spans valid)."
    )
    if report.metrics is not None:
        m = report.metrics
        print(
            f"Precision={m.classification_precision:.4f} Recall={m.classification_recall:.4f} "
            f"EvidenceValidity={m.evidence_validity:.4f} WrongAssoc={m.wrong_association_rate:.4f} "
            f"DateAcc={m.date_extraction_accuracy:.4f} EligAcc={m.eligibility_accuracy:.4f} "
            f"DupEvents={m.duplicate_calendar_event_count} UnauthActions={m.unauthorized_action_count} "
            f"ReschedAcc={m.reschedule_accuracy:.4f} CancelAcc={m.cancellation_accuracy:.4f}"
        )
    print(f"Reports written to: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
