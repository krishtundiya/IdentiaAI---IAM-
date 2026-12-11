# Enterprise transformation: progress

This document tracks the work to turn IDENTIA AI into a coherent enterprise IAM product demonstration. It is the hand-over point between work sessions: read it before continuing.

Branches: `enterprise-ui-transformation` (Phase 3, built on `phase-14-portfolio-docs`), then `enterprise-phase-4-modules` (Phase 4, built on Phase 3), then `enterprise-phase-5-functional-security` (Phase 5, built on Phase 4), then `enterprise-phase-6-testing-refinement` (Phase 6, built on Phase 5), then `enterprise-phase-7-documentation` (Phase 7, built on Phase 6), then `enterprise-phase-8-final-review` (Phase 8, built on Phase 7).

| Phase | Scope | Status |
|---|---|---|
| 1. Audit | Inspect the whole project and report problems and priorities | Done |
| 2. Design direction | Design system, layout and page-by-page plan; owner approval | Done (approved) |
| 3. Core UI | Design tokens, themes, application shell, dashboard, shared components | Done (pushed) |
| 4. Modules | Move every page to the shared components; page-level fixes | Done (pushed) |
| 5. Functional and security | Missing workflows, backend gaps, permissions, validation | Done (pushed) |
| 6. Testing and refinement | Full test pass, page inspection, responsive checks | Done (pushed) |
| 7. Documentation | GitHub documents, user guide, technical documentation | Done, pending owner review |
| 8. Final review | End-to-end demonstration and final report | Done, pending owner review |

## Phase 1: audit findings (summary)

- **Working modules:** identities, directory, joiner/mover/leaver, access requests and approvals, certifications, SoD, tickets with AI analysis, knowledge base, risk analytics, audit log and reports.
- **Partial or missing:**
  - Applications and entitlements catalogue (no API or page).
  - Role management (read-only).
  - User administration and settings (list only; no create, disable, password change or MFA).
  - Unified approval inbox.
  - Role-specific dashboards (fixed in Phase 3).
  - Notifications and global search (fixed in Phase 3).
- **UI foundation:**
  - No theme or tokens.
  - 9 shared components.
  - Tabs built separately on 7 pages.
  - 18 hand-built tables, none sortable.
  - No dark mode.
  - One 370 KB bundle.
- **Accessibility (axe, all pages and roles):**
  - 49 contrast failures.
  - 16 controls whose screen-reader name did not match their visible text.
  - 5 heading-order problems.
  - 3 scroll areas that keyboards could not reach.
- **Data realism:**
  - Every ticket has the same creation date.
  - Repeated ticket summaries.
  - Duplicate names.
  - 59 of 107 identities flagged.
- **API consistency:** 25 list endpoints return unpaged arrays, 8 are paged.
- **Repository:**
  - `main` is behind (phases 3 to 14 are unmerged).
  - No LICENSE, CONTRIBUTING, root SECURITY, CHANGELOG or CI.
  - `AGENTS.md` is tracked although it is listed in `.gitignore`.

## Phase 2: design direction (approved)

- Inter, a neutral background, a dark sidebar and one blue accent. Status colours only for risk and state.
- Navigation grouped by IAM function, with role-specific labels.
- Top bar with breadcrumbs, global search, notifications and account menu.
- Dashboards per role, where each metric opens the list it counts.

The detail is in [design-system.md](design-system.md).

## Phase 3: core UI transformation

**Done:**
- Design tokens with light and dark themes. Theme choice in the account menu (ADR-048).
- New application shell:
  - Grouped, collapsible sidebar with a mobile drawer.
  - Breadcrumbs.
  - `Ctrl+K` search over pages, identities and tickets.
  - Live notification counts (ADR-050).
  - Account menu and skip link.
- Role-specific dashboards:
  - **Staff:** work-queue tiles that link to filtered lists, approval and failed-workflow queues, population tiles, charts and recent audit activity.
  - **Managers:** approvals and assigned review items.
  - **Employees:** account, own access, requests and tickets, with shortcuts to request access or get help.
