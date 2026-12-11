"""Phase 13: end-to-end journeys across modules, driven only through the public API.

Each journey checks the business outcome (identity, access, status) and the audit trail
that an auditor would use to reconstruct it.
"""

from sqlalchemy import select

from app.models import (
    AccessGroup,
    AppUser,
    Department,
    Employee,
    EmployeeGroup,
)

API = "/api/v1"


def _dept(db, name):
    return db.scalar(select(Department).where(Department.name == name))


def _head(db, dept):
    return db.scalar(select(Employee).where(Employee.department_id == dept.id,
                                            Employee.manager_id.is_(None)))


def _group(db, name):
    return db.scalar(select(AccessGroup).where(AccessGroup.name == name))


def _active_groups(client, h, emp_id) -> set[str]:
    r = client.get(f"{API}/rbac/employees/{emp_id}/effective-access", headers=h)
    assert r.status_code == 200, r.text
    return {g["group_name"] for g in r.json()["actual"]}


def _audit(client, login, **params) -> list[dict]:
    r = client.get(f"{API}/audit-logs", headers=login("admin"), params={"limit": 100, **params})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _plain_employee(db, dept_name):
    """An active, non-head identity without a login."""
    linked = set(db.scalars(select(AppUser.employee_id).where(AppUser.employee_id.isnot(None))))
    d = _dept(db, dept_name)
    return next(e for e in db.scalars(select(Employee).where(
        Employee.department_id == d.id, Employee.employment_status == "active",
        Employee.manager_id.isnot(None)).order_by(Employee.id)) if e.id not in linked)


# --- Journey A: Joiner ------------------------------------------------------------------------

def test_journey_a_joiner(client, login, db):
    analyst = login("analyst")
    eng = _dept(db, "Engineering")
    admin_group = _group(db, "CloudVault - Administrator")
    body = {"employee_number": "SYN-9501", "name": "Journey Joiner", "email":
            "journey.joiner@identia.local", "job_title": "Engineer", "department_id": eng.id,
            "manager_id": _head(db, eng).id, "ad_username": "syn_journey_joiner",
            "start_date": "2027-03-01", "reason": "New hire (journey A)",
            "additional_group_ids": [admin_group.id]}

    # 1-2. Create the employee through the Joiner workflow.
    wf = client.post(f"{API}/workflows/joiner", json=body, headers=analyst).json()
    emp_id = wf["employee_id"]
    assert wf["status"] == "awaiting_approval"
    ident = client.get(f"{API}/employees/{emp_id}", headers=analyst).json()
    assert ident["employment_status"] == "active" and ident["ad_username"] == "syn_journey_joiner"

    # 3. Birthright access is granted; the extra privileged access became a request.
    before = _active_groups(client, analyst, emp_id)
    assert before and admin_group.name not in before
    rid = next(s["access_request_id"] for s in wf["steps"] if s["step_type"] == "approval")
    req = client.get(f"{API}/access-requests/{rid}", headers=analyst).json()
    assert req["status"] == "pending" and req["current_stage"] == "manager"

    # 4. Approval: the starter cannot approve; manager then a separate IAM approver do.
    decide = f"{API}/access-requests/{rid}/decision"
    assert client.post(decide, json={"decision": "approved"}, headers=analyst).status_code == 403
    head = login.as_email(_head(db, eng).email)
    assert client.post(decide, json={"decision": "approved"}, headers=head).status_code == 200
    assert client.post(decide, json={"decision": "approved"},
                       headers=login("admin")).status_code == 200

    # 5. Provisioning is simulated by the workflow once approved.
    done = client.get(f"{API}/workflows/{wf['id']}", headers=analyst).json()
    assert done["status"] == "completed" and done["steps_done"] == done["steps_total"]

    # 6. Identity access and audit trail.
    assert _active_groups(client, analyst, emp_id) == before | {admin_group.name}
    assert client.get(f"{API}/access-requests/{rid}", headers=analyst).json()["status"] == \
        "fulfilled"
    trail = _audit(client, login, related_type="access_request", related_id=rid)
    actions = [e["action"] for e in reversed(trail)]
    for expected in ("access_request_created", "approval_denied", "access_request_approved",
                     "access_request_fulfilled"):
        assert expected in actions, actions
    assert {e["actor_email"] for e in trail if e["action"] == "access_request_approved"} == {
        _head(db, eng).email, "admin@identia.local"}
    wf_trail = {e["action"] for e in _audit(client, login, related_type="workflow",
                                            related_id=wf["id"])}
    assert "workflow_started" in wf_trail
    assert any(e["action"] == "access_provisioned" for e in _audit(client, login,
                                                                    employee_id=emp_id))


