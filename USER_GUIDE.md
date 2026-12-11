# IDENTIA AI: User Guide

This guide explains how to use IDENTIA AI, a simulated identity and access management (IAM) application. Everything in it, including every person, application and system, is fictional. For setup, see the [README](README.md).

**Contents**

1. [Before you start](#1-before-you-start)
2. [Signing in, the shell and your account](#2-signing-in-the-shell-and-your-account)
3. [Dashboard](#3-dashboard)
4. [Identities](#4-identities)
5. [Directory (simulated Active Directory)](#5-directory-simulated-active-directory)
6. [IAM tickets and AI analysis](#6-iam-tickets-and-ai-analysis)
7. [Knowledge base](#7-knowledge-base)
8. [Joiner, mover and leaver workflows](#8-joiner-mover-and-leaver-workflows)
9. [Access requests and approvals](#9-access-requests-and-approvals)
10. [Applications, roles and entitlements](#10-applications-roles-and-entitlements)
11. [Access reviews (certifications)](#11-access-reviews-certifications)
12. [Segregation of duties](#12-segregation-of-duties)
13. [Risk analytics](#13-risk-analytics)
14. [Audit log](#14-audit-log)
15. [Reports](#15-reports)
16. [Administration and settings](#16-administration-and-settings)
17. [A complete example: from new starter to revoked access](#17-a-complete-example-from-new-starter-to-revoked-access)
18. [If something goes wrong](#18-if-something-goes-wrong)

---

## 1. Before you start

### Who can do what

IDENTIA AI has four roles. The server enforces them: the screens hide what a role cannot use, and the API refuses it anyway.

| Role | In short |
| :--- | :--- |
| **Employee** | Sees their own profile, access, requests and tickets. Can request access and raise tickets for themselves. |
| **Manager** | Everything an employee can do, plus: sees their direct reports, approves the first stage of their team's access requests, reviews their team's access in certifications, and runs team reports. |
| **IAM Analyst** | Runs the IAM team's day: identities, the directory, tickets and AI analysis, joiner/mover/leaver workflows, provisioning, certification campaigns, risk analytics and all reports. |
| **System Administrator** | Everything an analyst can do, plus: privileged (second-stage) approvals as the IAM approver, the audit log, SoD rules, the knowledge base's documents, simulator controls and account administration. |

Sections below say who can do each task. "Staff" means IAM Analyst and System Administrator.

### Demo accounts (local development only)

The sign-in page has one-click buttons for these accounts when the app runs with `npm run dev`. They exist only in this local, synthetic project.

| Role | Email | Password |
| :--- | :--- | :--- |
| System Administrator | `admin@identia.local` | `Admin-Demo-2026!` |
| IAM Analyst | `analyst@identia.local` | `Analyst-Demo-2026!` |
| Manager | `manager@identia.local` | `Manager-Demo-2026!` |
| Employee | `employee@identia.local` | `Employee-Demo-2026!` |

Each department head also has a manager login, for example `head.engineering@identia.local`, with the manager password. Two-stage approvals use them.

### Two ideas that run through the whole product

- **A reason for every sensitive action.** Disabling an account, rejecting a request or revoking access asks for a short reason. It is saved in the audit log.
- **AI recommends; people and rules decide.** AI suggests a ticket category or answers a procedure question. It never approves, grants or revokes access.

---

## 2. Signing in, the shell and your account

![Sign in](docs/screenshots/01-login.png)

### Sign in

- **Purpose:** identify yourself so the application shows only what your role allows.
- **Who:** anyone with an account.
- **Steps:** open the application, enter your email and password, and select **Sign in**. In development you can instead select one of the role buttons.
- **Outcome:** you land on your dashboard. Staff see the organisation's work queues; managers and employees see their own home page.
- **Notes:** five wrong passwords for one email lock sign-in for 15 minutes. A message never says whether the email exists. An account linked to an identity that is inactive or terminated cannot sign in.

### Find your way around

| Part of the screen | What it does |
| :--- | :--- |
| **Sidebar** (menu button on small screens) | Grouped navigation: Overview, Identities, Access, Governance, Service, Security, Administration. You see only the pages your role can use. The **Collapse** button at the bottom shrinks it to icons. |
| **Breadcrumbs** | Where you are, with links back up. |
| **Search** (or press **Ctrl+K**) | Jump to a page, an identity (staff only) or a ticket. |
| **Notifications** (bell) | Live counts of work waiting for you: approvals, assigned review items, failed workflows, open tickets and your pending requests. Nothing is stored; it is always the current state. |
| **Account menu** (your name) | Your profile, **Theme** (Light, Dark or System), **Change password** and **Sign out**. |

![Dark theme](docs/screenshots/20-dashboard-dark.png)

### Change your password

- **Purpose:** replace your password, for example after a reset.
- **Who:** everyone, for their own account.
- **Steps:** open the account menu, select **Change password**, enter your current password, the new password and its confirmation, then select **Change password**.
- **Outcome:** the password changes and a confirmation appears. Your other sessions are signed out; this one stays signed in.
- **Notes:** use 12 to 128 characters, without leading or trailing spaces, and do not include your email name. You get five attempts a minute. A wrong current password is recorded in the audit log.

---

## 3. Dashboard

![Dashboard](docs/screenshots/02-dashboard.png)

- **Purpose:** show what needs attention today and the state of the identity estate.
- **Who:** every role sees a page suited to it.
- **What you see:**
  - **Staff:** work-queue tiles (awaiting my approval, pending requests, open tickets, failed workflows, high-risk identities), the approvals and failed-workflow lists, identity and application totals, charts (tickets by category, identities by department and risk level, workflows by status) and, for administrators, recent audit activity.
  - **Managers and employees:** your access, your requests and tickets, and, for managers, review items waiting for you.
- **Steps:** every tile and list header opens the exact list it counts. Each chart has a **Show table** link with the same numbers.
- **Notes:** all figures come live from the database. Nothing on the dashboard is a placeholder.

---

## 4. Identities

An identity is a person in the synthetic workforce.

![Identity search](docs/screenshots/03-identity-search.png)

### Find an identity

- **Who:** staff see everyone; managers see their direct reports; employees see only themselves (**My profile**).
- **Steps:** open **Identities**, type in the search box (name, email, employee number or directory username) and press **Search**. Use the status filter to narrow the list. Select a name to open the profile.
- **Outcome:** a list of matching identities, 20 per page.

### Read an identity profile

![Identity profile](docs/screenshots/16-identity-profile.png)

- **Purpose:** see everything about a person's access in one place.
- **Who:** the person, their manager, and staff.
- **What you see:** a header with status and actions; an **At a glance** row (applications, elevated access, pending requests, open tickets, risk score); tabs for **Applications & groups**, **Effective access**, **Requests**, **Tickets** and **History**; and a side panel with employment facts and the directory account.
- **Notes:** the **Effective access** tab compares what the person's roles should give with what they actually hold, and lists anything missing or excess. **History** shows every recorded change with who made it.

### Create an identity

- **Purpose:** add a person outside the joiner workflow.
- **Who:** staff. (A new starter normally comes through a [joiner workflow](#8-joiner-mover-and-leaver-workflows), which also grants access.)
- **Steps:** **Identities → New identity**. Enter employee number, full name, email, AD username, job title, department and, optionally, a manager. Select **Create identity**.
- **Outcome:** the identity is created and appears in the list. The change is audited.
- **Notes:** the employee number, email and AD username must be unique. A manager cannot be their own report, directly or through a chain.

### Edit, deactivate or activate an identity

- **Who:** staff.
- **Steps:** open the profile and select **Edit** to change name, job title, department or manager (employee number, email and AD username cannot be changed). Select **Deactivate** or **Activate**, give a reason and confirm.
- **Outcome:** the record changes and the history shows who did it and why.
- **Notes:** deactivating keeps the record and history. An inactive identity's login stops working at once.

---

## 5. Directory (simulated Active Directory)

![Directory](docs/screenshots/04-directory-groups.png)

The directory is a simulator. It looks and behaves like a corporate directory (organisational units, accounts, groups, lockouts) but it never contacts a real one.

- **Who:** staff.
- **Tabs:** **Users**, **Groups**, **Organisational units** and **Inactive accounts** (enabled accounts with no recent sign-in).

### Search the directory

- **Steps:** on **Users**, use the filters (enabled state, lock state, text), or open **Ask the directory** and type a question or choose an example such as "Show locked accounts" or "Find inactive Finance users".
- **Outcome:** a list of accounts.
- **Notes:** natural-language questions are matched to a fixed list of safe queries. Nothing the question says can run an arbitrary command.

### Manage an account

- **Purpose:** the day-to-day account actions of a service desk.
- **Steps:** open a user and choose **Enable**, **Disable**, **Lock**, **Unlock** or **Reset password** (simulated). Give a reason and confirm.
- **Outcome:** the account state changes and the action is audited.
- **Notes:** re-enabling an account whose identity is not active needs the System Administrator (a break-glass action). A simulated password reset creates no real password.

### Change group membership

- **Steps:** on the user's page, under **Group memberships**, choose a group and select **Add**, or remove an existing membership. Give a reason.
- **Outcome:** the membership changes and appears in the identity's access.
- **Notes:** adding a privileged group needs the ID of an approved access request for that group. Without one the system refuses. Adding a group for an inactive identity or a disabled account is refused too.

---

## 6. IAM tickets and AI analysis

![Ticket workspace](docs/screenshots/17-ticket-workspace.png)

### Raise a ticket

- **Purpose:** ask the IAM team for help.
- **Who:** everyone. Employees raise tickets for themselves; staff raise them for any identity.
- **Steps:** **Tickets → New ticket**. Enter a short description and a description of at least 10 characters, then choose a category and priority. Staff also enter the affected identity's ID (shown in the identity's address). Select **Create ticket**.
- **Outcome:** a ticket number such as `INC-SYN-1117` and a ticket page.

### Work a ticket

- **Who:** staff work tickets; the requester can read the conversation and add comments.
- **What you see:** a header with the requester and badges; the description; **AI assistance**; the **Conversation**; the **Activity** timeline; and a side panel with **Details**, **Update status** and **Assignment and escalation**.
- **Steps:**
  1. Read the description and, if useful, run the AI analysis (below).
  2. Add a comment for the requester, or an **internal work note** that only staff can see.
  3. Assign the ticket to an IAM staff member, or escalate it with a reason.
  4. Update the status: `open → in progress → pending info → resolved → closed`. Resolving needs resolution notes of at least 10 characters.
- **Outcome:** each change shows in the activity timeline with the person and time.
- **Notes:** closed tickets cannot be commented on. A resolved ticket can be reopened to in progress.

### Use AI ticket analysis

![AI analysis](docs/screenshots/07-ticket-ai-analysis.png)

- **Purpose:** save triage time with a structured suggestion.
- **Who:** staff.
- **Steps:** open a ticket and select **Analyse with AI**. Read the suggested category, priority, summary, missing information, troubleshooting steps and related procedures. Accept, edit or reject it, and give feedback.
- **Outcome:** the suggestion and your decision are stored with the ticket.
- **Notes:** the result is always labelled a recommendation. It is checked against a fixed structure, and it can only cite procedures that the search actually returned. It never changes access. Without a Gemini key the offline mock provider answers, deterministically.

---

## 7. Knowledge base

![Knowledge assistant](docs/screenshots/08-knowledge-citations.png)

### Ask a question

- **Purpose:** get an answer from the organisation's procedures, with sources.
- **Who:** everyone. Staff also see procedures marked "IAM staff only"; employees and managers see only the ones marked for everyone.
- **Steps:** **Knowledge base → Ask**. Type a question, or choose an example, and select **Ask**.
- **Outcome:** an answer built only from retrieved passages, with numbered citations. Open a source to see the exact section.
- **Notes:** if the documents do not cover the question, the assistant says so instead of guessing.

### Manage documents

- **Who:** System Administrator.
- **Steps:** **Knowledge base → Documents**. Upload a PDF or DOCX (up to 5 MB) with a title, a category, an audience (**Everyone** or **IAM staff only**) and an optional description. Delete a document with its **Delete** button.
- **Outcome:** the document is split into passages and becomes searchable at once.
- **Notes:** upload fictional procedures only. Files are stored under generated names and checked for type and size.

---

## 8. Joiner, mover and leaver workflows

![Leaver workflow](docs/screenshots/09-leaver-workflow.png)

- **Purpose:** run the three lifecycle events (a person joins, changes role, or leaves) as recorded, step-by-step processes over the simulated directory.
- **Who:** staff start and retry workflows. Administrators also switch simulated connectors on and off.
- **Where:** **Joiner · mover · leaver**. The page lists workflows with type and status filters, and has **New joiner**, **New mover** and **New leaver** buttons.

### Start a joiner

- **Steps:** select **New joiner**. Enter employee number, name, email, AD username, job title, department, manager and start date. Optionally pick **Additional access (needs approval)** and give a reason. Select **Start joiner**.
- **Outcome:** the identity and directory account are created; birthright access from the department's roles is granted; each extra group becomes an access request. The workflow page shows each step. A step that waits for approval shows **Access request #n**, which links to the request.
- **Notes:** the workflow pauses at the approval. After the approvals it provisions the group and completes. A rejected request is never provisioned.

### Start a mover

- **Steps:** select **New mover**, choose the employee, new department, optional new job title and manager, and a reason. Select **Preview access difference** to see what is kept, removed and newly needed, then **Start mover**.
- **Outcome:** old-department access is revoked, new birthright access granted, and privileged additions raised as requests.

### Start a leaver

- **Steps:** select **New leaver**, choose the employee, a termination date and a reason, then start.
- **Outcome:** the directory account is disabled, group memberships are removed, the identity is marked terminated and an offboarding report is written.

### Read and retry a workflow

- **Steps:** open a workflow to see its steps, status and outcome (granted, revoked, already in place, failed, not provisioned). **Re-check approvals** refreshes a waiting workflow. A failed step has a **Retry** button.
- **Notes:** if an application's connector is offline, its steps fail and can be retried when it is back. The System Administrator can switch a connector in the simulated connectors panel, which is how failure handling is demonstrated.

---

## 9. Access requests and approvals

![Access request](docs/screenshots/11-access-request.png)

### Raise an access request

- **Purpose:** ask for access to an application group, with a business reason.
- **Who:** everyone. Employees request for themselves; managers can also request for their direct reports; staff can request for anyone.
- **Steps:** **Access requests → New request**. Choose who it is for, the request type (grant or remove), the access group and a business justification of at least 10 characters. Select the submit button.
- **Outcome:** a request with a number and status `pending`.
- **Notes:** you cannot raise a duplicate of an open request. Requests for privileged groups need two approvals.

### Approve or reject a request

- **Purpose:** make the decision a person must make.
- **Who:** the line manager approves the first stage. A separate IAM approver (an analyst, or an administrator) approves the second stage of privileged requests. Nobody can approve a request they raised.
- **Steps:** open **Access requests → Awaiting my approval**, open a request, read the justification, the progress timeline and the risk, then select **Approve** or **Reject**. You may add a comment when approving; rejecting needs a reason.
- **Outcome:** the timeline records who decided each stage and when. After the final approval the request is ready to provision.
- **Notes:** the progress timeline starts with **Submitted**. Approvals alone do not grant access.

### Provision

- **Who:** staff (**Provision** button on an approved request).
- **Steps:** open an approved request and select **Provision**.
- **Outcome:** the policy and segregation-of-duties checks run, the group is granted in the simulated directory and the request becomes `fulfilled`.
- **Notes:** a failed policy or SoD check makes the request `policy_blocked`, whatever approvals it has. A connector failure makes it `provisioning_failed`, and it can be retried.

### Cancel a request

- **Who:** the requester, or staff.
- **Steps:** open the request, select **Cancel** and give a reason.
- **Outcome:** the request is `cancelled` and no longer needs approval.

---

## 10. Applications, roles and entitlements

![Applications](docs/screenshots/18-applications.png)

### Browse the applications catalogue

- **Purpose:** see what can be requested, how risky it is and who holds it.
- **Who:** staff.
- **Steps:** **Access → Applications**. Each application shows its connector status and a table of its access groups by risk. Use **Search** (application, group or entitlement) and **Group risk** to narrow it.
- **Outcome:** for every group: its risk level, the entitlements it grants (for example `ent:finance:payment_approve`) and how many identities hold it now.
- **Notes:** the catalogue is read-only. Applications, groups and entitlements are defined by the simulated systems.

### Roles and excessive access

- **Who:** staff manage roles; the **Roles** and **Excessive access** tabs are under **Access requests**.
- **Roles tab:** shows the business roles, the groups each grants and which departments use them. On an identity's profile, staff can assign or remove a role with a reason.
- **Excessive access tab:** lists identities holding access their roles do not explain, with a filter for high-risk only.
- **Effective access:** on an identity profile, the **Effective access** tab shows what the person should have, what they hold, and any difference.

---

## 11. Access reviews (certifications)

![Certification campaign](docs/screenshots/12-certification-campaign.png)

Periodically, the people who know the work confirm that access is still needed.

### Review your items

- **Purpose:** retain or revoke access that you are responsible for.
- **Who:** the assigned reviewer, normally the person's line manager.
- **Steps:** **Certifications & SoD → My reviews** (managers see **Access reviews**). Open a campaign, find your items, and for each choose **Retain**, **Revoke** or **Investigate**. Retaining can have an optional comment; revoking and investigating need a reason.
- **Outcome:** your decision is recorded and the campaign progress moves. A revoke creates a removal request.
- **Notes:** retain and revoke are final for the campaign. Items under investigation stay open until you retain or revoke them.

### Run a campaign

- **Who:** staff.
- **Steps:** **Certifications & SoD → Campaigns → New campaign**. Name it, choose the scope (privileged access, one department, one application, or all access), choose reviewers (each person's manager, or one reviewer), set a due date and create it. Open the campaign to follow progress.
- **Outcome:** review items are generated for every matching access, each with the reason it is held (role, approved request or unexplained) and any SoD conflict.
- **What you can do on a campaign:** **Export CSV**, filter items (Open, All, Retained, Revoked, Investigating), watch reviewer progress, and **Cancel campaign** with a reason.

### Remove revoked access

- **Who:** staff.
- **Steps:** on the campaign, select **Remove revoked access (n)** and confirm.
- **Outcome:** each removal request is policy-checked and applied. The count of removals done and waiting is shown on the campaign.
- **Notes:** a failure stays visible on the removal request and can be retried.

---

## 12. Segregation of duties

![SoD conflicts](docs/screenshots/13-sod-conflicts.png)

A segregation-of-duties (SoD) rule names two entitlements that one person should not hold together, for example creating and approving payments.

- **Who:** staff see and triage conflicts; only the System Administrator defines rules or accepts a risk.
- **Where:** **Certifications & SoD → SoD conflicts** and **SoD rules**.

### Triage a conflict

- **Steps:** open **SoD conflicts**, filter by status, and read a conflict's evidence: the rule, the two entitlements, which groups give them, and the recommended remediation. Choose **Investigate**, **Accept risk** (administrator) or **Reopen**, with a reason.
- **Outcome:** the status changes and is audited. Removing one of the conflicting accesses resolves the conflict.

### Define a rule

- **Who:** System Administrator.
- **Steps:** **SoD rules → New rule**. Name it, choose two different entitlements, set a severity and describe it. Select **Create rule**.
- **Outcome:** the next scan flags anyone holding both. Provisioning checks the same rules and blocks a grant that would create a conflict, even if it is approved.

---

## 13. Risk analytics

![Security analytics](docs/screenshots/14-security-analytics.png)

- **Purpose:** find identities that deserve a closer look.
- **Who:** staff.
- **Where:** **Security → Risk analytics**, with tabs **Overview**, **Identities**, **Findings** and **Detection rules**.

### Review identities and findings

- **Steps:** on **Identities**, filter by risk level or category and open a person. The risk page shows the score, each finding with its evidence and a recommended investigation, and a timeline of events.
- **Outcome:** a clear reason behind every score.
- **Notes:** scores come from 11 documented rules (such as inactive accounts, orphaned access, impossible travel and off-hours privileged grants). **Detection rules** lists them with their weights and thresholds. **Explain with AI** summarises the findings in plain language but cannot change the score. On a finding, choose **Investigate**, **Dismiss** (with a reason, when it is not a concern) or **Reopen**. The **Findings** tab can filter by status and severity.

---

## 14. Audit log

![Audit log](docs/screenshots/15-audit-log.png)

- **Purpose:** prove who did what, and when.
- **Who:** System Administrator.
- **Steps:** **Audit & reports → Audit log**. Search by action or target, filter by actor, result or date, and open an entry to see the state before and after. Select **Export CSV** to download the filtered view.
- **Outcome:** a record for every sensitive action, including refusals and blocked grants.
- **Notes:** entries cannot be edited or deleted: the application and the database both refuse it. No passwords or tokens are ever written to the log.

---

## 15. Reports

![Reports](docs/screenshots/21-reports.png)

- **Purpose:** operational reports for managers, auditors and the IAM team.
- **Who:** managers see team-scoped reports (their direct reports only); staff see every report across the organisation.
- **Steps:** **Audit & reports → Reports** (managers: **Reports**). Choose a report, set the filters it offers (department, status, dates) and read the table. Select **Export CSV** to download exactly what you see.
- **Reports:** identity inventory, application access, group membership, pending access requests, provisioning failures, ticket status, access review completion, SoD conflicts, risk events and JML workflows. Managers can run identity inventory, group membership and pending requests.
- **Outcome:** a table with its generation time and scope. Exports are audited.

---

## 16. Administration and settings

![Administration](docs/screenshots/19-administration.png)

### Application accounts

- **Purpose:** manage who can sign in to IDENTIA AI (these are login accounts, not the workforce).
- **Who:** System Administrator.
- **Steps:** **Administration**. For any account other than your own:
  - **Disable** or **Enable**: give a reason and confirm. A disabled account is signed out at once.
  - **Change role**: choose a role and give a reason.
  - **Reset password**: give a reason. A temporary password is shown **once**; give it to the person through a verified channel and ask them to change it.
- **Outcome:** each change shows a confirmation and is written to the audit log, without any password.
- **Notes:** you cannot change your own account here, and at least one System Administrator must stay active. Manager and Employee roles need a linked workforce identity. Resetting a demo account replaces its demo password, so its sign-in button stops working until it is reset again.

### Simulator controls

- **Who:** System Administrator.
- **Where:** **Joiner · mover · leaver → Simulated provisioning connectors**.
- **Purpose:** switch a simulated connector offline to see how failures are shown and retried.

### Personal settings

Theme and password are in the [account menu](#2-signing-in-the-shell-and-your-account). The sidebar's collapsed state and your theme are remembered in your browser.

---

## 17. A complete example: from new starter to revoked access

This follows one person through the full lifecycle, with the role that does each step. It matches the browser run used to test the product.

1. **IAM Analyst:** start a joiner for a new Engineering hire, with **CloudVault - Administrator** as additional access. The identity is created with birthright access. The privileged group waits as an access request.
2. **IAM Analyst:** open the request from the workflow's approval step. There is no **Approve** button, because the analyst raised it.
3. **Manager** (`head.engineering@identia.local`): open the request and **Approve**. It now waits for the IAM stage.
4. **System Administrator:** open the same request and **Approve**. The workflow provisions the group in the simulation and completes. The request is `fulfilled`.
5. **System Administrator:** open **Audit & reports → Audit log**. The request's created, approved and fulfilled entries and the provisioning are all there.
6. **IAM Analyst:** create a certification campaign scoped to CloudVault.
7. **Manager:** open the campaign, find the new hire's CloudVault administrator access, and **Revoke** it with a reason.
8. **IAM Analyst:** open the campaign and select **Remove revoked access**.
9. Open the identity's profile: the administrator membership shows as **removed**, and **History** lists every step with who did it.

---

## 18. If something goes wrong

| Symptom | What to do |
| :--- | :--- |
| "Cannot reach the IDENTIA AI backend" | Start the backend (see the [README](README.md#run-the-app)) and reload. |
| You are signed out unexpectedly | Your session ended: it lasts 30 minutes, you changed your password elsewhere, or an administrator disabled or reset your account. Sign in again. |
| "You do not have permission" | Your role cannot use that page. Ask an IAM Analyst or System Administrator. |
| A request is `policy_blocked` | Provisioning found a policy or SoD conflict. Open the request's **Policy checks** and the **SoD conflicts** page; resolve the conflict, then raise a new request. |
| A workflow step failed | Open the workflow. If the connector is offline, an administrator can switch it back on; then select **Retry** on the step. |
| Data looks different from this guide | The demo data can be reset with `python -m app.seed.seed_data --reset --yes` (this wipes local data). |
