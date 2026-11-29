from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.crud import word as word_crud
from app.main import app
from app.models.word import Word as Word_model
from tests.conftest import WORD_PAYLOAD, TestSession


async def _create_word(client, headers):
    resp = await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=headers)
    return resp.json()["id"]


async def test_review_first_good_sets_interval_to_one(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/api/v1/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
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
        f"/api/v1/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )
    resp = await client.post(
        f"/api/v1/words/{word_id}/review",
        json={"rating": "again"},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    assert resp.json()["new_interval_days"] == 0


async def test_review_invalid_rating_returns_422(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/api/v1/words/{word_id}/review",
        json={"rating": "perfect"},
        headers=auth_headers,
    )

    assert resp.status_code == 422


async def test_review_missing_rating_returns_422(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/api/v1/words/{word_id}/review", json={}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_review_foreign_word_returns_404(
    client, auth_headers, second_auth_headers
):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(
        f"/api/v1/words/{word_id}/review",
        json={"rating": "good"},
        headers=second_auth_headers,
    )

    assert resp.status_code == 404


async def test_review_missing_word_returns_404(client, auth_headers):
    resp = await client.post(
        "/api/v1/words/999999/review", json={"rating": "good"}, headers=auth_headers
    )

    assert resp.status_code == 404


async def test_review_without_token_returns_401(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.post(f"/api/v1/words/{word_id}/review", json={"rating": "good"})
    assert resp.status_code == 401


async def test_review_creates_history_entry(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    await client.post(
        f"/api/v1/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )

    resp = await client.get(f"/api/v1/words/{word_id}/reviews", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["word_id"] == word_id
    assert data["items"][0]["rating"] == "good"
    assert data["items"][0]["interval_before"] == 0
    assert data["items"][0]["interval_after"] == 1
    assert data["items"][0]["reviewed_at"] is not None


async def test_review_history_multiple_reviews(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    await client.post(
        f"/api/v1/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )
    await client.post(
        f"/api/v1/words/{word_id}/review", json={"rating": "easy"}, headers=auth_headers
    )

    resp = await client.get(f"/api/v1/words/{word_id}/reviews", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2
    # Most recent first
    assert data["items"][0]["rating"] == "easy"
    assert data["items"][1]["rating"] == "good"

    paged = await client.get(
        f"/api/v1/words/{word_id}/reviews",
        params={"offset": 1, "limit": 1},
        headers=auth_headers,
    )
    assert paged.status_code == 200
    paged_data = paged.json()
    assert paged_data["total"] == 2
    assert paged_data["offset"] == 1
    assert paged_data["limit"] == 1
    assert len(paged_data["items"]) == 1
    assert paged_data["items"][0]["rating"] == "good"


async def test_review_history_empty_for_unreviewed_word(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.get(f"/api/v1/words/{word_id}/reviews", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "offset": 0, "limit": 20}


async def test_review_history_foreign_word_returns_404(
    client, auth_headers, second_auth_headers
):
    word_id = await _create_word(client, auth_headers)

    resp = await client.get(
        f"/api/v1/words/{word_id}/reviews", headers=second_auth_headers
    )
    assert resp.status_code == 404


async def test_review_history_missing_word_returns_404(client, auth_headers):
    resp = await client.get("/api/v1/words/999999/reviews", headers=auth_headers)
    assert resp.status_code == 404


async def test_review_history_without_token_returns_401(client, auth_headers):
    word_id = await _create_word(client, auth_headers)

    resp = await client.get(f"/api/v1/words/{word_id}/reviews")
    assert resp.status_code == 401
    assert resp.status_code == 401


async def test_review_rolls_back_word_state_when_history_insert_fails(
    client, auth_headers, monkeypatch
):
    word_id = await _create_word(client, auth_headers)

    async def fail_create_review(*args, **kwargs):
        raise RuntimeError("history insert failed")

    monkeypatch.setattr(word_crud, "create_review", fail_create_review)

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as no_raise_client:
        resp = await no_raise_client.post(
            f"/api/v1/words/{word_id}/review",
            json={"rating": "good"},
            headers=auth_headers,
        )
    assert resp.status_code == 500

    async with TestSession() as session:
        result = await session.execute(
            select(Word_model).where(Word_model.id == word_id)
        )
        word = result.scalar_one()
        assert word.interval_days == 0
        assert word.next_review_at is None

    due_resp = await client.get("/api/v1/words/due", headers=auth_headers)
    assert due_resp.status_code == 200
    assert [w["id"] for w in due_resp.json()["items"]] == [word_id]

    history_resp = await client.get(
        f"/api/v1/words/{word_id}/reviews", headers=auth_headers
    )
    assert history_resp.status_code == 200
    assert history_resp.json() == {"items": [], "total": 0, "offset": 0, "limit": 20}
