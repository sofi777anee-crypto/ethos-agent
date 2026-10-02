# Security Audit — Web APIs and Authentication

**Repository:** `sofi777anee-crypto/hermes-agent`  
**Scope:** Web application only; agent-project APIs, preview/share tickets, collaboration roles, dashboard authentication middleware, cookies, token gates, Bubblewrap execution, file previews, and run history. Desktop application was not audited.  
**Audit date:** 2026-10-03  
**Commit audited:** `f4911c52` plus the credential-argv hardening change in this audit

## Executive summary

No confirmed remote authentication bypass, cross-project ticket replay, path traversal, or role-escalation vulnerability was found in the reviewed code paths. The focused security suite passed after the audit change: **25 tests passed**.

One concrete secret-exposure issue was found and fixed during the audit: provider credentials were placed in Bubblewrap command-line arguments, making them potentially visible through `/proc/<pid>/cmdline` to a local same-user observer. Credentials are now passed through a minimal subprocess environment and are no longer included in the command vector.

Two design risks remain and should be addressed before treating the system as production-grade:

1. **Multi-user project storage is not aligned with the authenticated user-home scope.** In gated authentication, requests are executed inside `/users/<user_id>`, while a share/collaboration request may resolve the project under a different home. This can make legitimate collaboration and public share links fail, and it creates a dangerous incentive for future code to bypass home isolation.
2. **Authenticated run endpoints have no per-user rate/concurrency quota.** A valid runner can start many 60–120 second Bubblewrap processes and consume CPU, memory, and process slots.

## Findings

### SEC-001 — Provider credentials exposed in process arguments — **Fixed, High for local multi-user hosts**

**Location:** `hermes_cli/web_routers/agent_projects.py` (`_sandbox_command`, test/run/stream subprocess creation)

Before this audit, `_sandbox_command()` appended each credential using Bubblewrap's `--setenv KEY VALUE`. The secret therefore existed in the Bubblewrap command line and could be observed through `/proc/<pid>/cmdline` by a local process with sufficient access. This is not a remote unauthenticated leak, but it is an avoidable credential disclosure on shared hosts.

**Fix applied:**

- Removed `--clearenv`/`--setenv` credential arguments from the command vector.
- Passed an explicit minimal environment using `Popen(..., env=env)` / `subprocess.run(..., env=env)`.
- Added a regression test asserting that secrets and `--setenv` are absent from the command vector.

**Residual note:** Credentials are still intentionally available to the sandboxed agent process. Bubblewrap remains responsible for filesystem and network isolation; the change specifically removes command-line exposure.

### SEC-002 — User-home scope and shared-project resolution mismatch — **Medium, unresolved design issue**

**Locations:** `hermes_cli/dashboard_auth/middleware.py` (`_user_home_scope`, `_call_in_user_home`), agent project routes, preview/share ticket bypass

Authenticated gated requests are scoped to a per-user home directory. Agent projects are stored below the active Hermes home. A public preview/share request with a valid ticket is allowed through the gate before `_call_in_user_home()` runs, so it does not receive the ticket owner's home override. A collaborator request receives the collaborator's home override, not the owner's project home.

**Impact:**

- A legitimate collaborator may not find the owner's project.
- A valid share ticket may fail to resolve the project in the expected home.
- Future fixes that simply bypass home scoping could accidentally expose another user's project tree.

**Recommendation:** Move shared agent projects to an explicitly shared, access-controlled store (for example a project namespace keyed by an immutable project owner/org ID), or resolve the project home from a verified ticket/collaboration record before entering the request. Do not use the process-global home as a fallback for cross-user access.

### SEC-003 — No explicit CSRF token on cookie-authenticated state-changing APIs — **Low/Medium, defense-in-depth gap**

**Locations:** collaborator mutation, run, evaluation, ticket mint/revoke, and other POST/DELETE APIs.

