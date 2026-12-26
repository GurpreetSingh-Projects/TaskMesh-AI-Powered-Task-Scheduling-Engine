from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.core.dependencies import require_roles
from app.features.health.dependencies import get_health_service
from app.features.health.services import HealthService

health_router = APIRouter(prefix="/health", tags=["Health"])


@health_router.api_route(
    "/awake",
    summary="Health endpoint for checking api availability and server status",
    methods=["GET", "HEAD"],
)
def awake(health_service: HealthService = Depends(get_health_service)):
    return health_service.awake()
