import asyncio
import json

from app.rabbitmq import RabbitMQ

_REAL_PUBLISH = RabbitMQ.publish
_REAL_PUBLISH_FANOUT = RabbitMQ.publish_fanout


class _FakeMessage:
    def __init__(self, body: bytes):
        self.body = body
        self.acked = False
        self.nacked = False
        self.requeue = None

    async def ack(self):
        self.acked = True

    async def nack(self, requeue: bool = True):
        self.nacked = True
        self.requeue = requeue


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
    msg_ok_1 = _FakeMessage(json.dumps({"job_id": "1"}).encode())
    msg_bad = _FakeMessage(b"not-valid-json")
    msg_ok_2 = _FakeMessage(json.dumps({"job_id": "2"}).encode())
    channel = _FakeChannel([msg_ok_1, msg_bad, msg_ok_2])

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
        return True

    monkeypatch.setattr(RabbitMQ, "init", _fake_init)
    monkeypatch.setattr(RabbitMQ, "get_channel", _fake_get_channel)
    monkeypatch.setattr(rabbitmq_module.asyncio, "sleep", _fast_sleep)

    await RabbitMQ.consume("devflow_notifications", _callback)

    assert init_attempts == 2
    assert channel.declared == [("devflow_notifications", True)]
    assert received == [{"job_id": "1"}, {"job_id": "2"}]
    assert msg_ok_1.acked is True
    assert msg_bad.nacked is True and msg_bad.requeue is False
    assert msg_ok_2.acked is True


async def test_rabbitmq_consume_continues_after_callback_error(monkeypatch):
    msg1 = _FakeMessage(json.dumps({"job_id": "1"}).encode())
    msg2 = _FakeMessage(json.dumps({"job_id": "2"}).encode())
    channel = _FakeChannel([msg1, msg2])

    calls = []

    async def _callback(payload: dict):
        calls.append(payload["job_id"])
        if payload["job_id"] == "1":
            raise RuntimeError("temporary callback failure")
        return True

    def _fake_get_channel():
        return channel

    monkeypatch.setattr(RabbitMQ, "get_channel", _fake_get_channel)

    await RabbitMQ.consume("devflow_notifications", _callback)

    assert calls == ["1", "2"]
    assert msg1.nacked is True and msg1.requeue is True
    assert msg2.acked is True


async def test_rabbitmq_consume_nacks_with_requeue_when_callback_returns_false(
    monkeypatch,
):
    msg1 = _FakeMessage(json.dumps({"job_id": "1"}).encode())
    msg2 = _FakeMessage(json.dumps({"job_id": "2"}).encode())
    channel = _FakeChannel([msg1, msg2])

    async def _callback(payload: dict):
        return payload["job_id"] != "1"

    monkeypatch.setattr(RabbitMQ, "get_channel", lambda: channel)

    await RabbitMQ.consume("devflow_notifications", _callback)

    assert msg1.nacked is True and msg1.requeue is True and msg1.acked is False
    assert msg2.acked is True and msg2.nacked is False


async def test_rabbitmq_publish_returns_false_when_disconnected_or_error(
    monkeypatch, caplog
):
    monkeypatch.setattr(RabbitMQ, "get_channel", lambda: None)
    with caplog.at_level("WARNING"):
        assert await _REAL_PUBLISH("devflow_notifications", {"job_id": "1"}) is False
    assert "skipping publish" in caplog.text

    class _FailingExchange:
        async def publish(self, message, routing_key=""):
            raise RuntimeError("broker down")

    class _FailingChannel:
        is_closed = False
        default_exchange = _FailingExchange()

        async def declare_queue(self, name, durable=True):
            return None

    failing = _FailingChannel()
    monkeypatch.setattr(RabbitMQ, "get_channel", lambda: failing)
    caplog.clear()
    with caplog.at_level("WARNING"):
        assert await _REAL_PUBLISH("devflow_notifications", {"job_id": "2"}) is False
    assert "rabbitmq publish failed" in caplog.text

    class _WorkingExchange:
        def __init__(self):
            self.sent = []

        async def publish(self, message, routing_key=""):
            self.sent.append((json.loads(message.body.decode()), routing_key))

    class _WorkingChannel:
        is_closed = False

        def __init__(self):
            self.default_exchange = _WorkingExchange()

        async def declare_queue(self, name, durable=True):
            return None

    working = _WorkingChannel()
    monkeypatch.setattr(RabbitMQ, "get_channel", lambda: working)
    assert await _REAL_PUBLISH("devflow_notifications", {"job_id": "3"}) is True
    assert working.default_exchange.sent == [({"job_id": "3"}, "devflow_notifications")]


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
