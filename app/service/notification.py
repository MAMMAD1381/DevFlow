import logging
from datetime import UTC, datetime

logger = logging.getLogger(__name__)


async def send_welcome_email(email: str, username: str):
    print(f'welcome email sent to user:{username} with email:{email}')
    logger.info('welcome email sent', extra={'username': username, 'email': email})

async def send_login_email(email: str, username: str, ip: str, device: str):
    print(f'user:{username} logged in from ip:{ip} and device:{device} at:{datetime.now(UTC)}')
    logger.info('login email sent to user', extra={'username': username, 'email': email, 'ip':ip, 'device': device})