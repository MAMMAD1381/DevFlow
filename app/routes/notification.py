import asyncio
import logging
from contextlib import suppress

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.crud import user as user_crud
from app.database import SessionLocal
from app.middleware.rate_limit import check_sliding_window_limit
from app.security.jwt import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter()


async def _user_exists(user_id: int) -> bool:
    async with SessionLocal() as db:
        return await user_crud.get_user_by_id(db, user_id) is not None


@router.websocket("/ws/notifications")
async def websocket_notifications(websocket: WebSocket):
    # 1. Connect-time rate limit
    if settings.rate_limit_enabled:
        client_ip = websocket.client.host if websocket.client else "unknown"
        allowed, _retry_after = await check_sliding_window_limit(
            f"rl:ws:{client_ip}",
            limit=settings.rate_limit_ws_requests,
            window=settings.rate_limit_ws_window,
        )
        if allowed is None:
            await websocket.close(code=4503)
            return
        if not allowed:
            logger.warning(
                "ws connect rate limit exceeded",
                extra={"client_ip": client_ip},
            )
            await websocket.close(code=4008)
            return

    # 2. Accept and authenticate via first message (keeps JWT out of URLs/logs)
    await websocket.accept()
    try:
        raw_auth = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=settings.ws_auth_timeout,
        )
    except (TimeoutError, WebSocketDisconnect, RuntimeError, ValueError):
        logger.warning("ws auth failed: missing or invalid auth message")
        with suppress(Exception):
            await websocket.close(code=4001)
        return

    if not isinstance(raw_auth, dict) or raw_auth.get("type") != "auth":
        logger.warning("ws auth failed: first message must be type=auth")
        with suppress(Exception):
            await websocket.close(code=4001)
        return

    token = raw_auth.get("token")
    user_id = decode_access_token(token) if isinstance(token, str) else None
    if user_id is None or not await _user_exists(user_id):
        logger.warning("ws auth failed: invalid token or missing user")
        with suppress(Exception):
            await websocket.close(code=4001)
        return

    # 3. Register connection (enforces per-user cap)
    manager = websocket.app.state.manager
    if not await manager.connect(websocket, user_id):
        return

    # 4. Ping/pong keep-alive loop
    loop = asyncio.get_running_loop()
    last_activity = loop.time()
    last_ping: float | None = None

    try:
        while True:
            now = loop.time()
            if last_ping is None:
                wait_seconds = max(
                    0.0, settings.ping_interval - (now - last_activity)
                )
            else:
                wait_seconds = max(0.0, settings.pong_timeout - (now - last_ping))

            try:
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=wait_seconds,
                )
                last_activity = loop.time()
                last_ping = None
                logger.debug(
                    "ws received",
                    extra={"user_id": user_id, "data": data[:100]},
                )
            except TimeoutError:
                if last_ping is None:
                    try:
                        await websocket.send_json({"type": "ping"})
                    except Exception:
                        break
                    last_ping = loop.time()
                else:
                    logger.warning("ws pong timeout", extra={"user_id": user_id})
                    with suppress(Exception):
                        await websocket.close(code=1001)
                    break

    except (WebSocketDisconnect, RuntimeError):
        logger.info("ws client disconnected", extra={"user_id": user_id})
    finally:
        manager.disconnect(websocket, user_id)