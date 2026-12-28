"""Oflayn (API kalitsiz) kod tushuntiruvchi xizmat.

Foydalanuvchi yuborgan kodni (bitta satr yoki ko'p satrli) o'zbek tilida
sodda va tushunarli tarzda satrma-satr izohlab beradi.

Qo'llab-quvvatlanadigan tillar:
- JavaScript (js)
- Python (python)
- C++ (cpp)
- Java (java)
- PHP (php)
- C# (csharp)
- HTML (html)
- CSS (css)
- SQL (sql)
- Bash / Git (bash)
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import re

from services.code_converter import _strip_code_fence


LANG_META: dict[str, dict[str, str]] = {
    "js": {"name": "JavaScript", "icon": "🟨"},
    "python": {"name": "Python", "icon": "🐍"},
    "cpp": {"name": "C++", "icon": "⚡"},
    "java": {"name": "Java", "icon": "☕"},
    "php": {"name": "PHP", "icon": "🐘"},
    "csharp": {"name": "C#", "icon": "🟣"},
    "html": {"name": "HTML", "icon": "🌐"},
    "css": {"name": "CSS", "icon": "🎨"},
    "sql": {"name": "SQL", "icon": "🗃"},
    "bash": {"name": "Bash / Git", "icon": "💻"},
    "generic": {"name": "Kod", "icon": "📝"},
}


@dataclass
class LineExplanation:
    line_no: int
    code: str
    explanation: str


@dataclass
class ExplanationResult:
    lang: str
    summary: str
    lines: list[LineExplanation] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def get_explainer_lang_label(lang: str) -> str:
    meta = LANG_META.get(lang, LANG_META["generic"])
    return f"{meta['icon']} {meta['name']}"


def detect_explainer_language(code: str, filename: str | None = None) -> str:
    """Fayl kengaytmasi yoki kod matniga qarab tilni aniqlaydi."""
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()
        ext_map = {
            ".js": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".jsx": "js", ".tsx": "js",
            ".py": "python", ".pyw": "python",
            ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".c": "cpp", ".h": "cpp", ".hpp": "cpp",
            ".java": "java",
            ".php": "php",
            ".cs": "csharp",
            ".html": "html", ".htm": "html",
            ".css": "css", ".scss": "css",
            ".sql": "sql",
            ".sh": "bash", ".bash": "bash",
        }
        if ext in ext_map:
            return ext_map[ext]

    text = (code or "").strip()
    if not text:
        return "generic"

    lower = text.lower()

    # HTML
    if re.search(r"<\s*!doctype\s+html|<\s*(html|head|body|div|span|h[1-6]|p|a|img|button|form|input|ul|ol|li|script|style|table|section|header|footer)\b[^>]*>", lower):
        return "html"

    # SQL
    if re.search(r"^\s*(select|insert\s+into|update\s+\w+\s+set|delete\s+from|create\s+table|drop\s+table|alter\s+table)\b", lower, re.MULTILINE):
        return "sql"

    # PHP
    if "<?php" in lower or re.search(r"\$[a-zA-Z_]\w*\s*(=|;)", text) or re.search(r"^\s*echo\s+['\"$]", text, re.MULTILINE):
        return "php"

    # C++
    if re.search(r"#include\s*<|\bstd::|\bcout\s*<<|\bcin\s*>>|\bint\s+main\s*\(", text):
        return "cpp"

    # Java
    if re.search(r"\bSystem\.out\.print|\bpublic\s+static\s+void\s+main|\bpublic\s+class\b", text):
        return "java"

    # C#
    if re.search(r"\bConsole\.Write(Line)?\b|\busing\s+System\b|\bnamespace\s+\w+", text):
        return "csharp"

    # JavaScript / TypeScript
    if re.search(
        r"\bconsole\.(log|error|warn|info|table|clear)\b|\b(const|let|var)\s+\w+|\bfunction\s+\w*\s*\(|=>|\bdocument\.|\bwindow\.|\bfetch\s*\(|\bsetTimeout\s*\(|\bsetInterval\s*\(|\balert\s*\(|\bprompt\s*\(",
        text,
    ):
        return "js"

    # Bash / Git
    if re.search(
        r"^\s*(git\s+\w+|pip\s+install|npm\s+(install|run|init|start)|yarn\s+|pnpm\s+|docker\s+|cd\s+|ls\b|mkdir\s+|rm\s+|cp\s+|mv\s+|cat\s+|curl\s+|chmod\s+|sudo\s+)",
        lower,
        re.MULTILINE,
    ):
        return "bash"

    # CSS (only when no obvious JS/Python code)
    if re.search(r"^[.#a-zA-Z][\w\s,.:>\-]*\{\s*$", text, re.MULTILINE) and re.search(
        r"\b(color|background|font-size|margin|padding|display|border|width|height|flex|grid|position)\s*:",
        lower,
    ):
        return "css"
    if re.match(
        r"^\s*(color|background(-color)?|font-(size|weight|family)|margin(-\w+)?|padding(-\w+)?|border(-\w+)?|display|justify-content|align-items|width|height|position|gap|text-align|box-shadow|opacity|z-index|overflow|cursor|transition)\s*:\s*[^;]+;?\s*$",
        lower,
    ):
        return "css"

    # Python
    if re.search(
        r"^\s*(def|class|import|from)\s+\w+|\bprint\s*\(|\belif\b|\brange\s*\(|\blen\s*\(|\binput\s*\(|^\s*#\s*",
        text,
        re.MULTILINE,
    ):
        return "python"

    return "generic"


# ---------------------------------------------------------------------------
# Human-readable Uzbek helpers for expressions / operators / values
# ---------------------------------------------------------------------------

def _is_string_literal(s: str) -> bool:
    s = s.strip()
    if len(s) >= 2 and s[0] in ('"', "'", "`") and s[-1] == s[0]:
        return True
    if len(s) >= 3 and s[0] in ("f", "F", "$") and s[1] in ('"', "'") and s[-1] == s[1]:
        return True
    return False


def _describe_value(val: str) -> str:
    """Qiymat yoki ifodani o'zbekcha sodda ko'rinishda tasvirlaydi."""
    v = val.strip().rstrip(";")
    if not v:
        return "bo'sh qiymat"
    if v in ("true", "True"):
        return "True (rost / ha)"
    if v in ("false", "False"):
        return "False (yolg'on / yo'q)"
    if v in ("null", "None", "nullptr", "NULL"):
        return f"{v} (bo'sh / mavjud emas)"
    if v == "undefined":
        return "undefined (aniqlanmagan)"
    if v == "[]":
        return "bo'sh ro'yxat (massiv)"
    if v == "{}":
        return "bo'sh obyekt (lug'at)"
    if re.fullmatch(r"-?\d+(\.\d+)?", v):
        return f"{v} soni"
    if v.startswith("`") and v.endswith("`") and "${" in v:
        return f"{v} shablon matni (ichidagi o'zgaruvchilar bilan)"
    if v.startswith(("f'", 'f"', "F'", 'F"')) and "{" in v:
        return f"{v} formatlangan matni (f-string)"
    if _is_string_literal(v):
        return f"{v} matni"
    if v.startswith("[") and v.endswith("]"):
        return f"{v} ro'yxati (massivi)"
    if v.startswith("{") and v.endswith("}"):
        return f"{v} obyekti (lug'ati)"
    if re.match(r"^input\s*\(", v) or re.match(r"^prompt\s*\(", v):
        return "foydalanuvchidan kiritilgan qiymat"
    if re.match(r"^parseInt\s*\((.+)\)$", v) or re.match(r"^int\s*\((.+)\)$", v):
        inner = re.sub(r"^(?:parseInt|int)\s*\(|\)$", "", v).split(",")[0].strip()
        return f"{inner} ni butun songa aylantirilgan qiymati"
    if re.match(r"^parseFloat\s*\((.+)\)$", v) or re.match(r"^float\s*\((.+)\)$", v):
        inner = re.sub(r"^(?:parseFloat|float)\s*\(|\)$", "", v).strip()
        return f"{inner} ni o'nlik (kasr) songa aylantirilgan qiymati"
    if re.match(r"^(?:String|str)\s*\((.+)\)$", v):
        inner = re.sub(r"^(?:String|str)\s*\(|\)$", "", v).strip()
        return f"{inner} ni matn (string) ga aylantirilgan qiymati"
    if re.match(r"^len\s*\((.+)\)$", v):
        inner = v[4:-1].strip()
        return f"{inner} ning uzunligi (elementlar soni)"
    if re.match(r"^[\w.]+\.length$", v):
        obj = v[:-7]
        return f"{obj} ning uzunligi (elementlar soni)"
    return f"{v}"


def _describe_condition(cond: str) -> str:
    """Shart ifodasini o'zbek tiliga o'giradi."""
    c = cond.strip()
    if c in ("true", "True"):
        return "doimo rost"
    if c in ("false", "False"):
        return "hech qachon (yolg'on)"

    # Split outer logical ops carefully for readability
    text = c
    text = re.sub(r"\s*===\s*|\s*==\s*", " teng bo'lsa ", text)
    text = re.sub(r"\s*!==\s*|\s*!=\s*", " teng bo'lmasa ", text)
    text = re.sub(r"\s*>=\s*", " katta yoki teng ", text)
    text = re.sub(r"\s*<=\s*", " kichik yoki teng ", text)
    text = re.sub(r"\s*>\s*", " katta ", text)
    text = re.sub(r"\s*<\s*", " kichik ", text)
    text = re.sub(r"\s*&&\s*|\s+and\s+", " VA ", text)
    text = re.sub(r"\s*\|\|\s*|\s+or\s+", " YOKI ", text)
    text = re.sub(r"\s+is\s+not\s+None\b", " bo'sh (None) bo'lmasa", text)
    text = re.sub(r"\s+is\s+None\b", " bo'sh (None) bo'lsa", text)
    text = re.sub(r"\s+not\s+in\s+", " ichida bo'lmasa ", text)
    text = re.sub(r"\s+in\s+", " ichida bo'lsa ", text)
    text = re.sub(r"^!\s*(?!=)|^not\s+", "aksincha: ", text)
    text = re.sub(r"\s+", " ", text).strip()

    if re.search(r"(bo'lsa|bo'lmasa|katta|kichik|teng|aksincha)", text):
        return f"«{text}»"
    return f"«{c}» rost bo'lsa"


def _describe_print_args(args_str: str, where: str = "Konsolga") -> str:
    s = args_str.strip()
    if not s:
        return f"{where} bo'sh qator chiqaradi."
    if s.startswith("`") and s.endswith("`") and "${" in s:
        return f"{where} {s} shablon matnini (ichidagi o'zgaruvchilarni qo'yib) chiqaradi."
    if s.startswith(("f'", 'f"', "F'", 'F"', "$'")) and "{" in s or (s.startswith('$"') and "{" in s):
        return f"{where} {s} formatlangan matnini (ichidagi o'zgaruvchilarni qo'yib) chiqaradi."
    if _is_string_literal(s):
        return f"{where} {s} matnini chiqaradi."
    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        return f"{where} {s} sonini chiqaradi."
    if s in ("true", "True", "false", "False"):
        return f"{where} {_describe_value(s)} qiymatini chiqaradi."
    return f"{where} {s} ning qiymatini chiqaradi."


def _describe_for_header(stmt: str) -> str | None:
    # JS: for (let i = 0; i < 10; i++)
    m = re.match(
        r"^for\s*\(\s*(?:let|var|const|int|long|size_t|auto)?\s*\$?(\w+)\s*=\s*([^;]+);\s*\$?(\w+)\s*(<=|<|>=|>)\s*([^;]+);\s*([^)]+)\)",
        stmt,
    )
    if m:
        var, start, op, end, step = m.group(1), m.group(2).strip(), m.group(4), m.group(5).strip(), m.group(6).strip()
        inc_note = "bittalab oshirib" if "++" in step or "+= 1" in step or "+=1" in step else (
            "bittalab kamaytirib" if "--" in step or "-= 1" in step or "-=1" in step else f"({step}) qadam bilan"
        )
        bound = f"{end} gacha ({end} ham kiradi)" if op in ("<=", ">=") else f"{end} gacha ({end} kirmaydi)"
        return f"Takrorlanish (tsikl): {var} ni {start} dan {bound} {inc_note} aylantiradi."

    # JS for...of / Python for...in / Java / C#
    m = re.match(r"^for\s*\(\s*(?:const|let|var)\s+(\w+)\s+of\s+([^)]+)\)", stmt)
    if m:
        return f"Takrorlanish (tsikl): {m.group(2).strip()} ichidagi har bir elementni {m.group(1)} ga olib aylanadi."
    m = re.match(r"^for\s*\(\s*(?:const|let|var)\s+(\w+)\s+in\s+([^)]+)\)", stmt)
    if m:
        return f"Takrorlanish (tsikl): {m.group(2).strip()} obyektining har bir kalitini {m.group(1)} ga olib aylanadi."
    m = re.match(r"^foreach\s*\(\s*(.+?)\s+as\s+\$?(\w+)\s*=>\s*\$?(\w+)\s*\)", stmt)
    if m:
        return f"Takrorlanish (tsikl): {m.group(1)} ichidagi har bir juftlikni (kalit: {m.group(2)}, qiymat: {m.group(3)}) ko'rib chiqadi."
    m = re.match(r"^foreach\s*\(\s*(.+?)\s+as\s+\$?(\w+)\s*\)", stmt)
    if m:
        return f"Takrorlanish (tsikl): {m.group(1)} ichidagi har bir elementni {m.group(2)} ga olib aylanadi."
    m = re.match(r"^(?:for|foreach)\s*\(\s*(?:var|auto|[\w<>\[\]]+)\s+(\w+)\s*(?::|in)\s+([^)]+)\)", stmt)
    if m:
        return f"Takrorlanish (tsikl): {m.group(2).strip()} ichidagi har bir elementni {m.group(1)} ga olib aylanadi."

    # Python for i in range(...)
    m = re.match(r"^for\s+(\w+)\s+in\s+range\s*\(([^)]+)\)\s*:$", stmt)
    if m:
        var = m.group(1)
        parts = [p.strip() for p in m.group(2).split(",")]
        if len(parts) == 1:
            return f"Takrorlanish (tsikl): {var} ni 0 dan {parts[0]} gacha ({parts[0]} kirmaydi, jami {parts[0]} marta) aylantiradi."
        if len(parts) == 2:
            return f"Takrorlanish (tsikl): {var} ni {parts[0]} dan {parts[1]} gacha ({parts[1]} kirmaydi) aylantiradi."
        return f"Takrorlanish (tsikl): {var} ni {parts[0]} dan {parts[1]} gacha {parts[2]} qadam bilan aylantiradi."
    m = re.match(r"^for\s+(.+?)\s+in\s+(.+)\s*:$", stmt)
    if m:
        return f"Takrorlanish (tsikl): {m.group(2).strip()} ichidagi har bir elementni {m.group(1).strip()} ga olib aylanadi."

    return None


# ---------------------------------------------------------------------------
# Specialized explainers: HTML, CSS, SQL, Bash/Git
# ---------------------------------------------------------------------------

def _explain_html_line(line: str) -> str:
    s = line.strip()
    if s.startswith("<!--"):
        return f"HTML izoh (brauzerda ko'rinmaydi): {s}"
    if re.match(r"^<!DOCTYPE\s+html>", s, re.IGNORECASE):
        return "Brauzerga bu hujjat HTML5 formatida ekanligini bildiradi."
    m_close = re.match(r"^</(\w+)\s*>$", s)
    if m_close:
        return f"<{m_close.group(1)}> tegini yopadi."

    tag_desc = {
        "html": "HTML sahifaning asosiy qobig'ini ochadi.",
        "head": "Sahifa haqidagi texnik ma'lumotlar (sarlavha, CSS, meta) bo'limini ochadi.",
        "title": "Brauzer tabida ko'rinadigan sahifa nomini belgilaydi.",
        "meta": "Sahifa kodirovkasi yoki mobil ekran sozlamasini belgilaydi.",
        "link": "Tashqi faylni (masalan CSS uslub faylini) ulaydi.",
        "style": "Sahifa ichida CSS uslublarini yozish bo'limini ochadi.",
        "script": "JavaScript kodini yozish yoki tashqi JS faylni ulash tegi.",
        "body": "Foydalanuvchiga ko'rinadigan asosiy sahifa qismini ochadi.",
        "div": "Elementlarni guruhlash uchun blok konteyner (div) yaratadi.",
        "span": "Matnning kichik qismini ajratish uchun ichki (inline) konteyner.",
        "h1": "Eng katta (asosiy) sarlavha chiqaradi.",
        "h2": "2-darajali sarlavha chiqaradi.",
        "h3": "3-darajali sarlavha chiqaradi.",
        "h4": "4-darajali sarlavha chiqaradi.",
        "h5": "5-darajali sarlavha chiqaradi.",
        "h6": "Eng kichik sarlavha chiqaradi.",
        "p": "Matn abzasini (paragrafin) yaratadi.",
        "a": "Boshqa sahifaga o'tuvchi havola (link) yaratadi.",
        "img": "Sahifaga rasm joylaydi.",
        "button": "Bosiladigan tugma yaratadi.",
        "input": "Foydalanuvchidan ma'lumot kiritish maydonini yaratadi.",
        "form": "Ma'lumotlarni yuborish formasini ochadi.",
        "ul": "Nuqtali (tartibsiz) ro'yxat yaratadi.",
        "ol": "Raqamli (tartibli) ro'yxat yaratadi.",
        "li": "Ro'yxatning bitta bandini (elementini) yaratadi.",
        "table": "Jadval yaratadi.",
        "tr": "Jadval qatorini yaratadi.",
        "th": "Jadval sarlavha katakchasini yaratadi.",
        "td": "Jadval ma'lumot katakchasini yaratadi.",
        "br": "Yangi qatorga o'tkazadi.",
        "hr": "Gorizontal ajratuvchi chiziq chizadi.",
        "header": "Sahifaning yuqori (header) qismini belgilaydi.",
        "footer": "Sahifaning pastki (footer) qismini belgilaydi.",
        "nav": "Menyu/navigatsiya havolalari bo'limini belgilaydi.",
        "section": "Sahifadagi mantiqiy bo'limni ajratadi.",
    }
    m = re.match(r"^<(\w+)([^>]*)/?>(.*?)(?:</\1>)?$", s)
    if m:
        tag = m.group(1).lower()
        attrs = m.group(2).strip()
        inner = m.group(3).strip()
        base = tag_desc.get(tag, f"<{tag}> HTML elementini yaratadi.")
        extras = []
        if inner:
            extras.append(f"ichidagi matn: «{inner}»")
        mh = re.search(r'href=["\']([^"\']+)["\']', attrs)
        if mh:
            extras.append(f"manzil: {mh.group(1)}")
        ms = re.search(r'src=["\']([^"\']+)["\']', attrs)
        if ms:
            extras.append(f"fayl: {ms.group(1)}")
        mc = re.search(r'class=["\']([^"\']+)["\']', attrs)
        if mc:
            extras.append(f"class: {mc.group(1)}")
        if extras:
            return f"{base[:-1]} ({', '.join(extras)})."
        return base
    return f"HTML qismi: {s}"


def _explain_css_line(line: str) -> str:
    s = line.strip()
    if s.startswith("/*"):
        return f"CSS izoh: {s}"
    if s == "}":
        return "CSS uslub blokini yopadi."
    if s.endswith("{"):
        sel = s[:-1].strip()
        if sel.startswith("@media"):
            return f"Media so'rov: {sel[6:].strip()} shartida ichidagi uslublar ishlaydi."
        return f"«{sel}» element(lar)i uchun CSS uslublarini belgilashni boshlaydi."
    if ":" in s:
        prop, val = s.rstrip(";").split(":", 1)
        prop, val = prop.strip().lower(), val.strip()
        css_map = {
            "color": f"Matn rangini {val} qiladi.",
            "background": f"Fonni {val} qilib belgilaydi.",
            "background-color": f"Fon rangini {val} qiladi.",
            "font-size": f"Shrift o'lchamini {val} qiladi.",
            "font-weight": f"Shrift qalinligini {val} qiladi.",
            "font-family": f"Shrift turini {val} qiladi.",
            "margin": f"Tashqi bo'shliqni (margin) {val} qiladi.",
            "padding": f"Ichki bo'shliqni (padding) {val} qiladi.",
            "border": f"Chegara (ramka)ni {val} qilib chizadi.",
            "border-radius": f"Burchaklarni {val} radiusda yumaloqlaydi.",
            "width": f"Element kengligini {val} qiladi.",
            "height": f"Element balandligini {val} qiladi.",
            "display": f"Element ko'rinish/joylashuv rejimini «{val}» qiladi.",
            "justify-content": f"Gorizontal tekislashni «{val}» qiladi.",
            "align-items": f"Vertikal tekislashni «{val}» qiladi.",
            "gap": f"Elementlar orasidagi masofani {val} qiladi.",
            "text-align": f"Matnni «{val}» tomonga tekislaydi.",
            "position": f"Element joylashish turini «{val}» qiladi.",
            "box-shadow": f"Elementga {val} soya beradi.",
            "opacity": f"Shaffoflik darajasini {val} qiladi (0 = ko'rinmas, 1 = to'liq).",
            "cursor": f"Sichqoncha ko'rsatkichini «{val}» ko'rinishga o'zgartiradi.",
            "transition": f"O'zgarishlarga {val} silliq animatsiya qo'shadi.",
            "overflow": f"Sig'may qolgan kontent harakatini «{val}» qiladi.",
        }
        return css_map.get(prop, f"CSS xossasi: {prop} ni {val} qilib o'rnatadi.")
    return f"CSS qoidasi: {s}"


def _explain_sql_line(line: str) -> str:
    s = line.strip().rstrip(";")
    upper = s.upper()
    if s.startswith("--"):
        return f"SQL izoh: {s[2:].strip()}"

    m = re.match(r"^SELECT\s+(.+?)\s+FROM\s+(\w+)(?:\s+WHERE\s+(.+))?$", s, re.IGNORECASE)
    if m:
        cols, table, where = m.group(1).strip(), m.group(2), m.group(3)
        col_txt = "barcha ustunlarni (*)" if cols == "*" else f"«{cols}» ustunlarini"
        if where:
            return f"«{table}» jadvalidan {where} shartiga mos qatorlarning {col_txt} oladi."
        return f"«{table}» jadvalidan {col_txt} o'qib oladi."
    if upper.startswith("SELECT "):
        return f"Ma'lumot tanlab oladi: {s[7:].strip()}."
    if upper.startswith("FROM "):
        return f"«{s[5:].strip()}» jadvalidan ma'lumot oladi."
    if upper.startswith("WHERE "):
        return f"Shart bo'yicha filtrlaydi: {s[6:].strip()}."
    if upper.startswith("ORDER BY "):
        return f"Natijani {s[9:].strip()} bo'yicha tartiblaydi."
    if upper.startswith("GROUP BY "):
        return f"Natijani {s[9:].strip()} bo'yicha guruhlaydi."
    if upper.startswith("LIMIT "):
        return f"Eng ko'pi bilan {s[6:].strip()} ta qator qaytaradi."
    m = re.match(r"^INSERT\s+INTO\s+(\w+)", s, re.IGNORECASE)
    if m:
        return f"«{m.group(1)}» jadvaliga yangi ma'lumot (qator) qo'shadi."
    m = re.match(r"^UPDATE\s+(\w+)", s, re.IGNORECASE)
    if m:
        return f"«{m.group(1)}» jadvalidagi mavjud ma'lumotlarni yangilaydi."
    m = re.match(r"^DELETE\s+FROM\s+(\w+)", s, re.IGNORECASE)
    if m:
        return f"«{m.group(1)}» jadvalidan ma'lumotlarni o'chiradi."
    m = re.match(r"^CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)", s, re.IGNORECASE)
    if m:
        return f"«{m.group(1)}» nomli yangi jadval yaratadi."
    m = re.match(r"^DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(\w+)", s, re.IGNORECASE)
    if m:
        return f"«{m.group(1)}» jadvalini butunlay o'chirib tashlaydi."
    if "JOIN" in upper:
        return f"Ikkita jadvalni o'zaro bog'laydi (JOIN): {s}."
    return f"SQL buyrug'i: {s}"


def _explain_bash_line(line: str) -> str:
    s = line.strip()
    if s.startswith("#"):
        return f"Izoh: {s[1:].strip()}"
    if s.startswith("git "):
        sub = s[4:].strip()
        if sub.startswith("init"):
            return "Papkada yangi Git ombori (repository) yaratadi."
        if sub.startswith("clone "):
            return f"{sub[6:].strip()} omborini kompyuterga ko'chirib (clone qilib) oladi."
        if sub.startswith("status"):
            return "O'zgargan va tayyorlangan fayllar holatini ko'rsatadi."
        if sub.startswith("add ."):
            return "Barcha o'zgargan fayllarni commit uchun tayyorlaydi (stage)."
        if sub.startswith("add "):
            return f"«{sub[4:].strip()}» faylini commit uchun tayyorlaydi."
        if sub.startswith("commit"):
            mm = re.search(r'-m\s+["\']([^"\']+)["\']', sub)
            if mm:
                return f"Tayyorlangan o'zgarishlarni «{mm.group(1)}» izohi bilan saqlaydi (commit)."
            return "Tayyorlangan o'zgarishlarni tarixga saqlaydi (commit)."
        if sub.startswith("push"):
            return "Lokal o'zgarishlarni masofaviy serverga (masalan GitHub'ga) yuklaydi."
        if sub.startswith("pull"):
            return "Serverdagi (GitHub'dagi) yangi o'zgarishlarni yuklab olib birlashtiradi."
        if sub.startswith("branch"):
            return "Git branch (tarmoq) larini ko'rsatadi yoki yangi tarmoq yaratadi."
        if sub.startswith("checkout ") or sub.startswith("switch "):
            return f"Boshqa branch yoki commit ga o'tadi: {sub}."
        if sub.startswith("log"):
            return "Oldingi commitlar tarixini ko'rsatadi."
        return f"Git buyrug'i: {s}"
    if s.startswith("pip install "):
        return f"Python kutubxonasini o'rnatadi: {s[12:].strip()}."
    if s.startswith("npm install") or s.startswith("npm i "):
        pkg = re.sub(r"^npm\s+(?:install|i)\s*", "", s).strip()
        return f"Node.js paket(lar)ini o'rnatadi: {pkg or 'package.json dagi hammasi'}."
    if s.startswith("npm run "):
        return f"package.json dagi «{s[8:].strip()}» skriptini ishga tushiradi."
    if s.startswith("cd "):
        return f"«{s[3:].strip()}» papkasiga kiradi."
    if s in ("ls", "ls -la", "ls -l", "dir"):
        return "Joriy papkadagi fayl va papkalar ro'yxatini ko'rsatadi."
    if s.startswith("mkdir "):
        return f"«{s[6:].strip()}» nomli yangi papka yaratadi."
    if s.startswith("rm "):
        return f"Fayl yoki papkani o'chiradi: {s[3:].strip()}."
    if s.startswith("cp "):
        return f"Faylni nusxalaydi: {s[3:].strip()}."
    if s.startswith("mv "):
        return f"Faylni ko'chiradi yoki nomini o'zgartiradi: {s[3:].strip()}."
    if s.startswith("cat "):
        return f"«{s[4:].strip()}» faylining ichidagi matnni ko'rsatadi."
    if s.startswith("python ") or s.startswith("python3 "):
        return f"Python skriptini ishga tushiradi: {s}."
    if s.startswith("node "):
        return f"JavaScript faylini Node.js da ishga tushiradi: {s}."
    return f"Terminal buyrug'i: {s}"


# ---------------------------------------------------------------------------
# General programming line explainer (JS, Python, C++, Java, PHP, C#)
# ---------------------------------------------------------------------------

def _explain_code_line(line: str, lang: str) -> str:
    raw = line.strip()
    if not raw:
        return ""

    if lang == "html":
        return _explain_html_line(raw)
    if lang == "css":
        return _explain_css_line(raw)
    if lang == "sql":
        return _explain_sql_line(raw)
    if lang == "bash":
        return _explain_bash_line(raw)

    # Pure comments
    if raw.startswith("//"):
        return f"Izoh (kodga ta'sir qilmaydi): {raw[2:].strip()}"
    if raw.startswith("#") and not raw.startswith("#include"):
        return f"Izoh (kodga ta'sir qilmaydi): {raw[1:].strip()}"
    if raw.startswith(("/*", "*", "*/")):
        return f"Ko'p qatorli izoh: {raw.strip('/* ') or 'yopilishi'}"
    if raw in ("<?php", "?>"):
        return "PHP kod blokini ochadi." if raw == "<?php" else "PHP kod blokini yopadi."

    # Closing brace
    if raw in ("}", "};"):
        return "Oldingi blokni (funksiya, shart, tsikl yoki klassni) yopadi."
    if raw == "{":
        return "Kod blokini ochadi."

    # Strip inline trailing comment for cleaner matching
    comment_note = ""
    stmt = raw
    if not any(q in raw for q in ('http://', 'https://')):
        mc = re.search(r"\s+(?://|#)\s*(.+)$", raw)
        if mc:
            comment_note = f" (Izoh: {mc.group(1).strip()})"
            stmt = raw[: mc.start()].strip()

    s = stmt.rstrip(";").strip()

    # C++ / Java / C# / JS / Python imports
    if s.startswith("#include"):
        return f"C++ kutubxonasini ulaydi: {s}.{comment_note}"
    if re.match(r"^using\s+namespace\s+", s):
        return f"Nomlar fazosini ulaydi (std:: yozmaslik uchun): {s}.{comment_note}"
    if re.match(r"^using\s+[\w.]+$", s):
        return f"C# kutubxonasini ulaydi: {s[6:]}.{comment_note}"
    if re.match(r"^package\s+", s):
        return f"Java paketini belgilaydi: {s[8:]}.{comment_note}"
    m_imp = re.match(r"^from\s+([\w.]+)\s+import\s+(.+)$", s)
    if m_imp:
        return f"«{m_imp.group(1)}» modulidan {m_imp.group(2)} ni yuklab oladi.{comment_note}"
    m_imp = re.match(r"^import\s+\{([^}]+)\}\s+from\s+['\"]([^'\"]+)['\"]$", s)
    if m_imp:
        return f"«{m_imp.group(2)}» modulidan {m_imp.group(1).strip()} ni import qiladi.{comment_note}"
    m_imp = re.match(r"^import\s+(.+)$", s)
    if m_imp:
        return f"«{m_imp.group(1).strip()}» modul/kutubxonasini loyihaga ulaydi.{comment_note}"
    m_req = re.match(r"^(?:const|let|var)\s+(\w+)\s*=\s*require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)$", s)
    if m_req:
        return f"«{m_req.group(2)}» kutubxonasini yuklab, {m_req.group(1)} o'zgaruvchisiga biriktiradi.{comment_note}"

    # Strip trailing `{` for block headers (and leading `}` for `} else {`, `} catch (...) {`)
    header = s[:-1].strip() if s.endswith("{") else s
    header = re.sub(r"^\}\s*(?=(?:else\b|catch\b|finally\b))", "", header)

    # --- Output / Print ---
    m = re.match(r"^console\.log\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga") + comment_note
    m = re.match(r"^console\.error\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga xato (error) sifatida") + comment_note
    m = re.match(r"^console\.warn\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga ogohlantirish (warn) sifatida") + comment_note
    m = re.match(r"^console\.table\s*\((.*)\)$", header)
    if m:
        return f"Konsolda {m.group(1).strip()} ma'lumotini jadval ko'rinishida chiqaradi.{comment_note}"
    m = re.match(r"^alert\s*\((.*)\)$", header)
    if m:
        return f"Brauzerda oyna (alert) chiqarib, {m.group(1).strip()} ni ko'rsatadi.{comment_note}"
    m = re.match(r"^print\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Ekranga (konsolga)") + comment_note
    m = re.match(r"^System\.out\.println\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga (yangi qatordan)") + comment_note
    m = re.match(r"^System\.out\.print\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga") + comment_note
    m = re.match(r"^Console\.WriteLine\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga (yangi qatordan)") + comment_note
    m = re.match(r"^Console\.Write\s*\((.*)\)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Konsolga") + comment_note
    if re.match(r"^(?:std::)?cout\s*<<", header):
        parts = [p.strip() for p in re.split(r"<<", header)[1:]]
        parts = [p for p in parts if p not in ("endl", "std::endl")]
        return f"Konsolga {', '.join(parts) or 'qiymat'} ni chiqaradi.{comment_note}"
    m = re.match(r"^(?:std::)?cin\s*>>\s*(\w+)$", header)
    if m:
        return f"Foydalanuvchidan klaviatura orqali {m.group(1)} o'zgaruvchisiga qiymat kiritishni so'raydi.{comment_note}"
    m = re.match(r"^echo\s+(.+)$", header)
    if m:
        return _describe_print_args(m.group(1), where="Ekranga (sahifaga)") + comment_note

    # --- Classes ---
    m = re.match(r"^(?:export\s+)?(?:public\s+|private\s+)?class\s+(\w+)(?:\s+(?:extends|implements|:|\()\s*([^){]+))?", header)
    if m:
        cls_name, base = m.group(1), (m.group(2) or "").strip()
        if base:
            return f"«{cls_name}» nomli klass yaratadi (u «{base}» dan meros oladi).{comment_note}"
        return f"«{cls_name}» nomli klass (obyekt shabloni) yaratadi.{comment_note}"

    # --- Functions ---
    m = re.match(r"^(?:export\s+)?(async\s+)?(?:function\s+(\w+)|def\s+(\w+))\s*\(([^)]*)\)\s*:?$", header)
    if m:
        is_async = bool(m.group(1))
        name = m.group(2) or m.group(3)
        params = m.group(4).strip()
        akw = "asinxron " if is_async else ""
        if name == "__init__":
            return f"Klassdan obyekt yaratilganda avtomatik ishlaydigan konstruktor (__init__). Parametrlari: {params or 'yoq'}.{comment_note}"
        p_txt = f" Parametrlari: {params}." if params else " Parametrsiz."
        return f"«{name}» nomli {akw}funksiya yaratadi.{p_txt}{comment_note}"

    m = re.match(r"^constructor\s*\(([^)]*)\)$", header)
    if m:
        params = m.group(1).strip()
        return f"Klassdan yangi obyekt yaratilganda avtomatik ishlaydigan konstruktor. Parametrlari: {params or 'yoq'}.{comment_note}"

    m = re.match(r"^(?:public|private|protected)?\s*(?:static\s+)?(?:void|int)\s+main\s*\(", header)
    if m:
        return f"Dasturning asosiy ishga tushish funksiyasi (main).{comment_note}"

    m = re.match(r"^(?:const|let|var)\s+(\w+)\s*=\s*(async\s+)?\(?([^)=]*)\)?\s*=>\s*(.*)$", header)
    if m:
        name, is_async, params, body = m.group(1), bool(m.group(2)), m.group(3).strip(), m.group(4).strip()
        akw = "asinxron " if is_async else ""
        if body:
            return f"«{name}» nomli {akw}arrow funksiya yaratadi (parametrlar: {params or 'yoq'}), natijada {body} qaytaradi.{comment_note}"
        return f"«{name}» nomli {akw}arrow funksiya yaratadi (parametrlar: {params or 'yoq'}).{comment_note}"

    # --- Control Flow ---
    m = re.match(r"^else\s+if\s*\((.+)\)$", header)
    if m:
        return f"Aks holda, agar {_describe_condition(m.group(1))} sharti bajarilsa, ichidagi kod ishlaydi.{comment_note}"
    m = re.match(r"^elif\s+(.+):$", header)
    if m:
        return f"Aks holda, agar {_describe_condition(m.group(1))} sharti bajarilsa, ichidagi kod ishlaydi.{comment_note}"
    if header in ("else", "else:"):
        return f"Yuqoridagi shart(lar) bajarilmasa, shu blokdagi kod ishlaydi.{comment_note}"
    m = re.match(r"^if\s*\((.+)\)$", header)
    if m:
        return f"Shart tekshiradi: agar {_describe_condition(m.group(1))}, ichidagi kod bajariladi.{comment_note}"
    m = re.match(r"^if\s+(.+):$", header)
    if m:
        return f"Shart tekshiradi: agar {_describe_condition(m.group(1))}, ichidagi kod bajariladi.{comment_note}"

    for_desc = _describe_for_header(header)
    if for_desc:
        return for_desc + comment_note

    m = re.match(r"^while\s*\((.+)\)$", header) or re.match(r"^while\s+(.+):$", header)
    if m:
        return f"While tsikli: toki {_describe_condition(m.group(1))}, ichidagi kod qayta-qayta bajariladi.{comment_note}"

    # --- Exceptions ---
    if header in ("try", "try:"):
        return f"Xatolik chiqishi mumkin bo'lgan kodni sinab ko'rish (try) blokini boshlaydi.{comment_note}"
    if re.match(r"^(?:catch|except)\b", header):
        return f"Agar try blokida xato yuz bersa, uni ushlab olib qayta ishlaydi ({header}).{comment_note}"
    if header in ("finally", "finally:"):
        return f"Xato bo'lsa ham, bo'lmasa ham har doim bajariladigan blok.{comment_note}"
    m = re.match(r"^(?:throw|raise)\s+(.+)$", header)
    if m:
        return f"Xatolik (exception) chiqaradi: {m.group(1).strip()}.{comment_note}"

    # --- Flow keywords ---
    if header == "return":
        return f"Funksiyani tugatib, hech narsa qaytarmaydi.{comment_note}"
    if header.startswith("return "):
        return f"Funksiyadan {_describe_value(header[7:])} qaytaradi va funksiyani tugatadi.{comment_note}"
    if header == "break":
        return f"Tsikldan (yoki switch dan) darhol chiqib ketadi.{comment_note}"
    if header == "continue":
        return f"Joriy qadamni tashlab o'tib, tsiklning keyingi qadamiga o'tadi.{comment_note}"
    if header == "pass":
        return f"Hech narsa qilmaydigan bo'sh buyruq (Python'da blok bo'sh qolmasligi uchun yoziladi).{comment_note}"

    # --- JS DOM / Async / Web ---
    m = re.match(r"^document\.(getElementById|querySelector|querySelectorAll)\s*\(([^)]+)\)", header)
    if m:
        return f"HTML sahifadan {m.group(2).strip()} bo'yicha element(lar)ni topadi.{comment_note}"
    if ".addEventListener(" in header:
        return f"Elementga hodisa (masalan 'click', 'submit') tinglovchisini qo'shadi: {header}.{comment_note}"
    if re.match(r"^setTimeout\s*\(", header):
        return f"Belgilangan vaqt (millisekund) o'tgach funksiyani bir marta ishga tushiradi.{comment_note}"
    if re.match(r"^setInterval\s*\(", header):
        return f"Belgilangan vaqt oralig'ida funksiyani qayta-qayta ishga tushiradi.{comment_note}"
    if "fetch(" in header:
        return f"Serverga HTTP so'rov yuboradi (fetch API): {header}.{comment_note}"

    # --- Array / List operations ---
    m = re.match(r"^([\w.$]+)\.(push|append|add|Add)\s*\((.*)\)$", header)
    if m:
        return f"«{m.group(1)}» ro'yxatining oxiriga {_describe_value(m.group(3))} ni qo'shadi.{comment_note}"
    m = re.match(r"^([\w.$]+)\.pop\s*\((.*)\)$", header)
    if m:
        return f"«{m.group(1)}» ro'yxatidan oxirgi (yoki ko'rsatilgan) elementni olib tashlaydi.{comment_note}"
    m = re.match(r"^([\w.$]+)\.forEach\s*\(", header)
    if m:
        return f"«{m.group(1)}» massivining har bir elementi uchun ichidagi funksiyani bajaradi.{comment_note}"
    m = re.match(r"^([\w.$]+)\.map\s*\(", header)
    if m:
        return f"«{m.group(1)}» massivining har bir elementini o'zgartirib, yangi massiv yaratadi.{comment_note}"
    m = re.match(r"^([\w.$]+)\.filter\s*\(", header)
    if m:
        return f"«{m.group(1)}» massividan faqat shartga mos elementlarni ajratib, yangi massiv yaratadi.{comment_note}"
    m = re.match(r"^([\w.$]+)\.sort\s*\(", header)
    if m:
        return f"«{m.group(1)}» ro'yxat/massiv elementlarini tartiblaydi.{comment_note}"
    m = re.match(r"^([\w.$]+)\.reverse\s*\(", header)
    if m:
        return f"«{m.group(1)}» ro'yxat/massiv tartibini teskari qiladi.{comment_note}"

    # --- Increment / decrement ---
    m = re.match(r"^(\$?[\w.]+)\s*(\+\+|--)$", header)
    if m:
        op_txt = "1 ga oshiradi" if m.group(2) == "++" else "1 ga kamaytiradi"
        return f"«{m.group(1)}» qiymatini {op_txt}.{comment_note}"

    # --- Augmented assignment ---
    m = re.match(r"^(\$?[\w.\[\]]+)\s*(\+|-|\*|/|%)=\s*(.+)$", header)
    if m:
        var, op, val = m.group(1), m.group(2), m.group(3).strip()
        op_words = {"+": "qo'shib saqlaydi", "-": "ayirib saqlaydi", "*": "ko'paytirib saqlaydi", "/": "bo'lib saqlaydi", "%": "bo'lgandagi qoldiqni saqlaydi"}
        return f"«{var}» ga {_describe_value(val)} ni {op_words[op]}.{comment_note}"

    # --- Variable declarations ---
    m = re.match(r"^(const|let|var)\s+(\w+)\s*=\s*(.+)$", header)
    if m:
        kw, name, val = m.group(1), m.group(2), m.group(3)
        kw_note = "o'zgarmas (const)" if kw == "const" else "o'zgaruvchi"
        return f"«{name}» nomli {kw_note} yaratadi va unga {_describe_value(val)} qiymatini beradi.{comment_note}"
    m = re.match(r"^(?:let|var)\s+(\w+)$", header)
    if m:
        return f"«{m.group(1)}» nomli bo'sh o'zgaruvchi e'lon qiladi.{comment_note}"

    # Typed declarations (C++, Java, C#)
    m = re.match(
        r"^(?:const\s+|final\s+)?(int|long|float|double|decimal|bool|boolean|char|string|String|auto|var)\s+(\w+)\s*=\s*(.+)$",
        header,
    )
    if m:
        dtype, name, val = m.group(1), m.group(2), m.group(3)
        return f"«{name}» nomli ({dtype} turida) o'zgaruvchi yaratib, unga {_describe_value(val)} qiymatini beradi.{comment_note}"

    # Simple assignment (Python, JS, PHP, etc.)
    m = re.match(r"^(\$?[\w.\[\]]+)\s*=\s*(?!=)(.+)$", header)
    if m:
        name, val = m.group(1), m.group(2).strip()
        if "lambda " in val:
            return f"«{name}» nomli qisqa (lambda) funksiya yaratadi: {val}.{comment_note}"
        return f"«{name}» o'zgaruvchisiga {_describe_value(val)} qiymatini tayinlaydi.{comment_note}"

    # Generic function call
    m = re.match(r"^([\w.$]+)\s*\((.*)\)$", header)
    if m:
        fn_name, args = m.group(1), m.group(2).strip()
        if args:
            return f"«{fn_name}» funksiyasini ({args}) argumentlari bilan chaqiradi.{comment_note}"
        return f"«{fn_name}» funksiyasini chaqirib ishga tushiradi.{comment_note}"

    return f"Amal: {header}.{comment_note}"


def _build_summary(code: str, lang: str, lines: list[LineExplanation]) -> str:
    if len(lines) == 1:
        return lines[0].explanation

    stats: list[str] = []
    if re.search(r"\b(def|function)\s+\w+|=>", code):
        fn_count = len(re.findall(r"\b(?:def|function)\s+\w+", code))
        if fn_count:
            stats.append(f"{fn_count} ta funksiya")
        else:
            stats.append("arrow funksiya")
    cls_count = len(re.findall(r"\bclass\s+\w+", code))
    if cls_count:
        stats.append(f"{cls_count} ta klass")
    loop_count = len(re.findall(r"\b(for|foreach|while)\b", code))
    if loop_count:
        stats.append(f"{loop_count} ta tsikl")
    if_count = len(re.findall(r"\b(if|elif|else\s+if)\b", code))
    if if_count:
        stats.append(f"{if_count} ta shart")
    print_count = len(
        re.findall(
            r"\b(console\.(?:log|error|warn)|print|System\.out\.print|Console\.Write|cout\s*<<|echo)\b",
            code,
        )
    )
    if print_count:
        stats.append(f"{print_count} ta chiqarish (output)")

    if stats:
        return f"Ushbu {LANG_META.get(lang, LANG_META['generic'])['name']} kodida: " + ", ".join(stats) + " mavjud."
    return f"Ushbu {LANG_META.get(lang, LANG_META['generic'])['name']} kodi jami {len(lines)} qatordan iborat."


def explain_code(code: str, filename: str | None = None) -> ExplanationResult:
    """Kod matnini o'zbek tilida tushuntirib beradi."""
    cleaned = _strip_code_fence(code)
    if not cleaned.strip():
        raise ValueError("Kod bo'sh bo'lishi mumkin emas.")

    lang = detect_explainer_language(cleaned, filename=filename)
    explained: list[LineExplanation] = []
    notes: list[str] = []

    for idx, raw_line in enumerate(cleaned.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        explanation = _explain_code_line(stripped, lang)
        explained.append(LineExplanation(line_no=idx, code=stripped, explanation=explanation))

    # Extra sanity note if Python snippet has syntax error
    if lang == "python" and len(explained) > 1:
        try:
            ast.parse(cleaned)
        except SyntaxError as exc:
            notes.append(f"Eslatma: Python sintaksisida xato bo'lishi mumkin (qator {exc.lineno}).")

    notes.append("Oflayn tushuntirgich orqali tahlil qilindi.")
    summary = _build_summary(cleaned, lang, explained)
    return ExplanationResult(lang=lang, summary=summary, lines=explained, notes=notes)
