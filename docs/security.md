# IDENTIA AI — Security Design (as implemented through Phase 14 and transformation Phase 5)

> Local learning project with synthetic data. Not a certified security product. Do not expose it publicly with real credentials or data.

## Authentication
- `POST /api/v1/auth/login` → JWT bearer token (HS256, 30 min). `Authorization: Bearer <token>` on every other call.
- Passwords: Argon2id hashes only; never stored or logged in plaintext. Validation errors do not echo submitted values.
- Failed logins return one generic `401` (no user enumeration, dummy hash check for unknown emails). 5 failures / 15 min / email → `429`.
- Inactive users cannot log in, and tokens of a user deactivated later are rejected on the next request.
- A login linked to an identity that is `inactive` or `terminated`, or whose directory account is disabled, is refused at sign-in (same generic `401`, audited as `identity_not_active`), and existing tokens for it stop working on the next request. Identities `on_leave` can still sign in.
- `POST /auth/logout` denylists the token's `jti` until expiry.
- `POST /auth/change-password` needs the current password and a new one of 12–128 characters that does not contain the email name. It is limited to 5 attempts a minute per account, and wrong current passwords are audited. Each token carries a credentials version (`cv`, the time of the last password change); changing or resetting a password moves it on, so every older token stops working (ADR-052). The session that made the change receives a new token.
- `SECRET_KEY` must be set (≥32 chars) when `ENVIRONMENT` is not `development`; the app refuses to start otherwise.

## Authorisation
Policy lives in `backend/app/core/permissions.py`.

| Permission | Employee | Manager | IAM Analyst | System Admin |
| :--- | :-: | :-: | :-: | :-: |
| Read own employee profile | ✅ | ✅ | ✅ | ✅ |
| Read direct reports | | ✅ | ✅ (all) | ✅ (all) |
| Read all employees | | | ✅ | ✅ |
| Create / modify employees | | | ✅ | ✅ |
| Manage simulated directory accounts and groups | | | ✅ | ✅ |
| Enable account of a non-active identity (audited override) | | | | ✅ |
| Process tickets | | | ✅ | ✅ |
| Submit access requests | ✅ (self) | ✅ (self, direct reports) | ✅ (anyone) | ✅ (anyone) |
| Approve manager stage | | ✅ (direct reports) | ✅ | ✅ |
| Approve IAM stage (privileged) | | | ✅ | ✅ |
| Provision approved requests | | | ✅ | ✅ |
| Assign / remove roles | | | ✅ | ✅ |
| Excessive-access report | | | ✅ | ✅ |
| Run certification campaigns, view SoD conflicts | | | ✅ | ✅ |
| Decide certification items | | assigned items | assigned items | assigned items |
| Create / change SoD rules, accept SoD risk | | | | ✅ |
| Manage policies (defined; endpoints later) | | | | ✅ |
| View, search and export audit logs | | | | ✅ |
| Team reports (identity inventory, group membership, pending requests) — direct reports only | | ✅ | ✅ (all) | ✅ (all) |
| All other reports and exports | | | ✅ | ✅ |
| List application users | | | | ✅ |
| Organisation dashboard | | | ✅ | ✅ |
| Identity audit history | | | ✅ | ✅ |
| Activate / deactivate identities | | | ✅ | ✅ |

- Unknown role strings have no permissions (fail closed).
- Out-of-scope employee IDs return `404`.
- Approval rules: see ADR-030 (staged approval; supersedes ADR-009). Denied attempts are written to the audit log (`approval_denied`).

## Directory simulator safety (Phase 5)
- No LDAP/AD client, no shell, no PowerShell. Actions only update rows in the local database.
- Natural-language search is a fixed regex allowlist mapped to the same parameterised filters as the list endpoint. User text never becomes SQL or code; unsupported questions get `422`.
- Password reset is simulated: no password is generated, returned, logged or stored.
- Disabled and locked are independent; unlocking never enables.
- Inactive or terminated identities and disabled accounts cannot receive new group memberships.
- Privileged groups (risk `high`/`critical`) can only be granted against an approved access request for the same identity and group; the request is consumed (`fulfilled`) so it cannot be replayed.
- Every directory change, including a denied override attempt, writes an audit event on the employee.

