# IDENTIA AI — Roadmap

**None of this is implemented.** These items would close the limitations in [test-report.md](test-report.md#remaining-risks-and-limitations) or extend the simulation. They are listed in rough priority order.

## Hardening before any shared deployment

1. **PostgreSQL support:** move to a PostgreSQL-backed configuration, and turn the audit immutability rules into database permissions or triggers there.
2. **Shared rate limiting:** store the login throttle and AI limits in Redis (or the database) so they work across several workers.
3. **Session security:** short-lived access tokens with refresh tokens, an HttpOnly cookie instead of `sessionStorage`, and asymmetric signing (RS256/EdDSA). (Ending sessions on a password change is done: ADR-052.)
4. **MFA and password lifecycle:** TOTP enrolment for application users, and a forced change of a reset password at next sign-in. (Password change and administrator reset are done: transformation Phase 5.)
5. **Supply chain:** run `pip-audit` and `npm audit` in CI, pin dependencies with a lock file, and use Dependabot or Renovate.
6. **Frontend hosting headers:** a CSP, HSTS and frame protection for the static app, in addition to the API headers already in place.
7. **Continuous integration:** run tests, linting, type checks, migration checks and the browser journey on every push.

## IAM features

- **Access request catalogue:** request bundles (roles) as well as single groups, with time-limited access that expires automatically.
- **Delegation:** approvals delegated while a manager is on leave, with the delegation audited.
- **Scheduled campaigns:** recurring certifications, with reminders and escalation when reviews are overdue.
- **Preventive SoD:** warn the requester at submission time, as well as blocking at provisioning.
- **Service accounts:** owners, purpose and review for non-human identities.
- **Real connector interface:** a documented connector contract, so that a lab directory (for example a Samba AD test domain) could replace the simulator. This would remain a lab setup, never a production integration.

## AI features

- **Semantic retrieval:** optional embeddings alongside BM25 for the knowledge assistant, keeping the citation checks.
- **Evaluation set:** a fixed set of ticket and SOP questions with expected outputs, to measure each provider's accuracy and refusal behaviour.
- **Other providers:** another provider behind the same interface, with the same schema validation and fallback.

## Analytics and reporting

- **Paged identity history:** page or limit `GET /employees/{id}/history`, the one unpaged list that grows without bound (ADR-055).
- **Trends over time:** a history of risk scores and findings.
- **Scheduled reports:** reports produced on a schedule and stored, with download history in the audit trail.
