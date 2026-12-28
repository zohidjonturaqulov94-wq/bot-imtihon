import asyncio
import html
import io
import logging
from pathlib import Path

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

from services.code_converter import (
    LANGUAGES,
    POPULAR_PAIRS,
    convert_code,
    get_lang_label,
)

logger = logging.getLogger(__name__)
router = Router()

CODE_CONVERTER_BUTTON_TEXT = "🔄 Kod Konverter"
MAX_CODE_FILE_BYTES = 512 * 1024  # 512 KB
MAX_INLINE_CODE_CHARS = 3200


class CodeConverterStates(StatesGroup):
    waiting_for_code = State()


def _get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Asosiy Menyu")]],
        resize_keyboard=True,
    )


def get_converter_menu_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(POPULAR_PAIRS), 2):
        row: list[InlineKeyboardButton] = []
        for src, dst in POPULAR_PAIRS[i : i + 2]:
            s_meta = LANGUAGES[src]
            d_meta = LANGUAGES[dst]
            row.append(
                InlineKeyboardButton(
                    text=f"{s_meta['icon']} {s_meta['name']} → {d_meta['name']} {d_meta['icon']}",
                    callback_data=f"cc_pair:{src}:{dst}",
                )
            )
        rows.append(row)

    rows.append([InlineKeyboardButton(text="🔀 Boshqa til juftligi tanlash", callback_data="cc_custom")])
    rows.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _get_source_picker_keyboard() -> InlineKeyboardMarkup:
    keys = list(LANGUAGES.keys())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(keys), 2):
        row = [
            InlineKeyboardButton(text=get_lang_label(k), callback_data=f"cc_src:{k}")
            for k in keys[i : i + 2]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Tezkor ro'yxat", callback_data="cc_menu")])
    rows.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _get_target_picker_keyboard(src: str) -> InlineKeyboardMarkup:
    keys = [k for k in LANGUAGES.keys() if k != src]
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(keys), 2):
        row = [
            InlineKeyboardButton(text=get_lang_label(k), callback_data=f"cc_pair:{src}:{k}")
            for k in keys[i : i + 2]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Manba tilni o'zgartirish", callback_data="cc_custom")])
    rows.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _get_result_keyboard(src: str, dst: str) -> InlineKeyboardMarkup:
    s_name = LANGUAGES[src]["name"]
    d_name = LANGUAGES[dst]["name"]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔁 Teskari: {d_name} → {s_name}",
                    callback_data=f"cc_pair:{dst}:{src}",
                )
            ],
            [
                InlineKeyboardButton(text="🔀 Boshqa til tanlash", callback_data="cc_menu"),
                InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu"),
            ],
        ]
    )


def _menu_text() -> str:
    return (
        "🔄 <b>Kod Konverter (Oflayn)</b>\n\n"
        "Bir dasturlash tilidagi kodni boshqa tilga tez va bepul o'giring!\n"
        "<i>(Masalan: JavaScript → Python, Python → JS, C++, Java, PHP, C#)</i>\n\n"
        "👇 Kerakli yo'nalishni tanlang:"
    )


def _prompt_text(src: str, dst: str) -> str:
    src_label = get_lang_label(src)
    dst_label = get_lang_label(dst)
    src_ext = LANGUAGES[src]["ext"]
    return (
        f"🔄 <b>{src_label} → {dst_label}</b>\n\n"
        f"O'girish kerak bo'lgan <b>{LANGUAGES[src]['name']}</b> kodini shu yerga matn "
        f"ko'rinishida yuboring yoki fayl (<code>{src_ext}</code>, <code>.txt</code>) tashlang.\n\n"
        "💡 <i>Bir necha marta ketma-ket kod yuborishingiz mumkin. "
        "Chiqish uchun «🔙 Asosiy Menyu» tugmasini bosing.</i>"
    )


async def _edit_or_send(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except TelegramAPIError:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.message(Command("convert"))
@router.message(F.text == CODE_CONVERTER_BUTTON_TEXT)
@router.message(F.text.lower().contains("kod konverter"))
async def open_converter_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        _menu_text(),
        reply_markup=get_converter_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.in_({"open_code_converter", "cc_menu"}))
async def open_converter_menu_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await _edit_or_send(callback, _menu_text(), get_converter_menu_keyboard())
    await callback.answer()


