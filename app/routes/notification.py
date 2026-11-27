import asyncio
import logging
from contextlib import suppress

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.config import settings
from app.crud import user as user_crud
from app.database import SessionLocal
from app.security.jwt import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter()


async def _user_exists(user_id: int) -> bool:
    async with SessionLocal() as db:
        return await user_crud.get_user_by_id(db, user_id) is not None


@router.websocket("/ws/notifications")
async def websocket_notifications(
    websocket: WebSocket,
    token: str = Query(...),
):
    # 1. Validate JWT and verify user still exists at connect time
    user_id = decode_access_token(token)
    if user_id is None or not await _user_exists(user_id):
        logger.warning("ws auth failed: invalid token or missing user")
        await websocket.close(code=4001)
        return

    # 2. Accept and register connection
    manager = websocket.app.state.manager
    await manager.connect(websocket, user_id)

    # 3. Ping/pong keep-alive loop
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