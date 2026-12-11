# IDENTIA AI — Module Walkthrough

For each module, this explains what it does, who may use it, which rules it enforces and where its code and tests are. Paths are relative to the repository root. In the **Who** lines, "IAM staff" means IAM Analysts and System Administrators.

## Authentication and roles

- **What:** e-mail and password sign-in that returns a 30-minute JWT; logout revokes the token.
- **Who:** everyone. The role (System Administrator, IAM Analyst, Manager or Employee) decides what else is allowed.
- **Rules:**
  - Passwords are hashed with Argon2id.
  - Failed sign-ins get one generic error and are throttled.
  - Deactivated users are refused, as are users whose identity has left or is disabled, including on tokens already issued.
  - Every refused permission is audited.
- **Code:** `backend/app/api/auth.py`, `app/services/auth_service.py`, `app/core/security.py`, `app/core/permissions.py`, `app/api/deps.py`; frontend `src/auth/`, `src/pages/LoginPage.tsx`.
- **Tests:** `tests/test_auth.py`, `tests/test_security.py`, `src/test/app.test.tsx`.

## Dashboard

- **What:** live counts (identities, pending requests, open tickets, failed workflows, high-risk identities) and charts. All figures are queried from the database.
- **Who:** IAM staff. Recent activity is shown to Administrators only.
- **Code:** `app/services/dashboard_service.py`, `src/pages/DashboardPage.tsx`, `src/components/BarChart.tsx`.

## Identity management

- **What:** search and filter identities; create and edit them; deactivate and reactivate them with a reason. Each identity has tabs for groups, effective access, requests, tickets and history.
- **Who:** everyone sees their own record; managers also see their direct reports; IAM staff see everyone and can make changes.
- **Rules:**
  - Duplicate employee numbers, e-mails and usernames are refused (`409`).
  - A change that would create a reporting loop is refused.
  - Only a fixed list of fields can be edited.
- **Code:** `app/api/employees.py`, `app/services/employee_service.py`, `src/pages/identities/`.
- **Tests:** `tests/test_identity_management.py`.

## Directory management (simulated Active Directory)

- **What:** an OU tree with distinguished names. Accounts can be enabled, disabled, locked, unlocked and given a simulated password reset. Group memberships can be added or removed. Inactive accounts are listed, and the directory can be searched with natural-language questions from a fixed list.
- **Who:** IAM staff.
- **Rules:**
  - Every write needs a reason and is audited.
  - Inactive identities cannot be re-enabled without an administrator override.
  - Privileged groups need an approved, matching access request.
  - Removed memberships are kept as history.
  - The membership history also shows grants and removals made by requests, workflows and reviews.
- **Code:** `app/api/directory.py`, `app/services/directory_service.py`, `app/services/nl_directory_search.py`, `src/pages/directory/`.
- **Tests:** `tests/test_directory.py`, `src/test/directory.test.tsx`.

## IAM tickets and AI analysis

- **What:** raise, assign, escalate, comment on and resolve tickets. Internal work notes are hidden from requesters.
- **AI analysis:** suggests a category, priority, escalation team, missing information, troubleshooting steps, related SOPs and a resolution note. The analyst accepts, edits or rejects the suggestion.
- **Who:**
  - Anyone can raise a ticket for themselves; managers can also raise one for a direct report.
  - Staff manage tickets and run the AI analysis.
- **Rules:**
  - Status changes follow an allowed-transition table, and resolving needs notes.
  - AI results are stored without later changes, labelled as recommendations, and validated against a schema.
  - SOP references must come from the knowledge-base search.
  - AI calls are rate limited.
- **Code:** `app/api/tickets.py`, `app/services/ticket_service.py`, `app/services/ticket_ai_service.py`, `app/services/sop_lookup.py`, `app/ai/`, `src/pages/tickets/`.
- **Tests:** `tests/test_tickets.py`, `src/test/tickets.test.tsx`.

## Knowledge assistant

- **What:** fictional SOPs (PDF/DOCX) are split into sections and chunks with page and section details, then searched with BM25 keyword search.
- **Answers:** built only from the retrieved passages, with numbered citations. When no passage is relevant, the assistant says there is not enough evidence.
- **Who:** everyone can ask; only Administrators can upload or delete documents. Documents meant only for staff are filtered out before searching.
- **Rules:**
  - Uploads are limited by file type, size and page count.
  - Duplicates are refused.
  - Stored files get generated names.
  - Answers that cite sources which were not retrieved are rejected.
- **Code:** `app/api/knowledge.py`, `app/services/knowledge_service.py`, `app/knowledge/`, `src/pages/knowledge/`. Sample SOPs are in `docs/sample-sops/`.
- **Tests:** `tests/test_knowledge.py`, `src/test/knowledge.test.tsx`.

## JML workflows

