# IDENTIA AI — Development Progress & Milestone Checklist

## Repository Inspection Findings (Phase 0)
- **Workspace root:** the repository root
- **Existing files:** `AGENTS.md`, `README.md`, `docs/` (Phase 0 documentation), and `.git`.

---

## Milestone Checklist

- [x] **Phase 0 — Repository inspection & technical blueprint**
- [x] **Phase 1 — Project scaffolding & local development environment**
- [x] **Phase 2 — Database models, migrations & synthetic seed data**
- [x] **Phase 3 — Authentication, application users & backend RBAC**
- [x] **Phase 4 — Application shell, dashboard & identity management** *(awaiting owner verification)*
- [x] **Phase 5 — Simulated Active Directory administration** *(awaiting owner verification)*
- [x] **Phase 6 — IAM ticket management & AI ticket intelligence** *(awaiting owner verification)*
- [x] **Phase 7 — SOP knowledge base & RAG assistant** *(awaiting owner verification)*
- [x] **Phase 8 — JML workflow & provisioning simulation** *(awaiting owner verification)*
- [x] **Phase 9 — Access requests, RBAC & approval management** *(awaiting owner verification)*
- [x] **Phase 10 — Access certification & SoD conflict detection** *(awaiting owner verification)*
- [x] **Phase 11 — Security analytics & risk scoring** *(awaiting owner verification)*
- [x] **Phase 12 — Audit, reports & exports** *(awaiting owner verification)*
- [x] **Phase 13 — Integration testing, security review & hardening** *(awaiting owner verification)*
- [x] **Phase 14 — Documentation, GitHub portfolio & demonstration** *(awaiting owner verification)*

> Numbering follows the project's phase plan (the earlier checklist here had drifted from it).

---

## Phase Log

### Phase 0 — Repository Inspection & Technical Blueprint
- **Status:** Complete
- **Completed:**
  - Created `AGENTS.md`, `README.md`, `docs/architecture.md`, `docs/database-schema.md`, `docs/decisions.md`, and `docs/development-progress.md`.

### Phase 1 — Project Scaffolding & Local Development Environment
- **Status:** Complete
- **Completed:**
  - Added `.gitignore`, `.env.example`, and updated `README.md` with local run instructions.
  - Scaffolded FastAPI backend (`backend/`) with central settings (`app/core/config.py`), SQLite database bootstrap (`app/core/database.py`), structured logging (`app/core/logging.py`), consistent error handlers (`app/core/exceptions.py`), CORS, and `/api/v1/health` endpoint (`app/api/health.py`).
  - Added backend health test (`backend/tests/test_health.py`), verified `pytest` (1 passed) and `ruff check` (0 errors), and verified live `/api/v1/health` response.
  - Scaffolded React + TypeScript + Vite + Tailwind CSS + Lucide frontend (`frontend/`) with typed API client (`src/api/client.ts`), reusable `Layout` shell with sidebar & top navigation (`src/components/Layout.tsx`), live `DashboardPage` health check, and placeholder pages for Phases 2â€“9.
- **Next:** Phase 2 (Database models, migrations, and synthetic seed data).

### Phase 2 — Database models, migrations & seed data
- **Status:** Complete (see branch `phase-2-database-seed`).

