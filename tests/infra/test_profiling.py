import sys
import types

import app.profiling as profiling_module


def test_setup_profiling_disabled_when_server_address_empty(monkeypatch):
    monkeypatch.setattr(profiling_module._state, "initialized", False)
    assert (
        profiling_module.setup_profiling(
            service_name="devflow-api",
            environment="development",
            server_address="",
        )
        is False
    )
    assert (
        profiling_module.setup_profiling(
            service_name="devflow-api",
            environment="development",
            server_address=None,
        )
        is False
    )


def test_setup_profiling_configures_pyroscope_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(profiling_module._state, "initialized", False)
    calls: list[dict] = []

    fake_pyroscope = types.SimpleNamespace(
        configure=lambda **kwargs: calls.append(kwargs)
    )
    monkeypatch.setitem(sys.modules, "pyroscope", fake_pyroscope)

    first = profiling_module.setup_profiling(
        service_name="devflow-api",
        environment="development",
        server_address="http://pyroscope:4040",
    )
    second = profiling_module.setup_profiling(
        service_name="devflow-api",
        environment="development",
        server_address="http://pyroscope:4040",
    )

    assert first is True
    assert second is True
    assert calls == [
        {
            "application_name": "devflow-api",
            "server_address": "http://pyroscope:4040",
            "tags": {"environment": "development"},
        }
    ]


def test_setup_profiling_handles_configuration_errors(monkeypatch, caplog):
    monkeypatch.setattr(profiling_module._state, "initialized", False)

    def _boom(**kwargs):
        raise RuntimeError("collector unreachable")

    monkeypatch.setitem(
        sys.modules, "pyroscope", types.SimpleNamespace(configure=_boom)
    )

    ok = profiling_module.setup_profiling(
        service_name="devflow-worker",
        environment="development",
        server_address="http://pyroscope:4040",
    )

    assert ok is False
    assert "pyroscope profiling initialization failed" in caplog.text
