import os
import threading
from flask import Flask
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# ==============================
# BEK UZUM AUTO
# ==============================

BOT_TOKEN = os.getenv("BOT_TOKEN")

LANG, CATEGORY, PRODUCT_INFO = range(3)

app_web = Flask(__name__)

@app_web.route("/")
def home():
    return "BEK UZUM AUTO ishlayapti!"

@app_web.route("/health")
def health():
    return "OK", 200


def run_web():
    port = int(os.getenv("PORT", "10000"))
    app_web.run(host="0.0.0.0", port=port)


# 22 ta asosiy Uzum kategoriyasi
CATEGORIES = [
    "Автотовары",
    "Аксессуары",
    "Бытовая техника",
    "Бытовая химия",
    "Дача, сад и огород",
    "Детские товары",
    "Животные",
    "Здоровье",
    "Зоотовары",
    "Канцтовары",
    "Книги",
    "Красота и уход",
    "Мебель",
    "Обувь",
    "Одежда",
    "Продукты питания",
    "Спорт и отдых",
    "Строительство и ремонт",
    "Товары для дома",
    "Туризм, рыбалка и охота",
    "Хобби и творчество",
    "Электроника",
]

QUESTIONS = {
    "uz": [
        ("product_name_uz", "Mahsulot nomini o‘zbek tilida yozing:"),
        ("product_name_ru", "Mahsulot nomini rus tilida yozing:"),
        ("brand", "Brendini yozing. Bo‘lmasa — deb yozing:"),
        ("model", "Modelini yozing. Bo‘lmasa — deb yozing:"),
        ("country", "Ishlab chiqarilgan davlatni yozing:"),
        ("sku", "SKU kodini yozing (7 ta belgigacha):"),
        ("mxik", "MXIK kodini kiriting. Bilmasangiz — deb yozing:"),
        ("barcode", "Shtrix-kodini kiriting. Bo‘lmasa — deb yozing:"),
        ("price", "Mahsulot narxini so‘mda kiriting:"),
        ("length", "Qadoq uzunligi (mm):"),
        ("width", "Qadoq eni (mm):"),
        ("height", "Qadoq balandligi (mm):"),
        ("weight", "Qadoq og‘irligi (gramm):"),
        ("description_uz", "Mahsulot tavsifini o‘zbek tilida yozing:"),
        ("description_ru", "Mahsulot tavsifini rus tilida yozing:"),
    ],
    "ru": [
        ("product_name_uz", "Введите название товара на узбекском языке:"),
        ("product_name_ru", "Введите название товара на русском языке:"),
        ("brand", "Введите бренд. Если нет — напишите «-»:"),
        ("model", "Введите модель. Если нет — напишите «-»:"),
        ("country", "Укажите страну производства:"),
        ("sku", "Введите SKU (до 7 символов):"),
        ("mxik", "Введите код MXIK. Если не знаете — напишите «-»:"),
        ("barcode", "Введите штрихкод. Если нет — напишите «-»:"),
        ("price", "Введите цену товара в сумах:"),
        ("length", "Длина упаковки (мм):"),
        ("width", "Ширина упаковки (мм):"),
        ("height", "Высота упаковки (мм):"),
        ("weight", "Вес упаковки (граммы):"),
        ("description_uz", "Введите описание товара на узбекском языке:"),
        ("description_ru", "Введите описание товара на русском языке:"),
    ],
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()

    keyboard = [
        [
            InlineKeyboardButton("🇺🇿 O‘zbekcha", callback_data="lang_uz"),
            InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru"),
        ]
    ]

    await update.message.reply_text(
        "BEK UZUM AUTO botiga xush kelibsiz!\n\n"
        "Tilni tanlang / Выберите язык:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return LANG


async def choose_language(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    language = query.data.replace("lang_", "")
    context.user_data["language"] = language

    keyboard = []
    row = []

    for index, category in enumerate(CATEGORIES):
        row.append(
            InlineKeyboardButton(
                category,
                callback_data=f"cat_{index}",
            )
        )
        if len(row) == 2:
            keyboard.append(row)
            row = []

    if row:
        keyboard.append(row)

    if language == "uz":
        message = "Mahsulot kategoriyasini tanlang:"
    else:
        message = "Выберите категорию товара:"

    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return CATEGORY


async def choose_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    index = int(query.data.replace("cat_", ""))
    category = CATEGORIES[index]

    context.user_data["category"] = category
    context.user_data["answers"] = {}
    context.user_data["question_index"] = 0

    language = context.user_data["language"]
    first_question = QUESTIONS[language][0][1]

    await query.edit_message_text(
        f"Tanlangan kategoriya: {category}\n\n{first_question}"
        if language == "uz"
        else f"Выбранная категория: {category}\n\n{first_question}"
    )
    return PRODUCT_INFO


async def receive_product_info(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    language = context.user_data["language"]
    answers = context.user_data["answers"]
    index = context.user_data["question_index"]

    field_name, question = QUESTIONS[language][index]
    value = update.message.text.strip()

    if field_name == "sku" and value != "-" and len(value) > 7:
        await update.message.reply_text(
            "SKU 7 ta belgidan oshmasligi kerak."
            if language == "uz"
            else "SKU не должен превышать 7 символов."
        )
        return PRODUCT_INFO

    answers[field_name] = value

    index += 1
    context.user_data["question_index"] = index

    if index < len(QUESTIONS[language]):
        next_question = QUESTIONS[language][index][1]
        await update.message.reply_text(next_question)
        return PRODUCT_INFO

    # Qadoq hajmi litrda: mm³ / 1 000 000
    try:
        length = float(answers["length"])
        width = float(answers["width"])
        height = float(answers["height"])
        volume = (length * width * height) / 1_000_000
        volume_text = f"{volume:.3f} litr"
    except (ValueError, TypeError):
        volume_text = "Hisoblanmadi — o‘lchamlarni tekshiring"

    category = context.user_data["category"]

    result = (
        "📦 MAHSULOT KARTOCHKASI\n\n"
        f"Kategoriya: {category}\n\n"
        f"🇺🇿 Nomi: {answers['product_name_uz']}\n"
        f"🇷🇺 Название: {answers['product_name_ru']}\n"
        f"Brend: {answers['brand']}\n"
        f"Model: {answers['model']}\n"
        f"Ishlab chiqarilgan davlat: {answers['country']}\n\n"
        f"SKU: {answers['sku']}\n"
        f"MXIK: {answers['mxik']}\n"
        f"Shtrix-kod: {answers['barcode']}\n"
        f"Narxi: {answers['price']} so‘m\n\n"
        f"Qadoq uzunligi: {answers['length']} mm\n"
        f"Qadoq eni: {answers['width']} mm\n"
        f"Qadoq balandligi: {answers['height']} mm\n"
        f"Qadoq og‘irligi: {answers['weight']} g\n"
        f"Qadoq hajmi: {volume_text}\n\n"
        f"🇺🇿 Tavsif:\n{answers['description_uz']}\n\n"
        f"🇷🇺 Описание:\n{answers['description_ru']}"
    )

    await update.message.reply_text(
        result,
        reply_markup=ReplyKeyboardRemove(),
    )

    await update.message.reply_text(
        "Yangi mahsulot kiritish uchun /start buyrug‘ini yuboring."
        if language == "uz"
        else "Для добавления нового товара отправьте команду /start."
    )

    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Jarayon bekor qilindi. Qayta boshlash uchun /start yuboring.",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN topilmadi. Render Environment bo‘limiga token kiriting."
        )

    threading.Thread(target=run_web, daemon=True).start()

    application = Application.builder().token(BOT_TOKEN).build()

    conversation = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            LANG: [
                CallbackQueryHandler(
                    choose_language,
                    pattern=r"^lang_(uz|ru)$",
                )
            ],
            CATEGORY: [
                CallbackQueryHandler(
                    choose_category,
                    pattern=r"^cat_\d+$",
                )
            ],
            PRODUCT_INFO: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_product_info,
                )
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    application.add_handler(conversation)
    application.add_handler(CommandHandler("cancel", cancel))

    print("BEK UZUM AUTO ishga tushdi!")
    application.run_polling()


if __name__ == "__main__":
    main()