## AI ticket intelligence safety (Phase 6)
- Default provider is the offline `mock`; nothing leaves the machine unless `AI_PROVIDER=gemini` and `GEMINI_API_KEY` are set. The key is read from the environment only and never logged or returned.
- Ticket text is sent to the model as untrusted data with instructions not to follow it; the model has no tools and cannot act.
- Output must match a strict schema (unknown fields rejected, fixed value lists, confidence 0–1); referenced applications and SOP chunks must exist in the database or are removed.
- Suggestions are labelled "recommendation only". AI never changes status, assignment or access; analysts accept, edit or reject, and only an explicit "apply" copies category/priority.
- Provider errors (timeout, quota, bad key, malformed output) fall back to the mock with the reason stored and audited; analysis is limited per user per minute (`AI_REQUESTS_PER_MINUTE`).
- Internal work notes and their history events are never returned to requesters.

## Knowledge base safety (Phase 7)
- Only System Administrators upload or remove documents. Upload only fictional SOPs; never real company documents.
- Uploads are validated by extension **and** file signature, size (`KNOWLEDGE_MAX_UPLOAD_MB`) and page count; encrypted files, DOCX with DOCTYPE/ENTITY declarations, oversized archives and image-only files are rejected. Rejections are audited.
- Files are stored under random names in `KNOWLEDGE_STORAGE_DIR` (git-ignored, not served by the API); the user's filename is only displayed, after sanitising.
- Document text is untrusted: the mock provider only quotes it; the Gemini prompt marks sources as data and forbids following instructions in them. The assistant has no tools and cannot change anything.
- Answers must cite retrieved sources; citations (title, page, section) come from the database. Unknown citations or uncited answers are rejected. With no relevant evidence the assistant says so instead of answering.
- Staff-only documents are filtered out before retrieval for employees and managers, so their text can never appear in an answer.

## Workflow safety (Phase 8)
- Workflows are fixed templates; steps are generated from validated input and deterministic role mappings. There is no free-form step or command execution.
- Only birthright access from role mappings is granted without a request. Anything else waits for an approved access request decided under the normal separation-of-duties rules; rejected requests are never provisioned.
- Retries only re-run failed steps (max 3); provisioning operations are idempotent, so nothing is granted or revoked twice.
- Leavers keep the identity and full audit history; nobody can offboard their own identity.
- Every workflow start, step failure, retry, status change and connector change is audited.

## Access request safety (Phase 9)
- Privileged grants need two different people: the line manager (or IAM staff) and then a separate IAM approver. Requesters and subjects can never decide their own request.
- Approval never changes access. Provisioning is a separate IAM action that re-checks policy first (identity active, account enabled, no new SoD conflict); blocked requests change nothing.
- Pending, rejected and cancelled requests can never be provisioned; requests owned by a JML workflow can only be provisioned by that workflow.
- Request creation, every decision (and denied attempt), cancellation, provisioning outcome and role change is audited.

## Governance safety (Phase 10)
- Only the assigned reviewer can decide a certification item; nobody is ever assigned, or reassigned, their own access. Denied attempts are audited.
- Revoke decisions don't change access directly: they raise an approved removal request that goes through policy-checked provisioning.
- SoD findings come from actual memberships and group entitlements. Rules are demonstrative policies in a simulator, not a compliance determination; the UI and API say so.
- Accepting SoD risk is restricted to System Administrators; every status change records who, when and why.
- CSV exports prefix cells that start with `=`, `+`, `-`, `@` to prevent formula injection in spreadsheets.

## Security analytics safety (Phase 11)
- Scores come only from documented, deterministic rules; every finding lists evidence that refers to real records.
- AI explanations are validated: output citing rules that did not trigger, stating numbers not in the evidence, or adding fields is discarded and the offline template is used. AI never sets or changes a score.
- Triage (investigating / dismissed) needs a note, is audited, and does not lower the score; analysts cannot triage findings about their own identity.
- Analytics is limited to IAM Analysts and System Administrators; AI summaries are rate limited.

