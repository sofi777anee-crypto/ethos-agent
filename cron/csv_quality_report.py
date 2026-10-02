#!/usr/bin/env python3
"""Shared CSV validator for scheduled reports and dashboard preflight previews."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import tempfile
import uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from itertools import islice
from pathlib import Path
from typing import Any

_MAX_REPORTED_FINDINGS = 20_000
PREVIEW_ROW_LIMIT = 200
_PREVIEW_FINDING_LIMIT = 20


def _columns(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        normalized = value.strip()
        if normalized.lower() in {"", "none", "all", "entire row"}:
            return []
        result = [part.strip() for part in normalized.split(",") if part.strip()]
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        result = [item.strip() for item in value if item.strip()]
    else:
        raise ValueError(f"{field} must be a comma-separated string or a list of strings")
    if len(set(result)) != len(result):
        raise ValueError(f"{field} contains duplicate column names")
    return result


def _parse_date(value: str, field: str) -> date:
    raw = value.strip()
    try:
        if "T" in raw or " " in raw:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"{field} must use an ISO date or timestamp; got {raw!r}") from exc


def _date_cell(value: str) -> date | None:
    raw = value.strip()
    if not raw:
        return None
    try:
        if "T" in raw or " " in raw:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _markdown_cell(value: Any) -> str:
    text = escape(str(value).replace("\r", " ").replace("\n", " "), quote=True)
    return (
        text.replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("`", "&#96;")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )[:240]


def _record_key(row: list[str], header_index: dict[str, int], key_columns: list[str]) -> str:
    if not key_columns:
        return ""
    return "; ".join(
        f"{name}={row[header_index[name]] if header_index[name] < len(row) else ''}"[:180]
        for name in key_columns
    )


def _write_report(output_dir: Path, input_name: str, row_count: int,
                  counts: Counter[str], findings: list[dict[str, Any]],
                  total_findings: int, as_of: date) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = output_dir / f"csv-quality-report-{stamp}-{uuid.uuid4().hex[:8]}.md"
    lines = [
        "# CSV data-quality report",
        "",
        f"- Source file: `{_markdown_cell(input_name)}`",
        f"- Generated (UTC): `{datetime.now(timezone.utc).isoformat(timespec='seconds')}`",
        f"- As-of date: `{as_of.isoformat()}`",
        f"- Data records analyzed: **{row_count}**",
        f"- Findings: **{total_findings}**",
        "",
        "## Findings by check",
        "",
        "| Check | Count |",
        "|---|---:|",
    ]
    if counts:
        lines.extend(f"| {_markdown_cell(check)} | {count} |" for check, count in sorted(counts.items()))
    else:
        lines.append("| No exceptions found | 0 |")
    lines.extend(["", "## Detail", ""])
    if not findings:
        lines.append("No configured exceptions were found.")
    else:
        lines.extend([
            "| CSV row | Check | Column | Configured key | Note |",
            "|---:|---|---|---|---|",
        ])
        for finding in findings:
            lines.append(
                "| {row} | {check} | {column} | {key} | {note} |".format(
                    row=finding["row"],
                    check=_markdown_cell(finding["check"]),
                    column=_markdown_cell(finding["column"]),
                    key=_markdown_cell(finding["record_key"]),
                    note=_markdown_cell(finding["note"]),
                )
            )
    if total_findings > len(findings):
        lines.extend(["", f"_Showing the first {len(findings)} of {total_findings} findings._"])
    lines.extend(["", "This report is read-only; the source CSV was not changed.", ""])
    content = "\n".join(lines)

    output_dir.mkdir(parents=True, exist_ok=True)
    if not output_dir.is_dir():
        raise ValueError(f"output_dir is not a directory: {output_dir}")
    fd, temp_name = tempfile.mkstemp(prefix=".csv-quality-", suffix=".tmp", dir=output_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return target


def analyze(
    config: dict[str, Any],
    *,
    write_report: bool = True,
    row_limit: int | None = None,
    finding_limit: int = _MAX_REPORTED_FINDINGS,
) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ValueError("configuration must be a JSON object")

    raw_input = str(config.get("input_path") or "").strip()
    raw_output = str(config.get("output_dir") or "").strip()
    if not raw_input:
        raise ValueError("input_path is required")
    if not raw_output:
        raise ValueError("output_dir is required")

    input_path = Path(raw_input).expanduser()
    if not input_path.is_absolute():
        raise ValueError("input_path must be absolute")
    try:
        input_path = input_path.resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"input file is unavailable: {input_path}") from exc
    if not input_path.is_file():
        raise ValueError(f"input_path is not a regular file: {input_path}")

    output_dir = Path(raw_output).expanduser()
    if not output_dir.is_absolute():
        raise ValueError("output_dir must be absolute (or begin with ~)")
    output_dir = output_dir.resolve()
    if output_dir.exists() and not output_dir.is_dir():
        raise ValueError(f"output_dir is not a directory: {output_dir}")
    output_dir_status = "ready"
    if not output_dir.exists():
        parent = output_dir.parent
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
            raise ValueError("output_dir cannot be created: no writable parent directory")
        output_dir_status = "will_be_created"
    elif not os.access(output_dir, os.W_OK | os.X_OK):
        raise ValueError("output_dir is not writable")

    required_columns = _columns(config.get("required_columns", "all"), "required_columns")
    duplicate_key_columns = _columns(
        config.get("duplicate_key_columns", "entire row"), "duplicate_key_columns"
    )
    stale_date_column = str(config.get("stale_date_column") or "").strip()
    if stale_date_column.lower() in {"none", "all"}:
        stale_date_column = ""
    try:
        stale_days = int(config.get("stale_after_days", 30))
    except (TypeError, ValueError) as exc:
        raise ValueError("stale_after_days must be a positive integer") from exc
    if stale_days < 1 or stale_days > 36_500:
        raise ValueError("stale_after_days must be between 1 and 36500")

    raw_as_of = str(config.get("as_of_date") or "").strip()
    as_of = _parse_date(raw_as_of, "as_of_date") if raw_as_of else datetime.now(timezone.utc).date()

    findings: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    total_findings = 0
    row_count = 0
    seen: dict[tuple[str, ...], int] = {}

    def add_finding(row: int, check: str, column: str, record_key: str, note: str) -> None:
        nonlocal total_findings
        total_findings += 1
        counts[check] += 1
        if len(findings) < finding_limit:
            findings.append({
                "row": row, "check": check, "column": column,
                "record_key": record_key, "note": note,
            })

    try:
        with input_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader, None)
            if not header:
                raise ValueError("CSV is empty or has no header row")
            header = [str(cell).strip() for cell in header]
            if any(not cell for cell in header):
                raise ValueError("CSV header contains an empty column name")
            if len(set(header)) != len(header):
                raise ValueError("CSV header contains duplicate column names")
            header_index = {name: index for index, name in enumerate(header)}

            missing_required = sorted(set(required_columns) - set(header))
            missing_keys = sorted(set(duplicate_key_columns) - set(header))
            if stale_date_column and stale_date_column not in header_index:
                raise ValueError(f"stale_date_column not found in CSV header: {stale_date_column}")
            if missing_required:
                raise ValueError(f"required_columns not found in CSV header: {', '.join(missing_required)}")
            if missing_keys:
                raise ValueError(f"duplicate_key_columns not found in CSV header: {', '.join(missing_keys)}")

            columns_to_check = required_columns or header
            duplicate_columns = duplicate_key_columns
            stale_cutoff = as_of - timedelta(days=stale_days)

            rows_to_scan = reader if row_limit is None else islice(reader, row_limit)
            for row_number, raw_row in enumerate(rows_to_scan, start=2):
                row_count += 1
                malformed = len(raw_row) != len(header)
                row = list(raw_row[:len(header)])
                if len(row) < len(header):
                    row.extend([""] * (len(header) - len(row)))
                record_key = _record_key(row, header_index, duplicate_columns)

                if malformed:
                    add_finding(
                        row_number, "malformed_row", "*", record_key,
                        f"expected {len(header)} fields; found {len(raw_row)}",
                    )

                for column in columns_to_check:
                    if not row[header_index[column]].strip():
                        add_finding(row_number, "missing_value", column, record_key, "required value is blank")

                if duplicate_columns:
                    key = tuple(row[header_index[name]].strip() for name in duplicate_columns)
                    # Empty business keys are already reported as missing and must not all
                    # collapse into one misleading duplicate group.
                    check_duplicate = all(key)
                else:
                    key = tuple(cell.strip() for cell in raw_row)
                    check_duplicate = True
                if check_duplicate:
                    previous_row = seen.get(key)
                    if previous_row is None:
                        seen[key] = row_number
                    else:
                        add_finding(
                            row_number, "duplicate_record",
                            ", ".join(duplicate_columns) if duplicate_columns else "*",
                            record_key, f"same key or full row as CSV row {previous_row}",
                        )

                if stale_date_column:
                    value = row[header_index[stale_date_column]].strip()
                    if value:
                        parsed = _date_cell(value)
                        if parsed is None:
                            add_finding(
                                row_number, "invalid_date", stale_date_column, record_key,
                                "value is not an ISO date or timestamp",
                            )
                        elif parsed < stale_cutoff:
                            add_finding(
                                row_number, "stale_date", stale_date_column, record_key,
                                f"date is older than the {stale_days}-day threshold",
                            )
    except csv.Error as exc:
        raise ValueError(f"CSV could not be parsed: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 or UTF-8 with BOM") from exc
    except OSError as exc:
        raise ValueError("input file could not be read") from exc

    report_path = None
    if write_report:
        report_path = _write_report(
            output_dir, input_path.name, row_count, counts, findings, total_findings, as_of
        )
    result = {
        "input_file": input_path.name,
        "row_count": row_count,
        "finding_count": total_findings,
        "counts": dict(sorted(counts.items())),
        "findings_truncated": total_findings > len(findings),
        "report_path": str(report_path) if report_path else None,
    }
    if not write_report:
        result.update({
            "columns": header,
            "records_scanned": row_count,
            "sample_limit": row_limit,
            "sample_limited": row_limit is not None and row_count >= row_limit,
            "output_dir_status": output_dir_status,
            # Never return configured key values or raw CSV cells to the browser.
            "sample_findings": [
                {key: finding[key] for key in ("row", "check", "column", "note")}
                for finding in findings
            ],
        })
    return result


def preview(config: dict[str, Any]) -> dict[str, Any]:
    """Validate settings and check a bounded sample without writing or exposing CSV values."""
    return analyze(
        config,
        write_report=False,
        row_limit=PREVIEW_ROW_LIMIT,
        finding_limit=_PREVIEW_FINDING_LIMIT,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="-", help="JSON config file, or '-' to read JSON from stdin")
    args = parser.parse_args(argv)
    try:
        if args.config == "-":
            config = json.load(sys.stdin)
        else:
            with Path(args.config).expanduser().open("r", encoding="utf-8") as stream:
                config = json.load(stream)
        result = analyze(config)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
