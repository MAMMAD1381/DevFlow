import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.security.jwt import decode_access_token
from app.websockets.manager import manager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/notifications")
async def websocket_notifications(
    websocket: WebSocket,
    token: str = Query(...),
    db: Annotated[AsyncSession, Depends(get_db)] = ...,
):
    # 1. Validate JWT once at connect time
    user_id = decode_access_token(token)
    if user_id is None:
        logger.warning("ws auth failed: invalid token")
        await websocket.close(code=4001)
        return

    # 2. Accept and register connection
    await manager.connect(websocket, user_id)

    # 3. Ping/pong keep-alive loop
    last_ping = datetime.now(UTC)
    try:
        while True:
            now = datetime.now(UTC)

            # Send ping if interval elapsed
            if (now - last_ping).total_seconds() >= settings.ping_interval:
                try:
                    await websocket.send_json({"type": "ping"})
                    last_ping = now
                except Exception:
                    break

            # Wait for next message with timeout
            try:
                data = await websocket.receive_text()
                # Client can send text (e.g., pong response or heartbeat)
                # Currently server→client only, so we just log it
                logger.debug("ws received", extra={"user_id": user_id, "data": data[:100]})
            except Exception:
                # No message received within receive timeout — check if pong timeout exceeded
                if (now - last_ping).total_seconds() >= settings.ping_interval + settings.pong_timeout:
                    logger.warning("ws pong timeout", extra={"user_id": user_id})
                    break
                continue

    except WebSocketDisconnect:
        logger.info("ws client disconnected", extra={"user_id": user_id})
    finally:
        manager.disconnect(websocket, user_id)