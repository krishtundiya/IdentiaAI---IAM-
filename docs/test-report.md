# IDENTIA AI — Test Report (Phases 13–14)

> Integration testing, security review and quality hardening of a local learning project that uses synthetic data.
> The project's developer did this review using automated tests and manual probing. **It is not a professional penetration test, security audit or certification**, and it does not mean the application is safe to deploy with real data.

## Summary

| Area | Result |
| :--- | :--- |
| Backend tests (`pytest`) | 452 passed, 0 failed, 0 warnings |
| Frontend tests (`vitest`) | 51 passed, no React Router warnings |
| TypeScript (`tsc --noEmit`, with `noUnusedLocals` / `noUnusedParameters`) | clean |
| Lint (`ruff`) | clean |
| Production build (`vite build`) | succeeds |
| Migrations from an empty database | upgrade → `alembic check` → downgrade → upgrade → `alembic check`: clean |
| Clean checkout (fresh clone, new venv, `pip install`, `npm ci`) | migrate, seed, tests and build succeed |
| Browser crawl of every page and tab, per role | 0 console errors, 0 page errors, 0 failed API calls |
| Defects found | 11: 7 in Phase 13 (3 security or integrity, 4 quality) and 4 in Phase 14 (1 integrity, 3 quality); all fixed, with regression tests where testable |
| Demo script ([demo-script.md](demo-script.md)) | Run end to end in a browser against fresh seed data: all 14 steps pass with no server errors |

## End-to-end journeys (`backend/tests/test_journeys.py`)

Each journey runs through the real API as the role that would do each step. It then checks the audit trail.

| Journey | What it covers | Result |
| :--- | :--- | :--- |
| A. Joiner | A joiner workflow with extra privileged access. The new starter cannot approve their own request. The manager approves, then a separate IAM approver. The workflow completes and the audit trail links to the request. | Pass |
| B. Ticket | An employee raises an access ticket. The analyst runs AI analysis and gets SOP references. The knowledge assistant answers with citations. The analyst gives feedback and resolves the ticket (resolution notes are required). Events and audit entries are recorded. | Pass |
| C. Mover | Mover preview, then the mover workflow. Old and new access are compared. The new department head and the admin approve the privileged request, and the analyst provisions it. | Pass |
| D. Certification | Privileged-access campaign. Reviewers retain or revoke. The campaign reaches 100%, the revocation removes the membership, and it is audited. | Pass |
| E. SoD | A privileged grant through an approved request. The admin creates a rule and the scan detects the conflict. A second, conflicting request is `policy_blocked`. The conflict is investigated, a revoke request is fulfilled and the conflict resolves. | Pass |

The test file also has a regression test: a workflow grant that would create an SoD conflict ends in `policy_blocked`.

## Security checks (`backend/tests/test_security.py`)

The operations are enumerated from the OpenAPI schema: 99 paths, 110 operations. New endpoints are therefore covered automatically.

| Check | Method | Result |
| :--- | :--- | :--- |
| Unauthenticated access | Every operation except login and health is called with no token. | All `401` |
| Forged and invalid tokens | Garbage tokens, `alg: none`, and tokens signed with a different key. | All `401` |
| Privilege escalation | Staff-only and admin-only operations are called as an employee and a manager. Admin-only operations are called as an analyst. | All refused (`403`/`404`) |
| Self-elevation | Profile update tries to set role, status, `is_active` or employee number. | `422`, nothing changed |
| Employee access to other records | An employee requests other identities, requests, tickets, workflows and reviews. List endpoints are checked for scope. | Refused, or only own records listed |
| Manager scope | A manager requests identities and requests outside their reporting line. | Refused |
| Self-approval | The requester tries to approve their own access request. | Refused |
| Requests for others | An employee raises an access request on behalf of another identity. | Refused |
| Disabled application user | Login and an existing token after deactivation. | Both refused |
| Leaver, inactive and directory-disabled identity | Login and an existing token after the identity is terminated, set inactive, or has its directory account disabled. `on_leave` is still allowed. | Refused (was a defect, see below) |
| Permission refusals audited | A `403` produces an `access_denied` audit entry. | Pass |
| Robustness | Every operation, for every role, with ids `1`, `999999` and an injection string, and with junk bodies. | No `5xx` responses |
| Secret exposure | Every GET response for every role is scanned for the signing key, password hashes, `password_hash` fields and demo passwords. Error bodies are checked for stack traces and SQL. | None found |
| SQL injection | Classic payloads in search and filter parameters. | 0 rows returned, tables intact |
| Unsafe input | HTML or script text is stored as plain text (React escapes it on output). Overlong and out-of-range values are rejected. | `422` for invalid input, no markup rendered |
| Uploads | Knowledge-base upload type and size limits (existing tests from Phase 7). | Pass |
| Malformed AI output | Invalid provider output falls back (existing Phase 6, 7 and 11 tests). A stored result that no longer matches the schema does not break the ticket. | Pass (the latter was a defect) |
| Security headers | API responses carry nosniff, frame-deny, no-referrer, no-store and CSP. | Pass |

Manual probes were also run against the running server with scripts and a headless browser. They found the same results, plus two hardening gaps: no security headers were set, and the interactive API docs were exposed. Both are now fixed.