### Phase 3 — Authentication, application users & backend RBAC
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-3-auth-rbac`
- **Completed:**
  - Argon2id password hashing, JWT login/logout (denylist), current-user dependency, inactive-user handling, login throttle, audit of login events.
  - Roles/permissions table (`app/core/permissions.py`); role- and scope-enforced endpoints for employees (own / direct reports / all), employee create/update, ticket queue, audit log, user list.
  - Access-request decision endpoint with self-approval prevention, privileged-approval restriction, manager reporting-scope check, immutable decisions. Does not provision.
  - Alembic migration `a3f9c1d27b10` (`app_users.employee_id`, `revoked_tokens`); seed now uses real hashes and links manager/employee accounts to workforce identities.
  - Dev-only admin bootstrap: `python -m app.seed.create_dev_admin`.
- **Evidence:** `pytest` — 43 passed; `ruff check` clean; migration up/down/up and `alembic check` clean on an empty DB; live login + protected-endpoint smoke test on a fresh seeded DB.
- **Not in this phase:** login UI / frontend auth (Phase 4 shell); directory-management endpoints (Phase 5); provisioning after approval (Phase 9).
- **Upgrading an existing local DB:** run `alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes` (old seed rows have placeholder password hashes).

### Phase 4 — Application shell, dashboard & identity management
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-4-dashboard-identities` (built on `phase-3-auth-rbac`)
- **Completed:**
  - Backend: `GET /dashboard/summary` (all figures from SQL queries; "awaiting my approval" mirrors the approval rules), departments list, employee filters/sorting, detail with department/manager names, access/requests/tickets/history views, activate/deactivate with mandatory reason. `PATCH` no longer accepts lifecycle status and rejects reporting loops.
  - Seed: more synthetic tickets, workflows (incl. failed) and risk events so charts have a realistic spread.
  - Frontend: login page, session handling, role-aware navigation, dashboard (9 metric cards, 4 bar charts with table view), identity list (search, department/status filters, pagination), detail page (applications & groups, requests, tickets, history tabs), create/edit form with validation and manager picker, deactivate/activate confirmation dialog. Loading, empty, success and error states throughout.
- **Evidence:** backend `pytest` — 55 passed; `ruff check` clean. Frontend `vitest` — 9 passed; `tsc --noEmit` clean; `vite build` OK. Live API smoke test on a fresh migrated + seeded DB (login, dashboard, CORS preflight from `localhost:5173`).
- **Not yet tested:** manual click-through in a real browser (please verify), Playwright E2E (planned for Phase 13).
- **Not in this phase:** ticket intelligence, JML, access governance.

### Phase 5 — Simulated Active Directory administration
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-5-directory-simulator` (built on `phase-4-dashboard-identities`)
- **Completed:**
  - Schema (migration `b7e2d4c91a35`): `organizational_units` tree; employee directory state (`ad_account_enabled`, `ad_must_change_password`, `ad_password_last_set`, `ad_last_logon_at`, `ou_id`); `employee_groups.removed_at`.
  - Seed: OU tree (root, Users with one OU per department, Disabled Accounts); terminated identities disabled and placed in Disabled Accounts; synthetic last-logon spread incl. never-logged-on.
  - API: user list/search/filters, create/modify, enable/disable, lock/unlock, simulated password reset, OU tree, groups and members, add/remove membership, membership history, inactive-account report, natural-language search with allowlisted intents.
  - Rules: see `docs/security.md` → Directory simulator safety.
  - UI: Directory page (Users with NL search + filters, Groups with members, OU tree, Inactive accounts), directory user page with confirmed actions (mandatory reason), membership add/remove, history; clear "Simulator" label everywhere.
- **Evidence:** backend `pytest` — 81 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 14 passed; `tsc` clean; `vite build` OK. Live smoke test on a fresh DB (NL search "Find inactive Finance users", inactive report).
- **Not yet tested:** manual click-through in a real browser (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes` to get OUs and account states.

### Phase 6 — IAM ticket management & AI ticket intelligence
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-6-ticket-intelligence` (built on `phase-5-directory-simulator`)
- **Completed:**
  - Schema (migration `5f11a59143c5`): ticket workflow fields (short description, reporter, assignee, escalation team/count, resolution/closure notes, timestamps); `ticket_comments`, `ticket_events`; AI result `model_name`, `needs_human_review`, `fallback_reason`, `requested_by_user_id`; `ticket_ai_feedback`.
  - Ticket module: create (employees for themselves, managers for direct reports, staff for anyone), `IAM-1xxxxx` numbering, scoped list with search/status/category/priority/open/assigned-to-me filters, status workflow with allowed transitions, mandatory resolution notes, assignment to active staff, escalation tracking, public comments and staff-only work notes, full event history, audit events.
  - AI ticket intelligence: provider interface with an offline deterministic **mock** provider and an optional **Gemini** provider; output validated against a strict schema; invented applications/SOP references removed; low confidence flagged for human review; automatic fallback to mock with the reason recorded; per-user rate limit; analyst accept/edit/reject feedback stored separately from the AI output.
  - UI: ticket list with filters and "New ticket" form; ticket detail with workflow actions, assignment, escalation, conversation, history and an AI panel labelled "recommendation only".
- **Evidence:** backend `pytest` — 110 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 20 passed; `tsc` clean; `vite build` OK.
- **Not yet tested:** live Gemini calls (no key used; covered with mocked HTTP responses); manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes` for the realistic ticket set.

