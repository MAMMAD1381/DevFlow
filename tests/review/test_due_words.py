from tests.conftest import WORD_PAYLOAD


async def test_due_words_empty_for_new_user(client, auth_headers):
    resp = await client.get("/words/due", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json() == []


async def test_new_word_is_immediately_due(client, auth_headers):
    await client.post("/words", json=WORD_PAYLOAD, headers=auth_headers)

    resp = await client.get("/words/due", headers=auth_headers)

    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["word"] == WORD_PAYLOAD["word"]
    assert resp.json()[0]["interval_days"] == 0
    assert resp.json()[0]["next_review_at"] is None


async def test_reviewed_word_leaves_due_list(client, auth_headers):
    created = await client.post("/words", json=WORD_PAYLOAD, headers=auth_headers)
    word_id = created.json()["id"]

    await client.post(
        f"/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )
    resp = await client.get("/words/due", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json() == []


async def test_word_with_again_rating_stays_due(client, auth_headers):
    created = await client.post("/words", json=WORD_PAYLOAD, headers=auth_headers)
    word_id = created.json()["id"]

    await client.post(
        f"/words/{word_id}/review", json={"rating": "again"}, headers=auth_headers
    )
    resp = await client.get("/words/due", headers=auth_headers)

    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["interval_days"] == 0
    assert resp.json()[0]["next_review_at"] is not None


async def test_due_words_are_scoped_to_owner(
    client, auth_headers, second_auth_headers
):
    await client.post("/words", json=WORD_PAYLOAD, headers=auth_headers)

    resp = await client.get("/words/due", headers=second_auth_headers)

    assert resp.status_code == 200
    assert resp.json() == []


async def test_due_words_without_token_returns_401(client):
    resp = await client.get("/words/due")

    assert resp.status_code == 401
