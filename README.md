# IDENTIA AI: AI-Assisted Identity & Access Management Simulation

IDENTIA AI is a full-stack simulation of an enterprise Identity & Access Management (IAM) team's daily work. It covers:

- joiner–mover–leaver processes
- access requests and approvals
- a simulated Active Directory
- access certification and segregation-of-duties (SoD) checks
- security analytics
- an audit trail

AI helps triage tickets and answer procedure questions. Every access decision stays with deterministic backend rules and an authorised person.

> **Synthetic data only.** Every person, application, SOP and sign-in in this project is fictional. It is a learning and portfolio project. It is not a production identity provider, it does not connect to a real Active Directory, and it is not a certified security product.

![Dashboard](docs/screenshots/02-dashboard.png)

## Problem statement

IAM teams spend much of their day on repeatable but high-risk work: granting access to new starters, adjusting it when people change roles, removing it when they leave, answering tickets, and proving to auditors that access is appropriate. Mistakes cause one of two problems. Either employees are blocked from work, or they keep access they shouldn't have, which is a security risk.

This project shows how that work can be structured so that:

- every grant follows policy, has the right approvals and leaves an audit record
- access is reviewed regularly
- conflicting entitlements (SoD) are detected from evidence
- AI speeds up triage and lookup, but never approves, grants or revokes anything

## Features

| Module | What it does |
| :--- | :--- |
| **Identity management** | Search, create and edit synthetic workforce identities. Deactivate or reactivate with a reason. Each identity shows its history, requests, tickets and effective access. |
| **Directory (simulated AD)** | OU tree, enable/disable, lock/unlock, simulated password reset and group membership. Directory search accepts natural-language questions from an allow-list. Privileged groups need an approved request. |
| **IAM tickets + AI triage** | Ticket lifecycle with comments, work notes, assignment and escalation. AI analysis suggests a category, priority, missing information, troubleshooting steps and related SOPs. The analyst accepts, edits or rejects the suggestion. |
| **Knowledge assistant** | Upload fictional SOPs (PDF/DOCX). Questions are answered only from retrieved passages (BM25 keyword search), with numbered citations. When the documents don't cover a question, the assistant says so. |
| **JML workflows** | Joiner, mover and leaver workflows with step tracking, retries and simulated connector outages. A mover preview shows which access to retain, remove and request. |
| **Access requests & RBAC** | Request, approve and provision access. Privileged access needs the line manager first and then a separate IAM approver. Self-approval is blocked. Policy and SoD checks run before provisioning. Each identity's actual access is compared with the access its roles grant. |
| **Access governance** | Certification campaigns where reviewers retain, revoke or investigate each access. Revocations go through controlled removal. Includes SoD rules, conflict triage and CSV export. |
| **Security analytics** | 11 documented, deterministic risk rules, such as inactive accounts, orphaned access, impossible travel and off-hours privileged grants. Each finding shows its evidence and a recommended investigation. "Explain with AI" summarises the findings but cannot change the score. |
| **Audit & reports** | An append-only audit trail, enforced in the ORM and by database triggers, with search, detail view and CSV export. Ten operational reports with filters and CSV export; managers see only their team. |
| **Administration** | A read-only list of application accounts (System Administrator only). |

The server enforces four roles: **System Administrator**, **IAM Analyst**, **Manager** and **Employee**. The UI hides what a role cannot use, and the API refuses it anyway.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React + TypeScript SPA<br/>(Vite, Tailwind)"]
    end
    subgraph Backend["FastAPI backend"]
        API["REST API /api/v1<br/>JWT auth + RBAC"]
        SVC["Services<br/>policy, SoD, workflows,<br/>risk rules, audit"]
        AI["AI provider layer<br/>Mock (default) or Gemini (optional)<br/>schema-validated output"]
        KB["Knowledge retrieval<br/>BM25 over SOP chunks"]
        SIM["Simulated directory<br/>and connectors"]
    end
    DB[("SQLite<br/>SQLAlchemy + Alembic")]
    UI -- "JSON over HTTP" --> API
    API --> SVC
    SVC --> AI
    SVC --> KB
    SVC --> SIM
    SVC --> DB
    KB --> DB
    SIM --> DB
