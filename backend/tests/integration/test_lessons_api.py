from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import pytest
from app.db.session import get_public_db_session
from app.main import create_app
from app.modules.learning.lesson_models import Lesson, LessonScript, LessonStep, LessonStepType
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    ExampleSentence,
    ExampleSentenceScript,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.router import router as learning_router
from app.modules.profiles.models import PunjabiScript
from fastapi.testclient import TestClient

CAT_ALPHA_ID = UUID("550e8400-e29b-41d4-a716-446655440101")
CAT_FRUITS_ID = UUID("550e8400-e29b-41d4-a716-446655440102")

LETTER_ALIF_ID = UUID("550e8400-e29b-41d4-a716-446655440201")
LETTER_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440203")

WORD_APPLE_ID = UUID("550e8400-e29b-41d4-a716-446655440301")
WORD_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440303")

SENT_PUB_ID = UUID("550e8400-e29b-41d4-a716-446655440401")
SENT_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440402")

LESSON_ALPHA_ID = UUID("550e8400-e29b-41d4-a716-446655440601")
LESSON_FRUITS_ID = UUID("550e8400-e29b-41d4-a716-446655440602")
LESSON_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440603")


def _sample_lessons_catalog() -> dict[str, Any]:
    lessons = [
        Lesson(
            id=LESSON_ALPHA_ID,
            category_id=CAT_ALPHA_ID,
            slug="alif-lesson",
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=1,
            estimated_minutes=5,
            is_published=True,
        ),
        Lesson(
            id=LESSON_FRUITS_ID,
            category_id=CAT_FRUITS_ID,
            slug="fruits-lesson",
            difficulty_level=DifficultyLevel.INTERMEDIATE,
            sort_order=1,
            estimated_minutes=8,
            is_published=True,
        ),
        Lesson(
            id=LESSON_DRAFT_ID,
            category_id=CAT_ALPHA_ID,
            slug="draft-lesson",
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=2,
            estimated_minutes=5,
            is_published=False,
        ),
    ]
    lesson_scripts = {
        (LESSON_ALPHA_ID, PunjabiScript.SHAHMUKHI): LessonScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441601"),
            lesson_id=LESSON_ALPHA_ID,
            script=PunjabiScript.SHAHMUKHI,
            title="الف سبق",
            summary="بنیادی حروف سکھو",
        ),
        (LESSON_ALPHA_ID, PunjabiScript.GURMUKHI): LessonScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441602"),
            lesson_id=LESSON_ALPHA_ID,
            script=PunjabiScript.GURMUKHI,
            title="ਅੱਖਰ ਪਾਠ",
            summary="ਮੁੱਢਲੇ ਅੱਖਰ ਸਿੱਖੋ",
        ),
        # Deliberately omit ROMAN for LESSON_ALPHA_ID and all scripts for LESSON_FRUITS_ID.
    }
    letters = {
        LETTER_ALIF_ID: AlphabetLetter(
            id=LETTER_ALIF_ID,
            category_id=CAT_ALPHA_ID,
            ipa="/ɑː/",
            difficulty_level=DifficultyLevel.BEGINNER,
            audio_path=None,
            image_path=None,
            is_published=True,
        ),
        LETTER_DRAFT_ID: AlphabetLetter(
            id=LETTER_DRAFT_ID,
            category_id=CAT_ALPHA_ID,
            ipa="/x/",
            difficulty_level=DifficultyLevel.ADVANCED,
            audio_path=None,
            image_path=None,
            is_published=False,
        ),
    }
    letter_scripts = {
        (LETTER_ALIF_ID, PunjabiScript.SHAHMUKHI): AlphabetLetterScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441201"),
            letter_id=LETTER_ALIF_ID,
            script=PunjabiScript.SHAHMUKHI,
            character="ا",
            letter_name="Alif",
            letter_order=1,
            pronunciation_note=None,
        ),
    }
    words = {
        WORD_APPLE_ID: VocabularyWord(
            id=WORD_APPLE_ID,
            category_id=CAT_FRUITS_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            part_of_speech="noun",
            english_meaning="Apple",
            ipa="/seb/",
            audio_path=None,
            image_path=None,
            is_published=True,
        ),
        WORD_DRAFT_ID: VocabularyWord(
            id=WORD_DRAFT_ID,
            category_id=CAT_FRUITS_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            part_of_speech="noun",
            english_meaning="Draft Word",
            ipa=None,
            audio_path=None,
            image_path=None,
            is_published=False,
        ),
    }
    word_scripts = {
        (WORD_APPLE_ID, PunjabiScript.SHAHMUKHI): VocabularyWordScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441301"),
            word_id=WORD_APPLE_ID,
            script=PunjabiScript.SHAHMUKHI,
            word_text="سیب",
            starting_letter_id=LETTER_ALIF_ID,
            pronunciation_note=None,
        ),
    }
    sentences = {
        SENT_PUB_ID: ExampleSentence(
            id=SENT_PUB_ID,
            word_id=WORD_APPLE_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=1,
            english_translation="Sweet apple.",
            audio_path=None,
            is_published=True,
        ),
        SENT_DRAFT_ID: ExampleSentence(
            id=SENT_DRAFT_ID,
            word_id=WORD_APPLE_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=2,
            english_translation="Draft sentence.",
            audio_path=None,
            is_published=False,
        ),
    }
    sentence_scripts = {
        # Intentionally omit SHAHMUKHI sentence script to test null content on step sentence.
        (SENT_PUB_ID, PunjabiScript.ROMAN): ExampleSentenceScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441401"),
            sentence_id=SENT_PUB_ID,
            script=PunjabiScript.ROMAN,
            sentence_text="Mittha seb.",
            pronunciation_note=None,
        ),
    }
    steps = [
        # Deliberately out of step_order to verify ordering by step_order.
        LessonStep(
            id=UUID("550e8400-e29b-41d4-a716-446655441703"),
            lesson_id=LESSON_ALPHA_ID,
            step_order=3,
            step_type=LessonStepType.SENTENCE_PRACTICE,
            sentence_id=SENT_PUB_ID,
        ),
        LessonStep(
            id=UUID("550e8400-e29b-41d4-a716-446655441701"),
            lesson_id=LESSON_ALPHA_ID,
            step_order=1,
            step_type=LessonStepType.LETTER_INTRO,
            letter_id=LETTER_ALIF_ID,
        ),
        LessonStep(
            id=UUID("550e8400-e29b-41d4-a716-446655441702"),
            lesson_id=LESSON_ALPHA_ID,
            step_order=2,
            step_type=LessonStepType.WORD_CARD,
            word_id=WORD_APPLE_ID,
        ),
        # Steps pointing to unpublished targets must be excluded.
        LessonStep(
            id=UUID("550e8400-e29b-41d4-a716-446655441704"),
            lesson_id=LESSON_ALPHA_ID,
            step_order=4,
            step_type=LessonStepType.LETTER_INTRO,
            letter_id=LETTER_DRAFT_ID,
        ),
        LessonStep(
            id=UUID("550e8400-e29b-41d4-a716-446655441705"),
            lesson_id=LESSON_ALPHA_ID,
            step_order=5,
            step_type=LessonStepType.WORD_CARD,
            word_id=WORD_DRAFT_ID,
        ),
        LessonStep(
            id=UUID("550e8400-e29b-41d4-a716-446655441706"),
            lesson_id=LESSON_ALPHA_ID,
            step_order=6,
            step_type=LessonStepType.SENTENCE_PRACTICE,
            sentence_id=SENT_DRAFT_ID,
        ),
    ]
    return {
        "lessons": lessons,
        "lesson_scripts": lesson_scripts,
        "letters": letters,
        "letter_scripts": letter_scripts,
        "words": words,
        "word_scripts": word_scripts,
        "sentences": sentences,
        "sentence_scripts": sentence_scripts,
        "steps": steps,
    }


