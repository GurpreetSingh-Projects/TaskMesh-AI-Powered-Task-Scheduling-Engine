from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.labels.services import LabelsService


def get_labels_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LabelsService:
    return LabelsService(
        s3_client=request.app.state.s3_client,
        db=db,
    )
