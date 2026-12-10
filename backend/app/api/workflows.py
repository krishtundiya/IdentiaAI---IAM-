from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import Application, AppUser
from app.schemas.common import Page
from app.schemas.workflow import (
    AccessDifference,
    CancelIn,
    ConnectorIn,
    JoinerIn,
    LeaverIn,
    MoverIn,
    WorkflowDetail,
    WorkflowStatus,
    WorkflowSummary,
    WorkflowType,
)
from app.services import workflow_service as svc
from app.services.audit_service import record_audit

router = APIRouter(prefix="/workflows", tags=["JML Workflows"])
manage = require_permission(Permission.WORKFLOW_MANAGE)
IdemKey = Header(default=None, alias="Idempotency-Key", max_length=100)


@router.get("", response_model=Page[WorkflowSummary])
def list_workflows(workflow_type: WorkflowType | None = None, status_: WorkflowStatus | None =
                   Query(default=None, alias="status"), employee_id: int | None = None,
                   limit: int = Query(default=25, ge=1, le=100), offset: int = Query(default=0, ge=0),
                   user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    items, total = svc.list_workflows(db, workflow_type=workflow_type, status_=status_,
                                      employee_id=employee_id, limit=limit, offset=offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/connectors")
def connectors(user: AppUser = Depends(manage), db: Session = Depends(get_db)) -> list[dict]:
    apps = db.scalars(select(Application).order_by(Application.name)).all()
    return [{"application_id": a.id, "name": a.name, "status": a.connector_status} for a in apps]


@router.post("/connectors/{application_id}")
def set_connector(application_id: int, body: ConnectorIn,
                  user: AppUser = Depends(require_permission(Permission.SIMULATION_CONTROL)),
                  db: Session = Depends(get_db)) -> dict:
    """Simulator control: take an application's provisioning connector offline/online."""
    app = db.get(Application, application_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found.")
    before, app.connector_status = app.connector_status, body.status
    record_audit(db, actor_user_id=user.id, action="connector_status_changed",
                 target_type="application", target_id=app.id,
                 details={"before": before, "after": body.status})
    db.commit()
    return {"application_id": app.id, "name": app.name, "status": app.connector_status}


@router.post("/mover/preview", response_model=AccessDifference)
def mover_preview(body: MoverIn, user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    """Access difference for a planned move, without changing anything."""
    return svc.mover_preview(db, body)


@router.post("/joiner", response_model=WorkflowDetail, status_code=status.HTTP_201_CREATED)
def joiner(body: JoinerIn, key: str | None = IdemKey, user: AppUser = Depends(manage),
           db: Session = Depends(get_db)):
    return svc.to_detail(db, svc.start_joiner(db, user, body, key))


@router.post("/mover", response_model=WorkflowDetail, status_code=status.HTTP_201_CREATED)
def mover(body: MoverIn, key: str | None = IdemKey, user: AppUser = Depends(manage),
          db: Session = Depends(get_db)):
    return svc.to_detail(db, svc.start_mover(db, user, body, key))


@router.post("/leaver", response_model=WorkflowDetail, status_code=status.HTTP_201_CREATED)
def leaver(body: LeaverIn, key: str | None = IdemKey, user: AppUser = Depends(manage),
           db: Session = Depends(get_db)):
    return svc.to_detail(db, svc.start_leaver(db, user, body, key))


@router.get("/{workflow_id}", response_model=WorkflowDetail)
def get(workflow_id: int, user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    return svc.to_detail(db, svc.get_workflow(db, workflow_id))


@router.post("/{workflow_id}/steps/{step_id}/retry", response_model=WorkflowDetail)
def retry(workflow_id: int, step_id: int, user: AppUser = Depends(manage),
          db: Session = Depends(get_db)):
    wf = svc.retry_step(db, user, svc.get_workflow(db, workflow_id), step_id)
    return svc.to_detail(db, wf)


@router.post("/{workflow_id}/resume", response_model=WorkflowDetail)
def resume(workflow_id: int, user: AppUser = Depends(manage), db: Session = Depends(get_db)):
    """Re-check approval checkpoints and run any steps that are now unblocked."""
    return svc.to_detail(db, svc.run(db, svc.get_workflow(db, workflow_id), user))


@router.post("/{workflow_id}/cancel", response_model=WorkflowDetail)
def cancel(workflow_id: int, body: CancelIn, user: AppUser = Depends(manage),
           db: Session = Depends(get_db)):
    return svc.to_detail(db, svc.cancel(db, user, svc.get_workflow(db, workflow_id), body.reason))
