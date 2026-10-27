from app.database import log_pool_stats
from app.main import app


def test_log_pool_stats_runs_without_error():
    log_pool_stats()


def test_app_has_lifespan_configured():
    assert app.router.lifespan_context is not None