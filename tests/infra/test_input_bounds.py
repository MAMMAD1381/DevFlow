import pytest

OVERFLOW_INT32 = 2_147_483_648
OVERFLOW_INT64 = 9_223_372_036_854_775_808


@pytest.mark.parametrize("bad_id", [0, -1, OVERFLOW_INT32, OVERFLOW_INT64])
async def test_word_id_bounds_return_422(client, auth_headers, bad_id):
    assert (
        await client.get(f"/api/v1/words/{bad_id}", headers=auth_headers)
    ).status_code == 422
    assert (
        await client.patch(
            f"/api/v1/words/{bad_id}", json={"word": "ok"}, headers=auth_headers
        )
    ).status_code == 422
    assert (
        await client.delete(f"/api/v1/words/{bad_id}", headers=auth_headers)
    ).status_code == 422
    assert (
        await client.post(
            f"/api/v1/words/{bad_id}/review",
            json={"rating": "good"},
            headers=auth_headers,
        )
    ).status_code == 422
    assert (
        await client.get(f"/api/v1/words/{bad_id}/reviews", headers=auth_headers)
    ).status_code == 422


@pytest.mark.parametrize("bad_offset", [-1, OVERFLOW_INT32, OVERFLOW_INT64])
async def test_pagination_offset_bounds_return_422(
    client, auth_headers, admin_headers, bad_offset
):
    assert (
        await client.get(
            "/api/v1/words", params={"offset": bad_offset}, headers=auth_headers
        )
    ).status_code == 422
    assert (
        await client.get(
            "/api/v1/words/due", params={"offset": bad_offset}, headers=auth_headers
        )
    ).status_code == 422
    assert (
        await client.get(
            "/api/v1/words/1/reviews",
            params={"offset": bad_offset},
            headers=auth_headers,
        )
    ).status_code == 422
    assert (
        await client.get(
            "/api/v1/admin/users",
            params={"offset": bad_offset},
            headers=admin_headers,
        )
    ).status_code == 422


async def test_nul_bytes_rejected_with_422(client, auth_headers):
    assert (
        await client.get("/api/v1/words", params={"q": "a\x00b"}, headers=auth_headers)
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/words",
            json={"word": "a\x00b", "meaning": "test"},
            headers=auth_headers,
        )
    ).status_code == 422
    assert (
        await client.patch(
            "/api/v1/users/me",
            json={"username": "bad\x00name"},
            headers=auth_headers,
        )
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/auth/signup",
            json={
                "username": "bad\x00name",
                "email": "nulcheck@example.com",
                "password": "Password123!",
            },
        )
    ).status_code == 422