```

The browser never makes an access decision. Routers stay thin and the business rules live in services. AI output is validated against a schema and stored as a suggestion only. More detail is in [docs/architecture.md](docs/architecture.md).

## Technology stack

| Layer | Technology |
| :--- | :--- |
| Frontend | React 18, TypeScript, Vite 5, Tailwind CSS 3, React Router 6, lucide-react |
| Backend | Python 3.11+ (tested on 3.13), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Database | SQLite (models kept portable) |
| Security | Argon2id password hashing (argon2-cffi), JWT (PyJWT, HS256), server-side RBAC |
| AI | Deterministic mock provider (default, offline); optional Google Gemini provider over REST |
| Documents | pypdf for PDF; DOCX read with the standard library (zip + XML) |
| Testing | pytest with FastAPI TestClient, Vitest with React Testing Library, Ruff, strict TypeScript |

## Screenshots

| | |
| :---: | :---: |
| ![Ticket with AI analysis](docs/screenshots/05-ticket-ai-analysis.png) AI ticket analysis (recommendation only) | ![Knowledge assistant](docs/screenshots/06-knowledge-citations.png) SOP answers with citations |
| ![Mover workflow](docs/screenshots/07-mover-workflow.png) Mover workflow and access difference | ![Access request](docs/screenshots/09-access-request.png) Two-stage privileged approval |
| ![Certification](docs/screenshots/10-certification-campaign.png) Access certification campaign | ![SoD conflicts](docs/screenshots/11-sod-conflicts.png) SoD conflicts with evidence |
| ![Risk](docs/screenshots/13-identity-risk.png) Rule-based identity risk | ![Audit log](docs/screenshots/15-audit-log.png) Append-only audit log |

All 15 screenshots are in [docs/screenshots/](docs/screenshots/).

## Getting started

**You need:** Python 3.11 or newer, Node.js 18 or newer, and Git. No paid API key is required.

### 1. Backend

```powershell
git clone https://github.com/krishtundiya/IdentiaAI.git
cd IdentiaAI\backend
Copy-Item ..\.env.example .env          # optional: the defaults already work locally
python -m venv .venv
.\.venv\Scripts\Activate.ps1            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m alembic upgrade head          # creates backend/identia_ai.db
python -m app.seed.seed_data            # synthetic organisation and demo accounts
uvicorn app.main:app --reload           # http://127.0.0.1:8000
```

Run every backend command from `backend/`, because the database path and `.env` are resolved from there.

- Health check: http://127.0.0.1:8000/api/v1/health
- Interactive API docs (development only): http://127.0.0.1:8000/docs
- To restore clean demo data: `python -m app.seed.seed_data --reset --yes`

### 2. Frontend (second terminal)

```powershell
cd IdentiaAI\frontend
npm ci
npm run dev                              # http://localhost:5173
```

Open http://localhost:5173 and use one of the sign-in buttons on the login page. These buttons exist only in development builds.

## Demo accounts

The seed script creates these accounts for local use only. They are published here on purpose.

| Role | Email | Password |
| :--- | :--- | :--- |
| System Administrator | admin@identia.local | Admin-Demo-2026! |
| IAM Analyst | analyst@identia.local | Analyst-Demo-2026! |
| Manager | manager@identia.local | Manager-Demo-2026! |
| Employee | employee@identia.local | Employee-Demo-2026! |

Each department head also has a Manager login (`head.<department>@identia.local`, for example `head.finance@identia.local`) with the Manager password. This lets you show two-stage approvals for any department.

A 5–8 minute walkthrough is in [docs/demo-script.md](docs/demo-script.md).

## Synthetic data

The seed creates a fictional organisation:

- 107 identities in 6 departments
- 8 applications with 16 access groups, 16 entitlements and 7 business roles
- 3 SoD rules and 8 SOP documents
- tickets, workflows, access requests, certification campaigns and sign-in history

It also plants scenarios to find, such as an orphaned account, impossible travel and a failed revocation. All names and applications are invented, the email domain is `identia.local`, and IP addresses come from documentation ranges. Never load real employee or company data into this project.

## AI provider configuration

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `AI_PROVIDER` | `mock` | `mock` is deterministic and offline; `gemini` uses Google Gemini |
| `GEMINI_API_KEY` | empty | Needed only for `gemini`. Keep it in `backend/.env`, never in the frontend or in Git |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Model name |
| `AI_FALLBACK_TO_MOCK` | `true` | If Gemini fails (no key, quota, timeout or invalid output), use the mock result and record the reason |
| `AI_REQUESTS_PER_MINUTE` | `20` | Per-user limit for each AI feature |

Whichever provider is used, its output is validated against a schema, and invalid output is rejected in favour of the fallback. AI cannot cite SOPs or applications it was not given, cannot change a risk score, and has no function that grants, approves or revokes access.

The Gemini provider is optional and has not been tested against the live service. The automated tests use the mock provider and simulated Gemini responses.

## Testing

```powershell
cd backend
python -m pytest              # 452 tests (about 11 minutes)
python -m ruff check .
cd ..\frontend
npm test                      # 51 Vitest tests
npm run typecheck
npm run build
```

The suites include five end-to-end IAM journeys, plus security tests that call every API operation as every role. Results, the defects found and fixed, and the remaining risks are in [docs/test-report.md](docs/test-report.md).

## Known limitations

- **Simulation:** the directory, application connectors and sign-in telemetry are simulated. Nothing is sent to a real system.
- **Single process:** login throttling and AI rate limits are kept in memory. They reset on restart and are not shared between workers.
- **Sessions:** tokens are 30-minute HS256 JWTs kept in `sessionStorage`. There are no refresh tokens, no MFA and no password-change flow.
- **Database:** SQLite only. The audit immutability triggers are SQLite-specific.
- **Search:** knowledge retrieval is keyword-based (BM25), not semantic. The mock provider's answers are extractive.
- **Rules:** the SoD rules and risk thresholds are illustrative, not a compliance determination.
- **Not done:** no deployment configuration, no dependency vulnerability scanning and no load testing.
- **Security review:** security testing was a self-review using automated tests, not a professional assessment.

The full list is in [docs/test-report.md](docs/test-report.md#remaining-risks-and-limitations) and [docs/security.md](docs/security.md#known-limitations).

## Documentation

| Document | Contents |
| :--- | :--- |
| [docs/architecture.md](docs/architecture.md) | Components, request flow, folder structure, design boundaries |
| [docs/database-schema.md](docs/database-schema.md) | ER diagram and table reference |
| [docs/api-documentation.md](docs/api-documentation.md) | Every endpoint, with role and behaviour |
| [docs/security.md](docs/security.md) | Authentication, authorisation, safeguards per module, known limitations |
| [docs/modules.md](docs/modules.md) | Walkthrough of each module and where its code lives |
| [docs/test-report.md](docs/test-report.md) | Integration journeys, security checks, defects, remaining risks |
| [docs/demo-script.md](docs/demo-script.md) | 5–8 minute demonstration script |
| [docs/learning-guide.md](docs/learning-guide.md) | IAM concepts and code walkthroughs for learners |
| [docs/decisions.md](docs/decisions.md) | Architectural decision records |
| [docs/roadmap.md](docs/roadmap.md) | Possible future work |
| [docs/portfolio-summary.md](docs/portfolio-summary.md) | Implementation summary and project description |
| [docs/development-progress.md](docs/development-progress.md) | Phase-by-phase log |

## Status

Phases 0–14 of the development plan are implemented and awaiting the owner's final review. See [docs/development-progress.md](docs/development-progress.md).
