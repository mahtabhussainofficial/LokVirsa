from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base
from app.modules.learning.models import (
    AlphabetLetter,
    DifficultyLevel,
    ExampleSentence,
    LearningCategory,
    ReviewStatus,
    VocabularyWord,
)
from app.modules.profiles.models import PunjabiScript


class LessonStepType(StrEnum):
    """Supported step types within a structured Kids Zone lesson."""

    LETTER_INTRO = "letter_intro"
    WORD_CARD = "word_card"
    SENTENCE_PRACTICE = "sentence_practice"


_LESSON_STEP_TYPE_ENUM = PG_ENUM(
    LessonStepType,
    name="lesson_step_type",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=True,
)

# Reuse existing enums from 20261202_0001 and 20261202_0002.
_DIFFICULTY_LEVEL_REUSED_ENUM = PG_ENUM(
    DifficultyLevel,
    name="difficulty_level",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=False,
)

_PUNJABI_SCRIPT_REUSED_ENUM = PG_ENUM(
    PunjabiScript,
    name="punjabi_script",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=False,
)

_REVIEW_STATUS_REUSED_ENUM = PG_ENUM(
    ReviewStatus,
    name="review_status",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=False,
)


class Lesson(Base):
    """Structured Kids Zone lesson grouping ordered learning steps."""

    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint("char_length(btrim(slug)) > 0", name="slug_not_blank"),
        CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        CheckConstraint("estimated_minutes > 0", name="estimated_minutes_positive"),
        Index(
            "ix_lessons_is_published_category_id_sort_order",
            "is_published",
            "category_id",
            "sort_order",
        ),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.learning_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        _DIFFICULTY_LEVEL_REUSED_ENUM,
        nullable=False,
        server_default=text("'beginner'"),
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    estimated_minutes: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("5")
    )
    is_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=func.now(),
    )

    category: Mapped[LearningCategory] = relationship()
    scripts: Mapped[list["LessonScript"]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
    )
    steps: Mapped[list["LessonStep"]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
    )


class LessonScript(Base):
    """Localized title and summary for a Lesson in a Punjabi script."""

    __tablename__ = "lesson_scripts"
    __table_args__ = (
        CheckConstraint("char_length(btrim(title)) > 0", name="title_not_blank"),
        CheckConstraint(
            "is_published = false OR review_status = 'approved'",
            name="published_requires_approved",
        ),
        CheckConstraint(
            "review_status != 'approved' OR ("
            "reviewed_by IS NOT NULL AND char_length(btrim(reviewed_by)) > 0 "
            "AND reviewed_at IS NOT NULL)",
            name="approved_requires_reviewer",
        ),
        UniqueConstraint("lesson_id", "script", name="uq_lesson_scripts_lesson_id_script"),
        Index("ix_lesson_scripts_script", "script"),
        Index(
            "ix_lesson_scripts_script_published_approved",
            "script",
            postgresql_where=text("is_published = true AND review_status = 'approved'"),
        ),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    lesson_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    script: Mapped[PunjabiScript] = mapped_column(_PUNJABI_SCRIPT_REUSED_ENUM, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    review_status: Mapped[ReviewStatus] = mapped_column(
        _REVIEW_STATUS_REUSED_ENUM,
        nullable=False,
        server_default=text("'draft'"),
    )
    is_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=func.now(),
    )

    lesson: Mapped[Lesson] = relationship(back_populates="scripts")


class LessonStep(Base):
    """Ordered learning step inside a Lesson pointing to exactly one content item."""

    __tablename__ = "lesson_steps"
    __table_args__ = (
        CheckConstraint("step_order >= 0", name="step_order_non_negative"),
        CheckConstraint(
            "(step_type = 'letter_intro' AND letter_id IS NOT NULL "
            "AND word_id IS NULL AND sentence_id IS NULL) OR "
            "(step_type = 'word_card' AND word_id IS NOT NULL "
            "AND letter_id IS NULL AND sentence_id IS NULL) OR "
            "(step_type = 'sentence_practice' AND sentence_id IS NOT NULL "
            "AND letter_id IS NULL AND word_id IS NULL)",
            name="step_target_matches_type",
        ),
        UniqueConstraint("lesson_id", "step_order", name="uq_lesson_steps_lesson_id_step_order"),
        Index("ix_lesson_steps_letter_id", "letter_id"),
        Index("ix_lesson_steps_word_id", "word_id"),
        Index("ix_lesson_steps_sentence_id", "sentence_id"),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    lesson_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    step_type: Mapped[LessonStepType] = mapped_column(_LESSON_STEP_TYPE_ENUM, nullable=False)
    letter_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.alphabet_letters.id", ondelete="RESTRICT"),
        nullable=True,
    )
    word_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.vocabulary_words.id", ondelete="RESTRICT"),
        nullable=True,
    )
    sentence_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.example_sentences.id", ondelete="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=func.now(),
    )

    lesson: Mapped[Lesson] = relationship(back_populates="steps")
    letter: Mapped[AlphabetLetter | None] = relationship()
    word: Mapped[VocabularyWord | None] = relationship()
    sentence: Mapped[ExampleSentence | None] = relationship()