# --- Journey B: Ticket ------------------------------------------------------------------------

def test_journey_b_ticket(client, login, db):
    emp = login("employee")
    analyst = login("analyst")
    me = client.get(f"{API}/auth/me", headers=emp).json()
    number = db.get(Employee, me["employee_id"]).employee_number

    # 1. Application access ticket raised by the employee.
    t = client.post(f"{API}/tickets", headers=emp, json={
        "short_description": "Need CloudVault access",
        "description": f"Please give {number} access to CloudVault for the storage migration.",
        "category": "Application Access"})
    assert t.status_code == 201, t.text
    tid = t.json()["id"]

    # 2. AI analysis is a recommendation, not an action.
    ai = client.post(f"{API}/tickets/{tid}/analyze", headers=analyst)
    assert ai.status_code == 201, ai.text
    a = ai.json()["analysis"]
    assert a["category"] == "Application Access" and a["affected_application"] == "CloudVault"
    assert number in a["extracted_identifiers"]["employee_numbers"]
    assert client.get(f"{API}/tickets/{tid}", headers=analyst).json()["status"] == "open"

    # 3. SOP recommendation: the analysis cites SOPs and the knowledge base backs them.
    assert a["sop_references"]
    kb = client.post(f"{API}/knowledge/ask", headers=analyst,
                     json={"question": "How is application access requested and approved?"})
    assert kb.status_code == 200 and not kb.json()["insufficient_evidence"]
    assert any(s["cited"] for s in kb.json()["sources"])

    # 4. Analyst reviews the AI result.
    fb = client.post(f"{API}/tickets/{tid}/ai-results/{ai.json()['id']}/feedback",
                     headers=analyst, json={"decision": "accepted", "notes": "Correct triage."})
    assert fb.status_code == 200 and fb.json()["feedback"]["decision"] == "accepted"

    # 5. Resolve (notes are mandatory).
    url = f"{API}/tickets/{tid}/status"
    assert client.post(url, json={"status": "in_progress"}, headers=analyst).status_code == 200
    assert client.post(url, json={"status": "resolved"}, headers=analyst).status_code == 422
    r = client.post(url, headers=analyst, json={
        "status": "resolved", "resolution_notes": "Request raised and approved; access granted."})
    assert r.status_code == 200 and r.json()["status"] == "resolved"

    # 6. Ticket history and audit.
    events = [e["event_type"] for e in client.get(f"{API}/tickets/{tid}",
                                                  headers=emp).json()["events"]]
    assert events and "created" in events[0] or "created" in " ".join(events)
    actions = {e["action"] for e in _audit(client, login, related_type="ticket",
                                           related_id=tid)}
    assert {"ticket_created", "ticket_ai_analysis", "ticket_ai_feedback",
            "ticket_status_changed"} <= actions


# --- Journey C: Mover -------------------------------------------------------------------------

