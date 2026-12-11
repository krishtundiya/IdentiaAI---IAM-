# IDENTIA AI — Learning Guide

This guide is for readers who are new to IAM, to FastAPI or React, or to this codebase. Part 1 explains the IAM ideas the project models and where each one lives in the code. Part 2 follows a single request through the stack. Part 3 shows how to make a change safely.

## Part 1 — IAM concepts in this project

| Concept | Plain meaning | Where to see it |
| :--- | :--- | :--- |
| **Identity** | The record of a person the organisation manages. It is separate from the account they use to sign in to this app. | `employees` table; Identity Management page |
| **Application user** | An account that can sign in to IDENTIA AI with a role. | `app_users`; `app/core/permissions.py` |
| **RBAC** (role-based access control) | Rights come from roles, not individuals. Here the idea applies twice: app roles (Analyst, Manager…) control what users may do in IDENTIA AI, and business roles (Finance Analyst…) define the access an identity should hold. | `permissions.py`; `role_mapping.py`; Effective Access tab |
| **Least privilege** | People should hold only the access their job needs. "Excess" access on the Effective Access tab breaks this principle. | `rbac_service.py` |
| **Entitlement** | A single permission inside an application, such as `finance:payment_approve`. Groups bundle entitlements. | `entitlements`, `group_entitlements` |
| **Privileged access** | High-risk access, such as administrator groups. It needs extra approval and regular review. | `access_groups.risk_level` (high/critical) |
| **JML** (Joiner–Mover–Leaver) | The lifecycle of an identity: grant access on joining, adjust it on moving, remove it on leaving. | `workflow_service.py`; JML Workflows page |
| **Approval chain** | Who must agree before access is granted. Privileged access needs the line manager and then an IAM approver, and nobody may approve their own request. | `approval_service.py` |
| **Provisioning** | Applying the approved change in the target system. Here, the target is a simulated connector. | `provisioning.py` |
| **SoD** (segregation of duties) | One person should not hold two powers that together allow fraud, such as creating and approving payments. | `sod_service.py`; Access Governance → SoD |
| **Access certification** | A periodic review in which managers confirm or revoke their team's access. | `certification_service.py`; campaigns |
| **Orphaned account** | Access that still exists after its owner left or was disabled. | `risk_rules.py` (`ORPHANED_ACCESS`) |
| **Audit trail** | A permanent record of who did what, when, and with what result. | `audit_service.py`; Audit log |

## Part 2 — Follow one request: approving access

Take the manager approval of request #3 from the [demo script](demo-script.md).

1. **Browser.** `src/pages/requests/AccessRequestDetailPage.tsx` shows the **Approve** button only if the permission mirror (`src/auth/permissions.ts`) says the role may approve. This only shapes the UI; the server still checks everything. Clicking the button calls `api.decideAccessRequest(...)` in `src/api/client.ts`, which sends `POST /api/v1/access-requests/3/decision` with the bearer token.
2. **Middleware.** `app/main.py` adds CORS and the security headers.
3. **Router.** `app/api/access_requests.py` declares the endpoint. Its dependencies do three things: `get_current_user` (in `app/api/deps.py`) checks the token and the user; `require_permission(...)` checks the role; FastAPI validates the JSON body against a Pydantic schema in `app/schemas/access_request.py`.
4. **Service.** The router calls `approval_service.decide_request()`, which first calls `eligibility()`. That function refuses self-approval, refuses a second decision by the same person, and refuses managers outside the reporting line. If the approver is eligible, the service records the approval, moves the request to the next stage and calls `record_audit(...)`.
5. **Database.** SQLAlchemy writes the rows in one transaction. `get_db` in `app/core/database.py` opens and closes the session.
6. **Response.** The router returns the updated request. The page reloads it and shows "approved by …" under Progress.

Every module follows the same steps: router, then permission check, then service, then rules, then audit. To understand a feature, open its router and follow the service calls.

## Part 3 — Making a change safely

1. **Add a rule, not a branch in the UI.** Access rules belong in a service. The frontend may hide a button, but the API must refuse the action.
2. **Validate input with Pydantic.** Use `Field(min_length=…, max_length=…)` and `Literal[...]` for enumerations. Use `extra="forbid"` where unknown fields must be refused.
3. **Audit sensitive actions.** Call `record_audit(db, actor_user_id=…, action="…", target_type=…, target_id=…, details={...})`. Pass `before`/`after` when you change state.
4. **Change the schema with a migration.** Edit the model, then run `python -m alembic revision --autogenerate -m "describe change"`, review the generated file, then `python -m alembic upgrade head` and `python -m alembic check`.
5. **Write the test first when fixing a bug.** Each fix in Phases 13–14 has a regression test that fails without the fix (see [test-report.md](test-report.md)). Backend tests use the `client`, `login(role)` and `db` fixtures from `tests/conftest.py`. Frontend tests use `mockApi` and `renderApp` from `src/test/helpers.tsx`.
6. **Run the checks** before you commit:

   ```powershell
   cd backend; python -m pytest; python -m ruff check .
   cd ..\frontend; npm test; npm run typecheck; npm run build
   ```

## Glossary of code patterns

- **Dependency injection (FastAPI):** `Depends(get_db)` gives a function a database session, and `Depends(require_permission(...))` makes it check the user's role. Neither needs global state.
- **Scoping:** list queries filter rows to what the role may see. Out-of-scope detail requests return `404`, which hides whether the record exists.
- **Deterministic AI fallback:** `MockProvider` gives the same output for the same input, so tests and demos are repeatable without an API key.
- **Append-only table:** an ORM event and SQLite triggers reject `UPDATE` and `DELETE` on `audit_logs`.
- **UTC everywhere:** the `UTCDateTime` column type stores UTC and returns timezone-aware values, and the browser converts them to local time.
