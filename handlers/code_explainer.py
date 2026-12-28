import asyncio
import html
import io
import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from services.code_explainer import explain_code, get_explainer_lang_label

logger = logging.getLogger(__name__)
router = Router()

CODE_EXPLAINER_BUTTON_TEXT = "📖 Kod Tushuntirish"
MAX_CODE_FILE_BYTES = 512 * 1024  # 512 KB
MAX_TELEGRAM_TEXT_LEN = 3900

_EXAMPLE_SNIPPETS: dict[str, str] = {
    "js": 'console.log("salom")',
    "py": 'for i in range(5):\n    if i % 2 == 0:\n        print(f"Juft son: {i}")',
    "sql": "SELECT name, age FROM users WHERE age >= 18",
    "html": '<button class="btn">Bosish</button>',
}


class CodeExplainerStates(StatesGroup):
    waiting_for_code = State()


def _get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Asosiy Menyu")]],
        resize_keyboard=True,
    )


def _get_explainer_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text='🟨 Misol: console.log("salom")', callback_data="ce_ex:js"),
            ],
            [
                InlineKeyboardButton(text="🐍 Misol: Python for/if", callback_data="ce_ex:py"),
                InlineKeyboardButton(text="🗃 Misol: SQL", callback_data="ce_ex:sql"),
            ],
            [
                InlineKeyboardButton(text="🌐 Misol: HTML", callback_data="ce_ex:html"),
                InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu"),
            ],
        ]
    )


def _get_after_result_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📖 Misollarni ko'rish", callback_data="ce_menu"),
                InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu"),
            ]
        ]
    )


def _intro_text() -> str:
    return (
        "📖 <b>Kod Tushuntirish (Oflayn)</b>\n\n"
        "Istalgan kodni shu yerga tashlang — bot uni o'zbek tilida sodda qilib "
        "<b>satrma-satr tushuntirib beradi!</b>\n\n"
        "<b>Masalan:</b>\n"
        '<code>console.log("salom")</code>\n'
        "↳ <i>Konsolga \"salom\" matnini chiqaradi.</i>\n\n"
        "Qo'llab-quvvatlanadi: <b>JavaScript, Python, C++, Java, PHP, C#, HTML, CSS, SQL, Bash/Git</b>.\n\n"
        "👇 Kodni matn yoki fayl ko'rinishida yuboring (yoki misolni bosing):"
    )


def _format_explanation_html(code_text: str, filename: str | None = None) -> tuple[str, str]:
    """(html_text, plain_text) qaytaradi."""
    res = explain_code(code_text, filename=filename)
    lang_label = get_explainer_lang_label(res.lang)

    # Short 1-line snippet: crisp, instant answer!
    if len(res.lines) == 1:
        item = res.lines[0]
        html_out = (
            f"📖 <b>Kod tushuntirishi</b> ({lang_label})\n\n"
            f"💻 <code>{html.escape(item.code)}</code>\n"
            f"↳ {html.escape(item.explanation)}"
        )
        plain_out = (
            f"Kod tushuntirishi ({lang_label})\n\n"
            f"{item.code}\n-> {item.explanation}\n"
        )
        return html_out, plain_out

    html_parts = [
        f"📖 <b>Kod tushuntirishi</b> ({lang_label})\n",
        f"📌 <b>Umumiy xulosa:</b> {html.escape(res.summary)}\n",
        "<b>Satrma-satr izoh:</b>",
    ]
    plain_parts = [
        f"Kod tushuntirishi ({lang_label})",
        f"Umumiy xulosa: {res.summary}",
        "",
        "Satrma-satr izoh:",
    ]

    for item in res.lines:
        html_parts.append(
            f"<b>{item.line_no}.</b> <code>{html.escape(item.code)}</code>\n"
            f"   ↳ {html.escape(item.explanation)}"
        )
        plain_parts.append(f"{item.line_no}. {item.code}\n   -> {item.explanation}")

    if res.notes:
        html_parts.append("\n" + "\n".join(f"ℹ️ <i>{html.escape(n)}</i>" for n in res.notes))
        plain_parts.append("\n" + "\n".join(f"* {n}" for n in res.notes))

    return "\n".join(html_parts), "\n".join(plain_parts)


