import csv
import io

from sqlalchemy import select

from app.models import (
    AccessGroup,
    AccessRequest,
    AccessReviewItem,
    AppUser,
    AuditLog,
    Department,
    Employee,
    EmployeeGroup,
    Entitlement,
    GroupEntitlement,
    SodConflict,
    SodRule,
)
from app.services import sod_service

API = "/api/v1/certifications"
SOD = "/api/v1/sod"


def _user(db, prefix):
    return db.scalar(select(AppUser).where(AppUser.email.startswith(prefix + "@")))


def _create(client, headers, db, **over):
    body = {"name": "Test campaign", "due_date": "2027-01-31", "scope_type": "privileged",
            "fallback_reviewer_user_id": _user(db, "analyst").id, **over}
    return client.post(API, json=body, headers=headers)


def _items(client, headers, cid, **params):
    return client.get(f"{API}/{cid}/items", params=params, headers=headers).json()


def _decide(client, headers, cid, iid, decision, comments="Reviewed in test."):
    return client.post(f"{API}/{cid}/items/{iid}/decision",
                       json={"decision": decision, "comments": comments}, headers=headers)


def _login_reviewer(login, db, user_id):
    u = db.get(AppUser, user_id)
    prefix = u.email.split("@")[0]
    if prefix in ("admin", "analyst", "manager", "employee"):
        return login(prefix)
    return login.as_email(u.email)


def _active_privileged(db):
    return db.scalars(select(EmployeeGroup).join(AccessGroup).where(
        EmployeeGroup.status == "active", AccessGroup.risk_level.in_(("high", "critical")))).all()


# --- campaigns ---------------------------------------------------------------------------

def test_campaign_scope_and_reviewer_assignment(client, login, db):
    r = _create(client, login("analyst"), db)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["total"] == len(_active_privileged(db)) and body["pending"] == body["total"]
    assert body["percent_complete"] == 0.0 and body["status"] == "active"
    items = db.scalars(select(AccessReviewItem).where(
        AccessReviewItem.campaign_id == body["id"])).all()
    for item in items:
        reviewer = db.get(AppUser, item.reviewer_user_id)
        assert reviewer.employee_id != item.employee_id  # never your own access
    actions = set(db.scalars(select(AuditLog.action)))
    assert "certification_campaign_created" in actions


def test_only_iam_staff_create_campaigns_and_input_is_validated(client, login, db):
    assert _create(client, login("manager"), db).status_code == 403
    assert _create(client, login("employee"), db).status_code == 403
    h = login("analyst")
    assert _create(client, h, db, scope_type="department", scope_id=9999).status_code == 422
    assert _create(client, h, db, start_date="2027-02-01").status_code == 422
    assert _create(client, h, db).status_code == 201
    assert _create(client, h, db).status_code == 409  # duplicate name


def test_reviewers_never_review_their_own_access(client, login, db):
    mgr = _user(db, "manager")
    dept = db.get(Department, db.get(Employee, mgr.employee_id).department_id)
    r = _create(client, login("analyst"), db, name="Self review check", scope_type="department",
                scope_id=dept.id, reviewer_strategy="fixed", fallback_reviewer_user_id=mgr.id)
    assert r.status_code == 201
    items = db.scalars(select(AccessReviewItem).where(
        AccessReviewItem.campaign_id == r.json()["id"])).all()
    own = [i for i in items if i.employee_id == mgr.employee_id]
    assert own and all(i.reviewer_user_id != mgr.id for i in own)
    assert all(i.reviewer_user_id == mgr.id for i in items if i.employee_id != mgr.employee_id)
    # And staff cannot reassign an item to the subject's own login.
    r = client.post(f"{API}/{r.json()['id']}/items/{own[0].id}/reassign",
                    json={"reviewer_user_id": mgr.id, "reason": "test"}, headers=login("analyst"))
    assert r.status_code == 422