@router.callback_query(F.data == "cc_custom")
async def converter_custom_source_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await _edit_or_send(
        callback,
        "1️⃣ <b>Manba tilni tanlang</b> (qaysi tildan o'girilsin?):",
        _get_source_picker_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cc_src:"))
async def converter_custom_target_callback(callback: CallbackQuery):
    src = callback.data.split(":", 1)[1].strip().lower()
    if src not in LANGUAGES:
        await callback.answer("Til topilmadi.", show_alert=True)
        return
    await _edit_or_send(
        callback,
        f"Manba til: <b>{get_lang_label(src)}</b>\n\n"
        "2️⃣ <b>Maqsad tilni tanlang</b> (qaysi tilga o'girilsin?):",
        _get_target_picker_keyboard(src),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cc_pair:"))
async def converter_select_pair_callback(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":", 2)
    if len(parts) != 3:
        await callback.answer("Noto'g'ri tanlov.", show_alert=True)
        return
    _, src, dst = parts
    if src not in LANGUAGES or dst not in LANGUAGES:
        await callback.answer("Noma'lum til.", show_alert=True)
        return

    await state.set_state(CodeConverterStates.waiting_for_code)
    await state.update_data(source_lang=src, target_lang=dst)

    prompt = _prompt_text(src, dst)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔁 Teskari: {LANGUAGES[dst]['name']} → {LANGUAGES[src]['name']}",
                    callback_data=f"cc_pair:{dst}:{src}",
                )
            ],
            [
                InlineKeyboardButton(text="🔀 Boshqa til tanlash", callback_data="cc_menu"),
                InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu"),
            ],
        ]
    )
    await _edit_or_send(callback, prompt, kb)
    await callback.message.answer(
        f"✍️ Endi <b>{LANGUAGES[src]['name']}</b> kodini yuboring:",
        reply_markup=_get_cancel_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


async def _run_conversion_and_reply(
    message: Message,
    code_text: str,
    src: str,
    dst: str,
    send_as_file: bool = False,
    original_filename: str | None = None,
) -> None:
    try:
        res = await asyncio.to_thread(convert_code, code_text, src, dst)
    except ValueError as exc:
        await message.answer(
            f"⚠️ {html.escape(str(exc))}",
            reply_markup=_get_result_keyboard(src, dst),
            parse_mode="HTML",
        )
        return
    except Exception:
        logger.exception("Kod konvertatsiyasida xatolik")
        await message.answer(
            "⚠️ Kodni o'girishda kutilmagan xatolik yuz berdi. Iltimos, kodni tekshirib qayta yuboring.",
            reply_markup=_get_result_keyboard(src, dst),
        )
        return

    dst_meta = LANGUAGES[dst]
    header = f"✅ <b>{get_lang_label(src)} → {get_lang_label(dst)}</b>"
    notes_block = ""
    if res.notes:
        notes_lines = "\n".join(f"ℹ️ <i>{html.escape(n)}</i>" for n in res.notes)
        notes_block = f"\n\n{notes_lines}"

    result_kb = _get_result_keyboard(src, dst)
    must_send_file = send_as_file or len(res.code) > MAX_INLINE_CODE_CHARS

    if not must_send_file:
        escaped_code = html.escape(res.code)
        text = (
            f"{header}\n\n"
            f'<pre><code class="language-{dst_meta["highlight"]}">{escaped_code}</code></pre>'
            f"{notes_block}"
        )
        if len(text) <= 4096:
            await message.answer(text, reply_markup=result_kb, parse_mode="HTML")
            return

    # Long code or uploaded file -> send as downloadable file
    stem = Path(original_filename).stem if original_filename else "converted"
    out_name = f"{stem}_converted{dst_meta['ext']}" if original_filename else f"converted{dst_meta['ext']}"
    file_bytes = res.code.encode("utf-8")
    doc = BufferedInputFile(file_bytes, filename=out_name)
    caption = f"{header}\n📄 Fayl: <code>{html.escape(out_name)}</code>{notes_block}"
    if len(caption) > 1024:
        caption = f"{header}\n📄 Fayl: <code>{html.escape(out_name)}</code>"
    await message.answer_document(
        document=doc,
        caption=caption,
        reply_markup=result_kb,
        parse_mode="HTML",
    )


@router.message(CodeConverterStates.waiting_for_code, F.document)
async def handle_code_document(message: Message, state: FSMContext):
    data = await state.get_data()
    src = data.get("source_lang", "js")
    dst = data.get("target_lang", "python")

    doc = message.document
    if not doc:
        return
    if doc.file_size and doc.file_size > MAX_CODE_FILE_BYTES:
        await message.answer("⚠️ Fayl hajmi juda katta (maksimum 512 KB).")
        return

    loading = await message.answer("⏳ <b>Kod fayli o'qilib, o'girilmoqda...</b>", parse_mode="HTML")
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

    await _run_conversion_and_reply(
        message,
        code_text=code_text,
        src=src,
        dst=dst,
        send_as_file=True,
        original_filename=doc.file_name,
    )


@router.message(CodeConverterStates.waiting_for_code, F.text, ~F.text.startswith("/"))
async def handle_code_text(message: Message, state: FSMContext):
    data = await state.get_data()
    src = data.get("source_lang", "js")
    dst = data.get("target_lang", "python")
    await _run_conversion_and_reply(
        message,
        code_text=message.text or "",
        src=src,
        dst=dst,
        send_as_file=False,
    )
