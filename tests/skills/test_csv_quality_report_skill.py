"""Real-path tests for the dependency-free CSV quality report helper."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "skills/productivity/csv-quality-report/scripts/analyze_csv.py"


def run_report(tmp_path: Path, csv_text: str, config: dict):
    source = tmp_path / "input.csv"
    source.write_text(csv_text, encoding="utf-8", newline="")
    output_dir = tmp_path / "reports"
    payload = {
        "input_path": str(source),
        "output_dir": str(output_dir),
        "as_of_date": "2026-10-02",
        **config,
    }
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--config", "-"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )
    return source, output_dir, result


def test_reports_missing_values_duplicates_stale_and_invalid_dates(tmp_path):
    source, output_dir, result = run_report(
        tmp_path,
        "order_id,created_at,amount\nA1,2026-09-20,10\nA1,2026-08-01,\nA2,not-a-date,4\n",
        {
            "required_columns": "all",
            "duplicate_key_columns": "order_id",
            "stale_date_column": "created_at",
            "stale_after_days": 30,
        },
    )

    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["row_count"] == 3
    assert summary["counts"] == {
        "duplicate_record": 1,
        "invalid_date": 1,
        "missing_value": 1,
        "stale_date": 1,
    }
    report = Path(summary["report_path"])
    assert report.parent == output_dir
    report_text = report.read_text(encoding="utf-8")
    assert "CSV row" in report_text
    assert "same key or full row as CSV row 2" in report_text
    assert "date is older than the 30-day threshold" in report_text
    assert "source CSV was not changed" in report_text
    assert source.read_text(encoding="utf-8").endswith("A2,not-a-date,4\n")


def test_entire_row_duplicates_and_malformed_record_are_reported(tmp_path):
    _, _, result = run_report(
        tmp_path,
        "id,name\n1,Ada\n1,Ada\n2\n",
        {"required_columns": "all", "duplicate_key_columns": "entire row"},
    )

    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["counts"]["duplicate_record"] == 1
    assert summary["counts"]["malformed_row"] == 1
    assert summary["counts"]["missing_value"] == 1


def test_unconfigured_date_check_is_skipped_and_empty_findings_are_valid(tmp_path):
    _, _, result = run_report(
        tmp_path,
        "id,note\n1,ok\n2,done\n",
        {"required_columns": "all", "duplicate_key_columns": "id", "stale_date_column": "none"},
    )

    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["finding_count"] == 0
    assert summary["counts"] == {}
    assert "No configured exceptions were found" in Path(summary["report_path"]).read_text(encoding="utf-8")


def test_missing_configured_column_fails_without_creating_report(tmp_path):
    _, output_dir, result = run_report(
        tmp_path,
        "order_id,name\n1,Ada\n",
        {"required_columns": "account_id", "duplicate_key_columns": "order_id"},
    )

    assert result.returncode == 2
    assert "required_columns not found" in json.loads(result.stderr)["error"]
    assert not output_dir.exists()


def test_csv_key_markup_is_escaped_in_markdown_report(tmp_path):
    _, _, result = run_report(
        tmp_path,
        'id,note\n"<script>alert(1)</script>",first\n"<script>alert(1)</script>",second\n',
        {"required_columns": "all", "duplicate_key_columns": "id"},
    )

    assert result.returncode == 0, result.stderr
    report = Path(json.loads(result.stdout)["report_path"]).read_text(encoding="utf-8")
    assert "<script>" not in report
    assert "&lt;script&gt;" in report


def test_rejects_relative_paths_and_invalid_threshold(tmp_path):
    source = tmp_path / "input.csv"
    source.write_text("id\n1\n", encoding="utf-8")
    base = {"input_path": str(source), "output_dir": str(tmp_path / "reports")}
    for override, message in [
        ({"input_path": "relative.csv"}, "input_path must be absolute"),
        ({"stale_after_days": 0, "stale_date_column": "id"}, "between 1 and 36500"),
    ]:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--config", "-"],
            input=json.dumps({**base, **override}),
            capture_output=True,
            text=True,
            check=False,
            cwd=tmp_path,
        )
        assert result.returncode == 2
        assert message in json.loads(result.stderr)["error"]