## Quality checks

- **Dead code:** removed the placeholder page, the unused `fetchHealth` client call and unnecessary exports. `noUnusedLocals` and `noUnusedParameters` are now enforced.
- **Console errors and warnings:** a crawl of every page and tab as each role (Administrator 48 views, Analyst 39, Manager 25, Employee 20) found none after the fixes. React Router v7 future-flag warnings were removed by opting in. A third-party `httpx`/Starlette deprecation warning is filtered in `pytest.ini`.
- **Real company data:** none. The repository and git history were scanned. Applications are fictional, the email domain is `identia.local`, and IP addresses are in documentation ranges.
- **Secrets in the repository:** none. Only `.env.example` is tracked, and `.env` and `*.db` are ignored. The demo passwords are public by design (see `security.md`).
- **Earlier phases:** their browser flows (Phases 8–12) were replayed against the hardened build and pass.

## Defects found and fixed

| # | Defect | Severity | Fix |
| :- | :--- | :--- | :--- |
| 1 | A login linked to a terminated or inactive identity (or a disabled directory account) could still sign in, and old tokens kept working. | High | Sign-in and every authenticated request check the identity's lifecycle status (ADR-043). |
| 2 | Workflow (JML) grants skipped the policy and SoD check, and did not audit fulfilment. | High | The grant step uses the same policy check. Blocked grants become `policy_blocked`. Both outcomes are audited (ADR-044). |
| 3 | The seeded AI ticket result did not match the current schema and crashed the ticket's AI results view (`500`). | Medium | The seed now uses the mock provider's validated output. Unreadable stored results are skipped and logged. |
| 4 | No HTTP security headers were set, and API docs were exposed in every environment. | Low | Header middleware added. Docs are served in development only (ADR-045). |
| 5 | The Administration menu item led to a placeholder page. | Low | Read-only list of application users (admin only). |
| 6 | Unknown URLs showed a blank page. | Low | Not-found page added. |
| 7 | Missing favicon (a `404` on every page load) and React Router future-flag warnings. | Low | Favicon added, and the router opts in to the v7 flags. |
| 8 | Timestamps were shown 5½ hours off (or by the viewer's UTC offset) outside the audit log. The API returned naive UTC values, which browsers read as local time. Found while taking Phase 14 screenshots. | Medium | `UTCDateTime` column type: stored in UTC, always returned with an offset (ADR-046). Regression test: `test_api_timestamps_are_explicit_utc`. |
| 9 | A directory account's membership history left out grants and removals made by access requests, workflows and certifications, so it said "no changes" after a mover. | Medium | History now includes `access_provisioned` and `access_revoked`, labelled with their source. Backend and frontend regression tests added. |
| 10 | AI ticket analysis could list the same SOP twice (two sections of one document). | Low | SOP lookup keeps the best-matching section of each document. Regression test added. |
| 11 | A blocked grant read "No segregation-of-duties conflict: …", which sounds like a pass. | Low | Message now reads "Policy check failed: No segregation-of-duties conflict (…)". Unit test added. |

## Remaining risks and limitations

These are known and accepted for a local demo. They would need work before any real use.

- **Rate limiting** (login throttle, AI limits) is held in process memory. It resets on restart and is not shared between workers.
- **Tokens** are HS256 JWTs with a 30-minute life, kept in `sessionStorage`. An XSS flaw could read them. There are no refresh tokens, MFA or server-wide revocation, apart from logout of that token and deactivating the user.
- **Audit immutability** is enforced by SQLite triggers and an ORM guard. A future batch migration that recreates `audit_logs` would drop the triggers. Other databases would need their own enforcement.
- **CSP** is applied to API responses only. The frontend's hosting would need its own headers.
- **The directory, connectors and AI are simulations.** The mock AI provider is deterministic, and the Gemini path was not exercised in these tests.
- **Data is synthetic**, and the seeded demo accounts and passwords are published in the repository on purpose. They must never be used outside local development.
- **No dependency vulnerability scan** (for example `pip-audit` or `npm audit` in CI) and **no load or concurrency testing** were done.
- **SoD rules and risk thresholds** are demonstrative and not a compliance determination.
- **Review scope:** this is a self-review using automated tests and scripted probes. Issues the tests did not anticipate may remain.

## How to reproduce

```powershell
cd backend
python -m pytest -q          # full suite (about 9–11 minutes)
python -m ruff check .
cd ../frontend
npx vitest run; npx tsc --noEmit -p .; npm run build
```

## Transformation Phase 6 re-run

Run after the responsive, seed and workflow-link changes. These figures replace the earlier counts above for the current code.

| Check | Result |
| :--- | :--- |
| Backend `pytest` (full suite) | 470 passed in 12m38s |
| Backend `ruff` | clean |
| Frontend `vitest` | 77 passed (12 files) |
| Frontend `tsc`, `npm run build` | clean, build OK |
| axe-core, all roles, light and dark, plus dialogs | 0 findings |
| Overflow check at 390 and 768 px, all roles and pages | none found |
| Scripted browser lifecycle (joiner, request, approvals, workflow, certification, revocation) | passed, no browser errors |

The browser and axe scripts are not part of the repository.
