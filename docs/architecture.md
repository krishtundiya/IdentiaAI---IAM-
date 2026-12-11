# IDENTIA AI — Architecture

This document describes the system as it is implemented. The reasons behind individual choices are in [decisions.md](decisions.md).

## 1. Overview

IDENTIA AI is a client–server web application:

- **Frontend (`frontend/`):** a React + TypeScript single-page app built with Vite and styled with Tailwind CSS. It presents data and collects input. It hides controls a role cannot use, but only for convenience; it never decides access.
- **Backend (`backend/`):** a FastAPI REST API. It owns authentication, role-based authorisation, every IAM rule (approvals, policy and SoD checks, provisioning, workflow state, risk scoring), the audit trail and calls to the AI provider.
- **Database:** SQLite, accessed only by the backend through SQLAlchemy. The schema is managed with Alembic migrations.

```mermaid
flowchart TB
    subgraph FE["Frontend (React SPA)"]
        Pages["Pages per module"]
        Client["Typed API client<br/>(bearer token)"]
        Perm["Permission mirror<br/>(UI only)"]
        Pages --> Client
        Pages --> Perm
    end
    subgraph BE["Backend (FastAPI)"]
        MW["Middleware<br/>CORS, security headers"]
        Routers["Routers (app/api)<br/>validation + permission dependency"]
        Services["Services (app/services)<br/>business rules"]
        Rules["Deterministic engines<br/>policy, SoD, role mapping, risk rules"]
        Prov["Provisioning + simulated connectors"]
        AIL["AI layer (app/ai)<br/>MockProvider / GeminiProvider<br/>Pydantic schemas"]
        KB["Knowledge (app/knowledge)<br/>extract, chunk, BM25 retrieval"]
        Audit["record_audit<br/>(append-only)"]
        MW --> Routers --> Services
        Services --> Rules
        Services --> Prov
        Services --> AIL
        Services --> KB
        Services --> Audit
    end
    DB[("SQLite")]
    Gemini[["Google Gemini API<br/>(optional)"]]
    Client -- "HTTPS/JSON /api/v1" --> MW
    Services --> DB
    Audit --> DB
    AIL -. "only if AI_PROVIDER=gemini" .-> Gemini
```

## 2. Request flow

Every protected request follows the same path:

1. The client sends `Authorization: Bearer <JWT>`.
2. The `get_current_user` dependency verifies the token's signature and expiry, and checks that the token has not been revoked. It also checks that the user is active and, when the user is linked to an identity, that the identity is not inactive or terminated and its directory account is enabled.
3. A `require_permission(...)` dependency checks the role's permission (`app/core/permissions.py`). A refusal returns `403` and is audited as `access_denied`.
4. The router validates the body with a Pydantic schema and calls a service.
5. The service applies scoping (own records, direct reports or everything), runs the deterministic rules, writes the change and calls `record_audit` in the same transaction.
6. Errors are returned as `{"error", "message"}` without stack traces.

Example: approving and provisioning privileged access.

```mermaid
sequenceDiagram
    actor M as Manager
    actor I as IAM approver
    actor A as Analyst
    participant API
    participant Svc as access_request_service
    participant Pol as policy + SoD check
    participant Prov as provisioning
    participant Aud as audit log
    M->>API: POST /access-requests/{id}/decision (approved)
    API->>Svc: decide(stage = manager)
    Svc->>Aud: access_request_approved
    I->>API: POST /access-requests/{id}/decision (approved)
    API->>Svc: decide(stage = iam; not requester, subject or earlier approver)
    Svc->>Aud: access_request_approved
    A->>API: POST /access-requests/{id}/provision
    API->>Svc: provision
    Svc->>Pol: validate_policy (identity active, group, SoD)
    alt policy passes
        Svc->>Prov: grant (connector online?)
        Prov->>Aud: access_provisioned
        Svc->>Aud: access_request_fulfilled
    else policy fails
        Svc->>Aud: access_request_policy_blocked
    end
```

## 3. AI boundary

| AI may | Deterministic code decides |
| :--- | :--- |
| Suggest a ticket category, priority, escalation team and missing information | Authentication and authorisation |
| Suggest troubleshooting steps and related SOPs | Approval requirements and approvers |
| Answer SOP questions from retrieved passages, with citations | Policy and SoD checks, provisioning, revocation |
| Summarise risk findings in plain language | Workflow state, account state, risk scores |

How this is enforced:

