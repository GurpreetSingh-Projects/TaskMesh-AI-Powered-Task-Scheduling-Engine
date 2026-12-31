import hashlib
import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, UploadFile
from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.features.storage.enums import FileStorageEntity
from app.features.storage.models import FileStorage


class StorageService:
    def __init__(self, s3_client, db: AsyncSession):
        self.db = db
        self.s3 = s3_client
        self.bucket = settings.B2_BUCKET_NAME

    async def upload_file(
        self,
        user,
        file: UploadFile,
        entity_type: FileStorageEntity,
        entity_id: str,
    ) -> dict:
        if file.content_type not in settings.ALLOWED_CONTENT_TYPES:
            logger.opt(depth=1).warning(
                "File upload rejected | reason=unsupported_content_type "
                "filename={} content_type={} user_id={}",
                file.filename,
                file.content_type,
                user.user_id,
            )
            raise HTTPException(
                status_code=400,
                detail=(
                    "Unsupported file type. "
                    f"Supported file formats: {', '.join(settings.ALLOWED_CONTENT_TYPES)}"
                ),
            )

        try:
            file_bytes = await file.read()
        except Exception as e:
            logger.opt(exception=True, depth=1).error(
                "File read failed | error={} filename={} user_id={}",
                type(e).__name__,
                file.filename,
                user.user_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Failed to read uploaded file",
            )

        if len(file_bytes) > settings.MAX_FILE_SIZE:
            logger.opt(depth=1).warning(
                "File upload rejected | reason=file_too_large "
                "filename={} size={} max_size={} user_id={}",
                file.filename,
                len(file_bytes),
                settings.MAX_FILE_SIZE,
                user.user_id,
            )
            raise HTTPException(
                status_code=400,
                detail="File too large",
            )

        checksum = hashlib.new(
            settings.FILE_HASH_ALGORITHM,
            file_bytes,
        ).hexdigest()

        existing_file_query = (
            select(FileStorage).where(FileStorage.checksum == checksum).limit(1)
        )

        try:
            existing_file = (
                await self.db.execute(existing_file_query)
            ).scalar_one_or_none()

        except Exception as e:
            logger.opt(exception=True, depth=1).error(
                "File checksum lookup failed | error={} checksum={} user_id={}",
                type(e).__name__,
                checksum,
                user.user_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Failed to verify existing file",
            )

        if existing_file:
            storage_key = existing_file.storage_key

            logger.opt(depth=1).debug(
                "Existing file reused | storage_key={} checksum={} user_id={}",
                storage_key,
                checksum,
                user.user_id,
            )

        else:
            storage_key = str(uuid.uuid4())

            try:
                await self.s3.put_object(
                    Bucket=self.bucket,
                    Key=storage_key,
                    Body=file_bytes,
                    ContentType=file.content_type,
                )

                # logger.opt(depth=1).debug(
                #     "File uploaded to storage successfully | storage_key={} "
                #     "filename={} size={} user_id={}",
                #     storage_key,
                #     file.filename,
                #     len(file_bytes),
                #     user.user_id,
                # )

            except Exception as e:
                logger.opt(exception=True, depth=1).error(
                    "Storage upload failed | error={} storage_key={} "
                    "filename={} user_id={}",
                    type(e).__name__,
                    storage_key,
                    file.filename,
                    user.user_id,
                )
                raise HTTPException(
                    status_code=502,
                    detail=f"File upload failed: {str(e)}",
                )

        insert_query = (
            insert(FileStorage)
            .values(
                user_id=user.user_id,
                name=file.filename,
                size=len(file_bytes),
                type=file.content_type,
                entity_id=entity_id,
                entity_type=entity_type,
                storage_key=storage_key,
                bucket_name=self.bucket,
                checksum_type=settings.FILE_HASH_ALGORITHM.upper(),
                checksum=checksum,
                created_by=user.user_id,
                updated_by=user.user_id,
            )
            .returning(FileStorage)
        )

        try:
            file_record = (await self.db.execute(insert_query)).scalar_one()

            await self.db.commit()

            # logger.opt(depth=1).debug(
            #     "File record created successfully | file_storage_id={} "
            #     "storage_key={} entity_type={} entity_id={} user_id={}",
            #     file_record.file_storage_id,
            #     storage_key,
            #     entity_type,
            #     entity_id,
            #     user.user_id,
            # )

            return {
                "item": file_record,
                "detail": "File uploaded successfully",
            }

        except Exception as e:
            await self.db.rollback()

            logger.opt(exception=True, depth=1).error(
                "File database insertion failed | error={} "
                "storage_key={} filename={} user_id={}",
                type(e).__name__,
                storage_key,
                file.filename,
                user.user_id,
            )

            raise HTTPException(
                status_code=500,
                detail="Failed to save file details",
            )

    async def get_file_details(
        self,
        file_storage_id: str,
        entity_type: FileStorageEntity | None = None,
    ) -> FileStorage:

        entity_type = entity_type or FileStorageEntity.OTHER

        query = select(FileStorage).where(
            FileStorage.file_storage_id == file_storage_id,
            FileStorage.entity_type == entity_type,
            FileStorage.is_deleted.is_(False),
            FileStorage.deleted_at.is_(None),
        )

        try:
            file = (await self.db.execute(query)).scalar_one_or_none()

            if file is None:
                logger.opt(depth=1).warning(
                    "File lookup failed | reason=file_not_found "
                    "file_storage_id={} entity_type={}",
                    file_storage_id,
                    entity_type,
                )
                raise HTTPException(
                    status_code=404,
                    detail="File not found",
                )

            file.download_url = await self.get_signed_asset_url(file.storage_key)

            # logger.opt(depth=1).debug(
            #     "File details retrieved successfully | file_storage_id={} "
            #     "entity_type={}",
            #     file_storage_id,
            #     entity_type,
            # )

            return file

        except HTTPException:
            raise

        except Exception as e:
            logger.opt(exception=True, depth=1).error(
                "File details retrieval failed | error={} file_storage_id={}",
                type(e).__name__,
                file_storage_id,
            )
            raise

    async def deactivate_file(
        self,
        file_storage_id: UUID,
        user,
    ) -> None:

        deactivate_query = (
            update(FileStorage)
            .where(
                FileStorage.file_storage_id == file_storage_id,
                FileStorage.is_deleted.is_(False),
            )
            .values(
                is_deleted=True,
                deleted_at=datetime.now(timezone.utc),
                updated_by=user.user_id,
            )
            .returning(FileStorage)
        )

        try:
            response = (await self.db.execute(deactivate_query)).scalar_one_or_none()

            if response is None:
                logger.opt(depth=1).warning(
                    "File deactivation failed | reason=file_not_found "
                    "file_storage_id={} user_id={}",
                    file_storage_id,
                    user.user_id,
                )
                raise HTTPException(
                    status_code=404,
                    detail="No file found with the given id",
                )

            await self.db.commit()

            # logger.opt(depth=1).debug(
            #     "File deactivated successfully | file_storage_id={} user_id={}",
            #     file_storage_id,
            #     user.user_id,
            # )

        except HTTPException:
            await self.db.rollback()
            raise

        except Exception as e:
            await self.db.rollback()

            logger.opt(exception=True, depth=1).error(
                "File deactivation failed | error={} file_storage_id={} user_id={}",
                type(e).__name__,
                file_storage_id,
                user.user_id,
            )

            raise HTTPException(
                status_code=500,
                detail="An error occurred while updating file",
            )

    async def reactivate_file(
        self,
        user,
        file_storage_id: UUID,
    ) -> dict:

        reactivate_query = (
            update(FileStorage)
            .where(
                FileStorage.file_storage_id == file_storage_id,
                FileStorage.is_deleted.is_(True),
            )
            .values(
                is_deleted=False,
                deleted_at=None,
                updated_by=user.user_id,
            )
            .returning(FileStorage)
        )

        try:
            reactivated_file = (
                await self.db.execute(reactivate_query)
            ).scalar_one_or_none()

            if reactivated_file is None:
                logger.opt(depth=1).warning(
                    "File reactivation failed | reason=file_not_found "
                    "file_storage_id={} user_id={}",
                    file_storage_id,
                    user.user_id,
                )
                raise HTTPException(
                    status_code=404,
                    detail="No deleted file found with the given id",
                )

            await self.db.commit()

            # logger.opt(depth=1).debug(
            #     "File reactivated successfully | file_storage_id={} user_id={}",
            #     file_storage_id,
            #     user.user_id,
            # )

            return {
                "item": reactivated_file,
                "detail": "Previously deleted file reactivated",
            }

        except HTTPException:
            await self.db.rollback()
            raise

        except Exception as e:
            await self.db.rollback()

            logger.opt(exception=True, depth=1).error(
                "File reactivation failed | error={} file_storage_id={} user_id={}",
                type(e).__name__,
                file_storage_id,
                user.user_id,
            )

            raise HTTPException(
                status_code=500,
                detail="Failed to reactivate file",
            )

    async def get_signed_asset_url(
        self,
        storage_key: str,
    ) -> str:

        try:
            signed_url = await self.s3.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": storage_key,
                },
                ExpiresIn=settings.ASSET_TOKEN_EXPIRY_SECONDS,
            )

            # logger.opt(depth=1).debug(
            #     "Signed asset URL generated successfully | storage_key={}",
            #     storage_key,
            # )

            return signed_url

        except Exception as e:
            logger.opt(exception=True, depth=1).error(
                "Signed asset URL generation failed | error={} storage_key={}",
                type(e).__name__,
                storage_key,
            )

            raise HTTPException(
                status_code=502,
                detail="Failed to generate file URL",
            )
