
import os
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "10000"))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

sessions = {}

FIELDS = {
    "name_uz": "Mahsulot nomi — o'zbekcha",
    "name_ru": "Mahsulot nomi — ruscha",
    "keywords_uz": "Kalit so'zlar — o'zbekcha",
    "keywords_ru": "Kalit so'zlar — ruscha",
    "description_uz": "Katta tasnif — o'zbekcha",
    "description_ru": "Katta tasnif — ruscha",
}

CATEGORIES = [
    "Elektronika",
    "Kiyim-kechak",
    "Soat va aksessuarlar",
    "Atir-upa va kosmetika",
    "Uy-ro'zg'or buyumlari",
    "Go'zallik va parvarish",
    "Bolalar mahsulotlari",
    "O'yinchoqlar",
    "Boshqa",
]


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"BEK UZUM AUTO is running!")

    def log_message(self, format, *args):
        pass


def start_health_server():
    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT), HealthHandler
    )
    threading.Thread(
        target=server.serve_forever, daemon=True
    ).start()
    logger.info("HTTP server %s portda ishga tushdi", PORT)


def field_keyboard(data):
    rows = []
    for key, title in FIELDS.items():
        mark = "✅" if data.get(key) else "⬜"
        rows.append([
            InlineKeyboardButton(
                f"{mark} {title}",
                callback_data=f"field:{key}"
            )
        ])

    if all(data.get(key) for key in FIELDS):
        rows.append([
            InlineKeyboardButton(
                "✅ Tasdiqlash",
                callback_data="confirm"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "🔄 Qayta ko'rib chiqish",
            callback_data="review"
        )
    ])

    return InlineKeyboardMarkup(rows)


def category_keyboard():
    rows = []
    for category in CATEGORIES:
        rows.append([
            InlineKeyboardButton(
                category,
                callback_data=f"cat:{category}"
            )
        ])
    return InlineKeyboardMarkup(rows)


async def show_fields(chat_id, context, user_id):
    data = sessions[user_id]
    text = "📝 Mahsulot ma'lumotlarini kiriting.\n\n"
    text += "Oltita bo'limni birin-ketin to'ldiring.\n"
    text += "Istalgan bo'limni qayta bosib tahrirlashingiz mumkin."

    await context.bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=field_keyboard(data)
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    sessions[user_id] = {
        "step": "photos",
        "photos": [],
        "fields": {},
    }

    await update.message.reply_text(
        "Assalomu alaykum!\n"
        "BEK UZUM AUTO botiga xush kelibsiz!\n\n"
        "Mahsulotning tayyor infografika rasmlarini yuboring.\n"
        "1 tadan 10 tagacha rasm yuborishingiz mumkin."
    )


