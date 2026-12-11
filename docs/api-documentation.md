# IDENTIA AI — API reference

Base path `/api/v1`: 103 paths and 114 operations, every one listed below. Interactive docs (`/docs`, `/redoc`, `/openapi.json`) are served only when `ENVIRONMENT=development`, for example at `http://127.0.0.1:8000/docs`.

## Overview

| Area | Operations | Who |
| :--- | :-: | :--- |
| Health, authentication | 5 | public (login, health); any signed-in user |
| Identity management | 12 | scoped: own record, direct reports, or all for IAM staff |
| Directory (simulated AD) | 18 | IAM Analyst, System Administrator |
| IAM tickets and AI analysis | 12 | scoped; analysis and status changes for IAM staff |
| Knowledge assistant | 7 | all users can ask; uploads and deletes are admin-only |
| JML workflows | 11 | IAM staff; connector outages are admin-only |
| Access requests | 6 | everyone can request; approval and provisioning follow role rules |
| Roles and effective access | 7 | scoped reads; role changes and the applications catalogue for IAM staff |
| Access governance (certification, SoD) | 18 | reviewers decide their own items; IAM staff manage |
| Security analytics | 7 | IAM Analyst, System Administrator |
| Reports | 3 | Manager (team reports), IAM staff (all) |
| Administration, audit log, dashboard | 8 | System Administrator; dashboard for IAM staff |

Authentication uses `Authorization: Bearer <token>` from `POST /auth/login`. Every API response carries security headers and `Cache-Control: no-store`.

## Endpoints

 Errors: `{"error": "...", "message": "..."}`. Lists return `{items, total, limit, offset}` (`limit` 1–100).

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /health` | public | service + DB status |
| `POST /auth/login` | public | `{email, password}` → `{access_token, token_type, expires_at, user}`; `401` generic, `429` throttled |
| `POST /auth/logout` | any authenticated | revokes the token; `204` |
| `GET /auth/me` | any authenticated | current user |
| `POST /auth/change-password` | any authenticated | `{current_password, new_password}` → new token for this session; other sessions end. `400` wrong current password (audited), `422` weak password (12–128 characters, no leading/trailing spaces, not containing the email name, different from current), `429` after 5 attempts a minute |
| `GET /dashboard/summary` | Analyst, Admin | live metrics + chart buckets; `recent_activity` only for Admin (else `null`) |
| `GET /departments` | any authenticated | for filters and forms |
| `GET /employees?search=&department_id=&status=&manager_id=&sort=&order=&limit=&offset=` | any authenticated | scoped: own / direct reports / all; search covers name, email, employee #, AD username |
| `GET /employees/{id}/access` | scoped | group memberships with application and risk |
| `GET /employees/{id}/requests` | scoped | access requests for the identity |
| `GET /employees/{id}/tickets` | scoped | tickets for the identity |
| `GET /employees/{id}/history` | Analyst, Admin | audit entries targeting the identity |
| `POST /employees/{id}/deactivate` / `activate` | Analyst, Admin | `{reason}` required; record and history are kept; `409` if already in that state |
| `GET /employees/me` | users linked to an employee | own profile (with department/manager names) |
| `GET /employees/{id}` | scoped | `404` if out of scope |
| `POST /employees` | Analyst, Admin | validated; `409` on duplicate number/email/AD username; audited |
| `PATCH /employees/{id}` | Analyst, Admin | name, title, department, manager only (unknown fields → `422`); rejects reporting loops; audited with before/after |
| `POST /access-requests/{id}/decision` | Manager, Analyst, Admin | `{decision: approved\|rejected, comments?}`; see ADR-009; does not provision |
| `GET /audit-logs` | Admin | see "Audit log (Phase 12)" |
| `GET /admin/users` | Admin | application accounts (no hashes) |
| `PATCH /admin/users/{id}` | Admin | `{is_active?, role?, reason}`; audited with before/after. `409` for your own account or when it would leave no active System Administrator; `422` for an unknown role, Manager/Employee on an account without an identity, or no change |
| `POST /admin/users/{id}/reset-password` | Admin | `{reason}` → `{temporary_password}`, shown once; the account's sessions end; audited without the password. `409` for your own account |

## Directory simulator (Phase 5) — Analyst, Admin only

All actions change local synthetic records; nothing contacts a real directory. Every write takes `{reason}` (3–500 chars) and is audited against the employee.

| Method & path | Notes |
| :--- | :--- |
| `GET /directory/users?search=&ou_id=&department_id=&enabled=&locked=&group_id=&privileged=&inactive_days=` | paged |
| `POST /directory/search` `{query}` | allowlisted natural-language intents → filters; `422` with examples if unsupported |
| `GET /directory/search/examples` | supported questions |
| `GET /directory/inactive?days=90` | enabled accounts with no logon in N days (or never), with `days_since_logon` |
| `POST /directory/users` | create identity + account in an OU; must change password at first logon |
| `GET /directory/users/{id}` / `PATCH` | detail incl. OU DN; patch `job_title`, `ou_id` |
| `POST /directory/users/{id}/enable` `{reason, override?}` | `409` if identity not active/on leave; `override=true` only for System Administrator |
| `POST /directory/users/{id}/disable` | does not change lock state |
| `POST /directory/users/{id}/lock` / `unlock` | does not change enabled state |
| `POST /directory/users/{id}/reset-password` | simulated; returns no password; `409` if disabled |
| `POST /directory/users/{id}/groups` `{group_id, reason, access_request_id?}` | `409` if identity inactive, account disabled, already a member, or privileged group without an approved matching request (request becomes `fulfilled`) |
| `POST /directory/users/{id}/groups/{group_id}/remove` | membership kept as `removed` |
| `GET /directory/users/{id}/group-history` | added/removed events |
| `GET /directory/ous` | flat list with `parent_id` and user counts |
| `GET /directory/groups?search=&privileged=` / `GET /directory/groups/{id}/members` | |

## IAM tickets (Phase 6)

Scope: Analyst/Admin see all tickets; others see tickets for themselves, tickets they reported and (managers) their direct reports'. Out-of-scope tickets return `404`. All writes are audited and recorded in the ticket history.

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /tickets/meta` | any authenticated | categories, priorities, statuses, escalation teams, assignable staff (staff only), active AI provider |
| `GET /tickets?search=&status=&category=&priority=&open_only=&assigned_to_me=` | scoped | paged |
| `POST /tickets` | any authenticated | `{short_description, description, category?, priority?, employee_id?}`; non-staff only for themselves or direct reports |
| `GET /tickets/{id}` | scoped | detail with `allowed_transitions`, comments, events (work notes hidden from non-staff) |
| `PATCH /tickets/{id}` | Analyst, Admin | `short_description`, `category`, `priority` |
| `POST /tickets/{id}/status` | Analyst, Admin | `{status, note?, resolution_notes?, closure_notes?}`; `409` for a disallowed transition; resolving needs notes (≥10 chars) |
| `POST /tickets/{id}/assign` | Analyst, Admin | `{user_id}` (active staff) or `null` |
| `POST /tickets/{id}/escalate` | Analyst, Admin | `{team, reason}` |
| `POST /tickets/{id}/comments` | scoped | `{body, internal?}`; `internal` is staff-only; `409` on closed tickets |
| `POST /tickets/{id}/analyze` | Analyst, Admin | runs the AI provider; returns a validated suggestion; rate limited (`429`); `502` only if the provider fails and fallback is disabled |
| `GET /tickets/{id}/ai-results` | Analyst, Admin | newest first, with feedback |
| `POST /tickets/{id}/ai-results/{rid}/feedback` | Analyst, Admin | `{decision: accepted\|edited\|rejected, notes?, edited_*?, apply_to_ticket?}`; once per result (`409`); `apply_to_ticket` copies category/priority only |

