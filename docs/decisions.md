# IDENTIA AI — Architectural Decision Records (ADRs)

This document records key technical decisions and explains *why* they were made in beginner-friendly terms.

## ADR-001: Separate Frontend (React + Vite) and Backend (FastAPI)
- **Decision:** Keep the React frontend and Python FastAPI backend as separate folders communicating over REST APIs.
- **Why:** Separation of concerns makes the codebase easier to understand, test, and secure. The frontend focuses purely on displaying data and capturing user input, while the backend enforces all security rules, database access, and IAM logic.

## ADR-002: SQLite for Local Development (Portable via SQLAlchemy)
- **Decision:** Use SQLite for local development instead of requiring a separate PostgreSQL server.
- **Why:** SQLite requires zero installation or background database services—it stores everything in a single local file. Because we use SQLAlchemy ORM, we can switch to PostgreSQL later by changing a single connection string.

## ADR-003: AI Provider Abstraction with Deterministic Mock Fallback
- **Decision:** Build an AI service interface with a local `mock` provider (default) and an optional external `llm` provider.
- **Why:** The app must work reliably offline, without paid APIs, and without failing if an API key is missing or quota is exhausted. The `mock` provider gives predictable, deterministic results for learning and testing, while an external LLM can be enabled anytime via `.env`.

## ADR-004: Deterministic Backend Policy Enforcement (AI Recommends, Backend Decides)
- **Decision:** AI may classify tickets, summarise SOPs, and suggest troubleshooting steps, but deterministic Python code controls authentication, RBAC, SoD checks, approvals, and provisioning.
- **Why:** In real enterprise IAM, an LLM must never be trusted to grant or revoke access on its own. Keeping authorisation deterministic ensures security, auditability, and predictable behaviour.

## ADR-005: Separate `app_users` and `employees` Tables
- **Decision:** Model platform operators (`app_users`) separately from simulated workforce identities (`employees`).
- **Why:** In real IAM systems, the people *using* the IAM tool (IAM Analysts, Managers) are distinct from the full HR directory of employees being managed.