- **Joiner:** creates the identity and account, grants access for the person's roles, and raises requests for any extra access.
- **Mover:** shows a preview of what is kept, removed and requested, then makes those changes.
- **Leaver:** disables the account and removes all access.
- **Who:** IAM staff. Only Administrators can switch the simulated connectors.
- **Rules:**
  - Each step is recorded with its attempts and errors, and failed steps can be retried (up to 3 attempts).
  - Steps that need approval wait for it, and grants run the same policy and SoD checks as manual provisioning.
  - Repeated requests are safe (idempotency key), and only one workflow can be open per identity.
- **Code:** `app/api/workflows.py`, `app/services/workflow_service.py`, `app/services/provisioning.py`, `app/services/role_mapping.py`, `src/pages/workflows/`.
- **Tests:** `tests/test_workflows.py`, `src/test/workflows.test.tsx`.

## Access requests and RBAC

- **What:** request access to a group, or its removal. Standard access needs one approval; privileged access needs the line manager and then a separate IAM approver. Provisioning is a separate step after approval.
- **Roles:** business roles, either for a whole department or given to one person, define the expected access. *Effective access* compares that with what the identity actually holds (missing, excess and SoD conflicts).
- **Who:** anyone can request access for themselves; managers can also request for their direct reports. Approval follows the rules above. IAM staff provision access and manage roles.
- **Rules:**
  - No one may approve a request they raised or that is about themselves.
  - One person cannot approve both stages.
  - Decisions are final.
  - Provisioning re-checks policy and SoD, and a failed check becomes `policy_blocked`.
- **Code:** `app/api/access_requests.py`, `app/api/rbac.py`, `app/services/access_request_service.py`, `app/services/approval_service.py`, `app/services/rbac_service.py`, `src/pages/requests/`, `src/pages/identities/EffectiveAccessTab.tsx`.
- **Tests:** `tests/test_access_requests.py`, `tests/test_approvals.py`, `tests/test_rbac*.py`, `src/test/requests.test.tsx`.

## Access governance (certification and SoD)

- **Certification:** campaigns scoped to all access, privileged access, one application or one department. Each item is assigned to the identity's manager or to a fallback reviewer. Reviewers choose retain, revoke or investigate, and a revoke or investigate needs a comment. Revoked access is removed through access requests. Campaigns show progress per reviewer and can be exported to CSV.
- **SoD:** each rule names two entitlements that one person should not hold together. Conflicts are found from the entitlements people actually hold through their groups, and each conflict lists the groups that grant them. Analysts set a conflict to investigating, and only an Administrator can accept the risk.
- **Who:** reviewers decide only their own items; IAM staff manage campaigns and rules.
- **Code:** `app/api/governance.py`, `app/services/certification_service.py`, `app/services/sod_service.py`, `src/pages/governance/`.
- **Tests:** `tests/test_governance.py`, `src/test/governance.test.tsx`.

## Security analytics

- **What:** 11 deterministic rules, each with documented thresholds and points, produce findings with evidence pointing to real records. An identity's score is the sum of its findings' points, capped at 100. Findings can be triaged as investigating or dismissed, with a note. "Explain with AI" summarises the findings without changing the score.
- **Who:** IAM staff. Analysts cannot triage findings about themselves.
- **Code:** `app/api/analytics.py`, `app/services/risk_rules.py`, `app/services/risk_service.py`, `src/pages/analytics/`.
- **Tests:** `tests/test_analytics.py`, `src/test/analytics.test.tsx`.

## Audit and reports

- **What:**
  - An append-only audit trail, searchable by action, actor, target, identity, result, related record and date.
  - An entry view with the before and after state and related history.
  - CSV export of search results.
  - Ten operational reports with filters and CSV export.
- **Who:**
  - Only Administrators can use the audit log.
  - Reports are open to IAM staff (all reports) and Managers (team reports, limited to their direct reports).
- **Rules:**
  - Audit rows cannot be updated or deleted, which is enforced by the ORM and by SQLite triggers.
  - Exports are capped, protected against spreadsheet formula injection, and audited.
- **Code:** `app/services/audit_service.py`, `app/services/audit_query.py`, `app/services/report_service.py`, `app/services/export_util.py`, `app/api/admin.py`, `app/api/reports.py`, `src/pages/audit/`.
- **Tests:** `tests/test_audit_reports.py`, `src/test/audit.test.tsx`.

## Administration

- **What:** a read-only list of application accounts and their linked identities.
- **Who:** System Administrator.
- **Code:** `app/api/admin.py`, `src/pages/admin/AdministrationPage.tsx`.

## Cross-cutting

- **Synthetic seed:** `app/seed/seed_data.py` creates the organisation, demo accounts and planted scenarios. It can be repeated with `--reset --yes`.
- **End-to-end and security tests:** `tests/test_journeys.py` (five IAM journeys) and `tests/test_security.py` (every operation, every role).
