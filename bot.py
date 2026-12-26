import os
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (Application, CommandHandler, MessageHandler,
                          CallbackQueryHandler, ContextTypes, filters)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "10000"))
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
sessions = {}

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"BEK UZUM AUTO is running!")
    def log_message(self, format, *args):
        pass

def start_health_server():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

# key, Uzbek, Russian, optional, max characters (0 = no limit)
FIELDS = [
    ("name_uz", "Mahsulot nomi — o‘zbekcha", "Название товара — узбекский", False, 90),
    ("name_ru", "Mahsulot nomi — ruscha", "Название товара — русский", False, 90),
    ("category", "Kategoriya va kichik kategoriya (Uzum’dagi yo‘lni yozing)", "Категория и подкатегория (укажите путь в Uzum)", False, 0),
    ("country", "Ishlab chiqarilgan mamlakat", "Страна производства", True, 0),
    ("brand", "Brend", "Бренд", True, 0),
    ("model", "Model", "Модель", True, 0),
    ("short_uz", "Qisqa tavsif — o‘zbekcha", "Краткое описание — узбекский", False, 390),
    ("short_ru", "Qisqa tavsif — ruscha", "Краткое описание — русский", False, 390),
    ("full_uz", "To‘liq tavsif — o‘zbekcha", "Описание — узбекский", False, 28000),
    ("full_ru", "To‘liq tavsif — ruscha", "Описание — русский", False, 28000),
    ("photos", "Umumiy rasmlar (3:4, 10 tagacha)", "Общие фото (3:4, до 10)", False, 0),
    ("video", "Video", "Видео", True, 0),
    ("photo360", "360° foto", "Фото 360°", True, 0),
    ("characteristics", "Xususiyatlar va rang variantlari", "Характеристики и варианты цвета", True, 0),
    ("size", "O‘lcham jadvali", "Размерная сетка", True, 0),
    ("composition", "Tarkib", "Состав", True, 0),
    ("care", "Foydalanish va parvarish", "Уход и эксплуатация", True, 0),
    ("cert", "Sertifikatlar", "Сертификаты", True, 0),
    ("sku", "Noyob SKU / artikul", "Уникальный SKU / артикул", False, 100),
    ("ikpu", "IKPU / MXIK kodi", "ИКПУ", False, 0),
    ("width", "Qadoq kengligi (mm)", "Ширина упаковки (мм)", False, 0),
    ("length", "Qadoq uzunligi (mm)", "Длина упаковки (мм)", False, 0),
    ("height", "Qadoq balandligi (mm)", "Высота упаковки (мм)", False, 0),
    ("weight", "Qadoq bilan og‘irligi (g)", "Вес с упаковкой (г)", False, 0),
    ("price", "Sotuv narxi (so‘m)", "Цена продажи (сум)", False, 0),
    ("discount", "Chegirma (so‘m)", "Скидка (сум)", True, 0),
    ("properties", "Uzum’dagi majburiy kategoriya xususiyatlari (nomi va qiymatlari)", "Обязательные свойства категории в Uzum (названия и значения)", False, 0),
    ("stores", "Do‘kon nomi yoki ID (har birini yangi qatordan)", "Название или ID магазина (каждый с новой строки)", False, 0),
]

def tr(s, uz, ru):
    return ru if s.get("lang") == "ru" else uz

def keyboard(rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=cb)
                                  for label, cb in row] for row in rows])

async def send_prompt(bot, chat, s):
    i = s["i"]
    if i >= len(FIELDS):
        s["done"] = True
        await bot.send_message(chat, tr(s, "Kartochka ma’lumotlari yig‘ildi. /result — natija, /new — yangi mahsulot.",
                                         "Данные собраны. /result — результат, /new — новый товар."))
        return
    key, uz, ru, optional, limit = FIELDS[i]
    title = tr(s, uz, ru)
    msg = f"{i+1}/{len(FIELDS)}. {title}"
    if limit:
        msg += tr(s, f" (maks. {limit} belgi)", f" (до {limit} символов)")
    if key == "price":
        msg += tr(s, "\nMahsulotning sotuv narxini so‘mda o‘zingiz kiriting.",
                       "\nВведите цену продажи товара в сумах.")
    elif key == "photos":
        msg += tr(s, "\nRasmlarni yuboring, so‘ng Tayyor tugmasini bosing.",
                       "\nОтправьте фото, затем нажмите Готово.")
    else:
        msg += tr(s, "\nMa’lumotni yuboring.", "\nОтправьте данные.")
    rows = []
    if optional:
        rows.append([(tr(s, "⏭ O‘tkazib yuborish", "⏭ Пропустить"), f"skip:{i}")])
    if key in ("photos", "video", "photo360", "cert"):
        rows.append([(tr(s, "✅ Tayyor", "✅ Готово"), f"ready:{i}")])
    await bot.send_message(chat, msg, reply_markup=keyboard(rows) if rows else None)