def test_journey_c_mover(client, login, db):
    analyst = login("analyst")
    emp = _plain_employee(db, "Engineering")
    fin = _dept(db, "Finance")
    old = _active_groups(client, analyst, emp.id)
    body = {"employee_id": emp.id, "department_id": fin.id, "manager_id": _head(db, fin).id,
            "job_title": "Finance Analyst", "reason": "Internal transfer (journey C)"}

    # 1-2. Department change with the access difference calculated first.
    diff = client.post(f"{API}/workflows/mover/preview", json=body, headers=analyst).json()
    remove = {g["group_name"] for g in diff["remove"]}
    add = {g["group_name"] for g in diff["request"]}
    assert remove and add and remove <= old and not (add & old)

    # 4. Simulated changes through the workflow.
    wf = client.post(f"{API}/workflows/mover", json=body, headers=analyst).json()
    assert wf["status"] == "completed"
    new = _active_groups(client, analyst, emp.id)
    assert not (remove & new) and add <= new                      # 5. old vs new access
    ident = client.get(f"{API}/employees/{emp.id}", headers=analyst).json()
    assert ident["department_id"] == fin.id and ident["job_title"] == "Finance Analyst"

    # 3. Extra privileged access in the new role needs the new manager and IAM approval.
    priv = _group(db, "PulseHR - Administrator")
    req = client.post(f"{API}/access-requests", headers=analyst, json={
        "employee_id": emp.id, "group_id": priv.id,
        "justification": "Payroll reconciliation duties in Finance."}).json()
    decide = f"{API}/access-requests/{req['id']}/decision"
    fin_head = login.as_email(_head(db, fin).email)
    assert client.post(decide, json={"decision": "approved"}, headers=fin_head).json()[
        "current_stage"] == "iam"
    assert client.post(decide, json={"decision": "approved"},
                       headers=login("admin")).json()["status"] == "approved"
    assert priv.name not in _active_groups(client, analyst, emp.id)  # approved ≠ provisioned
    prov = client.post(f"{API}/access-requests/{req['id']}/provision", headers=analyst)
    assert prov.status_code == 200 and prov.json()["status"] == "fulfilled", prov.text
    assert priv.name in _active_groups(client, analyst, emp.id)

    # 6. Audit events for the person cover the move and every access change.
    actions = [e["action"] for e in _audit(client, login, employee_id=emp.id)]
    assert "workflow_started" in actions and "access_revoked" in actions
    assert "access_provisioned" in actions and "access_request_fulfilled" in actions


# --- Journey D: Certification ---------------------------------------------------------------

def test_journey_d_certification(client, login, db):
    analyst = login("analyst")
    fallback = db.scalar(select(AppUser).where(AppUser.email == "analyst@identia.local"))

    # 1-2. Campaign over privileged access; reviewers assigned from line managers.
    r = client.post(f"{API}/certifications", headers=analyst, json={
        "name": "Journey D privileged review", "due_date": "2027-01-31",
        "scope_type": "privileged", "fallback_reviewer_user_id": fallback.id})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    items = client.get(f"{API}/certifications/{cid}/items", headers=analyst).json()
    assert items and all(i["reviewer_user_id"] for i in items)
    assert all(i["employee_id"] != db.get(AppUser, i["reviewer_user_id"]).employee_id
               for i in items)  # nobody reviews their own access

    # 3. Decisions by the assigned reviewers: one revoke, the rest retained.
    users = {u.id: u for u in db.scalars(select(AppUser))}

    def reviewer(uid):
        u = users[uid]
        prefix = u.email.split("@")[0]
        return login(prefix) if prefix in ("admin", "analyst", "manager") else \
            login.as_email(u.email)

    revoked = items[0]
    for i in items:
        decision = "revoke" if i["id"] == revoked["id"] else "retain"
        res = client.post(f"{API}/certifications/{cid}/items/{i['id']}/decision",
                          headers=reviewer(i["reviewer_user_id"]),
                          json={"decision": decision, "comments": "Journey D review."})
        assert res.status_code == 200, res.text

    # 4. Campaign status.
    c = client.get(f"{API}/certifications/{cid}", headers=analyst).json()
    assert c["status"] == "completed" and c["percent_complete"] == 100.0
    assert c["revoke"] == 1 and c["retain"] == len(items) - 1

    # 5. Controlled revocation: access stays until IAM provisioning removes it.
    def membership():
        db.expire_all()
        return db.scalar(select(EmployeeGroup).where(
            EmployeeGroup.employee_id == revoked["employee_id"],
            EmployeeGroup.group_id == revoked["group_id"]).order_by(EmployeeGroup.id.desc()))

    assert membership().status == "active"
    out = client.post(f"{API}/certifications/{cid}/remediate", headers=analyst).json()
    assert out.get("fulfilled") == 1, out
    assert membership().status == "removed"
    decided = _audit(client, login, action="certification_item_*")
    assert any(e["action"] == "certification_item_revoke" and e["target_id"] ==
               str(revoked["id"]) for e in decided)
    assert "access_revoked" in {e["action"] for e in _audit(
        client, login, employee_id=revoked["employee_id"])}
    assert _audit(client, login, action="certification_remediation_run",
                  target_id=cid)


