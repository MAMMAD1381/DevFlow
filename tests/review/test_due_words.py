from tests.conftest import WORD_PAYLOAD


async def test_due_words_empty_for_new_user(client, auth_headers):
    resp = await client.get("/api/v1/words/due", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "offset": 0, "limit": 20}


async def test_new_word_is_immediately_due(client, auth_headers):
    await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)

    resp = await client.get("/api/v1/words/due", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["word"] == WORD_PAYLOAD["word"]
    assert data["items"][0]["interval_days"] == 0
    assert data["items"][0]["next_review_at"] is None


async def test_reviewed_word_leaves_due_list(client, auth_headers):
    created = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers
    )
    word_id = created.json()["id"]

    await client.post(
        f"/api/v1/words/{word_id}/review", json={"rating": "good"}, headers=auth_headers
    )
    resp = await client.get("/api/v1/words/due", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "offset": 0, "limit": 20}


async def test_word_with_again_rating_stays_due(client, auth_headers):
    created = await client.post(
        "/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers
    )
    word_id = created.json()["id"]

    await client.post(
        f"/api/v1/words/{word_id}/review",
        json={"rating": "again"},
        headers=auth_headers,
    )
    resp = await client.get("/api/v1/words/due", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["interval_days"] == 0
    assert data["items"][0]["next_review_at"] is not None


async def test_due_words_are_scoped_to_owner(client, auth_headers, second_auth_headers):
    await client.post("/api/v1/words", json=WORD_PAYLOAD, headers=auth_headers)

    resp = await client.get("/api/v1/words/due", headers=second_auth_headers)

    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "offset": 0, "limit": 20}


async def test_due_words_without_token_returns_401(client):
    resp = await client.get("/api/v1/words/due")

    assert resp.status_code == 401


async def test_due_words_pagination_and_bounds(client, auth_headers):
    for name in ("alpha", "beta", "gamma"):
        resp = await client.post(
            "/api/v1/words",
            json={"word": name, "meaning": f"meaning {name}"},
            headers=auth_headers,
        )
        assert resp.status_code == 201

    page1 = await client.get(
        "/api/v1/words/due", params={"offset": 0, "limit": 2}, headers=auth_headers
    )
    page2 = await client.get(
        "/api/v1/words/due", params={"offset": 2, "limit": 2}, headers=auth_headers
    )

    assert page1.status_code == 200
    assert page2.status_code == 200
    p1 = page1.json()
    p2 = page2.json()
    assert p1["total"] == 3
    assert p1["offset"] == 0
    assert p1["limit"] == 2
    assert len(p1["items"]) == 2
    assert p2["total"] == 3
    assert len(p2["items"]) == 1
    assert {w["word"] for w in p1["items"] + p2["items"]} == {"alpha", "beta", "gamma"}

    bad_limit = await client.get(
        "/api/v1/words/due", params={"limit": 101}, headers=auth_headers
    )
    bad_offset = await client.get(
        "/api/v1/words/due", params={"offset": -1}, headers=auth_headers
    )
    assert bad_limit.status_code == 422
    assert bad_offset.status_code == 422
