from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import Form, UploadFile
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.features.users.enums import PermissionStatus


# User Schemas
class UserLoginRequestSchema(BaseModel):
    email: EmailStr
    password: str


class UserSettingsReadResponseSchema(BaseModel):
    user_settings_id: UUID
    needs_reminders: bool | None
    timezone: str | None
    notification_enabled: bool | None
    preferred_lang: list[str] | None
    available_lang: list[str] | None
    theme: str | None
    supported_media_types: list[str] | None
    max_media_size: int | None
    max_image_width: int | None
    image_conversion_format: str | None
    image_quality: float | None
    created_by: UUID | None
    updated_by: UUID | None
    created_at: datetime | None
    updated_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class UserReadResponseSchema(BaseModel):
    user_id: UUID
    full_name: str | None = None
    email: EmailStr
    profile_img: str | UUID | None = None
    role: str
    is_onboarding_completed: bool
    is_profile_completed: bool
    created_by: UUID | None = None
    updated_by: UUID | None = None
    created_at: datetime
    updated_at: datetime
    user_settings: UserSettingsReadResponseSchema

    model_config = ConfigDict(from_attributes=True)


class UserLoginResponseSchema(BaseModel):
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str
    refresh_token_expires_at: datetime
    token_type: str
    user: UserReadResponseSchema

    model_config = ConfigDict(from_attributes=True)


class UserRegisterResponseSchema(UserLoginResponseSchema):
    pass


# User Settings Schemas
class UserEditRequestSchema(BaseModel):
    email: EmailStr | None = None
    password: str | None = None
    full_name: str | None = None


class UserSettingsCreateRequestSchema(BaseModel):
    needs_reminders: bool | None = None
    timezone: str | None = None
    notification_enabled: bool | None = None
    preferred_lang: list[str] | None = None
    theme: str | None = None


class UserSettingsEditRequestSchema(UserSettingsCreateRequestSchema):
    pass


# User Devices Schemas
class UserDeviceBaseSchema(BaseModel):
    location: dict[str, Any] | None = None
    platform: str | None = None
    device_name: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    device_type: str | None = None
    os_version: str | None = None
    brand: str | None = None
    product_name: str | None = None
    os_name: str | None = None
    ram_total_mb: int | None = None
    total_storage_mb: int | None = None
    available_storage_mb: int | None = None
    max_memory_mb: int | None = None
    locale: str | None = None
    timezone: str | None = None
    region: str | None = None
    currency: str | None = None
    battery_level: int | None = None
    battery_state: str | None = None
    app_version: str | None = None
    app_build: str | None = None
    app_install_id: str | None = None
    application_id: str | None = None
    camera_permission: PermissionStatus | None = None
    microphone_permission: PermissionStatus | None = None
    location_permission: PermissionStatus | None = None
    contacts_permission: PermissionStatus | None = None
    notification_permission: PermissionStatus | None = None
    photos_permission: PermissionStatus | None = None
    calendar_permission: PermissionStatus | None = None
    push_token_updated_at: datetime | None = None
    last_seen_at: datetime | None = None


class UserDeviceCreateRequestSchema(UserDeviceBaseSchema):
    model_config = ConfigDict(extra="forbid")

    device_id: str
    push_token: str | None = Field(None, max_length=512)


class UserDeviceReadResponseItemSchema(UserDeviceBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    user_device_id: UUID
    device_id: str
    user_id: UUID | None
    ip_address: str | None
    created_by: UUID | None
    updated_by: UUID | None
    created_at: datetime | None
    updated_at: datetime | None


class UserDeviceUpdateRequestSchema(UserDeviceBaseSchema):
    model_config = ConfigDict(extra="forbid")

    device_id: str | None = None
    ip_address: str | None = None
    push_token: str | None = Field(None, max_length=512)


class UserDeviceReadResponseSchema(BaseModel):
    items: list[UserDeviceReadResponseItemSchema]
    limit: int
    offset: int
    has_more: bool
    total_tasks: int
    page: int
    total_pages: int
