#!/usr/bin/env python3
"""Check the host prerequisites for Hermes' APK build worker.

This script never installs packages and never prints environment values. It is
safe to run as a readiness probe in a worker image or deployment health check.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path


def sdk_root() -> Path | None:
    for value in (os.getenv("ANDROID_SDK_ROOT"), os.getenv("ANDROID_HOME")):
        if value and Path(value).is_dir():
            return Path(value).resolve()
    return None


def sdk_tool(sdk: Path | None, name: str) -> bool:
    if shutil.which(name):
        return True
    return bool(sdk and any(path.is_file() for path in (sdk / "build-tools").glob(f"*/{name}")))


def main() -> int:
    sdk = sdk_root()
    java = bool(shutil.which("java"))
    gradle = bool(shutil.which("gradle"))
    adb = bool(shutil.which("adb")) or bool(sdk and (sdk / "platform-tools" / "adb").is_file())
    apksigner = sdk_tool(sdk, "apksigner")
    zipalign = sdk_tool(sdk, "zipalign")
    signing_dir = bool(os.getenv("HERMES_APK_SIGNING_KEY_DIR", "").strip())
    result = {
        "ready": bool(java and gradle and sdk),
        "java": java,
        "gradle": gradle,
        "android_sdk": bool(sdk),
        "adb": adb,
        "preview_ready": adb,
        "apksigner": apksigner,
        "zipalign": zipalign,
        "release_ready": bool(java and gradle and sdk and apksigner and zipalign and signing_dir),
        "signing": "release-configured" if signing_dir else "debug-only",
        "missing": [name for name, present in (("java", java), ("gradle", gradle), ("android_sdk", bool(sdk))) if not present],
    }
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
