import pytest

from tests.conftest import WORD_PAYLOAD


async def test_get_my_words_new_user(client, auth_headers):
    resp = await client.get("/words", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json() == []

async def test_two_words(client, auth_headers):
    WORD_PAYLOAD_2 = {
    "word": "hello 2",
    "meaning": "hello world 2",
    "example_sentence": "hello world 2",
    }

    await client.post("/words", json=WORD_PAYLOAD, headers=auth_headers)
    await client.post("/words", json=WORD_PAYLOAD_2, headers=auth_headers)

    resp = await client.get("/words", headers=auth_headers)

    assert resp.status_code == 200
    assert len(resp.json()) == 2
    word2, word1 = resp.json()
    assert word1["word"] == WORD_PAYLOAD["word"]
    assert word2["word"] == WORD_PAYLOAD_2["word"]
    assert word1["meaning"] == WORD_PAYLOAD["meaning"]
    assert word2["meaning"] == WORD_PAYLOAD_2["meaning"]
    assert word1["example_sentence"] == WORD_PAYLOAD["example_sentence"]
    assert word2["example_sentence"] == WORD_PAYLOAD_2["example_sentence"]

SECOND_PAYLOAD = {
    "username": "reza",
    "email": "reza@example.com",
    "password": "secret456",
    "phone": "09129998877",
}

@pytest.fixture
async def second_auth_headers(client):
    resp = await client.post("/auth/signup", json=SECOND_PAYLOAD)
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}

async def test_ownership_words(client, auth_headers, second_auth_headers):
    await client.post("/words", json=WORD_PAYLOAD, headers=auth_headers)
    resp = await client.get("/words", headers=second_auth_headers)
    assert resp.status_code == 200
    assert resp.json() == []

async def test_get_words_no_token(client):
    resp = await client.get("/words")

    assert resp.status_code == 401