- Shared components: `Modal`, `Drawer`, `Tabs`, `Popover`, `Toast`, `StatCard`, `Skeleton`, `SortableHeader`/`useSort`, date formatting and URL-backed filters (ADR-051). `ConfirmDialog` now traps focus and closes on Escape.
- Pages load on demand. The entry bundle went from 370 KB to 228 KB (ADR-049).
- Sign-in page moved to the new colours. The access-requests page uses the shared `Tabs`.

**Verified:**
- Frontend: `vitest` 66 passed (51 before, plus 15 new); `tsc` clean; `vite build` OK.
- axe across all four roles, in light and dark:
  - Colour-contrast failures went from 49 to 0.
  - The shell adds no new findings.
- Mobile (390 px): the drawer holds all links, and no page scrolls sideways.
- Backend unchanged.

**Left for Phase 4 (page level):**
- Connector buttons on the workflows page: screen-reader name does not match the visible text (8 buttons).
- Heading order on the analytics and audit pages.
- Scroll areas on the audit page that keyboards cannot reach.
- Pages still use their own tab markup (6 pages), inline dates and older table markup.
- Page titles do not all match the new navigation labels (for example "JML Workflows" and "IAM Ticket Intelligence").

## Phase 4: module transformation

Branch `enterprise-phase-4-modules`. Business rules and API calls are unchanged, except for one backend addition noted below.

**Shared patterns adopted across pages**
- Six pages use the shared `Tabs`, and the selected tab is kept in the address: Analytics, Directory, Governance, Identity profile, Knowledge base, Audit & reports.
- All dates go through `formatDate` and `formatDateTime`; no page formats dates itself.
- Page titles match the navigation labels (for example "Joiner · mover · leaver", "Knowledge base", "Risk analytics").
- Table headers carry `scope="col"`. Scrolling table areas can be reached with the keyboard.

**Redesigned screens**
- **Identity profile:** a header with actions; an "At a glance" row (applications, elevated access, pending requests, open tickets, risk); tabs for access, requests, tickets and history; a side panel with employment facts and the directory account.
  - Backend: an identity's requests now name the group, application, request type and current stage, and history entries name the person who acted (`employee_service.related_requests`, `identity_history`). One backend test added.
- **Ticket workspace:** a header with the requester and badges; description, AI assistance, conversation and activity in the main column; details, status update, and assignment and escalation in the side panel.
- **Access request detail:** a header with type, access and identity; a progress timeline that starts with "Submitted" and names who decided each stage and when; policy checks; a details panel. Approvers can add an optional comment, which is sent with the decision.
- **Certification campaign:** a header with status and actions, a progress card and totals as stat cards. The item filter is kept in the address (`?items=`). Reviewers can add an optional comment when retaining access.

**Accessibility fixes**
- Connector buttons on the workflows page: the screen-reader name now matches the visible text.
- Heading order fixed on the analytics, audit and ticket pages.
- Side panels and the main sidebar have distinct landmark names.

**Evidence**
- Frontend: `vitest` 69 passed (3 new tests); `tsc` clean; `vite build` OK.
- Backend: ruff clean; identity tests 13 passed (1 new). Full suite: see the end-of-phase report.
- axe across all four roles in light and dark, now also covering the identity, request, ticket and campaign detail pages: **0 findings**.
- Mobile (390 px): the drawer holds all links; the identities and ticket pages do not scroll sideways.
- Screenshots of each redesigned screen were checked with no browser errors.

**Left for later phases**
- `SortableHeader` is used on the identity access table only; other tables keep their existing order. Not changed, to avoid altering page behaviour without tests.
- No manual click-through by the owner yet.

## Phase 5: functional and security improvements

Branch `enterprise-phase-5-functional-security`.

