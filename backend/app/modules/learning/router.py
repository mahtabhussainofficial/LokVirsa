from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.responses import ApiResponse, ResponseMeta
from app.db.session import get_public_db_session
from app.modules.learning.models import DifficultyLevel
from app.modules.learning.schemas import (
    AlphabetLetterResponse,
    LearningCategoryResponse,
    LessonDetailResponse,
    LessonSummaryResponse,
    VocabularyWordDetailResponse,
    VocabularyWordSummaryResponse,
)
from app.modules.learning.service import (
    get_alphabets,
    get_categories,
    get_lesson_detail,
    get_lessons,
    get_word_detail,
    get_words,
)
from app.modules.profiles.models import PunjabiScript

router = APIRouter(prefix="/learning", tags=["learning"])


@router.get(
    "/categories",
    response_model=ApiResponse[list[LearningCategoryResponse]],
    status_code=status.HTTP_200_OK,
    summary="List published learning categories",
)
async def read_learning_categories(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_public_db_session)],
    script: Annotated[PunjabiScript, Query()] = PunjabiScript.SHAHMUKHI,
    difficulty_level: Annotated[DifficultyLevel | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApiResponse[list[LearningCategoryResponse]]:
    """Return paginated published Kids Zone learning categories."""
    items, pagination = await get_categories(
        session,
        script=script,
        difficulty_level=difficulty_level,
        limit=limit,
        offset=offset,
    )
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=items,
        meta=ResponseMeta(request_id=request_id, pagination=pagination),
    )


@router.get(
    "/alphabets",
    response_model=ApiResponse[list[AlphabetLetterResponse]],
    status_code=status.HTTP_200_OK,
    summary="List published Punjabi alphabet letters",
)
async def read_learning_alphabets(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_public_db_session)],
    script: Annotated[PunjabiScript, Query()] = PunjabiScript.SHAHMUKHI,
    category_id: Annotated[UUID | None, Query()] = None,
    difficulty_level: Annotated[DifficultyLevel | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApiResponse[list[AlphabetLetterResponse]]:
    """Return paginated published Punjabi alphabet letters ordered for the requested script."""
    items, pagination = await get_alphabets(
        session,
        script=script,
        category_id=category_id,
        difficulty_level=difficulty_level,
        limit=limit,
        offset=offset,
    )
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=items,
        meta=ResponseMeta(request_id=request_id, pagination=pagination),
    )


@router.get(
    "/words",
    response_model=ApiResponse[list[VocabularyWordSummaryResponse]],
    status_code=status.HTTP_200_OK,
    summary="List published Punjabi vocabulary words",
)
async def read_learning_words(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_public_db_session)],
    script: Annotated[PunjabiScript, Query()] = PunjabiScript.SHAHMUKHI,
    category_id: Annotated[UUID | None, Query()] = None,
    difficulty_level: Annotated[DifficultyLevel | None, Query()] = None,
    starting_letter_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApiResponse[list[VocabularyWordSummaryResponse]]:
    """Return paginated published Punjabi vocabulary words."""
    items, pagination = await get_words(
        session,
        script=script,
        category_id=category_id,
        difficulty_level=difficulty_level,
        starting_letter_id=starting_letter_id,
        limit=limit,
        offset=offset,
    )
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=items,
        meta=ResponseMeta(request_id=request_id, pagination=pagination),
    )


@router.get(
    "/words/{word_id}",
    response_model=ApiResponse[VocabularyWordDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Get published vocabulary word detail",
)
async def read_learning_word_detail(
    request: Request,
    word_id: UUID,
    session: Annotated[AsyncSession, Depends(get_public_db_session)],
    script: Annotated[PunjabiScript, Query()] = PunjabiScript.SHAHMUKHI,
) -> ApiResponse[VocabularyWordDetailResponse]:
    """Return a single published vocabulary word with its published example sentences."""
    detail = await get_word_detail(session, word_id=word_id, script=script)
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=detail,
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/lessons",
    response_model=ApiResponse[list[LessonSummaryResponse]],
    status_code=status.HTTP_200_OK,
    summary="List published structured lessons",
)
async def read_learning_lessons(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_public_db_session)],
    script: Annotated[PunjabiScript, Query()] = PunjabiScript.SHAHMUKHI,
    category_id: Annotated[UUID | None, Query()] = None,
    difficulty_level: Annotated[DifficultyLevel | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApiResponse[list[LessonSummaryResponse]]:
    """Return paginated published Kids Zone structured lessons."""
    items, pagination = await get_lessons(
        session,
        script=script,
        category_id=category_id,
        difficulty_level=difficulty_level,
        limit=limit,
        offset=offset,
    )
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=items,
        meta=ResponseMeta(request_id=request_id, pagination=pagination),
    )


@router.get(
    "/lessons/{lesson_id}",
    response_model=ApiResponse[LessonDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Get published structured lesson detail",
)
async def read_learning_lesson_detail(
    request: Request,
    lesson_id: UUID,
    session: Annotated[AsyncSession, Depends(get_public_db_session)],
    script: Annotated[PunjabiScript, Query()] = PunjabiScript.SHAHMUKHI,
) -> ApiResponse[LessonDetailResponse]:
    """Return a single published lesson with its ordered published steps."""
    detail = await get_lesson_detail(session, lesson_id=lesson_id, script=script)
    request_id = getattr(request.state, "request_id", None)
    return ApiResponse(
        data=detail,
        meta=ResponseMeta(request_id=request_id),
    )
