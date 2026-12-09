import pytest

from cyrates.bot.bot import build_conversation_handler, resolve_webhook_config


def test_resolve_webhook_config_from_webhook_url(monkeypatch):
    monkeypatch.setenv("WEBHOOK_URL", "https://example.up.railway.app/webhook")
    monkeypatch.setenv("PORT", "9090")
    monkeypatch.setenv("WEBHOOK_SECRET_TOKEN", "my-secret")

    webhook_url, url_path, port, secret_token = resolve_webhook_config()
    assert webhook_url == "https://example.up.railway.app/webhook"
    assert url_path == "webhook"
    assert port == 9090
    assert secret_token == "my-secret"


def test_resolve_webhook_config_falls_back_to_railway_domain(monkeypatch):
    monkeypatch.delenv("WEBHOOK_URL", raising=False)
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", "currency-rate.up.railway.app")
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.setenv("WEBHOOK_PORT", "8080")
    monkeypatch.delenv("WEBHOOK_SECRET_TOKEN", raising=False)

    webhook_url, url_path, port, secret_token = resolve_webhook_config()
    assert webhook_url == "https://currency-rate.up.railway.app/webhook"
    assert url_path == "webhook"
    assert port == 8080
    assert secret_token is None


def test_resolve_webhook_config_raises_without_url_or_domain(monkeypatch):
    monkeypatch.delenv("WEBHOOK_URL", raising=False)
    monkeypatch.delenv("RAILWAY_PUBLIC_DOMAIN", raising=False)

    with pytest.raises(RuntimeError, match="WEBHOOK_URL or RAILWAY_PUBLIC_DOMAIN"):
        resolve_webhook_config()


def test_build_conversation_handler_accepts_menu_buttons_as_entry_points():
    handler = build_conversation_handler()
    assert len(handler.entry_points) == 7
