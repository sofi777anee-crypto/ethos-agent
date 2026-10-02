"""Real-path tests for the CSV analyzer's no-write preflight."""

import json

import pytest

from cron.csv_quality_report import PREVIEW_ROW_LIMIT, preview


def _config(input_path, output_dir):
    return {
        "input_path": str(input_path),
        "output_dir": str(output_dir),
        "required_columns": "id,amount",
        "duplicate_key_columns": "id",
        "stale_date_column": "none",
        "stale_after_days": "30",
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