async def _reply_with_explanation(
    message: Message,
    code_text: str,
    filename: str | None = None,
) -> None:
    try:
        html_text, plain_text = await asyncio.to_thread(_format_explanation_html, code_text, filename)
    except ValueError as exc:
        await message.answer(f"⚠️ {html.escape(str(exc))}", parse_mode="HTML")
        return
    except Exception:
        logger.exception("Kodni tushuntirishda xatolik")
        await message.answer(
            "⚠️ Kodni tahlil qilishda kutilmagan xatolik yuz berdi. Boshqa kod yuborib ko'ring."
        )
        return

    kb = _get_after_result_keyboard()
    if len(html_text) <= MAX_TELEGRAM_TEXT_LEN:
        await message.answer(html_text, reply_markup=kb, parse_mode="HTML")
        return

    # Long explanation -> send as .txt file
    out_name = f"{filename}_izoh.txt" if filename else "kod_tushuntirish.txt"
    doc = BufferedInputFile(plain_text.encode("utf-8"), filename=out_name)
    await message.answer_document(
        document=doc,
        caption="📖 <b>Kod tushuntirishi tayyor!</b> (Uzun bo'lgani uchun fayl ko'rinishida yuborildi)",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.message(Command("explain"))
@router.message(F.text == CODE_EXPLAINER_BUTTON_TEXT)
@router.message(F.text.lower().contains("kod tushuntirish"))
async def open_explainer_menu(message: Message, state: FSMContext):
    await state.set_state(CodeExplainerStates.waiting_for_code)
    await message.answer(
        _intro_text(),
        reply_markup=_get_explainer_menu_keyboard(),
        parse_mode="HTML",
    )
    await message.answer(
        "✍️ Tushuntirish kerak bo'lgan kodni yuboring:",
        reply_markup=_get_cancel_keyboard(),
    )


@router.callback_query(F.data.in_({"open_code_explainer", "ce_menu"}))
async def open_explainer_callback(callback: CallbackQuery, state: FSMContext):
    await state.set_state(CodeExplainerStates.waiting_for_code)
    try:
        await callback.message.edit_text(
            _intro_text(),
            reply_markup=_get_explainer_menu_keyboard(),
            parse_mode="HTML",
        )
    except TelegramAPIError:
        await callback.message.answer(
            _intro_text(),
            reply_markup=_get_explainer_menu_keyboard(),
            parse_mode="HTML",
        )
    await callback.message.answer(
        "✍️ Tushuntirish kerak bo'lgan kodni yuboring:",
        reply_markup=_get_cancel_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("ce_ex:"))
async def explainer_example_callback(callback: CallbackQuery, state: FSMContext):
    key = callback.data.split(":", 1)[1].strip().lower()
    sample = _EXAMPLE_SNIPPETS.get(key)
    if not sample:
        await callback.answer("Misol topilmadi.", show_alert=True)
        return
    await state.set_state(CodeExplainerStates.waiting_for_code)
    await _reply_with_explanation(callback.message, sample)
    await callback.answer()


@router.message(CodeExplainerStates.waiting_for_code, F.document)
async def handle_explainer_document(message: Message, state: FSMContext):
    doc = message.document
    if not doc:
        return
    if doc.file_size and doc.file_size > MAX_CODE_FILE_BYTES:
        await message.answer("⚠️ Fayl hajmi juda katta (maksimum 512 KB).")
        return

    loading = await message.answer("⏳ <b>Fayl o'qilib, tahlil qilinmoqda...</b>", parse_mode="HTML")
    try:
        file_info = await message.bot.get_file(doc.file_id)
        buf = io.BytesIO()
        await message.bot.download_file(file_info.file_path, buf)
        raw_bytes = buf.getvalue()
        try:
            code_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            code_text = raw_bytes.decode("latin-1", errors="replace")
    except Exception:
        logger.exception("Kod faylini yuklashda xatolik")
        try:
            await loading.delete()
        except TelegramAPIError:
            pass
        await message.answer("⚠️ Faylni yuklab olishda xatolik yuz berdi.")
        return

    try:
        await loading.delete()
    except TelegramAPIError:
        pass

    await _reply_with_explanation(message, code_text, filename=doc.file_name)


@router.message(CodeExplainerStates.waiting_for_code, F.text, ~F.text.startswith("/"))
async def handle_explainer_text(message: Message, state: FSMContext):
    await _reply_with_explanation(message, message.text or "")
