from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, UploadFile
from loguru import logger
from pydantic import EmailStr
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.utils import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.features.activity.enums import ActivityEntityType, UserActivityType
from app.features.activity.schemas import UserActivityCreateRequestSchema
from app.features.activity.services import ActivityService
from app.features.storage.services import StorageService
from app.features.users.enums import UserRoles
from app.features.users.models import Users
from app.features.users.schemas import UserLoginRequestSchema, UserReadResponseSchema
from app.features.users.services import UserService


class AuthService:
    def __init__(self, s3_client, db: AsyncSession):
        self.db = db
        self.user_service = UserService(s3_client=s3_client, db=db)
        self.storage_service = StorageService(s3_client=s3_client, db=db)
        self.activity_service = ActivityService(db)

    async def create_user(
        self, email: EmailStr, password: str, profile_img: UploadFile | None
    ):
        user = await self.user_service.get_user_details(email=email, silent_mode=True)

        if user:
            if not user.is_deleted and user.deleted_at is None:
                raise HTTPException(
                    status_code=409,
                    detail="User with this email already exists, please try logging in",
                )
            raise HTTPException(
                status_code=410,
                detail="This user was deleted, please try reactivating your account",
            )

        user_id = uuid4()

        insert_query = insert(Users).values(
            user_id=user_id,
            email=email,
            hashed_pswd=hash_password(password),
            profile_img=None,
            role=UserRoles.USER,
            is_deleted=False,
            deleted_at=None,
        )

        insert_query = insert_query.on_conflict_do_nothing(
            index_elements=[Users.email],
        ).returning(Users)

        try:
            user = (await self.db.execute(insert_query)).scalar_one_or_none()

            if user is None:
                await self.db.rollback()
                raise HTTPException(
                    status_code=409, detail="User with this email already exists"
                )

            if profile_img:
                file_record = await self.user_service.edit_user(
                    user=user, profile_img=profile_img
                )

            access_token = create_access_token(user_id)
            refresh_token = create_refresh_token(user_id)

            await self.activity_service.record_activity(
                activity_data=UserActivityCreateRequestSchema(
                    activity_type=UserActivityType.PROFILE_CREATED,
                    entity_type=ActivityEntityType.USERS,
                    entity_id=user_id,
                ),
                user=user,
            )

            user.user_settings = await self.user_service.get_user_settings(
                user_id=user_id
            )
            await self.db.commit()

            return {
                "message": "User created successfully",
                "user": user,
                "access_token": access_token,
                "access_token_expires_at": datetime.now(timezone.utc)
                + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
                "refresh_token": refresh_token,
                "user_settings": "",
                "refresh_token_expires_at": datetime.now(timezone.utc)
                + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
                "token_type": "bearer",
            }

        except Exception:
            await self.db.rollback()
            raise
        except Exception as e:
            await self.db.rollback()
            raise HTTPException(
                status_code=500, detail="Something went wrong while creating the user"
            )

    # async def get_current_user(self, token: str = Depends(oauth2_scheme)):
    #     payload = decode_token(token)
    #     if not payload or not payload.sub:
    #         raise HTTPException(status_code=401, detail="Invalid or expired token")

    #     user = await self.user_service.get_user_details(user_id= UUID(payload.sub))
    #     return user

    async def require_roles(self, allowed_roles: list[UserRoles], token: str):
        payload = decode_token(token)
        if not payload or not payload.sub:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        current_user = await self.user_service.get_user_details(
            user_id=UUID(payload.sub)
        )

        if current_user.role not in allowed_roles:
            logger.warning(
                "403 forbidden: user_id={} role={} allowed={}",
                current_user.user_id,
                current_user.role,
                [role.value for role in allowed_roles],
            )
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to perform this action.",
            )

        return current_user

    async def login_user(self, user_details: UserLoginRequestSchema):
        user = await self.user_service.get_user_details(user_details.email)

        if user.is_deleted and user.deleted_at is not None:
            raise HTTPException(
                status_code=410,
                detail="This user was deleted, please try reactivating your account",
            )

        if not user.is_deleted and not verify_password(
            user_details.password, user.hashed_pswd
        ):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        user_data = UserReadResponseSchema.model_validate(user)

        return {
            "message": "User logged in successfully",
            "user": user_data,
            "access_token": create_access_token(user.user_id),
            "access_token_expires_at": datetime.now(timezone.utc)
            + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            "refresh_token": create_refresh_token(user.user_id),
            "refresh_token_expires_at": datetime.now(timezone.utc)
            + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            "token_type": "bearer",
        }

    async def refresh_token(self, refresh_token: str):
        result = decode_token(refresh_token)
        print(f"Decoded token: {result, type(result)}")  # Debugging line
        if result.sub is None:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        user = await self.user_service.get_user_details(user_id=UUID(result.sub))
        return {
            "message": "User token refreshed successfully",
            "user": user,
            "user_settings": "",
            "access_token": create_access_token(user.user_id),
            "access_token_expires_at": datetime.now(timezone.utc)
            + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
            "refresh_token": refresh_token,
            "refresh_token_expires_at": datetime.now(timezone.utc)
            + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            "token_type": "bearer",
        }

    async def reactivate_user(self, user_details: UserLoginRequestSchema):
        user = await self.user_service.get_user_details(
            user_details.email, silent_mode=True
        )

        if not user:
            raise HTTPException(
                status_code=404, detail="User not found, please create a new account"
            )

        if not user.is_deleted and user.deleted_at is None:
            raise HTTPException(
                status_code=409, detail="Existing user, please try logging in "
            )

        reactivate_query = (
            update(Users)
            .where(Users.user_id == user.user_id)
            .values(is_deleted=False, deleted_at=None, updated_by=user.user_id)
            .returning(Users)
        )

        try:
            response = (await self.db.execute(reactivate_query)).scalar_one_or_none()
            if response is None:
                raise HTTPException(
                    status_code=400, detail="No task found with the given id"
                )
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"An error occurred while updating task: {str(e)}",
            )

        await self.db.commit()
        return
