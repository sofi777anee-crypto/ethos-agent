"""Version-management helpers for Website Builder projects."""
from __future__ import annotations

import difflib
import shutil
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from ethos_cli.web_routers import website_projects

router = APIRouter()


def _project(request: Request, project_id: str) -> tuple[Path, dict[str, Any]]:
    project = website_projects._project_dir(project_id)
    meta = website_projects._require_owned(project, request)
    return project, meta


def _version(meta: dict[str, Any], value: str) -> str:
    if value not in (meta.get("versions") or []):
        raise HTTPException(404, "Project version not found")
    return value


@router.get("/api/website-projects/{project_id}/versions")
async def list_versions(request: Request, project_id: str) -> dict[str, Any]:
    _, meta = _project(request, project_id)
    return {"versions": [website_projects._version_info(meta, str(version)) for version in (meta.get("versions") or [])], "active_version": meta.get("active_version")}


@router.patch("/api/website-projects/{project_id}/versions/{version}/label")
async def label_version(request: Request, project_id: str, version: str, body: dict[str, Any]) -> dict[str, Any]:
    website_projects._require_website_creation(request)
    project, meta = _project(request, project_id)
    version = _version(meta, version)
    label = str(body.get("label") or "").strip()[:80]
    if not label:
        raise HTTPException(400, "Version label is required")
    labels = dict(meta.get("version_labels") or {})
    labels[version] = label
    meta["version_labels"] = labels
    meta["updated_at"] = time.time()
    website_projects._write_meta(project, meta)
    return website_projects._project_summary(project)


@router.get("/api/website-projects/{project_id}/versions/diff")
async def diff_versions(request: Request, project_id: str, from_version: str, to_version: str) -> dict[str, Any]:
    project, meta = _project(request, project_id)
    from_version = _version(meta, from_version)
    to_version = _version(meta, to_version)
    left = project / "versions" / from_version
    right = project / "versions" / to_version
    paths = sorted({p.relative_to(left).as_posix() for p in left.rglob("*") if p.is_file()} | {p.relative_to(right).as_posix() for p in right.rglob("*") if p.is_file()})
    changes = []
    for relative in paths:
        old = (left / relative).read_text(encoding="utf-8", errors="replace") if (left / relative).is_file() else ""
        new = (right / relative).read_text(encoding="utf-8", errors="replace") if (right / relative).is_file() else ""
        if old != new:
            changes.append({"path": relative, "diff": "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), fromfile=f"{from_version}/{relative}", tofile=f"{to_version}/{relative}"))})
    return {"from": website_projects._version_info(meta, from_version), "to": website_projects._version_info(meta, to_version), "changed_files": [item["path"] for item in changes], "changes": changes}


@router.post("/api/website-projects/{project_id}/versions/{version}/restore")
async def restore_version(request: Request, project_id: str, version: str) -> dict[str, Any]:
    website_projects._require_website_creation(request)
    project, meta = _project(request, project_id)
    version = _version(meta, version)
    snapshot = (project / "versions" / version).resolve()
    source = (project / "source").resolve()
    if not snapshot.is_dir():
        raise HTTPException(404, "Version snapshot not found")
    if source.exists():
        shutil.rmtree(source)
    shutil.copytree(snapshot, source, ignore=shutil.ignore_patterns("node_modules", "dist"))
    meta.update(status="Draft", phase="restored", progress=0, active_version=version, updated_at=time.time(), last_error=None)
    meta["last_change"] = {"operation": "restore", "changed_files": sorted(str(p.relative_to(source)) for p in source.rglob("*") if p.is_file()), "preserved_files": 0, "updated_at": time.time()}
    website_projects._write_meta(project, meta)
    return website_projects._project_summary(project)


__all__ = ["router"]
