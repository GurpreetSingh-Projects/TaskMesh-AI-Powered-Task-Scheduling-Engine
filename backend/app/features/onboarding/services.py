import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

from fastapi import HTTPException
from loguru import logger
from sqlalchemy import and_, asc, bindparam, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.redis import delete_cache, delete_cache_pattern, get_cache, set_cache
from app.features.onboarding.models import (
    OnboardingQuestionnaire,
    OnboardingQuestionnaireResponse,
)
from app.features.onboarding.schemas import (
    OnboardingQuestionnaireEditRequestSchema,
    OnboardingQuestionnaireItemRequestSchema,
    OnboardingQuestionnaireReadResponseSchema,
    OnboardingQuestionnaireRequestSchema,
    OnboardingResponsesSchema,
)
from app.features.storage.models import FileStorage, FileStorageEntity
from app.features.storage.services import StorageService
from app.features.users.models import Users
from app.features.users.services import UserService

ONBOARDING_QUESTIONS_CACHE_KEY = "onboarding:questions"
ONBOARDING_QUESTIONS_RESPONSES_CACHE_KEY = "onboarding:questions:responses"


class OnboardingService:
    def __init__(
        self,
        s3_client,
        db: AsyncSession,
    ):
        self.db = db
        self.user_service = UserService(s3_client=s3_client, db=db)
        self.storage_service = StorageService(s3_client=s3_client, db=db)

    async def add_onboarding_questions(
        self,
        user: Users,
        onboarding_questions: list[OnboardingQuestionnaireRequestSchema],
    ):

        if not onboarding_questions:
            raise HTTPException(
                status_code=400, detail="No onboarding questions provided."
            )

        values_list = []
        try:
            now = datetime.now(timezone.utc)

            for question in onboarding_questions:
                if (
                    not question.title
                    or not question.options
                    or not question.question_type
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="Each question must have a title, options, and question type.",
                    )

                values_list.append(
                    {
                        "title": question.title,
                        "description": question.description,
                        "question_type": question.question_type,
                        "options": [
                            option.model_dump(mode="json")
                            for option in question.options
                        ],
                        "is_required": question.is_required,
                        "question_order": question.question_order,
                        "updated_by": user.user_id,
                        "updated_at": now,
                        "created_by": user.user_id,
                        "created_at": now,
                    }
                )

            query = (
                insert(OnboardingQuestionnaire)
                .values(values_list)
                .returning(OnboardingQuestionnaire)
            )

            added_questions = (await self.db.execute(query)).scalars().all()

        except HTTPException:
            await self.db.rollback()
            raise

        except Exception as e:
            await self.db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"An error occurred while adding onboarding questions: {str(e)}",
            )

        await self.db.commit()
        await delete_cache(ONBOARDING_QUESTIONS_CACHE_KEY)

        count_query = select(
            func.count(OnboardingQuestionnaire.onboarding_question_id)
        ).where(
            OnboardingQuestionnaire.status == "ENABLED",
            OnboardingQuestionnaire.is_deleted.is_(False),
        )

        total = (await self.db.execute(count_query)).scalar_one()

        return {"items": added_questions, "total": total}

    async def get_onboarding_questions(self):
        cached_data = await get_cache(ONBOARDING_QUESTIONS_CACHE_KEY)

        if cached_data:
            return SimpleNamespace(**cached_data)

        questions_query = (
            select(OnboardingQuestionnaire)
            .where(
                OnboardingQuestionnaire.status == "ENABLED",
                OnboardingQuestionnaire.is_deleted.is_(False),
            )
            .order_by(asc(OnboardingQuestionnaire.question_order))
            .limit(25)
        )

        questions = (await self.db.execute(questions_query)).scalars().all()

        question_ids = [question.onboarding_question_id for question in questions]

        files_query = (
            select(FileStorage)
            .where(
                FileStorage.entity_type == FileStorageEntity.ONBOARDING_QUESTIONNAIRE,
                FileStorage.entity_id.in_(question_ids),
            )
            .limit(25)
        )

        files = (await self.db.execute(files_query)).scalars().all()

        files = {file.file_storage_id: file for file in files}

        for question in questions:
            for option in question.options:
                option_file_storage_id = option.get("file_storage_id")

                if option_file_storage_id:
                    option_file_storage_id = UUID(option_file_storage_id)

                    file = files.get(option_file_storage_id)

                    if file:
                        image_url = await self.storage_service.get_signed_asset_url(
                            storage_key=file.storage_key
                        )
                        option["image_url"] = image_url

                else:
                    option["image_url"] = None

        count_query = select(
            func.count(OnboardingQuestionnaire.onboarding_question_id)
        ).where(
            OnboardingQuestionnaire.status == "ENABLED",
            OnboardingQuestionnaire.is_deleted.is_(False),
        )

        total = (await self.db.execute(count_query)).scalar_one()

        response = {"items": questions, "total": total}
        response = OnboardingQuestionnaireReadResponseSchema.model_validate(
            response
        ).model_config(mode="json")

        await set_cache(
            cache_key=ONBOARDING_QUESTIONS_CACHE_KEY,
            data=response,
            ttl=settings.ASSET_TOKEN_EXPIRY_SECONDS,
        )

        return response

    async def edit_onboarding_question(
        self,
        question_id: UUID,
        question_data: OnboardingQuestionnaireEditRequestSchema,
        user: Users,
    ):

        updated_question = question_data.model_dump(exclude_unset=True, mode="json")

        if not updated_question:
            raise HTTPException(
                status_code=400, detail="Invalid question data provided"
            )

        updated_question["updated_by"] = user.user_id

        query = (
            update(OnboardingQuestionnaire)
            .where(OnboardingQuestionnaire.onboarding_question_id == question_id)
            .values(**updated_question)
            .returning(OnboardingQuestionnaire)
        )

        try:
            result = (await self.db.execute(query)).scalar_one_or_none()
            if not result:
                raise HTTPException(
                    status_code=404,
                    detail="No onboarding question found for the entered question_id",
                )
            await delete_cache(ONBOARDING_QUESTIONS_CACHE_KEY)
            await self.db.commit()
            return result

        except HTTPException:
            await self.db.rollback()
            raise

        except Exception as e:
            await self.db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"An error occurred while updating onboarding question: {str(e)}",
            )

    async def deactivate_onboarding_question(self, question_id: UUID, user: Users):

        updated_question = {
            "updated_by": user.user_id,
            "is_deleted": True,
            "deleted_at": datetime.now(timezone.utc),
        }

        query = (
            update(OnboardingQuestionnaire)
            .where(OnboardingQuestionnaire.onboarding_question_id == question_id)
            .values(**updated_question)
            .returning(OnboardingQuestionnaire)
        )

        result = (await self.db.execute(query)).scalar_one_or_none()

        if not result:
            raise HTTPException(
                status_code=404,
                detail="No onboarding question found for the entered question_id",
            )
        await self.db.commit()
        await delete_cache(ONBOARDING_QUESTIONS_CACHE_KEY)

        return

    async def add_onboarding_questions_response(
        self,
        onboarding_questions_response: OnboardingQuestionnaireItemRequestSchema,
        user: Users,
    ):
        cache_key = f"{ONBOARDING_QUESTIONS_RESPONSES_CACHE_KEY}:{user.user_id}"

        if user.is_onboarding_completed:
            raise HTTPException(
                status_code=400,
                detail="Onboarding question responses already filled for this user, please try editing your responses!",
            )

        if not onboarding_questions_response.root:
            raise HTTPException(
                status_code=400, detail="No onboarding question responses provided."
            )

        question_ids = set(onboarding_questions_response.root)

        questions_query = select(OnboardingQuestionnaire).where(
            OnboardingQuestionnaire.onboarding_question_id.in_(question_ids)
        )

        questions = (await self.db.execute(questions_query)).scalars().all()

        if not questions:
            raise HTTPException(
                status_code=404, detail="Invalid Question Ids provided."
            )

        questions = {
            question.onboarding_question_id: question for question in questions
        }

        values_list = [
            {
                "onboarding_question_id": onboarding_question_id,
                "user_id": user.user_id,
                "title": questions[onboarding_question_id].title,
                "description": questions[onboarding_question_id].description,
                "question_response": response,
                "created_by": user.user_id,
                "updated_by": user.user_id,
            }
            for onboarding_question_id, response in onboarding_questions_response.root.items()
        ]

        insert_query = (
            insert(OnboardingQuestionnaireResponse)
            .values(values_list)
            .returning(OnboardingQuestionnaireResponse)
        )

        user_update_query = (
            update(Users)
            .where(Users.user_id == user.user_id, Users.is_deleted.is_(False))
            .values(
                is_onboarding_completed=True,
                updated_by=user.user_id,
                updated_at=datetime.now(timezone.utc),
            )
        )

        try:
            onboarding_result = (await self.db.execute(insert_query)).scalars().all()
            user_update_result = await self.db.execute(user_update_query)

        except HTTPException:
            await self.db.rollback()
            raise

        except Exception as e:
            await self.db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"An error occurred while adding onboarding questions: {str(e)}",
            )

        await self.db.commit()
        await delete_cache(cache_key)
        return onboarding_result

    # need to fix the missing property of image_url not being generated which is backend error not cache
    async def get_onboarding_responses(self, user: Users):
        cache_key = f"{ONBOARDING_QUESTIONS_RESPONSES_CACHE_KEY}:{user.user_id}"

        cached_data = await get_cache(cache_key)

        if cached_data is not None:
            return cached_data

        query = (
            select(
                OnboardingQuestionnaireResponse.onboarding_questionnaire_response_id,
                OnboardingQuestionnaireResponse.onboarding_question_id,
                OnboardingQuestionnaireResponse.user_id,
                OnboardingQuestionnaireResponse.question_response,
                OnboardingQuestionnaireResponse.title,
                OnboardingQuestionnaireResponse.description,
                OnboardingQuestionnaire.options,
                OnboardingQuestionnaire.question_type,
                OnboardingQuestionnaire.is_required,
                OnboardingQuestionnaire.question_order,
            )
            .outerjoin(
                OnboardingQuestionnaire,
                OnboardingQuestionnaireResponse.onboarding_question_id
                == OnboardingQuestionnaire.onboarding_question_id,
            )
            .where(OnboardingQuestionnaireResponse.user_id == user.user_id)
            .order_by(OnboardingQuestionnaireResponse.created_at)
            .limit(25)
        )

        responses = (await self.db.execute(query)).mappings().all()

        # logger.info("RESPONSE: {}", response)

        # response = OnboardingResponsesSchema.model_validate(response).model_dump(
        #     mode="json"
        # )

        for response in responses:
            for option in response["options"] or []:
                if option["file_storage_id"] is None:
                    option["image_url"] = None
                    continue

                file_details = await self.storage_service.get_file_details(
                    file_storage_id=option["file_storage_id"],
                    entity_type=FileStorageEntity.ONBOARDING_QUESTIONNAIRE,
                )

                option["image_url"] = file_details.download_url

        await set_cache(
            cache_key=cache_key,
            data=responses,
            ttl=settings.ASSET_TOKEN_EXPIRY_SECONDS,
        )

        return responses

    async def edit_onboarding_responses(
        self,
        edit_questions_response: OnboardingQuestionnaireItemRequestSchema,
        user: Users,
    ):
        cache_key = f"{ONBOARDING_QUESTIONS_RESPONSES_CACHE_KEY}:{user.user_id}"

        if not user.is_onboarding_completed:
            raise HTTPException(
                status_code=400,
                detail="Onboarding question responses not filled for this user, please try add your responses first!",
            )

        if not edit_questions_response.root:
            raise HTTPException(
                status_code=400, detail="No onboarding question responses provided."
            )

        response_ids = set(edit_questions_response.root)

        print("response_ids", response_ids)

        responses_query = select(OnboardingQuestionnaireResponse).where(
            OnboardingQuestionnaireResponse.onboarding_questionnaire_response_id.in_(
                response_ids
            ),
            OnboardingQuestionnaireResponse.user_id == user.user_id,
        )

        responses = (await self.db.execute(responses_query)).scalars().all()

        if not responses:
            raise HTTPException(
                status_code=404, detail="Invalid Response Ids provided."
            )

        values_list = [
            {
                "oqr_id": onboarding_questionnaire_response_id,
                "question_response": question_response,
                "updated_by": user.user_id,
            }
            for onboarding_questionnaire_response_id, question_response in edit_questions_response.root.items()
        ]

        table = OnboardingQuestionnaireResponse.__table__

        update_query = update(table).where(
            table.c.onboarding_questionnaire_response_id == bindparam("oqr_id")
        )

        try:
            (await self.db.execute(update_query, values_list))
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception as e:
            await self.db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"An error occurred while editing onboarding questions: {str(e)}",
            )

        await self.db.commit()
        await delete_cache(cache_key)
        return True
