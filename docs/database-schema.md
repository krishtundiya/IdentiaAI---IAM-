# IDENTIA AI — Database Schema & Entity Relationships

IDENTIA AI uses **SQLite** for local development via **SQLAlchemy ORM**, keeping models portable enough for PostgreSQL later. All data is **synthetic**.

## 1. Entity relationship diagram

Generated from the SQLAlchemy models' foreign keys (33 tables). `audit_logs` deliberately has no foreign key to the affected identity or related record, so that the history outlives those rows.

```mermaid
erDiagram
    access_groups ||--o{ access_requests : "group_id"
    access_groups ||--o{ access_review_items : "group_id"
    access_groups ||--o{ employee_groups : "group_id"
    access_groups ||--o{ group_entitlements : "group_id"
    access_groups ||--o{ role_groups : "group_id"
    access_groups ||--o{ workflow_steps : "group_id"
    access_requests ||--o{ access_review_items : "access_request_id"
    access_requests ||--o{ approvals : "request_id"
    access_requests ||--o{ workflow_steps : "access_request_id"
    access_review_campaigns ||--o{ access_review_items : "campaign_id"
    applications ||--o{ access_groups : "application_id"
    departments ||--o{ department_roles : "department_id"
    departments ||--o{ employees : "department_id"
    employee_groups ||--o{ access_review_items : "employee_group_id"
    employees ||--o{ access_requests : "employee_id"
    employees ||--o{ access_review_items : "employee_id"
    employees ||--o| app_users : "employee_id (one login per identity)"
    employees ||--o{ employee_groups : "employee_id"
    employees ||--o{ employee_roles : "employee_id"
    employees ||--o{ employees : "manager_id"
    employees ||--o{ risk_events : "employee_id"
    employees ||--o{ risk_findings : "employee_id"
    employees ||--o{ sign_in_events : "employee_id"
    employees ||--o{ sod_conflicts : "employee_id"
    employees ||--o{ tickets : "employee_id"
    employees ||--o{ workflows : "employee_id"
    entitlements ||--o{ group_entitlements : "entitlement_id"
    entitlements ||--o{ sod_rules : "entitlement_a_id"
    entitlements ||--o{ sod_rules : "entitlement_b_id"
    knowledge_documents ||--o{ knowledge_chunks : "document_id"
    organizational_units ||--o{ employees : "ou_id"
    organizational_units ||--o{ organizational_units : "parent_id"
    roles ||--o{ department_roles : "role_id"
    roles ||--o{ employee_roles : "role_id"
    roles ||--o{ role_groups : "role_id"
    sod_rules ||--o{ sod_conflicts : "rule_id"
    ticket_ai_results ||--o{ ticket_ai_feedback : "ai_result_id"
    tickets ||--o{ ticket_ai_results : "ticket_id"
    tickets ||--o{ ticket_comments : "ticket_id"
    tickets ||--o{ ticket_events : "ticket_id"
    workflows ||--o{ workflow_steps : "workflow_id"
    app_users ||--o{ approvals : "approver_user_id"
    app_users ||--o{ access_review_items : "reviewer_user_id"
```

### Who-did-what links to `app_users`

Many tables record which application account acted. They are left out of the diagram for readability:

| Table | Columns referencing `app_users.id` |
| :--- | :--- |
| `access_requests` | `requested_by` |
| `access_review_campaigns` | `created_by_user_id`, `fallback_reviewer_user_id` |
| `access_review_items` | `decided_by_user_id`, `reviewer_user_id` |
| `approvals` | `approver_user_id` |
| `audit_logs` | `actor_user_id` |
| `employee_roles` | `assigned_by_user_id` |
| `knowledge_documents` | `uploaded_by_user_id` |
| `risk_findings` | `updated_by_user_id` |
| `sod_conflicts` | `updated_by_user_id` |
| `sod_rules` | `created_by_user_id` |
| `ticket_ai_feedback` | `analyst_user_id` |
| `ticket_ai_results` | `requested_by_user_id` |
| `ticket_comments` | `author_user_id` |
| `ticket_events` | `actor_user_id` |
| `tickets` | `assigned_to_user_id`, `reported_by_user_id` |
| `workflows` | `initiated_by` |

