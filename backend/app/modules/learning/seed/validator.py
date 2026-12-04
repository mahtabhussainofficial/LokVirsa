import json
import re
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.learning.lesson_models import LessonStepType
from app.modules.learning.models import DifficultyLevel
from app.modules.profiles.models import PunjabiScript

_LOGICAL_KEY_RE = re.compile(r"^[a-z0-9:_-]{2,120}$")
_SLUG_RE = re.compile(r"^[a-z0-9-]{2,100}$")

AlphabetGroup = Literal["penti_akhri", "pair_bindi", "shahmukhi_core"]


def _require_non_blank_nfc(value: str, *, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank.")
    if unicodedata.normalize("NFC", cleaned) != cleaned:
        raise ValueError(f"{field_name} must be Unicode NFC normalized.")
    return cleaned


class SeedCategoryScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=120)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("title")
    @classmethod
    def check_title(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="title")

    @field_validator("description")
    @classmethod
    def check_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank_nfc(value, field_name="description")


class SeedCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_key: str
    slug: str
    difficulty_level: DifficultyLevel = DifficultyLevel.BEGINNER
    sort_order: int = Field(ge=0)
    icon_path: str | None = Field(default=None, max_length=512)
    needs_review: bool = True
    review_notes: str | None = None
    scripts: dict[PunjabiScript, SeedCategoryScript]

    @field_validator("logical_key")
    @classmethod
    def check_logical_key(cls, value: str) -> str:
        if not _LOGICAL_KEY_RE.fullmatch(value):
            raise ValueError(f"Invalid logical_key: {value}")
        return value

    @field_validator("slug")
    @classmethod
    def check_slug(cls, value: str) -> str:
        if not _SLUG_RE.fullmatch(value):
            raise ValueError(f"Invalid slug: {value}")
        return value

    @model_validator(mode="after")
    def require_all_three_scripts(self) -> "SeedCategory":
        missing = {s for s in PunjabiScript if s not in self.scripts}
        if missing:
            raise ValueError(f"Category {self.logical_key} missing scripts: {sorted(missing)}")
        return self


class SeedAlphabetScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character: str = Field(max_length=16)
    letter_name: str = Field(max_length=64)
    letter_order: int = Field(ge=0)
    pronunciation_note: str | None = Field(default=None, max_length=255)

    @field_validator("character")
    @classmethod
    def check_character(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="character")

    @field_validator("letter_name")
    @classmethod
    def check_letter_name(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="letter_name")

    @field_validator("pronunciation_note")
    @classmethod
    def check_pronunciation_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank_nfc(value, field_name="pronunciation_note")


class SeedAlphabetLetter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_key: str
    category_slug: str
    group: AlphabetGroup
    difficulty_level: DifficultyLevel = DifficultyLevel.BEGINNER
    ipa: str | None = Field(default=None, max_length=64)
    needs_review: bool = True
    review_notes: str | None = None
    scripts: dict[PunjabiScript, SeedAlphabetScript]

    @field_validator("logical_key")
    @classmethod
    def check_logical_key(cls, value: str) -> str:
        if not _LOGICAL_KEY_RE.fullmatch(value):
            raise ValueError(f"Invalid logical_key: {value}")
        return value

    @model_validator(mode="after")
    def check_native_scripts_only(self) -> "SeedAlphabetLetter":
        if PunjabiScript.ROMAN in self.scripts:
            raise ValueError(
                f"Alphabet {self.logical_key} must not treat Roman as an independent letter."
            )
        if not self.scripts:
            raise ValueError(
                f"Alphabet {self.logical_key} must include at least one native script."
            )
        return self


class SeedExampleSentenceScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sentence_text: str = Field(max_length=500)
    pronunciation_note: str | None = Field(default=None, max_length=500)

    @field_validator("sentence_text")
    @classmethod
    def check_sentence_text(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="sentence_text")

    @field_validator("pronunciation_note")
    @classmethod
    def check_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank_nfc(value, field_name="pronunciation_note")


class SeedExampleSentence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_key: str
    sort_order: int = Field(ge=0)
    difficulty_level: DifficultyLevel = DifficultyLevel.BEGINNER
    english_translation: str = Field(max_length=500)
    needs_review: bool = True
    review_notes: str | None = None
    scripts: dict[PunjabiScript, SeedExampleSentenceScript]

    @field_validator("logical_key")
    @classmethod
    def check_logical_key(cls, value: str) -> str:
        if not _LOGICAL_KEY_RE.fullmatch(value):
            raise ValueError(f"Invalid logical_key: {value}")
        return value

    @field_validator("english_translation")
    @classmethod
    def check_translation(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="english_translation")

    @model_validator(mode="after")
    def require_all_three_scripts(self) -> "SeedExampleSentence":
        missing = {s for s in PunjabiScript if s not in self.scripts}
        if missing:
            raise ValueError(f"Sentence {self.logical_key} missing scripts: {sorted(missing)}")
        return self


class SeedWordScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    word_text: str = Field(max_length=120)
    starting_letter_key: str | None = None
    pronunciation_note: str | None = Field(default=None, max_length=255)

    @field_validator("word_text")
    @classmethod
    def check_word_text(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="word_text")

    @field_validator("pronunciation_note")
    @classmethod
    def check_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank_nfc(value, field_name="pronunciation_note")


class SeedVocabularyWord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_key: str
    category_slug: str
    difficulty_level: DifficultyLevel = DifficultyLevel.BEGINNER
    part_of_speech: str | None = Field(default=None, max_length=50)
    english_meaning: str = Field(max_length=255)
    ipa: str | None = Field(default=None, max_length=100)
    needs_review: bool = True
    review_notes: str | None = None
    scripts: dict[PunjabiScript, SeedWordScript]
    sentences: list[SeedExampleSentence] = Field(default_factory=list)

    @field_validator("logical_key")
    @classmethod
    def check_logical_key(cls, value: str) -> str:
        if not _LOGICAL_KEY_RE.fullmatch(value):
            raise ValueError(f"Invalid logical_key: {value}")
        return value

    @field_validator("english_meaning")
    @classmethod
    def check_meaning(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="english_meaning")

    @model_validator(mode="after")
    def require_all_three_scripts(self) -> "SeedVocabularyWord":
        missing = {s for s in PunjabiScript if s not in self.scripts}
        if missing:
            raise ValueError(f"Word {self.logical_key} missing scripts: {sorted(missing)}")
        return self


class SeedLessonScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=150)
    summary: str | None = Field(default=None, max_length=500)

    @field_validator("title")
    @classmethod
    def check_title(cls, value: str) -> str:
        return _require_non_blank_nfc(value, field_name="title")

    @field_validator("summary")
    @classmethod
    def check_summary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_non_blank_nfc(value, field_name="summary")


class SeedLessonStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_key: str
    step_order: int = Field(ge=0)
    step_type: LessonStepType
    target_key: str

    @field_validator("logical_key", "target_key")
    @classmethod
    def check_keys(cls, value: str) -> str:
        if not _LOGICAL_KEY_RE.fullmatch(value):
            raise ValueError(f"Invalid key: {value}")
        return value


class SeedLesson(BaseModel):
    model_config = ConfigDict(extra="forbid")

    logical_key: str
    slug: str
    category_slug: str
    difficulty_level: DifficultyLevel = DifficultyLevel.BEGINNER
    sort_order: int = Field(ge=0)
    estimated_minutes: int = Field(default=5, ge=1)
    needs_review: bool = True
    review_notes: str | None = None
    scripts: dict[PunjabiScript, SeedLessonScript]
    steps: list[SeedLessonStep]

    @field_validator("logical_key")
    @classmethod
    def check_logical_key(cls, value: str) -> str:
        if not _LOGICAL_KEY_RE.fullmatch(value):
            raise ValueError(f"Invalid logical_key: {value}")
        return value

    @field_validator("slug")
    @classmethod
    def check_slug(cls, value: str) -> str:
        if not _SLUG_RE.fullmatch(value):
            raise ValueError(f"Invalid slug: {value}")
        return value

    @model_validator(mode="after")
    def require_scripts_and_steps(self) -> "SeedLesson":
        if not self.scripts:
            raise ValueError(f"Lesson {self.logical_key} must include at least one script.")
        if not self.steps:
            raise ValueError(f"Lesson {self.logical_key} must include at least one step.")
        return self


