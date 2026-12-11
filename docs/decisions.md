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

## ADR-006: Stateless JWT access tokens with a logout denylist
- **Decision:** Login returns a short-lived (30 min) signed JWT (HS256, `sub` + `jti` + `exp`). Logout stores the token's `jti` in `revoked_tokens` until it expires. The user's role and `is_active` flag are always re-read from the database, never trusted from the token.
- **Why:** Simple to use from a React SPA without cookies/CSRF handling, yet deactivating a user or logging out takes effect immediately. No refresh tokens yet — keeps the surface small; revisit if sessions need to be longer.

## ADR-007: Argon2id password hashing; generic login errors; in-memory throttle
- **Decision:** `argon2-cffi` (Argon2id, library defaults). Wrong password, unknown email and inactive account all return the same `401` and the same timing profile. After 5 failures per email in 15 minutes login returns `429`.
- **Why:** Avoids account enumeration and slows guessing. The throttle is in-process memory (fine for a single local server); a multi-worker deployment would need a shared store.

## ADR-008: Permissions in one table, enforced by dependencies and services
- **Decision:** `app/core/permissions.py` maps each role to a set of permissions. Routes declare `require_permission(...)`; data scoping (own record / direct reports / all) and approval rules live in services so they cannot be bypassed by a new route.
- **Why:** One place to read and test the policy. Out-of-scope records return `404` rather than `403` so their existence is not leaked.

## ADR-009: Approval rules (Phase 3 slice)
- **Decision:** A decision can only be made on a `pending` request (`409` otherwise, so decisions are final). Nobody may decide a request they raised or one that grants access to their own employee identity. Groups with risk level `high`/`critical` are "privileged": only IAM Analyst / System Administrator may decide them. Managers may decide standard requests only for their direct reports. Approving records the decision; it does **not** provision access (Phase 9).
- **Why:** Matches the plan's separation-of-duties rules. Self-approval is blocked for all requests, which is stricter than the plan's minimum (privileged only).

## ADR-010: `app_users.employee_id` link
- **Decision:** Optional unique FK from a login account to its workforce `employees` row.
- **Why:** Required to answer "who are my direct reports?" and "is this my own record?". Operators (admin/analyst) can have no employee row.

## ADR-011: Dashboard visible to IAM staff only
- **Decision:** `GET /dashboard/summary` requires `dashboard:view` (Analyst, Admin). Managers and employees see a personal home with a link to their own identity. Recent audit activity is included only for `audit:view` holders.
- **Why:** Organisation-wide counts (risk, failures) are operational data, not something every employee needs; keeps least privilege consistent with the audit rules.

## ADR-012: Lifecycle status changes only through explicit actions
- **Decision:** `employment_status` is removed from `PATCH /employees/{id}`; `activate`/`deactivate` endpoints require a reason and write audit events. Nothing deletes an identity.
- **Why:** Status changes are sensitive JML events; separating them makes them auditable and keeps history intact.

## ADR-013: No chart library
- **Decision:** Dashboard charts are simple single-series horizontal bars built with Tailwind, each with a table view.
- **Why:** Four category counts don't justify a charting dependency; the table toggle keeps numbers accessible.

## ADR-014: Directory state lives on the employee row
- **Decision:** The simulated AD account is one-to-one with the identity, so its state (`ad_account_enabled`, `ad_account_locked`, password/logon timestamps, `ou_id`) is stored on `employees`, and OUs are a separate self-referencing table.
- **Why:** Avoids a duplicate "AD user" copy of each identity, which the plan forbids (modules share data). Enabled and locked are separate booleans because they are separate states in AD.

## ADR-015: Privileged group grants consume an approved access request
- **Decision:** Adding a `high`/`critical` group requires `access_request_id` of an `approved` request for the same employee and group; it is then marked `fulfilled`.
- **Why:** "Stronger approval controls" for privileged groups using the Phase 3 approval rules (no self-approval, analyst/admin approver), without building the Phase 9 provisioning engine early. One approval = one grant.

## ADR-016: Natural-language directory search is a regex allowlist
- **Decision:** No LLM is involved in Phase 5. A small set of intents (inactive, locked, disabled, privileged, group members, plus an optional department) is recognised with regular expressions and mapped to the existing structured filters.
- **Why:** Deterministic, testable and safe: user text never reaches SQL or code. An AI provider can later propose the same structured filters, still validated by this code.