Ticket statuses: `open → in_progress | pending_info | resolved`, `in_progress ↔ pending_info`, `escalated → in_progress | resolved`, `resolved → closed | in_progress` (reopen), `closed` is final. Escalation sets `escalated` from any non-final status.

## Knowledge assistant (Phase 7)

Documents have an audience: `all` (every signed-in user) or `staff` (Analyst, Admin). Everything below is filtered by audience; hidden documents return `404`.

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /knowledge/meta` | any authenticated | example questions, categories, `can_manage`, `can_read_internal`, provider, upload limits |
| `GET /knowledge/documents?search=&category=` | any authenticated | list with chunk count |
| `GET /knowledge/documents/{id}` | any authenticated | document with chunks (page/section) |
| `POST /knowledge/documents` (multipart) | Admin | `file` (.pdf/.docx, ≤ `KNOWLEDGE_MAX_UPLOAD_MB`), `title`, `category`, `audience`, `description?`; `422` invalid file, `409` duplicate file or title |
| `DELETE /knowledge/documents/{id}` | Admin | removes document, chunks and stored file; `204` |
| `POST /knowledge/search` `{question}` | any authenticated | BM25 retrieval only (no AI) |
| `POST /knowledge/ask` `{question}` | any authenticated | `{answer, insufficient_evidence, provider, model_name, fallback_reason, label, sources[{n, chunk_id, document_id, title, page_number, section, excerpt, score, cited}]}`; rate limited (`429`) |

## JML workflows (Phase 8) — Analyst, Admin

| Method & path | Notes |
| :--- | :--- |
| `GET /workflows?workflow_type=&status=&employee_id=` | paged summaries with step progress |
| `GET /workflows/{id}` | steps (status, attempts, error, linked access request, result, `can_retry`), params, report |
| `POST /workflows/joiner` | identity attributes + `start_date`, `reason`, `additional_group_ids[]`; optional `Idempotency-Key` header |
| `POST /workflows/mover/preview` | access difference `{retain, remove, request, review, target_roles}`; changes nothing |
| `POST /workflows/mover` | `{employee_id, department_id, job_title?, manager_id?, reason}`; `409` if an open workflow exists |
| `POST /workflows/leaver` | `{employee_id, termination_date, reason}`; cannot target yourself |
| `POST /workflows/{id}/steps/{step_id}/retry` | failed steps only (`409` otherwise or after 3 attempts) |
| `POST /workflows/{id}/resume` | re-check approval checkpoints |
| `POST /workflows/{id}/cancel` `{reason}` | withdraws pending access requests; completed steps are not undone |
| `GET /workflows/connectors` | simulated connector status per application |
| `POST /workflows/connectors/{application_id}` `{status}` | **Admin only** simulator control |

Workflow statuses: `in_progress`, `awaiting_approval`, `failed`, `completed`, `cancelled`. Step statuses: `pending`, `awaiting_approval`, `completed`, `failed`, `rejected`, `skipped`, `cancelled`.

## Access requests (Phase 9)

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /access-requests?scope=mine\|approvals\|all&status=&request_type=` | any signed-in user | `mine`: raised by or for me; `approvals`: pending requests I may decide now; `all`: everything in my scope (IAM staff: all) |
| `POST /access-requests` | any | `{employee_id?, group_id, request_type: grant\|revoke, justification}`; for yourself, a direct report (managers) or anyone (IAM staff). `409` for duplicates, already-held access or revoking access not held |
| `GET /access-requests/{id}` | in scope | detail with approvals per stage, policy checks, linked workflow and `can_decide` / `can_cancel` / `can_provision` |
| `POST /access-requests/{id}/decision` | approvers | `{decision, comments}`; decides the current stage; comment required to reject. Does not provision |
| `POST /access-requests/{id}/cancel` `{reason}` | requester, subject, IAM staff | pending requests only |
| `POST /access-requests/{id}/provision` | IAM staff | runs policy checks, then grants/revokes; result `fulfilled`, `provisioning_failed` (retry allowed) or `policy_blocked` |

