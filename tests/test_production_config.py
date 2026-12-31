from dataclasses import replace

import pytest

from backend.config import BackendConfig


def _production_config(**overrides):
    config = replace(
        BackendConfig.from_env(),
        production=True,
        news_provider="gdelt",
        auth_secret="a-production-secret-with-at-least-32-characters",
        cookie_secure=True,
        frontend_origin="https://factora.example",
        cors_origins=("https://factora.example",),
        mongodb_uri="mongodb+srv://cluster.example/factora_db",
    )
    return replace(config, **overrides)


def test_accepts_explicit_secure_production_settings():
    _production_config().validate_production_settings()


def test_from_env_selects_gdelt_for_production_and_newsapi_locally(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("NEWS_PROVIDER", "gdelt")
    assert BackendConfig.from_env().news_provider == "gdelt"

    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("NEWS_PROVIDER", "newsapi")
    assert BackendConfig.from_env().news_provider == "newsapi"


def test_from_env_rejects_unknown_news_provider(monkeypatch):
    monkeypatch.setenv("NEWS_PROVIDER", "unknown")
    with pytest.raises(RuntimeError, match="NEWS_PROVIDER"):
        BackendConfig.from_env()


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"auth_secret": "short"}, "AUTH_SECRET"),
        (
            {"auth_secret": "replace-with-a-long-random-local-secret"},
            "AUTH_SECRET",
        ),
        ({"cookie_secure": False}, "AUTH_COOKIE_SECURE"),
        ({"enable_database": False}, "ENABLE_DATABASE"),
        ({"cors_origins": ("*",)}, "CORS_ORIGINS"),
        ({"mongodb_uri": "mongodb://127.0.0.1:27017/"}, "MONGODB_URI"),
        (
            {"mongodb_uri": "mongodb://db.example/factora_db"},
            "MONGODB_URI",
        ),
        (
            {"mongodb_uri": "mongodb+srv://cluster.example/factora_db?tls=false"},
            "MONGODB_URI",
        ),
        (
            {"mongodb_uri": "mongodb+srv://cluster.example/factora_db?ssl=false"},
            "MONGODB_URI",
        ),
        (
            {"mongodb_uri": "mongodb+srv://cluster.example/factora_db?TLS=FALSE"},
            "MONGODB_URI",
        ),
        (
            {
                "mongodb_uri": (
                    "mongodb+srv://cluster.example/factora_db"
                    "?tls=true&ssl=false"
                )
            },
            "MONGODB_URI",
        ),
        ({"news_provider": "newsapi"}, "NEWS_PROVIDER"),
    ],
)
def test_rejects_insecure_production_settings(override, message):
    with pytest.raises(RuntimeError, match=message):
        _production_config(**override).validate_production_settings()
