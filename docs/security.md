# IDENTIA AI — Security Design (as implemented through Phase 3)

> Local learning project with synthetic data. Not a certified security product. Do not expose it publicly with real credentials or data.

## Authentication
- `POST /api/v1/auth/login` → JWT bearer token (HS256, 30 min). `Authorization: Bearer <token>` on every other call.
- Passwords: Argon2id hashes only; never stored or logged in plaintext. Validation errors do not echo submitted values.
- Failed logins return one generic `401` (no user enumeration, dummy hash check for unknown emails). 5 failures / 15 min / email → `429`.
- Inactive users cannot log in, and tokens of a user deactivated later are rejected on the next request.
- `POST /auth/logout` denylists the token's `jti` until expiry.
- `SECRET_KEY` must be set (≥32 chars) when `ENVIRONMENT` is not `development`; the app refuses to start otherwise.

## Authorisation
Policy lives in `backend/app/core/permissions.py`.

| Permission | Employee | Manager | IAM Analyst | System Admin |
| :--- | :-: | :-: | :-: | :-: |
| Read own employee profile | ✅ | ✅ | ✅ | ✅ |
| Read direct reports | | ✅ | ✅ (all) | ✅ (all) |
| Read all employees | | | ✅ | ✅ |
| Create / modify employees | | | ✅ | ✅ |
| Manage directory records (permission defined; endpoints in Phase 5) | | | ✅ | ✅ |
| Process tickets | | | ✅ | ✅ |
| Approve standard requests | | ✅ (direct reports) | ✅ | ✅ |
| Approve privileged requests | | | ✅ | ✅ |
| Manage policies (defined; endpoints later) | | | | ✅ |
| View audit logs | | | | ✅ |
| List application users | | | | ✅ |

- Unknown role strings have no permissions (fail closed).
- Out-of-scope employee IDs return `404`.
- Approval rules: see ADR-009. Denied attempts are written to the audit log (`approval_denied`).

## Dev-only admin bootstrap
```powershell
cd backend
$env:ENVIRONMENT="development"   # default
python -m app.seed.create_dev_admin --email you@identia.local   # prompts for password (min 12 chars)
```
Refuses to run outside `ENVIRONMENT=development`.

## Seeded demo accounts (development only, public in this repo by design)
| Role | Email | Password |
| :--- | :--- | :--- |
| System Administrator | admin@identia.local | Admin-Demo-2026! |
| IAM Analyst | analyst@identia.local | Analyst-Demo-2026! |
| Manager | manager@identia.local | Manager-Demo-2026! |
| Employee | employee@identia.local | Employee-Demo-2026! |

## Known limitations
- Login throttle is in-process memory (resets on restart; not shared across workers).
- No refresh tokens, MFA, or password-change endpoint yet.
- Tokens are expected to be kept in memory by the frontend (login UI arrives with the Phase 4 shell).
- Audit entries are append-only by convention (no update/delete endpoints); DB-level enforcement is Phase 12.