def _build_lessons_test_app(monkeypatch: pytest.MonkeyPatch) -> Any:
    catalog = _sample_lessons_catalog()

    async def fake_list_published_lessons(
        _session: Any,
        *,
        script: PunjabiScript,
        category_id: UUID | None,
        difficulty_level: DifficultyLevel | None,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[Lesson, LessonScript | None]], int]:
        filtered = [
            lesson
            for lesson in catalog["lessons"]
            if lesson.is_published
            and (category_id is None or lesson.category_id == category_id)
            and (difficulty_level is None or lesson.difficulty_level == difficulty_level)
        ]
        filtered.sort(key=lambda item: (str(item.category_id), item.sort_order, str(item.id)))
        sliced = filtered[offset : offset + limit]
        return [
            (item, catalog["lesson_scripts"].get((item.id, script)))
            for item in sliced
        ], len(filtered)

    async def fake_get_published_lesson_detail(
        _session: Any,
        *,
        lesson_id: UUID,
        script: PunjabiScript,
    ) -> tuple[Lesson, LessonScript | None, list[tuple[Any, ...]]] | None:
        lesson = next(
            (item for item in catalog["lessons"] if item.id == lesson_id and item.is_published),
            None,
        )
        if lesson is None:
            return None

        rows: list[tuple[Any, ...]] = []
        matching_steps = [s for s in catalog["steps"] if s.lesson_id == lesson_id]
        matching_steps.sort(key=lambda s: (s.step_order, str(s.id)))
        for step in matching_steps:
            if step.step_type == LessonStepType.LETTER_INTRO:
                letter = catalog["letters"].get(step.letter_id)
                if letter is None or not letter.is_published:
                    continue
                rows.append((
                    step,
                    letter,
                    catalog["letter_scripts"].get((letter.id, script)),
                    None,
                    None,
                    None,
                    None,
                ))
            elif step.step_type == LessonStepType.WORD_CARD:
                word = catalog["words"].get(step.word_id)
                if word is None or not word.is_published:
                    continue
                rows.append((
                    step,
                    None,
                    None,
                    word,
                    catalog["word_scripts"].get((word.id, script)),
                    None,
                    None,
                ))
            elif step.step_type == LessonStepType.SENTENCE_PRACTICE:
                sentence = catalog["sentences"].get(step.sentence_id)
                if sentence is None or not sentence.is_published:
                    continue
                rows.append((
                    step,
                    None,
                    None,
                    None,
                    None,
                    sentence,
                    catalog["sentence_scripts"].get((sentence.id, script)),
                ))

        return lesson, catalog["lesson_scripts"].get((lesson.id, script)), rows

    monkeypatch.setattr(
        "app.modules.learning.service.list_published_lessons",
        fake_list_published_lessons,
    )
    monkeypatch.setattr(
        "app.modules.learning.service.get_published_lesson_detail",
        fake_get_published_lesson_detail,
    )

    test_app = create_app()

    async def override_public_session() -> AsyncIterator[object]:
        yield object()

    test_app.dependency_overrides[get_public_db_session] = override_public_session
    return test_app


