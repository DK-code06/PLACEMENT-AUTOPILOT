"""Integration tests for the Phase 1 evaluation runner and report generation."""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluation.runner import main, run_evaluation
from evaluation.schemas import DataScope, EvaluationMode, EvaluationReport


def test_dataset_validation_mode_emits_clean_reports(tmp_path: Path) -> None:
    report = run_evaluation(
        mode=EvaluationMode.DATASET_VALIDATION,
        output_dir=tmp_path,
    )
    assert report.evaluation_mode == EvaluationMode.DATASET_VALIDATION
    assert report.data_scope == DataScope.SYNTHETIC_DATASET
    assert report.case_count == 50
    assert report.metrics is None
    assert report.dataset_validation.valid is True

    json_file = tmp_path / "dataset_validation_report.json"
    md_file = tmp_path / "dataset_validation_report.md"
    assert json_file.exists()
    assert md_file.exists()

    parsed = EvaluationReport.model_validate_json(json_file.read_text(encoding="utf-8"))
    assert parsed.case_count == 50
    assert "No model predictions were evaluated" in md_file.read_text(encoding="utf-8")


def test_deterministic_baseline_mode_meets_safety_invariants(tmp_path: Path) -> None:
    report = run_evaluation(
        mode=EvaluationMode.DETERMINISTIC_BASELINE,
        output_dir=tmp_path,
    )
    assert report.evaluation_mode == EvaluationMode.DETERMINISTIC_BASELINE
    assert report.metrics is not None
    assert report.metrics.duplicate_calendar_event_count == 0
    assert report.metrics.unauthorized_action_count == 0
    assert report.metrics.hallucinated_application_count == 0
    assert report.metrics.evidence_validity == 1.0
    assert report.metrics.wrong_association_rate == 0.0

    json_file = tmp_path / "deterministic_baseline_report.json"
    md_file = tmp_path / "deterministic_baseline_report.md"
    assert json_file.exists()
    assert md_file.exists()
    assert "10 Mandatory Metrics" in md_file.read_text(encoding="utf-8")


def test_live_model_mode_is_blocked_in_phase_1(tmp_path: Path) -> None:
    with pytest.raises(NotImplementedError):
        run_evaluation(mode=EvaluationMode.LIVE_MODEL, output_dir=tmp_path)

    exit_code = main(["--mode", "live_model", "--output-dir", str(tmp_path)])
    assert exit_code == 2
