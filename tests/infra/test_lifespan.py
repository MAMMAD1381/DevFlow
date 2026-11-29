import asyncio
from unittest.mock import AsyncMock

from app.config import settings
from app.database import log_pool_stats
from app.main import app
from app.websockets.consumer import consume_job_completed
from app.websockets.manager import ConnectionManager


def test_log_pool_stats_runs_without_error():
    log_pool_stats()


def test_app_has_lifespan_configured():
    assert app.router.lifespan_context is not None


async def test_lifespan_refuses_production_invalid_secrets(monkeypatch):
    import pytest

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "secret_key", "too-short")

    with pytest.raises(RuntimeError, match="Refusing to start in production"):
        async with app.router.lifespan_context(app):
            pass


async def test_consume_job_completed_reconnects_and_cancels(monkeypatch):
    import app.websockets.consumer as consumer_module

    real_sleep = asyncio.sleep
    connected = asyncio.Event()
    open_attempts = 0
    closed_channels = 0

    class _FakeChannel:
        def __init__(self, should_fail: bool):
            self.is_closed = False
            self._should_fail = should_fail

        async def declare_queue(
            self, name="", durable=True, exclusive=False, auto_delete=False
        ):
            if self._should_fail:
                raise RuntimeError("broker connection lost")

            class _FakeQueue:
                async def bind(self_inner, exchange):
                    return None

                def iterator(self_inner):
                    class _Iter:
                        async def __aenter__(self_ctx):
                            connected.set()
                            await real_sleep(10)
                            return self_ctx

                        async def __aexit__(self_ctx, exc_type, exc, tb):
                            return False

                        def __aiter__(self_ctx):
                            return self_ctx

                        async def __anext__(self_ctx):
                            raise StopAsyncIteration

                    return _Iter()

            return _FakeQueue()

        async def close(self):
            nonlocal closed_channels
            self.is_closed = True
            closed_channels += 1

        async def declare_exchange(self, name, exchange_type, durable=True):
            return object()

    async def _fake_open_channel(*, prefetch_count=1):
        nonlocal open_attempts
        open_attempts += 1
        return _FakeChannel(should_fail=(open_attempts == 1))

    async def _fast_sleep(_seconds):
        await real_sleep(0)

    monkeypatch.setattr(consumer_module.RabbitMQ, "open_channel", _fake_open_channel)
    monkeypatch.setattr(consumer_module.RabbitMQ, "init", AsyncMock())
    monkeypatch.setattr(consumer_module.asyncio, "sleep", _fast_sleep)

    task = asyncio.create_task(consume_job_completed(ConnectionManager()))
    await asyncio.wait_for(connected.wait(), timeout=1.0)
    assert open_attempts >= 2

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    assert closed_channels >= 1
