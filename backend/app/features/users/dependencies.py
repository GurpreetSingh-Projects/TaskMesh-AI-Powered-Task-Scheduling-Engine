from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.users.services import UserService


def get_user_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> UserService:
    return UserService(
        s3_client=request.app.state.s3_client,
        db=db,
    )
