from uuid import UUID


async def test_valid_client_request_id_is_preserved(client):
    resp = await client.get(
        "/health/live",
        headers={"x-request-id": "req-123_ABC.01"},
    )
    assert resp.status_code == 200
    assert resp.headers["x-request-id"] == "req-123_ABC.01"


async def test_invalid_or_overlong_request_id_is_replaced_with_uuid(client):
    for bad_value in ("bad value with spaces", "x" * 65, "inject;foo=bar"):
        resp = await client.get(
            "/health/live",
            headers={"x-request-id": bad_value},
        )
        assert resp.status_code == 200
        returned = resp.headers["x-request-id"]
        assert returned != bad_value
        UUID(returned)
