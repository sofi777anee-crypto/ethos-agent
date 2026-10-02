"""Real-path tests for the CSV analyzer's no-write preflight."""

import json
from pathlib import Path

import pytest

from cron.csv_quality_report import (
    PREVIEW_ROW_LIMIT,
    analyze,
    csv_quality_history_key,
    list_csv_quality_history,
    preview,
)


def _config(input_path, output_dir):
    return {
        "input_path": str(input_path),
        "output_dir": str(output_dir),
        "required_columns": "id,amount",
        "duplicate_key_columns": "id",
        "stale_date_column": "none",
        "stale_after_days": "30",
        "alert_threshold": "0",
    }


def test_preview_checks_only_a_bounded_sample_and_writes_nothing(tmp_path):
    source = tmp_path / "orders.csv"
    source.write_text(
        "id,amount,notes\n"
        + "1,,PRIVATE-CELL-CONTENT\n"
        + "".join(f"{row},{row * 10},PRIVATE-CELL-CONTENT\n" for row in range(2, PREVIEW_ROW_LIMIT + 3)),
        encoding="utf-8",
    )
    output_dir = tmp_path / "reports" / "orders"

    result = preview(_config(source, output_dir))

    assert result["input_file"] == "orders.csv"
    assert result["columns"] == ["id", "amount", "notes"]
    assert result["records_scanned"] == PREVIEW_ROW_LIMIT
    assert result["sample_limit"] == PREVIEW_ROW_LIMIT
    assert result["sample_limited"] is True
    assert result["counts"]["missing_value"] == 1
    assert result["output_dir_status"] == "will_be_created"
    assert result["report_path"] is None
    assert result["sample_findings"][0] == {
        "row": 2,
        "check": "missing_value",
        "column": "amount",
        "note": "required value is blank",
    }
    assert "PRIVATE-CELL-CONTENT" not in json.dumps(result)
    assert not output_dir.exists()
    assert source.read_text(encoding="utf-8").startswith("id,amount,notes\n")


def test_preview_checks_a_small_file_completely_and_validates_columns(tmp_path):
    source = tmp_path / "small.csv"
    source.write_text("id,amount\n1,10\n2,20\n", encoding="utf-8")
    output_dir = tmp_path / "reports"
    output_dir.mkdir()

    result = preview(_config(source, output_dir))
    assert result["records_scanned"] == 2
    assert result["sample_limited"] is False
    assert result["output_dir_status"] == "ready"

    invalid = _config(source, output_dir)
    invalid["required_columns"] = "missing_column"
    with pytest.raises(ValueError, match="required_columns not found"):
        preview(invalid)


def test_preview_rejects_an_output_path_that_is_a_file(tmp_path):
    source = tmp_path / "small.csv"
    source.write_text("id\n1\n", encoding="utf-8")
    output_file = tmp_path / "not-a-directory"
    output_file.write_text("unchanged", encoding="utf-8")

    with pytest.raises(ValueError, match="output_dir is not a directory"):
        preview(_config(source, output_file))

    assert output_file.read_text(encoding="utf-8") == "unchanged"


@pytest.mark.parametrize("threshold", ["-1", "1.5", "many", "1000001"])
def test_preview_rejects_invalid_alert_threshold(tmp_path, threshold):
    source = tmp_path / "small.csv"
    source.write_text("id,amount\n1,10\n", encoding="utf-8")
    config = _config(source, tmp_path / "reports")
    config["alert_threshold"] = threshold

    with pytest.raises(ValueError, match="alert_threshold must be an integer"):
        preview(config)


def test_scheduled_runs_record_value_free_history_and_compare_findings(tmp_path):
    source = tmp_path / "orders.csv"
    source.write_text("id,amount,notes\n1,,PRIVATE-CELL\n2,20,ordinary\n", encoding="utf-8")
    output_dir = tmp_path / "reports"
    config = _config(source, output_dir)

    first = analyze(config)
    assert first["finding_count"] == 1
    assert first["alert_exceeded"] is True
    assert first["alert_threshold"] == 0
    assert first["previous_finding_count"] is None
    assert first["finding_delta"] is None
    assert first["history_recorded"] is True
    report = Path(first["report_path"]).read_text(encoding="utf-8")
    assert "Threshold alert: **EXCEEDED**" in report

    source.write_text("id,amount,notes\n1,10,private-too\n2,20,ordinary\n", encoding="utf-8")
    next_config = {**config, "alert_threshold": "5"}
    second = analyze(next_config)
    assert second["finding_count"] == 0
    assert second["alert_exceeded"] is False
    assert second["previous_finding_count"] == 1
    assert second["finding_delta"] == -1

    key = csv_quality_history_key(config)
    history = list_csv_quality_history(output_dir, key, limit=10)
    assert [run["finding_count"] for run in history] == [0, 1]
    assert [run["finding_delta"] for run in history] == [-1, None]
    assert history[0]["alert_threshold"] == 5
    assert history[1]["alert_exceeded"] is True
    assert str(source) not in json.dumps(history)
    assert "PRIVATE-CELL" not in json.dumps(history)

    different_checks = {**config, "required_columns": "id"}
    assert list_csv_quality_history(
        output_dir, csv_quality_history_key(different_checks), limit=10
    ) == []
