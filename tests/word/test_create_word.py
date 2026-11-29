import pytest
from sqlalchemy.exc import IntegrityError

from app.crud.word import create_word, get_word_by_id, get_word_by_word
from tests.conftest import WORD_PAYLOAD, TestSession


async def test_create_word(client, auth_headers):
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)

    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert data["word"] == WORD_PAYLOAD["word"]
    assert data["meaning"] == WORD_PAYLOAD["meaning"]
    assert data["example_sentence"] == WORD_PAYLOAD["example_sentence"]
    assert "user_id" in data
    assert "created_at" in data


async def test_create_word_no_token(client):
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD)

    assert resp.status_code == 401


async def test_create_word_no_meaning(client, auth_headers):
    NO_MEANING_PAYLOAD = {**WORD_PAYLOAD, "meaning": None}
    resp = await client.post(
        "/api/v1/words", json=NO_MEANING_PAYLOAD, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_create_word_blank_word(client, auth_headers):
    blank_WORD_PAYLOAD = {**WORD_PAYLOAD, "word": " "}
    resp = await client.post(
        "/api/v1/words", json=blank_WORD_PAYLOAD, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_create_long_word(client, auth_headers):
    long_WORD_PAYLOAD = {
        **WORD_PAYLOAD,
        "word": "pneumonoultramicroscopicsilicovolcanoconiosis_extraordinarily_long_word_for_testing_validation_limits_1234567890",
    }
    resp = await client.post(
        "/api/v1/words", json=long_WORD_PAYLOAD, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_persistence_word_create(client, auth_headers):
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)

    assert resp.status_code == 201

    data = resp.json()
    assert "id" in data
    assert "user_id" in data
    assert data["word"] == WORD_PAYLOAD["word"]

    async with TestSession() as session:
        word = await get_word_by_id(session, data["user_id"], data["id"])
        assert word is not None
        assert word.word == data["word"]
        assert word.meaning == data["meaning"]
        assert word.example_sentence == data["example_sentence"]
        assert word.user_id == data["user_id"]

        word = await get_word_by_word(session, data["user_id"], data["word"])
        assert word is not None
        assert word.word == data["word"]
        assert word.meaning == data["meaning"]
        assert word.example_sentence == data["example_sentence"]
        assert word.user_id == data["user_id"]


async def test_duplicate_word_rejected(client, auth_headers):
    first = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    second = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)

    assert first.status_code == 201
    assert second.status_code == 409


async def test_different_users_can_create_same_word(
    client, auth_headers, second_auth_headers
):
    first = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    second = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=second_auth_headers
    )

    assert first.status_code == 201
    assert second.status_code == 201


async def test_db_unique_constraint_words_user_id_word(client, auth_headers):
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    assert resp.status_code == 201
    user_id = resp.json()["user_id"]

    async with TestSession() as session:
        with pytest.raises(IntegrityError):
            await create_word(
                session,
                word=WORD_PAYLOAD["word"],
                meaning="duplicate at DB level",
                example_sentence=None,
                user_id=user_id,
            )


async def test_create_word_race_condition_duplicate_returns_409(
    client, auth_headers, monkeypatch
):
    from app.crud import word as word_crud

    first = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    assert first.status_code == 201

    async def _bypass_precheck(db, user_id: int, word: str):
        return None

    monkeypatch.setattr(word_crud, "get_word_by_word", _bypass_precheck)

    raced = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    assert raced.status_code == 409
