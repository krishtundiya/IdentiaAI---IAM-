from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.schemas import Category, Priority, Team, TicketAnalysis

TicketStatus = Literal["open", "in_progress", "pending_info", "escalated", "resolved", "closed"]

# Allowed status transitions. Closed is final; resolved can be reopened.
STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "open": ("in_progress", "pending_info", "resolved"),
    "in_progress": ("pending_info", "resolved"),
    "pending_info": ("in_progress", "resolved"),
    "escalated": ("in_progress", "resolved"),
    "resolved": ("closed", "in_progress"),
    "closed": (),
}
OPEN_STATUSES = ("open", "in_progress", "pending_info", "escalated")


class TicketCreate(BaseModel):
    employee_id: int | None = None  # defaults to the caller's own identity
    short_description: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    category: Category = "Other IAM Incident"
    priority: Priority = "medium"

    @field_validator("short_description", "description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    short_description: str | None = Field(default=None, min_length=5, max_length=200)
    category: Category | None = None
    priority: Priority | None = None


class StatusChangeIn(BaseModel):
    status: TicketStatus
    note: str | None = Field(default=None, max_length=2000)
    resolution_notes: str | None = Field(default=None, max_length=4000)
    closure_notes: str | None = Field(default=None, max_length=4000)


class AssignIn(BaseModel):
    user_id: int | None


class EscalateIn(BaseModel):
    team: Team
    reason: str = Field(min_length=5, max_length=1000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    internal: bool = False


class FeedbackIn(BaseModel):
    decision: Literal["accepted", "edited", "rejected"]
    notes: str | None = Field(default=None, max_length=2000)
    edited_category: Category | None = None
    edited_priority: Priority | None = None
    edited_escalation_team: Team | None = None
    edited_resolution_note: str | None = Field(default=None, max_length=2000)
    apply_to_ticket: bool = False  # copy category/priority onto the ticket (analyst action)


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_number: str
    employee_id: int
    short_description: str | None
    category: str
    priority: str
    status: str
    assigned_to_user_id: int | None
    escalated_to_team: str | None
    created_at: datetime
    updated_at: datetime | None


class CommentOut(BaseModel):
    id: int
    author_user_id: int | None
    author_name: str | None
    body: str
    is_internal: bool
    created_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    event_type: str
    from_value: str | None
    to_value: str | None
    note: str | None
    created_at: datetime


class FeedbackOut(BaseModel):
    decision: str
    notes: str | None
    edited_fields: dict
    applied_to_ticket: bool
    analyst_user_id: int | None
    created_at: datetime


class AIResultOut(BaseModel):
    id: int
    provider: str
    model_name: str | None
    created_at: datetime
    needs_human_review: bool
    fallback_reason: str | None
    label: str = "AI suggestion — recommendation only; an analyst must review and decide."
    analysis: TicketAnalysis
    feedback: FeedbackOut | None


class TicketDetail(TicketOut):
    description: str
    employee_name: str
    employee_number: str
    reported_by_user_id: int | None
    reported_by_name: str | None
    assigned_to_name: str | None
    escalation_count: int
    resolution_notes: str | None
    closure_notes: str | None
    resolved_at: datetime | None
    closed_at: datetime | None
    allowed_transitions: list[str]
    comments: list[CommentOut]
    events: list[EventOut]
