from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.features.onboarding.services import OnboardingService


def get_onboarding_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> OnboardingService:
    return OnboardingService(
        s3_client=request.app.state.s3_client,
        db=db,
    )
