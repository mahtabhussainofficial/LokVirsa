from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from app.db.session import get_public_db_session
from app.main import create_app
from app.modules.learning.models import (
    AlphabetLetter,
    AlphabetLetterScript,
    DifficultyLevel,
    ExampleSentence,
    ExampleSentenceScript,
    LearningCategory,
    LearningCategoryScript,
    VocabularyWord,
    VocabularyWordScript,
)
from app.modules.learning.router import router as learning_router
from app.modules.profiles.models import PunjabiScript
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

CAT_ALPHA_ID = UUID("550e8400-e29b-41d4-a716-446655440101")
CAT_FRUITS_ID = UUID("550e8400-e29b-41d4-a716-446655440102")
CAT_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440103")

LETTER_ALIF_ID = UUID("550e8400-e29b-41d4-a716-446655440201")
LETTER_BEY_ID = UUID("550e8400-e29b-41d4-a716-446655440202")
LETTER_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440203")

WORD_APPLE_ID = UUID("550e8400-e29b-41d4-a716-446655440301")
WORD_WATER_ID = UUID("550e8400-e29b-41d4-a716-446655440302")
WORD_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440303")

SENT_PUB_ID = UUID("550e8400-e29b-41d4-a716-446655440401")
SENT_DRAFT_ID = UUID("550e8400-e29b-41d4-a716-446655440402")


