"""JML workflow engine (Joiner, Mover, Leaver) over the simulated directory.

Design:
- A workflow is created from a controlled template: its ordered steps are fixed at
  creation from validated input and deterministic role mappings.
- `run()` executes pending steps in order. Completed steps are never executed again,
  and every provisioning operation is idempotent, so retries cannot duplicate work.
- Grant/revoke failures (e.g. an offline connector) mark only that step failed and the
  workflow continues with independent steps; failed steps can be retried.
- Access that is not birthright needs an approved access request: an "approval" step
  waits for it and the matching grant step only runs after approval. Rejected requests
  are never provisioned. Nothing here (or any AI) can approve on anyone's behalf.
"""

import json
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AccessGroup,
    AccessRequest,
    AppUser,
    Department,
    Employee,
    OrganizationalUnit,
    Workflow,
    WorkflowStep,
)
from app.schemas.workflow import JoinerIn, LeaverIn, MoverIn
from app.services import provisioning, role_mapping
from app.services.approval_service import stages_for
from app.services.audit_service import record_audit

OPEN_STATUSES = ("pending", "in_progress", "awaiting_approval", "failed")
DONE_STEP = ("completed", "skipped", "rejected", "cancelled")
CONTINUE_ON_ERROR = ("grant", "revoke")
MAX_ATTEMPTS = 3


def _now() -> datetime:
    return datetime.now(UTC)


def _audit(db: Session, actor: AppUser, action: str, wf: Workflow, **details) -> None:
    record_audit(db, actor_user_id=actor.id, action=action, target_type="workflow",
                 target_id=wf.id, details={"workflow_type": wf.workflow_type,
                                           "employee_id": wf.employee_id, **details})


def _params(wf: Workflow) -> dict:
    return json.loads(wf.params_json or "{}")


# --- creation --------------------------------------------------------------------------

def _ensure_no_open_workflow(db: Session, employee_id: int) -> None:
    open_wf = db.scalar(select(Workflow.id).where(Workflow.employee_id == employee_id,
                                                  Workflow.status.in_(OPEN_STATUSES)))
    if open_wf is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"This identity already has an open workflow (#{open_wf}).")


def _existing_for_key(db: Session, key: str | None, workflow_type: str) -> Workflow | None:
    if not key:
        return None
    wf = db.scalar(select(Workflow).where(Workflow.idempotency_key == key))
    if wf is not None and wf.workflow_type != workflow_type:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This idempotency key was already used for another workflow.")
    return wf


def _department_ou(db: Session, department_id: int) -> OrganizationalUnit | None:
    dept = db.get(Department, department_id)
    return db.scalar(select(OrganizationalUnit).where(
        OrganizationalUnit.name == dept.name,
        OrganizationalUnit.distinguished_name.like(f"OU={dept.name},OU=Users,%")))


def _check_manager(db: Session, manager_id: int | None, employee_id: int | None = None) -> None:
    if manager_id is None:
        return
    mgr = db.get(Employee, manager_id)
    if mgr is None or mgr.employment_status != "active":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Manager must be an active identity.")
    if employee_id is not None and manager_id == employee_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "An identity cannot manage itself.")


def _new_workflow(db: Session, actor: AppUser, wf_type: str, emp: Employee, reason: str,
                  params: dict, key: str | None) -> Workflow:
    wf = Workflow(employee_id=emp.id, workflow_type=wf_type, status="in_progress",
                  initiated_by=actor.id, reason=reason, params_json=json.dumps(params),
                  idempotency_key=key, updated_at=_now())
    db.add(wf)
    db.flush()
    return wf


def _add_step(wf: Workflow, name: str, step_type: str, *, group_id: int | None = None,
              access_request_id: int | None = None, status_: str = "pending",
              result: dict | None = None) -> WorkflowStep:
    step = WorkflowStep(step_name=name, step_order=len(wf.steps) + 1, step_type=step_type,
                        group_id=group_id, access_request_id=access_request_id, status=status_,
                        result_json=json.dumps(result) if result is not None else None,
                        completed_at=_now() if status_ == "completed" else None)
    wf.steps.append(step)
    return step


