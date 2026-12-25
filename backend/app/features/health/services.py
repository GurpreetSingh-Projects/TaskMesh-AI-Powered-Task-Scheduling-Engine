from fastapi import HTTPException, UploadFile
from loguru import logger
from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession


class HealthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    def awake(self):
        return {"messsage": "TaskMesh - AI Powered Task Scheduling Engine is online"}
