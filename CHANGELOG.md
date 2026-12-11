# Changelog

All notable changes to IDENTIA AI are listed here, newest first. The project has two stages: the original build (phases 1–14) and the enterprise transformation (transformation phases 1–8). Test counts are those recorded in `docs/test-report.md` and `docs/transformation-progress.md`.

## Transformation phase 8 — Final review

- End-to-end browser run repeated on a reseeded database; MIT licence added; `AGENTS.md` no longer tracked.

## Transformation phase 7 — Documentation

- Added `USER_GUIDE.md` (every workflow, by role), `TECHNICAL_DOCUMENTATION.md`, `CONTRIBUTING.md`, `SECURITY.md` and this changelog.
- Refreshed `README.md`, `.env.example` and the screenshot set.

## Transformation phase 6 — Testing and refinement

- Browser-tested the full joiner → request → approval → provisioning → certification → revocation lifecycle on a clean database.
- Fixed responsive layout: full sidebar from 1024 px, grid children can shrink, scroll areas contain screen-reader-only labels. No horizontal overflow at 390 px and 768 px on any page for any role.
- Workflow approval steps link to the access request they wait on.
- Dashboard recent activity shows who did what.
- Seed tickets read like a real queue: varied wording, realistic dates, resolved and closed timestamps.
- Decisions ADR-054 and ADR-055.

## Transformation phase 5 — Functional and security improvements

- Change your own password (12–128 characters, rate limited, audited).
- Administrators can change a user's role or active state and reset a password; each needs a reason and is audited. The last active administrator cannot be removed.
- Sessions end when the password changes (credentials-version claim in the token).
- New read-only application catalogue page.
- Migration `c6a4e1f7d203`. Decisions ADR-052 and ADR-053.

## Transformation phase 4 — Module redesign

- Identity profile, ticket workspace, access request detail and certification review redesigned.
- Shared tabs, dates, page titles and URL-held filters.
- Landmark labels and heading order fixed; axe reports no findings.

## Transformation phase 3 — Design system and shell

- New design tokens, light and dark themes, app shell, and role-specific dashboards.

## Phase 14 — Portfolio documentation

- README, demo script, screenshots, portfolio summary and learning guide.

## Phase 13 — Hardening and test report

- Integration journeys, security tests, response security headers, interactive API docs limited to development.

## Phases 3–12 — Core modules

- Phase 12: audit trail, audit search and role-restricted reports.
- Phase 11: security analytics and deterministic risk scoring.
- Phase 10: access certification and separation-of-duties detection.
- Phase 9: access requests, RBAC and two-stage approval.
- Phase 8: joiner, mover and leaver workflow engine with provisioning simulation.
- Phase 7: SOP knowledge base and grounded assistant with citations.
- Phase 6: IAM ticket management and AI ticket analysis (mock or Gemini provider).
- Phase 5: simulated Active Directory administration.
- Phase 4: dashboard and identity management.
- Phase 3: authentication, application users and backend RBAC.

## Phases 1–2 — Foundations

- Repository inspection, architecture and data model design.
