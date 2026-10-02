#!/usr/bin/env python3
"""CLI entry point for the shared Hermes CSV quality-report engine."""

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def _load_engine_main():
    # Search the source checkout first, then installed package roots. Loading
    # the stdlib-only module by path avoids importing cron/__init__.py and its
    # unrelated scheduler dependencies when this standalone skill is invoked.
    roots = [*Path(__file__).resolve().parents]
    roots.extend(Path(item) for item in sys.path if item)
    for root in roots:
        engine = root / "cron" / "csv_quality_report.py"
        if not engine.is_file():
            continue
        spec = spec_from_file_location("_hermes_csv_quality_report", engine)
        if spec is None or spec.loader is None:
            continue
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.main
    raise ImportError("could not locate Hermes cron/csv_quality_report.py")


main = _load_engine_main()


if __name__ == "__main__":
    raise SystemExit(main())