def test_only_the_assigned_reviewer_can_decide(client, login, db):
    cid = _create(client, login("analyst"), db).json()["id"]
    item = db.scalar(select(AccessReviewItem).where(AccessReviewItem.campaign_id == cid,
                                                    AccessReviewItem.reviewer_user_id
                                                    != _user(db, "admin").id))
    # Admin is IAM staff but not the reviewer: refused and audited.
    assert _decide(client, login("admin"), cid, item.id, "retain").status_code == 403
    assert "certification_decision_denied" in set(db.scalars(select(AuditLog.action)))
    # Employees can't even see the campaign.
    assert client.get(f"{API}/{cid}", headers=login("employee")).status_code == 404
    h = _login_reviewer(login, db, item.reviewer_user_id)
    r = _decide(client, h, cid, item.id, "retain", None)
    assert r.status_code == 200 and r.json()["decision"] == "retain"


def test_reviewer_sees_only_their_items(client, login, db):
    cid = _create(client, login("analyst"), db, scope_type="all", name="All access").json()["id"]
    mgr = _user(db, "manager")
    mine = _items(client, login("manager"), cid)
    assert mine and all(i["reviewer_user_id"] == mgr.id for i in mine)
    assert len(_items(client, login("analyst"), cid)) > len(mine)
    queue = client.get(f"{API}/my-items", headers=login("manager")).json()
    assert {i["id"] for i in mine} <= {i["id"] for i in queue}


def _fresh_item(db, cid):
    """An item whose access has no earlier revoke request (the seed has a failed one)."""
    for item in db.scalars(select(AccessReviewItem).where(AccessReviewItem.campaign_id == cid)):
        m = db.get(EmployeeGroup, item.employee_group_id)
        if not db.scalar(select(AccessRequest.id).where(
                AccessRequest.employee_id == m.employee_id, AccessRequest.group_id == m.group_id,
                AccessRequest.request_type == "revoke")):
            return item
    raise AssertionError("no fresh item")


def test_revoke_requires_comment_and_uses_controlled_removal(client, login, db):
    cid = _create(client, login("analyst"), db).json()["id"]
    item = _fresh_item(db, cid)
    h = _login_reviewer(login, db, item.reviewer_user_id)
    assert _decide(client, h, cid, item.id, "revoke", "  ").status_code == 422
    r = _decide(client, h, cid, item.id, "revoke", "No longer needed")
    assert r.status_code == 200
    rid = r.json()["access_request_id"]
    req = db.get(AccessRequest, rid)
    assert req.request_type == "revoke" and req.status == "approved"
    assert r.json()["remediation_status"] == "approved"
    # The decision alone doesn't remove access...
    db.expire_all()
    assert db.get(EmployeeGroup, item.employee_group_id).status == "active"
    # ...IAM provisioning does, through the policy-checked request.
    assert client.post(f"{API}/{cid}/remediate", headers=login("manager")).status_code == 403
    out = client.post(f"{API}/{cid}/remediate", headers=login("analyst")).json()
    assert out == {"fulfilled": 1}
    db.expire_all()
    assert db.get(EmployeeGroup, item.employee_group_id).status == "removed"
    assert db.get(AccessRequest, rid).status == "fulfilled"
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"certification_item_revoke", "access_request_created", "access_revoked",
            "access_request_fulfilled"} <= actions


def test_investigate_is_not_final_and_final_decisions_are_locked(client, login, db):
    cid = _create(client, login("analyst"), db).json()["id"]
    item = db.scalar(select(AccessReviewItem).where(AccessReviewItem.campaign_id == cid))
    h = _login_reviewer(login, db, item.reviewer_user_id)
    assert _decide(client, h, cid, item.id, "investigate", None).status_code == 422
    assert _decide(client, h, cid, item.id, "investigate").status_code == 200
    s = client.get(f"{API}/{cid}", headers=login("analyst")).json()
    assert s["investigate"] == 1 and s["completed"] == 0
    assert _decide(client, h, cid, item.id, "retain").status_code == 200
    assert _decide(client, h, cid, item.id, "revoke").status_code == 409


def test_campaign_progress_and_completion(client, login, db):
    analyst = login("analyst")
    cid = _create(client, analyst, db).json()["id"]
    items = db.scalars(select(AccessReviewItem).where(AccessReviewItem.campaign_id == cid)
                       .order_by(AccessReviewItem.id)).all()
    total = len(items)
    for n, item in enumerate(items, start=1):
        h = _login_reviewer(login, db, item.reviewer_user_id)
        assert _decide(client, h, cid, item.id, "retain").status_code == 200
        s = client.get(f"{API}/{cid}", headers=analyst).json()
        assert s["completed"] == n and s["percent_complete"] == round(100 * n / total, 1)
    assert s["status"] == "completed" and s["percent_complete"] == 100.0
    assert "certification_campaign_completed" in set(db.scalars(select(AuditLog.action)))


