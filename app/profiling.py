import logging

logger = logging.getLogger(__name__)


class _ProfilingState:
    initialized: bool = False


_state = _ProfilingState()


def setup_profiling(
    *,
    service_name: str,
    environment: str = "development",
    server_address: str | None = None,
) -> bool:
    """Initialize Pyroscope continuous profiling when a server address is set."""
    if not server_address:
        return False
    if _state.initialized:
        return True

    try:
        import pyroscope

        pyroscope.configure(
            application_name=service_name,
            server_address=server_address,
            tags={"environment": environment},
        )
    except Exception as exc:
        logger.warning(
            "pyroscope profiling initialization failed: %s",
            exc,
            extra={"server_address": server_address, "error": str(exc)},
        )
        return False

    _state.initialized = True
    logger.info(
        "pyroscope continuous profiling enabled",
        extra={"application_name": service_name, "server_address": server_address},
    )
    return True
