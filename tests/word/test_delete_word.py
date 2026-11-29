from tests.conftest import WORD_PAYLOAD


async def _create_word(client, auth_headers) -> int:
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]


async def test_actually_deletes_word(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.delete(f"/api/v1/words/{word_id}", headers=auth_headers)

    assert resp.status_code == 204

    resp = await client.get(f"/api/v1/words/{word_id}", headers=auth_headers)
    assert resp.status_code == 404


async def test_delete_foreign_word_returns_404(
    client, auth_headers, second_auth_headers
):
    word_id = await _create_word(client, auth_headers)

    resp = await client.delete(f"/api/v1/words/{word_id}", headers=second_auth_headers)

    assert resp.status_code == 404

    resp = await client.get(f"/api/v1/words/{word_id}", headers=auth_headers)
    assert resp.status_code == 200


async def test_delete_missing_word_returns_404(client, auth_headers):
    resp = await client.delete("/api/v1/words/999999", headers=auth_headers)

    assert resp.status_code == 404


async def test_delete_word_twice_returns_404(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.delete(f"/api/v1/words/{word_id}", headers=auth_headers)

    assert resp.status_code == 204

    resp = await client.delete(f"/api/v1/words/{word_id}", headers=auth_headers)

    assert resp.status_code == 404


async def test_delete_without_token(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.delete(f"/api/v1/words/{word_id}")

    assert resp.status_code == 401