def _sample_catalog() -> dict[str, Any]:
    categories = [
        LearningCategory(
            id=CAT_ALPHA_ID,
            slug="alphabets",
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=1,
            icon_path="icons/alphabets.svg",
            is_published=True,
        ),
        LearningCategory(
            id=CAT_FRUITS_ID,
            slug="fruits",
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=2,
            icon_path=None,
            is_published=True,
        ),
        LearningCategory(
            id=CAT_DRAFT_ID,
            slug="draft-cat",
            difficulty_level=DifficultyLevel.ADVANCED,
            sort_order=3,
            icon_path=None,
            is_published=False,
        ),
    ]
    cat_scripts = {
        (CAT_ALPHA_ID, PunjabiScript.SHAHMUKHI): LearningCategoryScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441101"),
            category_id=CAT_ALPHA_ID,
            script=PunjabiScript.SHAHMUKHI,
            title="پنجابی حروفِ تہجی",
            description="بنیادی حروف",
        ),
        (CAT_ALPHA_ID, PunjabiScript.GURMUKHI): LearningCategoryScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441102"),
            category_id=CAT_ALPHA_ID,
            script=PunjabiScript.GURMUKHI,
            title="ਪੰਜਾਬੀ ਵਰਣਮਾਲਾ",
            description="ਮੁੱਢਲੇ ਅੱਖਰ",
        ),
        (CAT_ALPHA_ID, PunjabiScript.ROMAN): LearningCategoryScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441103"),
            category_id=CAT_ALPHA_ID,
            script=PunjabiScript.ROMAN,
            title="Punjabi Alphabets",
            description="Starter letters",
        ),
        # Deliberately omit Gurmukhi/Roman for CAT_FRUITS_ID to test missing translation.
        (CAT_FRUITS_ID, PunjabiScript.SHAHMUKHI): LearningCategoryScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441104"),
            category_id=CAT_FRUITS_ID,
            script=PunjabiScript.SHAHMUKHI,
            title="پھل",
            description=None,
        ),
    }

    letters = [
        AlphabetLetter(
            id=LETTER_ALIF_ID,
            category_id=CAT_ALPHA_ID,
            ipa="/ɑː/",
            difficulty_level=DifficultyLevel.BEGINNER,
            audio_path=None,
            image_path=None,
            is_published=True,
        ),
        AlphabetLetter(
            id=LETTER_BEY_ID,
            category_id=CAT_ALPHA_ID,
            ipa="/b/",
            difficulty_level=DifficultyLevel.BEGINNER,
            audio_path=None,
            image_path=None,
            is_published=True,
        ),
        AlphabetLetter(
            id=LETTER_DRAFT_ID,
            category_id=CAT_ALPHA_ID,
            ipa="/x/",
            difficulty_level=DifficultyLevel.ADVANCED,
            audio_path=None,
            image_path=None,
            is_published=False,
        ),
    ]
    letter_scripts = {
        (LETTER_ALIF_ID, PunjabiScript.SHAHMUKHI): AlphabetLetterScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441201"),
            letter_id=LETTER_ALIF_ID,
            script=PunjabiScript.SHAHMUKHI,
            character="ا",
            letter_name="Alif",
            letter_order=1,
            pronunciation_note="Open 'aa' sound",
        ),
        (LETTER_BEY_ID, PunjabiScript.SHAHMUKHI): AlphabetLetterScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441202"),
            letter_id=LETTER_BEY_ID,
            script=PunjabiScript.SHAHMUKHI,
            character="ب",
            letter_name="Bey",
            letter_order=2,
            pronunciation_note="Like 'b' in bat",
        ),
        # Gurmukhi order differs intentionally to verify script-specific ordering.
        (LETTER_BEY_ID, PunjabiScript.GURMUKHI): AlphabetLetterScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441203"),
            letter_id=LETTER_BEY_ID,
            script=PunjabiScript.GURMUKHI,
            character="ਬ",
            letter_name="Babba",
            letter_order=1,
            pronunciation_note=None,
        ),
        (LETTER_ALIF_ID, PunjabiScript.GURMUKHI): AlphabetLetterScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441204"),
            letter_id=LETTER_ALIF_ID,
            script=PunjabiScript.GURMUKHI,
            character="ਅ",
            letter_name="Aira",
            letter_order=2,
            pronunciation_note=None,
        ),
    }

    words = [
        VocabularyWord(
            id=WORD_APPLE_ID,
            category_id=CAT_FRUITS_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            part_of_speech="noun",
            english_meaning="Apple",
            ipa="/seb/",
            audio_path="audio/seb.mp3",
            image_path="images/seb.png",
            is_published=True,
        ),
        VocabularyWord(
            id=WORD_WATER_ID,
            category_id=CAT_ALPHA_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            part_of_speech="noun",
            english_meaning="Water",
            ipa="/pɑːɳiː/",
            audio_path=None,
            image_path=None,
            is_published=True,
        ),
        VocabularyWord(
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
    ]
    word_scripts = {
        (WORD_APPLE_ID, PunjabiScript.SHAHMUKHI): VocabularyWordScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441301"),
            word_id=WORD_APPLE_ID,
            script=PunjabiScript.SHAHMUKHI,
            word_text="سیب",
            starting_letter_id=LETTER_BEY_ID,
            pronunciation_note="Seb",
        ),
        (WORD_APPLE_ID, PunjabiScript.ROMAN): VocabularyWordScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441302"),
            word_id=WORD_APPLE_ID,
            script=PunjabiScript.ROMAN,
            word_text="Seb",
            starting_letter_id=None,
            pronunciation_note="Rhymes with web",
        ),
    }

    sentences = [
        ExampleSentence(
            id=SENT_PUB_ID,
            word_id=WORD_APPLE_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=1,
            english_translation="This is a sweet apple.",
            audio_path=None,
            is_published=True,
        ),
        ExampleSentence(
            id=SENT_DRAFT_ID,
            word_id=WORD_APPLE_ID,
            difficulty_level=DifficultyLevel.BEGINNER,
            sort_order=2,
            english_translation="Unpublished sentence.",
            audio_path=None,
            is_published=False,
        ),
    ]
    sentence_scripts = {
        (SENT_PUB_ID, PunjabiScript.SHAHMUKHI): ExampleSentenceScript(
            id=UUID("550e8400-e29b-41d4-a716-446655441401"),
            sentence_id=SENT_PUB_ID,
            script=PunjabiScript.SHAHMUKHI,
            sentence_text="ایہہ مٹھا سیب اے۔",
            pronunciation_note=None,
        ),
    }
    return {
        "categories": categories,
        "cat_scripts": cat_scripts,
        "letters": letters,
        "letter_scripts": letter_scripts,
        "words": words,
        "word_scripts": word_scripts,
        "sentences": sentences,
        "sentence_scripts": sentence_scripts,
    }


