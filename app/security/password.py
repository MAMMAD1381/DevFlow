# security/password.py

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor

from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()

_PASSWORD_WORKERS = min(4, max(2, os.cpu_count() or 2))
_PASSWORD_EXECUTOR = ThreadPoolExecutor(
    max_workers=_PASSWORD_WORKERS,
    thread_name_prefix="argon2",
)


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


async def hash_password_async(password: str) -> str:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_PASSWORD_EXECUTOR, hash_password, password)


async def verify_password_async(password: str, hashed_password: str) -> bool:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        _PASSWORD_EXECUTOR,
        verify_password,
        password,
        hashed_password,
    )
