"""ORM-модели предметной области: оборудование, данные, утилизация, роли."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.timeutil import utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    equipment: Mapped[list["Equipment"]] = relationship(back_populates="owner")


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    location: Mapped[str] = mapped_column(String(160), default="")

    equipment: Mapped[list["Equipment"]] = relationship(back_populates="department")


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inv_number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(32), index=True)
    manufacturer: Mapped[str] = mapped_column(String(120), default="")
    model: Mapped[str] = mapped_column(String(120), default="")
    serial_number: Mapped[str] = mapped_column(String(120), default="")
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    commissioned_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="in_use", index=True)
    condition_score: Mapped[int] = mapped_column(Integer, default=3)  # 1 отлично … 5 неудовлетворительно
    criticality: Mapped[int] = mapped_column(Integer, default=3)      # 1 низкая … 5 высокая
    power_w: Mapped[float] = mapped_column(Float, default=0.0)
    weight_kg: Mapped[float] = mapped_column(Float, default=0.0)
    purchase_cost: Mapped[float] = mapped_column(Float, default=0.0)
    residual_value: Mapped[float] = mapped_column(Float, default=0.0)
    repair_cost_last_year: Mapped[float] = mapped_column(Float, default=0.0)
    location: Mapped[str] = mapped_column(String(160), default="")
    last_inventory_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    checksum: Mapped[str] = mapped_column(String(64), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    department: Mapped[Department | None] = relationship(back_populates="equipment")
    owner: Mapped[User | None] = relationship(back_populates="equipment")
    data_assets: Mapped[list["DataAsset"]] = relationship(back_populates="equipment",
                                                          cascade="all, delete-orphan")
    disposal_plans: Mapped[list["DisposalPlan"]] = relationship(back_populates="equipment",
                                                                cascade="all, delete-orphan")


class DataAsset(Base):
    __tablename__ = "data_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    data_type: Mapped[str] = mapped_column(String(32), index=True)
    volume_gb: Mapped[float] = mapped_column(Float, default=0.0)
    owner: Mapped[str] = mapped_column(String(160), default="")
    created_at_date: Mapped[date | None] = mapped_column("created_at_date", Date, nullable=True)
    last_access_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    retention_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    checksum: Mapped[str] = mapped_column(String(64), default="", index=True)
    copies_count: Mapped[int] = mapped_column(Integer, default=1)
    version: Mapped[int] = mapped_column(Integer, default=1)
    quality_issues: Mapped[int] = mapped_column(Integer, default=0)
    is_backup: Mapped[bool] = mapped_column(Boolean, default=False)
    is_derived: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    equipment: Mapped[Equipment] = relationship(back_populates="data_assets")
    versions: Mapped[list["DataAssetVersion"]] = relationship(
        back_populates="asset", cascade="all, delete-orphan",
        order_by="DataAssetVersion.version")


class DataAssetVersion(Base):
    """Снимок предыдущей версии объекта данных для истории изменений."""
    __tablename__ = "data_asset_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("data_assets.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(180))
    volume_gb: Mapped[float] = mapped_column(Float, default=0.0)
    owner: Mapped[str] = mapped_column(String(160), default="")
    checksum: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    asset: Mapped[DataAsset] = relationship(back_populates="versions")


class DisposalPlan(Base):
    __tablename__ = "disposal_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), index=True)
    method: Mapped[str] = mapped_column(String(32))
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    rationale: Mapped[str] = mapped_column(Text, default="")
    cost_estimate: Mapped[float] = mapped_column(Float, default=0.0)
    revenue_estimate: Mapped[float] = mapped_column(Float, default=0.0)
    co2_avoided_kg: Mapped[float] = mapped_column(Float, default=0.0)
    data_sanitization_required: Mapped[bool] = mapped_column(Boolean, default=False)
    contractor: Mapped[str] = mapped_column(String(160), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    equipment: Mapped[Equipment] = relationship(back_populates="disposal_plans")
    creator: Mapped[User | None] = relationship(foreign_keys=[created_by])
    approver: Mapped[User | None] = relationship(foreign_keys=[approved_by])


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(String(255), default="")
