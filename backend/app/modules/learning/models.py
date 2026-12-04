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
from app.modules.profiles.models import PunjabiScript


class DifficultyLevel(StrEnum):
    """Supported difficulty levels for Kids Zone learning content."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class ReviewStatus(StrEnum):
    """Editorial linguistic review state for script translations."""

    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"


_DIFFICULTY_LEVEL_ENUM = PG_ENUM(
    DifficultyLevel,
    name="difficulty_level",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=True,
)

_REVIEW_STATUS_ENUM = PG_ENUM(
    ReviewStatus,
    name="review_status",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=True,
)

# Reuse public.punjabi_script created in migration 20261202_0001.
_PUNJABI_SCRIPT_REUSED_ENUM = PG_ENUM(
    PunjabiScript,
    name="punjabi_script",
    schema="public",
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
    create_type=False,
)


class LearningCategory(Base):
    """Kids Zone learning category (e.g., Alphabets, Animals, Fruits)."""

    __tablename__ = "learning_categories"
    __table_args__ = (
        CheckConstraint("char_length(btrim(slug)) > 0", name="slug_not_blank"),
        CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        Index("ix_learning_categories_is_published_sort_order", "is_published", "sort_order"),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        _DIFFICULTY_LEVEL_ENUM,
        nullable=False,
        server_default=text("'beginner'"),
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    icon_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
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

    scripts: Mapped[list["LearningCategoryScript"]] = relationship(
        back_populates="category",
        cascade="all, delete-orphan",
    )
    alphabet_letters: Mapped[list["AlphabetLetter"]] = relationship(back_populates="category")
    vocabulary_words: Mapped[list["VocabularyWord"]] = relationship(back_populates="category")


class LearningCategoryScript(Base):
    """Localized title and description for a LearningCategory in a Punjabi script."""

    __tablename__ = "learning_category_scripts"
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
        UniqueConstraint(
            "category_id",
            "script",
            name="uq_learning_category_scripts_category_id_script",
        ),
        Index("ix_learning_category_scripts_script", "script"),
        Index(
            "ix_learning_category_scripts_script_published_approved",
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
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.learning_categories.id", ondelete="CASCADE"),
        nullable=False,
    )
    script: Mapped[PunjabiScript] = mapped_column(_PUNJABI_SCRIPT_REUSED_ENUM, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    review_status: Mapped[ReviewStatus] = mapped_column(
        _REVIEW_STATUS_ENUM,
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

    category: Mapped[LearningCategory] = relationship(back_populates="scripts")


class AlphabetLetter(Base):
    """Core Punjabi alphabet unit with script-neutral phonetic metadata."""

    __tablename__ = "alphabet_letters"
    __table_args__ = (
        Index("ix_alphabet_letters_category_id_is_published", "category_id", "is_published"),
        Index(
            "ix_alphabet_letters_difficulty_level_is_published",
            "difficulty_level",
            "is_published",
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
    ipa: Mapped[str | None] = mapped_column(String(64), nullable=True)
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        _DIFFICULTY_LEVEL_ENUM,
        nullable=False,
        server_default=text("'beginner'"),
    )
    audio_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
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

    category: Mapped[LearningCategory] = relationship(back_populates="alphabet_letters")
    scripts: Mapped[list["AlphabetLetterScript"]] = relationship(
        back_populates="letter",
        cascade="all, delete-orphan",
    )


class AlphabetLetterScript(Base):
    """Script-specific character, ordering, name, and pronunciation note for a letter."""

    __tablename__ = "alphabet_letter_scripts"
    __table_args__ = (
        CheckConstraint("char_length(btrim(character)) > 0", name="character_not_blank"),
        CheckConstraint("char_length(btrim(letter_name)) > 0", name="letter_name_not_blank"),
        CheckConstraint("letter_order >= 0", name="letter_order_non_negative"),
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
        UniqueConstraint(
            "letter_id",
            "script",
            name="uq_alphabet_letter_scripts_letter_id_script",
        ),
        Index("ix_alphabet_letter_scripts_script_letter_order", "script", "letter_order"),
        Index(
            "ix_alphabet_letter_scripts_script_published_approved",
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
    letter_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.alphabet_letters.id", ondelete="CASCADE"),
        nullable=False,
    )
    script: Mapped[PunjabiScript] = mapped_column(_PUNJABI_SCRIPT_REUSED_ENUM, nullable=False)
    character: Mapped[str] = mapped_column(String(16), nullable=False)
    letter_name: Mapped[str] = mapped_column(String(64), nullable=False)
    letter_order: Mapped[int] = mapped_column(Integer, nullable=False)
    pronunciation_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    review_status: Mapped[ReviewStatus] = mapped_column(
        _REVIEW_STATUS_ENUM,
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

    letter: Mapped[AlphabetLetter] = relationship(back_populates="scripts")


class VocabularyWord(Base):
    """Core Punjabi vocabulary word with script-neutral meaning and phonetic metadata."""

    __tablename__ = "vocabulary_words"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(english_meaning)) > 0",
            name="english_meaning_not_blank",
        ),
        Index("ix_vocabulary_words_category_id_is_published", "category_id", "is_published"),
        Index(
            "ix_vocabulary_words_difficulty_level_is_published",
            "difficulty_level",
            "is_published",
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
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        _DIFFICULTY_LEVEL_ENUM,
        nullable=False,
        server_default=text("'beginner'"),
    )
    part_of_speech: Mapped[str | None] = mapped_column(String(50), nullable=True)
    english_meaning: Mapped[str] = mapped_column(String(255), nullable=False)
    ipa: Mapped[str | None] = mapped_column(String(100), nullable=True)
    audio_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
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

    category: Mapped[LearningCategory] = relationship(back_populates="vocabulary_words")
    scripts: Mapped[list["VocabularyWordScript"]] = relationship(
        back_populates="word",
        cascade="all, delete-orphan",
    )
    example_sentences: Mapped[list["ExampleSentence"]] = relationship(
        back_populates="word",
        cascade="all, delete-orphan",
    )


class VocabularyWordScript(Base):
    """Script-specific rendering, starting letter link, and pronunciation note for a word."""

    __tablename__ = "vocabulary_word_scripts"
    __table_args__ = (
        CheckConstraint("char_length(btrim(word_text)) > 0", name="word_text_not_blank"),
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
        UniqueConstraint("word_id", "script", name="uq_vocabulary_word_scripts_word_id_script"),
        Index("ix_vocabulary_word_scripts_script", "script"),
        Index("ix_vocabulary_word_scripts_starting_letter_id", "starting_letter_id"),
        Index(
            "ix_vocabulary_word_scripts_script_published_approved",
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
    word_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.vocabulary_words.id", ondelete="CASCADE"),
        nullable=False,
    )
    script: Mapped[PunjabiScript] = mapped_column(_PUNJABI_SCRIPT_REUSED_ENUM, nullable=False)
    word_text: Mapped[str] = mapped_column(String(120), nullable=False)
    starting_letter_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.alphabet_letters.id", ondelete="SET NULL"),
        nullable=True,
    )
    pronunciation_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    review_status: Mapped[ReviewStatus] = mapped_column(
        _REVIEW_STATUS_ENUM,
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

    word: Mapped[VocabularyWord] = relationship(back_populates="scripts")
    starting_letter: Mapped[AlphabetLetter | None] = relationship()


class ExampleSentence(Base):
    """Child-friendly example sentence linked to a VocabularyWord."""

    __tablename__ = "example_sentences"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(english_translation)) > 0",
            name="english_translation_not_blank",
        ),
        CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        Index(
            "ix_example_sentences_word_id_is_published_sort_order",
            "word_id",
            "is_published",
            "sort_order",
        ),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    word_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.vocabulary_words.id", ondelete="CASCADE"),
        nullable=False,
    )
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(
        _DIFFICULTY_LEVEL_ENUM,
        nullable=False,
        server_default=text("'beginner'"),
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    english_translation: Mapped[str] = mapped_column(String(500), nullable=False)
    audio_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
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

    word: Mapped[VocabularyWord] = relationship(back_populates="example_sentences")
    scripts: Mapped[list["ExampleSentenceScript"]] = relationship(
        back_populates="sentence",
        cascade="all, delete-orphan",
    )


class ExampleSentenceScript(Base):
    """Script-specific rendering and pronunciation note for an ExampleSentence."""

    __tablename__ = "example_sentence_scripts"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(sentence_text)) > 0",
            name="sentence_text_not_blank",
        ),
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
        UniqueConstraint(
            "sentence_id",
            "script",
            name="uq_example_sentence_scripts_sentence_id_script",
        ),
        Index("ix_example_sentence_scripts_script", "script"),
        Index(
            "ix_example_sentence_scripts_script_published_approved",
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
    sentence_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("public.example_sentences.id", ondelete="CASCADE"),
        nullable=False,
    )
    script: Mapped[PunjabiScript] = mapped_column(_PUNJABI_SCRIPT_REUSED_ENUM, nullable=False)
    sentence_text: Mapped[str] = mapped_column(String(500), nullable=False)
    pronunciation_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    review_status: Mapped[ReviewStatus] = mapped_column(
        _REVIEW_STATUS_ENUM,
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

    sentence: Mapped[ExampleSentence] = relationship(back_populates="scripts")


class EditorialAuditLog(Base):
    """Append-only durable audit trail for editorial review and publishing actions."""

    __tablename__ = "editorial_audit_logs"
    __table_args__ = (
        CheckConstraint("char_length(btrim(actor)) > 0", name="actor_not_blank"),
        Index("ix_editorial_audit_logs_entity", "entity_type", "entity_id", "created_at"),
        {"schema": "public"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    script: Mapped[PunjabiScript | None] = mapped_column(
        _PUNJABI_SCRIPT_REUSED_ENUM, nullable=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    field_name: Mapped[str] = mapped_column(String(32), nullable=False)
    old_value: Mapped[str] = mapped_column(String(64), nullable=False)
    new_value: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    db_session_user: Mapped[str] = mapped_column(
        String(120), nullable=False, server_default=text("session_user")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
