from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.learning.lesson_models import LessonStepType
from app.modules.learning.models import DifficultyLevel
from app.modules.profiles.models import PunjabiScript


class CategoryScriptContent(BaseModel):
    """Script-specific title and description for a learning category."""

    model_config = ConfigDict(from_attributes=True)

    script: PunjabiScript
    title: str
    description: str | None


class LearningCategoryResponse(BaseModel):
    """Public Kids Zone learning category response."""

    id: UUID
    slug: str
    difficulty_level: DifficultyLevel
    sort_order: int
    icon_path: str | None
    content: CategoryScriptContent | None


class AlphabetScriptContent(BaseModel):
    """Script-specific character, name, ordering, and pronunciation note."""

    model_config = ConfigDict(from_attributes=True)

    script: PunjabiScript
    character: str
    letter_name: str
    letter_order: int
    pronunciation_note: str | None


class AlphabetLetterResponse(BaseModel):
    """Public Kids Zone alphabet letter response."""

    id: UUID
    category_id: UUID
    ipa: str | None
    difficulty_level: DifficultyLevel
    audio_path: str | None
    image_path: str | None
    content: AlphabetScriptContent | None


class WordScriptContent(BaseModel):
    """Script-specific rendering and starting-letter link for a vocabulary word."""

    model_config = ConfigDict(from_attributes=True)

    script: PunjabiScript
    word_text: str
    starting_letter_id: UUID | None
    pronunciation_note: str | None


class VocabularyWordSummaryResponse(BaseModel):
    """Public Kids Zone vocabulary word summary response."""

    id: UUID
    category_id: UUID
    difficulty_level: DifficultyLevel
    part_of_speech: str | None
    english_meaning: str
    ipa: str | None
    audio_path: str | None
    image_path: str | None
    content: WordScriptContent | None


class ExampleSentenceScriptContent(BaseModel):
    """Script-specific rendering and pronunciation note for an example sentence."""

    model_config = ConfigDict(from_attributes=True)

    script: PunjabiScript
    sentence_text: str
    pronunciation_note: str | None


class ExampleSentenceResponse(BaseModel):
    """Public Kids Zone example sentence response."""

    id: UUID
    difficulty_level: DifficultyLevel
    sort_order: int
    english_translation: str
    audio_path: str | None
    content: ExampleSentenceScriptContent | None


class VocabularyWordDetailResponse(VocabularyWordSummaryResponse):
    """Detailed Kids Zone vocabulary word including published example sentences."""

    example_sentences: list[ExampleSentenceResponse]


class LessonScriptContent(BaseModel):
    """Script-specific title and summary for a Kids Zone lesson."""

    model_config = ConfigDict(from_attributes=True)

    script: PunjabiScript
    title: str
    summary: str | None


class LessonSummaryResponse(BaseModel):
    """Public Kids Zone lesson summary response."""

    id: UUID
    category_id: UUID
    slug: str
    difficulty_level: DifficultyLevel
    sort_order: int
    estimated_minutes: int
    content: LessonScriptContent | None


class LessonStepResponse(BaseModel):
    """Ordered Kids Zone lesson step referencing a published letter, word, or sentence."""

    id: UUID
    step_order: int
    step_type: LessonStepType
    letter: AlphabetLetterResponse | None = None
    word: VocabularyWordSummaryResponse | None = None
    sentence: ExampleSentenceResponse | None = None


class LessonDetailResponse(LessonSummaryResponse):
    """Detailed Kids Zone lesson including ordered published steps."""

    steps: list[LessonStepResponse]