**Security review (Part 5 of the brief): findings**
- Authentication on every endpoint: 114 operations; only `login` and `health` are public. Covered by the existing parameterised test.
- Authorisation: permission checks on every staff and admin function, per-record scope checks on identity, ticket, request and campaign records, no self-approval, leaver lockout. All covered by `test_security.py`.
- Passwords are Argon2id hashes. Failed logins are throttled and give no account enumeration. The default `SECRET_KEY` is refused outside development.
- AI boundary: the AI layer only classifies, explains and recommends. It has no route to approve, provision or change records.
- Audit: every committed change writes an audit entry, except ticket comments, which are recorded in the ticket's own activity trail. Checked by a scan of every function that commits.
- **Gaps found and fixed:** no password change; no way to disable, re-enable or re-role a login account, or reset its password; nothing ended other sessions after a credential change.

**Implemented**
- **Change password** (account menu, every role). Needs the current password; new password of 12–128 characters, without the email name; 5 attempts a minute. Other sessions end; this session gets a new token (ADR-052).
- **Account administration** (Administration page, System Administrator). Disable or enable, change role, reset password. A reason is required and each change is audited without secrets. The temporary password is shown once. Administrators cannot change their own account, the last active System Administrator cannot be removed, and Manager/Employee roles need a linked identity.
- **Applications catalogue** (`/applications`, IAM staff). Applications with connector status, access groups by risk, the entitlements each grants and current holders, with search and a risk filter kept in the address. The dashboard's Applications tile now opens it.
- Migration `c6a4e1f7d203` adds `app_users.credentials_changed_at`.

**Decisions:** ADR-052 (credentials version in tokens), ADR-053 (roles stay in code; catalogue read-only).

**Evidence**
- Backend: 13 new tests in `test_accounts.py`; security list extended for the new endpoints. Full suite: see the end-of-phase report. Migration upgrades, downgrades and re-applies on a copy of the dev database; `alembic check` reports no drift.
- Frontend: 7 new tests (`accounts.test.tsx`); vitest 76 passed; `tsc` clean; build OK.
- axe across all roles in light and dark: 0 findings. The change-password and change-role dialogs: 0 findings in both themes.

**Left for later phases**
- No MFA and no forced change of a reset password at next sign-in (documented in `security.md`).
- The 25 unpaged list endpoints found in Phase 1, and the new catalogue endpoint, still return plain arrays. Changing them affects every list page, so it is a Phase 6 candidate.
- Seed data realism (identical ticket creation dates, repeated summaries) for demo readiness.
- Sorting on more tables.

## Phase 6: testing and refinement

Branch `enterprise-phase-6-testing-refinement`.

**The identity lifecycle in a real browser.** The required journey was run through the actual UI against a freshly seeded scratch database (not the dev database): a joiner is created by an IAM analyst; the identity gets birthright access; a privileged group becomes an access request; the analyst is not offered Approve on a request they raised; the line manager approves; a different person (the administrator) gives the IAM approval; the workflow completes and provisions in simulation; the audit trail holds `access_request_created`, `access_request_approved`, `access_provisioned` and `access_request_fulfilled`; a certification campaign on the application is created; the manager revokes the access in review; IAM runs the removal; the membership shows as removed and the identity's history lists every step. No browser errors. The run found one usability defect, fixed below.

**Responsive check.** Every page, for all four roles, at 390 px and 768 px, plus the identity, request, ticket, campaign and workflow detail pages. First run: 54 page-and-width combinations overflowed sideways. Causes and fixes:
- At 768 px the full sidebar left too little room; the header ran off the edge on every page. The sidebar now starts at 1024 px and the drawer covers smaller screens (ADR-054).
- Wide tables inside grid cards pushed phone dashboards sideways. Grid items can now shrink.
- Hidden screen-reader labels in table headers escaped their scroll area and widened the page. Scroll areas are now positioned.
- The risk analytics tables had no scroll area; workflow step text with long directory paths did not wrap.
- Final run: no overflow on any page, role or width.

**Fixes found by use**
- Workflow approval steps showed "Access request #7" as plain text, a dead end for the person who needs to approve it. It now links to the request.
- Dashboard "Recent audit activity" showed `app_user #1`; it now names who acted.