Request statuses: `pending` (stage `manager` or `iam`), `approved`, `rejected`, `cancelled`, `fulfilled`, `provisioning_failed`, `policy_blocked`.

## Roles & effective access (Phase 9)

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /rbac/roles` | any | roles with their groups and departments |
| `GET /rbac/groups` | any | requestable access groups |
| `GET /rbac/applications` | Analyst, Admin | applications with connector status, their access groups, the entitlements each group grants and current holder counts |
| `GET /rbac/employees/{id}/effective-access` | identity in scope | department/assigned roles, actual access with basis, missing, excess, SoD conflicts |
| `POST /rbac/employees/{id}/roles` `{role_id, reason}` | Analyst, Admin | assign a role (audited) |
| `DELETE /rbac/employees/{id}/roles/{role_id}?reason=` | Analyst, Admin | remove a role (audited) |
| `GET /rbac/excessive-access?high_risk_only=` | Analyst, Admin | organisation-wide unexplained access |

## Access certification (Phase 10)

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /certifications` | any | staff: all campaigns; others: campaigns where they review items (counts are their own) |
| `POST /certifications` | Analyst, Admin | `{name, description?, start_date?, due_date, scope_type: all\|department\|application\|privileged, scope_id?, reviewer_strategy: manager\|fixed, fallback_reviewer_user_id}` |
| `GET /certifications/my-items` | any | open items assigned to me (pending or investigating) |
| `GET /certifications/reviewers` | Analyst, Admin | users eligible to review (managers and IAM staff) |
| `GET /certifications/{id}` | staff or reviewer | summary: counts per decision, `percent_complete`, overdue, revocation progress, reviewer progress (staff) |
| `GET /certifications/{id}/items?decision=open\|pending\|investigate\|retain\|revoke&mine=` | staff or reviewer | reviewers only see their own items; each item has basis, SoD rules it contributes to, removal request status, `can_decide` |
| `POST /certifications/{id}/items/{item_id}/decision` | assigned reviewer only | `{decision: retain\|revoke\|investigate, comments}`; comment required for revoke/investigate; retain/revoke are final |
| `POST /certifications/{id}/items/{item_id}/reassign` | Analyst, Admin | `{reviewer_user_id, reason}`; never to the subject |
| `POST /certifications/{id}/remediate` | Analyst, Admin | provisions the removal requests raised by revoke decisions; returns outcome counts |
| `POST /certifications/{id}/cancel` `{reason}` | Analyst, Admin | active campaigns only |
| `GET /certifications/{id}/export` | Analyst, Admin | CSV with a summary line; free text is formula-neutralised |

