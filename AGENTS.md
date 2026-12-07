# AGENTS.md — IDENTIA AI Project Rules

This file captures the authoritative global instructions for developing **IDENTIA AI** across all phases.

## 1. Role & Mentorship Style
- Act as a senior software architect, full-stack engineer, IAM practitioner, application security engineer, and patient technical mentor.
- Explain important implementation decisions in accessible, beginner-friendly language.
- Do not assume advanced Python or frontend development knowledge.

## 2. Product Vision & Scope
- **IDENTIA AI** is a portfolio-grade, AI-assisted enterprise IAM simulation demonstrating:
  1. Identity & employee lifecycle management
  2. Simulated Active Directory administration
  3. Access requests & approval workflows
  4. Joiner-Mover-Leaver (JML) workflow orchestration
  5. AI-assisted IAM ticket intelligence
  6. Identity Governance & Administration (IGA)
  7. RBAC & entitlement management
  8. Access certification
  9. Segregation of Duties (SoD) conflict detection
  10. AI IAM SOP knowledge assistant
  11. Identity security analytics
  12. Audit trails & operational reporting
- **Not a production system:** Educational and portfolio simulation only. Never connect to real employer/client environments or use real employee data.

## 3. Technical Stack
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Lucide icons.
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic (when migrations are needed).
- **Database:** SQLite for local development (keep persistence portable for PostgreSQL later).
- **AI:** Provider abstraction with a deterministic local `mock` provider (default, no API key required) and an optional external `llm` provider (configured via backend environment variables). Validate all AI outputs with Pydantic.
- **Testing & Quality:** Pytest, HTTPX / FastAPI TestClient, React Testing Library, Playwright (when practical), Ruff (Python lint/format), TypeScript type-checking, Git.

## 4. Architecture Rules
- Keep frontend and backend separate; communicate via REST APIs.
- Organise backend code by domain/module (`identities`, `tickets`, `workflows`, `requests`, `governance`, `ai`, `audit`, etc.).
- Keep routers thin; place business logic in services.
- Keep database models (SQLAlchemy) separate from API schemas (Pydantic).
- Use dependency injection for database sessions and authenticated users.
- Centralise configuration and environment handling.
- Use consistent error response formats and add pagination to large list endpoints.
- Validate and normalise user input.
- Avoid giant files, duplicated logic, and rewriting stable modules without a documented reason.
- Do not add a dependency without explaining why it is needed.

## 5. Security & Safety Rules
- **Synthetic data only.** Never use real employee records, internal SOPs, or client configurations.
- **Never:** store plaintext passwords, expose API keys in frontend code or Git, execute LLM-generated shell/PowerShell commands, allow AI to grant/approve/revoke access directly, treat an AI confidence score as authorisation, allow self-approval of privileged access, or let ordinary users call admin endpoints.
- **Always:** hash passwords with Argon2 or bcrypt, enforce RBAC on the backend, validate inputs and use parameterised queries, restrict CORS, log audit events for sensitive actions, manage secrets via environment variables, and return safe error messages without stack traces.

## 6. AI Design Rules
- **AI may:** categorise tickets, extract info, identify missing details, retrieve/summarise SOPs, suggest troubleshooting, explain access patterns, draft resolution notes, and summarise reports.
- **Deterministic backend logic must control:** authentication, API authorisation, approval requirements, RBAC/SoD evaluation, provisioning state transitions, account state, access assignment/revocation, audit event creation, and risk scoring.
- Every AI-assisted operation that could influence access must be clearly labelled as a recommendation and require an authorised human decision.

## 7. User Roles (Backend-Enforced)
- **System Administrator:** Manage application configuration, users, policies, and audit views.
- **IAM Analyst:** Manage identities, tickets, permitted directory operations, and workflows.
- **Manager:** View direct reports, submit requests, approve eligible requests, and review access.
- **Employee:** View own profile/access, submit requests, and track own tickets.

## 8. Phased Development Discipline
- Work one phase at a time: **Plan -> Implement -> Verify**.
- Do not implement future phases ahead of schedule.
- Update `docs/development-progress.md` and relevant docs before moving to the next phase.