- **Strict schemas.** Providers return JSON that must match a Pydantic schema with no extra fields (`app/ai/schemas.py`). Invalid output is rejected and replaced with the mock result, and the reason is recorded.
- **No invented references.** SOP references and applications must come from the candidates supplied to the model. A risk summary may not cite rules that did not trigger, or numbers that are not in the evidence.
- **No AI in access changes.** No code path lets AI output grant, approve or revoke access. Ticket suggestions only change the ticket when an analyst accepts them.
- **Mock is the default.** The deterministic mock provider works offline. Gemini is opt-in through `AI_PROVIDER=gemini` and is called over HTTPS with the key from backend settings.

## 4. Folder structure

```text
IdentiaAI/
├── README.md, USER_GUIDE.md, TECHNICAL_DOCUMENTATION.md, CONTRIBUTING.md,
│   SECURITY.md, CHANGELOG.md, AGENTS.md, .env.example
├── docs/                         # this documentation, screenshots, fictional sample SOPs
├── backend/
│   ├── requirements.txt, pytest.ini, alembic.ini
│   ├── alembic/versions/         # schema migrations
│   ├── app/
│   │   ├── main.py               # app factory, middleware, router registration
│   │   ├── core/                 # config, database (+ UTCDateTime), security (JWT, Argon2),
│   │   │                         # permissions, rate limits, exceptions, logging
│   │   ├── api/                  # routers: auth, employees, directory, tickets, knowledge,
│   │   │                         # workflows, access_requests, rbac, governance, analytics,
│   │   │                         # reports, admin, dashboard, health; deps.py
│   │   ├── services/             # business logic (one module per domain)
│   │   ├── models/               # SQLAlchemy models (identity, access, workflow,
│   │   │                         # governance, knowledge_security)
│   │   ├── schemas/              # Pydantic request/response models
│   │   ├── ai/                   # providers (mock, Gemini), output schemas, ticket rules
│   │   ├── knowledge/            # PDF/DOCX extraction, chunking, BM25 retrieval, sample SOPs
│   │   └── seed/                 # synthetic data seed, dev admin bootstrap
│   └── tests/                    # pytest: unit, API, journeys, security
└── frontend/
    ├── package.json, vite.config.ts, vitest.config.ts, tailwind.config.js
    └── src/
        ├── api/                  # client.ts (fetch + auth), types.ts, useApi hook
        ├── auth/                 # AuthContext, permissions mirror
        ├── components/           # Layout (navigation), shared UI, bar chart
        ├── pages/                # one folder per module
        └── test/                 # Vitest + React Testing Library
```

## 5. Key design choices

- **Thin routers, services for rules.** Every module's logic lives in `app/services/*_service.py`, so the same rule applies whether an action comes from the UI, a workflow or a certification. For example, workflow grants use the same policy check as manual provisioning (ADR-044).
- **Shared provisioning.** `services/provisioning.py` is the only code that changes group membership for requests, workflows and reviews. It checks the simulated connector and audits every change.
- **Central audit.** `record_audit` derives the result, the before/after state, the related record and the affected identity in one place. Audit rows cannot be updated or deleted (ADR-040).
- **Explicit UTC.** Timestamps are stored in UTC and returned with an offset (`UTCDateTime` in `core/database.py`), so browsers show the correct local time.
- **Scoping in services.** List and detail queries are filtered by role (own records, direct reports, or everything). Out-of-scope records return `404`, so their existence is not revealed.
- **Deterministic analytics.** Risk rules take an explicit `as_of` time and return results in a stable order, so scores can be reproduced and tested (ADR-037).

## 6. Dependencies

| Backend package | Why |
| :--- | :--- |
| `fastapi`, `uvicorn` | REST API and ASGI server |
| `pydantic`, `pydantic-settings` | Input/output validation, AI output schemas, settings from `.env` |
| `sqlalchemy`, `alembic` | ORM with parameterised queries; migrations |
| `argon2-cffi` | Argon2id password hashing |
| `PyJWT` | Signed access tokens |
| `httpx` | Gemini REST calls; FastAPI test client |
| `pypdf`, `python-multipart` | PDF text extraction; file uploads |
| `pytest`, `ruff` | Tests and linting |

| Frontend package | Why |
| :--- | :--- |
| `react`, `react-dom`, `react-router-dom` | UI and routing |
| `lucide-react` | Icons |
| `tailwindcss`, `postcss`, `autoprefixer` | Styling |
| `typescript`, `vite`, `@vitejs/plugin-react` | Types, dev server and build |
| `vitest`, `jsdom`, `@testing-library/*` | Component and page tests |

## 7. Running locally

See the [README](../README.md#getting-started). Run backend commands from `backend/` (`uvicorn app.main:app --reload`) and frontend commands from `frontend/` (`npm run dev`).
