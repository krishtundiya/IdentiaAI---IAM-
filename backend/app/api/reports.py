"""Reports (Phase 12): managers get team-scoped reports, IAM staff get all reports."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models import AppUser
from app.services import report_service as svc

router = APIRouter(prefix="/reports", tags=["Reports"])
viewer = require_permission(Permission.REPORT_VIEW)


class Column(BaseModel):
    key: str
    label: str


class ReportInfo(BaseModel):
    id: str
    title: str
    description: str
    columns: list[Column]
    filters: list[str]
    status_options: list[str]
    date_label: str | None
    notes: list[str]
    scope: str


class ReportResult(BaseModel):
    id: str
    title: str
    description: str
    scope: str
    columns: list[Column]
    generated_at: datetime
    total: int
    rows: list[dict]
    limit: int
    offset: int


def report_filters(
    department_id: int | None = None,
    status_: str | None = Query(None, alias="status", max_length=40),
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "date_from must be on or before date_to.")
    return {"department_id": department_id, "status": status_, "date_from": date_from,
            "date_to": date_to}


@router.get("", response_model=list[ReportInfo])
def list_reports(user: AppUser = Depends(viewer)):
    return svc.catalogue(user)


@router.get("/{report_id}", response_model=ReportResult)
def run_report(report_id: str, limit: int = Query(50, ge=1, le=500),
               offset: int = Query(0, ge=0), filters: dict = Depends(report_filters),
               user: AppUser = Depends(viewer), db: Session = Depends(get_db)):
    return svc.run(db, user, report_id, filters, limit, offset)


@router.get("/{report_id}/export")
def export_report(report_id: str, filters: dict = Depends(report_filters),
                  user: AppUser = Depends(viewer), db: Session = Depends(get_db)):
    body, filename = svc.export(db, user, report_id, filters)
    return Response(content=body, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{filename}"'})
