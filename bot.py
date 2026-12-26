import os
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PORT = int(os.getenv("PORT", "10000"))

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("bek_uzum_auto")

# Tasnif katalogi uchun norasmiy Python klient.
# Katalogga ulanish ishlamasa, bot qo'lda MXIK kiritishni baribir qabul qiladi.
try:
    from tsuz_search import Client, SearchParams
    MXIK_CLIENT = Client()
except Exception as exc:
    log.warning("MXIK klienti yuklanmadi: %s", exc)
    MXIK_CLIENT = None
    SearchParams = None

sessions = {}

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"BEK UZUM AUTO is running!")
    def log_message(self, fmt, *args):
        pass

def start_health_server():
    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    except OSError as exc:
        log.warning("Health server ishga tushmadi: %s", exc)

def kb(rows):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data=data) for label, data in row]
        for row in rows
    ])

def tr(s, uz, ru):
    return ru if s.get("lang") == "ru" else uz

def menu_text(s):
    return tr(
        s,
        "🤖 BEK UZUM AUTO\n\nUzum Market mahsulot kartochkasini tayyorlashga yordam beradi.\n\nKerakli bo‘limni tanlang:",
        "🤖 BEK UZUM AUTO\n\nПомогает подготовить карточку товара для Uzum Market.\n\nВыберите раздел:"
    )

def main_menu(s):
    return kb([
        [(tr(s, "➕ Yangi mahsulot", "➕ Новый товар"), "menu:new")],
        [(tr(s, "ℹ️ Bot haqida", "ℹ️ О боте"), "menu:about"),
         (tr(s, "❓ Yordam", "❓ Помощь"), "menu:help")],
        [(tr(s, "🌐 Tilni o‘zgartirish", "🌐 Изменить язык"), "menu:language")]
    ])

async def set_commands(app):
    commands = [
        BotCommand("start", "Botni boshlash / Начать"),
        BotCommand("newproduct", "Yangi mahsulot / Новый товар"),
        BotCommand("about", "Bot haqida / О боте"),
        BotCommand("help", "Yordam / Помощь"),
        BotCommand("settings", "Sozlamalar / Настройки"),
        BotCommand("language", "Tilni o‘zgartirish / Изменить язык"),
        BotCommand("result", "Natijani ko‘rish / Результат"),
    ]
    await app.bot.set_my_commands(commands)

def reset_session(user_id, lang=None):
    sessions[user_id] = {
        "lang": lang,
        "step": "name_uz",
        "data": {},
        "photo_count": 0,
        "mxik_results": [],
        "done": False,
    }

