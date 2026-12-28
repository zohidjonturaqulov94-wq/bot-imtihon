import asyncio
import html
import secrets
from typing import Any

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from services.quiz_bank import (
    LANGUAGES_QUIZ,
    QUESTIONS_PER_QUIZ,
    get_lang_quiz_label,
    get_remaining_count,
    pick_random_quiz,
)

router = Router()

QUIZ_BUTTON_TEXT = "🧠 Testlar"
_LETTERS = ("A", "B", "C", "D")

# user_id -> active quiz session dict
_ACTIVE_SESSIONS: dict[int, dict[str, Any]] = {}


def _build_menu_text() -> str:
    return (
        "🧠 <b>Dasturlash Testlari</b>\n\n"
        f"Dasturlash tilini tanlang — bot sizga <b>{QUESTIONS_PER_QUIZ} ta random savol</b> beradi.\n"
        "<i>(Har kirganingizda yangi savollar chiqadi — barcha savollar tugamaguncha bir xil savol takrorlanmaydi! "
        "Javob variantlari ham har safar aralashtiriladi.)</i>\n\n"
        "👇 Tilni tanlang:"
    )


def _build_menu_keyboard(user_id: int) -> InlineKeyboardMarkup:
    keys = list(LANGUAGES_QUIZ.keys())
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(keys), 2):
        row: list[InlineKeyboardButton] = []
        for lang in keys[i : i + 2]:
            rem, total = get_remaining_count(user_id, lang)
            badge = f"{rem}/{total}"
            row.append(
                InlineKeyboardButton(
                    text=f"{get_lang_quiz_label(lang)} ({badge})",
                    callback_data=f"quiz_lang:{lang}",
                )
            )
        rows.append(row)
    rows.append([InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _progress_bar(current_idx: int, total: int, results: list[bool]) -> str:
    bar = ""
    for i in range(total):
        if i < len(results):
            bar += "🟩" if results[i] else "🟥"
        elif i == current_idx:
            bar += "🟨"
        else:
            bar += "⬜"
    return f"{bar} {min(current_idx + 1, total)}/{total}"


def _format_question_text(session: dict[str, Any]) -> str:
    idx = session["index"]
    q = session["questions"][idx]
    total = len(session["questions"])
    lang_label = get_lang_quiz_label(session["lang"])
    progress = _progress_bar(idx, total, session["results"])

    opts_lines = "\n".join(
        f"<b>{_LETTERS[i]})</b> {html.escape(opt)}"
        for i, opt in enumerate(q["options"])
    )
    cycle_note = (
        "\n<i>🔄 Yangi davra boshlandi — savollar va variantlar qaytadan aralashtirildi.</i>\n"
        if session.get("cycle_reset") and idx == 0
        else ""
    )
    return (
        f"🧠 <b>{lang_label} Test</b>\n"
        f"{progress}{cycle_note}\n\n"
        f"<b>{idx + 1}-savol:</b> {html.escape(q['question'])}\n\n"
        f"{opts_lines}\n\n"
        "👇 <i>To'g'ri javobni tanlang:</i>"
    )


def _question_keyboard(sid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=_LETTERS[i], callback_data=f"quiz_ans:{sid}:{i}")
                for i in range(4)
            ],
            [InlineKeyboardButton(text="❌ Testni tugatish", callback_data=f"quiz_stop:{sid}")],
        ]
    )


def _format_answered_text(session: dict[str, Any], chosen: int) -> str:
    idx = session["index"]
    q = session["questions"][idx]
    correct = q["correct"]
    is_ok = chosen == correct
    total = len(session["questions"])
    lang_label = get_lang_quiz_label(session["lang"])
    progress = _progress_bar(idx, total, session["results"])

    opts_lines = []
    for i, opt in enumerate(q["options"]):
        mark = ""
        if i == correct:
            mark = " ✅"
        elif i == chosen and not is_ok:
            mark = " ❌"
        opts_lines.append(f"<b>{_LETTERS[i]})</b> {html.escape(opt)}{mark}")

    verdict = "✅ <b>To'g'ri javob!</b>" if is_ok else f"❌ <b>Noto'g'ri!</b> To'g'ri javob: <b>{_LETTERS[correct]}</b>"
    return (
        f"🧠 <b>{lang_label} Test</b>\n"
        f"{progress}\n\n"
        f"<b>{idx + 1}-savol:</b> {html.escape(q['question'])}\n\n"
        + "\n".join(opts_lines)
        + f"\n\n{verdict}\n"
        f"💡 <i>{html.escape(q['explanation'])}</i>"
    )


def _next_keyboard(sid: str, is_last: bool) -> InlineKeyboardMarkup:
    btn_text = "📊 Natijani ko'rish" if is_last else "➡️ Keyingi savol"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=btn_text, callback_data=f"quiz_next:{sid}")],
            [InlineKeyboardButton(text="❌ Testni tugatish", callback_data=f"quiz_stop:{sid}")],
        ]
    )


