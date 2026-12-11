# IDENTIA AI — Technical Documentation

This is the entry point for engineers. It summarises how the system fits together and points to the detailed documents rather than repeating them.

| Topic | Detailed document |
| :--- | :--- |
| Architecture and request flow | [docs/architecture.md](docs/architecture.md) |
| Database tables and relationships | [docs/database-schema.md](docs/database-schema.md) |
| API reference | [docs/api-documentation.md](docs/api-documentation.md) (also live at `/docs` in development) |
| Security design and limitations | [docs/security.md](docs/security.md) |
| Design decisions (ADRs) | [docs/decisions.md](docs/decisions.md) |
| UI design system | [docs/design-system.md](docs/design-system.md) |
| Test results | [docs/test-report.md](docs/test-report.md) |
| Using the product | [USER_GUIDE.md](USER_GUIDE.md) |

## 1. Architecture

```
Browser (React SPA)  ──HTTPS/JSON──▶  FastAPI app  ──SQLAlchemy──▶  SQLite
                                         │
                                         ├─ services (business rules)
                                         ├─ AI provider (mock | Gemini)
                                         └─ knowledge store (uploaded SOP files)
```

- A single-page React app talks to a FastAPI backend under `/api/v1`.
- Route functions are thin. They check permissions, call a service in `backend/app/services/`, and return a Pydantic schema.
- All business rules (approval, SoD, provisioning, risk scoring) live in services and are deterministic. AI is advisory only.
- Data is synthetic and local. Nothing connects to a real directory, identity provider or ticketing product.

## 2. Backend structure (`backend/`)

| Path | Contents |
| :--- | :--- |
| `app/main.py` | App factory, middleware (security headers, errors), router registration |
| `app/api/` | One router per area: `auth`, `employees`, `directory`, `tickets`, `knowledge`, `workflows`, `access_requests`, `rbac`, `governance`, `analytics`, `reports`, `dashboard`, `admin`, `health`; `deps.py` holds the current-user and permission dependencies |
| `app/services/` | Business logic, one module per concern (for example `approval_service`, `sod_service`, `risk_service`, `account_service`) |
| `app/models/` | SQLAlchemy models: `identity`, `access`, `workflow`, `governance`, `knowledge_security` |
| `app/schemas/` | Pydantic request and response models |
| `app/core/` | Settings, database session, password and token handling (`security.py`), the permission table (`permissions.py`), rate limiting, error types, logging |
| `app/ai/` | Provider interface and implementations, strict output schemas, deterministic ticket rules |
| `app/knowledge/` | Text extraction, chunking, retrieval for the SOP assistant |
| `app/seed/` | Synthetic organisation, demo accounts, SOPs, tickets; a development-only admin bootstrap |
| `alembic/` | Schema migrations |
| `tests/` | pytest suite (API, services, security, seed, integration journeys) |

Errors are returned as `{error, message}`; validation errors add `details`.

## 3. Frontend structure (`frontend/src/`)

| Path | Contents |
| :--- | :--- |
| `App.tsx`, `main.tsx` | Routes (lazy loaded) and bootstrap |
| `api/` | Typed fetch client; clears the session on a 401 |
| `auth/` | Session context and the permission mirror used to hide controls |
| `components/` | App shell (`Layout`), navigation, `Modal`, `Tabs`, `Popover`, `Toast`, tables, charts, command palette, change-password dialog |
| `pages/` | One folder per module |
| `lib/` | Formatting, `useUrlState`, helpers |
| `theme/` | Light and dark theme handling |
| `test/` | vitest and React Testing Library suites |

Styling uses Tailwind with CSS-variable tokens; dark mode is a `.dark` class. Filters and tabs live in the address so views can be shared and survive refresh.

## 4. Data model

The schema is described table by table in [docs/database-schema.md](docs/database-schema.md). The main groups:

- **Identity:** departments, employees, simulated directory accounts, groups and memberships.
- **Access:** applications, roles, entitlements, access requests, approval stages, grants.
- **Workflow:** joiner, mover and leaver workflows and their steps.
- **Governance:** certification campaigns and items, SoD rules and conflicts.
- **Operations:** tickets, AI analyses, risk findings, knowledge documents and chunks.
- **Security:** application users, audit log.

SQLite is used for local development. Migrations are in `backend/alembic/`; `python -m alembic check` confirms models and migrations agree.

## 5. Authentication