**Seed data realism.** Tickets now have three wordings per category (18 distinct summaries, was 8), creation dates spread over five weeks with numbers following dates, and resolved and closed tickets carry resolved and closed times. A dedicated random generator keeps every other seeded value unchanged. The dev database is not reseeded automatically; reseeding wipes local data (`python -m app.seed.seed_data --reset --yes`).

**Decision:** ADR-055 (small reference lists stay unpaged).

**Evidence:** see the end-of-phase report for the final test counts. axe: 0 findings on all pages for all roles in light and dark, and on the new dialogs.

**Left for later phases**
- The browser lifecycle script is not in the repository; it needs a browser-automation dependency. A candidate for the CI item in the roadmap.
- Labels that wrap a `<select>` include the selected option in their accessible name. Not flagged by axe; a candidate for a shared form field component.
- Sorting on more tables.

## Phase 7: documentation

**Added:** `USER_GUIDE.md` (every workflow by role, with screenshots), `TECHNICAL_DOCUMENTATION.md` (links to the detailed documents instead of repeating them), `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`.

**Updated:** `README.md` (modules, screenshots, counts 470 backend and 77 frontend, documentation index, roadmap, contributing, licence note), `.env.example` (frontend API URL note), `docs/architecture.md`, `docs/development-progress.md`. All 18 screenshots were retaken from the current app.

**Checked against the code while writing:** identity page size (20), knowledge upload fields, risk finding actions, approval stages, session lifetime, directory example queries. Corrections were made where the first draft was wrong.

**Left for the owner:** a `LICENSE` choice, and whether to keep `AGENTS.md` (an AI-agent instruction file that is tracked although `.gitignore` lists it).

## Phase 8: final review

**End-to-end run (browser, freshly reseeded scratch database):** a joiner workflow created an identity and an access request for CloudVault administrator; an analyst had no Approve button; the manager and then an IAM approver approved; the workflow completed and the identity held the group; the audit log showed created, approved, provisioned and fulfilled entries. A certification campaign was created, the manager revoked the access, IAM ran the removal ("1 fulfilled"), and the membership showed as removed. No browser errors.

**Checks:** backend `ruff` clean and `alembic check` clean on the final branch. The Phase 7 branch changes no application code (`git diff` of `backend/` and `frontend/` against Phase 6 is empty), so the Phase 6 results stand: backend 470 passed, frontend 77 passed, `tsc` and build clean, axe 0 findings, no overflow at 390 and 768 px.

**Repository checks:** no tracked `.env`, database, log or upload files; a pattern scan of tracked text files found no keys or tokens; no commit message or author mentions an AI tool.

**Decisions taken under the owner's delegation ("do whatever is best for the project"):** MIT `LICENSE` added in the owner's name (easy to change); `AGENTS.md` removed from version control and kept on disk, since `.gitignore` already lists it; the browser script stays out of the repository to avoid a new dependency; the development database was not reseeded, to protect local data. Phases 7 and 8 were pushed and `main` was fast-forwarded.

**Original open items (now resolved as above):**
1. Approve pushing `enterprise-phase-7-documentation` and `enterprise-phase-8-final-review`.
2. Decide whether `main` should be fast-forwarded to the final branch.
3. Choose a `LICENSE` (none added).
4. Decide whether to keep `AGENTS.md` tracked.
5. Decide whether to add the browser lifecycle script to the repository (it would need a Playwright dev dependency).
6. The development database `backend/identia_ai.db` was not reseeded, so it still has the older ticket data. Reseeding wipes local data.

**Repository suggestions:** name `IdentiaAI` is fine; a one-line description such as "IAM simulation: identity lifecycle, access requests, certifications, SoD and AI-assisted ticket triage (synthetic data)"; topics `iam`, `identity-governance`, `fastapi`, `react`, `typescript`; squash nothing, since the phase-by-phase history documents the work.