## Audit trail and reports (Phase 12)
- Audit entries are append-only. There is no API to change or delete them; the ORM rejects updates/deletes of `AuditLog` rows, and on SQLite the triggers `audit_logs_no_update` / `audit_logs_no_delete` make the database reject them too. Only the development seed/reset path lifts this (`audit_maintenance`).
- Every entry records actor, action, target, result (`success` / `failure` / `denied`), previous and new state where the action changes something, the related request/ticket/workflow, the affected identity and metadata. These are derived centrally in `record_audit`, so all modules are consistent.
- Permission refusals (`access_denied`, with the endpoint, role and required permission) are audited, as are audit and report exports (filters and row counts).
- Audit search and export are System Administrator only. Reports are role-restricted on the server: managers can run only team reports and every row (on screen and in CSV) is limited to identities they may see; staff-only and unknown report ids both return `404`.
- Exports are capped (10,000 rows) and every text cell is formula-injection safe.
- Note for future migrations: a batch migration that recreates `audit_logs` drops the triggers; recreate them afterwards.

## Hardening (Phase 13)
- Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`; API responses also carry `Cache-Control: no-store` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.
- Interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are served only when `ENVIRONMENT=development`.
- Workflow (JML) grants run the same policy and SoD checks as manual provisioning; a blocked grant is recorded as `policy_blocked` and audited instead of being applied.
- A stored AI result that no longer matches the schema is skipped (and logged) instead of breaking the ticket view.
- Automated checks in `backend/tests/test_security.py` cover anonymous access to every operation, forged tokens, role refusals, record scoping, self-approval, disabled and leaver accounts, secret exposure, SQL injection and unsafe input. Results and remaining risks: [test-report.md](test-report.md). This is a self-review of a learning project, not a professional security assessment or certification.

## Dev-only admin bootstrap
```powershell
cd backend
$env:ENVIRONMENT="development"   # default
python -m app.seed.create_dev_admin --email you@identia.local   # prompts for password (min 12 chars)
```
Refuses to run outside `ENVIRONMENT=development`.

## Seeded demo accounts (development only, public in this repo by design)
In development (`npm run dev`) the login page has one-click buttons for these accounts; they are compiled out of production builds (`import.meta.env.DEV`).

| Role | Email | Password |
| :--- | :--- | :--- |
| System Administrator | admin@identia.local | Admin-Demo-2026! |
| IAM Analyst | analyst@identia.local | Analyst-Demo-2026! |
| Manager | manager@identia.local | Manager-Demo-2026! |
| Employee | employee@identia.local | Employee-Demo-2026! |

Each other department head also has a Manager login (`head.<department>@identia.local`, e.g. `head.engineering@identia.local`) with the Manager demo password, so two-stage approvals can be shown for any department.

## Known limitations
- Login throttle and AI rate limit are in-process memory (reset on restart; not shared across workers).
- No refresh tokens or MFA. A reset temporary password is not forced to change at next sign-in; the dialog asks the person to change it.
- The frontend keeps the token in `sessionStorage` (per tab; cleared when the tab closes) so refresh doesn't log out. Any XSS could read it; React escaping and no `dangerouslySetInnerHTML` keep that surface small. A 401 from the API clears the session.
- The frontend hides controls by role using a mirror of the permission table (`frontend/src/auth/permissions.ts`). This is a convenience only; the backend enforces everything.
- Audit immutability triggers exist on SQLite only and are dropped if a future batch migration recreates `audit_logs`.
- The Content-Security-Policy covers API responses only; the frontend's static hosting must set its own headers in any deployment.
- The JWT signing key is symmetric (HS256) and tokens cannot be revoked server-wide except by logout of that token or deactivating the user.

## Account administration (transformation Phase 5)
- `PATCH /admin/users/{id}` and `POST /admin/users/{id}/reset-password` need `user:admin` (System Administrator) and a reason. Both are audited (`account_update` with before/after, `password_reset`), and no password is ever written to the audit log.
- Administrators cannot change their own account through these endpoints, and a change that would leave no active System Administrator is refused (`409`).
- Manager and Employee roles need a linked workforce identity, because their permissions are scoped by it. Operator accounts can only be System Administrator or IAM Analyst.
- Disabling an account ends its sessions at once (existing check on `is_active`). A role change applies from the next request, because the role is read from the database on every call.
- Reset passwords are 16 random URL-safe characters from `secrets.token_urlsafe`, returned once and stored only as an Argon2id hash.