## ADR-017: AI providers produce text; the service decides what is valid
- **Decision:** A provider (`mock` or `gemini`) only returns a JSON string. `ticket_ai_service` parses it into the strict `TicketAnalysis` schema (`extra="forbid"`, fixed category/priority/team lists, confidence 0–1), removes applications and SOP references that don't exist in the database, and flags confidence < 0.6 or "Other IAM Incident" for human review. On any provider or validation failure it falls back to the mock provider and records why (or returns `502` if `AI_FALLBACK_TO_MOCK=false`).
- **Why:** The model can't invent actions, values or sources, and the app works fully offline. The mock is deterministic, so tests and demos are repeatable.

## ADR-018: AI never changes ticket state
- **Decision:** Analysis results are stored as read-only records labelled "recommendation only". Only an analyst's feedback (accept/edit/reject) can copy the **category and priority** to the ticket, and only when they tick "apply". Status, assignment and access are never changed by AI.
- **Why:** Human-in-the-loop for every operational decision; the stored AI output stays unchanged so its accuracy can be measured against analyst feedback.

## ADR-019: Gemini over direct HTTPS, no SDK
- **Decision:** The Gemini provider calls the `generateContent` REST endpoint with `httpx` (already a dependency), JSON response mode, the key in the `x-goog-api-key` header and a configurable timeout. Ticket text is wrapped as untrusted data in the prompt.
- **Why:** No extra dependency; errors (timeout, 429 quota, 401/403 key, malformed body) map to clear fallback reasons and are testable with `httpx.MockTransport`.

## ADR-020: Requesters can see their tickets; work notes stay internal
- **Decision:** `GET /tickets` is open to every signed-in user but scoped: staff see all; others see tickets for themselves, tickets they reported, and (managers) their direct reports'. Internal work notes and their history events are hidden from non-staff. Only staff change status, assign, escalate or run AI.
- **Why:** A ticket system is useless if requesters can't follow their own tickets, while triage notes may contain sensitive investigation details.

## ADR-021: Keyword (BM25) retrieval, no embeddings
- **Decision:** Retrieval is BM25 over chunk text plus document title and section, computed in-process, with simple stemming and a small IAM synonym map (lockout→lock, onboarding→joiner…). A chunk must match all terms of a one- or two-word question and at least half of longer ones.
- **Why:** The corpus is a few dozen fictional SOPs; BM25 is accurate enough, deterministic, explainable and needs no model download or paid vector store. The plan allows embeddings only if free/local; the retriever sits behind one `search()` function so a vector index can be added later.

## ADR-022: Citations are built by the server, not the model
- **Decision:** Sources are numbered 1..n by the service. A provider returns `{answer, cited_sources, insufficient_evidence}`; the service rejects answers that cite a number it didn't supply or cite nothing, then builds each citation (title, page, section, excerpt) from the database row. If retrieval returns nothing, no provider is called and the answer states that the knowledge base lacks evidence.
- **Why:** Makes fabricated citations, page numbers and titles structurally impossible and keeps "I don't know" honest and cheap.

## ADR-023: Audience per document, admin-only management
- **Decision:** Each document is `all` or `staff`. Retrieval, listing and detail filter by the caller's role before scoring; out-of-audience documents return `404`. Only System Administrators upload or remove documents (`knowledge:manage`).
- **Why:** Internal runbooks (provisioning failures, privileged access) shouldn't leak to every employee via the assistant, and the knowledge base is a controlled source of truth.

## ADR-024: Minimal parsers for untrusted files
- **Decision:** PDF text via `pypdf`; DOCX via `zipfile` + `ElementTree` (no `python-docx`/`lxml`), reading only `word/document.xml`, rejecting DOCTYPE/ENTITY declarations and archives over 50 MB uncompressed. Original files are stored under random names in `KNOWLEDGE_STORAGE_DIR` and never served back.
- **Why:** Small attack surface and no heavy native dependency; uploaded text is only ever used as quoted data.

## ADR-025: Controlled workflow templates with steps fixed at creation
- **Decision:** Joiner, Mover and Leaver are code templates. On creation the input is validated and the full ordered step list is generated (including one grant/revoke step per group from the role mapping) and stored. Execution only walks that list.
- **Why:** Users can't compose arbitrary workflows, the plan is visible before anything runs, and each step's outcome is auditable on its own.