### Phase 7 — SOP knowledge base & RAG assistant
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-7-knowledge-assistant` (built on `phase-6-ticket-intelligence`)
- **Completed:**
  - Schema (migration `c41d8e2f6a90`): document metadata (description, audience, file type, original filename, generated storage name, size, SHA-256, page count, uploader); chunk page number and section.
  - Uploads (System Administrator only): PDF and DOCX, checked by extension and file signature, size/page limits, encrypted files, DOCX zip bombs and XML entity declarations rejected, image-only files rejected; duplicate files/titles rejected; stored under a random name outside the web root; every upload, rejection and removal audited.
  - Extraction and chunking: PDF text per page (`pypdf`), DOCX paragraphs grouped under their headings (standard library); ~700-character chunks on sentence boundaries keeping page/section.
  - Retrieval: local BM25 keyword search with light stemming and IAM synonyms; no embeddings or paid services. Results are filtered by audience before scoring (staff-only SOPs are invisible to employees and managers).
  - Answers: only from retrieved chunks; mock provider quotes matching sentences; Gemini optional. Citations are built from database rows; answers that cite unknown sources or nothing are rejected (fallback to mock). No relevant chunks → honest "not enough evidence" without calling a model.
  - Seed: 8 fictional SOPs (2 staff-only). Demo upload files in `docs/sample-sops/`.
  - UI: Knowledge Assistant page with Ask (example questions, answer with numbered citation links, page/section, "not enough evidence" notice) and Documents (list, category filter, chunk preview, admin upload and confirmed delete).
- **Evidence:** backend `pytest` — 152 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 24 passed; `tsc` clean; `vite build` OK. Live HTTP check on a fresh DB: multipart PDF and DOCX upload, `.txt` rejected, answer cites the uploaded PDF's pages.
- **Not yet tested:** live Gemini answers (covered with mocked HTTP responses); manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m pip install -r requirements.txt`, `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes` to load the SOPs.

### Phase 8 — JML workflow & provisioning simulation
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-8-jml-workflows` (built on `phase-7-knowledge-assistant`)
- **Completed:**
  - Schema (migration `d8a3f5b21c07`): `roles`, `role_groups`, `department_roles` (deterministic role mappings); `applications.connector_status` (simulated connector); workflow reason/params/report/idempotency key/timestamps; step type, linked group and access request, attempts, error, timestamps.
  - Workflow engine with controlled Joiner, Mover and Leaver templates: ordered steps fixed at creation, status transitions, approval checkpoints backed by real access requests, continue-on-error provisioning steps, safe retry (failed steps only, max 3 attempts), cancel, one open workflow per identity, `Idempotency-Key` support, audit event for every transition.
  - Joiner: receives identity, validates attributes, identifies department/manager, creates the directory account, recommends access from role mappings, grants birthright access, gates extra access behind approval.
  - Mover: access difference (retain / remove / request / review) with a no-change preview; updates attributes, grants new role access, revokes old birthright access, keeps individually requested access for review.
  - Leaver: terminates the identity, disables the account, revokes every group (recording successes and failures) and produces an offboarding report; identity and history are kept.
  - Shared idempotent provisioning simulator (`provisioning.grant/revoke`) with admin-controlled offline connectors to demonstrate failures.
  - Seed: role mappings, matching birthright access, and five real workflows (completed joiner, joiner awaiting privileged approval, completed mover, completed leaver, leaver failed on an offline connector that can be retried).
  - UI: JML Workflows page (filters, start Joiner/Mover/Leaver, mover preview, connector panel) and workflow detail (step timeline, retry, re-check approvals, cancel, access difference, outcome/offboarding report).
- **Evidence:** backend `pytest` — 169 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 28 passed; `tsc` clean; `vite build` OK.
- **Not yet tested:** manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes`.