def test_lesson_routes_depend_on_public_anon_db_session() -> None:
    lesson_routes = [
        route for route in learning_router.routes if "/lessons" in getattr(route, "path", "")
    ]
    assert len(lesson_routes) == 2
    for route in lesson_routes:
        dep_calls = [dep.call for dep in route.dependant.dependencies]
        assert get_public_db_session in dep_calls


def test_list_lessons_filters_pagination_scripts_and_draft_exclusion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_app = _build_lessons_test_app(monkeypatch)
    with TestClient(test_app) as client:
        all_resp = client.get("/api/v1/learning/lessons?script=shahmukhi")
        pag_resp = client.get("/api/v1/learning/lessons?script=gurmukhi&limit=1&offset=1")
        cat_resp = client.get(f"/api/v1/learning/lessons?category_id={CAT_FRUITS_ID}")
        diff_resp = client.get("/api/v1/learning/lessons?difficulty_level=intermediate")
        missing_script_resp = client.get("/api/v1/learning/lessons?script=roman")

    assert all_resp.status_code == 200
    all_body = all_resp.json()
    assert all_body["meta"]["pagination"] == {"limit": 20, "offset": 0, "total": 2}
    ids = [item["id"] for item in all_body["data"]]
    assert str(LESSON_DRAFT_ID) not in ids
    assert set(ids) == {str(LESSON_ALPHA_ID), str(LESSON_FRUITS_ID)}

    alpha_item = next(item for item in all_body["data"] if item["id"] == str(LESSON_ALPHA_ID))
    fruits_item = next(item for item in all_body["data"] if item["id"] == str(LESSON_FRUITS_ID))
    assert alpha_item["content"]["title"] == "الف سبق"
    assert fruits_item["content"] is None

    assert pag_resp.status_code == 200
    assert pag_resp.json()["meta"]["pagination"] == {"limit": 1, "offset": 1, "total": 2}
    assert len(pag_resp.json()["data"]) == 1

    assert cat_resp.status_code == 200
    assert [item["id"] for item in cat_resp.json()["data"]] == [str(LESSON_FRUITS_ID)]

    assert diff_resp.status_code == 200
    assert [item["id"] for item in diff_resp.json()["data"]] == [str(LESSON_FRUITS_ID)]

    assert missing_script_resp.status_code == 200
    assert all(item["content"] is None for item in missing_script_resp.json()["data"])


