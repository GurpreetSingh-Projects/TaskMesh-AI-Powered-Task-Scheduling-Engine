import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base
from app.features.users.enums import PermissionStatus, UserRoles


class Users(Base):
    __tablename__ = "users"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=uuid.uuid4,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(100), nullable=True)
    email: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    profile_img: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    hashed_pswd: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRoles] = mapped_column(
        SAEnum(UserRoles, name="user_role", native_enum=True),
        default=UserRoles.USER,
        server_default="USER",
    )
    is_profile_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    is_onboarding_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    updated_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, default=0)


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        Index(
            "unique_master_row",
            text("(user_id IS NULL)"),
            unique=True,
            postgresql_where=text("user_id IS NULL"),
        ),
    )

    user_settings_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=uuid.uuid4,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), unique=True, nullable=True
    )
    needs_reminders: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    timezone: Mapped[str] = mapped_column(
        String(255), default="Asia/Kolkata", nullable=True
    )
    notification_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=True
    )
    preferred_lang: Mapped[list] = mapped_column(JSON, default=["en"])
    available_lang: Mapped[list] = mapped_column(JSON, default=["en"])
    theme: Mapped[str] = mapped_column(String(25), default="light")
    supported_media_types: Mapped[list] = mapped_column(
        JSON, default=["image/jpeg", "image/png", "image/webp"]
    )
    max_media_size: Mapped[int] = mapped_column(
        Integer,
        default=5120,
        server_default=text("5120"),
        nullable=True,
    )
    max_image_width: Mapped[int] = mapped_column(
        Integer, default=720, server_default=text("720"), nullable=True
    )
    image_conversion_format: Mapped[str] = mapped_column(
        String(10), default="webp", server_default=text("'webp'"), nullable=True
    )
    image_quality: Mapped[float] = mapped_column(
        Float, default=0.75, server_default=text("0.75"), nullable=True
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    updated_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )


class UserDevices(Base):
    __tablename__ = "user_devices"

    user_device_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=uuid.uuid4,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )

    device_id: Mapped[str] = mapped_column(String(64), index=True, unique=True)
    location: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str] = mapped_column(String(64))
    platform: Mapped[str] = mapped_column(String(64))
    device_name: Mapped[str | None] = mapped_column(String(128))
    manufacturer: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    device_type: Mapped[str | None] = mapped_column(String(16))
    os_version: Mapped[str | None] = mapped_column(String(32))
    brand: Mapped[str | None] = mapped_column(String(64))
    product_name: Mapped[str | None] = mapped_column(String(64))
    os_name: Mapped[str | None] = mapped_column(String(32))
    ram_total_mb: Mapped[int | None] = mapped_column(Integer)
    total_storage_mb: Mapped[int | None] = mapped_column(Integer)
    available_storage_mb: Mapped[int | None] = mapped_column(Integer)
    max_memory_mb: Mapped[int | None] = mapped_column(Integer)
    locale: Mapped[str | None] = mapped_column(String(16))
    timezone: Mapped[str | None] = mapped_column(String(64))
    region: Mapped[str | None] = mapped_column(String(64))
    currency: Mapped[str | None] = mapped_column(String(8))
    battery_level: Mapped[float | None] = mapped_column(Float)
    battery_state: Mapped[str | None] = mapped_column(String(16))
    app_version: Mapped[str | None] = mapped_column(String(32))
    app_build: Mapped[str | None] = mapped_column(String(32))
    app_install_id: Mapped[str | None] = mapped_column(String(64))
    application_id: Mapped[str | None] = mapped_column(String(128))
    camera_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    microphone_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    location_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    contacts_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    notification_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    photos_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    calendar_permission: Mapped[PermissionStatus | None] = mapped_column(String(16))
    push_token: Mapped[str | None] = mapped_column(String(512), unique=True)
    push_token_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    updated_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )
