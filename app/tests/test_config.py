from __future__ import annotations

from mldl.config import load_config


def test_load_config_normalizes_authorization(monkeypatch) -> None:
    monkeypatch.setenv("MANGALIB_AUTHORIZATION", "abc-token")
    monkeypatch.setenv("USE_CLOUDSCRAPER", "0")

    cfg = load_config()

    assert cfg.authorization == "Bearer abc-token"
    assert cfg.use_cloudscraper is False


def test_load_config_keeps_bearer_prefix(monkeypatch) -> None:
    monkeypatch.setenv("MANGALIB_AUTHORIZATION", "Bearer ready-token")

    cfg = load_config()

    assert cfg.authorization == "Bearer ready-token"


def test_load_config_infers_authorization_from_access_token_cookie(monkeypatch) -> None:
    monkeypatch.delenv("MANGALIB_AUTHORIZATION", raising=False)
    monkeypatch.setenv("MANGALIB_COOKIES", "access_token=inferred-token; laravel_session=abc")

    cfg = load_config()

    assert cfg.authorization == "Bearer inferred-token"
