HELLO = {"word": "hello", "meaning": "a greeting", "example_sentence": "hello there"}
WORLD = {"word": "world", "meaning": "the planet", "example_sentence": "blue planet"}


async def _create(client, auth_headers, payload) -> int:
    resp = await client.post("/api/v1/words", json=payload, headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]


async def test_meta_data(client, auth_headers):
    resp = await client.get("/api/v1/words", headers=auth_headers)
    resp = resp.json()
    assert "items" in resp
    assert "total" in resp
    assert "offset" in resp
    assert "limit" in resp


async def test_search_matches_word_substring(client, auth_headers):
    await _create(client, auth_headers, HELLO)
    await _create(client, auth_headers, WORLD)

    resp = await client.get("/api/v1/words", params={"q": "ell"}, headers=auth_headers)

    assert resp.status_code == 200
    assert [w["word"] for w in resp.json()["items"]] == ["hello"]

    upper = await client.get("/api/v1/words", params={"q": "ELL"}, headers=auth_headers)
    assert [w["word"] for w in upper.json()["items"]] == ["hello"]  # case-insensitive


async def test_search_matches_meaning_column(client, auth_headers):
    await _create(client, auth_headers, HELLO)
    await _create(client, auth_headers, WORLD)

    resp = await client.get(
        "/api/v1/words", params={"q": "greet"}, headers=auth_headers
    )

    assert [w["word"] for w in resp.json()["items"]] == ["hello"]


async def test_search_no_match_returns_empty(client, auth_headers):
    await _create(client, auth_headers, HELLO)

    resp = await client.get(
        "/api/v1/words", params={"q": "zzznotfound"}, headers=auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["items"] == []


async def test_search_ignores_example_sentence(client, auth_headers):
    await _create(
        client,
        auth_headers,
        {"word": "cat", "meaning": "feline", "example_sentence": "zorblat napped"},
    )

    resp = await client.get(
        "/api/v1/words", params={"q": "zorblat"}, headers=auth_headers
    )

    assert resp.json()["items"] == []


async def test_empty_and_whitespace_query_return_all(client, auth_headers):
    await _create(client, auth_headers, HELLO)
    await _create(client, auth_headers, WORLD)

    empty = await client.get("/api/v1/words", params={"q": ""}, headers=auth_headers)
    whitespace = await client.get(
        "/api/v1/words", params={"q": "   "}, headers=auth_headers
    )

    assert len(empty.json()["items"]) == 2
    assert len(whitespace.json()["items"]) == 2


async def test_pagination_windows_preserve_order(client, auth_headers):
    for name in ("first", "second", "third"):
        await _create(
            client, auth_headers, {"word": name, "meaning": f"the {name} word"}
        )

    everything = await client.get("/api/v1/words", headers=auth_headers)
    assert len(everything.json()["items"]) == 3

    page1 = await client.get("/api/v1/words", params={"limit": 2}, headers=auth_headers)
    page2 = await client.get(
        "/api/v1/words", params={"limit": 2, "offset": 2}, headers=auth_headers
    )

    # newest first; windows must tile the list without overlap
    assert [w["word"] for w in page1.json()["items"]] == ["third", "second"]
    assert [w["word"] for w in page2.json()["items"]] == ["first"]


async def test_limit_bounds_rejected(client, auth_headers):
    zero = await client.get("/api/v1/words", params={"limit": 0}, headers=auth_headers)
    too_big = await client.get(
        "/api/v1/words", params={"limit": 101}, headers=auth_headers
    )

    assert zero.status_code == 422
    assert too_big.status_code == 422


async def test_negative_offset_rejected(client, auth_headers):
    resp = await client.get(
        "/api/v1/words", params={"offset": -1}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_overlong_query_rejected(client, auth_headers):
    resp = await client.get(
        "/api/v1/words", params={"q": "x" * 101}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_search_is_ownership_scoped(client, auth_headers, second_auth_headers):
    await _create(client, auth_headers, HELLO)  # A owns "hello"

    resp = await client.get(
        "/api/v1/words", params={"q": "ell"}, headers=second_auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["items"] == []


async def test_search_escapes_like_wildcards(client, auth_headers):
    await _create(client, auth_headers, HELLO)
    await _create(
        client,
        auth_headers,
        {"word": "100% pure_test\\slash", "meaning": "literal symbols"},
    )

    pct = await client.get("/api/v1/words", params={"q": "%"}, headers=auth_headers)
    underscore = await client.get(
        "/api/v1/words", params={"q": "_"}, headers=auth_headers
    )
    backslash = await client.get(
        "/api/v1/words", params={"q": "\\"}, headers=auth_headers
    )

    assert [w["word"] for w in pct.json()["items"]] == ["100% pure_test\\slash"]
    assert [w["word"] for w in underscore.json()["items"]] == ["100% pure_test\\slash"]
    assert [w["word"] for w in backslash.json()["items"]] == ["100% pure_test\\slash"]