def test_lesson_detail_steps_ordering_targets_missing_script_and_404(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_app = _build_lessons_test_app(monkeypatch)
    with TestClient(test_app) as client:
        detail_resp = client.get(f"/api/v1/learning/lessons/{LESSON_ALPHA_ID}?script=shahmukhi")
        draft_resp = client.get(f"/api/v1/learning/lessons/{LESSON_DRAFT_ID}?script=shahmukhi")
        missing_resp = client.get(
            "/api/v1/learning/lessons/550e8400-e29b-41d4-a716-446655449999"
        )

    assert detail_resp.status_code == 200
    detail = detail_resp.json()["data"]
    assert detail["content"]["title"] == "الف سبق"
    steps = detail["steps"]
    assert [s["step_order"] for s in steps] == [1, 2, 3]
    assert [s["step_type"] for s in steps] == [
        "letter_intro",
        "word_card",
        "sentence_practice",
    ]
    assert steps[0]["letter"]["id"] == str(LETTER_ALIF_ID)
    assert steps[0]["letter"]["content"]["character"] == "ا"
    assert steps[1]["word"]["id"] == str(WORD_APPLE_ID)
    assert steps[1]["word"]["content"]["word_text"] == "سیب"
    assert steps[2]["sentence"]["id"] == str(SENT_PUB_ID)
    assert steps[2]["sentence"]["content"] is None

    assert draft_resp.status_code == 404
    assert draft_resp.json()["error"]["code"] == "LESSON_NOT_FOUND"
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "LESSON_NOT_FOUND"


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/learning/lessons?script=latin",
        "/api/v1/learning/lessons?limit=0",
        "/api/v1/learning/lessons?limit=101",
        "/api/v1/learning/lessons?offset=-1",
        "/api/v1/learning/lessons?category_id=not-a-uuid",
        "/api/v1/learning/lessons?difficulty_level=expert",
        "/api/v1/learning/lessons/not-a-uuid",
    ],
)
def test_lesson_endpoints_validate_params(
    monkeypatch: pytest.MonkeyPatch,
    url: str,
) -> None:
    test_app = _build_lessons_test_app(monkeypatch)
    with TestClient(test_app) as client:
        resp = client.get(url)

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_lesson_endpoints_reject_write_methods() -> None:
    test_app = create_app()
    with TestClient(test_app) as client:
        assert client.post("/api/v1/learning/lessons", json={}).status_code == 405
        assert client.put(f"/api/v1/learning/lessons/{LESSON_ALPHA_ID}", json={}).status_code == 405
        assert (
            client.patch(f"/api/v1/learning/lessons/{LESSON_ALPHA_ID}", json={}).status_code
            == 405
        )
        assert client.delete(f"/api/v1/learning/lessons/{LESSON_ALPHA_ID}").status_code == 405