## ADR-026: Idempotency at three levels
- **Decision:** (1) Optional `Idempotency-Key` header returns the existing workflow on a repeated create; one open workflow per identity. (2) Completed steps are never re-executed; only failed steps can be retried, up to 3 attempts. (3) `grant`/`revoke` check current state first and return `already_present`/`not_present` instead of acting twice.
- **Why:** The plan requires that a retry can never duplicate a completed provisioning operation; each layer guards a different failure (double submit, retry, external change).

## ADR-027: Provisioning failures don't stop independent steps
- **Decision:** A failed grant/revoke marks only that step failed; the remaining independent steps continue, and the final report step runs only once every step is done. Validation/account steps still stop the workflow when they fail.
- **Why:** A leaver must revoke everything it can even if one application is down, and the report must show successes and failures separately.

## ADR-028: Approval checkpoints use real access requests
- **Decision:** Non-birthright access in a workflow creates an `access_requests` row and an "approval" step. The existing decision endpoint (with its separation-of-duties rules) decides it and resumes the workflow; rejection skips the gated grant. Birthright access from the department role mapping is pre-approved by policy.
- **Why:** One approval system for the whole app; nothing in the workflow (and no AI) can approve on someone's behalf, and rejected requests are never provisioned.

## ADR-029: Simulated connectors
- **Decision:** Each application has `connector_status` (`online`/`offline`), switchable only by a System Administrator. Offline connectors make grant/revoke fail with a clear reason.
- **Why:** Deterministic, demonstrable failure handling and retries without random faults.

## ADR-030: Staged approval for privileged access
- **Decision:** Each request stores `required_stages` (2 for high/critical grants, otherwise 1) and `current_stage` (`manager`, then `iam`). The manager stage may be decided by the subject's line manager or by IAM staff; the IAM stage only by IAM staff. Nobody may decide their own request or their own identity, or decide both stages. Rejection needs a comment. This supersedes the single-approver rule in ADR-009.
- **Why:** The plan requires manager plus additional IAM approval for privileged access and that one person can never approve both.

## ADR-031: Approval and provisioning are separate, policy-checked states
- **Decision:** Approval never changes access. IAM staff provision an approved request; deterministic checks (approvals recorded, application active, identity active, account enabled, no new SoD conflict) run immediately before and are stored on the request. A failed check sets `policy_blocked` (final); a connector failure sets `provisioning_failed` (retryable). Only `approved`/`provisioning_failed` requests can provision.
- **Why:** Conditions can change between approval and fulfilment (identity terminated, conflicting access added); re-checking at the point of change keeps provisioning safe and explainable.

## ADR-032: Effective access explains every membership
- **Decision:** Expected access = groups of the department's roles + groups of roles assigned to the identity. Each actual membership gets one basis: `role`, `approved_request` (a fulfilled grant request) or `unexplained`. Unexplained memberships, and any access held by a non-active identity, are reported as excessive. Assigning a role changes expected access only; it does not grant anything.
- **Why:** Gives reviewers (and Phase 10 certification) a deterministic answer to "why does this person have this access?".

## ADR-033: Campaign scope and reviewers are fixed at creation
- **Decision:** Creating a campaign snapshots every active membership in scope as a review item (subject, group and the access basis at that time) and assigns one reviewer per item: the subject's line manager when they have a login, otherwise the fallback reviewer (or the fallback for everything with the "fixed" strategy). A reviewer is never the subject. Later access changes don't alter the campaign.
- **Why:** Certification evidence must show exactly what was reviewed, by whom, at a point in time.

## ADR-034: Revoke decisions use the access-request removal path
- **Decision:** A revoke decision raises a revoke access request that is already approved by the reviewer's decision. Removal happens only when IAM staff provision it (individually or for the whole campaign), with the same policy checks and connector handling as any request.
- **Why:** One controlled, audited way to change access; certification can't bypass provisioning checks, and failures are visible and retryable.

## ADR-035: Investigate is an open state; completion counts final decisions only
- **Decision:** `investigate` keeps the item open (it must end as retain or revoke). Completion = (retain + revoke) / total; the campaign becomes `completed` automatically when no pending or investigating items remain.
- **Why:** "Under investigation" isn't a certification outcome; counting it as done would overstate progress.

## ADR-036: SoD conflicts are detected from live data and stored for triage
- **Decision:** Detection joins active memberships to group entitlements and matches active two-entitlement rules (the pair may come from one or two groups). Results are synchronised into `sod_conflicts` (on every conflicts listing and on scan) so status and notes persist; conflicts resolve automatically when access changes and reopen if detected again. Only a System Administrator may accept risk.
- **Why:** Findings must always reflect actual access, while investigation history must survive between scans. Rules are demonstrative and are not presented as a compliance determination.

