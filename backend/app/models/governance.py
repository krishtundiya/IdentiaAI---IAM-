from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class AccessReviewCampaign(Base):
    """A certification campaign: a fixed set of memberships, each reviewed by one reviewer."""

    __tablename__ = "access_review_campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    # active -> completed (all items final) | cancelled
    status: Mapped[str] = mapped_column(String(40), default="active", nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # all | department | application | privileged ; scope_id names the department/application
    scope_type: Mapped[str] = mapped_column(
        String(30), default="all", server_default="all", nullable=False
    )
    scope_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # manager: the subject's line manager reviews; fixed: the fallback reviewer reviews all
    reviewer_strategy: Mapped[str] = mapped_column(
        String(20), default="manager", server_default="manager", nullable=False
    )
    fallback_reviewer_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL", name="fk_campaign_fallback_reviewer"),
        nullable=True,
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL", name="fk_campaign_created_by"),
        nullable=True,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list["AccessReviewItem"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class AccessReviewItem(Base):
    """One membership to certify. Subject and group are snapshotted at campaign creation."""

    __tablename__ = "access_review_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("access_review_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_group_id: Mapped[int] = mapped_column(
        ForeignKey("employee_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_user_id: Mapped[int] = mapped_column(
        ForeignKey("app_users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # pending | retain | revoke | investigate (investigate is not final)
    decision: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE", name="fk_review_item_employee"),
        nullable=True, index=True,
    )
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("access_groups.id", ondelete="CASCADE", name="fk_review_item_group"),
        nullable=True,
    )
    # Why the access existed when the campaign started: role | approved_request | unexplained
    basis: Mapped[str | None] = mapped_column(String(30), nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL", name="fk_review_item_decided_by"),
        nullable=True,
    )
    # A revoke decision raises an (already approved) revoke access request.
    access_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("access_requests.id", ondelete="SET NULL", name="fk_review_item_request"),
        nullable=True,
    )

    campaign: Mapped["AccessReviewCampaign"] = relationship(back_populates="items")


class SodRule(Base):
    __tablename__ = "sod_rules"
    __table_args__ = (
        CheckConstraint("entitlement_a_id <> entitlement_b_id", name="ck_sod_distinct_entitlements"),
        UniqueConstraint("entitlement_a_id", "entitlement_b_id", name="uq_sod_entitlement_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    entitlement_a_id: Mapped[int] = mapped_column(
        ForeignKey("entitlements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entitlement_b_id: Mapped[int] = mapped_column(
        ForeignKey("entitlements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    severity: Mapped[str] = mapped_column(String(30), default="high", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    remediation: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=sa_true(), nullable=False
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL", name="fk_sod_rule_created_by"),
        nullable=True,
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )


class SodConflict(Base):
    """A detected SoD conflict for one identity under one rule, with investigation status.

    open -> investigating -> risk_accepted ; any -> resolved (automatically, when the
    identity no longer holds both entitlements). Re-detection after resolution reopens it.
    """

    __tablename__ = "sod_conflicts"
    __table_args__ = (UniqueConstraint("rule_id", "employee_id", name="uq_sod_conflict"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int] = mapped_column(
        ForeignKey("sod_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False, index=True)
    status_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    # Phase 12: consistent audit fields (derived centrally by audit_service.record_audit).
    result: Mapped[str] = mapped_column(
        String(20), default="success", server_default="success", nullable=False, index=True
    )  # success / failure / denied
    before_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The request, ticket or workflow this action belongs to.
    related_type: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    related_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # The workforce identity the action concerns (no FK: audit rows never change).
    employee_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