async def show_language(update, context):
    await update.effective_message.reply_text(
        "Tilni tanlang / Выберите язык",
        reply_markup=kb([[
            ("🇺🇿 O‘zbekcha", "lang:uz"),
            ("🇷🇺 Русский", "lang:ru")
        ]])
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reset_session(update.effective_user.id)
    await show_language(update, context)

async def home(update, context):
    s = sessions.get(update.effective_user.id)
    if not s or not s.get("lang"):
        reset_session(update.effective_user.id)
        s = sessions[update.effective_user.id]
        await show_language(update, context)
        return
    await update.effective_message.reply_text(menu_text(s), reply_markup=main_menu(s))

async def about(update, context):
    s = sessions.get(update.effective_user.id, {"lang": "uz"})
    await update.effective_message.reply_text(tr(
        s,
        "BEK UZUM AUTO — Uzum Market uchun mahsulot kartochkasi ma’lumotlarini yig‘ish va tartiblash yordamchisi. Bot hozircha Uzum’ga avtomatik joylashtirmaydi.",
        "BEK UZUM AUTO — помощник для сбора и оформления данных карточки товара для Uzum Market. Пока бот не публикует товары автоматически."
    ))

async def help_cmd(update, context):
    s = sessions.get(update.effective_user.id, {"lang": "uz"})
    await update.effective_message.reply_text(tr(
        s,
        "Yordam:\n/start — boshlash\n/newproduct — yangi mahsulot\n/result — yig‘ilgan ma’lumotlar\n/language — tilni o‘zgartirish\n\nIxtiyoriy maydonlarda «O‘tkazib yuborish» tugmasidan foydalaning.",
        "Помощь:\n/start — начать\n/newproduct — новый товар\n/result — собранные данные\n/language — изменить язык\n\nДля необязательных полей используйте кнопку «Пропустить»."
    ))

async def language_cmd(update, context):
    reset_session(update.effective_user.id)
    await show_language(update, context)

def category_suggestions(name_uz, name_ru):
    text = (name_uz + " " + name_ru).lower()
    rules = [
        (("telefon", "смартфон", "iphone", "samsung", "xiaomi"), ["Elektronika → Telefonlar", "Elektronika → Telefon aksessuarlari", "Elektronika → Gadjetlar"]),
        (("soat", "часы", "watch"), ["Aksessuarlar → Qo‘l soatlari", "Elektronika → Aqlli soatlar", "Aksessuarlar → Aksessuarlar"]),
        (("atir", "parfyum", "духи", "парфюм"), ["Go‘zallik → Parfyumeriya", "Go‘zallik → Erkaklar parfyumeriyasi", "Go‘zallik → Ayollar parfyumeriyasi"]),
        (("kiyim", "футболка", "рубашка", "ko‘ylak", "костюм"), ["Kiyim → Erkaklar kiyimi", "Kiyim → Ayollar kiyimi", "Kiyim → Bolalar kiyimi"]),
        (("o‘yinchoq", "игрушка", "toy"), ["Bolalar tovarlari → O‘yinchoqlar", "Bolalar tovarlari → Rivojlantiruvchi o‘yinchoqlar"]),
        (("idish", "посуда", "tovoq", "qozon"), ["Uy-ro‘zg‘or → Oshxona idishlari", "Uy-ro‘zg‘or → Oshxona buyumlari"]),
        (("quloqchin", "наушник", "earphone"), ["Elektronika → Quloqchinlar", "Elektronika → Audio qurilmalar"]),
        (("sumka", "сумка", "рюкзак"), ["Aksessuarlar → Sumkalar", "Aksessuarlar → Ryukzaklar"]),
    ]
    for words, choices in rules:
        if any(w in text for w in words):
            return choices
    return [
        "Elektronika → Boshqa elektronika",
        "Uy-ro‘zg‘or → Uy uchun mahsulotlar",
        "Boshqa tovarlar → Boshqa kategoriyalar",
    ]

async def prompt_step(bot, chat_id, s):
    step = s["step"]
    lang = s["lang"]
    prompts = {
        "name_uz": ("Mahsulot nomini o‘zbekcha kiriting (maks. 90 belgi).", "Введите название товара на узбекском (макс. 90 символов)."),
        "name_ru": ("Mahsulot nomini ruscha kiriting (maks. 90 belgi).", "Введите название товара на русском (макс. 90 символов)."),
        "stores": ("Mahsulot qaysi do‘kon(lar)ga joylashtiriladi? Do‘kon nomi yoki ID sini kiriting. Bir nechta bo‘lsa, vergul bilan ajrating.", "В какие магазины разместить товар? Введите название или ID магазина. Несколько магазинов разделите запятыми."),
        "category": ("Mahsulotga mos kategoriyani tanlang. Eslatma: bular dastlabki takliflar, Uzum kabinetidagi yakuniy kategoriyani tekshiring.", "Выберите подходящую категорию. Это предварительные варианты — проверьте окончательную категорию в кабинете Uzum."),
        "country": ("Ishlab chiqarilgan mamlakatni kiriting (ixtiyoriy).", "Введите страну производства (необязательно)."),
        "brand": ("Brendni kiriting (ixtiyoriy).", "Введите бренд (необязательно)."),
        "model": ("Modelni kiriting (ixtiyoriy).", "Введите модель (необязательно)."),
        "short_uz": ("Qisqa tavsifni o‘zbekcha kiriting (maks. 390 belgi).", "Введите краткое описание на узбекском (макс. 390 символов)."),
        "short_ru": ("Qisqa tavsifni ruscha kiriting (maks. 390 belgi).", "Введите краткое описание на русском (макс. 390 символов)."),
        "full_uz": ("To‘liq tavsifni o‘zbekcha kiriting (maks. 28 000 belgi).", "Введите полное описание на узбекском (макс. 28 000 символов)."),
        "full_ru": ("To‘liq tavsifni ruscha kiriting (maks. 28 000 belgi).", "Введите полное описание на русском (макс. 28 000 символов)."),
        "photos": ("Mahsulotning umumiy rasmlarini yuboring (10 tagacha). Tugatgach «Tayyor»ni bosing.", "Отправьте общие фото товара (до 10). Когда закончите, нажмите «Готово»."),
        "video": ("Mahsulot videosini yuboring yoki o‘tkazib yuboring.", "Отправьте видео товара или пропустите."),
        "photo360": ("360° faylni yuboring yoki o‘tkazib yuboring.", "Отправьте файл 360° или пропустите."),
        "characteristics": ("Mahsulot xususiyatlari va variantlarini kiriting yoki o‘tkazib yuboring.", "Введите характеристики и варианты товара или пропустите."),
        "size_chart": ("O‘lcham jadvalini kiriting yoki o‘tkazib yuboring.", "Введите размерную сетку или пропустите."),
        "composition": ("Mahsulot tarkibini kiriting yoki o‘tkazib yuboring.", "Введите состав товара или пропустите."),
        "care": ("Foydalanish/parvarish yo‘riqnomasini kiriting yoki o‘tkazib yuboring.", "Введите инструкцию по использованию/уходу или пропустите."),
        "certificates": ("Sertifikatlarni yuboring yoki o‘tkazib yuboring.", "Отправьте сертификаты или пропустите."),
        "sku": ("Noyob SKU / artikulni kiriting (100 belgigacha).", "Введите уникальный SKU / артикул (до 100 символов)."),
        "mxik_mode": ("MXIK kodini qanday olamiz?", "Как получить код MXIK?"),
        "mxik_search": ("Mahsulot nomi yoki kalit so‘z bilan MXIK qidiring.", "Введите название товара или ключевое слово для поиска MXIK."),
        "mxik_manual": ("17 xonali MXIK kodini kiriting. Kod matn emas, raqamli identifikator sifatida saqlanadi.", "Введите 17-значный код MXIK. Код будет сохранён как цифровой идентификатор."),
        "width": ("Qadoq kengligini mm da kiriting.", "Введите ширину упаковки в мм."),
        "length": ("Qadoq uzunligini mm da kiriting.", "Введите длину упаковки в мм."),
        "height": ("Qadoq balandligini mm da kiriting.", "Введите высоту упаковки в мм."),
        "weight": ("Qadoq bilan og‘irligini grammda kiriting.", "Введите вес вместе с упаковкой в граммах."),
        "price": ("Sotuv narxini so‘mda kiriting.", "Введите цену продажи в сумах."),
        "discount": ("Chegirma miqdorini so‘mda kiriting yoki o‘tkazib yuboring.", "Введите размер скидки в сумах или пропустите."),
        "properties": ("Uzum kategoriyasiga tegishli majburiy xususiyatlar va qiymatlarni kiriting. Noma’lum qiymatni taxmin qilmang.", "Введите обязательные свойства и значения категории Uzum. Не угадывайте неизвестные значения."),
    }
    uz, ru = prompts[step]
    msg = ru if lang == "ru" else uz
    if step in ("name_uz", "name_ru"):
        msg += tr(s, f"\nHozirgi limit: {len(s['data'].get(step, ''))}/90", f"\nТекущий лимит: {len(s['data'].get(step, ''))}/90")
    optional = step in {"country","brand","model","video","photo360","characteristics","size_chart","composition","care","certificates","discount"}
    rows = []
    if optional:
        rows.append([(tr(s, "⏭ O‘tkazib yuborish", "⏭ Пропустить"), "skip")])
    if step == "photos":
        rows.append([(tr(s, "✅ Tayyor", "✅ Готово"), "ready")])
    if step == "mxik_mode":
        rows = [[(tr(s, "🔎 Katalogdan qidirish", "🔎 Поиск в каталоге"), "mxik:search")],
                [(tr(s, "✍️ Kodni o‘zim kiritaman", "✍️ Введу код сам"), "mxik:manual")]]
    if step == "category":
        choices = category_suggestions(s["data"].get("name_uz",""), s["data"].get("name_ru",""))
        rows = [[(f"{i+1}. {c}", f"cat:{i}")] for i,c in enumerate(choices)]
        rows.append([(tr(s, "Boshqa kategoriya yozaman", "Укажу другую категорию"), "cat:other")])
    await bot.send_message(chat_id, msg, reply_markup=kb(rows) if rows else None)

FLOW = [
    "name_uz","name_ru","stores","category","country","brand","model",
    "short_uz","short_ru","full_uz","full_ru","photos","video","photo360",
    "characteristics","size_chart","composition","care","certificates",
    "sku","mxik_mode","width","length","height","weight","price","discount","properties"
]

LIMITS = {"name_uz":90,"name_ru":90,"short_uz":390,"short_ru":390,
          "full_uz":28000,"full_ru":28000,"sku":100}

async def advance(bot, chat_id, s):
    step = s["step"]
    if step == "mxik_search":
        s["step"] = "width"
    elif step in FLOW:
        idx = FLOW.index(step)
        if idx + 1 < len(FLOW):
            s["step"] = FLOW[idx+1]
        else:
            s["done"] = True
            await bot.send_message(chat_id, tr(s, "✅ Ma’lumotlar yig‘ildi. /result orqali ko‘rishingiz mumkin.", "✅ Данные собраны. Просмотреть можно через /result."))
            return
    await prompt_step(bot, chat_id, s)

async def mxik_search(query):
    if MXIK_CLIENT is None:
        return []
    try:
        import asyncio
        result = await asyncio.to_thread(MXIK_CLIENT.search_mxik, query, 8)
        return list(getattr(result, "data", []) or [])
    except Exception as exc:
        log.warning("MXIK qidiruv xatosi: %s", exc)
        return []

def mxik_item_text(item):
    code = str(getattr(item, "mxikCode", "") or getattr(item, "mxik_code", "") or "")
    uz = str(getattr(item, "groupNameUz", "") or getattr(item, "nameUz", "") or "")
    ru = str(getattr(item, "groupNameRu", "") or getattr(item, "nameRu", "") or "")
    return code, uz, ru

async def handle_mxik_search(update, context, s, query):
    items = await mxik_search(query)
    if not items:
        await update.effective_message.reply_text(tr(
            s,
            "Katalogdan natija topilmadi yoki katalog vaqtincha javob bermayapti. 17 xonali MXIK kodini qo‘lda kiriting yoki boshqa so‘z bilan qidiring.",
            "В каталоге ничего не найдено или он временно недоступен. Введите 17-значный код вручную или попробуйте другое слово."
        ), reply_markup=kb([[(tr(s,"✍️ Kodni kiritish","✍️ Ввести код"),"mxik:manual")]]))
        s["step"] = "mxik_manual"
        return
    s["mxik_results"] = []
    rows = []
    lines = [tr(s, "MXIK katalogidan topilgan variantlar:", "Варианты из каталога MXIK:")]
    for i, item in enumerate(items[:8]):
        code, uz, ru = mxik_item_text(item)
        if not code:
            continue
        s["mxik_results"].append({"code":code,"uz":uz,"ru":ru})
        name = ru if s["lang"] == "ru" else uz
        lines.append(f"{i+1}. {name or 'Nomi ko‘rsatilmagan'}\nMXIK: {code}")
        rows.append([(f"{i+1}. {code}", f"mxikpick:{len(s['mxik_results'])-1}")])
    rows.append([(tr(s,"✍️ Boshqa kodni kiritish","✍️ Ввести другой код"),"mxik:manual")])
    s["step"] = "mxik_pick"
    await update.effective_message.reply_text("\n\n".join(lines), reply_markup=kb(rows))

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    s = sessions.get(user_id)
    if not s or not s.get("lang"):
        await update.effective_message.reply_text("Avval /start buyrug‘ini yuboring.")
        return
    if s.get("done"):
        await update.effective_message.reply_text(tr(s, "Yangi mahsulot uchun /newproduct yuboring.", "Для нового товара отправьте /newproduct."))
        return
    text = (update.effective_message.text or "").strip()
    if not text:
        return
    step = s["step"]

    if step == "mxik_search":
        await handle_mxik_search(update, context, s, text)
        return
    if step == "mxik_manual":
        digits = "".join(ch for ch in text if ch.isdigit())
        if len(digits) != 17:
            await update.effective_message.reply_text(tr(s, f"MXIK 17 xonali bo‘lishi kerak. Siz {len(digits)} ta raqam kiritdingiz.", f"MXIK должен содержать 17 цифр. Вы ввели {len(digits)} цифр."))
            return
        s["data"]["mxik"] = digits
        # Kod kiritildi; katalog metadata tekshiruvi alohida, xavfsiz tarzda uriniladi.
        found = await mxik_search(digits)
        if found:
            item = found[0]
            code, uz, ru = mxik_item_text(item)
            if code == digits:
                s["data"]["mxik_catalog_name_uz"] = uz
                s["data"]["mxik_catalog_name_ru"] = ru
                await update.effective_message.reply_text(
                    f"MXIK: {digits}\n{uz}\n{ru}\n\n" +
                    tr(s, "Katalogdan topildi. Keyingi bosqichga o‘tamiz.", "Найдено в каталоге. Переходим дальше.")
                )
            else:
                await update.effective_message.reply_text(tr(s, f"MXIK kodi qabul qilindi: {digits}. Katalogdagi qo‘shimcha ma’lumotni avtomatik tasdiqlab bo‘lmadi.", f"Код MXIK принят: {digits}. Не удалось автоматически подтвердить данные каталога."))
        else:
            await update.effective_message.reply_text(tr(s, f"MXIK kodi qabul qilindi: {digits}. Katalog hozir tekshira olmadi; kodni rasmiy katalogda tekshiring.", f"Код MXIK принят: {digits}. Каталог сейчас не смог проверить его; проверьте код на официальном портале."))
        s["step"] = "width"
        await prompt_step(context.bot, update.effective_chat.id, s)
        return

    if step == "category":
        s["data"]["category"] = text
        await advance(context.bot, update.effective_chat.id, s)
        return

    limit = LIMITS.get(step)
    if limit and len(text) > limit:
        await update.effective_message.reply_text(tr(
            s,
            f"❌ Matn juda uzun: {len(text)} belgi. Ruxsat etilgan limit: {limit}. {len(text)-limit} ta belgini qisqartiring.",
            f"❌ Текст слишком длинный: {len(text)} символов. Лимит: {limit}. Сократите на {len(text)-limit} символов."
        ))
        return
    if limit:
        await update.effective_message.reply_text(tr(s, f"✅ {len(text)}/{limit} belgi.", f"✅ {len(text)}/{limit} символов."))

    if step in {"width","length","height","weight","price","discount"}:
        if not text.isdigit() or int(text) <= 0 and step != "discount":
            await update.effective_message.reply_text(tr(s, "Faqat musbat butun son kiriting.", "Введите положительное целое число."))
            return
        if step == "discount" and not text.isdigit():
            await update.effective_message.reply_text(tr(s, "Chegirmani so‘mda raqam bilan kiriting.", "Введите скидку числом в сумах."))
            return

    s["data"][step] = text
    await advance(context.bot, update.effective_chat.id, s)

async def handle_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = sessions.get(update.effective_user.id)
    if not s or not s.get("lang") or s.get("done"):
        await update.effective_message.reply_text("Avval /start yuboring.")
        return
    step = s["step"]
    m = update.effective_message
    file_id = None
    if step in ("photos","certificates"):
        if m.photo:
            file_id = m.photo[-1].file_id
        elif m.document:
            file_id = m.document.file_id
    elif step == "video":
        if m.video:
            file_id = m.video.file_id
        elif m.document:
            file_id = m.document.file_id
    elif step == "photo360":
        if m.document:
            file_id = m.document.file_id
    if not file_id:
        await m.reply_text(tr(s, "Bu bosqich uchun mos rasm yoki fayl yuboring.", "Отправьте подходящее фото или файл для этого шага."))
        return
    arr = s["data"].setdefault(step, [])
    max_count = 10 if step == "photos" else 1
    if len(arr) >= max_count:
        await m.reply_text(tr(s, "Fayl limiti tugadi. «Tayyor» tugmasini bosing.", "Лимит файлов достигнут. Нажмите «Готово»."))
        return
    arr.append(file_id)
    await m.reply_text(tr(s, f"Qabul qilindi: {len(arr)}/{max_count}.", f"Принято: {len(arr)}/{max_count}."), reply_markup=kb([[(tr(s,"✅ Tayyor","✅ Готово"),"ready")]]))

async def result(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = sessions.get(update.effective_user.id)
    if not s or not s.get("lang"):
        await update.effective_message.reply_text("/start")
        return
    lines = []
    names = {
        "name_uz":"Mahsulot nomi (UZ)", "name_ru":"Название товара (RU)",
        "stores":"Do‘konlar", "category":"Kategoriya", "country":"Mamlakat",
        "brand":"Brend", "model":"Model", "short_uz":"Qisqa tavsif (UZ)",
        "short_ru":"Краткое описание (RU)", "full_uz":"To‘liq tavsif (UZ)",
        "full_ru":"Полное описание (RU)", "sku":"SKU", "mxik":"MXIK",
        "width":"Kenglik (mm)", "length":"Uzunlik (mm)", "height":"Balandlik (mm)",
        "weight":"Og‘irlik (g)", "price":"Narx (so‘m)", "discount":"Chegirma (so‘m)",
        "properties":"Kategoriya xususiyatlari"
    }
    for key, value in s["data"].items():
        if isinstance(value, list):
            value = f"{len(value)} ta fayl"
        lines.append(f"{names.get(key,key)}: {value if value is not None else '—'}")
    msg = "\n\n".join(lines) or "—"
    for pos in range(0, len(msg), 3500):
        await update.effective_message.reply_text(msg[pos:pos+3500])

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    s = sessions.get(uid)
    data = q.data

    if data.startswith("lang:"):
        lang = data.split(":",1)[1]
        if lang not in ("uz","ru"):
            return
        reset_session(uid, lang)
        s = sessions[uid]
        await q.message.reply_text(menu_text(s), reply_markup=main_menu(s))
        return

    if data.startswith("menu:"):
        action = data.split(":",1)[1]
        if action == "new":
            reset_session(uid, s.get("lang","uz"))
            s = sessions[uid]
            await prompt_step(context.bot, q.message.chat_id, s)
        elif action == "about":
            await q.message.reply_text(tr(s, "BEK UZUM AUTO mahsulot kartochkasi ma’lumotlarini yig‘ishga yordam beradi. Hozircha avtomatik joylashtirish funksiyasi yo‘q.", "BEK UZUM AUTO помогает собирать данные карточки товара. Автоматической публикации пока нет."))
        elif action == "help":
            await q.message.reply_text(tr(s, "Buyruqlar: /start, /newproduct, /result, /language, /help.", "Команды: /start, /newproduct, /result, /language, /help."))
        elif action == "language":
            reset_session(uid)
            await q.message.reply_text("Tilni tanlang / Выберите язык", reply_markup=kb([[("🇺🇿 O‘zbekcha","lang:uz"),("🇷🇺 Русский","lang:ru")]]))
        return

    if not s:
        return
    if data == "skip":
        optional = {"country","brand","model","video","photo360","characteristics","size_chart","composition","care","certificates","discount"}
        if s["step"] not in optional:
            return
        s["data"][s["step"]] = None
        await advance(context.bot, q.message.chat_id, s)
        return
    if data == "ready":
        if s["step"] not in {"photos","video","photo360","certificates"}:
            return
        if not s["data"].get(s["step"]):
            await q.message.reply_text(tr(s, "Avval kamida bitta fayl yuboring.", "Сначала отправьте хотя бы один файл."))
            return
        await advance(context.bot, q.message.chat_id, s)
        return
    if data.startswith("cat:"):
        choice = data.split(":",1)[1]
        if choice == "other":
            s["step"] = "category"
            await q.message.reply_text(tr(s, "Kategoriya nomini yozing.", "Введите название категории."))
            return
        choices = category_suggestions(s["data"].get("name_uz",""), s["data"].get("name_ru",""))
        try:
            s["data"]["category"] = choices[int(choice)]
        except Exception:
            return
        await advance(context.bot, q.message.chat_id, s)
        return
    if data.startswith("mxik:"):
        mode = data.split(":",1)[1]
        if mode == "search":
            s["step"] = "mxik_search"
            await prompt_step(context.bot, q.message.chat_id, s)
        elif mode == "manual":
            s["step"] = "mxik_manual"
            await prompt_step(context.bot, q.message.chat_id, s)
        return
    if data.startswith("mxikpick:"):
        try:
            item = s["mxik_results"][int(data.split(":",1)[1])]
        except Exception:
            return
        s["data"]["mxik"] = item["code"]
        s["data"]["mxik_catalog_name_uz"] = item["uz"]
        s["data"]["mxik_catalog_name_ru"] = item["ru"]
        await q.message.reply_text(
            f"MXIK: {item['code']}\n{item['uz']}\n{item['ru']}\n\n" +
            tr(s, "Kod tanlandi.", "Код выбран.")
        )
        s["step"] = "width"
        await prompt_step(context.bot, q.message.chat_id, s)

async def new_product(update, context):
    s = sessions.get(update.effective_user.id)
    lang = s.get("lang") if s else None
    if not lang:
        await start(update, context)
        return
    reset_session(update.effective_user.id, lang)
    await prompt_step(context.bot, update.effective_chat.id, sessions[update.effective_user.id])

async def post_init(app):
    await set_commands(app)

def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN Render Environment’da sozlanmagan!")
    start_health_server()
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("about", about))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("settings", language_cmd))
    app.add_handler(CommandHandler("language", language_cmd))
    app.add_handler(CommandHandler("newproduct", new_product))
    app.add_handler(CommandHandler("result", result))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.PHOTO | filters.VIDEO | filters.Document.ALL, handle_media))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