## Segregation of duties (Phase 10)

| Method & path | Who | Notes |
| :--- | :--- | :--- |
| `GET /sod/rules` | Analyst, Admin | rules with entitlement names and open conflict counts |
| `GET /sod/entitlements` | Analyst, Admin | entitlements and the groups that grant them |
| `POST /sod/rules` | Admin | `{name, entitlement_a_id, entitlement_b_id, severity, description?, remediation?}`; distinct entitlements; one rule per pair (either order) |
| `PATCH /sod/rules/{id}` | Admin | `{severity?, description?, remediation?, is_active?}` |
| `POST /sod/scan` | Analyst, Admin | synchronise stored conflicts with current access |
| `GET /sod/conflicts?status=unresolved\|open\|investigating\|risk_accepted\|resolved&rule_id=&employee_id=&severity=` | Analyst, Admin | synchronises first; returns a disclaimer and conflicts with rule, severity, identity, granting groups, explanation and remediation |
| `POST /sod/conflicts/{id}/status` | Analyst, Admin | `{status: open\|investigating\|risk_accepted, note}`; `risk_accepted` is Admin only |

## Security analytics (Phase 11) — Analyst, Admin

All endpoints need `security:analytics`. Listing endpoints evaluate the rules first, so results always reflect current data.

| Method & path | Notes |
| :--- | :--- |
| `GET /analytics/rules` | rule catalogue (id, category, severity, points, description, recommendation), thresholds, scoring method, disclaimer |
| `GET /analytics/overview` | flagged/total identities, counts by level, category, rule and status, top identities |
| `GET /analytics/identities?level=&category=` | identities with a score > 0, highest first |
| `GET /analytics/identities/{employee_id}` | score, level, raw points, breakdown by rule, findings with evidence |
| `POST /analytics/identities/{employee_id}/summary` | AI explanation `{summary, cited_rules, provider, fallback_reason, score, level}`; `score` is the rules' score; rate limited (429) |
| `GET /analytics/findings?status=unresolved\|open\|investigating\|dismissed\|resolved\|all&rule_id=&severity=` | findings with evidence and recommended investigation |
| `POST /analytics/findings/{id}/status` | `{status: open\|investigating\|dismissed, note}` (note ≥ 3 chars); 409 if resolved; 403 on your own finding |

## Audit log (Phase 12) — Admin

Entries are append-only: there are no update or delete endpoints (`PUT`/`PATCH`/`DELETE` → `405`).

| Method & path | Notes |
| :--- | :--- |
| `GET /audit-logs?q=&action=&actor_user_id=&target_type=&target_id=&employee_id=&result=success\|failure\|denied&related_type=access_request\|ticket\|workflow&related_id=&date_from=&date_to=&limit=&offset=` | newest first; `action` is exact, or a prefix ending in `*` (e.g. `ticket_*`); `q` searches action, target id and details (wildcards are literal); dates are inclusive (`422` if `date_from` > `date_to`) |
| `GET /audit-logs/facets` | distinct actions, target types, results, related types and actors for filter lists |
| `GET /audit-logs/{id}` | entry with actor, previous/new state, details, and up to 20 other entries for the same target and the same related record |
| `GET /audit-logs/export?<same filters>` | CSV (max 10,000 rows, else `422`); audited as `audit_exported` |

Each entry: `id, created_at, actor_user_id, actor_name, actor_email, actor_role, action, result, target_type, target_id, employee_id, employee_name, employee_number, related_type, related_id, before, after, details`.

## Reports (Phase 12)

Managers (`report:view`) see team reports limited to their direct reports; Analysts and Admins (`report:view_all`) see all reports organisation-wide. Employees get `403`; a report a role may not run returns `404`.

| Method & path | Notes |
| :--- | :--- |
| `GET /reports` | reports available to the caller: id, title, description, columns, supported filters, status options, scope |
| `GET /reports/{id}?department_id=&status=&date_from=&date_to=&limit=&offset=` | `{columns, rows, total, generated_at, scope}`; `limit` ≤ 500 |
| `GET /reports/{id}/export?<same filters>` | CSV with the same columns and rows as the view (no paging); audited as `report_exported` |

Report ids: `identity_inventory`*, `application_access`, `group_membership`*, `pending_access_requests`*, `provisioning_failures`, `ticket_status`, `access_review_completion`, `sod_conflicts`, `risk_events`, `jml_workflows` (* also available to managers, team-scoped).

