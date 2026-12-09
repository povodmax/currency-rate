import logging
import os
from urllib.parse import urlparse

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from cyrates.parsing.extractor import CurrencyExtractor
from cyrates.parsing.prettyprint import display_btc_chart, display_dxy_chart, pretty_print

load_dotenv(override=True)


async def button_fiat_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Return fiat-rates by pressing 'Fiat-rates' button."""
    agent = CurrencyExtractor()
    result = pretty_print(agent.get_fiat_rates(), "image", equal_width_cols=["cbr", "freedom"])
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


async def button_btc_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show 4 period options for BTC chart via inline keyboard."""
    keyboard = [
        [
            InlineKeyboardButton("14d", callback_data="btc_chart:14d"),
            InlineKeyboardButton("30d", callback_data="btc_chart:30d"),
        ],
        [
            InlineKeyboardButton("1 год", callback_data="btc_chart:1y"),
            InlineKeyboardButton("Вся история", callback_data="btc_chart:all"),
        ],
    ]
    await update.message.reply_text(
        "Выбери период для графика BTC:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def btc_period_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Render and send BTC chart for the chosen period."""
    query = update.callback_query
    await query.answer()
    period = query.data.split(":", 1)[1]
    agent = CurrencyExtractor()
    result = display_btc_chart(agent.get_btc_history(period=period), period=period)
    await query.message.reply_photo(photo=result)


async def button_dxy_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Return 30-day DXY chart by pressing 'DXY' button."""
    agent = CurrencyExtractor()
    result = display_dxy_chart(agent.get_dxy_history(days=30))
    await update.message.reply_photo(photo=result)
    await show_menu(update, context)


async def show_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show start menu with main buttons."""
    menu_buttons = [
        [KeyboardButton("Fiat-rates"), KeyboardButton("Crypto-rates")],
        [KeyboardButton("P2P-rates"), KeyboardButton("BTC"), KeyboardButton("DXY")],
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
    """Create stateless command, menu button, and inline callback handlers."""
    return [
        CommandHandler("start", start),
        MessageHandler(filters.Regex("^Fiat-rates$"), button_fiat_action),
        MessageHandler(filters.Regex("^Crypto-rates$"), button_crypto_action),
        MessageHandler(filters.Regex("^P2P-rates$"), button_p2p_action),
        MessageHandler(filters.Regex("^BTC$"), button_btc_menu),
        MessageHandler(filters.Regex("^DXY$"), button_dxy_action),
        CallbackQueryHandler(btc_period_callback, pattern="^btc_chart:"),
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
