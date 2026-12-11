# IDENTIA AI — Implementation Summary

## Project description (for a CV or portfolio)

**IDENTIA AI: AI-assisted Identity & Access Management simulation** (React, TypeScript, FastAPI, SQLAlchemy, SQLite)

- Built a full-stack IAM simulation with four server-enforced roles. It covers joiner/mover/leaver workflows, a simulated Active Directory, access requests with two-stage privileged approval, access certification campaigns and segregation-of-duties (SoD) detection.
- Made policy and SoD checks run at provisioning on every grant path (manual requests and JML workflows). Self-approval is blocked, approvals cannot override an SoD rule, and certification revocations go through the same controlled removal process.
- Added AI ticket triage and a cited SOP assistant behind a provider interface, with a deterministic offline mock provider and an optional Gemini provider. All AI output is checked against a schema, and the AI cannot approve, grant or revoke access.
- Implemented 11 deterministic, evidence-backed risk rules (for example impossible travel, orphaned access and off-hours privileged grants), with analyst triage.
- Built an append-only audit trail, enforced in the ORM and by database triggers, with before/after state, plus ten reports with role-scoped CSV export.
- Wrote 452 backend and 51 frontend tests. They include five end-to-end IAM journeys and security tests that call all 110 API operations as every role. A self-review found 11 defects, all fixed (with regression tests where testable), including a leaver-login bypass and a workflow SoD bypass.

## What is implemented

| Area | Implemented | Evidence |
| :--- | :--- | :--- |
| Authentication | Argon2id passwords, 30-minute JWT, logout revocation, throttled generic failures, sign-in tied to identity lifecycle | `test_auth.py`, `test_security.py` |
| Authorisation | Role permission table; scoped reads; `404` for out-of-scope records; refusals audited | `test_security.py` (every operation, every role) |
| Identity management | Search, create, edit, deactivate/reactivate, history | `test_identity_management.py` |
| Simulated AD | OUs, account state, password reset, groups, natural-language search from an allow-list, inactive accounts | `test_directory.py` |
| Tickets + AI | Lifecycle, comments, escalation, AI suggestions with analyst accept/edit/reject | `test_tickets.py` |
| Knowledge assistant | PDF/DOCX upload, chunking, BM25 retrieval, cited answers, audience filtering | `test_knowledge.py` |
| JML workflows | Joiner/mover/leaver, retries, connector outages, idempotency | `test_workflows.py`, `test_journeys.py` |
| Access requests + RBAC | Two-stage privileged approval, policy and SoD at provisioning, business roles, effective access | `test_access_requests.py`, `test_approvals.py`, `test_rbac*.py` |
| Governance | Certification campaigns, remediation, SoD rules and conflict triage, CSV export | `test_governance.py` |
| Security analytics | 11 rules, evidence, capped scores, triage, AI explanation without score changes | `test_analytics.py` |
| Audit + reports | Append-only trail, search, export; ten reports with role scoping | `test_audit_reports.py` |
| Quality | Ruff, strict TypeScript, migrations checked from an empty database, clean-clone install verified | [test-report.md](test-report.md) |

## What is not implemented

There is no real directory or application integration, no production deployment, no MFA or refresh tokens, no semantic (embedding) search, no CI pipeline, no dependency vulnerability scanning and no load testing. The Gemini provider has not been run against the live service. See the [roadmap](roadmap.md).

## Known limitations

- The directory, connectors and telemetry are simulated, and all data is synthetic.
- Rate limits and the login throttle are kept in memory and work for a single process only.
- Tokens are stored in `sessionStorage` and signed with a symmetric key (HS256).
- Only SQLite is supported; the audit-immutability triggers are SQLite-specific.
- Knowledge retrieval is keyword-based (BM25).
- SoD rules and risk thresholds are illustrative.
- The security review was a self-review, not a professional assessment or certification.
