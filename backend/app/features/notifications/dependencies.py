from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.notifications.services import Notifications


def get_notifications_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Notifications:
    return Notifications(
        s3_client=request.app.state.s3_client,
        db=db,
    )
