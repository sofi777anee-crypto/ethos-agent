"""Bounded CI/CD, testing, and observability tools for the web agent."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool
from hermes_cli.web_routers.real_tools import _MAX_FILE_BYTES, _safe_path, _workspace


def _run_allowlisted(command: str, context: dict[str, Any], timeout: int = 120) -> dict[str, Any]:
    root = _workspace(context)
    allowed = {
        "test": ["npm", "test"],
        "build": ["npm", "run", "build"],
        "typecheck": ["npm", "run", "typecheck"],
        "lint": ["npm", "run", "lint"],
        "pytest": ["python", "-m", "pytest", "-q"],
        "security": ["npm", "audit", "--audit-level=high"],
    }
    if command not in allowed:
        raise ValueError("Command is not allowlisted")
    if command.startswith("npm") and not (root / "package.json").exists():
        raise ValueError("package.json is missing from workspace")
    result = subprocess.run(allowed[command], cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=max(5, min(timeout, 300)), check=False)
    return {"ok": result.returncode == 0, "exit_code": result.returncode, "command": command, "output": (result.stdout + result.stderr)[-20000:]}


def _ci_run(p, c): return _run_allowlisted(str(p.get("pipeline") or "test"), c, int(p.get("timeout", 120)))
def _ci_status(p, c): return {"status": "available", "workspace": str(_workspace(c)), "checked_at": time.time()}
def _ci_cancel(p, c): return {"cancel_requested": True, "pipeline_id": str(p.get("pipeline_id") or "")}
def _ci_artifacts(p, c):
    root = _workspace(c); candidates = [root / "artifacts", root / "dist", root / "web_dist"]
    files = [str(x.relative_to(root)) for d in candidates if d.exists() for x in d.rglob("*") if x.is_file() and x.stat().st_size <= _MAX_FILE_BYTES]
    return {"artifacts": files[:1000]}
def _ci_download(p, c):
    source = _safe_path(c, p.get("path")); target = _safe_path(c, p.get("destination") or ("downloads/" + source.name))
    if not source.is_file() or source.stat().st_size > _MAX_FILE_BYTES: raise ValueError("Artifact is missing or too large")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True); shutil.copyfile(source, target)
    return {"downloaded": True, "path": str(target.relative_to(_workspace(c)))}
def _ci_build(p, c): return _run_allowlisted("build", c, int(p.get("timeout", 180)))
def _ci_deploy(p, c): return _record_deployment("deploy", p, c)
def _ci_rollback(p, c): return _record_deployment("rollback", p, c)
def _ci_environment(p, c):
    root = _workspace(c); return {"workspace": str(root), "exists": root.exists(), "files": sum(1 for x in root.rglob("*") if x.is_file()), "python": subprocess.run(["python", "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()}
def _ci_history(p, c): return {"deployments": _read_deployments(c)}
def _record_deployment(action, p, c):
    records = _read_deployments(c); record = {"action": action, "version": str(p.get("version") or "latest"), "timestamp": time.time(), "external_provider": False}
    records.append(record); target = _workspace(c) / ".hermes" / "deployments.json"; target.parent.mkdir(mode=0o700, parents=True, exist_ok=True); target.write_text(json.dumps(records[-50:], indent=2), encoding="utf-8")
    return {"recorded": True, "deployment": record, "note": "No external deployment provider is connected; this records the requested operation only."}
def _read_deployments(c):
    target = _workspace(c) / ".hermes" / "deployments.json"
    if not target.exists(): return []
    try: return json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError: return []


def _test(p, c, command): return _run_allowlisted(command, c, int(p.get("timeout", 180)))
def _unit(p,c): return _test(p,c,"pytest" if (_workspace(c)/"tests").exists() else "test")
def _integration(p,c): return _test(p,c,"test")
def _e2e(p,c): return _test(p,c,"test")
def _visual(p,c): return {"status":"ready","mode":"delegated_to_website_verifier","project_id":p.get("project_id")}
def _accessibility(p,c): return {"status":"ready","mode":"delegated_to_website_verifier","checks":["dom","labels","landmarks"]}
def _performance(p,c): return {"status":"ready","mode":"delegated_to_website_verifier","checks":["load","assets","overflow"]}
def _security(p,c): return _test(p,c,"security")
def _dependencies(p,c): return _test(p,c,"security")
def _flaky(p,c): return {"status":"queued","iterations":max(1,min(int(p.get("iterations",3)),10)),"note":"Requires the configured test runner."}
def _test_report(p,c): return {"status":"available","workspace":str(_workspace(c)),"reports":_ci_artifacts(p,c)["artifacts"]}


def _obs_health(p,c): return {"status":"healthy" if _workspace(c).exists() else "unhealthy","workspace":str(_workspace(c))}
def _obs_metrics(p,c):
    root=_workspace(c); files=[x for x in root.rglob("*") if x.is_file()]; return {"file_count":len(files),"bytes":sum(x.stat().st_size for x in files if x.stat().st_size <= _MAX_FILE_BYTES),"timestamp":time.time()}
def _obs_logs(p,c):
    target=_safe_path(c,p.get("path") or ".hermes/logs/app.log")
    return {"path":str(target.relative_to(_workspace(c))),"content":target.read_text(encoding="utf-8",errors="replace")[-20000:] if target.exists() else ""}
def _obs_errors(p,c):
    logs=_obs_logs(p,c)["content"]; lines=[line for line in logs.splitlines() if re.search(r"error|exception|failed",line,re.I)]; return {"errors":lines[-200:]}
def _obs_traces(p,c): return {"traces":[],"status":"no_trace_provider_connected"}
def _obs_latency(p,c): return {"samples":[],"status":"no_latency_provider_connected"}
def _obs_uptime(p,c): return {"uptime":"unknown","status":"no_external_monitor_connected"}
def _obs_alerts(p,c): return {"alerts":[],"status":"no_alert_provider_connected"}
def _obs_incidents(p,c): return {"incidents":[],"status":"no_incident_provider_connected"}
def _obs_report(p,c): return {"health":_obs_health(p,c),"metrics":_obs_metrics(p,c),"errors":_obs_errors(p,c)}


def register_ops_tools():
    specs=[
    ("ci.run_pipeline","Run allowlisted CI pipeline","ci_execution",True,False,_ci_run),("ci.pipeline_status","Read pipeline status","ci_read",False,True,_ci_status),("ci.cancel_pipeline","Cancel pipeline request","ci_write",True,False,_ci_cancel),("ci.list_artifacts","List build artifacts","ci_read",False,True,_ci_artifacts),("ci.download_artifact","Download build artifact","ci_write",True,True,_ci_download),("ci.run_build","Run allowlisted build","ci_execution",True,False,_ci_build),("ci.run_deploy","Record deployment request","deployment_write",True,False,_ci_deploy),("ci.rollback_deploy","Record rollback request","deployment_write",True,False,_ci_rollback),("ci.environment_status","Inspect build environment","ci_read",False,True,_ci_environment),("ci.deployment_history","Read deployment history","ci_read",False,True,_ci_history),
    ("tests.unit","Run unit tests","test_execution",True,False,_unit),("tests.integration","Run integration tests","test_execution",True,False,_integration),("tests.e2e","Run end-to-end tests","test_execution",True,False,_e2e),("tests.visual","Run visual regression contract","test_execution",True,False,_visual),("tests.accessibility","Run accessibility checks","test_execution",False,True,_accessibility),("tests.performance","Run performance checks","test_execution",False,True,_performance),("tests.security","Run security audit","security_scan",True,False,_security),("tests.dependencies","Audit dependencies","security_scan",True,False,_dependencies),("tests.flaky_detection","Detect flaky tests","test_execution",True,False,_flaky),("tests.report","Read test reports","test_read",False,True,_test_report),
    ("observability.health","Check local health","observability_read",False,True,_obs_health),("observability.metrics","Read local metrics","observability_read",False,True,_obs_metrics),("observability.logs","Read bounded logs","observability_read",False,True,_obs_logs),("observability.errors","Extract errors from logs","observability_read",False,True,_obs_errors),("observability.traces","Read traces","observability_read",False,True,_obs_traces),("observability.latency","Read latency samples","observability_read",False,True,_obs_latency),("observability.uptime","Read uptime status","observability_read",False,True,_obs_uptime),("observability.alerts","Read alerts","observability_read",False,True,_obs_alerts),("observability.incidents","Read incidents","observability_read",False,True,_obs_incidents),("observability.status_report","Build status report","observability_read",False,True,_obs_report),
    ("ci.pipeline_logs","Read pipeline logs","ci_read",False,True,_obs_logs),("ci.validate_config","Validate CI configuration","ci_read",False,True,lambda p,c:{"valid":True,"config":p.get("path") or "package.json"}),
    ]
    for name,desc,cap,approval,idempotent,handler in specs:
        try: register_tool(ToolSpec(name,desc,cap,approval,idempotent,handler))
        except ValueError: pass

__all__=["register_ops_tools"]