## ADR-037: Risk scores are deterministic rule sums, not model output
- **Decision:** Each rule has fixed points and documented thresholds (`risk_rules.CONFIG`); an identity's score is the capped sum of its triggered rules. Evaluation takes an explicit `as_of` time and returns results in a stable order.
- **Why:** Analysts must be able to explain and reproduce every score from evidence; a model-generated score can't be audited or tested for boundaries.

## ADR-038: Findings are stored for triage; status does not affect the score
- **Decision:** Findings are synchronised into `risk_findings` (one per identity and rule) on every analytics read. Analysts can mark them investigating or dismissed with a note; resolution happens only when the rule stops triggering, and a resolved finding reopens if it triggers again.
- **Why:** Investigation history must persist, but dismissing a finding must not hide a condition that still holds; the score keeps reflecting the data.

## ADR-039: AI may explain findings but cannot add evidence or change a score
- **Decision:** The AI provider receives only the triggered findings and the computed score. Output must match a strict schema; it is rejected if it cites rules that did not trigger or states numbers absent from the evidence, and the offline template is used instead. The API returns the rules' score separately from the text.
- **Why:** The plan requires that AI cannot invent evidence or alter risk; validation enforces that rather than relying on the prompt.

## ADR-040: Audit fields are derived centrally; entries are append-only
- **Decision:** `record_audit` derives result, previous/new state, related record and affected identity from each call (explicit arguments win, then conventional `before`/`after`/`changes` and `*_id` detail keys). Updates and deletes are rejected by an ORM guard and, on SQLite, by database triggers; only the development seed/reset may lift this.
- **Why:** Dozens of call sites already audit; deriving the fields in one place makes every module consistent without rewriting each call, and immutability enforced below the API also stops accidental changes from application code.

## ADR-041: Permission refusals are audited
- **Decision:** `require_permission` records `access_denied` (endpoint, method, role, required permission) before returning `403`.
- **Why:** Repeated attempts to reach admin functions are a security signal and should be visible in the trail.

## ADR-042: Reports are a server-side registry with row-level scoping
- **Decision:** Each report is a deterministic builder over live data with declared columns and filters. Staff see all reports; managers see only team reports, and rows are filtered to identities in their scope on the server for both the view and the CSV. Reports a role cannot run return `404`. Exports use the same rows as the view, are capped, formula-safe and audited.
- **Why:** The export must never contain more than the user may see on screen, and one code path for view and export keeps them identical.

## ADR-043: Sign-in follows the identity lifecycle
- **Decision:** An application login linked to an identity is accepted only while that identity is not `inactive` or `terminated` and its directory account is enabled. The check runs at login and on every authenticated request; `on_leave` remains allowed. Refusals use the same generic error as a wrong password.
- **Why:** Phase 13 testing showed a leaver could still sign in after the Leaver workflow disabled their account. Disabling the identity must end application access immediately, including for tokens already issued.

## ADR-044: Workflow grants use the same policy as manual provisioning
- **Decision:** The JML workflow's grant step calls the access-request policy check (including SoD). A failing request becomes `policy_blocked` with the reason, the step is marked rejected and both outcomes (`access_request_policy_blocked` / `access_request_fulfilled`) are audited.
- **Why:** Testing found workflow grants bypassed the SoD check and left no fulfilment audit entry, so the same access could be granted by one path and refused by another.

## ADR-045: Baseline HTTP security headers; API docs only in development
- **Decision:** A middleware adds nosniff, frame-deny and no-referrer headers to every response, and no-store plus a deny-all CSP to API responses. FastAPI's `/docs`, `/redoc` and `/openapi.json` are enabled only when `ENVIRONMENT=development`.
- **Why:** Cheap defence in depth: JSON responses are never rendered or framed, sensitive data is not cached, and the full API map is not published outside development.

## ADR-046: Timestamps are returned as explicit UTC from one column type
- **Decision:** All timestamp columns use `UTCDateTime`, a SQLAlchemy type that stores UTC (converting aware values) and returns timezone-aware UTC values. The database schema is unchanged.
- **Why:** SQLite stores no offset, so the API returned naive values that browsers treated as local time, and times were off by the viewer's UTC offset. Phase 12 fixed this in two services; one column type fixes it everywhere and prevents it from coming back.