Session cookies are `HttpOnly` and `SameSite=Lax`, and CORS is restricted to localhost origins, which substantially reduces ordinary cross-site POST risk. However, the API does not enforce an explicit CSRF token or Origin/Referer policy for cookie-authenticated mutations.

**Impact:** A future cookie policy change, same-site sibling compromise, or deployment behind a permissive proxy could make state-changing requests easier to forge.

**Recommendation:** Add a synchronizer/double-submit CSRF token for cookie-authenticated mutations, or enforce a strict `Origin` allowlist for unsafe methods. Keep bearer/token-authenticated API calls separate from cookie CSRF handling.

### SEC-004 — Authenticated run resource exhaustion — **Medium, unresolved**

**Locations:** `/api/agent-projects/{project_id}/run`, `/run/stream`, `/test`

The code applies per-process CPU, address-space, file-size, and wall-clock limits, but does not impose per-user/project concurrency, queue, or rate limits. A user with `runner` access can start many processes concurrently. Each run can reserve up to approximately 512 MiB address space and run for up to 60 seconds; tests can run for up to 120 seconds.

**Recommendation:** Add per-user and per-project quotas, a bounded worker queue, an active-run cap, request rate limiting, and cancellation on quota exhaustion. Account for subprocesses and Bubblewrap children in the cap.

### SEC-005 — Auditability of collaboration changes is incomplete — **Low, unresolved**

Collaborator records contain `added_at` and `added_by`, but add/update/remove operations are not emitted to the central audit event stream. There is no immutable history of role changes.

**Recommendation:** Emit structured audit events for collaborator add, role update, removal, run start, share-ticket mint, and share-ticket revoke. Include actor, project, target user, role transition, and request correlation ID; never log tickets or credential values.

## Controls verified

- Project IDs are constrained by a hexadecimal allowlist and resolved-path parent checks.
- File preview rejects traversal, dotfiles, secret-like extensions, symlinks resolving outside `source`, and oversized files.
- ZIP output is bounded by file count and total bytes and uses the same safe-file filter.
- Preview tickets are random, short-lived, purpose-bound, and project-bound.
- Run-share tickets are additionally bound to a specific `run_id` and can be revoked.
- Share pages escape input/output and use `no-store`, `nosniff`, restrictive CSP, and `no-referrer` headers.
- Collaboration authorization is enforced server-side with owner/viewer/runner/editor levels.
- Runner capabilities require explicit approval before execution.
- Agent execution uses Bubblewrap with new session, namespace isolation, no network namespace, read-only system mounts, a temporary writable workspace, and resource limits.
- Generated agent writes occur in a disposable copy rather than the project source.
- No `shell=True`, `os.system`, unsafe YAML load, pickle deserialization, or wildcard CORS was found in the reviewed scope.
- Session cookies are HttpOnly and SameSite=Lax; HTTPS uses Secure cookie prefixes.

## Verification performed

```text
python -m pytest -q tests/hermes_cli/test_agent_preview_security.py tests/hermes_cli/test_dashboard_auth_ws_tickets.py
25 passed

python -m compileall -q hermes_cli/web_routers/agent_projects.py hermes_cli/dashboard_auth hermes_cli/web_server.py
passed

git diff --check
passed
```

The existing web lint/check completed without errors; its reported warnings are pre-existing React hook/static-component warnings outside this audit's security changes.

## Recommended remediation order

1. **P0/P1:** Implement a shared project storage/access layer that is independent of per-user home overrides, then add HTTP integration tests for owner, collaborator, and public-ticket access.
2. **P1:** Add per-user/project run quotas and a bounded execution queue.
3. **P1/P2:** Add CSRF protection or strict Origin validation for cookie-authenticated mutations.
4. **P2:** Add immutable audit events for collaboration and share-ticket lifecycle changes.
5. **P2:** Add a dependency/SAST scan and authenticated HTTP tests covering every route and middleware mode.
