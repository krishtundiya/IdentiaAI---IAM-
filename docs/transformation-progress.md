# Enterprise transformation: progress

This document tracks the work to turn IDENTIA AI into a coherent enterprise IAM product demonstration. It is the hand-over point between work sessions: read it before continuing.

Branches: `enterprise-ui-transformation` (Phase 3, built on `phase-14-portfolio-docs`), then `enterprise-phase-4-modules` (Phase 4, built on Phase 3).

| Phase | Scope | Status |
|---|---|---|
| 1. Audit | Inspect the whole project and report problems and priorities | Done |
| 2. Design direction | Design system, layout and page-by-page plan; owner approval | Done (approved) |
| 3. Core UI | Design tokens, themes, application shell, dashboard, shared components | Done (pushed) |
| 4. Modules | Move every page to the shared components; page-level fixes | Done, pending owner review |
| 5. Functional and security | Missing workflows, backend gaps, permissions, validation | Not started |
| 6. Testing and refinement | Full test pass, page inspection, responsive checks | Not started |
| 7. Documentation | GitHub documents, user guide, technical documentation | Not started |
| 8. Final review | End-to-end demonstration and final report | Not started |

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

## Next: Phase 5 (functional and security)

Review missing workflows, backend gaps, permission checks and input validation, as set out in the transformation brief.