### Phase 9 — Access requests, RBAC & approval management
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-9-access-requests-rbac` (built on `phase-8-jml-workflows`)
- **Completed:**
  - Schema (migration `e2b7c9d41f58`): access requests gain `request_type` (grant/revoke), `required_stages`, `current_stage`, `updated_at`, `provisioned_at`, `provisioning_error`, `policy_result_json`; approvals gain `stage`; new `employee_roles` table. Existing privileged requests are migrated to two stages.
  - Request lifecycle: submit (for yourself; managers for direct reports; IAM staff for anyone), track, cancel, and duplicate/already-held checks. Statuses: pending (manager → IAM stage) → approved / rejected / cancelled → fulfilled / provisioning_failed / policy_blocked.
  - Multi-stage approval: standard grants and all revocations need one manager-stage approval; privileged (high/critical) grants need the line manager **and** a separate IAM approver. No self-approval, no approving your own identity, no one person approving both stages, and a rejection needs a comment.
  - Provisioning is a separate IAM action. Deterministic policy checks run first (approvals recorded, application active, identity active, account enabled, no new SoD conflict); a failure blocks the request without changing access. Offline connectors fail it with a retryable `provisioning_failed`. Requests owned by a JML workflow are provisioned only by that workflow.
  - RBAC model: role catalogue, role assignment/removal per identity (audited), effective access with a basis for every membership (role / approved request / unexplained), missing access, excess access and SoD conflicts, plus an organisation-wide excessive-access report.
  - Seed: manager logins for every department head (same demo password as `manager@`) so two-stage approvals can be demonstrated end to end.
  - UI: Access Requests page (My requests / Awaiting my approval / All requests / Roles / Excessive access, new-request form with a privileged-access notice), request detail (stage timeline, approve/reject with comment, cancel, provision/retry, policy checks), and an Effective access tab on the identity page. JML Workflows is now hidden from roles that can't use it.
- **Evidence:** backend `pytest` — 192 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 34 passed; `tsc` clean; `vite build` OK.
- **Not yet tested:** manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes`.

### Phase 10 — Access certification & SoD conflict detection
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-10-certification-sod` (built on `phase-9-access-requests-rbac`)
- **Completed:**
  - Schema (migration `f5c1a8d9e342`): campaigns gain description, scope (all / department / application / privileged), reviewer strategy, fallback reviewer, creator and timestamps; review items gain subject and group snapshot, access basis, comments, decided-by and the linked removal request; SoD rules gain description, remediation, active flag and creator; new `sod_conflicts` table for investigation status.
  - Certification campaigns: scope is fixed at creation (one item per active membership); each item goes to the subject's line manager or a fallback/fixed reviewer, never to the subject. Decisions: retain, revoke, investigate (not final). Revoke and investigate need a comment. Only the assigned reviewer decides; denied attempts are audited. Completion = (retain + revoke) / total; the campaign completes automatically. Staff can reassign, cancel and export CSV (formula-safe).
  - Revoke decisions raise an approved revoke access request; IAM staff remove the access through the Phase 9 policy-checked provisioning (per request or "remove revoked access" for the whole campaign).
  - SoD: admin-managed two-entitlement rules with severity, description and remediation; detection from actual active memberships → group entitlements; stored conflicts with status (open / investigating / risk accepted by an admin / resolved automatically when access changes, reopened if detected again) and full audit history. Every result shows the rule, severity, the identity, which groups grant each entitlement, an explanation and a recommended remediation, plus a disclaimer that rules are demonstrative.
  - Inactive SoD rules no longer affect access-request policy checks or effective-access results.
  - Seed: entitlements now match their group (one per group, e.g. LedgerFlow Standard = `ent:finance:payment_create`, LedgerFlow Administrator = `ent:finance:payment_approve`), three demonstrative SoD rules, five deliberate conflicts, a privileged-access campaign in progress and a completed CareChart campaign whose revocations were provisioned.
  - UI: Access Governance page (My reviews, Campaigns with new-campaign form, SoD conflicts with triage, SoD rules with admin rule builder) and campaign detail (progress, reviewer progress, filters, decisions, export, remove revoked access, cancel). Hidden from employees.
- **Evidence:** backend `pytest` — 209 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 39 passed; `tsc` clean; `vite build` OK.
- **Not yet tested:** manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes`.