- Sign-in with email and password. Passwords are hashed with Argon2id.
- Repeated failures lock the account for a period (`LOGIN_MAX_FAILURES`, `LOGIN_LOCKOUT_SECONDS`).
- The API issues an HS256 JWT that expires after `ACCESS_TOKEN_EXPIRE_MINUTES` (30 by default). The token carries a credentials-version claim; changing or resetting a password makes older tokens invalid (ADR-052).
- The frontend keeps the token in `sessionStorage`.
- Outside `ENVIRONMENT=development` a strong `SECRET_KEY` is required.

## 6. Authorisation

- Four roles: System Administrator, IAM Analyst, Manager, Employee. The permission table is in `app/core/permissions.py`.
- Each route declares the permission it needs. Manager and Employee views are further scoped to their own record or direct reports.
- The frontend mirror in `auth/permissions.ts` only hides controls. The server is the control.
- Anonymous access, forged tokens, role refusals and record scoping are covered by `tests/test_security.py`.

## 7. AI provider

- `AI_PROVIDER=mock` (default) is deterministic and offline. `AI_PROVIDER=gemini` calls Gemini with the key from `GEMINI_API_KEY`.
- Providers must return JSON that matches a strict schema; invalid output falls back to the mock result and the reason is recorded (`AI_FALLBACK_TO_MOCK`).
- AI never grants, approves or revokes access. Ticket suggestions apply only when an analyst accepts them.
- AI requests are rate limited (`AI_REQUESTS_PER_MINUTE`).
- Details: "AI boundary" in [docs/architecture.md](docs/architecture.md).

## 8. Knowledge base and retrieval (RAG)

1. Staff upload a PDF or DOCX (size and page limits apply). Text is extracted and split into chunks.
2. A question is matched against chunks with deterministic keyword retrieval (`app/knowledge/retrieval.py`), respecting each document's audience (everyone or IAM staff only).
3. The assistant answers only from the retrieved passages and returns citations. If nothing relevant is found it says so.
4. Ticket analysis uses the same lookup to suggest related procedures.

## 9. Workflow logic

- A joiner, mover or leaver creates a workflow made of steps (for example directory account, access grants, approvals, revocations).
- Steps run through the provisioning simulation. Each grant runs the same policy and SoD checks as a manual one; a blocked grant is recorded as `policy_blocked` and audited.
- An approval step waits on an access request and links to it. Workflow status reflects its steps.
- Standard access needs one approval. Privileged access needs the line manager and then a separate IAM approver. No one can approve their own request or both stages, and decisions are final.
- Certification campaigns generate items per membership; a revoke decision creates a request that IAM fulfils, which removes the membership.

## 10. Audit logging

- Authentication events, account changes, request and workflow decisions, provisioning and revocation, and AI actions are written to `audit_logs`.
- Records store actor, action, target, result and detail; secrets and passwords are never logged.
- The log is append-only (ORM guard plus SQLite triggers). It can be searched and exported in the UI, subject to role.

## 11. Testing

| Layer | Tool | Latest recorded result |
| :--- | :--- | :--- |
| Backend | pytest, ruff, `alembic check` | See [docs/test-report.md](docs/test-report.md) |
| Frontend | vitest, tsc, `npm run build` | See [docs/test-report.md](docs/test-report.md) |
| Accessibility | axe-core, run by script across roles, themes and viewports | 0 findings recorded in [docs/transformation-progress.md](docs/transformation-progress.md) |
| Browser journeys | Scripted lifecycle run (not part of the repository) | Described in [docs/transformation-progress.md](docs/transformation-progress.md) |

Commands are in `CONTRIBUTING.md`.

## 12. Deployment notes

This project is a local simulation. If you deploy it anywhere:

- Set `ENVIRONMENT=production`, a strong `SECRET_KEY`, and the exact `CORS_ORIGINS` for your frontend.
- Run the backend with a production ASGI server (for example `uvicorn` behind a reverse proxy) and serve the built frontend (`npm run build`, output `frontend/dist`) as static files.
- Set security headers and a Content-Security-Policy on the static host; the backend sets them for API responses only.
- Build with `VITE_API_BASE_URL` pointing at your API.
- Do not seed demo accounts, and do not load real personal data.
- SQLite, in-process rate limiting and the absence of MFA make this unsuitable for real use without further work (see [SECURITY.md](SECURITY.md)).