# --- Journey E: Segregation of duties -------------------------------------------------------

def test_journey_e_sod(client, login, db):
    analyst, admin = login("analyst"), login("admin")
    eng = _dept(db, "Engineering")
    head = _head(db, eng)
    push = _group(db, "CodeForge - Standard User")         # ent:code:push_main
    cloud_admin = _group(db, "CloudVault - Administrator")  # ent:cloud:admin_iam
    held = {(m.employee_id, m.group_id) for m in db.scalars(
        select(EmployeeGroup).where(EmployeeGroup.status == "active"))}
    emp = next(e for e in db.scalars(select(Employee).where(
        Employee.manager_id == head.id, Employee.employment_status == "active")
        .order_by(Employee.id)) if (e.id, push.id) in held and (e.id, cloud_admin.id) not in held)

    # 1. Conflicting entitlements assigned through a legitimate, approved request
    #    (no rule covers the pair yet).
    req = client.post(f"{API}/access-requests", headers=analyst, json={
        "employee_id": emp.id, "group_id": cloud_admin.id,
        "justification": "Run the cloud identity migration."}).json()
    decide = f"{API}/access-requests/{req['id']}/decision"
    assert client.post(decide, json={"decision": "approved"},
                       headers=login.as_email(head.email)).status_code == 200
    assert client.post(decide, json={"decision": "approved"}, headers=admin).status_code == 200
    prov = client.post(f"{API}/access-requests/{req['id']}/provision", headers=analyst).json()
    assert prov["status"] == "fulfilled"

    # 2. New policy: code push and cloud IAM administration must be separated.
    ents = {e["name"]: e["id"] for e in client.get(f"{API}/sod/entitlements",
                                                    headers=analyst).json()}
    rule = client.post(f"{API}/sod/rules", headers=admin, json={
        "name": "Code push vs Cloud IAM admin", "severity": "high",
        "entitlement_a_id": ents["ent:code:push_main"],
        "entitlement_b_id": ents["ent:cloud:admin_iam"],
        "remediation": "Remove CloudVault administration from developers."})
    assert rule.status_code == 201, rule.text

    # 3. Detection finds the identity under the matching rule, with the granting groups.
    assert client.post(f"{API}/sod/scan", headers=analyst).status_code == 200
    found = client.get(f"{API}/sod/conflicts", headers=analyst,
                       params={"rule_id": rule.json()["id"]}).json()["items"]
    c = next(x for x in found if x["employee_id"] == emp.id)
    assert c["status"] == "open" and c["severity"] == "high"
    assert {g["group_name"] for g in c["via_a"]} == {push.name}
    assert {g["group_name"] for g in c["via_b"]} == {cloud_admin.name}
    assert "Remove CloudVault administration" in c["remediation"]

    # The same pair is now refused up front for anyone else.
    other = next(e for e in db.scalars(select(Employee).where(
        Employee.manager_id == head.id, Employee.employment_status == "active",
        Employee.id != emp.id).order_by(Employee.id))
        if (e.id, push.id) in held and (e.id, cloud_admin.id) not in held)
    req2 = client.post(f"{API}/access-requests", headers=analyst, json={
        "employee_id": other.id, "group_id": cloud_admin.id,
        "justification": "Also needs cloud administration."}).json()
    decide2 = f"{API}/access-requests/{req2['id']}/decision"
    client.post(decide2, json={"decision": "approved"}, headers=login.as_email(head.email))
    client.post(decide2, json={"decision": "approved"}, headers=admin)
    blocked = client.post(f"{API}/access-requests/{req2['id']}/provision", headers=analyst).json()
    assert blocked["status"] == "policy_blocked"
    assert "Code push vs Cloud IAM admin" in blocked["provisioning_error"]

    # 4. Investigation, then remediation through a controlled removal.
    url = f"{API}/sod/conflicts/{c['id']}/status"
    assert client.post(url, json={"status": "investigating", "note": "Confirmed with lead."},
                       headers=analyst).status_code == 200
    rv = client.post(f"{API}/access-requests", headers=analyst, json={
        "employee_id": emp.id, "group_id": cloud_admin.id, "request_type": "revoke",
        "justification": "SoD remediation: remove cloud IAM admin."}).json()
    for approver in (login.as_email(head.email), admin):
        if client.get(f"{API}/access-requests/{rv['id']}", headers=analyst).json()["status"] \
                == "pending":
            client.post(f"{API}/access-requests/{rv['id']}/decision",
                        json={"decision": "approved"}, headers=approver)
    done = client.post(f"{API}/access-requests/{rv['id']}/provision", headers=analyst).json()
    assert done["status"] == "fulfilled", done
    resolved = client.get(f"{API}/sod/conflicts", headers=analyst,
                          params={"rule_id": rule.json()["id"], "status": "resolved"}).json()
    assert any(x["id"] == c["id"] for x in resolved["items"])
    actions = {e["action"] for e in _audit(client, login, target_type="sod_conflict",
                                           target_id=c["id"])}
    assert {"sod_conflict_detected", "sod_conflict_status_changed",
            "sod_conflict_resolved"} <= actions


