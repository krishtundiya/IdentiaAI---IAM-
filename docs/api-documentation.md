# IDENTIA AI — API (through Phase 4)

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