### Phase 11 — Security analytics & risk scoring
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-11-security-analytics` (built on `phase-10-certification-sod`)
- **Completed:**
  - Rule engine (`app/services/risk_rules.py`): 11 deterministic, documented rules with thresholds in one `CONFIG` — inactive account, orphaned account/access, unexplained (excessive) access, privileged access, repeated failed sign-ins (sliding window), new location (needs a baseline), impossible travel, privileged grant outside business hours, outstanding privileged request, failed access removal, synthetic risk signal. Each result carries the identity, category, severity, points, a summary and evidence that points at real rows (`{source table, id, ...}`).
  - Scoring: identity score = sum of triggered rule points, capped at 100; levels none / low / medium / high / critical. Same data and `as_of` → same results.
  - Stored findings (migration `a7d3e9b2c614`, table `risk_findings`) keep triage status (open / investigating / dismissed, with a required note); they resolve automatically when a rule stops triggering and reopen if it triggers again. Status never changes the score. Analysts cannot triage findings about themselves.
  - AI explanation: the provider gets only the findings and score; output is rejected (and the offline template used) if it cites rules that did not trigger, states numbers not in the evidence, or adds fields. The score shown is always the rules' score. Rate limited; audited.
  - Dashboard: "high-risk identities" and the risk chart now come from the rule findings.
  - Seed: realistic sign-in history (last logon now matches it) plus deliberate scenarios — brute force, a 4-failure near miss that must not trigger, new-country sign-in, impossible travel, a weekend privileged grant, a failed revoke while LedgerFlow was offline, and a week-old privileged request. Placeholder risk events removed.
  - UI: Security Analytics page (overview, identities by level, findings with evidence and triage, detection-rule documentation) and an identity risk page (score breakdown, findings, "Explain with AI"). Hidden from managers and employees.
- **Evidence:** backend `pytest` — 261 passed; `ruff` clean; migration up/down/up + `alembic check` clean. Frontend `vitest` — 43 passed; `tsc` clean; `vite build` OK.
- **Not yet tested:** manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes`.

### Phase 12 — Audit, reports & exports
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-12-audit-reports` (built on `phase-11-security-analytics`)
- **Completed:**
  - Audit model (migration `b3e8f1c2d905`): `audit_logs` gains result, previous/new state, related request/ticket/workflow and affected identity; existing rows are backfilled. All derived centrally in `record_audit`.
  - Append-only: no update/delete API; ORM guard plus SQLite triggers reject changes; the dev seed/reset uses an explicit maintenance path.
  - Coverage: permission refusals (`access_denied`) and audit/report exports are now audited, alongside the existing login, identity, directory, ticket, AI, knowledge, workflow, request, certification, SoD and risk events.
  - Audit search (Admin): free text, action (exact or prefix), actor, target, identity, result, related record, inclusive date range; entry detail with before/after and entity/related history; CSV export of the filtered set.
  - Ten reports with CSV export: identity inventory, application access inventory, group membership (with basis), pending access requests, provisioning failures (from the audit trail, with current status), tickets by category and status, access review completion, SoD conflicts, risk events, JML workflows. Filters: department, status, date range. Managers get team-scoped identity, membership and pending-request reports; staff get all.
  - UI: Audit & Reports page (report list, filters, paged table, CSV export; Admin-only Audit log tab with filters, detail panel and export). Hidden from employees.
- **Evidence:** backend `pytest` — 294 passed; `ruff` clean; migration up/down/up + `alembic check` clean (also on a seeded DB). Frontend `vitest` — 47 passed; `tsc` clean; `vite build` OK.
- **Not yet tested:** manual browser click-through (please verify).
- **Upgrading an existing local DB:** `python -m alembic upgrade head`, then `python -m app.seed.seed_data --reset --yes`.

### Phase 13 — Integration testing, security review & hardening
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-13-integration-hardening` (built on `phase-12-audit-reports`)
- **Completed:**
  - Journey tests A–E (`tests/test_journeys.py`): joiner with privileged access, ticket with AI and knowledge citations, mover with old/new access comparison, certification with revocation, SoD detection, blocking and remediation, each checked against the audit trail.
  - Security tests (`tests/test_security.py`), enumerated from the OpenAPI schema (110 operations): anonymous access, forged tokens, role refusals, record scoping for employees and managers, self-approval, disabled and leaver accounts, no 5xx for any role or input, secret scanning of responses, SQL injection, unsafe input, security headers.
  - Defects fixed: leaver/inactive identities could still sign in (ADR-043); workflow grants bypassed SoD and fulfilment audit (ADR-044); invalid seeded AI result crashed the AI results view; no security headers and API docs exposed in all environments (ADR-045); Administration placeholder replaced by a read-only user list; not-found page; favicon; React Router warnings.
  - Quality: stricter TypeScript (`noUnusedLocals`, `noUnusedParameters`), dead code removed, test warnings eliminated, no secrets or real company data in the repository or history.
  - Report: [test-report.md](test-report.md) (results, defects and remaining risks).
