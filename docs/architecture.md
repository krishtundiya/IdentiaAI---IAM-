# IDENTIA AI — System Architecture & Technical Blueprint

## 1. High-Level Architecture

IDENTIA AI is structured as a **decoupled client-server web application**:
- **Frontend (`frontend/`):** A React + TypeScript + Vite single-page application (SPA) styled with Tailwind CSS. It handles presentation, form input, navigation, and displaying data/recommendations.
- **Backend (`backend/`):** A Python + FastAPI REST API that owns all business logic, authentication, role-based access control (RBAC), deterministic IAM policy evaluation, database persistence, and AI provider orchestration.
- **Database (`SQLite`):** A local relational database accessed exclusively by the backend via SQLAlchemy ORM, designed to be portable to PostgreSQL later.

```
[ React + TypeScript (Vite) ]  <-- REST / JSON (HTTPS/HTTP) -->  [ FastAPI Backend ]  <-- SQLAlchemy -->  [ SQLite DB ]
                                                                          |
                                                                          +--> [ AI Provider Abstraction ]
                                                                                 |-- MockProvider (default, local)
                                                                                 +-- ExternalLLMProvider (optional, env key)
```

---

## 2. Proposed Folder Structure

```text
IdentiaAI/
├── AGENTS.md                       # Authoritative project rules & AI/security guidelines
├── README.md                       # Project overview & local dev commands
├── .env.example                    # Template for backend environment variables
├── docs/
│   ├── architecture.md             # This file: structure, boundaries, dependencies
│   ├── database-schema.md          # Entity relationships & table definitions
│   ├── decisions.md                # Architectural Decision Records (ADRs)
│   ├── development-progress.md     # Phase status & milestone checklist
│   ├── api-documentation.md        # (Future phase) REST endpoint reference
│   ├── security.md                 # (Future phase) Security controls & threat model
│   └── learning-guide.md           # (Future phase) Beginner-friendly code walkthroughs
├── backend/
│   ├── requirements.txt            # Python dependencies
│   ├── alembic/                    # Database migrations (added when schema evolves)
│   ├── app/
│   │   ├── main.py                 # FastAPI app entrypoint, CORS, router registration
│   │   ├── core/
│   │   │   ├── config.py           # Centralised settings via Pydantic BaseSettings
│   │   │   ├── security.py         # Password hashing (Argon2/bcrypt), JWT/session, RBAC dependencies
│   │   │   ├── database.py         # SQLAlchemy engine, SessionLocal, Base, get_db dependency
│   │   │   └── exceptions.py       # Consistent error response handlers
│   │   ├── modules/                # Domain-driven modules (thin router + service + model + schema)
│   │   │   ├── auth/               # Login, current user, token/session
│   │   │   ├── identities/         # Employees, departments, directory simulation
│   │   │   ├── requests/           # Access requests & approvals
│   │   │   ├── workflows/          # Joiner-Mover-Leaver (JML) orchestration
│   │   │   ├── tickets/            # IAM service tickets & AI ticket intelligence
│   │   │   ├── governance/         # Applications, groups, entitlements, SoD, certifications
│   │   │   ├── ai/                 # Provider abstraction (mock + external LLM), SOP assistant
│   │   │   ├── analytics/          # Security analytics & dashboard metrics
│   │   │   └── audit/              # Audit logs & operational reports
│   │   └── seed/                   # Synthetic seed data generator
│   └── tests/                      # Pytest + TestClient unit & integration tests
└── frontend/
    ├── package.json                # Node dependencies & scripts
    ├── tsconfig.json               # TypeScript configuration
    ├── vite.config.ts              # Vite dev server & build config
    ├── tailwind.config.js          # Tailwind CSS configuration
    └── src/
        ├── api/                    # Typed REST API client & error handling
        ├── components/             # Reusable UI components (tables, badges, modals, layout)
        ├── context/                # Auth context & global app state
        ├── pages/                  # Route-level pages matching the 11 product modules
        ├── types/                  # TypeScript interfaces mirroring backend API schemas
        └── App.tsx                 # Router & shell layout
```

---

## 3. Frontend / Backend Boundaries

- **Frontend responsibilities:**
  - Render the enterprise SaaS UI (left navigation, top bar, dashboards, tables, forms, detail views).
  - Manage UI state (loading, empty, error, confirmation modals).
  - Hide/show navigation items based on the user's role for UX convenience (**not** for security).
  - Never store secrets, API keys, or execute IAM policy decisions.
- **Backend responsibilities:**
  - Authenticate users and issue/validate tokens or sessions.
  - Enforce RBAC on every endpoint using FastAPI dependencies (`System Administrator`, `IAM Analyst`, `Manager`, `Employee`).
  - Validate and normalise all incoming JSON payloads with Pydantic.
  - Execute all deterministic IAM logic: approval rules, SoD conflict checks, provisioning state transitions, risk scoring, and audit logging.
  - Call AI providers and validate AI outputs against Pydantic schemas before returning them to the frontend.

---

## 4. Dependencies & Purpose

### Backend (Python)
| Dependency | Purpose |
| :--- | :--- |
| `fastapi` | Modern, fast web framework for building REST APIs with automatic OpenAPI docs |
| `uvicorn` | ASGI server to run the FastAPI application locally |
| `pydantic` / `pydantic-settings` | Data validation, API request/response schemas, and centralised `.env` config |
| `sqlalchemy` | ORM for database models and parameterised queries (portable SQLite -> PostgreSQL) |
| `alembic` | Database schema migrations after initial bootstrap |
| `passlib[argon2]` or `pwdlib` | Secure password hashing (Argon2/bcrypt) |
| `python-jose` or `pyjwt` | JWT token creation and verification for authentication |
| `httpx` | HTTP client (used for FastAPI `TestClient` and optional external API calls) |
| `pytest` | Automated backend unit and API testing |
| `ruff` | Fast Python linter and code formatter |

### Frontend (TypeScript / React)
| Dependency | Purpose |
| :--- | :--- |
| `react`, `react-dom` | Core UI library |
| `react-router-dom` | Client-side routing across the 11 IAM modules |
| `typescript` | Static type safety |
| `vite` | Fast local dev server and production bundler |
| `tailwindcss` | Utility-first CSS framework for clean, consistent enterprise styling |
| `lucide-react` | Crisp, accessible icon set |
| `@testing-library/react`, `vitest` | Frontend component testing |

---

## 5. Security Boundaries & Risks

1. **Synthetic Data Only:** No real employee records, credentials, or employer/client configurations.
2. **Backend-Enforced RBAC:** Every protected endpoint checks the authenticated user's role on the server. Self-approval of privileged requests is blocked in backend service logic.
3. **AI Safety Boundary:** AI only *recommends* and *explains*. It cannot directly grant, approve, or revoke access, nor can it execute shell/PowerShell commands.
4. **Secrets & CORS:** `LLM_API_KEY` and `SECRET_KEY` live only in backend environment variables (`.env`, gitignored). CORS is restricted to the local frontend origin (`http://localhost:5173`).
5. **Safe Error Handling:** Unexpected server errors return generic messages to the client without exposing stack traces or secrets.

---

## 6. Local Development Commands

*(To be activated in Phase 1)*

- **Backend:** `uvicorn app.main:app --reload --app-dir backend`
- **Frontend:** `npm run dev` (inside `frontend/`)
- **Backend Tests & Lint:** `pytest backend\tests` and `ruff check backend`
- **Frontend Type-Check & Tests:** `npx tsc --noEmit` and `npm test` (inside `frontend/`)