def _build_learning_test_app(monkeypatch: pytest.MonkeyPatch) -> Any:
    test_app = create_app()
    catalog = _sample_catalog()
    fake_session = AsyncMock(spec=AsyncSession)

    async def override_public_session() -> AsyncIterator[AsyncSession]:
        yield fake_session

    test_app.dependency_overrides[get_public_db_session] = override_public_session

    async def fake_list_categories(
        _session: AsyncSession,
        *,
        script: PunjabiScript,
        difficulty_level: DifficultyLevel | None,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[LearningCategory, LearningCategoryScript | None]], int]:
        rows = [
            c
            for c in catalog["categories"]
            if c.is_published
            and (difficulty_level is None or c.difficulty_level == difficulty_level)
        ]
        rows.sort(key=lambda c: (c.sort_order, str(c.id)))
        page = rows[offset : offset + limit]
        return [(c, catalog["cat_scripts"].get((c.id, script))) for c in page], len(rows)

    async def fake_list_alphabets(
        _session: AsyncSession,
        *,
        script: PunjabiScript,
        category_id: UUID | None,
        difficulty_level: DifficultyLevel | None,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[AlphabetLetter, AlphabetLetterScript | None]], int]:
        rows = [
            lt
            for lt in catalog["letters"]
            if lt.is_published
            and (category_id is None or lt.category_id == category_id)
            and (difficulty_level is None or lt.difficulty_level == difficulty_level)
        ]
        paired = [(lt, catalog["letter_scripts"].get((lt.id, script))) for lt in rows]
        paired.sort(
            key=lambda pair: (
                pair[1].letter_order if pair[1] is not None else 10**9,
                str(pair[0].id),
            )
        )
        return paired[offset : offset + limit], len(paired)

    async def fake_list_words(
        _session: AsyncSession,
        *,
        script: PunjabiScript,
        category_id: UUID | None,
        difficulty_level: DifficultyLevel | None,
        starting_letter_id: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[VocabularyWord, VocabularyWordScript | None]], int]:
        rows = []
        for w in catalog["words"]:
            if not w.is_published:
                continue
            if category_id is not None and w.category_id != category_id:
                continue
            if difficulty_level is not None and w.difficulty_level != difficulty_level:
                continue
            ws = catalog["word_scripts"].get((w.id, script))
            if starting_letter_id is not None and (
                ws is None or ws.starting_letter_id != starting_letter_id
            ):
                continue
            rows.append((w, ws))
        rows.sort(key=lambda pair: str(pair[0].id))
        return rows[offset : offset + limit], len(rows)

    async def fake_get_word_detail(
        _session: AsyncSession,
        *,
        word_id: UUID,
        script: PunjabiScript,
    ) -> tuple[
        VocabularyWord,
        VocabularyWordScript | None,
        list[tuple[ExampleSentence, ExampleSentenceScript | None]],
    ] | None:
        word = next(
            (w for w in catalog["words"] if w.id == word_id and w.is_published),
            None,
        )
        if word is None:
            return None
        ws = catalog["word_scripts"].get((word.id, script))
        sents = [
            (s, catalog["sentence_scripts"].get((s.id, script)))
            for s in catalog["sentences"]
            if s.word_id == word.id and s.is_published
        ]
        sents.sort(key=lambda pair: (pair[0].sort_order, str(pair[0].id)))
        return word, ws, sents

    monkeypatch.setattr(
        "app.modules.learning.service.list_published_categories", fake_list_categories
    )
    monkeypatch.setattr(
        "app.modules.learning.service.list_published_alphabets", fake_list_alphabets
    )
    monkeypatch.setattr("app.modules.learning.service.list_published_words", fake_list_words)
    monkeypatch.setattr(
        "app.modules.learning.service.get_published_word_detail", fake_get_word_detail
    )
    return test_app


def test_all_learning_routes_depend_on_public_anon_db_session() -> None:
    for route in learning_router.routes:
        dep_calls = {dep.call for dep in route.dependant.dependencies}
        assert get_public_db_session in dep_calls