async def advance(bot, chat, s):
    s["i"] += 1
    await send_prompt(bot, chat, s)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sessions[update.effective_user.id] = {"i": 0, "data": {}, "lang": None}
    await update.message.reply_text("Tilni tanlang / Выберите язык", reply_markup=keyboard([
        [("🇺🇿 O‘zbekcha", "lang:uz"), ("🇷🇺 Русский", "lang:ru")]
    ]))

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    s = sessions.get(q.from_user.id)
    if not s:
        return
    action, _, value = q.data.partition(":")
    chat = q.message.chat_id
    if action == "lang" and value in ("uz", "ru") and not s["lang"]:
        s["lang"] = value
        await send_prompt(context.bot, chat, s)
        return
    if not s["lang"] or s.get("done") or not value.isdigit() or int(value) != s["i"]:
        return
    key, _, _, optional, _ = FIELDS[s["i"]]
    if action == "skip" and optional:
        s["data"][key] = None
    elif action == "ready" and key in ("photos", "video", "photo360", "cert") and s["data"].get(key):
        pass
    else:
        return
    await advance(context.bot, chat, s)

async def receive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = sessions.get(update.effective_user.id)
    if not s or not s["lang"] or s.get("done"):
        await update.message.reply_text(" /start ")
        return
    key, uz, ru, optional, limit = FIELDS[s["i"]]
    m = update.message
    if key in ("photos", "video", "photo360", "cert"):
        file_id = None
        if m.photo and key in ("photos", "cert"):
            file_id = m.photo[-1].file_id
        elif m.video and key == "video":
            file_id = m.video.file_id
        elif m.document:
            file_id = m.document.file_id
        if not file_id:
            await m.reply_text(tr(s, "Fayl yoki rasm yuboring.", "Отправьте файл или фото."))
            return
        items = s["data"].setdefault(key, [])
        maximum = 10 if key == "photos" else 1
        if len(items) >= maximum:
            await m.reply_text(tr(s, "Limit tugadi. Tayyor tugmasini bosing.", "Лимит достигнут. Нажмите Готово."))
            return
        items.append(file_id)
        await m.reply_text(tr(s, f"Qabul qilindi: {len(items)}/{maximum}. Tayyor bo‘lsa bosing.",
                                 f"Принято: {len(items)}/{maximum}. Нажмите, когда готовы."),
                           reply_markup=keyboard([[(tr(s, "✅ Tayyor", "✅ Готово"), f"ready:{s['i']}")]]))
        return
    if not m.text:
        return
    text = m.text.strip()
    if not text:
        return
    if limit and len(text) > limit:
        await m.reply_text(tr(s, f"Matn {limit} belgidan oshmasin.", f"Не больше {limit} символов."))
        return
    if key in ("width", "length", "height", "weight", "price", "discount") and not text.isdigit():
        await m.reply_text(tr(s, "Faqat butun son kiriting.", "Введите целое число."))
        return
    s["data"][key] = text
    await advance(context.bot, update.effective_chat.id, s)

async def result(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = sessions.get(update.effective_user.id)
    if not s or not s["lang"]:
        await update.message.reply_text("/start")
        return
    lines = []
    for key, uz, ru, _, _ in FIELDS:
        if key not in s["data"]:
            continue
        v = s["data"][key]
        if isinstance(v, list):
            v = str(len(v)) + tr(s, " ta fayl", " файл(ов)")
        lines.append(f"{tr(s, uz, ru)}: {v if v is not None else '—'}")
    msg = "\n\n".join(lines) or "—"
    for start in range(0, len(msg), 3500):
        await update.message.reply_text(msg[start:start+3500])

async def new_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN sozlanmagan!")
    start_health_server()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("new", new_product))
    app.add_handler(CommandHandler("result", result))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler((filters.TEXT & ~filters.COMMAND) | filters.PHOTO | filters.VIDEO | filters.Document.ALL, receive))
    app.run_polling()

if __name__ == "__main__":
    main()
