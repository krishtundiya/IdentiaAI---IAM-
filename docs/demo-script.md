# IDENTIA AI — Demonstration Script (about 7 minutes)

The demo follows one story. An analyst handles an access ticket and moves an employee to Finance. Then the controls stop risky access even after people approve it. All data is synthetic.

## Before you start (1 minute, off camera)

```powershell
cd backend
python -m app.seed.seed_data --reset --yes   # fresh, predictable demo data
uvicorn app.main:app --reload
# second terminal
cd frontend
npm run dev
```

Open http://localhost:5173. The login page has a sign-in button for each demo role. In development the Finance head signs in with `head.finance@identia.local` and the Manager password, `Manager-Demo-2026!`. Names below come from the default seed. If you have changed the data, run the reset first.

## Script

| # | Time | Do | Say |
| :- | :- | :--- | :--- |
| 1 | 0:00 | Sign in with **IAM Analyst**. | "IDENTIA AI simulates an IAM team's work on synthetic data. There are four roles, and the server enforces each one. I'm signed in as an IAM analyst." |
| 2 | 0:20 | **Dashboard**. Point at the tiles and charts. | "Every figure is queried live from the database: identities, pending requests, failed workflows and rule-based risk levels." |
| 3 | 0:40 | **Identity Management**. Search `OConnor` and open **Aarav OConnor (SYN-1061)**. | "Search covers name, email, employee number and directory username. Aarav is in Engineering." |
| 4 | 1:00 | Click **Manage** next to *Directory account*. Show the account panel and **Group memberships**. | "This is the simulated Active Directory: distinguished name, account state and groups. Every action needs a reason and is audited. Privileged groups can't be added without an approved request." |
| 5 | 1:30 | **IAM Ticket Intelligence → New ticket**. Affected identity ID `61` (Aarav's record ID, shown in his identity page URL). Short description: *Needs access to LedgerFlow reporting*. Description: *Starting on month-end close next week and needs read access to LedgerFlow financial reports. Manager has agreed.* Category *Application Access*. **Create ticket**. | "Employees and analysts raise tickets here." |
| 6 | 1:50 | Click **Analyse with AI**. | "The AI suggests a category, priority, missing information, troubleshooting steps and related SOPs. It's labelled as a recommendation. The output is validated against a schema and can't reference an SOP the search didn't return. The analyst accepts, edits or rejects it, and nothing changes access." |
| 7 | 2:30 | **Knowledge Assistant**. Click the example *What information is required for an application access request?* | "Answers come only from retrieved SOP passages. Each statement is cited, and the sources show the exact section. If the SOPs don't cover a question, it says so instead of guessing." |
| 8 | 3:00 | **JML Workflows → New mover**. Employee *Aarav OConnor*, new department *Finance*, new job title *Finance Analyst*, new manager *Marcus Vance · Director of Finance* (the seed has several people with this name), reason *Internal transfer to Finance*. Click **Preview access difference**, then **Start mover**. | "Before anything changes, the preview shows what Aarav keeps, what's removed and what his new Finance role needs." |
| 9 | 3:30 | On the workflow page, show the steps and the **Access difference** box. Then open Aarav's identity → **Effective Access** tab. | "Engineering tools were revoked and Finance access granted, and each step is recorded. Effective access now matches his roles: nothing missing, nothing excess." |
| 10 | 4:00 | **Access Requests** → request **#3** (*LedgerFlow – Administrator* for Jordan Patel). | "This is a privileged request from a joiner workflow. It needs the line manager, then a separate IAM approver. The analyst raised it, so the system won't let them approve it." |
| | | Sign out. Sign in as **head.finance@identia.local** (Marcus Vance). Open request #3 → **Approve** and confirm. | "Only Jordan's own manager can approve the manager stage. Another manager would get a 403." |
| 11 | 4:40 | Still as Marcus, go to **Access Governance → My reviews**. Find *Oliver OConnor – CodeForge Administrator* → **Revoke**, with comment *Finance role does not need CodeForge admin*. | "This is a certification campaign: managers review their team's privileged access. A revoke becomes a controlled removal, not a silent delete." |
| 12 | 5:20 | Sign out. Sign in as **Administrator**. Open request #3 → **Approve** the IAM stage and confirm. The request becomes **policy blocked**. Then go to **Access Governance → SoD conflicts**. | "Both approvals are recorded, but provisioning still runs the policy and segregation-of-duties checks. Jordan already holds *payment create*, and LedgerFlow Administrator adds *payment approve*. The rule blocks it: approvals can't override SoD. The conflicts page shows existing conflicts with their evidence and remediation." |
| 13 | 6:10 | **Audit & Reports → Audit log**. Search `access_request`, or filter by result. Open an entry to show the before/after state. | "Every sensitive action is recorded, including refusals and blocked grants: who acted, the result, the before and after state, and the related request or workflow. Entries are append-only, and the database rejects edits." |
| 14 | 6:40 | Optional: **Security Analytics** → open **Oliver Patel**. | "Risk scores come from 11 documented rules, such as impossible travel, and each comes with evidence. AI can explain them but can't change the score." |
| | 7:00 | Close. | "Everything runs locally with a deterministic mock AI, so no paid API is needed. The tests cover five end-to-end journeys and security checks across every endpoint." |

## If something goes differently

- **A step fails or the data looks different:** reset with `python -m app.seed.seed_data --reset --yes` and sign in again.
- **Gemini is configured but unavailable:** the mock provider answers instead, and the reason is shown. No paid key is needed for this demo.
- **You want to show a failure:** as Administrator, take a connector offline (**JML Workflows → Simulated provisioning connectors**), start a workflow, then bring the connector back and retry the failed step.
