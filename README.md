# IDENTIA AI — Intelligent Identity & Access Management Platform

**IDENTIA AI** is a portfolio-grade, AI-assisted enterprise Identity & Access Management (IAM) simulation. It models core IAM operations—identity lifecycle, Joiner-Mover-Leaver (JML) workflows, simulated Active Directory administration, access requests & approvals, Access Governance (certification & SoD), AI ticket intelligence, and audit reporting—using **synthetic data only**.

> **Disclaimer:** This is an educational and portfolio simulation. It is **not** a production identity provider, a real Active Directory integration, or a certified security product.

## Tech Stack
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Lucide Icons
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic
- **Database:** SQLite (local development, portable to PostgreSQL)
- **AI:** Provider abstraction (`mock` deterministic local fallback + optional external `llm` provider)

## Current Status
- **Phases 0–2:** blueprint, scaffolding, database models/migrations/seed — complete.
- **Phase 3 (authentication & backend RBAC):** complete.
- **Phase 4 (dashboard & identity management):** implemented, awaiting verification.
- **Phase 5 (simulated Active Directory):** implemented, awaiting verification. Directory Management is available to IAM Analyst and System Administrator accounts. Sign in at `http://localhost:5173` with a demo account. See [docs/security.md](docs/security.md) and [docs/api-documentation.md](docs/api-documentation.md).
- **Phase 6 (IAM tickets & AI ticket intelligence):** implemented, awaiting verification. Works offline with the deterministic mock AI provider; set `AI_PROVIDER=gemini` and `GEMINI_API_KEY` to use Gemini. AI output is a suggestion only.
- **Phase 7 (SOP knowledge base & assistant):** implemented, awaiting verification. Ask questions on the Knowledge Assistant page; answers cite the exact SOP chunk (page/section) or say the knowledge base has no evidence. Admins can upload the fictional samples in [docs/sample-sops/](docs/sample-sops/). After pulling, run `python -m pip install -r requirements.txt` (adds `pypdf`, `python-multipart`).
- **Phase 8 (JML workflows):** implemented, awaiting verification. Start Joiner / Mover / Leaver workflows on the JML Workflows page (Analyst, Admin); Mover shows a retain/remove/request access preview; failed steps can be retried safely. Admins can take a simulated connector offline to demonstrate failures.
- **Phase 9 (access requests & RBAC):** implemented, awaiting verification. Request access on the Access Requests page; privileged access needs the line manager and then a separate IAM approver, and IAM staff provision approved requests after policy checks. Each identity has an Effective access tab (role vs. actual access, excess and SoD conflicts). Department heads have Manager logins, e.g. `head.engineering@identia.local` (Manager demo password).
- **Phase 10 (access certification & SoD):** implemented, awaiting verification. On Access Governance, managers review their team's access (retain / revoke / investigate) in certification campaigns; revocations go through the controlled removal process. IAM staff create campaigns, track progress, export CSV and triage segregation-of-duties conflicts detected from actual group entitlements (rules are demonstrative, not a compliance determination).
- **Phase 11 (security analytics & risk scoring):** implemented, awaiting verification. Security Analytics (Analyst, Admin) scores identities with 11 documented, deterministic rules (inactive and orphaned accounts, unexplained and privileged access, failed sign-ins, new location, impossible travel, off-hours privileged grants, stale privileged requests, failed removals). Each finding shows its evidence and a recommended investigation; "Explain with AI" summarises findings but cannot change the score.
- **Phase 12 (audit, reports & exports):** implemented, awaiting verification. Audit & Reports offers ten operational reports with filters and CSV export (managers see team reports for their direct reports only). Admins can search, inspect and export the append-only audit trail, which records actor, result, before/after state and the related request, ticket or workflow.
- **Phase 13 (integration testing & hardening):** implemented, awaiting verification. End-to-end journey tests (joiner, ticket, mover, certification, SoD) and automated security checks across every API operation; defects found were fixed (leaver sign-in, workflow SoD bypass, a crashing AI result view). See [docs/test-report.md](docs/test-report.md) for results and remaining risks.

### Database, demo accounts and dev admin (synthetic, development only)
```powershell
cd backend
python -m alembic upgrade head
python -m app.seed.seed_data            # add --reset --yes to wipe and reseed local data
python -m app.seed.create_dev_admin --email you@identia.local   # optional extra admin
```
Seeded demo credentials are listed in [docs/security.md](docs/security.md).

## Local Development Setup

### 1. Environment Variables
Copy `.env.example` to `.env` at the repository root (or in `backend/`):
```powershell
Copy-Item .env.example .env
```

### 2. Backend (FastAPI)
```powershell
# Create and activate virtual environment
python -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r backend\requirements.txt

# Run development server (http://127.0.0.1:8000)
uvicorn app.main:app --reload --app-dir backend
```
- API Docs (Swagger UI): `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/v1/health`

### 3. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
- Frontend URL: `http://localhost:5173`

### 4. Quality & Tests
```powershell
# Backend tests & linting (from backend/)
cd backend
python -m pytest
python -m ruff check .
cd ..

# Frontend tests, type-check & build
cd frontend
npm test
npm run typecheck
npm run build
```

## Documentation
- [AGENTS.md](AGENTS.md) — Project rules and AI/security guidelines
- [docs/architecture.md](docs/architecture.md) — System architecture, folder structure, boundaries, and dependencies
- [docs/database-schema.md](docs/database-schema.md) — Entity relationships and core tables
- [docs/decisions.md](docs/decisions.md) — Architectural Decision Records (ADRs)
- [docs/development-progress.md](docs/development-progress.md) — Phase-by-phase progress and milestone checklist
