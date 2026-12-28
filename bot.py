
import os
import asyncio
import logging
import threading

from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
PORT = int(os.getenv("PORT", "10000"))

web = Flask(__name__)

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

FIELDS = [
    "name_uz",
    "name_ru",
    "brand",
    "model",
    "country",
    "desc_uz",
    "desc_ru",
    "sku",
    "mxik",
    "barcode",
    "price",
    "length",
    "width",
    "height",
    "weight",
]

QUESTIONS = {
    "uz": [
        "Mahsulot nomini o‘zbek tilida kiriting:",
        "Mahsulot nomini rus tilida kiriting:",
        "Brend nomini kiriting:",
        "Modelini kiriting:",
        "Ishlab chiqarilgan mamlakatini kiriting:",
        "Mahsulot tavsifini o‘zbek tilida kiriting:",
        "Mahsulot tavsifini rus tilida kiriting:",
        "SKU kodini kiriting (7 belgigacha):",
        "MXIK kodini kiriting:",
        "Shtrix-kodni kiriting. Bo‘lmasa - yuboring:",
        "Narxini so‘mda kiriting:",
        "Qadoq uzunligi (mm):",
        "Qadoq eni (mm):",
        "Qadoq balandligi (mm):",
        "Qadoq og‘irligi (gramm):",
    ],
    "ru": [
        "Введите название товара на узбекском языке:",
        "Введите название товара на русском языке:",
        "Введите бренд:",
        "Введите модель:",
        "Введите страну производства:",
        "Введите описание товара на узбекском языке:",
        "Введите описание товара на русском языке:",
        "Введите SKU (до 7 символов):",
        "Введите код MXIK:",
        "Введите штрихкод. Если нет, отправьте -:",
        "Введите цену в сумах:",
        "Длина упаковки (мм):",
        "Ширина упаковки (мм):",
        "Высота упаковки (мм):",
        "Вес упаковки (граммы):",
    ],
}


@web.route("/")
def home():
    return "BEK UZUM AUTO ishlayapti!"