@pytest.mark.parametrize(
    ("script", "expected_title"),
    [
        ("shahmukhi", "پنجابی حروفِ تہجی"),
        ("gurmukhi", "ਪੰਜਾਬੀ ਵਰਣਮਾਲਾ"),
        ("roman", "Punjabi Alphabets"),
    ],
)
def test_categories_supports_all_scripts_and_handles_missing_translations(
    monkeypatch: pytest.MonkeyPatch,
    script: str,
    expected_title: str,
) -> None:
    test_app = _build_learning_test_app(monkeypatch)
    with TestClient(test_app) as client:
        resp = client.get(f"/api/v1/learning/categories?script={script}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["pagination"] == {"limit": 20, "offset": 0, "total": 2}
    slugs = [item["slug"] for item in body["data"]]
    assert slugs == ["alphabets", "fruits"]
    assert "draft-cat" not in slugs
    assert body["data"][0]["content"]["title"] == expected_title
    if script != "shahmukhi":
        assert body["data"][1]["content"] is None


def test_alphabets_script_specific_ordering_and_pagination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_app = _build_learning_test_app(monkeypatch)
    with TestClient(test_app) as client:
        shah_resp = client.get(
            f"/api/v1/learning/alphabets?script=shahmukhi&category_id={CAT_ALPHA_ID}"
        )
        gurm_resp = client.get(
            "/api/v1/learning/alphabets?script=gurmukhi&limit=1&offset=1"
        )

    assert shah_resp.status_code == 200
    assert [item["content"]["character"] for item in shah_resp.json()["data"]] == ["ا", "ب"]

    assert gurm_resp.status_code == 200
    gurm_body = gurm_resp.json()
    assert gurm_body["meta"]["pagination"] == {"limit": 1, "offset": 1, "total": 2}
    # In Gurmukhi fixture, ਬ has letter_order=1 and ਅ has letter_order=2, so offset=1 returns ਅ.
    assert gurm_body["data"][0]["content"]["character"] == "ਅ"


def test_words_filtering_and_word_detail_with_published_sentences(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_app = _build_learning_test_app(monkeypatch)
    with TestClient(test_app) as client:
        list_resp = client.get(
            f"/api/v1/learning/words?script=shahmukhi&category_id={CAT_FRUITS_ID}"
        )
        detail_resp = client.get(f"/api/v1/learning/words/{WORD_APPLE_ID}?script=shahmukhi")
        draft_resp = client.get(f"/api/v1/learning/words/{WORD_DRAFT_ID}?script=shahmukhi")
        missing_resp = client.get(
            "/api/v1/learning/words/550e8400-e29b-41d4-a716-446655449999"
        )

    assert list_resp.status_code == 200
    list_data = list_resp.json()["data"]
    assert len(list_data) == 1
    assert list_data[0]["id"] == str(WORD_APPLE_ID)
    assert list_data[0]["content"]["word_text"] == "سیب"

    assert detail_resp.status_code == 200
    detail = detail_resp.json()["data"]
    assert detail["english_meaning"] == "Apple"
    assert len(detail["example_sentences"]) == 1
    assert detail["example_sentences"][0]["id"] == str(SENT_PUB_ID)

    assert draft_resp.status_code == 404
    assert draft_resp.json()["error"]["code"] == "WORD_NOT_FOUND"
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "WORD_NOT_FOUND"


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/learning/categories?script=latin",
        "/api/v1/learning/categories?limit=0",
        "/api/v1/learning/categories?limit=101",
        "/api/v1/learning/categories?offset=-1",
        "/api/v1/learning/alphabets?category_id=not-a-uuid",
        "/api/v1/learning/words/not-a-uuid",
    ],
)
def test_learning_endpoints_validate_query_and_path_params(
    monkeypatch: pytest.MonkeyPatch,
    url: str,
) -> None:
    test_app = _build_learning_test_app(monkeypatch)
    with TestClient(test_app) as client:
        resp = client.get(url)

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_learning_endpoints_reject_write_methods_and_sanitize_db_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_app = create_app()
    with TestClient(test_app) as client:
        assert client.post("/api/v1/learning/categories", json={}).status_code == 405
        assert client.patch(f"/api/v1/learning/words/{WORD_APPLE_ID}", json={}).status_code == 405
        assert client.delete(f"/api/v1/learning/words/{WORD_APPLE_ID}").status_code == 405

    async def failing_session() -> AsyncIterator[AsyncSession]:
        raise SQLAlchemyError("secret db host 10.0.0.12")
        yield AsyncMock(spec=AsyncSession)

    test_app.dependency_overrides[get_public_db_session] = failing_session
    with TestClient(test_app, raise_server_exceptions=False) as client:
        err_resp = client.get(
            "/api/v1/learning/categories",
            headers={"Origin": "http://localhost:3000"},
        )

    assert err_resp.status_code == 500
    assert err_resp.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert err_resp.headers["x-request-id"]
    assert "10.0.0.12" not in err_resp.text
    assert err_resp.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