async def new_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if user_id not in sessions:
        await update.message.reply_text(
            "Avval /start buyrug'ini yuboring."
        )
        return

    data = sessions[user_id]

    if data["step"] != "photos":
        await update.message.reply_text(
            "Hozir rasm qabul qilish bosqichida emasmiz."
        )
        return

    if len(data["photos"]) >= 10:
        await update.message.reply_text(
            "Eng ko'pi bilan 10 ta rasm yuborish mumkin."
        )
        return

    data["photos"].append(update.message.photo[-1].file_id)

    count = len(data["photos"])

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "Rasmlar tayyor — davom etish",
                callback_data="photos_done"
            )
        ]
    ])

    await update.message.reply_text(
        f"✅ Rasm qabul qilindi.\n"
        f"Jami rasmlar: {count}/10\n\n"
        "Yana rasm yuborishingiz yoki tayyor bo'lsa "
        "'Rasmlar tayyor' tugmasini bosishingiz mumkin.",
        reply_markup=keyboard
    )


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    if user_id not in sessions:
        await query.message.reply_text(
            "Sessiya topilmadi. /start ni bosing."
        )
        return

    data = sessions[user_id]
    action = query.data

    if action == "photos_done":
        if data["step"] != "photos":
            return

        if not data["photos"]:
            await query.message.reply_text(
                "Avval kamida bitta rasm yuboring."
            )
            return

        data["step"] = "category"

        await query.message.reply_text(
            "Mahsulot kategoriyasini tanlang:",
            reply_markup=category_keyboard()
        )
        return

    if action.startswith("cat:"):
        if data["step"] != "category":
            return

        data["category"] = action[4:]
        data["step"] = "fields"

        await query.message.reply_text(
            f"Kategoriya: {data['category']}"
        )

        await show_fields(
            query.message.chat_id, context, user_id
        )
        return

    if action.startswith("field:"):
        if data["step"] not in ("fields", "field_input"):
            return

        key = action.split(":", 1)[1]

        if key not in FIELDS:
            return

        data["active_field"] = key
        data["step"] = "field_input"

        await query.message.reply_text(
            f"✍️ {FIELDS[key]} ma'lumotini yozing:"
        )
        return

    if action == "review":
        if data["step"] != "fields":
            return

        await show_fields(
            query.message.chat_id, context, user_id
        )
        return

    if action == "confirm":
        if data["step"] != "fields":
            return

        if not all(data["fields"].get(k) for k in FIELDS):
            await query.message.reply_text(
                "Barcha oltita bo'limni to'ldiring."
            )
            return

        data["step"] = "stores"

        result = (
            "✅ Mahsulot ma'lumotlari tasdiqlandi!\n\n"
            f"Kategoriya: {data['category']}\n\n"
        )

        for key, title in FIELDS.items():
            result += f"{title}:\n{data['fields'][key]}\n\n"

        result += (
            "Endi mahsulot joylanadigan Uzum do'konlari "
            "nomlarini yoki ID raqamlarini yuboring.\n\n"
            "Har bir do'konni yangi qatordan yozing."
        )

        await query.message.reply_text(result)
        return


async def receive_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()

    if user_id not in sessions:
        await update.message.reply_text(
            "Avval /start buyrug'ini yuboring."
        )
        return

    data = sessions[user_id]

    if data["step"] == "field_input":
        key = data.get("active_field")

        if not key:
            return

        data["fields"][key] = text
        data["step"] = "fields"
        data.pop("active_field", None)

        await update.message.reply_text(
            "✅ Ma'lumot saqlandi."
        )

        await show_fields(
            update.effective_chat.id, context, user_id
        )
        return

    if data["step"] == "stores":
        stores = [
            item.strip()
            for item in text.replace(",", "\n").splitlines()
            if item.strip()
        ]

        if not stores:
            await update.message.reply_text(
                "Do'kon nomlarini qayta yuboring."
            )
            return

        data["stores"] = stores
        data["step"] = "done"

        result = "📦 Mahsulot buyurtmasi tayyorlandi!\n\n"

        for index, store in enumerate(stores, start=1):
            result += (
                f"{index}. {store}\n"
                "Boshlang'ich sotuv narxi: 500 000 so'm\n\n"
            )

        result += (
            f"Do'konlar soni: {len(stores)} ta\n\n"
            "Mahsulot narxi har bir do'konda "
            "500 000 so'm qilib belgilanishi kerak.\n\n"
            "Eslatma: bu hozircha buyurtma loyihasi. "
            "Uzum'ga avtomatik joylashtirish hali ulanmagan.\n\n"
            "Yangi mahsulot uchun /new ni yuboring."
        )

        await update.message.reply_text(result)
        return

    await update.message.reply_text(
        "Davom etish uchun ekrandagi tugmalardan foydalaning."
    )


async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Davom etish uchun /new buyrug'ini yuboring."
    )


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN sozlanmagan!")

    start_health_server()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("new", new_product))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.PHOTO, receive_photo))
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            receive_text
        )
    )
    app.add_handler(MessageHandler(filters.COMMAND, unknown))

    print("BEK UZUM AUTO ishga tushdi!")
    app.run_polling()


if __name__ == "__main__":
    main()
