from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.identity import Employee


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    application_type: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Simulated provisioning connector: "online" or "offline". Offline makes grant and
    # revoke operations for this application fail, to demonstrate failure handling.
    connector_status: Mapped[str] = mapped_column(
        String(20), default="online", server_default="online", nullable=False
    )

    access_groups: Mapped[list["AccessGroup"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )


class AccessGroup(Base):
    __tablename__ = "access_groups"
    __table_args__ = (
        UniqueConstraint("application_id", "name", name="uq_access_group_app_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    risk_level: Mapped[str] = mapped_column(String(30), default="low", nullable=False)

    application: Mapped["Application"] = relationship(back_populates="access_groups")
    employee_memberships: Mapped[list["EmployeeGroup"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )
    entitlement_links: Mapped[list["GroupEntitlement"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )


class Entitlement(Base):
    __tablename__ = "entitlements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    risk_level: Mapped[str] = mapped_column(String(30), default="low", nullable=False)

    group_links: Mapped[list["GroupEntitlement"]] = relationship(
        back_populates="entitlement", cascade="all, delete-orphan"
    )


class EmployeeGroup(Base):
    __tablename__ = "employee_groups"
    __table_args__ = (
        UniqueConstraint("employee_id", "group_id", name="uq_employee_group_membership"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("access_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Set when the membership is removed; the row is kept (status="removed") as history.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    employee: Mapped["Employee"] = relationship(  # type: ignore[name-defined]
        back_populates="group_memberships"
    )
    group: Mapped["AccessGroup"] = relationship(back_populates="employee_memberships")


class GroupEntitlement(Base):
    __tablename__ = "group_entitlements"
    __table_args__ = (
        UniqueConstraint("group_id", "entitlement_id", name="uq_group_entitlement"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("access_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entitlement_id: Mapped[int] = mapped_column(
        ForeignKey("entitlements.id", ondelete="CASCADE"), nullable=False, index=True
    )

    group: Mapped["AccessGroup"] = relationship(back_populates="entitlement_links")
    entitlement: Mapped["Entitlement"] = relationship(back_populates="group_links")


class Role(Base):
    """A business role: a named bundle of access groups (deterministic role mapping)."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    group_links: Mapped[list["RoleGroup"]] = relationship(
        back_populates="role", cascade="all, delete-orphan"
    )


class RoleGroup(Base):
    __tablename__ = "role_groups"
    __table_args__ = (UniqueConstraint("role_id", "group_id", name="uq_role_group"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("access_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )

    role: Mapped["Role"] = relationship(back_populates="group_links")
    group: Mapped["AccessGroup"] = relationship()


class DepartmentRole(Base):
    """Roles every active member of a department receives (birthright access)."""

    __tablename__ = "department_roles"
    __table_args__ = (
        UniqueConstraint("department_id", "role_id", name="uq_department_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )


class EmployeeRole(Base):
    """A role assigned directly to an identity (in addition to department roles)."""

    __tablename__ = "employee_roles"
    __table_args__ = (UniqueConstraint("employee_id", "role_id", name="uq_employee_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