- **Evidence:** backend `pytest` — 448 passed; `ruff` clean; migration up/down/up + `alembic check` clean from an empty DB. Frontend `vitest` — 50 passed; `tsc` clean; `vite build` OK. Clean clone: fresh venv + `npm ci`, migrate, seed, tests and build succeed. Browser crawl of all pages per role: no console errors or failed API calls.
- **Not yet tested:** manual browser click-through by the owner (please verify).
- **Upgrading an existing local DB:** no new migration; run `python -m app.seed.seed_data --reset --yes` to pick up the corrected seed.

### Phase 14 — Documentation, GitHub portfolio & demonstration
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `phase-14-portfolio-docs` (built on `phase-13-integration-hardening`)
- **Completed:**
  - Documentation checked against the code and rewritten where it had drifted:
    - README: overview, problem statement, features, architecture diagram, stack, screenshots, setup, demo accounts, AI configuration, tests and limitations. The setup now runs every backend command from `backend/`; the old instructions could create two different databases.
    - `architecture.md`, describing the actual structure, request flow and AI boundary.
    - `database-schema.md`, with an ER diagram generated from the models' foreign keys.
    - `api-documentation.md`, with an overview covering all 110 operations.
  - New documents: `modules.md`, `demo-script.md`, `learning-guide.md`, `roadmap.md`, `portfolio-summary.md`, plus 15 screenshots in `docs/screenshots/` taken from the running app on seed data.
  - Demo script run end to end in a browser against fresh seed data (14 steps, no server errors), and adjusted where the UI differed (ticket identity ID, duplicate manager names, approval dialog).
  - Defects found while preparing the demo and fixed with regression tests:
    - Timestamps were shown in the wrong time zone (ADR-046).
    - Membership history left out automated changes (ADR-047).
    - Ticket analysis could list the same SOP twice.
    - The wording of a blocked-grant message read like a pass.
- **Evidence:** backend `pytest` — 452 passed; `ruff` clean; `alembic check` clean. Frontend `vitest` — 51 passed; `tsc` clean; `vite build` OK. Fresh clone following the README: install, migrate, seed, run and tests succeed with the mock AI provider and no API key. Secret scan of the working tree and history: no secrets.
- **Not yet tested:** manual click-through by the owner (please verify).
- **Upgrading an existing local DB:** no migration needed; optionally `python -m app.seed.seed_data --reset --yes`.


## Enterprise transformation

Tracked in [transformation-progress.md](transformation-progress.md).

