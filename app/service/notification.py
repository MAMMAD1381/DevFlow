import logging
from datetime import UTC, datetime

from app.websockets.manager import manager

logger = logging.getLogger(__name__)


async def send_welcome_email(email: str, username: str):
    print(f'welcome email sent to user:{username} with email:{email}')
    logger.info('welcome email sent', extra={'username': username, 'email': email})

async def send_login_email(email: str, username: str, ip: str, device: str):
    print(f'user:{username} logged in from ip:{ip} and device:{device} at:{datetime.now(UTC)}')
    logger.info('login email sent to user', extra={'username': username, 'email': email, 'ip':ip, 'device': device})

async def send_notification_to_user(user_id: int, message: dict):
    """Send a notification to a specific user via WebSocket.

    Business logic layer — decides who gets what, delegates transport
    to the ConnectionManager.
    """
    await manager.push_notification(user_id, message)