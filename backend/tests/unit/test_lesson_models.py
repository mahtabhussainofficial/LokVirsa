from app.modules.learning.lesson_models import (
    Lesson,
    LessonScript,
    LessonStep,
    LessonStepType,
)


def test_lesson_step_type_enum_values() -> None:
    assert [m.value for m in LessonStepType] == [
        "letter_intro",
        "word_card",
        "sentence_practice",
    ]


def test_lesson_tables_schema_constraints_and_enum_reuse() -> None:
    for model in (Lesson, LessonScript, LessonStep):
        assert model.__table__.schema == "public"

    # Reused enums must have create_type=False.
    assert Lesson.__table__.c.difficulty_level.type.name == "difficulty_level"
    assert Lesson.__table__.c.difficulty_level.type.create_type is False
    assert LessonScript.__table__.c.script.type.name == "punjabi_script"
    assert LessonScript.__table__.c.script.type.create_type is False
    assert LessonScript.__table__.c.review_status.type.name == "review_status"
    assert LessonScript.__table__.c.review_status.type.create_type is False
    assert str(LessonScript.__table__.c.review_status.server_default.arg) == "'draft'"
    assert str(LessonScript.__table__.c.is_published.server_default.arg) == "false"
    assert LessonScript.__table__.c.review_notes.nullable is True

    # New enum has create_type=True.
    assert LessonStep.__table__.c.step_type.type.name == "lesson_step_type"
    assert LessonStep.__table__.c.step_type.type.create_type is True

    # Lesson constraints, defaults, and FKs.
    lesson_table = Lesson.__table__
    assert str(lesson_table.c.is_published.server_default.arg) == "false"
    cat_fk = next(iter(lesson_table.c.category_id.foreign_keys))
    assert cat_fk.target_fullname == "public.learning_categories.id"
    assert cat_fk.ondelete == "RESTRICT"
    lesson_constraints = {c.name for c in lesson_table.constraints if c.name}
    assert "uq_lessons_slug" in lesson_constraints
    assert "ck_lessons_estimated_minutes_positive" in lesson_constraints

    # LessonScript constraints & FK.
    script_table = LessonScript.__table__
    script_fk = next(iter(script_table.c.lesson_id.foreign_keys))
    assert script_fk.target_fullname == "public.lessons.id"
    assert script_fk.ondelete == "CASCADE"
    assert "uq_lesson_scripts_lesson_id_script" in {
        c.name for c in script_table.constraints if c.name
    }
    assert "ck_lesson_scripts_published_requires_approved" in {
        c.name for c in script_table.constraints if c.name
    }
    assert "ix_lesson_scripts_script_published_approved" in {
        idx.name for idx in script_table.indexes
    }

    # LessonStep constraints & FKs.
    step_table = LessonStep.__table__
    step_constraints = {c.name for c in step_table.constraints if c.name}
    assert "uq_lesson_steps_lesson_id_step_order" in step_constraints
    assert "ck_lesson_steps_step_target_matches_type" in step_constraints
    assert "ck_lesson_steps_step_order_non_negative" in step_constraints

    assert next(iter(step_table.c.lesson_id.foreign_keys)).ondelete == "CASCADE"
    assert next(iter(step_table.c.letter_id.foreign_keys)).ondelete == "RESTRICT"
    assert next(iter(step_table.c.word_id.foreign_keys)).ondelete == "RESTRICT"
    assert next(iter(step_table.c.sentence_id.foreign_keys)).ondelete == "RESTRICT"
