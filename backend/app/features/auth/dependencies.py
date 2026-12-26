from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.auth.services import AuthService


def get_auth_service(
    request: Request, db: AsyncSession = Depends(get_db)
) -> AuthService:
    return AuthService(s3_client=request.app.state.s3_client, db=db)
