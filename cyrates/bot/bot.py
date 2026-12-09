import logging
import os
from urllib.parse import urlparse

from dotenv import load_dotenv
from telegram import KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from cyrates.parsing.extractor import CurrencyExtractor
from cyrates.parsing.prettyprint import pretty_print

load_dotenv(override=True)


async def button_fiat_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Return fiat-rates by pressing 'Fiat-rates' button."""
    agent = CurrencyExtractor()
    result = pretty_print(agent.get_fiat_rates(), "image")
    await update.message.reply_photo(photo=result)
    await show_menu(update, context)


async def button_crypto_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Return crypto-rates by pressing 'Crypto-rates' button."""
    agent = CurrencyExtractor()
    result = pretty_print(agent.get_crypto_rates(), "image")
    await update.message.reply_photo(photo=result)
    await show_menu(update, context)


async def button_p2p_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Return P2P USDT sell rates by pressing 'P2P-rates' button."""
    agent = CurrencyExtractor()
    result = pretty_print(agent.get_p2p_rates(), "image")
    await update.message.reply_photo(photo=result)
    await show_menu(update, context)


async def button_btc_chart_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Return 14-day daily BTC/USDT chart by pressing 'BTC 14d' button."""
    agent = CurrencyExtractor()
    result = pretty_print(agent.get_btc_history(days=14), "btc_chart")
    await update.message.reply_photo(photo=result)
    await show_menu(update, context)


async def show_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show start menu with main buttons."""
    menu_buttons = [
        [KeyboardButton("Fiat-rates"), KeyboardButton("Crypto-rates")],
        [KeyboardButton("P2P-rates"), KeyboardButton("BTC 14d")],
    ]
    markup = ReplyKeyboardMarkup(menu_buttons, resize_keyboard=True)
    await update.message.reply_text("\u2063", reply_markup=markup)  # Invisible but valid


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_menu(update, context)


def resolve_webhook_config() -> tuple[str, str, int, str | None]:
    """Resolve webhook URL, URL path, listening port, and optional secret token from env."""
    webhook_url = os.getenv("WEBHOOK_URL")
    if not webhook_url:
        public_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN")
        if public_domain:
            webhook_url = f"https://{public_domain}/webhook"
    if not webhook_url:
        raise RuntimeError("WEBHOOK_URL or RAILWAY_PUBLIC_DOMAIN must be set for webhook mode")

    url_path = urlparse(webhook_url).path.lstrip("/")
    port = int(os.getenv("PORT") or os.getenv("WEBHOOK_PORT") or 8080)
    secret_token = os.getenv("WEBHOOK_SECRET_TOKEN") or None
    return webhook_url, url_path, port, secret_token


def build_handlers() -> list:
    """Create stateless command and menu button handlers."""
    return [
        CommandHandler("start", start),
        MessageHandler(filters.Regex("^Fiat-rates$"), button_fiat_action),
        MessageHandler(filters.Regex("^Crypto-rates$"), button_crypto_action),
        MessageHandler(filters.Regex("^P2P-rates$"), button_p2p_action),
        MessageHandler(filters.Regex("^BTC 14d$"), button_btc_chart_action),
    ]


def main():
    """Bot launcher in polling or webhook mode."""
    mode = (os.getenv("TELEGRAM_BOT_MODE") or "polling").lower()

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN not set")

    application = Application.builder().token(token).build()

    for handler in build_handlers():
        application.add_handler(handler)

    # Logging configuration
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=logging.INFO,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)
    logging.getLogger("telegram.bot").setLevel(logging.WARNING)  # mute telegram.bot logs
    logging.getLogger("telegram.ext._application").setLevel(logging.WARNING)
    logger = logging.getLogger(__name__)

    # Bot launching
    logger.info(f"BOT launching in {mode} mode...")

    if mode == "webhook":
        webhook_url, url_path, port, secret_token = resolve_webhook_config()
        logger.info(f"Starting webhook server on 0.0.0.0:{port}/{url_path}")
        application.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path=url_path,
            webhook_url=webhook_url,
            secret_token=secret_token,
        )
    else:
        application.run_polling()


if __name__ == "__main__":
    main()