def test_workflow_grants_respect_sod_policy(client, login, db):
    """Regression (Phase 13): a Joiner's extra access went through without the SoD check."""
    fin = _dept(db, "Finance")
    approver = _group(db, "LedgerFlow - Administrator")  # conflicts with the birthright role
    body = {"employee_number": "SYN-9502", "name": "Conflicted Joiner",
            "email": "conflicted.joiner@identia.local", "job_title": "Accountant",
            "department_id": fin.id, "manager_id": _head(db, fin).id,
            "ad_username": "syn_conflicted_joiner", "start_date": "2027-03-01",
            "reason": "New hire", "additional_group_ids": [approver.id]}
    analyst = login("analyst")
    wf = client.post(f"{API}/workflows/joiner", json=body, headers=analyst).json()
    rid = next(s["access_request_id"] for s in wf["steps"] if s["step_type"] == "approval")
    decide = f"{API}/access-requests/{rid}/decision"
    client.post(decide, json={"decision": "approved"}, headers=login.as_email(_head(db, fin).email))
    client.post(decide, json={"decision": "approved"}, headers=login("admin"))
    done = client.get(f"{API}/workflows/{wf['id']}", headers=analyst).json()
    req = client.get(f"{API}/access-requests/{rid}", headers=analyst).json()
    assert req["status"] == "policy_blocked"
    assert "Payment Creation vs Payment Approval" in req["provisioning_error"]
    assert approver.name not in _active_groups(client, analyst, wf["employee_id"])
    gated = next(s for s in done["steps"] if s["access_request_id"] == rid
                 and s["step_type"] == "grant")
    assert gated["status"] == "rejected" and gated["result"]["outcome"] == "policy_blocked"
