# IDENTIA AI — API (through Phase 3)

Base path `/api/v1`. Interactive docs: `http://localhost:8000/docs`. Errors: `{"error": "...", "message": "..."}`. Lists return `{items, total, limit, offset}` (`limit` 1–100).

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /health` | public | service + DB status |
| `POST /auth/login` | public | `{email, password}` → `{access_token, token_type, expires_at, user}`; `401` generic, `429` throttled |
| `POST /auth/logout` | any authenticated | revokes the token; `204` |
| `GET /auth/me` | any authenticated | current user |
| `GET /employees?search=&limit=&offset=` | any authenticated | scoped: own / direct reports / all |
| `GET /employees/me` | users linked to an employee | own profile |
| `GET /employees/{id}` | scoped | `404` if out of scope |
| `POST /employees` | Analyst, Admin | validated; `409` on duplicate number/email/AD username; audited |
| `PATCH /employees/{id}` | Analyst, Admin | name, title, department, manager, status; audited with before/after |
| `POST /access-requests/{id}/decision` | Manager, Analyst, Admin | `{decision: approved\|rejected, comments?}`; see ADR-009; does not provision |
| `GET /tickets` | Analyst, Admin | read-only queue (full module in Phase 6) |
| `GET /audit-logs?action=` | Admin | newest first |
| `GET /admin/users` | Admin | application accounts (no hashes) |