### Transformation Phase 3 — Core UI: design system, shell, dashboard, shared components
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `enterprise-ui-transformation` (built on `phase-14-portfolio-docs`)
- **Completed:** design tokens with light and dark themes; grouped, collapsible navigation with a mobile drawer; breadcrumbs; `Ctrl+K` search; live notification counts; account menu; role-specific dashboards with linked work queues; shared Modal, Drawer, Tabs, Popover, Toast, StatCard, Skeleton and sortable-header components; on-demand page loading. See [design-system.md](design-system.md) and ADR-048 to ADR-051.
- **Evidence:** frontend `vitest` — 66 passed; `tsc` clean; `vite build` OK (entry bundle 228 KB, down from 370 KB). axe across all roles in light and dark: colour-contrast failures 49 → 0, no new findings from the shell. No backend changes.
- **Not yet tested:** manual click-through by the owner (please verify).

### Transformation Phase 4 — Modules: shared patterns and redesigned screens
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `enterprise-phase-4-modules` (built on `enterprise-ui-transformation`)
- **Completed:** shared tabs with the tab in the address on six pages; shared date formatting everywhere; page titles match navigation; redesigned identity profile, ticket workspace, access request detail and certification campaign screens; optional approval and retain comments; page-level accessibility fixes. Backend: identity requests name the access and stage, and history names the actor.
- **Evidence:** frontend `vitest` — 69 passed; `tsc` clean; `vite build` OK. Backend ruff clean; new identity test passes. axe across all roles in light and dark, including four detail pages: 0 findings.
- **Not yet tested:** manual click-through by the owner (please verify).

### Transformation Phase 5 — Functional and security improvements
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `enterprise-phase-5-functional-security` (built on `enterprise-phase-4-modules`)
- **Completed:** security review against the brief; self-service password change that ends other sessions; account administration (enable/disable, role change, password reset with guard rails and audit); read-only applications catalogue. ADR-052, ADR-053; migration `c6a4e1f7d203`.
- **Evidence:** backend 13 new tests; frontend vitest 76 passed, `tsc` clean, build OK; axe 0 findings on all pages and the new dialogs; `alembic check` clean.
- **Not yet tested:** manual click-through by the owner (please verify).


### Transformation Phase 6 — Testing and refinement
- **Status:** Testing (implemented; pending owner verification)
- **Branch:** `enterprise-phase-6-testing-refinement` (built on `enterprise-phase-5-functional-security`)
- **Completed:** browser run of the full lifecycle on a clean database; responsive fixes (sidebar from 1024 px, shrinking grid children, contained scroll areas); workflow approval step links to its access request; dashboard activity shows the actor; realistic seed tickets; ADR-054 and ADR-055.
- **Evidence:** backend 470 passed, ruff clean; frontend vitest 77 passed, `tsc` clean, build OK; axe 0 findings; no horizontal overflow at 390 and 768 px for any role.
- **Not yet tested:** manual click-through by the owner (please verify).

### Transformation Phase 7 — Documentation
- **Status:** Testing (documentation complete; pending owner review)
- **Branch:** `enterprise-phase-7-documentation` (built on `enterprise-phase-6-testing-refinement`)
- **Completed:** new `USER_GUIDE.md`, `TECHNICAL_DOCUMENTATION.md`, `CONTRIBUTING.md`, `SECURITY.md` and `CHANGELOG.md`; README refreshed (modules, screenshots, test counts, documentation index, roadmap, contributing and licence notes); `.env.example` gained a frontend API URL note; `docs/architecture.md` folder list updated; all 18 screenshots in `docs/screenshots/` retaken from the current app.
- **Evidence:** screenshots were captured from the running app with no browser errors; facts in the guide (page size, upload fields, finding actions, approval rules, session lifetime) were checked against the code. No application code changed in this phase.
- **Not done:** `LICENSE` (waiting for the owner to choose one). The user guide has not been read through by anyone other than its author.

### Transformation Phase 8 — Final review
- **Status:** Testing (review complete; pending owner review)
- **Branch:** `enterprise-phase-8-final-review` (built on `enterprise-phase-7-documentation`)
- **Evidence:** a second browser run of the full lifecycle on a reseeded database passed with no errors; `ruff` and `alembic check` clean; no application code changed since the Phase 6 suite run (470 backend, 77 frontend passed). Details and open decisions are in [transformation-progress.md](transformation-progress.md).
