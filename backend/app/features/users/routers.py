from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from pydantic import EmailStr

from app.core.dependencies import require_roles
from app.core.utils import extract_headers
from app.features.users.dependencies import get_user_service
from app.features.users.enums import UserRoles
from app.features.users.schemas import (
    UserDeviceCreateRequestSchema,
    UserDeviceReadResponseItemSchema,
    UserDeviceReadResponseSchema,
    UserDeviceUpdateRequestSchema,
    UserEditRequestSchema,
    UserReadResponseSchema,
    UserSettingsCreateRequestSchema,
    UserSettingsEditRequestSchema,
    UserSettingsReadResponseSchema,
)
from app.features.users.services import UserService

user_router = APIRouter(prefix="/users", tags=["Users"])

user_settings_router = APIRouter(prefix="/users/settings", tags=["User Settings"])

user_devices_router = APIRouter(prefix="/users/devices", tags=["User Devices"])


# User Router
@user_router.get(
    "/get",
    response_model=UserReadResponseSchema,
    summary="Gets the user details",
    description="Gets back the current user details",
)
async def get_user(
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    user = await user_service.get_user_details(user_id=user.user_id)

    if user.is_deleted and user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="User not found")

    return user


@user_router.patch(
    "/edit",
    response_model=UserReadResponseSchema,
    summary="Edit user details",
    description="Patch endpoint to edit user details like email, password",
)
async def edit_user(
    email: EmailStr | None = Form(None),
    password: str | None = Form(None),
    full_name: str | None = Form(None),
    profile_img: UploadFile | None = File(None),
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    user_data = UserEditRequestSchema(
        email=email,
        password=password,
        full_name=full_name,
    )

    return await user_service.edit_user(
        user=user,
        user_data=user_data,
        profile_img=profile_img,
    )


# User Settings Router
@user_settings_router.post(
    "",
    response_model=UserSettingsReadResponseSchema,
    summary="Create user settings",
)
async def create_user_settings(
    settings_data: UserSettingsCreateRequestSchema,
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.create_user_settings(
        user=user,
        settings_data=settings_data,
    )


@user_settings_router.get(
    "",
    response_model=UserSettingsReadResponseSchema,
    summary="Get user settings",
)
async def get_user_settings(
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.get_user_settings(user_id=user.user_id)


@user_settings_router.patch(
    "",
    response_model=UserSettingsReadResponseSchema,
    summary="Update user settings",
)
async def update_user_settings(
    settings_data: UserSettingsEditRequestSchema,
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.update_user_settings(
        user=user,
        settings_data=settings_data,
    )


@user_settings_router.patch(
    "/deactivate",
    status_code=204,
    summary="Deactivate user settings",
    description="Admin-only endpoint. Regular users are not authorized to access this endpoint.",
)
async def deactivate_user_settings(
    user=Depends(require_roles([UserRoles.ADMIN])),
    user_service: UserService = Depends(get_user_service),
):
    await user_service.deactivate_user_settings(user=user)


# User Devices Router

# Need this in all api headers
# x-request-id
# x-user-device-id
# x-device-id
# x-battery-level
# x-location

# need to add upsert in this to continue from here


@user_devices_router.post(
    "",
    response_model=UserDeviceReadResponseItemSchema,
    summary="Register the user's device",
)
async def create_user_device(
    request: Request,
    device_data: UserDeviceCreateRequestSchema,
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    metadata = extract_headers(request)
    metadata.pop("request_id", None)
    metadata.pop("user_device_id", None)

    ip_address = request.client.host if request.client else None

    return await user_service.create_user_device(
        device_data=device_data, metadata=metadata, ip_address=ip_address, user=user
    )


@user_devices_router.get(
    "",
    response_model=UserDeviceReadResponseSchema,
    summary="Get the user's registered devices",
)
async def get_user_devices(
    limit: int = Query(5, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.get_user_devices(limit=limit, offset=offset, user=user)


@user_devices_router.patch(
    "",
    response_model=UserDeviceReadResponseItemSchema,
    summary="Update the user's linked device",
    description="Upsert keyed on device_id. Send it on login, push token refresh and permission changes.",
)
async def update_user_device(
    request: Request,
    user_device_id: UUID,
    device_data: UserDeviceUpdateRequestSchema,
    user=Depends(require_roles([UserRoles.ADMIN, UserRoles.USER])),
    user_service: UserService = Depends(get_user_service),
):
    return await user_service.update_user_device(
        user_device_id=user_device_id,
        device_data=device_data,
        ip_address=request.client.host if request.client else None,
        user=user,
    )


@user_devices_router.patch(
    "/{device_id}/deactivate",
    status_code=204,
    summary="Deactivate a user device",
    description="Admin-only endpoint. Regular users are not authorized to access this endpoint.",
)
async def deactivate_user_device(
    device_id: str,
    user=Depends(require_roles([UserRoles.ADMIN])),
    user_service: UserService = Depends(get_user_service),
):
    await user_service.deactivate_user_device(user=user, user_device_id=device_id)
