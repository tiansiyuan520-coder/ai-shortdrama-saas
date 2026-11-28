from app.core.config import Settings


def test_database_url_is_normalized_for_asyncpg() -> None:
    settings = Settings(database_url="postgresql://user:pass@db/app")

    assert settings.normalized_database_url == "postgresql+asyncpg://user:pass@db/app"


def test_cors_origins_are_trimmed() -> None:
    settings = Settings(cors_origins="http://one, http://two ,,")

    assert settings.cors_origin_list == ["http://one", "http://two"]
