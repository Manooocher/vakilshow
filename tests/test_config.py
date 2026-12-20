"""Configuration errors name the variable, never its value."""

import pytest

from app.config import Settings, load


def test_bad_value_is_not_echoed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "my-private-value-123")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    message = str(exc.value)
    assert "OWNER_TELEGRAM_ID" in message
    assert "my-private-value-123" not in message


def test_missing_token_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BOT_TOKEN")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert "BOT_TOKEN (missing)" in str(exc.value)


def test_secrets_are_hidden_in_repr() -> None:
    settings = load(Settings)
    assert settings.bot_token.get_secret_value() not in repr(settings)
    assert settings.postgres_password.get_secret_value() not in repr(settings)


def test_placeholder_token_is_rejected_without_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "...")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert "BOT_TOKEN (value_error)" in str(exc.value)
    assert "'...'" not in str(exc.value)


def test_proxy_is_used_and_treated_as_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    from aiogram.client.session.aiohttp import AiohttpSession

    from app.bot.dispatcher import build_bot

    monkeypatch.setenv("TELEGRAM_PROXY_URL", "http://user:pass-123@10.0.0.1:8080")
    settings = load(Settings)
    assert "pass-123" not in repr(settings)
    assert "http://user:pass-123@10.0.0.1:8080" in settings.secrets()
    proxy = settings.telegram_proxy_url
    assert proxy is not None
    bot = build_bot(settings.bot_token.get_secret_value(), proxy=proxy.get_secret_value())
    assert isinstance(bot.session, AiohttpSession)
    assert bot.session.proxy == "http://user:pass-123@10.0.0.1:8080"