def test_cancelled_campaign_takes_no_decisions(client, login, db):
    analyst = login("analyst")
    cid = _create(client, analyst, db).json()["id"]
    item = db.scalar(select(AccessReviewItem).where(AccessReviewItem.campaign_id == cid))
    r = client.post(f"{API}/{cid}/cancel", json={"reason": "Wrong scope"}, headers=analyst)
    assert r.json()["status"] == "cancelled"
    h = _login_reviewer(login, db, item.reviewer_user_id)
    assert _decide(client, h, cid, item.id, "retain").status_code == 409


def test_export_csv_lists_decisions_and_neutralises_formulas(client, login, db):
    analyst = login("analyst")
    cid = _create(client, analyst, db).json()["id"]
    item = db.scalar(select(AccessReviewItem).where(AccessReviewItem.campaign_id == cid))
    h = _login_reviewer(login, db, item.reviewer_user_id)
    _decide(client, h, cid, item.id, "investigate", "=HYPERLINK(\"http://x\")")
    r = client.get(f"{API}/{cid}/export", headers=analyst)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0][0].startswith("# Certification export: Test campaign")
    assert rows[1][:3] == ["item_id", "employee_number", "employee_name"]
    row = next(x for x in rows[2:] if x[0] == str(item.id))
    assert row[10] == "investigate" and row[11].startswith("'=")
    assert client.get(f"{API}/{cid}/export", headers=login("manager")).status_code == 403


def test_seeded_campaigns_show_progress(client, login):
    rows = client.get(API, headers=login("analyst")).json()
    by_name = {c["name"]: c for c in rows}
    done = by_name["Q4 2026 CareChart Sim Access Review"]
    assert done["status"] == "completed" and done["percent_complete"] == 100.0
    assert done["revocations"]["fulfilled"] >= 1
    live = by_name["Q4 2026 Privileged Access Review"]
    assert live["status"] == "active" and 0 < live["completed"] < live["total"]


# --- SoD ---------------------------------------------------------------------------------

def _holds(db, emp_id, ent_id):
    return db.scalar(select(EmployeeGroup.id).join(
        GroupEntitlement, GroupEntitlement.group_id == EmployeeGroup.group_id).where(
        EmployeeGroup.employee_id == emp_id, EmployeeGroup.status == "active",
        GroupEntitlement.entitlement_id == ent_id)) is not None


def test_conflicts_come_from_actual_group_entitlements(client, login, db):
    body = client.get(f"{SOD}/conflicts", headers=login("analyst")).json()
    assert "not a regulatory compliance determination" in body["disclaimer"]
    assert body["items"]
    for c in body["items"]:
        rule = db.get(SodRule, c["rule_id"])
        assert _holds(db, c["employee_id"], rule.entitlement_a_id)
        assert _holds(db, c["employee_id"], rule.entitlement_b_id)
        assert c["via_a"] and c["via_b"] and c["remediation"]
        assert c["rule_name"] in c["explanation"] and c["employee_name"] in c["explanation"]
    # Negative: everyone holding only one side of a rule is not flagged.
    flagged = {(c["rule_id"], c["employee_id"]) for c in body["items"]}
    for rule in db.scalars(select(SodRule)):
        for emp_id in set(db.scalars(select(EmployeeGroup.employee_id).where(
                EmployeeGroup.status == "active"))):
            both = _holds(db, emp_id, rule.entitlement_a_id) and _holds(
                db, emp_id, rule.entitlement_b_id)
            assert ((rule.id, emp_id) in flagged) == both


def test_conflict_resolves_and_reopens_with_access_changes(client, login, db):
    h = login("analyst")
    c = client.get(f"{SOD}/conflicts", headers=h).json()["items"][0]
    group_b = c["via_b"][0]["group_id"]
    m = db.scalar(select(EmployeeGroup).where(EmployeeGroup.employee_id == c["employee_id"],
                                              EmployeeGroup.group_id == group_b))
    m.status = "removed"
    db.commit()
    resolved = client.get(f"{SOD}/conflicts", params={"status": "resolved"}, headers=h).json()
    assert c["id"] in {x["id"] for x in resolved["items"]}
    m.status = "active"
    db.commit()
    again = client.get(f"{SOD}/conflicts", headers=h).json()["items"]
    assert next(x for x in again if x["id"] == c["id"])["status"] == "open"
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"sod_conflict_resolved", "sod_conflict_reopened"} <= actions


