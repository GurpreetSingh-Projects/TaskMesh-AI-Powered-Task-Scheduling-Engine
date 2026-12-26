from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.storage.services import StorageService


def get_storage_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> StorageService:
    return StorageService(
        s3_client=request.app.state.s3_client,
        db=db,
    )