def _format_summary(session: dict[str, Any]) -> tuple[str, InlineKeyboardMarkup]:
    lang = session["lang"]
    lang_label = get_lang_quiz_label(lang)
    results: list[bool] = session["results"]
    total = len(session["questions"])
    answered = len(results)
    score = sum(1 for r in results if r)
    pct = round((score / total) * 100) if total else 0

    if score >= 9:
        badge = "🏆 A'lo! Haqiqiy dasturchi!"
    elif score >= 7:
        badge = "🔥 Juda yaxshi natija!"
    elif score >= 5:
        badge = "👍 Yaxshi, yana biroz mashq qiling!"
    else:
        badge = "📚 O'rganishda davom eting — albatta uddalaysiz!"

    icons = "".join("✅" if r else "❌" for r in results) or "—"
    rem_after = session.get("remaining_after", 0)
    rem_note = (
        f"🆕 Bu tilda yana <b>{rem_after} ta</b> ko'rilmagan savol bor!"
        if rem_after > 0
        else "🔄 Barcha savollar tugadi — keyingi safar yangi davrada aralashtiriladi!"
    )

    text = (
        f"📊 <b>{lang_label} — Test natijasi</b>\n\n"
        f"🎯 To'g'ri javoblar: <b>{score} / {answered}</b> ({pct}%)\n"
        f"{icons}\n\n"
        f"{badge}\n"
        f"{rem_note}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Yana 10 ta yangi savol", callback_data=f"quiz_lang:{lang}")],
            [
                InlineKeyboardButton(text="📚 Boshqa til", callback_data="quiz_menu"),
                InlineKeyboardButton(text="🔙 Asosiy Menyu", callback_data="open_main_menu"),
            ],
        ]
    )
    return text, kb


async def _edit_or_send(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    except TelegramAPIError:
        await callback.message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.message(Command("test", "quiz"))
@router.message(F.text == QUIZ_BUTTON_TEXT)
@router.message(F.text.lower() == "testlar")
async def open_quiz_menu(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id if message.from_user else 0
    markup = await asyncio.to_thread(_build_menu_keyboard, user_id)
    await message.answer(_build_menu_text(), reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data.in_({"open_quiz", "quiz_menu"}))
async def open_quiz_menu_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id if callback.from_user else 0
    markup = await asyncio.to_thread(_build_menu_keyboard, user_id)
    await _edit_or_send(callback, _build_menu_text(), markup)
    await callback.answer()


@router.callback_query(F.data.startswith("quiz_lang:"))
async def start_quiz_language(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = callback.data.split(":", 1)[1].strip().lower()
    if lang not in LANGUAGES_QUIZ:
        await callback.answer("Til topilmadi.", show_alert=True)
        return

    user_id = callback.from_user.id if callback.from_user else 0
    questions, cycle_reset, remaining_after = await asyncio.to_thread(
        pick_random_quiz, user_id, lang, QUESTIONS_PER_QUIZ
    )
    sid = secrets.token_hex(4)
    session = {
        "sid": sid,
        "lang": lang,
        "questions": questions,
        "index": 0,
        "results": [],
        "answered_current": False,
        "cycle_reset": cycle_reset,
        "remaining_after": remaining_after,
    }
    _ACTIVE_SESSIONS[user_id] = session
    await _edit_or_send(callback, _format_question_text(session), _question_keyboard(sid))
    await callback.answer()


@router.callback_query(F.data.startswith("quiz_ans:"))
async def handle_quiz_answer(callback: CallbackQuery):
    parts = callback.data.split(":", 2)
    if len(parts) != 3:
        await callback.answer()
        return
    _, sid, choice_str = parts
    user_id = callback.from_user.id if callback.from_user else 0
    session = _ACTIVE_SESSIONS.get(user_id)
    if not session or session["sid"] != sid:
        await callback.answer("Bu test eskirgan. Yangidan boshlang.", show_alert=True)
        return
    if session["answered_current"]:
        await callback.answer("Bu savolga javob berilgan.")
        return

    try:
        chosen = int(choice_str)
    except ValueError:
        await callback.answer()
        return
    if chosen not in (0, 1, 2, 3):
        await callback.answer()
        return

    idx = session["index"]
    q = session["questions"][idx]
    is_ok = chosen == q["correct"]
    session["results"].append(is_ok)
    session["answered_current"] = True

    is_last = idx + 1 >= len(session["questions"])
    await _edit_or_send(
        callback,
        _format_answered_text(session, chosen),
        _next_keyboard(sid, is_last),
    )
    await callback.answer("✅ To'g'ri!" if is_ok else "❌ Noto'g'ri!")


@router.callback_query(F.data.startswith("quiz_next:"))
async def handle_quiz_next(callback: CallbackQuery):
    sid = callback.data.split(":", 1)[1]
    user_id = callback.from_user.id if callback.from_user else 0
    session = _ACTIVE_SESSIONS.get(user_id)
    if not session or session["sid"] != sid:
        await callback.answer("Bu test eskirgan. Yangidan boshlang.", show_alert=True)
        return
    if not session["answered_current"]:
        await callback.answer("Avval javobni tanlang!", show_alert=True)
        return

    session["index"] += 1
    session["answered_current"] = False
    if session["index"] >= len(session["questions"]):
        _ACTIVE_SESSIONS.pop(user_id, None)
        text, kb = _format_summary(session)
        await _edit_or_send(callback, text, kb)
    else:
        await _edit_or_send(callback, _format_question_text(session), _question_keyboard(sid))
    await callback.answer()


@router.callback_query(F.data.startswith("quiz_stop:"))
async def handle_quiz_stop(callback: CallbackQuery):
    sid = callback.data.split(":", 1)[1]
    user_id = callback.from_user.id if callback.from_user else 0
    session = _ACTIVE_SESSIONS.get(user_id)
    if session and session["sid"] == sid:
        _ACTIVE_SESSIONS.pop(user_id, None)
        if session["results"]:
            text, kb = _format_summary(session)
            await _edit_or_send(callback, text, kb)
            await callback.answer("Test tugatildi.")
            return

    markup = await asyncio.to_thread(_build_menu_keyboard, user_id)
    await _edit_or_send(callback, _build_menu_text(), markup)
    await callback.answer("Test bekor qilindi.")