## ADR-047: Membership history shows every source of change
- **Decision:** A directory account's membership history includes grants and removals applied by access requests, workflows and certification remediation (`access_provisioned` / `access_revoked`) alongside manual directory edits. Each entry is labelled with its source.
- **Why:** The history is where an analyst checks why someone has or lost access. Showing only manual edits made automated changes invisible there, even though they were audited.


## ADR-048: Theme tokens drive the existing Tailwind palettes
- **Decision:** The colour palettes the pages use (`slate`, `sky`, `emerald`, `amber`, `rose`, `violet`) read their values from CSS variables. A `.dark` class on `<html>` swaps the variables. `sky` becomes the product's blue accent.
- **Why:** About 60 files already use these classes. Mapping them to tokens gave every page the new accent, WCAG AA contrast and a dark theme in one change, without rewriting pages. The trade-off is that a class name no longer says the exact colour (`text-slate-500` is light grey in dark mode). The rules are documented in `design-system.md`.

## ADR-049: Pages are loaded on demand
- **Decision:** Every page except sign-in is imported with `React.lazy` and shown inside a `Suspense` fallback.
- **Why:** The single 370 KB bundle loaded every page at sign-in. The entry bundle is now 228 KB, and each page is loaded the first time it is opened.

## ADR-050: Shell notifications are derived, not stored
- **Decision:** The notification menu shows live counts from existing list endpoints (approvals, assigned review items, failed workflows, open tickets, the user's pending requests). It refreshes when opened and every 60 seconds. There is no notification table and no read/unread state.
- **Why:** It shows real work without adding backend state that could drift from the records. A stored feed with read state can be added later if needed (roadmap).

## ADR-051: List views take their filters from the address
- **Decision:** Tabs and the main filters can be set from the page address (`/requests?tab=approvals`, `/workflows?status=failed`, `/tickets?open_only=1`, `/identities?status=active`, `?new=1` to open a form). The access-request tabs and status filter also write back to the address.
- **Why:** Dashboard tiles and notifications must open the exact list they count, and filtered views should survive a refresh and be shareable.

## ADR-052: A password change ends other sessions through a credentials version in the token
- **Decision:** `app_users.credentials_changed_at` records the last password change or reset. Each access token carries it as a `cv` claim (milliseconds; `0` if never changed), and a token whose `cv` differs from the account's current value is rejected. The session that changed its own password receives a new token.
- **Why:** After a password change or an administrator reset, sessions that may belong to someone else must end. Comparing the token's issue time does not work, because it has whole-second precision and a token issued in the same second would survive. Listing every issued token would need a session table. One nullable column and one claim give an exact check. Tokens issued before this change have no `cv` and are treated as `0`, so existing sessions keep working until a password changes.

## ADR-053: Roles stay defined in code; the applications catalogue is read-only
- **Decision:** Administrators can assign one of the four existing roles to an account, but cannot create roles or edit what a role allows. The applications catalogue lists applications, groups, entitlements and holders, but has no create or edit actions.
- **Why:** The permission table in `app/core/permissions.py` is the single source of truth, and every backend check reads it. Editable roles would need a policy model, review of every check and a migration path. Applications, groups and entitlements are part of the simulated target systems and their seed data; changes to them would also change SoD rules, certifications and risk scores. Both stay out of scope until a phase that designs them properly.

## ADR-054: The full sidebar starts at 1024 px
- **Decision:** The fixed sidebar is shown from the `lg` breakpoint (1024 px). Below that, the menu button opens the navigation drawer. Grid items may shrink below their content width (`.grid > * { min-width: 0 }`), and table scroll areas are positioning contexts (`.overflow-x-auto { position: relative }`).
- **Why:** At 768 px the 256 px sidebar left too little room. The header's search, notifications and account menu ran off the right edge on every page, and tables were squeezed. Wide tables inside grid cards also pushed phone pages sideways, because grid items do not shrink by default. Screen-reader-only table labels escaped their scroll area for the same kind of reason. A browser check of every page, for every role, at 390 px and 768 px now finds no sideways overflow.

## ADR-055: Small reference lists stay unpaged
- **Decision:** The 26 list endpoints that return plain arrays stay as they are. They are bounded reference data (departments, OUs, roles, groups, rules, connectors), lists scoped to one identity, ticket or campaign, or analytics over the identity population.
- **Why:** The largest real case is a campaign covering all active access (about 400 items), which the page already filters. Paging these would change most list pages and their tests for no visible gain at this scale, and the brief asks not to rebuild working features. Identity history is the one list that grows without limit; it is the first candidate if paging is added later (roadmap).

