from tests.conftest import WORD_PAYLOAD


async def test_get_own_word(client, auth_headers):
    created = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers
    )
    word_id = created.json()["id"]

    resp = await client.get(f"/api/v1/words/{word_id}", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == word_id
    assert "user_id" in data
    assert data["word"] == WORD_PAYLOAD["word"]
    assert data["meaning"] == WORD_PAYLOAD["meaning"]
    assert data["example_sentence"] == WORD_PAYLOAD["example_sentence"]
    assert "created_at" in data


async def test_get_foreign_word_returns_404(client, auth_headers, second_auth_headers):
    created = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers
    )

    resp = await client.get(
        f"/api/v1/words/{created.json()['id']}", headers=second_auth_headers
    )

    assert resp.status_code == 404


async def test_get_missing_word_returns_404(client, auth_headers):
    resp = await client.get("/api/v1/words/999999", headers=auth_headers)

    assert resp.status_code == 404


async def test_404_is_identical_for_foreign_and_missing(
    client, auth_headers, second_auth_headers
):
    created = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers
    )

    foreign = await client.get(
        f"/api/v1/words/{created.json()['id']}", headers=second_auth_headers
    )
    missing = await client.get("/api/v1/words/999999", headers=auth_headers)

    assert foreign.status_code == missing.status_code == 404
    # a foreign word must be indistinguishable from a nonexistent one,
    # or the API leaks which ids exist (id enumeration)
    assert foreign.json() == missing.json()


async def test_get_word_without_token(client, auth_headers):
    created = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers
    )

    resp = await client.get(f"/api/v1/words/{created.json()['id']}")

    assert resp.status_code == 401


async def test_get_word_with_non_int_id(client, auth_headers):
    resp = await client.get("/api/v1/words/abc", headers=auth_headers)

    assert resp.status_code == 422
