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
    device_id: str
    location: dict[str, Any] | None = None
    platform: str
    device_name: str | None
    manufacturer: str | None
    model: str | None
    device_type: str | None
    os_version: str | None
    brand: str | None
    product_name: str | None
    os_name: str | None
    ram_total_mb: int | None
    total_storage_mb: int | None
    available_storage_mb: int | None
    max_memory_mb: int | None
    locale: str | None
    timezone: str | None
    region: str | None
    currency: str | None
    battery_level: int | None
    battery_state: str | None
    app_version: str | None
    app_build: str | None
    app_install_id: str | None
    application_id: str | None
    camera_permission: PermissionStatus | None
    microphone_permission: PermissionStatus | None
    location_permission: PermissionStatus | None
    contacts_permission: PermissionStatus | None
    notification_permission: PermissionStatus | None
    photos_permission: PermissionStatus | None
    calendar_permission: PermissionStatus | None
    push_token_updated_at: datetime | None
    last_seen_at: datetime | None


class UserDeviceCreateRequestSchema(UserDeviceBaseSchema):
    model_config = ConfigDict(extra="forbid")

    push_token: str | None = Field(None, max_length=512)


class UserDeviceReadResponseItemSchema(UserDeviceBaseSchema):
    user_device_id: UUID
    user_id: UUID | None
    ip_address: str | None
    created_by: UUID | None
    updated_by: UUID | None
    created_at: datetime | None
    updated_at: datetime | None


class UserDeviceUpdateRequestSchema(UserDeviceBaseSchema):
    model_config = ConfigDict(extra="forbid")

    ip_address: str | None
    push_token: str | None = Field(None, max_length=512)


class UserDeviceReadResponseSchema(BaseModel):
    items: list[UserDeviceReadResponseItemSchema]
    limit: int
    offset: int
    has_more: bool
    total_tasks: int
    page: int
    total_pages: int
