from types import SimpleNamespace
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from loguru import logger
from sqlalchemy import func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.redis import delete_cache, delete_cache_pattern, get_cache, set_cache
from app.features.activity.enums import ActivityEntityType, UserActivityType
from app.features.activity.schemas import UserActivityCreateRequestSchema
from app.features.activity.services import ActivityService
from app.features.labels.enums import LabelOwner
from app.features.labels.models import LabelMapping, Labels
from app.features.labels.schemas import (
    GetLabelsSchema,
    LabelCreateSchema,
    LabelResponseSchema,
)
from app.features.storage.enums import FileStorageEntity
from app.features.storage.services import StorageService
from app.features.users.models import Users

LABELS_CACHE_KEY = "labels:user"


class LabelsService:
    def __init__(self, s3_client, db: AsyncSession):
        self.db = db
        self.storage_service = StorageService(s3_client=s3_client, db=db)
        self.activity_service = ActivityService(db)

    async def create_label(
        self,
        user: Users,
        label_data: LabelCreateSchema,
        label_img: UploadFile | None = None,
    ):
        cache_key = f"{LABELS_CACHE_KEY}:{user.user_id}"

        file_record = None
        label_id = uuid4()

        if label_data is not None:
            label_data = label_data.model_dump(exclude_unset=True, exclude_none=True)

        entity_type = label_data.pop("entity_type", None)
        entity_id = label_data.pop("entity_id", None)

        if label_img is not None:
            file_record = await self.storage_service.upload_file(
                user=user,
                file=label_img,
                entity_type=FileStorageEntity.LABEL,
                entity_id=str(label_id),
            )
            label_data["file_storage_id"] = str(file_record["item"].file_storage_id)

        label_data["label_id"] = label_id
        label_data["ownership"] = user.role
        label_data["user_id"] = user.user_id

        label_insert_query = insert(Labels).values(**label_data).returning(Labels)

        try:
            label_response = (
                await self.db.execute(label_insert_query)
            ).scalar_one_or_none()

            if entity_id is not None and entity_type is not None:
                label_mapping_insert = (
                    insert(LabelMapping)
                    .values(
                        label_id=label_id,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        created_by=user.user_id,
                        updated_by=user.user_id,
                    )
                    .returning(LabelMapping)
                )

                label_mapping_response = (
                    await self.db.execute(label_mapping_insert)
                ).scalar_one_or_none()

                await self.activity_service.record_activity(
                    activity_data=UserActivityCreateRequestSchema(
                        activity_type=UserActivityType.LABEL_ADDED,
                        entity_type=ActivityEntityType.LABELS,
                        entity_id=label_id,
                    ),
                    user=user,
                )

        except HTTPException:
            await self.db.rollback()
            raise

        except IntegrityError as e:
            await self.db.rollback()
            logger.warning(
                "Integrity error on label create | label_id={} user_id={} | {}",
                label_id,
                user.user_id,
                e.orig,
            )
            raise HTTPException(
                status_code=409, detail="Duplicate label detected, addition cancelled!"
            )

        except Exception:
            await self.db.rollback()
            logger.exception(
                "Label create failed | label_id={} user_id={}", label_id, user.user_id
            )
            raise

        self.db.expunge(label_response)
        if label_response.file_storage_id:
            file_details = await self.storage_service.get_file_details(
                file_storage_id=label_response.file_storage_id,
                entity_type=FileStorageEntity.LABEL,
            )

            label_response.image_url = file_details.download_url
        else:
            label_response.image_url = None

        await delete_cache(cache_key)

        await self.db.commit()

        logger.debug("Label created | label_id={} user_id={}", label_id, user.user_id)

        return label_response

    async def get_labels(self, user: Users, limit: int = 20):
        cache_key = f"{LABELS_CACHE_KEY}:{user.user_id}:limit:{limit}"

        cached_data = await get_cache(cache_key=cache_key)

        if cached_data is not None:
            return SimpleNamespace(**cached_data)

        query = (
            select(Labels)
            .where(
                Labels.is_deleted.is_(False),
                or_(
                    Labels.user_id == user.user_id,
                    Labels.ownership.in_([LabelOwner.ADMIN, LabelOwner.SYSTEM]),
                ),
            )
            .limit(limit)
        )

        count_query = select(func.count(Labels.label_id)).where(
            Labels.is_deleted.is_(False),
            or_(
                Labels.user_id == user.user_id,
                Labels.ownership.in_([LabelOwner.ADMIN, LabelOwner.SYSTEM]),
            ),
        )

        labels = (await self.db.execute(query)).scalars().all()
        total = (await self.db.execute(count_query)).scalar_one()

        for label in labels:
            if label.file_storage_id:
                file_details = await self.storage_service.get_file_details(
                    file_storage_id=label.file_storage_id,
                    entity_type=FileStorageEntity.LABEL,
                )
                label.image_url = file_details.download_url
            else:
                label.image_url = None

            self.db.expunge(label)

        response = {"items": labels, "total": total}

        response = GetLabelsSchema.model_validate(response).model_dump()

        await set_cache(
            cache_key=cache_key,
            data=response,
            ttl=settings.ASSET_TOKEN_EXPIRY_SECONDS,
        )

        return SimpleNamespace(**response)

    async def get_label(self, user: Users, label_id: UUID):
        cache_key = f"labels:{label_id}"

        cached_data = await get_cache(cache_key)

        try:
            if cached_data is not None:
                return SimpleNamespace(**cached_data)

            query = (
                select(Labels)
                .where(
                    Labels.label_id == label_id,
                    Labels.is_deleted.is_(False),
                    or_(
                        Labels.user_id == user.user_id,
                        Labels.ownership.in_([LabelOwner.ADMIN, LabelOwner.SYSTEM]),
                    ),
                )
                .limit(1)
            )

            label = (await self.db.execute(query)).scalar_one_or_none()

            if label is None:
                logger.warning(
                    "Label not found | user_id={} label_id={}",
                    user.user_id,
                    label_id,
                )
                raise HTTPException(status_code=404, detail="Label not found")

            if label.file_storage_id:
                file_details = await self.storage_service.get_file_details(
                    file_storage_id=label.file_storage_id,
                    entity_type=FileStorageEntity.LABEL,
                )
                label.image_url = file_details.download_url
            else:
                label.image_url = None

            label_data = LabelResponseSchema.model_validate(label).model_dump()

            await set_cache(cache_key=cache_key, data=label_data)

            # logger.debug(
            #     "Label retrieved successfully | user_id={} label_id={}",
            #     user.user_id,
            #     label_id,
            # )

            return label

        except HTTPException:
            raise

        except Exception:
            logger.exception(
                "Failed to retrieve label | user_id={} label_id={}",
                user.user_id,
                label_id,
            )
            raise

    # Unused function for updating label, implementation pending due to other p0 tasks
    async def update_label(self, user: Users, label_id: UUID, label_data):
        pass
