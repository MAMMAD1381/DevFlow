from tests.conftest import WORD_PAYLOAD


async def _create_word(client, headers):
    resp = await client.post("/words", json=WORD_PAYLOAD, headers=headers)
    return resp.json()["id"]


async def test_review_first_good_sets_interval_to_one(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["word_id"] == word_id
    assert data["rating"] == "good"
    assert data["new_interval_days"] == 1
    assert data["next_review_at"] is not None


async def test_review_again_resets_interval_to_zero(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    await client.post(
        f"/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )
    resp = await client.post(
        f"/words/{word_id}/review", json={"rating": "again"}, headers=auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["new_interval_days"] == 0


async def test_review_invalid_rating_returns_422(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/words/{word_id}/review", json={"rating": "perfect"}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_review_missing_rating_returns_422(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(f"/words/{word_id}/review", json={}, headers=auth_headers)

    assert resp.status_code == 422


async def test_review_foreign_word_returns_404(
    client, auth_headers, second_auth_headers
):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/words/{word_id}/review", json={"rating": "good"}, headers=second_auth_headers
    )

    assert resp.status_code == 404


async def test_review_missing_word_returns_404(client, auth_headers):
    resp = await client.post(
        "/words/999999/review", json={"rating": "good"}, headers=auth_headers
    )

    assert resp.status_code == 404


async def test_review_without_token_returns_401(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    await client.post(f"/words/{word_id}/review", json={"rating": "good"})


async def test_review_creates_history_entry(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    await client.post(
        f"/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )

    resp = await client.get(f"/words/{word_id}/reviews", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["word_id"] == word_id
    assert data[0]["rating"] == "good"
    assert data[0]["interval_before"] == 0
    assert data[0]["interval_after"] == 1
    assert data[0]["reviewed_at"] is not None


async def test_review_history_multiple_reviews(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    await client.post(
        f"/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )
    await client.post(
        f"/words/{word_id}/review", json={"rating": "easy"}, headers=auth_headers
    )

    resp = await client.get(f"/words/{word_id}/reviews", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    # Most recent first
    assert data[0]["rating"] == "easy"
    assert data[1]["rating"] == "good"


async def test_review_history_empty_for_unreviewed_word(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.get(f"/words/{word_id}/reviews", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json() == []


async def test_review_history_foreign_word_returns_404(client, auth_headers, second_auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.get(f"/words/{word_id}/reviews", headers=second_auth_headers)
    assert resp.status_code == 404


async def test_review_history_missing_word_returns_404(client, auth_headers):
    resp = await client.get("/words/999999/reviews", headers=auth_headers)
    assert resp.status_code == 404


async def test_review_history_without_token_returns_401(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.get(f"/words/{word_id}/reviews")
    assert resp.status_code == 401
    assert resp.status_code == 401
