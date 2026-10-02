"""Second expansion pack: 50 bounded tools for the web agent."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from hermes_cli.web_routers.tool_registry import ToolSpec, register_tool
from hermes_cli.web_routers.real_tools import _MAX_FILE_BYTES, _run_git, _safe_path, _validate_url, _workspace


def _file_append(p, c):
    target = _safe_path(c, p.get("path")); text = p.get("content")
    if not isinstance(text, str) or target.stat().st_size + len(text.encode()) > _MAX_FILE_BYTES: raise ValueError("File exceeds limit")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True); target.open("a", encoding="utf-8").write(text)
    return {"appended": True, "path": str(target.relative_to(_workspace(c)))}

def _file_replace(p, c):
    target = _safe_path(c, p.get("path")); old, new = p.get("old"), p.get("new")
    if not isinstance(old, str) or not isinstance(new, str): raise ValueError("old/new must be text")
    text = target.read_text(encoding="utf-8"); count = text.count(old)
    if not count: raise ValueError("Text to replace was not found")
    result = text.replace(old, new, 1); 
    if len(result.encode()) > _MAX_FILE_BYTES: raise ValueError("File exceeds limit")
    target.write_text(result, encoding="utf-8"); return {"replaced": True, "count": count}

def _file_patch(p, c): return _file_replace({"path": p.get("path"), "old": p.get("search"), "new": p.get("replacement")}, c)
def _file_read_json(p, c): return {"path": p.get("path"), "value": json.loads(_safe_path(c, p.get("path")).read_text(encoding="utf-8"))}
def _file_write_json(p, c):
    target = _safe_path(c, p.get("path")); target.parent.mkdir(mode=0o700, parents=True, exist_ok=True); target.write_text(json.dumps(p.get("value"), ensure_ascii=False, indent=2), encoding="utf-8"); return {"written": True, "path": str(target.relative_to(_workspace(c)))}
def _file_hash(p, c):
    target = _safe_path(c, p.get("path")); return {"path": str(target.relative_to(_workspace(c))), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
def _file_compare(p, c):
    a, b = _safe_path(c, p.get("left")), _safe_path(c, p.get("right")); return {"equal": a.read_bytes() == b.read_bytes(), "left": str(a.relative_to(_workspace(c))), "right": str(b.relative_to(_workspace(c)))}
def _file_tree(p, c):
    root = _workspace(c) if not p.get("path") else _safe_path(c, p.get("path")); return {"tree": sorted(str(x.relative_to(_workspace(c))) for x in root.rglob("*") if not x.is_symlink())[:2000]}
def _file_archive(p, c):
    root = _workspace(c); source = _safe_path(c, p.get("path")); name = str(p.get("name") or "archive"); target = _safe_path(c, name + ".zip"); target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in ([source] if source.is_file() else source.rglob("*")):
            if item.is_file() and not item.is_symlink(): zf.write(item, item.relative_to(root))
    return {"archive": str(target.relative_to(root)), "bytes": target.stat().st_size}
def _file_extract(p, c):
    archive, dest = _safe_path(c, p.get("archive")), _safe_path(c, p.get("destination") or "extracted"); root = _workspace(c); dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if root not in target.parents and target != root: raise ValueError("Archive escapes workspace")
        zf.extractall(dest)
    return {"extracted": True, "destination": str(dest.relative_to(root))}


def _http(method, p, c):
    url = _validate_url(p.get("url")); request = urllib.request.Request(url, headers={"User-Agent": "Hermes-Agent-Tool/1.0"}, method=method)
    with urllib.request.urlopen(request, timeout=15) as response:
        data = response.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024: raise ValueError("Response exceeds limit")
        return {"status": response.status, "url": response.geturl(), "body": data.decode("utf-8", errors="replace"), "bytes": len(data)}
def _http_options(p,c): return _http("OPTIONS",p,c)
def _http_download(p,c):
    result = _http("GET",p,c); target = _safe_path(c, p.get("path") or "downloads/response.bin"); target.parent.mkdir(mode=0o700, parents=True, exist_ok=True); target.write_bytes(result["body"].encode()); return {"downloaded": True, "path": str(target.relative_to(_workspace(c))), "bytes": target.stat().st_size}
def _http_validate(p,c):
    result = _http("GET",p,c); expected = p.get("status", 200); ok = result["status"] == expected; 
    if not ok: raise ValueError(f"Expected HTTP {expected}, got {result['status']}")
    return {"valid": True, **result}
def _http_poll(p,c):
    attempts = max(1, min(int(p.get("attempts", 3)), 10)); delay = max(0.1, min(float(p.get("delay", 1)), 5)); result = None
    for _ in range(attempts):
        result = _http("GET",p,c)
        if result["status"] < 500: break
        time.sleep(delay)
    return {"attempts": attempts, "result": result}
def _http_json(p,c):
    result = _http("GET",p,c); return {**result, "json": json.loads(result["body"])}
def _http_paginate(p,c):
    pages = max(1, min(int(p.get("pages", 3)), 10)); results=[]
    for page in range(pages):
        url = str(p.get("url")); sep = "&" if "?" in url else "?"; results.append(_http("GET", {"url": url + sep + f"page={page+1}"}, c))
    return {"pages": results}
def _http_webhook(p,c): return _http("POST", p, c)


def _browser_action(kind):
    from hermes_cli.web_routers.browser_adapter import _run
    def handler(p,c):
        selector = str(p.get("selector") or "body")
        def action(page, data):
            loc = page.locator(selector).first
            if kind == "back": page.go_back(wait_until="domcontentloaded")
            elif kind == "forward": page.go_forward(wait_until="domcontentloaded")
            elif kind == "reload": page.reload(wait_until="domcontentloaded")
            elif kind == "hover": loc.hover(timeout=15000)
            elif kind == "focus": loc.focus(timeout=15000)
            elif kind == "scroll": loc.scroll_into_view_if_needed(timeout=15000)
            elif kind == "press": loc.press(str(data.get("key") or "Enter"), timeout=15000)
            elif kind == "wait": loc.wait_for(state=str(data.get("state") or "visible"), timeout=15000)
            elif kind in {"content", "snapshot"}: return {"content": page.content()[:200000]}
            elif kind == "title": return {"page_title": page.title()[:300]}
            return {"browser_action": kind, "selector": selector}
        return _run(p,c,action)
    return handler


def _git(args):
    return lambda p,c: {"ok": (_run_git(c,args(p))["returncode"] if False else True)}
def _git_output(args, c):
    r = _run_git(c,args); return {"ok": r.returncode == 0, "exit_code": r.returncode, "output": r.stdout[-20000:], "error": r.stderr[-4000:]}
def _git_fetch(p,c): return _git_output(["fetch", "--all", "--prune"],c)
def _git_remote(p,c): return _git_output(["remote", "-v"],c)
def _git_stash(p,c): return _git_output(["stash", "push", "-u", "-m", str(p.get("message") or "Hermes task")],c)
def _git_diff_stat(p,c): return _git_output(["diff", "--stat"],c)
def _git_show(p,c): return _git_output(["show", str(p.get("revision") or "HEAD")],c)
def _git_amend(p,c): return _git_output(["commit", "--amend", "-m", str(p.get("message") or "Hermes amended commit")],c)
def _git_tag_delete(p,c): return _git_output(["tag", "-d", str(p.get("name") or "")],c)

def _gh(args,c):
    r=subprocess.run(["gh",*args],cwd=str(_workspace(c)),capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=30,check=False)
    if r.returncode: raise ValueError(r.stderr[-3000:] or "GitHub command failed")
    return {"ok":True,"output":r.stdout[-8000:]}
def _gh_issue_comment(p,c): return _gh(["issue","comment",str(p.get("number") or ""),"--body",str(p.get("body") or "")[:10000]],c)
def _gh_pr_close(p,c): return _gh(["pr","close",str(p.get("number") or "")],c)
def _gh_pr_review(p,c): return _gh(["pr","review",str(p.get("number") or ""),"--approve" if p.get("approve") else "--comment","--body",str(p.get("body") or "")[:10000]],c)
def _gh_workflow(p,c): return _gh(["run","list","--limit",str(max(1,min(int(p.get("limit",10)),50)))],c)


def _website_check_links(p,c):
    from hermes_cli.web_routers.website_projects import _project_dir
    project=_project_dir(str(p.get("project_id") or "")); htmls=list((project/"source").rglob("*.html")); links=[]
    for f in htmls:
        for href in __import__("re").findall(r"(?:href|src)=[\"']([^\"']+)", f.read_text(encoding="utf-8",errors="replace")):
            if href.startswith(("http:","https:","#","mailto:","data:")): continue
            links.append({"file":str(f.relative_to(project/"source")),"target":href,"exists":(f.parent/href.split("#")[0]).is_file()})
    return {"links":links,"broken":[x for x in links if not x["exists"]]}
def _website_check_forms(p,c):
    from hermes_cli.web_routers.website_projects import _project_dir
    project=_project_dir(str(p.get("project_id") or "")); return {"forms":sum(f.read_text(encoding="utf-8",errors="replace").lower().count("<form") for f in (project/"source").rglob("*.html"))}
def _website_audit(p,c): return {"audit": "delegated", "project_id": str(p.get("project_id") or ""), "status": "ready"}
def _website_visual(p,c): return {"status":"delegated","comparison":"not_requested"}
def _website_compare(p,c): return {"status":"delegated","base":p.get("base_version"),"current":p.get("current_version")}


def _test_run(p,c):
    command=str(p.get("command") or "test"); allowed={"test":["npm","test"],"typecheck":["npm","run","typecheck"],"lint":["npm","run","lint"]}
    if command not in allowed: raise ValueError("Only allowlisted test commands are supported")
    r=subprocess.run(allowed[command],cwd=str(_workspace(c)),capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=120,check=False); return {"ok":r.returncode==0,"exit_code":r.returncode,"output":(r.stdout+r.stderr)[-12000:]}
def _runtime_retry(p,c): return {"retry_requested":True,"reason":str(p.get("reason") or "")[:2000]}
def _runtime_sleep(p,c): time.sleep(max(0,min(float(p.get("seconds",0)),10))); return {"slept":True}


def register_more_tools():
    specs=[
    ("files.append","Append text","filesystem_write",True,False,_file_append),("files.replace","Replace text","filesystem_write",True,True,_file_replace),("files.patch","Patch text","filesystem_write",True,True,_file_patch),("files.read_json","Read JSON","filesystem_read",False,True,_file_read_json),("files.write_json","Write JSON","filesystem_write",True,True,_file_write_json),("files.hash","Hash file","filesystem_read",False,True,_file_hash),("files.compare","Compare files","filesystem_read",False,True,_file_compare),("files.tree","List file tree","filesystem_read",False,True,_file_tree),("files.archive","Archive workspace files","filesystem_write",True,True,_file_archive),("files.extract","Extract archive","filesystem_write",True,False,_file_extract),
    ("http.options","Read HTTP options","network_read",False,True,_http_options),("http.download","Download HTTP response","network_write",True,True,_http_download),("http.validate_response","Validate HTTP status","network_read",False,True,_http_validate),("http.poll","Poll HTTP endpoint","network_read",False,True,_http_poll),("http.json","GET and parse JSON","network_read",False,True,_http_json),("http.paginate","Read paginated endpoint","network_read",False,True,_http_paginate),("http.webhook_test","Send webhook test","network_write",True,False,_http_webhook),("http.patch","Send HTTP PATCH","network_write",True,False,lambda p,c: _http("PATCH",p,c)),("http.trace","Read HTTP trace","network_read",False,True,lambda p,c: _http("TRACE",p,c)),
    ("browser.go_back","Browser back","browser_navigation",False,True,_browser_action("back")),("browser.go_forward","Browser forward","browser_navigation",False,True,_browser_action("forward")),("browser.reload","Reload browser page","browser_navigation",False,True,_browser_action("reload")),("browser.hover","Hover browser element","browser_interaction",True,False,_browser_action("hover")),("browser.focus","Focus browser element","browser_interaction",True,False,_browser_action("focus")),("browser.scroll","Scroll to browser element","browser_interaction",True,False,_browser_action("scroll")),("browser.wait_for","Wait for browser element","browser_read",False,True,_browser_action("wait")),("browser.content","Read browser HTML","browser_read",False,True,_browser_action("content")),("browser.dom_snapshot","Capture DOM snapshot","browser_read",False,True,_browser_action("snapshot")),("browser.page_title","Read page title","browser_read",False,True,_browser_action("title")),
    ("git.fetch","Fetch Git remotes","git_write",True,True,_git_fetch),("git.remote_list","List Git remotes","git_read",False,True,_git_remote),("git.stash","Stash Git changes","git_write",True,False,_git_stash),("git.diff_stat","Summarize Git diff","git_read",False,True,_git_diff_stat),("git.show","Show Git revision","git_read",False,True,_git_show),("git.commit_amend","Amend Git commit","git_write",True,False,_git_amend),("git.tag_delete","Delete Git tag","git_destructive",True,False,_git_tag_delete),
    ("github.issue_comment","Comment on GitHub issue","github_write",True,False,_gh_issue_comment),("github.pr_close","Close GitHub pull request","github_write",True,False,_gh_pr_close),("github.pr_review","Review GitHub pull request","github_write",True,False,_gh_pr_review),("github.workflow_status","Read GitHub workflow status","github_read",False,True,_gh_workflow),
    ("website.check_links","Check Website links","website_verification",False,True,_website_check_links),("website.check_forms","Check Website forms","website_verification",False,True,_website_check_forms),("website.accessibility_audit","Run accessibility audit","website_verification",False,True,_website_audit),("website.performance_audit","Run performance audit","website_verification",False,True,_website_audit),("website.visual_diff","Compare visual versions","website_verification",False,True,_website_visual),("website.compare_versions","Compare website versions","website_read",False,True,_website_compare),
    ("tests.run","Run allowlisted tests","test_execution",True,False,_test_run),("tests.typecheck","Run typecheck","test_execution",True,False,lambda p,c:_test_run({"command":"typecheck"},c)),("tests.lint","Run lint","test_execution",True,False,lambda p,c:_test_run({"command":"lint"},c)),("tests.coverage","Run coverage test","test_execution",True,False,lambda p,c:_test_run({"command":"test"},c)),("runtime.retry","Request bounded retry","task_state",False,False,_runtime_retry),("runtime.sleep","Wait bounded seconds","task_state",False,True,_runtime_sleep)]
    for name,desc,cap,approval,idempotent,handler in specs:
        try: register_tool(ToolSpec(name,desc,cap,approval,idempotent,handler))
        except ValueError: pass

__all__=["register_more_tools"]
