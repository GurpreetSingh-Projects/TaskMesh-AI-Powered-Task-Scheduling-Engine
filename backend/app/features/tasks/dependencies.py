from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.tasks.services import TaskService


def get_tasks_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TaskService:
    return TaskService(
        s3_client=request.app.state.s3_client,
        db=db,
    )