def test_rule_management_requires_admin_and_validates_pairs(client, login, db):
    ents = {e.name: e.id for e in db.scalars(select(Entitlement))}
    body = {"name": "Directory write vs Cloud IAM admin",
            "entitlement_a_id": ents["ent:directory:write"],
            "entitlement_b_id": ents["ent:cloud:admin_iam"], "severity": "medium"}
    assert client.post(f"{SOD}/rules", json=body, headers=login("analyst")).status_code == 403
    admin = login("admin")
    r = client.post(f"{SOD}/rules", json=body, headers=admin)
    assert r.status_code == 201 and r.json()["entitlement_a"] == "ent:directory:write"
    swapped = {**body, "name": "Swapped", "entitlement_a_id": body["entitlement_b_id"],
               "entitlement_b_id": body["entitlement_a_id"]}
    assert client.post(f"{SOD}/rules", json=swapped, headers=admin).status_code == 409
    same = {**body, "name": "Same", "entitlement_b_id": body["entitlement_a_id"]}
    assert client.post(f"{SOD}/rules", json=same, headers=admin).status_code == 422


def test_new_rule_detects_matching_identities(client, login, db):
    ents = {e.name: e.id for e in db.scalars(select(Entitlement))}
    # Standard directory + standard ITSM: every active identity holds both (birthright).
    body = {"name": "Demo baseline pair", "entitlement_a_id": ents["ent:directory:read"],
            "entitlement_b_id": ents["ent:itsm:submit_request"], "severity": "low"}
    rid = client.post(f"{SOD}/rules", json=body, headers=login("admin")).json()["id"]
    found = client.get(f"{SOD}/conflicts", params={"rule_id": rid},
                       headers=login("analyst")).json()["items"]
    expected = [e for r, e in sod_service.detect(db) if r.id == rid]
    assert expected and sorted(c["employee_id"] for c in found) == sorted(expected)
    # Deactivating the rule closes its conflicts with a clear note.
    client.patch(f"{SOD}/rules/{rid}", json={"is_active": False}, headers=login("admin"))
    closed = client.get(f"{SOD}/conflicts", params={"rule_id": rid, "status": "resolved"},
                        headers=login("analyst")).json()["items"]
    assert len(closed) == len(found)
    assert all("deactivated" in c["explanation"] for c in closed)


def test_conflict_status_changes_are_controlled_and_audited(client, login, db):
    analyst, admin = login("analyst"), login("admin")
    cid = db.scalar(select(SodConflict.id).where(SodConflict.status == "open"))
    url = f"{SOD}/conflicts/{cid}/status"
    r = client.post(url, json={"status": "investigating", "note": "Checking with owner"},
                    headers=analyst)
    assert r.status_code == 200 and r.json()["status"] == "investigating"
    r = client.post(url, json={"status": "risk_accepted", "note": "Compensating control"},
                    headers=analyst)
    assert r.status_code == 403
    r = client.post(url, json={"status": "risk_accepted", "note": "Dual control on payments"},
                    headers=admin)
    assert r.json()["status"] == "risk_accepted" and r.json()["updated_by_name"]
    assert client.get(f"{SOD}/conflicts", headers=login("manager")).status_code == 403
    changes = db.scalars(select(AuditLog).where(AuditLog.action == "sod_conflict_status_changed",
                                                AuditLog.target_id == str(cid))).all()
    assert len(changes) == 2


def test_review_items_flag_sod_conflicts(client, login, db):
    analyst = login("analyst")
    cid = next(c["id"] for c in client.get(API, headers=analyst).json()
               if c["name"] == "Q4 2026 Privileged Access Review")
    items = _items(client, analyst, cid)
    flagged = [i for i in items if i["sod_rules"]]
    assert flagged and any("Payment" in r for i in flagged for r in i["sod_rules"])
