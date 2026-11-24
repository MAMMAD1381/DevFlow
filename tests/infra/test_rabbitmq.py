import asyncio
import json

from app.rabbitmq import RabbitMQ

_REAL_PUBLISH_FANOUT = RabbitMQ.publish_fanout


class _FakeProcessCtx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeMessage:
    def __init__(self, body: bytes):
        self.body = body

    def process(self):
        return _FakeProcessCtx()


class _FakeQueueIter:
    def __init__(self, messages):
        self._iter = iter(messages)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration as exc:
            raise StopAsyncIteration from exc


class _FakeQueue:
    def __init__(self, messages):
        self._messages = messages

    def iterator(self):
        return _FakeQueueIter(self._messages)


class _FakeChannel:
    def __init__(self, messages):
        self.declared = []
        self._messages = messages

    async def declare_queue(self, name, durable=True):
        self.declared.append((name, durable))
        return _FakeQueue(self._messages)


async def test_rabbitmq_consume_retries_init_and_handles_bad_json(monkeypatch):
    import app.rabbitmq as rabbitmq_module

    real_sleep = asyncio.sleep
    channel = _FakeChannel(
        [
            _FakeMessage(json.dumps({"job_id": "1"}).encode()),
            _FakeMessage(b"not-valid-json"),
            _FakeMessage(json.dumps({"job_id": "2"}).encode()),
        ]
    )

    init_attempts = 0
    channel_ready = False
    received = []

    async def _fake_init():
        nonlocal init_attempts, channel_ready
        init_attempts += 1
        if init_attempts >= 2:
            channel_ready = True

    def _fake_get_channel():
        return channel if channel_ready else None

    async def _fast_sleep(_seconds):
        await real_sleep(0)

    async def _callback(payload: dict):
        received.append(payload)

    monkeypatch.setattr(RabbitMQ, "init", _fake_init)
    monkeypatch.setattr(RabbitMQ, "get_channel", _fake_get_channel)
    monkeypatch.setattr(rabbitmq_module.asyncio, "sleep", _fast_sleep)

    await RabbitMQ.consume("devflow_notifications", _callback)

    assert init_attempts == 2
    assert channel.declared == [("devflow_notifications", True)]
    assert received == [{"job_id": "1"}, {"job_id": "2"}]


async def test_rabbitmq_consume_continues_after_callback_error(monkeypatch):
    channel = _FakeChannel(
        [
            _FakeMessage(json.dumps({"job_id": "1"}).encode()),
            _FakeMessage(json.dumps({"job_id": "2"}).encode()),
        ]
    )

    calls = []

    async def _callback(payload: dict):
        calls.append(payload["job_id"])
        if payload["job_id"] == "1":
            raise RuntimeError("temporary callback failure")

    def _fake_get_channel():
        return channel

    monkeypatch.setattr(RabbitMQ, "get_channel", _fake_get_channel)

    await RabbitMQ.consume("devflow_notifications", _callback)

    assert calls == ["1", "2"]

async def test_rabbitmq_publish_fanout_declares_exchange_and_publishes(
    monkeypatch,
):
    published = []

    class _FakeExchange:
        async def publish(self, message, routing_key=""):
            published.append((json.loads(message.body.decode()), routing_key))

    class _FakePublishChannel:
        def __init__(self):
            self.exchanges = []

        async def declare_exchange(self, name, exchange_type, durable=True):
            self.exchanges.append((name, exchange_type, durable))
            return _FakeExchange()

    fake_channel = _FakePublishChannel()

    def _fake_get_channel():
        return fake_channel

    monkeypatch.setattr(RabbitMQ, "get_channel", _fake_get_channel)

    await _REAL_PUBLISH_FANOUT(
        "devflow_job_completed_fanout",
        {"user_id": 1, "notification": {"type": "welcome_email"}},
    )

    assert len(fake_channel.exchanges) == 1
    assert fake_channel.exchanges[0][0] == "devflow_job_completed_fanout"
    assert published == [
        ({"user_id": 1, "notification": {"type": "welcome_email"}}, "")
    ]