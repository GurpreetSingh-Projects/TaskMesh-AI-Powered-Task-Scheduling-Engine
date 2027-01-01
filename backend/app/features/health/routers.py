from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.core.dependencies import require_roles
from app.features.health.dependencies import get_health_service
from app.features.health.services import HealthService

health_router = APIRouter(prefix="/health", tags=["Health"])


@health_router.get(
    "/awake",
    summary="Health endpoint for checking api availability and server status",
)
def awake(health_service: HealthService = Depends(get_health_service)):
    return health_service.awake()


@health_router.head(
    "/awake",
    include_in_schema=False,
    summary="Health endpoint for checking api availability and server status for uptime robot",
)
def awake(health_service: HealthService = Depends(get_health_service)):
    return health_service.awake()
