# IDENTIA AI — API (through Phase 5)

Base path `/api/v1`. Interactive docs: `http://localhost:8000/docs`. Errors: `{"error": "...", "message": "..."}`. Lists return `{items, total, limit, offset}` (`limit` 1–100).

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /health` | public | service + DB status |
| `POST /auth/login` | public | `{email, password}` → `{access_token, token_type, expires_at, user}`; `401` generic, `429` throttled |
| `POST /auth/logout` | any authenticated | revokes the token; `204` |
| `GET /auth/me` | any authenticated | current user |
| `GET /dashboard/summary` | Analyst, Admin | live metrics + chart buckets; `recent_activity` only for Admin (else `null`) |
| `GET /departments` | any authenticated | for filters and forms |
| `GET /employees?search=&department_id=&status=&manager_id=&sort=&order=&limit=&offset=` | any authenticated | scoped: own / direct reports / all; search covers name, email, employee #, AD username |
| `GET /employees/{id}/access` | scoped | group memberships with application and risk |
| `GET /employees/{id}/requests` | scoped | access requests for the identity |
| `GET /employees/{id}/tickets` | scoped | tickets for the identity |
| `GET /employees/{id}/history` | Analyst, Admin | audit entries targeting the identity |
| `POST /employees/{id}/deactivate` / `activate` | Analyst, Admin | `{reason}` required; record and history are kept; `409` if already in that state |
| `GET /employees/me` | users linked to an employee | own profile (with department/manager names) |
| `GET /employees/{id}` | scoped | `404` if out of scope |
| `POST /employees` | Analyst, Admin | validated; `409` on duplicate number/email/AD username; audited |
| `PATCH /employees/{id}` | Analyst, Admin | name, title, department, manager only (unknown fields → `422`); rejects reporting loops; audited with before/after |
| `POST /access-requests/{id}/decision` | Manager, Analyst, Admin | `{decision: approved\|rejected, comments?}`; see ADR-009; does not provision |
| `GET /tickets` | Analyst, Admin | read-only queue (full module in Phase 6) |
| `GET /audit-logs?action=` | Admin | newest first |
| `GET /admin/users` | Admin | application accounts (no hashes) |

## Directory simulator (Phase 5) — Analyst, Admin only

All actions change local synthetic records; nothing contacts a real directory. Every write takes `{reason}` (3–500 chars) and is audited against the employee.

| Method & path | Notes |
| :--- | :--- |
| `GET /directory/users?search=&ou_id=&department_id=&enabled=&locked=&group_id=&privileged=&inactive_days=` | paged |
| `POST /directory/search` `{query}` | allowlisted natural-language intents → filters; `422` with examples if unsupported |
| `GET /directory/search/examples` | supported questions |
| `GET /directory/inactive?days=90` | enabled accounts with no logon in N days (or never), with `days_since_logon` |
| `POST /directory/users` | create identity + account in an OU; must change password at first logon |
| `GET /directory/users/{id}` / `PATCH` | detail incl. OU DN; patch `job_title`, `ou_id` |
| `POST /directory/users/{id}/enable` `{reason, override?}` | `409` if identity not active/on leave; `override=true` only for System Administrator |
| `POST /directory/users/{id}/disable` | does not change lock state |
| `POST /directory/users/{id}/lock` / `unlock` | does not change enabled state |
| `POST /directory/users/{id}/reset-password` | simulated; returns no password; `409` if disabled |
| `POST /directory/users/{id}/groups` `{group_id, reason, access_request_id?}` | `409` if identity inactive, account disabled, already a member, or privileged group without an approved matching request (request becomes `fulfilled`) |
| `POST /directory/users/{id}/groups/{group_id}/remove` | membership kept as `removed` |
| `GET /directory/users/{id}/group-history` | added/removed events |
| `GET /directory/ous` | flat list with `parent_id` and user counts |
| `GET /directory/groups?search=&privileged=` / `GET /directory/groups/{id}/members` | |