## 2. Core Tables

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `app_users` | People who can log into IDENTIA AI | `id`, `email`, `password_hash` (Argon2id), `role`, `is_active`, `employee_id` (nullable, unique FK to `employees`), `credentials_changed_at` (last password change or reset; see ADR-052) |
| `organizational_units` | Simulated directory OU tree | `id`, `name`, `distinguished_name` (unique), `parent_id` (self FK) |
| `revoked_tokens` | Logged-out JWT IDs (denylist until expiry) | `id`, `jti` (unique), `expires_at`, `revoked_at` |
| `departments` | Organisation departments | `id`, `name`, `description` |
| `employees` | Simulated workforce identities | `id`, `employee_number`, `name`, `email`, `department_id`, `manager_id`, `employment_status`, `ad_username`, `ad_account_enabled`, `ad_account_locked`, `ad_must_change_password`, `ad_password_last_set`, `ad_last_logon_at`, `ou_id` |
| `applications` | Simulated target applications | `id`, `name`, `application_type`, `description`, `is_active` |
| `access_groups` | Groups/roles within applications | `id`, `name`, `application_id`, `description`, `risk_level` |
| `entitlements` | Fine-grained permissions | `id`, `name`, `description`, `risk_level` |
| `employee_groups` | Employee-to-group assignments | `id`, `employee_id`, `group_id`, `assigned_at`, `status` (`active`/`removed`), `removed_at` |
| `group_entitlements` | Group-to-entitlement mappings | `id`, `group_id`, `entitlement_id` |
| `access_requests` | Requests to grant or remove access | `id`, `employee_id`, `requested_by`, `group_id`, `justification`, `request_type` (`grant`/`revoke`), `status`, `required_stages`, `current_stage` (`manager`/`iam`), `updated_at`, `provisioned_at`, `provisioning_error`, `policy_result_json` |
| `approvals` | Approval decisions, one per stage | `id`, `request_id`, `approver_user_id`, `decision`, `comments`, `stage`, `decided_at` |
| `tickets` | IAM service tickets | `id`, `ticket_number`, `employee_id`, `short_description`, `category`, `description`, `priority`, `status`, `reported_by_user_id`, `assigned_to_user_id`, `escalated_to_team`, `escalation_count`, `resolution_notes`, `closure_notes`, `updated_at`, `resolved_at`, `closed_at` |
| `roles` | Business roles (deterministic role mapping) | `id`, `name`, `description` |
| `role_groups` | Access groups in a role | `role_id`, `group_id` (unique pair) |
| `department_roles` | Birthright roles per department | `department_id`, `role_id` (unique pair) |
| `employee_roles` | Roles assigned directly to an identity | `employee_id`, `role_id` (unique pair), `assigned_by_user_id`, `reason`, `created_at` |
| `ticket_comments` | Comments and internal work notes | `id`, `ticket_id`, `author_user_id`, `body`, `is_internal`, `created_at` |
| `ticket_events` | Ticket history | `id`, `ticket_id`, `actor_user_id`, `event_type`, `from_value`, `to_value`, `note`, `created_at` |
| `ticket_ai_results` | AI analysis for a ticket (never edited after creation) | `id`, `ticket_id`, `provider`, `model_name`, `classification`, `confidence`, `result_json`, `needs_human_review`, `fallback_reason`, `requested_by_user_id` |
| `ticket_ai_feedback` | Analyst decision on one AI result | `id`, `ai_result_id` (unique), `analyst_user_id`, `decision`, `edited_fields_json`, `notes`, `applied_to_ticket` |
| `workflows` | JML / provisioning workflows | `id`, `employee_id`, `workflow_type`, `status`, `initiated_by`, `reason`, `params_json`, `report_json`, `idempotency_key` (unique), `updated_at`, `completed_at` |
| `workflow_steps` | Ordered workflow actions | `id`, `workflow_id`, `step_name`, `step_order`, `step_type`, `status`, `group_id`, `access_request_id`, `attempts`, `error_message`, `result_json`, `started_at`, `completed_at` |
| `access_review_campaigns` | Certification campaigns | `id`, `name`, `description`, `status` (`active`/`completed`/`cancelled`), `start_date`, `due_date`, `scope_type`, `scope_id`, `reviewer_strategy`, `fallback_reviewer_user_id`, `created_by_user_id`, `created_at`, `completed_at` |
| `access_review_items` | One membership to certify | `id`, `campaign_id`, `employee_group_id`, `employee_id`, `group_id`, `basis`, `reviewer_user_id`, `decision` (`pending`/`retain`/`revoke`/`investigate`), `comments`, `decided_by_user_id`, `decided_at`, `access_request_id` |
| `sod_rules` | Conflicting entitlement pairs (demonstrative) | `id`, `name`, `entitlement_a_id`, `entitlement_b_id`, `severity`, `description`, `remediation`, `is_active`, `created_by_user_id`, `created_at` |
| `sod_conflicts` | Detected conflicts and their triage | `id`, `rule_id`, `employee_id` (unique pair), `status` (`open`/`investigating`/`risk_accepted`/`resolved`), `status_note`, `detected_at`, `last_seen_at`, `resolved_at`, `updated_by_user_id`, `updated_at` |
| `risk_findings` | Rule findings and their triage (Phase 11) | `id`, `employee_id`, `rule_id` (unique pair), `category`, `severity`, `points`, `summary`, `evidence_json`, `status` (`open`/`investigating`/`dismissed`/`resolved`), `status_note`, `first_detected_at`, `last_seen_at`, `resolved_at`, `updated_by_user_id`, `updated_at` |
| `audit_logs` | Append-only trail of sensitive actions (UPDATE/DELETE rejected by triggers) | `id`, `actor_user_id`, `action`, `target_type`, `target_id`, `details_json`, `created_at`, `result` (`success`/`failure`/`denied`), `before_json`, `after_json`, `related_type` + `related_id` (access request / ticket / workflow), `employee_id` (affected identity, no FK) |
| `knowledge_documents` | Fictional IAM SOP documents (seeded or uploaded) | `id`, `title`, `category`, `description`, `audience` (`all`/`staff`), `source_type`, `file_type`, `original_filename`, `storage_name`, `file_size`, `sha256` (unique), `page_count`, `uploaded_by_user_id`, `created_at` |
| `knowledge_chunks` | Chunked SOP text for retrieval | `id`, `document_id`, `chunk_index`, `content`, `page_number` (PDF), `section` (heading) |
| `risk_events` | Synthetic identity risk signals | `id`, `employee_id`, `event_type`, `severity`, `description`, `is_synthetic`, `created_at` |
| `sign_in_events` | Synthetic authentication telemetry | `id`, `employee_id`, `source_ip`, `location`, `outcome`, `is_synthetic`, `occurred_at` |

## 3. Key Design Notes
- **`app_users` vs `employees`:** `app_users` are the accounts that log into the IDENTIA AI platform (with roles like `IAM Analyst` or `Manager`). `employees` are the simulated workforce identities managed *by* the platform. Separating them mirrors real-world IAM tools (e.g., SailPoint/ServiceNow operators vs. HR workforce records).
- **Single Source of Truth:** Modules share `employees`, `applications`, `access_groups`, `access_requests`, and `audit_logs` rather than duplicating data.
- **Timestamps:** all are stored in UTC. The `UTCDateTime` column type (`app/core/database.py`) returns them timezone-aware, so the API always sends an explicit offset.
- **Migrations:** the schema is created only through Alembic (`python -m alembic upgrade head`). Every migration can be downgraded, and `alembic check` confirms the models and migrations agree.
- **Append-only audit:** on SQLite, the triggers `audit_logs_no_update` and `audit_logs_no_delete` reject changes to audit rows.

