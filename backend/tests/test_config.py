from aster_backend.config import Settings


def test_comma_separated_cors_origins_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "http://localhost:5217,http://127.0.0.1:5217",
    )

    settings = Settings(_env_file=None)

    assert settings.cors_origins == [
        "http://localhost:5217",
        "http://127.0.0.1:5217",
    ]
