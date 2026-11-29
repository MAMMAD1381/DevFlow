import logging
from contextlib import suppress

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from app.config import settings

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self, max_connections_per_user: int | None = None):
        # user_id -> list of active WebSocket connections
        self.active_connections: dict[int, list[WebSocket]] = {}
        self.max_connections_per_user = (
            max_connections_per_user
            if max_connections_per_user is not None
            else settings.ws_max_connections_per_user
        )

    async def connect(self, websocket: WebSocket, user_id: int) -> bool:
        existing = self.active_connections.get(user_id, [])
        if (
            self.max_connections_per_user > 0
            and len(existing) >= self.max_connections_per_user
        ):
            logger.warning(
                "ws connection limit exceeded for user",
                extra={
                    "user_id": user_id,
                    "limit": self.max_connections_per_user,
                },
            )
            with suppress(Exception):
                await websocket.close(code=4008)
            return False

        app_state = getattr(websocket, "application_state", None)
        if app_state != WebSocketState.CONNECTED:
            await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
        logger.info("ws connected", extra={"user_id": user_id})
        return True

    def disconnect(self, websocket: WebSocket, user_id: int):
        if user_id in self.active_connections:
            try:
                self.active_connections[user_id].remove(websocket)
            except ValueError:
                pass
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
        logger.info("ws disconnected", extra={"user_id": user_id})

    async def disconnect_user(self, user_id: int, code: int = 4001) -> None:
        connections = self.active_connections.pop(user_id, [])
        for connection in connections:
            with suppress(Exception):
                await connection.close(code=code)
        if connections:
            logger.info(
                "ws disconnected all connections for user",
                extra={"user_id": user_id, "count": len(connections)},
            )

    async def push_notification(self, user_id: int, message: dict):
        connections = list(self.active_connections.get(user_id, []))
        if not connections:
            return
        dead = []
        for connection in connections:
            try:
                await connection.send_json(message)
            except Exception:
                dead.append(connection)
        for connection in dead:
            self.disconnect(connection, user_id)

    async def broadcast_notification(self, message: dict):
        for user_id in list(self.active_connections.keys()):
            await self.push_notification(user_id, message)
