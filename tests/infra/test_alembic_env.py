from alembic.config import Config

from alembic import command


def test_alembic_offline_uses_configured_database_url(monkeypatch, capsys):
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", "sqlite:///ignored_offline.db")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://devflow:devflow@localhost:5432/devflow",
    )

    command.upgrade(cfg, "head", sql=True)
    sql_output = capsys.readouterr().out

    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" in sql_output
    assert "uq_words_user_id_word" in sql_output
    assert "email_verified" in sql_output
    assert "phone_verified" in sql_output
    assert "oauth_accounts" in sql_output
