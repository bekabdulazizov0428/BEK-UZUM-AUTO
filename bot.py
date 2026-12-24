
import os
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Har bir foydalanuvchi uchun alohida vaqtinchalik sessiya
sessions = {}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    sessions[user_id] = {"step": "photo"}

    await update.message.reply_text(
        "Assalomu alaykum!\n"
        "BEK UZUM AUTO botiga xush kelibsiz.\n\n"
        "Yangi mahsulot rasmini yuboring."
    )


async def new_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    sessions[user_id] = {"step": "photo"}

    await update.message.reply_text(
        "Yangi mahsulot sessiyasi boshlandi.\n"
        "Endi mahsulot rasmini yuboring."
    )


async def receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in sessions:
        sessions[user_id] = {"step": "photo"}

    if sessions[user_id]["step"] != "photo":
        await update.message.reply_text(
            "Yangi mahsulot boshlash uchun /new buyrug'ini yuboring."
        )
        return

    photo = update.message.photo[-1]
    sessions[user_id]["photo_id"] = photo.file_id
    sessions[user_id]["step"] = "stores"

    await update.message.reply_text(
        "Rasm qabul qilindi!\n\n"
        "Endi mahsulot joylanadigan Uzum do'konlari "
        "nomlarini yoki ID raqamlarini yuboring.\n\n"
        "Har bir do'konni yangi qatordan yozishingiz mumkin."
    )


async def receive_stores(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in sessions:
        await update.message.reply_text(
            "Avval /start buyrug'ini yuboring."
        )
        return

    if sessions[user_id]["step"] != "stores":
        await update.message.reply_text(
            "Avval mahsulot rasmini yuboring yoki /new ni bosing."
        )
        return

    stores = [
        item.strip()
        for item in update.message.text.replace(",", "\n").splitlines()
        if item.strip()
    ]

    if not stores:
        await update.message.reply_text("Do'kon nomlarini qayta yuboring.")
        return

    sessions[user_id]["stores"] = stores
    sessions[user_id]["step"] = "done"

    result = "Mahsulot buyurtmasi tayyorlandi!\n\n"

    for index, store in enumerate(stores, start=1):
        result += (
            f"{index}. {store}\n"
            f"Boshlang'ich narx: 500 000 so'm\n\n"
        )

    result += (
        "Do'konlar soni: "
        f"{len(stores)} ta\n\n"
        "Eslatma: bu hozircha buyurtma loyihasi. "
        "Uzum'ga avtomatik joylashtirish hali ulanmagan.\n\n"
        "Yangi mahsulot uchun /new ni yuboring."
    )

    await update.message.reply_text(result)


async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Davom etish uchun /new buyrug'ini yuboring."
    )


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN sozlanmagan!")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("new", new_product))
    app.add_handler(MessageHandler(filters.PHOTO, receive_photo))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, receive_stores)
    )
    app.add_handler(MessageHandler(filters.COMMAND, unknown))

    print("BEK UZUM AUTO ishga tushdi!")
    app.run_polling()


if __name__ == "__main__":
    main()
