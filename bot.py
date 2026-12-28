
import os
import asyncio
import logging
import threading

from flask import Flask
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

BOT_TOKEN = os.getenv("BOT_TOKEN")
PORT = int(os.getenv("PORT", "10000"))

web = Flask(__name__)


@web.route("/")
def home():
    return "BEK UZUM AUTO ishlayapti!"


@web.route("/health")
def health():
    return "OK"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Assalomu alaykum!\n"
        "BEK UZUM AUTO botiga xush kelibsiz.\n\n"
        "Bot ishga tushdi. Davom etish uchun mahsulot haqida ma'lumot yuboring."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Yordam: /start buyrug'ini yuboring."
    )


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Xabaringiz qabul qilindi. Mahsulot bilan ishlash funksiyalari "
        "keyingi bosqichda ulanadi."
    )


async def run_bot():
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, text_message)
    )

    await application.initialize()

    try:
        await application.updater.start_polling()
        await application.start()
        logging.info("Telegram bot muvaffaqiyatli ishga tushdi.")

        await asyncio.Event().wait()

    finally:
        if application.updater.running:
            await application.updater.stop()

        if application.running:
            await application.stop()

        await application.shutdown()


def main():
    if not BOT_TOKEN:
        raise RuntimeError("Render Environment da BOT_TOKEN topilmadi.")

    server = threading.Thread(
        target=lambda: web.run(
            host="0.0.0.0",
            port=PORT,
            use_reloader=False,
        ),
        daemon=True,
    )
    server.start()

    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
