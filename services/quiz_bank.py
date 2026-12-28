"""Dasturlash tillari bo'yicha random va takrorlanmaydigan test savollari banki.

Har bir tilda 40 ta savol mavjud (jami 240 ta).
Foydalanuvchi har safar kirganda `data/quiz_history.json` dagi ko'rilgan
savollar hisobga olinadi, shuning uchun barcha savollar tugamaguncha bir xil
savol qayta chiqmaydi va javob variantlari ham har safar aralashtiriladi.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import random
import threading
from typing import Any

from config import DATA_DIR

logger = logging.getLogger(__name__)

QUIZ_HISTORY_PATH = DATA_DIR / "quiz_history.json"
QUESTIONS_PER_QUIZ = 10
_HISTORY_LOCK = threading.Lock()


@dataclass(frozen=True)
class QuizQuestion:
    id: str
    lang: str
    question: str
    options: tuple[str, str, str, str]
    correct_index: int
    explanation: str


LANGUAGES_QUIZ: dict[str, dict[str, str]] = {
    "python": {"name": "Python", "icon": "🐍"},
    "js": {"name": "JavaScript", "icon": "🟨"},
    "html_css": {"name": "HTML / CSS", "icon": "🌐"},
    "cpp": {"name": "C++", "icon": "⚡"},
    "java": {"name": "Java", "icon": "☕"},
    "sql": {"name": "SQL", "icon": "🗃"},
}


def _q(
    lang: str,
    num: int,
    question: str,
    options: list[str] | tuple[str, str, str, str],
    correct_index: int,
    explanation: str,
) -> QuizQuestion:
    assert len(options) == 4, f"{lang}_{num}: 4 ta variant bo'lishi kerak"
    assert 0 <= correct_index < 4, f"{lang}_{num}: noto'g'ri correct_index"
    return QuizQuestion(
        id=f"{lang}_{num:02d}",
        lang=lang,
        question=question,
        options=(options[0], options[1], options[2], options[3]),
        correct_index=correct_index,
        explanation=explanation,
    )


# ---------------------------------------------------------------------------
# 🐍 PYTHON — 40 ta savol
# ---------------------------------------------------------------------------
_PYTHON_QUESTIONS: list[QuizQuestion] = [
    _q("python", 1, "Python'da konsolga matn chiqarish uchun qaysi funksiya ishlatiladi?", ["echo()", "print()", "console.log()", "printf()"], 1, "Python'da ekranga chiqarish uchun print() funksiyasi ishlatiladi."),
    _q("python", 2, "Python'da funksiya qaysi kalit so'z bilan e'lon qilinadi?", ["func", "function", "def", "lambda_def"], 2, "Funksiya def kalit so'zi bilan yaratiladi."),
    _q("python", 3, "Ro'yxatning (list) uzunligini qaysi funksiya qaytaradi?", ["size()", "count()", "length()", "len()"], 3, "len() obyekt elementlari sonini qaytaradi."),
    _q("python", 4, "print(type(5.0)) natijasi nima bo'ladi?", ["<class 'int'>", "<class 'float'>", "<class 'double'>", "<class 'number'>"], 1, "5.0 o'nlik son bo'lgani uchun turi float."),
    _q("python", 5, "Python'da bir qatorli izoh qaysi belgi bilan boshlanadi?", ["//", "<!--", "#", "/*"], 2, "Python'da izoh # belgisi bilan yoziladi."),
    _q("python", 6, "Ro'yxat oxiriga element qo'shish metodi qaysi?", ["push()", "add()", "append()", "insert_end()"], 2, "list.append(x) oxiriga bitta element qo'shadi."),
    _q("python", 7, "O'zgartirib bo'lmaydigan (immutable) ketma-ketlik qaysi?", ["list", "dict", "set", "tuple"], 3, "tuple (kortej) yaratilgandan keyin o'zgarmaydi."),
    _q("python", 8, "7 // 2 ifodasining natijasi nima?", ["3.5", "3", "4", "1"], 1, "// butun qismini olib bo'ladi: 7 // 2 = 3."),
    _q("python", 9, "2 ** 3 ifodasi nimaga teng?", ["6", "5", "8", "9"], 2, "** darajaga ko'tarish operatori: 2³ = 8."),
    _q("python", 10, "10 % 3 ifodasining natijasi qaysi?", ["1", "3", "0", "3.3"], 0, "% bo'lgandagi qoldiqni qaytaradi: 10 % 3 = 1."),
    _q("python", 11, "Python'da bo'sh lug'at (dict) qanday yaratiladi?", ["[]", "()", "{}", "dict[]"], 2, "{} bo'sh dictionary yaratadi (set() esa bo'sh to'plam)."),
    _q("python", 12, "Foydalanuvchidan ma'lumot olish funksiyasi qaysi?", ["scan()", "read()", "input()", "get()"], 2, "input() klaviaturadan matn (str) o'qiydi."),
    _q("python", 13, "input() funksiyasi har doim qaysi turdagi qiymat qaytaradi?", ["int", "str", "float", "bool"], 1, "input() natijasi doimo str bo'ladi."),
    _q("python", 14, "Qaysi metod matnni katta harflarga o'giradi?", ["toUpper()", "uppercase()", "upper()", "cap()"], 2, "str.upper() barcha harflarni katta qiladi."),
    _q("python", 15, "range(5) qaysi sonlarni beradi?", ["1, 2, 3, 4, 5", "0, 1, 2, 3, 4", "0, 1, 2, 3, 4, 5", "1, 2, 3, 4"], 1, "range(5) 0 dan boshlab 5 kirmasdan tugaydi."),
    _q("python", 16, "Python'da «yo'q / bo'sh qiymat» qaysi kalit so'z bilan yoziladi?", ["null", "nil", "void", "None"], 3, "Python'da bo'sh qiymat None hisoblanadi."),
    _q("python", 17, "Xatolarni ushlash uchun qaysi blok ishlatiladi?", ["try / catch", "try / except", "do / error", "check / fail"], 1, "Python'da xatolarni try / except ushlaydi."),
    _q("python", 18, "Tsikldan darhol chiqib ketish operatori qaysi?", ["stop", "exit", "break", "continue"], 2, "break tsiklni butunlay to'xtatadi."),
    _q("python", 19, "Tsiklning joriy qadamini o'tkazib yuborish operatori qaysi?", ["skip", "next", "pass", "continue"], 3, "continue keyingi iteratsiyaga o'tkazadi."),
    _q("python", 20, "Hech narsa qilmaydigan bo'sh buyruq qaysi?", ["noop", "pass", "empty", "skip"], 1, "pass bo'sh blok sintaksis xatosi bermasligi uchun kerak."),
    _q("python", 21, "bool('') (bo'sh matn) qiymati nima?", ["True", "False", "None", "Xato"], 1, "Bo'sh matn, 0, [] va {} mantiqan False bo'ladi."),
    _q("python", 22, "Qaysi operator «va» mantiqiy amalini bajaradi?", ["&&", "&", "and", "AND()"], 2, "Python'da mantiqiy «va» so'zi kichik harfda: and."),
    _q("python", 23, "Matnning bosh va oxiridagi bo'shliqlarni qaysi metod olib tashlaydi?", ["trim()", "clean()", "strip()", "cut()"], 2, "str.strip() chetdagi probel va \\n larni olib tashlaydi."),
    _q("python", 24, "print('a' * 3) natijasi nima bo'ladi?", ["a3", "aaa", "a a a", "TypeError"], 1, "Matnni songa ko'paytirish uni takrorlaydi: 'aaa'."),
    _q("python", 25, "Lug'atdan xatosiz (KeyError siz) qiymat olish metodi qaysi?", ["fetch()", "get()", "find()", "pick()"], 1, "d.get(kalit, standart) xato chiqarmaydi."),
    _q("python", 26, "Qaysi struktura takrorlanuvchi (dublikat) elementlarni saqlamaydi?", ["list", "tuple", "set", "str"], 2, "set faqat noyob elementlarni saqlaydi."),
    _q("python", 27, "Bir qatorli nomsiz funksiya qaysi kalit so'z bilan yoziladi?", ["def", "arrow", "lambda", "inline"], 2, "lambda x: x * 2 qisqa nomsiz funksiya yaratadi."),
    _q("python", 28, "nums = [10, 20, 30]; nums[-1] nimani qaytaradi?", ["10", "20", "30", "IndexError"], 2, "Manfiy indeks oxirdan sanaydi: -1 oxirgi element."),
    _q("python", 29, "List comprehension qaysi qatorda to'g'ri yozilgan?", ["[x for x in range(3)]", "{for x in range(3)}", "(x -> range(3))", "list(x in 3)"], 0, "[ifoda for x in ketma_ketlik] — to'g'ri sintaksis."),
    _q("python", 30, "Klass ichida obyektning o'ziga murojaat qilish uchun qaysi nom odatda ishlatiladi?", ["this", "self", "me", "obj"], 1, "Python'da metodlarning birinchi parametri odatda self."),
    _q("python", 31, "Obyekt yaratilganda avtomatik ishlaydigan konstruktor metodi qaysi?", ["__start__", "__new_obj__", "__init__", "constructor"], 2, "__init__ obyekt maydonlarini boshlang'ich sozlaydi."),
    _q("python", 32, "f-string qanday yoziladi?", ["'Salom {ism}'", "f'Salom {ism}'", "`Salom ${ism}`", "s'Salom {ism}'"], 1, "Matn oldiga f qo'yilsa, {} ichidagi qiymat joylanadi."),
    _q("python", 33, "Faylni avtomatik yopish uchun qaysi konstruksiya tavsiya etiladi?", ["open ... close", "with open(...) as f:", "using file:", "auto open(...)"], 1, "with bloki xato bo'lsa ham faylni avtomatik yopadi."),
    _q("python", 34, "isinstance(10, int) natijasi nima?", ["True", "False", "int", "10"], 0, "10 int turiga mansub, shuning uchun True."),
    _q("python", 35, "Qaysi modul JSON bilan ishlash uchun standart kutubxonada bor?", ["simplejson_ext", "json", "js", "pyjson"], 1, "import json standart kutubxonada mavjud."),
    _q("python", 36, "Ro'yxatni joyida (in-place) tartiblovchi metod qaysi?", ["order()", "sort()", "arrange()", "rank()"], 1, "list.sort() ro'yxatning o'zini o'zgartirib tartiblaydi."),
    _q("python", 37, "Matnni ajratib ro'yxatga aylantiradigan metod qaysi?", ["cut()", "divide()", "split()", "slice()"], 2, "str.split() matnni bo'laklarga ajratadi."),
    _q("python", 38, "Qaysi operator «ro'yxat ichida bormi?» ni tekshiradi?", ["has", "in", "contains", "exists"], 1, "'a' in ['a', 'b'] True qaytaradi."),
    _q("python", 39, "elif nimani anglatadi?", ["end if", "else if", "error if", "equal if"], 1, "elif — else if ning qisqartmasi."),
    _q("python", 40, "print([1, 2] + [3]) natijasi qanday?", ["[4, 2]", "[1, 2, 3]", "Xato", "[[1, 2], [3]]"], 1, "Ikki list ni + bilan qo'shish ularni birlashtiradi."),
]

# ---------------------------------------------------------------------------
# 🟨 JAVASCRIPT — 40 ta savol
# ---------------------------------------------------------------------------
_JS_QUESTIONS: list[QuizQuestion] = [
    _q("js", 1, "JavaScript'da konsolga chiqarish buyrug'i qaysi?", ["print()", "echo()", "console.log()", "write.log()"], 2, "console.log() brauzer yoki Node.js konsoliga chiqaradi."),
    _q("js", 2, "O'zgartirib bo'lmaydigan (qayta tayinlanmaydigan) o'zgaruvchi qaysi kalit so'z bilan ochiladi?", ["var", "let", "const", "fixed"], 2, "const o'zgaruvchisiga qayta qiymat berib bo'lmaydi."),
    _q("js", 3, "5 === '5' ifodasining natijasi nima?", ["true", "false", "undefined", "NaN"], 1, "=== ham qiymatni, ham turni tekshiradi (number != string)."),
    _q("js", 4, "5 == '5' ifodasining natijasi nima?", ["true", "false", "null", "Xato"], 0, "== tur konvertatsiya qilib solishtiradi, natija true."),
    _q("js", 5, "typeof null natijasi JavaScript'da nima?", ["'null'", "'undefined'", "'object'", "'boolean'"], 2, "JS tarixiy xatosi tufayli typeof null === 'object'."),
    _q("js", 6, "Massiv oxiriga element qo'shish metodi qaysi?", ["append()", "add()", "push()", "put()"], 2, "arr.push(x) massiv oxiriga element qo'shadi."),
    _q("js", 7, "Massiv oxiridan element olib tashlash metodi qaysi?", ["pop()", "shift()", "drop()", "remove()"], 0, "pop() oxirgi elementni olib tashlab qaytaradi."),
    _q("js", 8, "Massiv boshidan element olib tashlash metodi qaysi?", ["pop()", "shift()", "unshift()", "slice()"], 1, "shift() birinchi elementni olib tashlaydi."),
    _q("js", 9, "Massiv uzunligini qaysi xossa (property) qaytaradi?", ["size", "count", "length", "len()"], 2, "arr.length — massivdagi elementlar soni."),
    _q("js", 10, "Arrow funksiya sintaksisi qaysi?", ["func => ()", "(a, b) => a + b", "def (a, b) -> a + b", "fn(a, b) : a + b"], 1, "(a, b) => a + b — ES6 arrow function."),
    _q("js", 11, "Qaysi metod har bir elementni o'zgartirib YANGI massiv qaytaradi?", ["forEach()", "map()", "push()", "every()"], 1, "map() yangi massiv qaytaradi, forEach() esa undefined."),
    _q("js", 12, "Faqat shartga mos elementlarni ajratadigan metod qaysi?", ["findAll()", "select()", "filter()", "map()"], 2, "filter() shart rost bo'lgan elementlardan yangi massiv tuzadi."),
    _q("js", 13, "Matnni JSON obyektiga aylantiruvchi metod qaysi?", ["JSON.stringify()", "JSON.parse()", "JSON.toObj()", "JSON.load()"], 1, "JSON.parse(str) matndan JS obyekt/massiv yasaydi."),
    _q("js", 14, "JS obyektini JSON matniga aylantiruvchi metod qaysi?", ["JSON.parse()", "JSON.encode()", "JSON.stringify()", "JSON.dump()"], 2, "JSON.stringify(obj) obyektni JSON satrga aylantiradi."),
    _q("js", 15, "Template literal qaysi tirnoq bilan yoziladi?", ["'...' ", '"..."', "`...`", "f'...'"], 2, "Backtick (`Salom ${ism}`) ichida o'zgaruvchi ishlatish mumkin."),
    _q("js", 16, "let x; console.log(x); nimani chiqaradi?", ["null", "0", "undefined", "false"], 2, "Qiymat berilmagan o'zgaruvchi undefined bo'ladi."),
    _q("js", 17, "Qaysi operator «yoki» mantiqiy amalini bajaradi?", ["&&", "||", "or", "|"], 1, "|| — mantiqiy OR (yoki) operatori."),
    _q("js", 18, "Bir qatorli izoh qanday boshlanadi?", ["#", "//", "--", "<!--"], 1, "JavaScript'da bir qatorli izoh // bilan yoziladi."),
    _q("js", 19, "DOM dan ID bo'yicha element topish metodi qaysi?", ["document.getId()", "document.getElementById()", "document.findById()", "window.byId()"], 1, "document.getElementById('box') mos elementni qaytaradi."),
    _q("js", 20, "Tugma bosilishini ushlash uchun qaysi metod ishlatiladi?", ["onClickAdd()", "listenEvent()", "addEventListener()", "bindClick()"], 2, "el.addEventListener('click', fn) hodisa tinglovchisi qo'shadi."),
    _q("js", 21, "Serverga HTTP so'rov yuborish uchun zamonaviy funksiya qaysi?", ["requestUrl()", "fetch()", "httpGet()", "pull()"], 1, "fetch(url) Promise qaytaruvchi HTTP so'rov API."),
    _q("js", 22, "async funksiya har doim nimani qaytaradi?", ["Array", "Promise", "Callback", "Boolean"], 1, "Har qanday async funksiya Promise qaytaradi."),
    _q("js", 23, "await kalit so'zini qayerda ishlatish mumkin?", ["Faqat for ichida", "async funksiya (yoki ES module) ichida", "Faqat if ichida", "Faqat class constructor da"], 1, "await asosan async funksiya ichida ishlaydi."),
    _q("js", 24, "Kodni ma'lum millisekunddan keyin bir marta ishga tushiradigan funksiya qaysi?", ["setInterval()", "sleep()", "setTimeout()", "delayCall()"], 2, "setTimeout(fn, 1000) 1 soniyadan keyin bir marta ishlaydi."),
    _q("js", 25, "Kodni har 2 soniyada qayta-qayta ishga tushiradigan funksiya qaysi?", ["setTimeout()", "setInterval()", "repeatFn()", "loopTimer()"], 1, "setInterval(fn, 2000) har 2 soniyada ishlaydi."),
    _q("js", 26, "parseInt('42px') natijasi nima?", ["NaN", "42", "'42'", "0"], 1, "parseInt boshidagi butun sonni oladi: 42."),
    _q("js", 27, "Array.isArray([1, 2]) natijasi qaysi?", ["true", "false", "'array'", "'object'"], 0, "Massivni aniq tekshirish uchun Array.isArray() ishlatiladi."),
    _q("js", 28, "NaN nimani anglatadi?", ["Null and None", "Not a Number", "New Array Name", "No Action Needed"], 1, "NaN — son bo'lmagan noto'g'ri raqamli natija."),
    _q("js", 29, "console.log('5' + 2) natijasi nima?", ["7", "'52'", "NaN", "Xato"], 1, "+ operatori satr bilan ishlaganda birlashtiradi: '52'."),
    _q("js", 30, "console.log('5' - 2) natijasi nima?", ["'52'", "3", "NaN", "Xato"], 1, "- operatori satrni songa aylantirib ayiradi: 3."),
    _q("js", 31, "Destructuring misoli qaysi qatorda to'g'ri?", ["const { a, b } = obj;", "const (a, b) = obj;", "let <a, b> = obj;", "obj => a, b;"], 0, "const { a, b } = obj obyekt maydonlarini ajratib oladi."),
    _q("js", 32, "Spread operatori qaysi belgi bilan yoziladi?", ["**", "...", "->", "::"], 1, "...arr yoki {...obj} — spread operatori."),
    _q("js", 33, "Matnni kichik harflarga o'tkazuvchi metod qaysi?", ["lower()", "toLowerCase()", "small()", "downCase()"], 1, "str.toLowerCase() barcha harflarni kichik qiladi."),
    _q("js", 34, "Xatolarni ushlash bloki qaysi?", ["try / except", "try / catch", "safe / fail", "check / rescue"], 1, "JS da try { } catch (err) { } ishlatiladi."),
    _q("js", 35, "Ternary operator qaysi qatorda to'g'ri?", ["cond ? a : b", "cond : a ? b", "if cond then a else b", "cond -> a | b"], 0, "shart ? rost_qiymat : yolg'on_qiymat."),
    _q("js", 36, "localStorage da ma'lumot saqlash metodi qaysi?", ["localStorage.put()", "localStorage.save()", "localStorage.setItem()", "localStorage.add()"], 2, "localStorage.setItem('key', 'value')."),
    _q("js", 37, "Nullish coalescing operatori qaysi?", ["||", "??", "?:", "&&"], 1, "a ?? b faqat a null yoki undefined bo'lganda b ni qaytaradi."),
    _q("js", 38, "Optional chaining qaysi belgi bilan yoziladi?", ["!.", "?.", "::", "=>"], 1, "user?.profile?.name xato bermasdan xavfsiz o'qiydi."),
    _q("js", 39, "Massivda element bor-yo'qligini tekshiruvchi metod qaysi?", ["has()", "in()", "includes()", "exists()"], 2, "arr.includes(x) true yoki false qaytaradi."),
    _q("js", 40, "Math.floor(4.9) natijasi nima?", ["5", "4", "4.5", "4.9"], 1, "Math.floor pastga qarab yaxlitlaydi: 4."),
]

# ---------------------------------------------------------------------------
# 🌐 HTML / CSS — 40 ta savol
# ---------------------------------------------------------------------------
_HTML_CSS_QUESTIONS: list[QuizQuestion] = [
    _q("html_css", 1, "HTML qisqartmasi nimani anglatadi?", ["HyperText Markup Language", "High Tech Modern Language", "Home Tool Markup List", "Hyper Transfer Meta Link"], 0, "HTML — gipermatnni belgilash tili."),
    _q("html_css", 2, "Eng katta sarlavha tegi qaysi?", ["<h6>", "<head>", "<h1>", "<title>"], 2, "<h1> asosiy va eng katta sarlavha tegi."),
    _q("html_css", 3, "Havola (link) yaratish tegi qaysi?", ["<link>", "<href>", "<a>", "<url>"], 2, "<a href='...'> bosiladigan havola yaratadi."),
    _q("html_css", 4, "Rasm joylash uchun qaysi teg ishlatiladi?", ["<image>", "<img>", "<pic>", "<src>"], 1, "<img src='...' alt='...'> rasm chiqaradi."),
    _q("html_css", 5, "<img> tegida rasm yuklanmasa chiqadigan matn qaysi atributda yoziladi?", ["title", "alt", "name", "label"], 1, "alt atributi SEO va accessibility uchun muhim."),
    _q("html_css", 6, "Tartibsiz (nuqtali) ro'yxat tegi qaysi?", ["<ol>", "<ul>", "<li>", "<list>"], 1, "<ul> — unordered list (nuqtali ro'yxat)."),
    _q("html_css", 7, "Raqamlangan (tartibli) ro'yxat tegi qaysi?", ["<ul>", "<nl>", "<ol>", "<dl>"], 2, "<ol> — ordered list (1, 2, 3...)."),
    _q("html_css", 8, "Jadval qatorini yaratuvchi teg qaysi?", ["<td>", "<tr>", "<th>", "<row>"], 1, "<tr> — table row (jadval qatori)."),
    _q("html_css", 9, "CSS da matn rangini qaysi xossa o'zgartiradi?", ["font-color", "text-color", "color", "fgcolor"], 2, "color matn rangini belgilaydi."),
    _q("html_css", 10, "CSS da fon rangini belgilovchi xossa qaysi?", ["bgcolor", "background-color", "fill", "color-bg"], 1, "background-color fon rangini o'rnatadi."),
    _q("html_css", 11, "CSS da ID selektori qaysi belgi bilan yoziladi?", [".", "#", "*", "@"], 1, "#header ID bo'yicha element tanlaydi."),
    _q("html_css", 12, "CSS da class selektori qaysi belgi bilan yoziladi?", ["#", ".", ":", "$"], 1, ".card class bo'yicha element tanlaydi."),
    _q("html_css", 13, "Elementning ichki bo'shlig'ini qaysi xossa belgilaydi?", ["margin", "padding", "spacing", "gap"], 1, "padding — kontent va border orasidagi ichki bo'shliq."),
    _q("html_css", 14, "Elementning tashqi bo'shlig'ini qaysi xossa belgilaydi?", ["padding", "margin", "border", "outline"], 1, "margin — element atrofidagi tashqi masofa."),
    _q("html_css", 15, "Burchaklarni yumaloqlash xossasi qaysi?", ["corner-radius", "border-round", "border-radius", "radius"], 2, "border-radius: 12px burchaklarni yumaloqlaydi."),
    _q("html_css", 16, "Flexbox rejimini yoqish uchun nima yoziladi?", ["position: flex;", "display: flex;", "layout: flex;", "flex: on;"], 1, "display: flex; konteynerni flexbox qiladi."),
    _q("html_css", 17, "Flexbox da asosiy o'q bo'yicha markazlash xossasi qaysi?", ["align-items: center;", "justify-content: center;", "text-align: center;", "float: center;"], 1, "justify-content asosiy (odatda gorizontal) o'qda tekislaydi."),
    _q("html_css", 18, "Elementni sahifadan butunlay yashirib (joy egallamay) qo'yish qaysi?", ["opacity: 0;", "visibility: hidden;", "display: none;", "color: transparent;"], 2, "display: none elementni joyi bilan yashiradi."),
    _q("html_css", 19, "Sichqoncha ustiga kelganda ishlaydigan pseudo-class qaysi?", [":active", ":hover", ":focus", ":visited"], 1, ":hover kursor element ustiga kelganda ishlaydi."),
    _q("html_css", 20, "Tashqi CSS faylni HTML ga ulash tegi qaysi?", ["<style src='...'>", "<link rel='stylesheet' href='...'>", "<css href='...'>", "<script href='...'>"], 1, "<link rel='stylesheet' href='style.css'> head ichiga yoziladi."),
    _q("html_css", 21, "Yangi qatorga o'tkazish tegi qaysi?", ["<lb>", "<newline>", "<br>", "<nl>"], 2, "<br> bitta qator tushiradi."),
    _q("html_css", 22, "Parol kiritish maydoni qaysi atribut bilan yaratiladi?", ["type='secret'", "type='password'", "type='hidden'", "type='lock'"], 1, "<input type='password'> belgilarni yashiradi."),
    _q("html_css", 23, "Havolani yangi tabda ochish uchun qaysi atribut qo'yiladi?", ["open='new'", "target='_blank'", "window='new'", "rel='tab'"], 1, "target='_blank' yangi oyna/tabda ochadi."),
    _q("html_css", 24, "Shrift qalinligini o'zgartirish xossasi qaysi?", ["font-style", "font-weight", "text-bold", "font-size"], 1, "font-weight: bold yoki 700 matnni qalin qiladi."),
    _q("html_css", 25, "Qaysi HTML5 tegi semantik pastki qismni bildiradi?", ["<bottom>", "<end>", "<footer>", "<section>"], 2, "<footer> sahifa yoki bo'limning pastki qismi."),
    _q("html_css", 26, "Mobil ekranlarga moslashuvchan dizayn uchun CSS da nima ishlatiladi?", ["@media so'rovlar", "@mobile teg", "@responsive", "@screen-size"], 0, "@media (max-width: 768px) { ... } ekran o'lchamini tekshiradi."),
    _q("html_css", 27, "Elementni ekranning burchagiga scroll bo'lsa ham qotirib qo'yish qaysi?", ["position: static;", "position: relative;", "position: fixed;", "position: inline;"], 2, "position: fixed oynaga nisbatan qotirib qo'yadi."),
    _q("html_css", 28, "CSS Grid rejimini yoqish uchun nima yoziladi?", ["display: table;", "display: grid;", "layout: grid;", "grid: true;"], 1, "display: grid 2D (qator va ustun) layout beradi."),
    _q("html_css", 29, "Elementlarning ustma-ust chiqish tartibini qaysi xossa boshqaradi?", ["layer", "order-z", "z-index", "depth"], 2, "Katta z-index li element teparoqda ko'rinadi."),
    _q("html_css", 30, "HTML5 hujjati qaysi qator bilan boshlanadi?", ["<html>", "<!DOCTYPE html>", "<meta html5>", "<start>"], 1, "<!DOCTYPE html> brauzerga HTML5 standartini bildiradi."),
    _q("html_css", 31, "Matn ostidagi chiziqni olib tashlash (masalan <a> da) qaysi?", ["underline: none;", "text-decoration: none;", "border-bottom: 0;", "font-line: none;"], 1, "text-decoration: none havola ostidagi chiziqni olib tashlaydi."),
    _q("html_css", 32, "1rem odatda nechchi pikselga teng?", ["10px", "12px", "16px", "20px"], 2, "Standart brauzerlarda root font-size = 16px."),
    _q("html_css", 33, "Padding va border width ichiga qo'shilib hisoblanishi uchun nima yoziladi?", ["box-sizing: border-box;", "box-mode: inner;", "width: include;", "sizing: fixed;"], 0, "border-box o'lcham hisoblashni osonlashtiradi."),
    _q("html_css", 34, "Ko'p qatorli matn kiritish tegi qaysi?", ["<input type='multi'>", "<textarea>", "<textbox>", "<memo>"], 1, "<textarea> ko'p qatorli matn maydoni yaratadi."),
    _q("html_css", 35, "Ochilib-yopiluvchi ro'yxat (dropdown) qaysi teg bilan yaratiladi?", ["<dropdown>", "<select>", "<list>", "<menu>"], 1, "<select> ichida <option> lar bilan ishlaydi."),
    _q("html_css", 36, "CSS o'zgaruvchisi qanday e'lon qilinadi?", ["$color: red;", "@color: red;", "--color: red;", "var color = red;"], 2, "--color: red; va var(--color) bilan ishlatiladi."),
    _q("html_css", 37, "Elementga soya berish xossasi qaysi?", ["shadow", "box-shadow", "drop-shade", "border-shadow"], 1, "box-shadow: 0 4px 12px rgba(0,0,0,0.2);"),
    _q("html_css", 38, "Silliq o'zgarish (animatsiya) uchun qaysi xossa ishlatiladi?", ["smooth", "transition", "animate-delay", "ease"], 1, "transition: all 0.3s ease;"),
    _q("html_css", 39, "HTML da izoh qanday yoziladi?", ["// izoh", "# izoh", "<!-- izoh -->", "/* izoh */"], 2, "HTML izohlari <!-- ... --> ichiga yoziladi."),
    _q("html_css", 40, "Sichqonchani qo'l (bosiladigan) ko'rinishga o'tkazish qaysi?", ["cursor: hand;", "cursor: pointer;", "mouse: click;", "pointer: on;"], 1, "cursor: pointer havola/tugma ko'rsatkichini beradi."),
]

# ---------------------------------------------------------------------------
# ⚡ C++ — 40 ta savol
# ---------------------------------------------------------------------------
_CPP_QUESTIONS: list[QuizQuestion] = [
    _q("cpp", 1, "C++ da konsolga chiqarish uchun qaysi obyekt ishlatiladi?", ["console.log", "std::cout", "print", "System.out"], 1, "std::cout << ... ekranga chiqaradi."),
    _q("cpp", 2, "std::cout va std::cin uchun qaysi sarlavha fayli ulanadi?", ["<stdio.h>", "<iostream>", "<string>", "<math.h>"], 1, "#include <iostream> kiritish-chiqarish uchun kerak."),
    _q("cpp", 3, "Har bir C++ dasturi qaysi funksiyadan boshlanadi?", ["start()", "run()", "main()", "init()"], 2, "Dastur bajarilishi int main() funksiyasidan boshlanadi."),
    _q("cpp", 4, "Foydalanuvchidan klaviaturadan o'qish qaysi operator bilan yoziladi?", ["cin << x;", "cin >> x;", "cout >> x;", "input(x);"], 1, "cin >> x qiymatni x ga o'qiydi."),
    _q("cpp", 5, "C++ da bitta qatorli buyruq oxirida nima qo'yiladi?", [":", ".", ";", ","], 2, "Har bir statement ; (nuqtali vergul) bilan tugaydi."),
    _q("cpp", 6, "Butun son saqlovchi asosiy tur qaysi?", ["str", "int", "bool", "float"], 1, "int — butun son (integer) turi."),
    _q("cpp", 7, "Mantiqiy (true/false) qiymat turi qaysi?", ["boolean", "bool", "bit", "flag"], 1, "C++ da bool turi true yoki false saqlaydi."),
    _q("cpp", 8, "Dinamik o'lchamli massiv uchun STL konteyneri qaysi?", ["std::list_arr", "std::vector", "std::dyn", "std::slice"], 1, "std::vector<T> o'lchami o'zgaruvchi massiv."),
    _q("cpp", 9, "vector oxiriga element qo'shish metodi qaysi?", ["append()", "add()", "push_back()", "insert_end()"], 2, "v.push_back(x) oxiriga element qo'shadi."),
    _q("cpp", 10, "O'zgaruvchining xotira manzilini olish operatori qaysi?", ["*", "&", "@", "#"], 1, "&x — x o'zgaruvchisining manzilini beradi."),
    _q("cpp", 11, "Ko'rsatkich (pointer) qaysi belgi bilan e'lon qilinadi?", ["int &p;", "int *p;", "int ^p;", "ptr p;"], 1, "int *p; int turiga ko'rsatkich (pointer) yaratadi."),
    _q("cpp", 12, "Zamonaviy C++ da bo'sh ko'rsatkich qaysi kalit so'z bilan yoziladi?", ["None", "nil", "nullptr", "void_ptr"], 2, "C++11 dan boshlab nullptr tavsiya etiladi."),
    _q("cpp", 13, "Qiymatni o'zgartirmaslik uchun qaysi kalit so'z ishlatiladi?", ["let", "const", "final", "fixed"], 1, "const int X = 10; qiymatni o'zgarmas qiladi."),
    _q("cpp", 14, "Ko'p qatorli izoh qanday yoziladi?", ["# ... #", "/* ... */", "<!-- ... -->", "''' ... '''"], 1, "C++ da /* ... */ ko'p qatorli izoh."),
    _q("cpp", 15, "Hech qanday qiymat qaytarmaydigan funksiya turi qaysi?", ["null", "none", "void", "empty"], 2, "void funksiya qiymat qaytarmaydi."),
    _q("cpp", 16, "auto x = 3.14; da x qaysi turda bo'ladi?", ["int", "double", "float", "string"], 1, "3.14 literal odatiy holatda double bo'ladi."),
    _q("cpp", 17, "Qaysi operator «va» mantiqiy amalini bajaradi?", ["and_op", "&&", "&", "AND"], 1, "&& — mantiqiy AND (ikkalasi ham rost bo'lsa)."),
    _q("cpp", 18, "7 / 2 (ikkalasi int bo'lganda) natijasi nima?", ["3.5", "3", "4", "1"], 1, "Ikkita int bo'linsa kasr qismi tashlab yuboriladi: 3."),
    _q("cpp", 19, "i++ amali nimani bajaradi?", ["i ni 2 ga oshiradi", "i ni 1 ga oshiradi", "i ni 0 qiladi", "i ni manfiy qiladi"], 1, "i++ qiymatni 1 ga oshiradi."),
    _q("cpp", 20, "Klass ichida tashqaridan ham ko'rinadigan bo'lim qaysi?", ["open:", "public:", "global:", "visible:"], 1, "public: a'zolariga hamma joydan murojaat qilish mumkin."),
    _q("cpp", 21, "Klass ichida standart (default) ko'rinish darajasi qaysi?", ["public", "private", "protected", "friend"], 1, "class da default private, struct da esa public."),
    _q("cpp", 22, "struct da standart (default) ko'rinish darajasi qaysi?", ["private", "protected", "public", "static"], 2, "struct a'zolari odatiy holatda public bo'ladi."),
    _q("cpp", 23, "Obyekt yo'q qilinganda avtomatik ishlaydigan funksiya qaysi?", ["constructor", "destructor (~Class)", "delete_fn", "cleanup()"], 1, "~ClassName() destruktor resurslarni tozalaydi."),
    _q("cpp", 24, "std::string uzunligini qaysi metod beradi?", ["len()", "count()", "length() / size()", "chars()"], 2, "s.length() va s.size() bir xil qiymat qaytaradi."),
    _q("cpp", 25, "Qaysi konteyner kalit-qiymat juftliklarini tartiblangan holda saqlaydi?", ["std::vector", "std::set", "std::map", "std::stack"], 2, "std::map<K, V> kalit bo'yicha tartiblangan."),
    _q("cpp", 26, "LIFO (oxirgi kirgan — birinchi chiqadi) qaysi konteyner?", ["std::queue", "std::stack", "std::vector", "std::deque"], 1, "std::stack LIFO tamoyilida ishlaydi."),
    _q("cpp", 27, "FIFO (birinchi kirgan — birinchi chiqadi) qaysi konteyner?", ["std::stack", "std::queue", "std::map", "std::set"], 1, "std::queue navbat (FIFO) tamoyilida ishlaydi."),
    _q("cpp", 28, "Yangi qatorga o'tib bufferni tozalovchi manipulator qaysi?", ["std::tab", "std::endl", "std::br", "std::flush_line"], 1, "std::endl '\\n' chiqarib bufferni flush qiladi."),
    _q("cpp", 29, "Katta-kichik tekshirmasdan bitta qiymat bo'yicha tarmoqlanish qaysi?", ["switch / case", "match / when", "select / opt", "route / case"], 0, "switch (x) { case 1: ... break; }."),
    _q("cpp", 30, "O'zgaruvchini xotirada ko'chirishsiz funksiyaga uzatish (reference) qanday yoziladi?", ["void f(int *x)", "void f(int &x)", "void f(int ^x)", "void f(ref x)"], 1, "int &x — reference (havola) parametri."),
    _q("cpp", 31, "Matematik sqrt(), pow() funksiyalari qaysi sarlavhada?", ["<math>", "<cmath>", "<calc>", "<nums>"], 1, "#include <cmath>."),
    _q("cpp", 32, "std::sort() funksiyasi qaysi sarlavha faylida?", ["<vector>", "<sort>", "<algorithm>", "<utility>"], 2, "#include <algorithm>."),
    _q("cpp", 33, "Xatolikni chiqarish kalit so'zi qaysi?", ["raise", "throw", "error", "panic"], 1, "throw std::runtime_error('xato');"),
    _q("cpp", 34, "Dinamik xotira ajratuvchi (raw) operator qaysi?", ["malloc_cpp", "alloc", "new", "create"], 2, "new xotira ajratadi, delete uni bo'shatadi."),
    _q("cpp", 35, "new bilan ajratilgan xotirani bo'shatish operatori qaysi?", ["free", "remove", "delete", "clear"], 2, "delete ptr; (massiv uchun delete[] arr;)."),
    _q("cpp", 36, "Range-based for tsikli qaysi qatorda to'g'ri?", ["for (auto x in v)", "for (auto x : v)", "foreach (x of v)", "for x <- v"], 1, "for (const auto& x : v) barcha elementlarni aylanadi."),
    _q("cpp", 37, "Zamonaviy C++ da avtomatik xotira boshqaruvchi smart pointer qaysi?", ["std::auto_mem", "std::unique_ptr", "std::safe_ref", "std::gc_ptr"], 1, "std::unique_ptr va std::shared_ptr xotirani o'zi bo'shatadi."),
    _q("cpp", 38, "Qaysi sikl kamida 1 marta albatta bajariladi?", ["for", "while", "do ... while", "range-for"], 2, "do { ... } while (cond); shartni oxirida tekshiradi."),
    _q("cpp", 39, "sizeof(char) C++ da har doim nechchi bayt?", ["1", "2", "4", "8"], 0, "C++ standartiga ko'ra sizeof(char) == 1."),
    _q("cpp", 40, "Header fayl ikki marta ulanmasligi uchun nima yoziladi?", ["#pragma once", "#only_one", "#include_safe", "#lock_header"], 0, "#pragma once (yoki include guard #ifndef)."),
]

# ---------------------------------------------------------------------------
# ☕ JAVA — 40 ta savol
# ---------------------------------------------------------------------------
_JAVA_QUESTIONS: list[QuizQuestion] = [
    _q("java", 1, "Java'da konsolga yangi qatordan chiqarish buyrug'i qaysi?", ["print()", "console.log()", "System.out.println()", "echo()"], 2, "System.out.println() chiqarib yangi qatorga o'tadi."),
    _q("java", 2, "Java dasturining kirish nuqtasi (main) qaysi?", ["void start()", "public static void main(String[] args)", "def main()", "static run()"], 1, "JVM public static void main(String[] args) dan boshlaydi."),
    _q("java", 3, "Java kodi qaysi virtual mashinada ishlaydi?", ["V8", "CLR", "JVM", "PVM"], 2, "JVM — Java Virtual Machine."),
    _q("java", 4, "Java fayl kengaytmasi qaysi?", [".jav", ".java", ".jvm", ".j"], 1, "Manba kodi .java faylda saqlanadi."),
    _q("java", 5, "Kompilyatsiya qilingan Java fayl kengaytmasi qaysi?", [".exe", ".obj", ".class", ".bin"], 2, "javac bytecode'ni .class fayliga chiqaradi."),
    _q("java", 6, "Ikki String qiymatini mazmunan solishtirish uchun nima ishlatiladi?", ["==", ".equals()", ".same()", ".match()"], 1, "== manzilni solishtiradi, .equals() esa matn qiymatini."),
    _q("java", 7, "O'zgarmas (constant) o'zgaruvchi qaysi kalit so'z bilan e'lon qilinadi?", ["const", "final", "fixed", "readonly"], 1, "final int MAX = 100; qiymatni o'zgartirishga yo'l qo'ymaydi."),
    _q("java", 8, "Meros olish (inheritance) uchun qaysi kalit so'z ishlatiladi?", ["inherits", "extends", "uses", "derives"], 1, "class Dog extends Animal."),
    _q("java", 9, "Interfeysni amalga oshirish uchun qaysi kalit so'z ishlatiladi?", ["extends", "implements", "overrides", "uses"], 1, "class Car implements Drivable."),
    _q("java", 10, "Java'da klass bir nechta klassdan (multiple class inheritance) meros ola oladimi?", ["Ha", "Yo'q (lekin bir nechta interfeys implements qila oladi)", "Faqat private bo'lsa", "Faqat main ichida"], 1, "Java'da klass faqat 1 ta superclass dan meros oladi."),
    _q("java", 11, "Dinamik ro'yxat klassi qaysi?", ["FixedList", "ArrayList", "VecArray", "DynArr"], 1, "ArrayList<T> o'lchami o'zgaruvchi ro'yxat."),
    _q("java", 12, "ArrayList ga element qo'shish metodi qaysi?", ["push()", "append()", "add()", "insert_back()"], 2, "list.add(x) oxiriga qo'shadi."),
    _q("java", 13, "ArrayList elementlari sonini qaysi metod qaytaradi?", ["length", "len()", "size()", "count()"], 2, "list.size() elementlar sonini beradi."),
    _q("java", 14, "Kalit-qiymat saqlaydigan klass qaysi?", ["HashList", "HashMap", "KeyArray", "DictMap"], 1, "HashMap<K, V> tezkor kalit-qiymat xaritasi."),
    _q("java", 15, "Yangi obyekt yaratish operatori qaysi?", ["create", "alloc", "new", "make"], 2, "new Car() xotirada yangi obyekt yaratadi."),
    _q("java", 16, "Foydalanuvchidan konsoldan ma'lumot o'qish uchun odatda qaysi klass ishlatiladi?", ["ReaderBox", "Scanner", "InputStreamText", "Prompt"], 1, "Scanner sc = new Scanner(System.in);"),
    _q("java", 17, "Qaysi tur kasr (o'nlik) son saqlaydi?", ["int", "boolean", "double", "char"], 2, "double (64-bit) va float (32-bit) kasr son saqlaydi."),
    _q("java", 18, "Java'da mantiqiy tur qanday yoziladi?", ["bool", "boolean", "Boolean_only", "bit"], 1, "boolean true yoki false qiymat oladi."),
    _q("java", 19, "Bitta belgi (masalan 'A') saqlovchi tur qaysi?", ["string", "char", "letter", "byte_str"], 1, "char bir tirnoq bilan yoziladi: 'A'."),
    _q("java", 20, "String ni butun songa aylantiruvchi metod qaysi?", ["int('5')", "Integer.parseInt('5')", "String.toInt('5')", "Num('5')"], 1, "Integer.parseInt(s) int qaytaradi."),
    _q("java", 21, "Metodni qayta yozishni (override) tekshiruvchi annotatsiya qaysi?", ["@Replace", "@Override", "@NewMethod", "@Overload"], 1, "@Override xatolikni kompilyatsiya vaqtida ushlaydi."),
    _q("java", 22, "Ota klass konstruktorini chaqirish kalit so'zi qaysi?", ["parent", "base", "super", "this"], 2, "super(...) ota klass konstruktorini chaqiradi."),
    _q("java", 23, "Joriy obyektga murojaat qilish kalit so'zi qaysi?", ["self", "me", "this", "current"], 2, "this.name = name;"),
    _q("java", 24, "Xatolarni ushlash bloki qaysi?", ["try / except", "try / catch", "check / fail", "do / rescue"], 1, "try { ... } catch (Exception e) { ... }."),
    _q("java", 25, "Har doim bajariladigan (xato bo'lsa ham) blok qaysi?", ["always", "end", "finally", "last"], 2, "finally bloki resurslarni yopish uchun ishlatiladi."),
    _q("java", 26, "Java'da String o'zgaruvchanmi (mutable)?", ["Ha", "Yo'q (immutable)", "Faqat kichik bo'lsa", "Faqat public bo'lsa"], 1, "String immutable; ko'p qo'shish uchun StringBuilder ishlatiladi."),
    _q("java", 27, "O'zgaruvchan (tez) matn yig'uvchi klass qaysi?", ["MutableStr", "StringBuilder", "TextArr", "CharList"], 1, "StringBuilder ko'p append qilishda juda tez."),
    _q("java", 28, "Obyekt yaratmasdan chaqiriladigan metod qaysi kalit so'z bilan belgilanadi?", ["global", "static", "shared", "direct"], 1, "static metod klass nomidan chaqiriladi."),
    _q("java", 29, "Bo'sh obyekt havolasi qiymati qaysi?", ["None", "undefined", "null", "void"], 2, "null hech qanday obyektga ishora qilmaydi."),
    _q("java", 30, "null obyektga metod chaqirilsa qaysi xato chiqadi?", ["ValueError", "NullPointerException", "EmptyError", "ZeroRefError"], 1, "Eng mashhur Java xatolaridan biri — NullPointerException."),
    _q("java", 31, "Java'da avtomatik xotira tozalovchi nima deb ataladi?", ["MemoryFree", "Garbage Collector", "RAM Cleaner", "AutoDelete"], 1, "GC foydalanilmayotgan obyektlarni avtomatik tozalaydi."),
    _q("java", 32, "Qaysi modifikator faqat shu klass ichida ko'rinishni beradi?", ["public", "protected", "private", "package"], 2, "private maydonlarga tashqaridan to'g'ridan-to'g'ri kirib bo'lmaydi."),
    _q("java", 33, "String uzunligini qaysi metod beradi?", ["s.size()", "s.length", "s.length()", "len(s)"], 2, "Massivda .length, String da esa .length() metodi."),
    _q("java", 34, "Enhanced for-each tsikli qaysi qatorda to'g'ri?", ["for (String s in list)", "for (String s : list)", "foreach (s of list)", "for s from list"], 1, "for (String s : list) barcha elementlarni aylanadi."),
    _q("java", 35, "Java'da abstrakt klassdan to'g'ridan-to'g'ri new bilan obyekt yaratish mumkinmi?", ["Ha", "Yo'q", "Faqat static bo'lsa", "Faqat 1 marta"], 1, "abstract class faqat meros olish uchun mo'ljallangan."),
    _q("java", 36, "Java 10 dan boshlab lokal o'zgaruvchi turini avtomatik aniqlovchi kalit so'z qaysi?", ["auto", "let", "var", "any"], 2, "var name = 'Ali'; kompilyator turni o'zi aniqlaydi."),
    _q("java", 37, "Noyob elementlar to'plami klassi qaysi?", ["HashSet", "ArrayList", "Stack", "Queue"], 0, "HashSet dublikat elementlarni saqlamaydi."),
    _q("java", 38, "Java paketlari (package) qayerda e'lon qilinadi?", ["Fayl oxirida", "Faylning eng boshida", "main ichida", "class ichida"], 1, "package com.example; faylning birinchi qatorida yoziladi."),
    _q("java", 39, "10 % 4 natijasi Java'da nima?", ["2", "2.5", "4", "0"], 0, "10 ni 4 ga bo'lgandagi qoldiq = 2."),
    _q("java", 40, "Metod nomi bir xil, lekin parametrlari har xil bo'lishi nima deyiladi?", ["Overriding", "Overloading", "Inheritance", "Casting"], 1, "Method Overloading — bir nomli, turli parametrli metodlar."),
]

# ---------------------------------------------------------------------------
# 🗃 SQL — 40 ta savol
# ---------------------------------------------------------------------------
_SQL_QUESTIONS: list[QuizQuestion] = [
    _q("sql", 1, "SQL qisqartmasi nimani anglatadi?", ["Structured Query Language", "Simple Quick List", "Server Queue Logic", "System Query Layer"], 0, "SQL — tuzilmali so'rovlar tili."),
    _q("sql", 2, "Jadvaldan ma'lumot o'qish buyrug'i qaysi?", ["GET", "SELECT", "READ", "FETCH_ALL"], 1, "SELECT ustunlar FROM jadval."),
    _q("sql", 3, "Shart bo'yicha qatorlarni filtrlash kalit so'zi qaysi?", ["FILTER", "WHEN", "WHERE", "IF"], 2, "WHERE age >= 18 shartga mos qatorlarni tanlaydi."),
    _q("sql", 4, "Jadvalga yangi qator qo'shish buyrug'i qaysi?", ["ADD ROW", "INSERT INTO", "PUT INTO", "CREATE ROW"], 1, "INSERT INTO users (...) VALUES (...)."),
    _q("sql", 5, "Mavjud ma'lumotni o'zgartirish buyrug'i qaysi?", ["CHANGE", "MODIFY", "UPDATE", "EDIT"], 2, "UPDATE users SET name='Ali' WHERE id=1."),
    _q("sql", 6, "Jadvaldan qatorlarni o'chirish buyrug'i qaysi?", ["REMOVE FROM", "DELETE FROM", "DROP ROW", "ERASE"], 1, "DELETE FROM users WHERE id=1."),
    _q("sql", 7, "Yangi jadval yaratish buyrug'i qaysi?", ["NEW TABLE", "MAKE TABLE", "CREATE TABLE", "BUILD TABLE"], 2, "CREATE TABLE users (...)."),
    _q("sql", 8, "Jadvalni butunlay o'chirib tashlash buyrug'i qaysi?", ["DELETE TABLE", "DROP TABLE", "CLEAR TABLE", "REMOVE TABLE"], 1, "DROP TABLE jadvalni strukturasi va ma'lumoti bilan o'chiradi."),
    _q("sql", 9, "Natijani tartiblash uchun qaysi operator ishlatiladi?", ["SORT BY", "GROUP BY", "ORDER BY", "ARRANGE BY"], 2, "ORDER BY created_at DESC."),
    _q("sql", 10, "ORDER BY da kamayish tartibi qaysi kalit so'z bilan beriladi?", ["ASC", "DOWN", "DESC", "REV"], 2, "DESC — descending (kattadan kichikka)."),
    _q("sql", 11, "Qatorlar sonini hisoblovchi funksiya qaysi?", ["SUM()", "LEN()", "COUNT()", "TOTAL()"], 2, "SELECT COUNT(*) FROM users."),
    _q("sql", 12, "Faqat takrorlanmaydigan (noyob) qiymatlarni olish uchun nima yoziladi?", ["UNIQUE", "DISTINCT", "ONLY", "SINGLE"], 1, "SELECT DISTINCT country FROM users."),
    _q("sql", 13, "Eng ko'pi bilan 10 ta qator qaytarish uchun (MySQL/PostgreSQL/SQLite) qaysi so'z ishlatiladi?", ["MAX 10", "FIRST 10", "LIMIT 10", "TAKE 10"], 2, "LIMIT 10 natijalar sonini cheklaydi."),
    _q("sql", 14, "Har bir qatorni noyob identifikatsiya qiluvchi kalit nima deyiladi?", ["FOREIGN KEY", "PRIMARY KEY", "INDEX KEY", "SUB KEY"], 1, "PRIMARY KEY noyob va NOT NULL bo'ladi."),
    _q("sql", 15, "Boshqa jadvalning PRIMARY KEY siga bog'lanuvchi ustun qaysi?", ["MAIN KEY", "FOREIGN KEY", "LINK KEY", "JOIN KEY"], 1, "FOREIGN KEY jadvallar o'rtasidagi bog'liqlikni ta'minlaydi."),
    _q("sql", 16, "Ikkala jadvalda ham mos kelgan qatorlarni qaytaruvchi JOIN qaysi?", ["LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "CROSS JOIN"], 2, "INNER JOIN faqat mos juftliklarni qaytaradi."),
    _q("sql", 17, "Chap jadvalning barcha qatorlarini (mos kelmasa NULL bilan) qaytaruvchi JOIN qaysi?", ["INNER JOIN", "LEFT JOIN", "ONLY JOIN", "SELF JOIN"], 1, "LEFT JOIN chap jadvaldagi barcha yozuvlarni saqlaydi."),
    _q("sql", 18, "Ma'lumotlarni guruhlash uchun qaysi operator ishlatiladi?", ["ORDER BY", "COLLECT BY", "GROUP BY", "SPLIT BY"], 2, "GROUP BY ko'pincha COUNT/SUM/AVG bilan ishlaydi."),
    _q("sql", 19, "GROUP BY natijasini filtrlash uchun qaysi operator ishlatiladi?", ["WHERE", "HAVING", "FILTER", "WHEN"], 1, "HAVING guruhlangan agregat natijani filtrlaydi."),
    _q("sql", 20, "NULL qiymatni tekshirish to'g'ri usuli qaysi?", ["= NULL", "== NULL", "IS NULL", "IN NULL"], 2, "SQL da = NULL ishlamaydi, IS NULL yoziladi."),
    _q("sql", 21, "O'rtacha qiymatni topuvchi funksiya qaysi?", ["MEAN()", "AVG()", "MED()", "MIDDLE()"], 1, "AVG(price) o'rtacha narxni qaytaradi."),
    _q("sql", 22, "Yig'indini hisoblovchi funksiya qaysi?", ["ADD()", "SUM()", "TOTAL()", "PLUS()"], 1, "SUM(amount) umumiy yig'indini beradi."),
    _q("sql", 23, "Eng katta qiymatni topuvchi funksiya qaysi?", ["TOP()", "BIG()", "MAX()", "HIGH()"], 2, "MAX(score) eng katta qiymatni qaytaradi."),
    _q("sql", 24, "Shablon (qisman matn) bo'yicha qidirish operatori qaysi?", ["MATCH", "LIKE", "SEARCH", "SIMILAR"], 1, "WHERE name LIKE 'A%' — A harfi bilan boshlanuvchilar."),
    _q("sql", 25, "LIKE da «istalgan miqdordagi belgi» qaysi belgi bilan yoziladi?", ["*", "%", "?", "#"], 1, "% — 0 yoki undan ko'p belgi, _ esa bitta belgi."),
    _q("sql", 26, "Oraqaliq (masalan 18 dan 30 gacha) tekshirish operatori qaysi?", ["RANGE", "IN", "BETWEEN", "MIDDLE"], 2, "WHERE age BETWEEN 18 AND 30."),
    _q("sql", 27, "Bir nechta qiymatdan biriga mosligini tekshirish operatori qaysi?", ["ANYOF", "IN", "HAS", "MATCHES"], 1, "WHERE city IN ('Toshkent', 'Samarqand')."),
    _q("sql", 28, "Ustun bo'sh qolmasligi uchun qaysi cheklov qo'yiladi?", ["NO EMPTY", "REQUIRED", "NOT NULL", "FILLED"], 2, "NOT NULL NULL qiymat kiritishni taqiqlaydi."),
    _q("sql", 29, "Jadvalga yangi ustun qo'shish buyrug'i qaysi?", ["UPDATE TABLE ADD", "ALTER TABLE ... ADD COLUMN", "INSERT COLUMN", "EDIT TABLE"], 1, "ALTER TABLE jadval strukturasini o'zgartiradi."),
    _q("sql", 30, "Barcha ustunlarni tanlash belgisi qaysi?", ["%", "*", "#", "ALL"], 1, "SELECT * FROM users barcha ustunlarni beradi."),
    _q("sql", 31, "Ustunga vaqtinchalik chiroyli nom (alias) berish kalit so'zi qaysi?", ["NAME", "AS", "CALL", "LABEL"], 1, "SELECT COUNT(*) AS jami FROM users."),
    _q("sql", 32, "UPDATE da WHERE yozilmasa nima bo'ladi?", ["Xato chiqadi", "Faqat 1-qator o'zgaradi", "Jadvaldagi BARCHA qatorlar o'zgaradi", "Hech narsa bo'lmaydi"], 2, "Ehtiyot bo'ling: WHERE siz UPDATE hammasini yangilaydi!"),
    _q("sql", 33, "DELETE da WHERE yozilmasa nima bo'ladi?", ["Faqat oxirgi qator o'chadi", "Xato chiqadi", "Jadvaldagi BARCHA qatorlar o'chadi", "Jadval yaratiladi"], 2, "WHERE siz DELETE jadvaldagi hamma yozuvni o'chiradi."),
    _q("sql", 34, "Qidiruvni tezlashtirish uchun ustunga nima qo'shiladi?", ["VIEW", "INDEX", "TRIGGER", "ALIAS"], 1, "CREATE INDEX tezroq qidirishga yordam beradi."),
    _q("sql", 35, "Ustunda takrorlanuvchi qiymatlarni taqiqlovchi cheklov qaysi?", ["ONCE", "UNIQUE", "SINGLE", "DISTINCT"], 1, "UNIQUE masalan email ustunida dublikatni bloklaydi."),
    _q("sql", 36, "Ikki SELECT natijasini dublikatlarsiz birlashtiruvchi operator qaysi?", ["JOIN", "UNION", "MERGE", "APPEND"], 1, "UNION birlashtirib dublikatlarni olib tashlaydi."),
    _q("sql", 37, "Tranzaksiyani tasdiqlab doimiy saqlash buyrug'i qaysi?", ["SAVE", "COMMIT", "DONE", "PUSH"], 1, "COMMIT tranzaksiyani bazaga muhrlaydi."),
    _q("sql", 38, "Tranzaksiyadagi o'zgarishlarni bekor qilish buyrug'i qaysi?", ["UNDO", "CANCEL", "ROLLBACK", "REVERT"], 2, "ROLLBACK tranzaksiyani oldingi holatiga qaytaradi."),
    _q("sql", 39, "Qatorlarni o'chirib jadvalni bo'shatadigan tez buyruq qaysi?", ["TRUNCATE TABLE", "EMPTY TABLE", "RESET ROW", "ZERO TABLE"], 0, "TRUNCATE TABLE jadval strukturasini qoldirib tozalaydi."),
    _q("sql", 40, "LIMIT 5 OFFSET 10 nimani anglatadi?", ["10 ta olib 5 tasini tashlaydi", "Dastlabki 10 tasini tashlab, keyingi 5 tasini oladi", "Faqat 10 va 5-qatorni oladi", "Xato sintaksis"], 1, "Pagination uchun: 10 ta o'tkazib 5 ta qaytaradi."),
]


QUIZ_BANK: dict[str, list[QuizQuestion]] = {
    "python": _PYTHON_QUESTIONS,
    "js": _JS_QUESTIONS,
    "html_css": _HTML_CSS_QUESTIONS,
    "cpp": _CPP_QUESTIONS,
    "java": _JAVA_QUESTIONS,
    "sql": _SQL_QUESTIONS,
}


def get_lang_quiz_label(lang: str) -> str:
    meta = LANGUAGES_QUIZ.get(lang, {})
    return f"{meta.get('icon', '')} {meta.get('name', lang)}".strip()


def _load_history() -> dict[str, dict[str, list[str]]]:
    if not QUIZ_HISTORY_PATH.exists():
        return {}
    try:
        raw = json.loads(QUIZ_HISTORY_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception as exc:
        logger.warning(f"Quiz tarixini o'qishda xatolik: {exc}")
        return {}


def _save_history(data: dict[str, dict[str, list[str]]]) -> None:
    QUIZ_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = QUIZ_HISTORY_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, QUIZ_HISTORY_PATH)


def get_remaining_count(user_id: int, lang: str) -> tuple[int, int]:
    """(qolgan_yangi_savollar, jami_savollar) qaytaradi."""
    bank = QUIZ_BANK.get(lang, [])
    total = len(bank)
    with _HISTORY_LOCK:
        history = _load_history()
        seen = set(history.get(str(user_id), {}).get(lang, []))
    valid_ids = {q.id for q in bank}
    remaining = max(0, total - len(seen & valid_ids))
    return remaining, total


def pick_random_quiz(
    user_id: int,
    lang: str,
    count: int = QUESTIONS_PER_QUIZ,
) -> tuple[list[dict[str, Any]], bool, int]:
    """Foydalanuvchi uchun takrorlanmaydigan random `count` ta savol tanlaydi.

    Qaytaradi:
        (questions_payload, cycle_reset, remaining_after)
    Har bir savoldagi 4 ta variant ham har safar yangicha aralashtiriladi.
    """
    bank = QUIZ_BANK.get(lang)
    if not bank:
        raise ValueError(f"Noma'lum dasturlash tili: {lang}")

    count = min(count, len(bank))
    all_ids = {q.id for q in bank}
    cycle_reset = False

    with _HISTORY_LOCK:
        history = _load_history()
        user_key = str(user_id)
        user_hist = dict(history.get(user_key) or {})
        seen_list = [qid for qid in (user_hist.get(lang) or []) if qid in all_ids]
        seen_set = set(seen_list)

        unseen = [q for q in bank if q.id not in seen_set]
        if len(unseen) >= count:
            selected = random.sample(unseen, count)
            new_seen = seen_list + [q.id for q in selected]
        else:
            # Qolgan barcha yangi savollarni olamiz, yetmaganini eng eski ko'rilganlardan to'ldiramiz
            cycle_reset = True
            selected = list(unseen)
            random.shuffle(selected)
            need = count - len(selected)
            if need > 0:
                recent_exclude = set(seen_list[-count:]) if len(seen_list) > need else set()
                pool = [q for q in bank if q.id not in {s.id for s in selected} and q.id not in recent_exclude]
                if len(pool) < need:
                    pool = [q for q in bank if q.id not in {s.id for s in selected}]
                selected.extend(random.sample(pool, need))
            random.shuffle(selected)
            new_seen = [q.id for q in selected]

        user_hist[lang] = new_seen
        history[user_key] = user_hist
        _save_history(history)
        remaining_after = max(0, len(bank) - len(set(new_seen)))

    payload: list[dict[str, Any]] = []
    for q in selected:
        # Variantlar tartibini har safar aralashtirish
        indexed = list(enumerate(q.options))
        random.shuffle(indexed)
        shuffled_opts = [opt for _, opt in indexed]
        new_correct = next(i for i, (orig_i, _) in enumerate(indexed) if orig_i == q.correct_index)
        payload.append(
            {
                "id": q.id,
                "question": q.question,
                "options": shuffled_opts,
                "correct": new_correct,
                "explanation": q.explanation,
            }
        )

    return payload, cycle_reset, remaining_after