class SeedDataset(BaseModel):
    """Complete validated learning seed dataset."""

    model_config = ConfigDict(extra="forbid")

    categories: list[SeedCategory]
    alphabets: list[SeedAlphabetLetter]
    vocabulary: list[SeedVocabularyWord]
    lessons: list[SeedLesson] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_cross_references(self) -> "SeedDataset":
        cat_keys: set[str] = set()
        cat_slugs: set[str] = set()
        for cat in self.categories:
            if cat.logical_key in cat_keys:
                raise ValueError(f"Duplicate category logical_key: {cat.logical_key}")
            if cat.slug in cat_slugs:
                raise ValueError(f"Duplicate category slug: {cat.slug}")
            cat_keys.add(cat.logical_key)
            cat_slugs.add(cat.slug)

        letter_scripts_by_key: dict[str, set[PunjabiScript]] = {}
        seen_letter_orders: set[tuple[PunjabiScript, int]] = set()
        for letter in self.alphabets:
            if letter.logical_key in letter_scripts_by_key:
                raise ValueError(f"Duplicate alphabet logical_key: {letter.logical_key}")
            if letter.category_slug not in cat_slugs:
                raise ValueError(
                    f"Alphabet {letter.logical_key} references unknown category "
                    f"{letter.category_slug}"
                )
            letter_scripts_by_key[letter.logical_key] = set(letter.scripts.keys())
            for script, script_data in letter.scripts.items():
                order_key = (script, script_data.letter_order)
                if order_key in seen_letter_orders:
                    raise ValueError(
                        f"Duplicate letter_order {script_data.letter_order} for script {script}"
                    )
                seen_letter_orders.add(order_key)

        word_scripts_by_key: dict[str, set[PunjabiScript]] = {}
        sentence_scripts_by_key: dict[str, set[PunjabiScript]] = {}
        for word in self.vocabulary:
            if word.logical_key in word_scripts_by_key:
                raise ValueError(f"Duplicate word logical_key: {word.logical_key}")
            word_scripts_by_key[word.logical_key] = set(word.scripts.keys())
            if word.category_slug not in cat_slugs:
                raise ValueError(
                    f"Word {word.logical_key} references unknown category {word.category_slug}"
                )
            for script, word_script in word.scripts.items():
                letter_key = word_script.starting_letter_key
                if letter_key is not None:
                    if letter_key not in letter_scripts_by_key:
                        raise ValueError(
                            f"Word {word.logical_key} ({script}) references unknown "
                            f"starting_letter_key: {letter_key}"
                        )
                    if script not in letter_scripts_by_key[letter_key]:
                        raise ValueError(
                            f"Word {word.logical_key} ({script}) starting_letter_key "
                            f"{letter_key} does not define script {script}"
                        )

            seen_sentence_orders: set[int] = set()
            for sentence in word.sentences:
                if sentence.logical_key in sentence_scripts_by_key:
                    raise ValueError(f"Duplicate sentence logical_key: {sentence.logical_key}")
                sentence_scripts_by_key[sentence.logical_key] = set(sentence.scripts.keys())
                if sentence.sort_order in seen_sentence_orders:
                    raise ValueError(
                        f"Duplicate sentence sort_order {sentence.sort_order} "
                        f"on word {word.logical_key}"
                    )
                seen_sentence_orders.add(sentence.sort_order)

        lesson_keys: set[str] = set()
        lesson_slugs: set[str] = set()
        step_keys: set[str] = set()
        for lesson in self.lessons:
            if lesson.logical_key in lesson_keys:
                raise ValueError(f"Duplicate lesson logical_key: {lesson.logical_key}")
            if lesson.slug in lesson_slugs:
                raise ValueError(f"Duplicate lesson slug: {lesson.slug}")
            if lesson.category_slug not in cat_slugs:
                raise ValueError(
                    f"Lesson {lesson.logical_key} references unknown category "
                    f"{lesson.category_slug}"
                )
            lesson_keys.add(lesson.logical_key)
            lesson_slugs.add(lesson.slug)

            seen_step_orders: set[int] = set()
            lesson_scripts = set(lesson.scripts.keys())
            for step in lesson.steps:
                if step.logical_key in step_keys:
                    raise ValueError(f"Duplicate lesson step logical_key: {step.logical_key}")
                step_keys.add(step.logical_key)
                if step.step_order in seen_step_orders:
                    raise ValueError(
                        f"Duplicate step_order {step.step_order} on lesson {lesson.logical_key}"
                    )
                seen_step_orders.add(step.step_order)

                if step.step_type == LessonStepType.LETTER_INTRO:
                    target_scripts = letter_scripts_by_key.get(step.target_key)
                    if target_scripts is None:
                        raise ValueError(
                            f"Lesson step {step.logical_key} (letter_intro) references unknown "
                            f"letter: {step.target_key}"
                        )
                elif step.step_type == LessonStepType.WORD_CARD:
                    target_scripts = word_scripts_by_key.get(step.target_key)
                    if target_scripts is None:
                        raise ValueError(
                            f"Lesson step {step.logical_key} (word_card) references unknown "
                            f"word: {step.target_key}"
                        )
                else:
                    target_scripts = sentence_scripts_by_key.get(step.target_key)
                    if target_scripts is None:
                        raise ValueError(
                            f"Lesson step {step.logical_key} (sentence_practice) references "
                            f"unknown sentence: {step.target_key}"
                        )

                missing_target_scripts = lesson_scripts - target_scripts
                if missing_target_scripts:
                    missing_names = sorted(s.value for s in missing_target_scripts)
                    raise ValueError(
                        f"Lesson step {step.logical_key} target {step.target_key} "
                        f"missing lesson scripts: {missing_names}"
                    )

        return self


def load_and_validate_seed_dataset(data_dir: Path) -> SeedDataset:
    """Load categories, alphabets, vocabulary, and optional lessons JSON and validate them."""
    categories_raw = json.loads((data_dir / "categories.json").read_text(encoding="utf-8"))
    alphabets_raw = json.loads((data_dir / "alphabets.json").read_text(encoding="utf-8"))
    vocabulary_raw = json.loads((data_dir / "vocabulary.json").read_text(encoding="utf-8"))
    lessons_path = data_dir / "lessons.json"
    lessons_raw = (
        json.loads(lessons_path.read_text(encoding="utf-8")) if lessons_path.is_file() else []
    )

    return SeedDataset.model_validate(
        {
            "categories": categories_raw,
            "alphabets": alphabets_raw,
            "vocabulary": vocabulary_raw,
            "lessons": lessons_raw,
        }
    )
