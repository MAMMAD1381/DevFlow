from tests.conftest import WORD_PAYLOAD


async def _create_word(client, auth_headers) -> int:
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]


async def test_partial_update_changes_only_sent_fields(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}",
        json={"meaning": "new meaning"},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["meaning"] == "new meaning"
    assert data["word"] == WORD_PAYLOAD["word"]
    assert data["example_sentence"] == WORD_PAYLOAD["example_sentence"]


async def test_update_word_and_meaning_together(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}",
        json={"word": "world", "meaning": "earth"},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["word"] == "world"
    assert data["meaning"] == "earth"


async def test_clear_example_sentence_with_explicit_null(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}",
        json={"example_sentence": None},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    assert resp.json()["example_sentence"] is None


async def test_explicit_null_word_rejected(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}", json={"word": None}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_blank_string_word_rejected(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}", json={"word": "   "}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_too_long_meaning_rejected(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}", json={"meaning": "x" * 1001}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_empty_body_changes_nothing(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(f"/api/v1/words/{word_id}", json={}, headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["word"] == WORD_PAYLOAD["word"]
    assert data["meaning"] == WORD_PAYLOAD["meaning"]
    assert data["example_sentence"] == WORD_PAYLOAD["example_sentence"]


async def test_update_foreign_word_returns_404_and_changes_nothing(
    client, auth_headers, second_auth_headers
):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(
        f"/api/v1/words/{word_id}",
        json={"meaning": "hacked"},
        headers=second_auth_headers,
    )
    assert resp.status_code == 404

    # the failed attempt must not have written anything
    owner_view = await client.get(f"/api/v1/words/{word_id}", headers=auth_headers)
    assert owner_view.json()["meaning"] == WORD_PAYLOAD["meaning"]


async def test_update_without_token(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.patch(f"/api/v1/words/{word_id}", json={"meaning": "x"})

    assert resp.status_code == 401


async def test_update_word_to_existing_word_returns_409(client, auth_headers):
    await _create_word(client, auth_headers)
    second = await client.post(
        "/api/v1/words",
        json={"word": "world", "meaning": "earth", "example_sentence": None},
        headers=auth_headers,
    )
    assert second.status_code == 201
    second_id = second.json()["id"]

    resp = await client.patch(
        f"/api/v1/words/{second_id}",
        json={"word": WORD_PAYLOAD["word"]},
        headers=auth_headers,
    )
    assert resp.status_code == 409
