#!/usr/bin/env python3
"""CLI entry point for the shared Hermes CSV quality-report engine."""

from cron.csv_quality_report import main


if __name__ == "__main__":
    raise SystemExit(main())