def _request_access(db: Session, wf: Workflow, actor: AppUser, emp: Employee,
                    group: AccessGroup, justification: str) -> None:
    """Approval checkpoint + gated grant for access that is not birthright."""
    req = AccessRequest(employee_id=emp.id, requested_by=actor.id, group_id=group.id,
                        justification=justification[:1000], status="pending",
                        request_type="grant", current_stage="manager",
                        required_stages=stages_for("grant", group), updated_at=_now())
    db.add(req)
    db.flush()
    record_audit(db, actor_user_id=actor.id, action="access_request_created",
                 target_type="access_request", target_id=req.id,
                 details={"workflow_id": wf.id, "group_id": group.id,
                          "privileged": provisioning.is_privileged(group)})
    _add_step(wf, f"Approval: {group.name}", "approval", group_id=group.id,
              access_request_id=req.id)
    _add_step(wf, f"Provision {group.name}", "grant", group_id=group.id,
              access_request_id=req.id)


def _groups(db: Session, ids: list[int]) -> list[AccessGroup]:
    groups = [db.get(AccessGroup, gid) for gid in dict.fromkeys(ids)]
    if any(g is None for g in groups):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown access group.")
    return groups


def start_joiner(db: Session, actor: AppUser, data: JoinerIn, key: str | None) -> Workflow:
    if (existing := _existing_for_key(db, key, "joiner")) is not None:
        return existing
    if db.get(Department, data.department_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department.")
    _check_manager(db, data.manager_id)
    clash = db.scalar(select(Employee.id).where(
        (Employee.email == data.email) | (Employee.employee_number == data.employee_number)
        | (Employee.ad_username == data.ad_username)))
    if clash is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Employee number, email or AD username already exists.")
    extra = _groups(db, data.additional_group_ids)

    # 1. Receive the new identity from the (simulated) HR source. The directory account
    # stays disabled until the "create account" step runs.
    emp = Employee(employee_number=data.employee_number, name=data.name, email=data.email,
                   job_title=data.job_title, department_id=data.department_id,
                   manager_id=data.manager_id, ad_username=data.ad_username,
                   employment_status="active", ad_account_enabled=False, is_synthetic=True)
    db.add(emp)
    db.flush()
    record_audit(db, actor_user_id=actor.id, action="employee_created", target_type="employee",
                 target_id=emp.id, details={"employee_number": emp.employee_number,
                                            "source": "joiner_workflow"})
    wf = _new_workflow(db, actor, "joiner", emp, data.reason,
                       data.model_dump(mode="json"), key)
    dept = db.get(Department, data.department_id)
    mgr = db.get(Employee, data.manager_id) if data.manager_id else None
    roles = role_mapping.department_roles(db, dept.id)
    birthright = role_mapping.department_groups(db, dept.id)

    _add_step(wf, "Receive new identity", "record", status_="completed",
              result={"employee_number": emp.employee_number, "start_date": str(data.start_date)})
    _add_step(wf, "Validate mandatory attributes", "validate")
    _add_step(wf, "Identify department and manager", "record", status_="completed",
              result={"department": dept.name, "manager": mgr.name if mgr else None})
    _add_step(wf, "Create directory account", "create_account")
    _add_step(wf, "Generate access recommendations", "record", status_="completed",
              result={"roles": [r.name for r in roles],
                      "groups": role_mapping.describe_groups(db, birthright),
                      "basis": "Deterministic department-to-role mapping."})
    for g in role_mapping.describe_groups(db, birthright):
        _add_step(wf, f"Grant {g['group_name']}", "grant", group_id=g["group_id"])
    for group in extra:
        if group.id in birthright:
            continue
        _request_access(db, wf, actor, emp, group,
                        f"Joiner workflow #{wf.id}: {data.reason}")
    _add_step(wf, "Complete joiner", "complete")
    _audit(db, actor, "workflow_started", wf, reason=data.reason)
    db.commit()
    return run(db, wf, actor)


def mover_preview(db: Session, data: MoverIn) -> dict:
    emp = db.get(Employee, data.employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    if db.get(Department, data.department_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department.")
    return role_mapping.access_difference(db, emp, data.department_id)


def start_mover(db: Session, actor: AppUser, data: MoverIn, key: str | None) -> Workflow:
    if (existing := _existing_for_key(db, key, "mover")) is not None:
        return existing
    emp = db.get(Employee, data.employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    if emp.employment_status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Identity is {emp.employment_status}; only active identities move.")
    if db.get(Department, data.department_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department.")
    _check_manager(db, data.manager_id, emp.id)
    if (data.department_id == emp.department_id and data.manager_id == emp.manager_id
            and (data.job_title or emp.job_title) == emp.job_title):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nothing changes for this move.")
    _ensure_no_open_workflow(db, emp.id)

    diff = role_mapping.access_difference(db, emp, data.department_id)
    before = {"department_id": emp.department_id, "job_title": emp.job_title,
              "manager_id": emp.manager_id}
    wf = _new_workflow(db, actor, "mover", emp, data.reason,
                       {**data.model_dump(mode="json"), "before": before}, key)
    wf.report_json = json.dumps({"difference": diff})
    _add_step(wf, "Validate move", "validate")
    _add_step(wf, "Update department, title and manager", "update_attributes")
    _add_step(wf, "Calculate access difference", "record", status_="completed",
              result={k: len(v) for k, v in diff.items() if k != "target_roles"})
    for g in diff["request"]:
        group = db.get(AccessGroup, g["group_id"])
        if provisioning.is_privileged(group):
            _request_access(db, wf, actor, emp, group, f"Mover workflow #{wf.id}: {data.reason}")
        else:
            _add_step(wf, f"Grant {g['group_name']}", "grant", group_id=g["group_id"])
    for g in diff["remove"]:
        _add_step(wf, f"Revoke {g['group_name']}", "revoke", group_id=g["group_id"])
    _add_step(wf, "Complete mover", "complete")
    _audit(db, actor, "workflow_started", wf, reason=data.reason)
    db.commit()
    return run(db, wf, actor)


def start_leaver(db: Session, actor: AppUser, data: LeaverIn, key: str | None) -> Workflow:
    if (existing := _existing_for_key(db, key, "leaver")) is not None:
        return existing
    emp = db.get(Employee, data.employee_id)
    if emp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found.")
    if emp.employment_status == "terminated":
        raise HTTPException(status.HTTP_409_CONFLICT, "Identity is already terminated.")
    if actor.employee_id == emp.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot offboard your own identity.")
    _ensure_no_open_workflow(db, emp.id)
    wf = _new_workflow(db, actor, "leaver", emp, data.reason, data.model_dump(mode="json"), key)
    _add_step(wf, "Record termination", "terminate")
    _add_step(wf, "Disable directory account", "disable_account")
    for g in role_mapping.describe_groups(db, role_mapping.active_group_ids(db, emp.id)):
        _add_step(wf, f"Revoke {g['group_name']}", "revoke", group_id=g["group_id"])
    _add_step(wf, "Generate offboarding report", "complete")
    _audit(db, actor, "workflow_started", wf, reason=data.reason)
    db.commit()
    return run(db, wf, actor)


# --- execution -------------------------------------------------------------------------

class _Wait(Exception):
    """Step is waiting on an external decision (approval)."""


def _execute(db: Session, actor: AppUser, wf: Workflow, step: WorkflowStep) -> dict:
    emp = db.get(Employee, wf.employee_id)
    params = _params(wf)
    ref = f"workflow:{wf.id}:step:{step.id}"
    kind = step.step_type

    if kind == "validate":
        missing = [f for f in ("name", "email", "job_title", "ad_username") if not getattr(emp, f)]
        if missing:
            raise provisioning.ProvisioningError(f"Missing attributes: {', '.join(missing)}.")
        if emp.manager_id:
            mgr = db.get(Employee, emp.manager_id)
            if mgr is None or mgr.employment_status != "active":
                raise provisioning.ProvisioningError("Manager is no longer active.")
        return {"valid": True}

    if kind == "create_account":
        ou = _department_ou(db, emp.department_id)
        emp.ad_account_enabled = True
        emp.ad_account_locked = False
        emp.ad_must_change_password = True
        emp.ou_id = ou.id if ou else emp.ou_id
        return {"ad_username": emp.ad_username, "ou": ou.distinguished_name if ou else None,
                "must_change_password": True}

    if kind == "update_attributes":
        before = params["before"]
        emp.department_id = params["department_id"]
        emp.manager_id = params.get("manager_id")
        if params.get("job_title"):
            emp.job_title = params["job_title"]
        ou = _department_ou(db, emp.department_id)
        if ou is not None:
            emp.ou_id = ou.id
        record_audit(db, actor_user_id=actor.id, action="employee_updated",
                     target_type="employee", target_id=emp.id,
                     details={"before": before, "source": "mover_workflow",
                              "after": {"department_id": emp.department_id,
                                        "job_title": emp.job_title,
                                        "manager_id": emp.manager_id}})
        return {"department_id": emp.department_id, "job_title": emp.job_title,
                "manager_id": emp.manager_id}

    if kind == "approval":
        req = db.get(AccessRequest, step.access_request_id)
        if req.status in ("approved", "fulfilled"):
            return {"decision": "approved", "access_request_id": req.id}
        if req.status in ("rejected", "cancelled"):
            step.status = "rejected"
            return {"decision": req.status, "access_request_id": req.id}
        raise _Wait()

    if kind == "grant":
        group = db.get(AccessGroup, step.group_id)
        req = db.get(AccessRequest, step.access_request_id) if step.access_request_id else None
        if req is not None:
            # Same pre-provisioning policy as the access-request path (incl. SoD), so a
            # workflow can't grant what a request would be blocked from.
            from app.services.access_request_service import validate_policy

            checks = validate_policy(db, req)
            req.policy_result_json = json.dumps(checks)
            failed = [c for c in checks if not c["passed"]]
            if failed:
                req.status, req.updated_at = "policy_blocked", _now()
                req.provisioning_error = "; ".join(f"{c['check']}: {c['detail']}"
                                                   for c in failed)
                record_audit(db, actor_user_id=actor.id, action="access_request_policy_blocked",
                             target_type="access_request", target_id=req.id,
                             details={"employee_id": emp.id, "group_id": group.id,
                                      "workflow_id": wf.id, "failed": req.provisioning_error})
                step.status = "rejected"
                return {"outcome": "policy_blocked", "group": group.name,
                        "reason": req.provisioning_error}
        outcome = provisioning.grant(db, actor, emp, group, source=f"{wf.workflow_type}_workflow",
                                     reference=ref, access_request_id=step.access_request_id)
        if req is not None:
            req.status, req.provisioning_error = "fulfilled", None
            req.provisioned_at = req.updated_at = _now()
            record_audit(db, actor_user_id=actor.id, action="access_request_fulfilled",
                         target_type="access_request", target_id=req.id,
                         details={"employee_id": emp.id, "group_id": group.id,
                                  "request_type": req.request_type, "outcome": outcome,
                                  "workflow_id": wf.id})
        return {"outcome": outcome, "group": group.name}

    if kind == "revoke":
        group = db.get(AccessGroup, step.group_id)
        outcome = provisioning.revoke(db, actor, emp, group,
                                      source=f"{wf.workflow_type}_workflow", reference=ref)
        return {"outcome": outcome, "group": group.name}

    if kind == "terminate":
        before = emp.employment_status
        emp.employment_status = "terminated"
        record_audit(db, actor_user_id=actor.id, action="employee_deactivated",
                     target_type="employee", target_id=emp.id,
                     details={"before": before, "after": "terminated",
                              "reason": wf.reason, "source": "leaver_workflow"})
        return {"before": before, "termination_date": params.get("termination_date")}

    if kind == "disable_account":
        disabled_ou = db.scalar(select(OrganizationalUnit).where(
            OrganizationalUnit.name == "Disabled Accounts"))
        emp.ad_account_enabled = False
        if disabled_ou is not None:
            emp.ou_id = disabled_ou.id
        return {"ad_account_enabled": False,
                "ou": disabled_ou.distinguished_name if disabled_ou else None}

    if kind == "complete":
        wf.report_json = json.dumps(build_report(db, wf))
        return {"summary": "Workflow completed."}

    return {}  # "record" steps carry their result from creation


def _grant_blocked(wf: Workflow, step: WorkflowStep) -> str | None:
    """For a gated grant, return the approval step's status if it isn't completed."""
    if step.step_type != "grant" or step.access_request_id is None:
        return None
    for other in wf.steps:
        if other.step_type == "approval" and other.access_request_id == step.access_request_id:
            return None if other.status == "completed" else other.status
    return None


def run(db: Session, wf: Workflow, actor: AppUser) -> Workflow:
    """Execute every runnable step in order, then recompute the workflow status."""
    if wf.status in ("completed", "cancelled"):
        return wf
    for step in wf.steps:
        if step.status in DONE_STEP or step.status == "failed":
            continue
        if step.step_type == "complete" and any(
                s.status not in DONE_STEP for s in wf.steps if s is not step):
            break
        blocked = _grant_blocked(wf, step)
        if blocked == "rejected":
            step.status = "skipped"
            step.result_json = json.dumps({"reason": "Access request was not approved; "
                                                     "nothing was provisioned."})
            step.completed_at = _now()
            continue
        if blocked is not None:
            continue  # waiting for its approval
        step.started_at = step.started_at or _now()
        step.attempts += 1
        try:
            # Every executor validates before it writes, so a failure leaves no partial change.
            result = _execute(db, actor, wf, step)
        except _Wait:
            step.attempts -= 1  # waiting is not an attempt
            step.status = "awaiting_approval"
            continue
        except provisioning.ProvisioningError as exc:
            step.status = "failed"
            step.error_message = exc.reason
            _audit(db, actor, "workflow_step_failed", wf, step=step.step_name, error=exc.reason,
                   attempt=step.attempts)
            if step.step_type in CONTINUE_ON_ERROR:
                continue
            break
        if step.status != "rejected":
            step.status = "completed"
        step.error_message = None
        step.result_json = json.dumps(result)
        step.completed_at = _now()

    _refresh_status(db, wf, actor)
    db.commit()
    db.refresh(wf)
    return wf


def _refresh_status(db: Session, wf: Workflow, actor: AppUser) -> None:
    statuses = [s.status for s in wf.steps]
    before = wf.status
    if all(s in DONE_STEP for s in statuses):
        wf.status = "completed"
        wf.completed_at = wf.completed_at or _now()
    elif "failed" in statuses:
        wf.status = "failed"
    elif "awaiting_approval" in statuses:
        wf.status = "awaiting_approval"
    else:
        wf.status = "in_progress"
    wf.updated_at = _now()
    if wf.status != before:
        _audit(db, actor, f"workflow_{wf.status}", wf, previous=before)


def retry_step(db: Session, actor: AppUser, wf: Workflow, step_id: int) -> Workflow:
    step = next((s for s in wf.steps if s.id == step_id), None)
    if step is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Step not found.")
    if step.status != "failed":
        # Completed steps are never re-run, so a retry can't duplicate provisioning.
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed steps can be retried.")
    if step.attempts >= MAX_ATTEMPTS:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Retry limit reached ({MAX_ATTEMPTS} attempts). Escalate instead.")
    step.status = "pending"
    _audit(db, actor, "workflow_step_retried", wf, step=step.step_name, attempt=step.attempts + 1)
    db.commit()
    return run(db, wf, actor)


def cancel(db: Session, actor: AppUser, wf: Workflow, reason: str) -> Workflow:
    if wf.status in ("completed", "cancelled"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Workflow is already {wf.status}.")
    for step in wf.steps:
        if step.status not in DONE_STEP:
            step.status = "cancelled"
        if step.step_type == "approval" and step.access_request_id:
            req = db.get(AccessRequest, step.access_request_id)
            if req.status == "pending":
                req.status = "cancelled"
    wf.status = "cancelled"
    wf.updated_at = _now()
    _audit(db, actor, "workflow_cancelled", wf, reason=reason,
           note="Completed steps are not undone.")
    db.commit()
    return wf


def resume_for_request(db: Session, request_id: int, actor: AppUser) -> None:
    """Called after an access request decision: continue any workflow waiting on it."""
    wf_ids = set(db.scalars(select(WorkflowStep.workflow_id).where(
        WorkflowStep.access_request_id == request_id)))
    for wf_id in wf_ids:
        wf = db.get(Workflow, wf_id)
        if wf.status not in ("completed", "cancelled"):
            run(db, wf, actor)


# --- read models -------------------------------------------------------------------------

def build_report(db: Session, wf: Workflow) -> dict:
    report = json.loads(wf.report_json or "{}")
    outcome = {"granted": [], "revoked": [], "already_in_place": [], "failed": [],
               "not_provisioned": []}
    for s in wf.steps:
        if s.step_type not in ("grant", "revoke"):
            continue
        res = json.loads(s.result_json or "{}")
        label = s.step_name.split(" ", 1)[1] if " " in s.step_name else s.step_name
        if s.status == "failed":
            outcome["failed"].append({"step": label, "error": s.error_message})
        elif s.status == "skipped":
            outcome["not_provisioned"].append({"step": label, "reason": res.get("reason")})
        elif res.get("outcome") == "granted":
            outcome["granted"].append(label)
        elif res.get("outcome") == "revoked":
            outcome["revoked"].append(label)
        elif res.get("outcome") in ("already_present", "not_present"):
            outcome["already_in_place"].append(label)
    report["outcome"] = outcome
    emp = db.get(Employee, wf.employee_id)
    report["identity"] = {"employment_status": emp.employment_status,
                          "ad_account_enabled": emp.ad_account_enabled,
                          "active_groups": len(role_mapping.active_group_ids(db, emp.id))}
    return report


def get_workflow(db: Session, wf_id: int) -> Workflow:
    wf = db.get(Workflow, wf_id)
    if wf is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workflow not found.")
    return wf


def to_summary(db: Session, wf: Workflow) -> dict:
    emp = db.get(Employee, wf.employee_id)
    initiator = db.get(AppUser, wf.initiated_by)
    total = len(wf.steps)
    done = sum(1 for s in wf.steps if s.status in DONE_STEP)
    return {"id": wf.id, "workflow_type": wf.workflow_type, "status": wf.status,
            "employee_id": wf.employee_id, "employee_name": emp.name,
            "employee_number": emp.employee_number,
            "initiated_by_name": initiator.full_name if initiator else None,
            "reason": wf.reason, "created_at": wf.created_at, "updated_at": wf.updated_at,
            "completed_at": wf.completed_at, "steps_total": total, "steps_done": done,
            "failed_steps": sum(1 for s in wf.steps if s.status == "failed")}


def to_detail(db: Session, wf: Workflow) -> dict:
    report = build_report(db, wf) if wf.status != "completed" else json.loads(
        wf.report_json or "{}")
    return {**to_summary(db, wf), "params": _params(wf), "report": report, "steps": [
        {"id": s.id, "step_order": s.step_order, "step_name": s.step_name,
         "step_type": s.step_type, "status": s.status, "attempts": s.attempts,
         "error_message": s.error_message, "group_id": s.group_id,
         "access_request_id": s.access_request_id,
         "result": json.loads(s.result_json) if s.result_json else None,
         "can_retry": s.status == "failed" and s.attempts < MAX_ATTEMPTS,
         "started_at": s.started_at, "completed_at": s.completed_at} for s in wf.steps]}


def list_workflows(db: Session, *, workflow_type: str | None, status_: str | None,
                   employee_id: int | None, limit: int, offset: int) -> tuple[list[dict], int]:
    q = select(Workflow)
    if workflow_type:
        q = q.where(Workflow.workflow_type == workflow_type)
    if status_:
        q = q.where(Workflow.status == status_)
    if employee_id:
        q = q.where(Workflow.employee_id == employee_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Workflow.id.desc()).limit(limit).offset(offset)).all()
    return [to_summary(db, w) for w in rows], total