@web.route("/health")
def health():
    return "OK"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()

    keyboard = [
        [
            InlineKeyboardButton("🇺🇿 O‘zbekcha", callback_data="lang_uz"),
            InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru"),
        ]
    ]

    await update.message.reply_text(
        "BEK UZUM AUTO\n\nTilni tanlang / Выберите язык:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def choose_language(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    lang = query.data.replace("lang_", "")
    context.user_data["language"] = lang

    keyboard = []
    for i in range(0, len(CATEGORIES), 2):
        row = [
            InlineKeyboardButton(
                CATEGORIES[i], callback_data=f"cat_{i}"
            )
        ]
        if i + 1 < len(CATEGORIES):
            row.append(
                InlineKeyboardButton(
                    CATEGORIES[i + 1],
                    callback_data=f"cat_{i + 1}",
                )
            )
        keyboard.append(row)

    title = (
        "Mahsulot kategoriyasini tanlang:"
        if lang == "uz"
        else "Выберите категорию товара:"
    )

    await query.edit_message_text(
        title,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def choose_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    index = int(query.data.replace("cat_", ""))
    context.user_data["category"] = CATEGORIES[index]
    context.user_data["answers"] = {}
    context.user_data["step"] = 0

    lang = context.user_data["language"]

    await query.edit_message_text(
        ("Tanlangan kategoriya: " if lang == "uz" else "Категория: ")
        + CATEGORIES[index]
    )

    await query.message.reply_text(QUESTIONS[lang][0])


async def collect_answer(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    if "step" not in context.user_data:
        await update.message.reply_text(
            "Boshlash uchun /start buyrug‘ini yuboring."
        )
        return

    lang = context.user_data["language"]
    step = context.user_data["step"]
    value = update.message.text.strip()

    field = FIELDS[step]

    if field == "sku" and (not value or len(value) > 7):
        await update.message.reply_text(
            "SKU 1–7 belgidan iborat bo‘lishi kerak."
            if lang == "uz"
            else "SKU должен содержать от 1 до 7 символов."
        )
        return

    if field == "barcode" and not value:
        value = "-"

    if field in ("price", "length", "width", "height", "weight"):
        try:
            number = float(value.replace(",", "."))
            if number <= 0:
                raise ValueError
            value = str(number)
        except ValueError:
            await update.message.reply_text(
                "Iltimos, musbat son kiriting."
                if lang == "uz"
                else "Пожалуйста, введите положительное число."
            )
            return

    context.user_data["answers"][field] = value
    step += 1
    context.user_data["step"] = step

    if step < len(FIELDS):
        await update.message.reply_text(QUESTIONS[lang][step])
        return

    answers = context.user_data["answers"]

    volume = (
        float(answers["length"])
        * float(answers["width"])
        * float(answers["height"])
        / 1_000_000
    )

    if lang == "uz":
        result = (
            "✅ MAHSULOT KARTOCHKASI\n\n"
            f"Kategoriya: {context.user_data['category']}\n"
            f"Nomi (UZ): {answers['name_uz']}\n"
            f"Nomi (RU): {answers['name_ru']}\n"
            f"Brend: {answers['brand']}\n"
            f"Model: {answers['model']}\n"
            f"Mamlakat: {answers['country']}\n\n"
            f"Tavsif (UZ): {answers['desc_uz']}\n"
            f"Tavsif (RU): {answers['desc_ru']}\n\n"
            f"SKU: {answers['sku']}\n"
            f"MXIK: {answers['mxik']}\n"
            f"Shtrix-kod: {answers['barcode']}\n"
            f"Narx: {answers['price']} so‘m\n\n"
            f"Qadoq: {answers['length']} × "
            f"{answers['width']} × {answers['height']} mm\n"
            f"Og‘irligi: {answers['weight']} g\n"
            f"Qadoq hajmi: {volume:.4f} litr\n\n"
            "Kartochka tayyor. Yangi mahsulot uchun /start yuboring."
        )
    else:
        result = (
            "✅ КАРТОЧКА ТОВАРА\n\n"
            f"Категория: {context.user_data['category']}\n"
            f"Название (UZ): {answers['name_uz']}\n"
            f"Название (RU): {answers['name_ru']}\n"
            f"Бренд: {answers['brand']}\n"
            f"Модель: {answers['model']}\n"
            f"Страна: {answers['country']}\n\n"
            f"Описание (UZ): {answers['desc_uz']}\n"
            f"Описание (RU): {answers['desc_ru']}\n\n"
            f"SKU: {answers['sku']}\n"
            f"MXIK: {answers['mxik']}\n"
            f"Штрихкод: {answers['barcode']}\n"
            f"Цена: {answers['price']} сум\n\n"
            f"Упаковка: {answers['length']} × "
            f"{answers['width']} × {answers['height']} мм\n"
            f"Вес: {answers['weight']} г\n"
            f"Объём упаковки: {volume:.4f} л\n\n"
            "Карточка готова. Для нового товара отправьте /start."
        )

    context.user_data.pop("step", None)
    await update.message.reply_text(result)


async def run_bot():
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        CallbackQueryHandler(choose_language, pattern="^lang_")
    )
    application.add_handler(
        CallbackQueryHandler(choose_category, pattern="^cat_")
    )
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, collect_answer)
    )

    await application.initialize()

    try:
        await application.updater.start_polling()
        await application.start()
        logging.info("BEK UZUM AUTO ishga tushdi.")
        await asyncio.Event().wait()
    finally:
        if application.updater.running:
            await application.updater.stop()
        if application.running:
            await application.stop()
        await application.shutdown()


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN topilmadi!")

    threading.Thread(
        target=lambda: web.run(
            host="0.0.0.0",
            port=PORT,
            use_reloader=False,
        ),
        daemon=True,
    ).start()

    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
