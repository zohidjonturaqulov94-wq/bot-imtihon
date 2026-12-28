"""Oflayn (API kalitsiz) ko'p tilli kod konverter xizmati.

Qo'llab-quvvatlanadigan tillar:
- JavaScript (js)
- Python (python)
- C++ (cpp)
- Java (java)
- PHP (php)
- C# (csharp)

Python -> boshqa tillar Pythonning ichki `ast` moduli orqali aniq konvertatsiya
qilinadi. JavaScript / C++ / Java / PHP / C# -> Python esa satr va izohlarni
himoya qilgan holda tuzilmali (blok + qavslar chuqurligi) transpilatsiya
orqali amalga oshiriladi. Ikkita Python bo'lmagan til o'rtasidagi o'tkazmalar
(masalan, JS -> C++ yoki Java -> JS) Python AST orqali o'tkaziladi.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import re
from typing import Any


LANGUAGES: dict[str, dict[str, str]] = {
    "js": {"name": "JavaScript", "icon": "🟨", "ext": ".js", "highlight": "javascript"},
    "python": {"name": "Python", "icon": "🐍", "ext": ".py", "highlight": "python"},
    "cpp": {"name": "C++", "icon": "⚡", "ext": ".cpp", "highlight": "cpp"},
    "java": {"name": "Java", "icon": "☕", "ext": ".java", "highlight": "java"},
    "php": {"name": "PHP", "icon": "🐘", "ext": ".php", "highlight": "php"},
    "csharp": {"name": "C#", "icon": "🟣", "ext": ".cs", "highlight": "csharp"},
}

EXT_TO_LANG: dict[str, str] = {
    ".js": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".jsx": "js",
    ".ts": "js",
    ".py": "python",
    ".pyw": "python",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "cpp",
    ".hpp": "cpp",
    ".h": "cpp",
    ".java": "java",
    ".php": "php",
    ".cs": "csharp",
}

POPULAR_PAIRS: list[tuple[str, str]] = [
    ("js", "python"),
    ("python", "js"),
    ("python", "cpp"),
    ("js", "cpp"),
    ("python", "java"),
    ("java", "python"),
    ("python", "php"),
    ("php", "python"),
    ("python", "csharp"),
    ("csharp", "python"),
]


@dataclass
class ConversionResult:
    source_lang: str
    target_lang: str
    code: str
    notes: list[str] = field(default_factory=list)


def get_lang_label(lang_key: str) -> str:
    meta = LANGUAGES.get(lang_key, {})
    return f"{meta.get('icon', '')} {meta.get('name', lang_key)}".strip()


def detect_language_from_filename(filename: str | None) -> str | None:
    if not filename or "." not in filename:
        return None
    ext = "." + filename.rsplit(".", 1)[-1].lower()
    return EXT_TO_LANG.get(ext)


def detect_language_from_code(code: str) -> str | None:
    """Kod matniga qarab tilni taxminiy aniqlaydi."""
    text = (code or "").strip()
    if not text:
        return None
    if "<?php" in text or re.search(r"\$[a-zA-Z_]\w*\s*=", text):
        return "php"
    if re.search(r"\b#include\s*<", text) or re.search(r"\bstd::|\bcout\s*<<", text):
        return "cpp"
    if re.search(r"\bSystem\.out\.print|\bpublic\s+static\s+void\s+main", text):
        return "java"
    if re.search(r"\bConsole\.Write(Line)?\b|\bnamespace\s+\w+", text):
        return "csharp"
    if re.search(r"\bconsole\.(log|error|warn)\b|\b(const|let|var)\s+\w+\s*=|\bfunction\s+\w+\s*\(|=>", text):
        return "js"
    if re.search(r"^\s*(def|class|import|from)\s+\w+", text, re.MULTILINE) or re.search(r"\bprint\s*\(", text):
        return "python"
    return None


def _strip_code_fence(text: str) -> str:
    """Telegram/Markdown ```lang ... ``` qobig'ini olib tashlaydi."""
    stripped = text.strip()
    m = re.match(r"^```[a-zA-Z0-9_+#.-]*\s*\r?\n([\s\S]*?)\r?\n?```\s*$", stripped)
    if m:
        return m.group(1)
    return stripped


# ---------------------------------------------------------------------------
# String / comment protection helpers (for brace-based languages -> Python)
# ---------------------------------------------------------------------------

def _split_comments_and_mask(line: str, lang: str = "js") -> tuple[str, list[str], str]:
    """Bitta satrdan satr-izohni ajratib, literal satrlarni placeholder bilan yopadi."""
    placeholders: list[str] = []
    out: list[str] = []
    comment = ""
    i = 0
    n = len(line)

    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""

        # C-style // comment
        if ch == "/" and nxt == "/":
            comment = line[i + 2 :].strip()
            break

        # PHP # comment
        if lang == "php" and ch == "#":
            comment = line[i + 1 :].strip()
            break

        # C# interpolated string literal: $"..."
        if lang == "csharp" and ch == "$" and nxt == '"':
            j = i + 2
            while j < n:
                if line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if line[j] == '"':
                    j += 1
                    break
                j += 1
            token = line[i:j]
            idx = len(placeholders)
            placeholders.append(token)
            out.append(f"__STR_{idx}__")
            i = j
            continue

        # String literal: '...', "...", `...`
        quote_chars = ("'", '"', "`") if lang == "js" else ("'", '"')
        if ch in quote_chars:
            quote = ch
            j = i + 1
            while j < n:
                if line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if line[j] == quote:
                    j += 1
                    break
                j += 1
            token = line[i:j]
            idx = len(placeholders)
            placeholders.append(token)
            out.append(f"__STR_{idx}__")
            i = j
            continue

        out.append(ch)
        i += 1

    return "".join(out), placeholders, comment


def _strip_block_comments_to_markers(code: str, lang: str = "js") -> str:
    """/* ... */ izohlarni saqlab qolgan holda // ko'rinishiga o'tkazadi."""
    out: list[str] = []
    i = 0
    n = len(code)
    quote_chars = ("'", '"', "`") if lang == "js" else ("'", '"')
    in_quote: str | None = None

    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""

        if in_quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(code[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in quote_chars:
            in_quote = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and nxt == "/":
            end = code.find("\n", i)
            if end == -1:
                out.append(code[i:])
                break
            out.append(code[i:end])
            i = end
            continue

        if ch == "/" and nxt == "*":
            end = code.find("*/", i + 2)
            if end == -1:
                block = code[i + 2 :]
                i = n
            else:
                block = code[i + 2 : end]
                i = end + 2
            lines = block.splitlines()
            comment_lines = [f"// {ln.lstrip(' *').rstrip()}" if ln.strip(" *") else "//" for ln in lines]
            out.append("\n".join(comment_lines))
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _convert_js_template_literal(raw: str) -> str:
    """`Hello ${name}!` -> f\"Hello {name}!\"."""
    inner = raw[1:-1]
    if "${" not in inner:
        escaped = inner.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'

    result: list[str] = []
    i = 0
    n = len(inner)
    while i < n:
        if inner[i] == "$" and i + 1 < n and inner[i + 1] == "{":
            depth = 1
            j = i + 2
            while j < n and depth > 0:
                if inner[j] == "{":
                    depth += 1
                elif inner[j] == "}":
                    depth -= 1
                j += 1
            expr = inner[i + 2 : j - 1].strip()
            conv_expr = _convert_clike_expr(expr, "js", set())
            result.append("{" + conv_expr + "}")
            i = j
        else:
            ch = inner[i]
            if ch == "{":
                result.append("{{")
            elif ch == "}":
                result.append("}}")
            elif ch == '"':
                result.append('\\"')
            else:
                result.append(ch)
            i += 1
    return 'f"' + "".join(result) + '"'


def _convert_csharp_interpolated(raw: str) -> str:
    if raw.startswith('$') and len(raw) >= 3 and raw[1] == '"':
        inner = raw[2:-1]
        return f'f"{inner}"'
    return raw


def _unmask_strings(text: str, placeholders: list[str], lang: str = "js") -> str:
    def _repl(match: re.Match[str]) -> str:
        idx = int(match.group(1))
        if idx >= len(placeholders):
            return match.group(0)
        tok = placeholders[idx]
        if lang == "js" and tok.startswith("`") and tok.endswith("`") and len(tok) >= 2:
            return _convert_js_template_literal(tok)
        if lang == "csharp" and tok.startswith('$"') and tok.endswith('"') and len(tok) >= 3:
            return _convert_csharp_interpolated(tok)
        return tok

    return re.sub(r"__STR_(\d+)__", _repl, text)


def _split_top_level_args(text: str) -> list[str]:
    """Qavslarni hisobga olib, vergul bilan ajratilgan argumentlarni bo'ladi."""
    args: list[str] = []
    cur: list[str] = []
    depth = 0
    in_quote: str | None = None
    i = 0
    while i < len(text):
        ch = text[i]
        if in_quote:
            cur.append(ch)
            if ch == "\\" and i + 1 < len(text):
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ("'", '"', "`"):
                in_quote = ch
                cur.append(ch)
            elif ch in "([{":
                depth += 1
                cur.append(ch)
            elif ch in ")]}":
                depth = max(0, depth - 1)
                cur.append(ch)
            elif ch == "," and depth == 0:
                part = "".join(cur).strip()
                if part:
                    args.append(part)
                cur = []
                i += 1
                continue
            else:
                cur.append(ch)
        i += 1
    last = "".join(cur).strip()
    if last:
        args.append(last)
    return args


def _split_statements_respecting_braces(code: str, lang: str = "js") -> list[str]:
    """Satrlarni `;`, `{` va `}` bo'yicha toza statementlarga ajratadi."""
    raw_lines = code.splitlines()
    statements: list[str] = []

    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped:
            statements.append("")
            continue

        # Comment-only line
        if stripped.startswith("//") or (lang == "php" and stripped.startswith("#")):
            statements.append(stripped)
            continue

        masked, placeholders, comment = _split_comments_and_mask(stripped, lang=lang)
        # Keep `for (...)` headers intact on one line
        if re.match(r"^(?:for|foreach)\s*\(", masked.strip()):
            unmasked = _unmask_strings(masked.strip(), placeholders, lang)
            # Check if opening brace is on the same line
            if unmasked.endswith("{") and not unmasked.endswith("};"):
                stmt = unmasked
                if comment:
                    stmt = f"{stmt} // {comment}"
                statements.append(stmt)
                continue
            # Handle trailing statements after `{` on same line
            if "{" in unmasked:
                idx = unmasked.find("{")
                head = unmasked[: idx + 1].strip()
                rest = unmasked[idx + 1 :].strip()
                statements.append(head)
                if rest:
                    if rest.endswith("}"):
                        inner = rest[:-1].strip()
                        if inner:
                            statements.append(inner + (f" // {comment}" if comment else ""))
                        statements.append("}")
                    else:
                        statements.append(rest + (f" // {comment}" if comment else ""))
                continue

        # Split around `}` and `{` and `;` outside parentheses
        parts: list[str] = []
        buf: list[str] = []
        paren_depth = 0
        bracket_depth = 0
        i = 0
        while i < len(masked):
            ch = masked[i]
            if ch == "(":
                paren_depth += 1
                buf.append(ch)
            elif ch == ")":
                paren_depth = max(0, paren_depth - 1)
                buf.append(ch)
            elif ch == "[":
                bracket_depth += 1
                buf.append(ch)
            elif ch == "]":
                bracket_depth = max(0, bracket_depth - 1)
                buf.append(ch)
            elif ch == "}" and paren_depth == 0 and bracket_depth == 0:
                left = "".join(buf).strip()
                # Check if this is part of an object literal / inline empty `{}`
                if left:
                    parts.append(left)
                parts.append("}")
                buf = []
            elif ch == "{" and paren_depth == 0 and bracket_depth == 0:
                left = "".join(buf).strip()
                # Distinguish dict/object literal assignment like `const obj = { a: 1 }`
                is_literal = bool(
                    re.search(r"(?:=|return|\(|\[|,|:)\s*$", left)
                    and not re.search(r"=>\s*$", left)
                )
                if is_literal:
                    # Capture matching `}`
                    depth = 1
                    j = i + 1
                    while j < len(masked) and depth > 0:
                        if masked[j] == "{":
                            depth += 1
                        elif masked[j] == "}":
                            depth -= 1
                        j += 1
                    if depth == 0:
                        buf.append(masked[i:j])
                        i = j
                        continue
                buf.append("{")
                parts.append("".join(buf).strip())
                buf = []
            elif ch == ";" and paren_depth == 0 and bracket_depth == 0:
                left = "".join(buf).strip()
                if left:
                    parts.append(left)
                buf = []
            else:
                buf.append(ch)
            i += 1

        tail = "".join(buf).strip()
        if tail:
            parts.append(tail)

        # Merge `} else` / `} else if` / `} catch` / `} finally` / `} while`
        merged: list[str] = []
        idx = 0
        while idx < len(parts):
            cur = parts[idx]
            if cur == "}" and idx + 1 < len(parts) and re.match(
                r"^(else\b|catch\b|finally\b|while\b)", parts[idx + 1]
            ):
                merged.append(cur)
                idx += 1
                continue
            merged.append(cur)
            idx += 1

        for p_idx, part in enumerate(merged):
            restored = _unmask_strings(part, placeholders, lang)
            if comment and p_idx == len(merged) - 1:
                restored = f"{restored} // {comment}"
            statements.append(restored)

    return statements


def _find_matching_paren(s: str, open_idx: int) -> int:
    depth = 0
    in_quote: str | None = None
    i = open_idx
    while i < len(s):
        ch = s[i]
        if in_quote:
            if ch == "\\" and i + 1 < len(s):
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ("'", '"', "`"):
                in_quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def _strip_outer_parens(expr: str) -> str:
    s = expr.strip()
    while s.startswith("(") and _find_matching_paren(s, 0) == len(s) - 1:
        s = s[1:-1].strip()
    return s


def _convert_for_header(header: str, lang: str, imports: set[str]) -> str | None:
    """`for (...)` sarlavhasini Python `for ...:` ga aylantiradi."""
    # JS: for (const x of arr)
    m = re.match(r"^for\s*\(\s*(?:const|let|var)\s+(\w+)\s+of\s+(.+)\)$", header)
    if m:
        var, iterable = m.group(1), _convert_clike_expr(m.group(2), lang, imports)
        return f"for {var} in {iterable}:"

    # JS: for (const k in obj)
    m = re.match(r"^for\s*\(\s*(?:const|let|var)\s+(\w+)\s+in\s+(.+)\)$", header)
    if m:
        var, iterable = m.group(1), _convert_clike_expr(m.group(2), lang, imports)
        return f"for {var} in {iterable}:"

    # PHP: foreach ($arr as $k => $v) / foreach ($arr as $v)
    m = re.match(r"^foreach\s*\(\s*(.+?)\s+as\s+\$?(\w+)\s*=>\s*\$?(\w+)\s*\)$", header)
    if m:
        iterable = _convert_clike_expr(m.group(1), lang, imports)
        return f"for {m.group(2)}, {m.group(3)} in {iterable}.items():"
    m = re.match(r"^foreach\s*\(\s*(.+?)\s+as\s+\$?(\w+)\s*\)$", header)
    if m:
        iterable = _convert_clike_expr(m.group(1), lang, imports)
        return f"for {m.group(2)} in {iterable}:"

    # Java / C#: for (Type x : list) / foreach (var x in list)
    m = re.match(
        r"^(?:for|foreach)\s*\(\s*(?:final\s+)?(?:var|auto|[\w<>\[\],.?]+)\s+(\w+)\s*(?::|in)\s+(.+)\)$",
        header,
    )
    if m:
        iterable = _convert_clike_expr(m.group(2), lang, imports)
        return f"for {m.group(1)} in {iterable}:"

    # Classic C-style: for (let i = 0; i < n; i++)
    m = re.match(r"^for\s*\(\s*([^;]+);([^;]+);([^)]+)\)$", header)
    if m:
        init, cond, step = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        if lang == "php":
            init = init.replace("$", "")
            cond = cond.replace("$", "")
            step = step.replace("$", "")
        mi = re.match(
            r"^(?:(?:const|let|var|int|long|size_t|unsigned|double|float|auto)\s+)*(\w+)\s*=\s*(.+)$",
            init,
        )
        mc = re.match(r"^(\w+)\s*(<=|<|>=|>)\s*(.+)$", cond)
        if mi and mc and mi.group(1) == mc.group(1):
            var = mi.group(1)
            start_expr = _convert_clike_expr(mi.group(2), lang, imports)
            op = mc.group(2)
            end_expr = _convert_clike_expr(mc.group(3), lang, imports)

            # Determine step
            step_val = "1"
            if re.match(rf"^({var}\s*\+\+|\+\+\s*{var}|{var}\s*\+=\s*1)$", step):
                step_val = "1"
            elif re.match(rf"^({var}\s*--|--\s*{var}|{var}\s*-=\s*1)$", step):
                step_val = "-1"
            else:
                ms = re.match(rf"^{var}\s*(\+|-)=\s*(.+)$", step)
                if ms:
                    sign = "" if ms.group(1) == "+" else "-"
                    step_val = sign + _convert_clike_expr(ms.group(2), lang, imports)
                else:
                    step_val = "1"

            if op == "<=":
                end_expr = f"{end_expr} + 1"
            elif op == ">=":
                end_expr = f"{end_expr} - 1"

            if step_val == "1":
                if start_expr == "0":
                    return f"for {var} in range({end_expr}):"
                return f"for {var} in range({start_expr}, {end_expr}):"
            return f"for {var} in range({start_expr}, {end_expr}, {step_val}):"

    return None


def _convert_clike_expr(expr: str, lang: str, imports: set[str]) -> str:
    """Ifodani (satr ichini buzmasdan) Python ko'rinishiga aylantiradi."""
    masked, placeholders, _ = _split_comments_and_mask(expr.strip(), lang=lang)
    s = masked

    # PHP specifics
    if lang == "php":
        s = re.sub(r"\$([a-zA-Z_]\w*)", r"\1", s)
        s = s.replace("->", ".")
        s = re.sub(r"\barray\s*\(", "[", s)
        # Convert array(...) closing paren only if simple
        if "array(" in masked:
            s = re.sub(r"\)\s*$", "]", s)
        s = s.replace("=>", ":")
        s = re.sub(r"\bcount\s*\(", "len(", s)
        s = re.sub(r"\bstrlen\s*\(", "len(", s)
        s = re.sub(r"\bstrtoupper\s*\(", "str.upper(", s)
        s = re.sub(r"\bstrtolower\s*\(", "str.lower(", s)
        s = re.sub(r"\btrim\s*\(", "str.strip(", s)

    # C++ specifics
    if lang == "cpp":
        s = s.replace("std::", "")
        s = re.sub(r"\bnullptr\b|\bNULL\b", "None", s)
        s = re.sub(r"\bstatic_cast<[^>]+>\s*\(([^)]+)\)", r"\1", s)

    # Java specifics
    if lang == "java":
        s = re.sub(r"\bnew\s+ArrayList\s*<[^>]*>\s*\(\s*\)", "[]", s)
        s = re.sub(r"\bnew\s+HashMap\s*<[^>]*>\s*\(\s*\)", "{}", s)
        s = re.sub(r"\bnew\s+HashSet\s*<[^>]*>\s*\(\s*\)", "set()", s)
        s = re.sub(r"(\w+)\.add\s*\(", r"\1.append(", s)
        s = re.sub(r"(\w+)\.size\s*\(\s*\)", r"len(\1)", s)
        s = re.sub(r"(\w+)\.length\s*\(\s*\)", r"len(\1)", s)
        s = re.sub(r"(\w+)\.equals\s*\(([^)]+)\)", r"\1 == \2", s)
        s = re.sub(r"(\w+)\.contains\s*\(([^)]+)\)", r"\2 in \1", s)
        s = re.sub(r"(\w+)\.isEmpty\s*\(\s*\)", r"len(\1) == 0", s)
        s = re.sub(r"\bInteger\.parseInt\s*\(", "int(", s)
        s = re.sub(r"\bDouble\.parseDouble\s*\(", "float(", s)
        s = re.sub(r"\bString\.valueOf\s*\(", "str(", s)

    # C# specifics
    if lang == "csharp":
        s = re.sub(r"\bnew\s+List\s*<[^>]*>\s*\(\s*\)", "[]", s)
        s = re.sub(r"\bnew\s+Dictionary\s*<[^>]*>\s*\(\s*\)", "{}", s)
        s = re.sub(r"(\w+)\.Add\s*\(", r"\1.append(", s)
        s = re.sub(r"(\w+)\.Count\b", r"len(\1)", s)
        s = re.sub(r"(\w+)\.Length\b", r"len(\1)", s)
        s = re.sub(r"\.ToUpper\s*\(\s*\)", ".upper()", s)
        s = re.sub(r"\.ToLower\s*\(\s*\)", ".lower()", s)
        s = re.sub(r"\.Trim\s*\(\s*\)", ".strip()", s)
        s = re.sub(r"\.StartsWith\s*\(", ".startswith(", s)
        s = re.sub(r"\.EndsWith\s*\(", ".endswith(", s)
        s = re.sub(r"(\w+)\.Contains\s*\(([^)]+)\)", r"\2 in \1", s)
        s = re.sub(r"\bint\.Parse\s*\(", "int(", s)
        s = re.sub(r"\bdouble\.Parse\s*\(", "float(", s)
        s = re.sub(r"\bConvert\.ToString\s*\(", "str(", s)
        s = re.sub(r"\bConvert\.ToInt32\s*\(", "int(", s)

    # JavaScript specifics
    if lang == "js":
        # Array .map / .filter with single-expression arrow
        def _conv_map(m: re.Match[str]) -> str:
            arr, param, body = m.group(1), m.group(2), m.group(3).strip()
            body_py = _convert_clike_expr(body, "js", imports)
            return f"[{body_py} for {param} in {arr}]"

        def _conv_filter(m: re.Match[str]) -> str:
            arr, param, body = m.group(1), m.group(2), m.group(3).strip()
            body_py = _convert_clike_expr(body, "js", imports)
            return f"[{param} for {param} in {arr} if {body_py}]"

        s = re.sub(
            r"(\b[\w.]+)\.map\s*\(\s*\(?(\w+)\)?\s*=>\s*([^)]+)\)",
            _conv_map,
            s,
        )
        s = re.sub(
            r"(\b[\w.]+)\.filter\s*\(\s*\(?(\w+)\)?\s*=>\s*([^)]+)\)",
            _conv_filter,
            s,
        )

        # Inline arrow lambda: (a, b) => a + b  or  x => x * 2
        s = re.sub(
            r"(?<![.\w])\(\s*([a-zA-Z_][\w\s,=*]*|)\s*\)\s*=>\s*(.+)$",
            lambda m: f"lambda {m.group(1).strip()}: {m.group(2).strip()}"
            if not m.group(2).strip().startswith("{")
            else m.group(0),
            s,
        )
        s = re.sub(
            r"(?<![.\w(])([a-zA-Z_]\w*)\s*=>\s*(?!\{)(.+)$",
            lambda m: f"lambda {m.group(1)}: {m.group(2).strip()}",
            s,
        )

        s = re.sub(r"\bconsole\.(?:log|error|warn|info|debug)\s*\(", "print(", s)
        s = re.sub(r"\bArray\.isArray\s*\(([^)]+)\)", r"isinstance(\1, list)", s)
        s = re.sub(r"\bObject\.keys\s*\(([^)]+)\)", r"list(\1.keys())", s)
        s = re.sub(r"\bObject\.values\s*\(([^)]+)\)", r"list(\1.values())", s)
        s = re.sub(r"\bObject\.entries\s*\(([^)]+)\)", r"list(\1.items())", s)
        s = re.sub(r"\bJSON\.stringify\s*\(", "json.dumps(", s)
        s = re.sub(r"\bJSON\.parse\s*\(", "json.loads(", s)
        if "json." in s:
            imports.add("json")

        s = re.sub(r"\bparseInt\s*\(", "int(", s)
        s = re.sub(r"\bparseFloat\s*\(", "float(", s)
        s = re.sub(r"\bNumber\s*\(", "float(", s)
        s = re.sub(r"\bString\s*\(", "str(", s)
        s = re.sub(r"\bBoolean\s*\(", "bool(", s)
        s = re.sub(r"\btypeof\s+([\w.]+)", r"type(\1).__name__", s)

        s = re.sub(r"\bnew\s+Map\s*\(\s*\)", "{}", s)
        s = re.sub(r"\bnew\s+Set\s*\(\s*\)", "set()", s)
        s = re.sub(r"\bnew\s+Array\s*\(\s*\)", "[]", s)
        s = re.sub(r"\bnew\s+Error\s*\(", "Exception(", s)
        s = re.sub(r"\bnew\s+([A-Z]\w*)\s*\(", r"\1(", s)

        s = re.sub(r"([\w.]+)\.join\s*\(([^)]*)\)", lambda m: f"{m.group(2) or '\"\"'}.join({m.group(1)})", s)
        s = re.sub(r"([\w.]+)\.includes\s*\(([^)]+)\)", r"\2 in \1", s)
        s = re.sub(r"\.push\s*\(", ".append(", s)
        s = re.sub(r"\.toUpperCase\s*\(\s*\)", ".upper()", s)
        s = re.sub(r"\.toLowerCase\s*\(\s*\)", ".lower()", s)
        s = re.sub(r"\.trimStart\s*\(\s*\)", ".lstrip()", s)
        s = re.sub(r"\.trimEnd\s*\(\s*\)", ".rstrip()", s)
        s = re.sub(r"\.trim\s*\(\s*\)", ".strip()", s)
        s = re.sub(r"\.startsWith\s*\(", ".startswith(", s)
        s = re.sub(r"\.endsWith\s*\(", ".endswith(", s)
        s = re.sub(r"\b([\w.]+)\.length\b", r"len(\1)", s)
        s = re.sub(r"\bundefined\b", "None", s)

    # Common Math conversions
    if "Math." in s:
        s = re.sub(r"\bMath\.abs\s*\(", "abs(", s)
        s = re.sub(r"\bMath\.max\s*\(", "max(", s)
        s = re.sub(r"\bMath\.min\s*\(", "min(", s)
        s = re.sub(r"\bMath\.round\s*\(", "round(", s)
        s = re.sub(r"\bMath\.pow\s*\(", "pow(", s)
        s = re.sub(r"\bMath\.random\s*\(\s*\)", "random.random()", s)
        if "random.random()" in s:
            imports.add("random")
        s = re.sub(r"\bMath\.PI\b", "math.pi", s)
        s = re.sub(r"\bMath\.E\b", "math.e", s)
        s = re.sub(r"\bMath\.(\w+)", r"math.\1", s)
        if "math." in s:
            imports.add("math")

    # JavaScript / Java / C# `this`
    s = re.sub(r"\bthis\.", "self.", s)
    s = re.sub(r"\bthis\b", "self", s)
    s = re.sub(r"\bsuper\s*\(", "super().__init__(", s)

    # Equality & boolean operators
    s = s.replace("===", "==").replace("!==", "!=")
    s = re.sub(r"\s*&&\s*", " and ", s)
    s = re.sub(r"\s*\|\|\s*", " or ", s)

    # Unary `!expr` (avoid `!=`)
    s = re.sub(r"(?<![=!<>])!\s*(?!=)", "not ", s)

    # Literals
    s = re.sub(r"\btrue\b", "True", s)
    s = re.sub(r"\bfalse\b", "False", s)
    s = re.sub(r"\bnull\b", "None", s)

    # Increment / decrement as standalone or simple statement
    s = re.sub(r"\b([\w.]+)\s*\+\+", r"\1 += 1", s)
    s = re.sub(r"\b([\w.]+)\s*--", r"\1 -= 1", s)
    s = re.sub(r"\+\+\s*([\w.]+)", r"\1 += 1", s)
    s = re.sub(r"--\s*([\w.]+)", r"\1 -= 1", s)

    # Simple ternary: cond ? a : b  ->  a if cond else b
    if "?" in s and ":" in s and not s.strip().startswith("lambda "):
        tm = re.match(r"^([^?]+?)\s*\?\s*([^:]+?)\s*:\s*(.+)$", s.strip())
        if tm and "?" not in tm.group(2) and "?" not in tm.group(3):
            cond_p, a_p, b_p = tm.group(1).strip(), tm.group(2).strip(), tm.group(3).strip()
            s = f"{a_p} if {cond_p} else {b_p}"

    # C# interpolated strings
    if lang == "csharp":
        placeholders = [_convert_csharp_interpolated(p) for p in placeholders]

    return _unmask_strings(s, placeholders, lang)


def _format_method_params(params_raw: str, lang: str, in_class: bool, is_static: bool = False) -> str:
    params = _split_top_level_args(params_raw)
    cleaned: list[str] = []
    for p in params:
        p = p.strip()
        if not p:
            continue
        if lang == "php":
            p = p.replace("$", "")
            p = re.sub(r"^(?:\??(?:int|float|string|bool|array|object|mixed|callable))\s+", "", p)
        elif lang in ("cpp", "java", "csharp"):
            # Strip types like `int x` or `const std::string& name`
            m_def = re.match(r"^.+?\b(\w+)\s*=\s*(.+)$", p)
            if m_def:
                p = f"{m_def.group(1)}={_convert_clike_expr(m_def.group(2), lang, set())}"
            else:
                m_arg = re.match(r"^.+?\b(\w+)\s*$", p)
                if m_arg:
                    p = m_arg.group(1)
        elif lang == "js":
            if "=" in p:
                k, v = p.split("=", 1)
                p = f"{k.strip()}={_convert_clike_expr(v.strip(), lang, set())}"
        cleaned.append(p)

    if in_class and not is_static:
        if not cleaned or cleaned[0] != "self":
            cleaned.insert(0, "self")
    return ", ".join(cleaned)


def clike_to_python(code: str, lang: str = "js") -> ConversionResult:
    """JS, C++, Java, PHP yoki C# kodini Python ga o'giradi."""
    notes: list[str] = []
    imports: set[str] = set()
    cleaned_code = code

    if lang == "php":
        cleaned_code = re.sub(r"<\?php\b", "", cleaned_code)
        cleaned_code = cleaned_code.replace("?>", "")

    cleaned_code = _strip_block_comments_to_markers(cleaned_code, lang=lang)
    statements = _split_statements_respecting_braces(cleaned_code, lang=lang)

    output_lines: list[str] = []
    indent = 0
    # Track block kind on stack: "class", "func", "other", "skip"
    block_stack: list[str] = []
    block_has_body: list[bool] = []
    has_main_def = False

    def _mark_body() -> None:
        if block_has_body:
            block_has_body[-1] = True

    def _emit(line: str, extra_indent: int = 0) -> None:
        pad = "    " * max(0, indent + extra_indent)
        output_lines.append(f"{pad}{line}" if line else "")

    def _in_class() -> bool:
        return bool(block_stack and block_stack[-1] == "class")

    for raw_stmt in statements:
        stmt = raw_stmt.strip()
        if not stmt:
            output_lines.append("")
            continue

        # Comment extraction
        masked, placeholders, comment = _split_comments_and_mask(stmt, lang=lang)
        body = _unmask_strings(masked.strip(), placeholders, lang)

        # Pure comment line
        if not body and comment:
            _emit(f"# {comment}")
            continue
        if body.startswith("//"):
            _emit(f"# {body[2:].strip()}")
            continue
        if lang == "php" and body.startswith("#"):
            _emit(f"# {body[1:].strip()}")
            continue

        # Closing brace
        if body == "}":
            if block_stack:
                kind = block_stack.pop()
                has_b = block_has_body.pop()
                if kind == "skip":
                    continue
                if not has_b:
                    _emit("pass")
                indent = max(0, indent - 1)
            continue

        # Strip JS export prefix
        if lang == "js":
            body = re.sub(r"^export\s+default\s+", "", body)
            body = re.sub(r"^export\s+", "", body)

        # Imports / includes / using / package
        if lang == "cpp":
            if body.startswith("#include"):
                if "cmath" in body or "math.h" in body:
                    imports.add("math")
                else:
                    _emit(f"# {body}")
                continue
            if re.match(r"^using\s+namespace\s+", body):
                continue

        if lang == "java":
            if re.match(r"^(package|import)\s+", body):
                _emit(f"# {body}")
                continue

        if lang == "csharp":
            if re.match(r"^using\s+[\w.]+$", body):
                _emit(f"# {body}")
                continue
            if re.match(r"^namespace\s+[\w.]+\s*\{$", body):
                block_stack.append("skip")
                block_has_body.append(True)
                continue

        if lang == "js":
            m_imp = re.match(r"^import\s+\{([^}]+)\}\s+from\s+['\"]([^'\"]+)['\"]$", body)
            if m_imp:
                names = m_imp.group(1).strip()
                mod = m_imp.group(2).strip().lstrip("./")
                _emit(f"from {mod} import {names}")
                continue
            m_imp2 = re.match(r"^import\s+(\w+)\s+from\s+['\"]([^'\"]+)['\"]$", body)
            if m_imp2:
                _emit(f"import {m_imp2.group(2).strip().lstrip('./')} as {m_imp2.group(1)}")
                continue
            m_req = re.match(r"^(?:const|let|var)\s+(\w+)\s*=\s*require\s*\(\s*['\"]([^'\"]+)['\"]\s*\)$", body)
            if m_req:
                _emit(f"import {m_req.group(2).strip().lstrip('./')} as {m_req.group(1)}")
                continue

        # Strip Java/C#/PHP modifiers at start of declarations
        modifiers_re = r"^(?:(?:public|private|protected|static|final|abstract|override|virtual|readonly)\s+)+"
        is_static = bool(re.match(r"^(?:(?:public|private|protected)\s+)*static\s+", body))
        clean_mod = re.sub(modifiers_re, "", body) if lang in ("java", "csharp", "php", "js") else body

        comment_suffix = f"  # {comment}" if comment else ""

        # Block opener: ends with `{`
        if body.endswith("{"):
            header = body[:-1].strip()
            header_nomod = clean_mod[:-1].strip()

            # Class definition
            m_cls = re.match(
                r"^class\s+(\w+)(?:\s+(?:extends|implements|:)\s*([\w, <>]+))?$",
                header_nomod,
            )
            if m_cls:
                _mark_body()
                cls_name = m_cls.group(1)
                base = m_cls.group(2)
                if base:
                    base_clean = base.split(",")[0].strip().split()[0]
                    _emit(f"class {cls_name}({base_clean}):{comment_suffix}")
                else:
                    _emit(f"class {cls_name}:{comment_suffix}")
                block_stack.append("class")
                block_has_body.append(False)
                indent += 1
                continue

            # JS / PHP function
            m_fn = re.match(r"^(async\s+)?function\s+(\w+)\s*\((.*)\)$", header_nomod)
            if m_fn:
                _mark_body()
                async_kw = "async " if m_fn.group(1) else ""
                params = _format_method_params(m_fn.group(3), lang, in_class=False)
                _emit(f"{async_kw}def {m_fn.group(2)}({params}):{comment_suffix}")
                block_stack.append("func")
                block_has_body.append(False)
                indent += 1
                continue

            # JS arrow function block: const add = (a, b) => {
            if lang == "js":
                m_arrow = re.match(
                    r"^(?:const|let|var)?\s*(\w+)\s*=\s*(async\s+)?(?:\(([a-zA-Z_][\w\s,=*]*|)\)|([a-zA-Z_]\w*))\s*=>$",
                    header,
                )
                if m_arrow:
                    _mark_body()
                    async_kw = "async " if m_arrow.group(2) else ""
                    raw_params = m_arrow.group(3) if m_arrow.group(3) is not None else (m_arrow.group(4) or "")
                    params = _format_method_params(raw_params, lang, in_class=False)
                    _emit(f"{async_kw}def {m_arrow.group(1)}({params}):{comment_suffix}")
                    block_stack.append("func")
                    block_has_body.append(False)
                    indent += 1
                    continue

            # JS constructor / PHP __construct / Java & C# constructor
            if _in_class():
                if re.match(r"^constructor\s*\((.*)\)$", header_nomod):
                    _mark_body()
                    params_raw = re.match(r"^constructor\s*\((.*)\)$", header_nomod).group(1)
                    params = _format_method_params(params_raw, lang, in_class=True)
                    _emit(f"def __init__({params}):{comment_suffix}")
                    block_stack.append("func")
                    block_has_body.append(False)
                    indent += 1
                    continue

                # Class method
                m_method = re.match(
                    r"^(?:async\s+)?(?:[\w<>\[\],.*&]+\s+)?(\w+)\s*\((.*)\)$",
                    header_nomod,
                )
                if m_method and m_method.group(1) not in (
                    "if", "for", "while", "switch", "catch", "foreach",
                ):
                    _mark_body()
                    if is_static:
                        _emit("@staticmethod")
                    params = _format_method_params(
                        m_method.group(2), lang, in_class=True, is_static=is_static
                    )
                    _emit(f"def {m_method.group(1)}({params}):{comment_suffix}")
                    block_stack.append("func")
                    block_has_body.append(False)
                    indent += 1
                    continue

            # C++ / Java / C# function definition (including main)
            if lang in ("cpp", "java", "csharp"):
                m_cfn = re.match(
                    r"^(?:async\s+)?(?:[\w<>\[\],.*&:]+\s+)+(\w+)\s*\((.*)\)$",
                    header_nomod,
                )
                if m_cfn and m_cfn.group(1) not in ("if", "for", "while", "switch", "catch", "foreach"):
                    _mark_body()
                    fn_name = m_cfn.group(1)
                    if fn_name == "main" and lang == "java":
                        fn_name = "main"
                        params = ""
                        has_main_def = True
                    elif fn_name == "main" and lang in ("cpp", "csharp"):
                        params = ""
                        has_main_def = True
                    else:
                        params = _format_method_params(m_cfn.group(2), lang, in_class=False)
                    _emit(f"def {fn_name}({params}):{comment_suffix}")
                    block_stack.append("func")
                    block_has_body.append(False)
                    indent += 1
                    continue

            # Control flow: if / else if / else / while / try / catch / finally / switch / for
            m_if = re.match(r"^if\s*\((.+)\)$", header)
            if m_if:
                _mark_body()
                cond = _convert_clike_expr(_strip_outer_parens(m_if.group(1)), lang, imports)
                _emit(f"if {cond}:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            m_elif = re.match(r"^(?:else\s+if|elseif)\s*\((.+)\)$", header)
            if m_elif:
                _mark_body()
                cond = _convert_clike_expr(_strip_outer_parens(m_elif.group(1)), lang, imports)
                _emit(f"elif {cond}:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            if header == "else":
                _mark_body()
                _emit(f"else:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            m_while = re.match(r"^while\s*\((.+)\)$", header)
            if m_while:
                _mark_body()
                cond = _convert_clike_expr(_strip_outer_parens(m_while.group(1)), lang, imports)
                _emit(f"while {cond}:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            if header == "try":
                _mark_body()
                _emit(f"try:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            m_catch = re.match(r"^catch\s*(?:\(([^)]*)\))?$", header)
            if m_catch:
                _mark_body()
                exc_raw = (m_catch.group(1) or "").strip()
                if exc_raw:
                    exc_var = exc_raw.replace("$", "").split()[-1]
                    _emit(f"except Exception as {exc_var}:{comment_suffix}")
                else:
                    _emit(f"except Exception:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            if header == "finally":
                _mark_body()
                _emit(f"finally:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            m_switch = re.match(r"^switch\s*\((.+)\)$", header)
            if m_switch:
                _mark_body()
                expr = _convert_clike_expr(_strip_outer_parens(m_switch.group(1)), lang, imports)
                _emit(f"match {expr}:{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            for_py = _convert_for_header(header, lang, imports)
            if for_py:
                _mark_body()
                _emit(f"{for_py}{comment_suffix}")
                block_stack.append("other")
                block_has_body.append(False)
                indent += 1
                continue

            # Fallback block opener
            _mark_body()
            _emit(f"# TODO: {_convert_clike_expr(header, lang, imports)}{comment_suffix}")
            _emit("if True:")
            block_stack.append("other")
            block_has_body.append(False)
            indent += 1
            continue

        # Switch case labels
        m_case = re.match(r"^case\s+(.+):$", body)
        if m_case:
            _mark_body()
            _emit(f"case {_convert_clike_expr(m_case.group(1), lang, imports)}:{comment_suffix}")
            continue
        if body == "default:":
            _mark_body()
            _emit(f"case _:{comment_suffix}")
            continue

        # Regular single-line statements
        _mark_body()

        # Skip `break` inside switch? Keep as general `break`.
        if body in ("break", "continue", "pass"):
            _emit(f"{body}{comment_suffix}")
            continue

        if body == "return":
            _emit(f"return{comment_suffix}")
            continue

        if body.startswith("return "):
            expr_py = _convert_clike_expr(body[7:].strip(), lang, imports)
            _emit(f"return {expr_py}{comment_suffix}")
            continue

        if body.startswith("throw "):
            exc_py = _convert_clike_expr(body[6:].strip(), lang, imports)
            _emit(f"raise {exc_py}{comment_suffix}")
            continue

        # C++ cout / cin
        if lang == "cpp":
            if re.match(r"^(?:std::)?cout\s*<<", body):
                parts = [p.strip() for p in re.split(r"<<", body)[1:]]
                parts = [p for p in parts if p not in ("endl", "std::endl", '"\\n"', "'\\n'")]
                conv = ", ".join(_convert_clike_expr(p, lang, imports) for p in parts)
                _emit(f"print({conv}){comment_suffix}")
                continue
            m_cin = re.match(r"^(?:std::)?cin\s*>>\s*(\w+)$", body)
            if m_cin:
                _emit(f"{m_cin.group(1)} = input(){comment_suffix}")
                continue

        # Java System.out.println / print
        if lang == "java":
            m_jp = re.match(r"^System\.out\.println\s*\((.*)\)$", body)
            if m_jp:
                _emit(f"print({_convert_clike_expr(m_jp.group(1), lang, imports)}){comment_suffix}")
                continue
            m_jp2 = re.match(r"^System\.out\.print\s*\((.*)\)$", body)
            if m_jp2:
                _emit(f"print({_convert_clike_expr(m_jp2.group(1), lang, imports)}, end=\"\"){comment_suffix}")
                continue

        # C# Console.WriteLine / Write
        if lang == "csharp":
            m_cp = re.match(r"^Console\.WriteLine\s*\((.*)\)$", body)
            if m_cp:
                _emit(f"print({_convert_clike_expr(m_cp.group(1), lang, imports)}){comment_suffix}")
                continue
            m_cp2 = re.match(r"^Console\.Write\s*\((.*)\)$", body)
            if m_cp2:
                _emit(f"print({_convert_clike_expr(m_cp2.group(1), lang, imports)}, end=\"\"){comment_suffix}")
                continue

        # PHP echo
        if lang == "php":
            m_echo = re.match(r"^echo\s+(.+)$", body)
            if m_echo:
                parts = [p.strip() for p in m_echo.group(1).split(" . ")]
                conv = ", ".join(_convert_clike_expr(p, lang, imports) for p in parts)
                _emit(f"print({conv}){comment_suffix}")
                continue

        # JS variable declaration: const/let/var x = ...
        if lang == "js":
            # Destructuring: const { a, b } = obj
            m_destr_obj = re.match(r"^(?:const|let|var)\s+\{([^}]+)\}\s*=\s*(.+)$", body)
            if m_destr_obj:
                keys = [k.strip() for k in m_destr_obj.group(1).split(",") if k.strip()]
                obj_expr = _convert_clike_expr(m_destr_obj.group(2), lang, imports)
                for k in keys:
                    _emit(f'{k} = {obj_expr}.get("{k}")')
                continue

            m_destr_arr = re.match(r"^(?:const|let|var)\s+\[([^\]]+)\]\s*=\s*(.+)$", body)
            if m_destr_arr:
                vars_str = m_destr_arr.group(1).strip()
                arr_expr = _convert_clike_expr(m_destr_arr.group(2), lang, imports)
                _emit(f"{vars_str} = {arr_expr}{comment_suffix}")
                continue

            m_decl = re.match(r"^(?:const|let|var)\s+([a-zA-Z_]\w*)\s*=\s*(.+)$", body)
            if m_decl:
                name, val = m_decl.group(1), m_decl.group(2).strip()
                # Arrow function on single line (strict param list to avoid matching arr.map(x => ...))
                m_la = re.match(r"^(?:\(([a-zA-Z_][\w\s,=*]*|)\)|([a-zA-Z_]\w*))\s*=>\s*(.+)$", val)
                if m_la and not m_la.group(3).strip().startswith("{"):
                    params = (m_la.group(1) if m_la.group(1) is not None else (m_la.group(2) or "")).strip()
                    lbody = _convert_clike_expr(m_la.group(3).strip(), lang, imports)
                    _emit(f"{name} = lambda {params}: {lbody}{comment_suffix}")
                else:
                    _emit(f"{name} = {_convert_clike_expr(val, lang, imports)}{comment_suffix}")
                continue

            m_uninit = re.match(r"^(?:let|var)\s+([a-zA-Z_]\w*)$", body)
            if m_uninit:
                _emit(f"{m_uninit.group(1)} = None{comment_suffix}")
                continue

        # Typed variable declaration in C++ / Java / C#
        if lang in ("cpp", "java", "csharp"):
            m_tdecl = re.match(
                r"^(?:const\s+)?(?:var|auto|int|long|short|float|double|decimal|bool|boolean|char|string|String|size_t|List<[^>]+>|ArrayList<[^>]+>|Dictionary<[^>]+>|HashMap<[^>]+>|vector<[^>]+>|[\w<>]+\[\])\s+([a-zA-Z_]\w*)\s*=\s*(.+)$",
                clean_mod,
            )
            if m_tdecl:
                name, val = m_tdecl.group(1), _convert_clike_expr(m_tdecl.group(2), lang, imports)
                _emit(f"{name} = {val}{comment_suffix}")
                continue

            m_tuninit = re.match(
                r"^(?:int|long|float|double|bool|boolean|char|string|String)\s+([a-zA-Z_]\w*)$",
                clean_mod,
            )
            if m_tuninit:
                _emit(f"{m_tuninit.group(1)} = None{comment_suffix}")
                continue

        # Generic expression / assignment
        _emit(f"{_convert_clike_expr(body, lang, imports)}{comment_suffix}")

    # Close any unclosed blocks
    while block_stack:
        kind = block_stack.pop()
        has_b = block_has_body.pop()
        if kind != "skip":
            if not has_b:
                _emit("pass")
            indent = max(0, indent - 1)

    header_imports = [f"import {mod}" for mod in sorted(imports)]
    if header_imports:
        output_lines = header_imports + [""] + output_lines

    if has_main_def:
        output_lines.extend(["", "", 'if __name__ == "__main__":', "    main()"])

    # Collapse excessive blank lines
    final_lines: list[str] = []
    blank_count = 0
    for ln in output_lines:
        if ln == "":
            blank_count += 1
            if blank_count <= 2:
                final_lines.append(ln)
        else:
            blank_count = 0
            final_lines.append(ln)

    result = "\n".join(final_lines).strip()
    notes.append("Oflayn konverter ishlatildi — murakkab kutubxona chaqiruvlarini qo'lda tekshirib ko'ring.")
    return ConversionResult(source_lang=lang, target_lang="python", code=result, notes=notes)


# ---------------------------------------------------------------------------
# Python AST -> JS / C++ / Java / PHP / C#
# ---------------------------------------------------------------------------

class _PyAstEmitter:
    def __init__(self, target: str):
        self.target = target
        self.lines: list[str] = []
        self.indent = 0
        self.notes: list[str] = []
        self.declared_vars: list[set[str]] = [set()]

    def _emit(self, text: str) -> None:
        pad = "    " * self.indent
        self.lines.append(f"{pad}{text}" if text else "")

    def _var(self, name: str) -> str:
        if name == "self":
            return "$this" if self.target == "php" else "this"
        if self.target == "php":
            return f"${name}"
        return name

    def _is_declared(self, name: str) -> bool:
        return any(name in scope for scope in self.declared_vars)

    def _declare(self, name: str) -> None:
        self.declared_vars[-1].add(name)

    def _semi(self) -> str:
        return ";"

    def emit_module(self, tree: ast.Module) -> str:
        if self.target == "php":
            self._emit("<?php")
            self._emit("")
        for stmt in tree.body:
            self.emit_stmt(stmt)
        if self.target == "php":
            self._emit("")
            self._emit("?>")
        return "\n".join(self.lines).strip()

    def _emit_block(self, stmts: list[ast.stmt], new_scope: bool = False) -> None:
        if new_scope:
            self.declared_vars.append(set())
        self.indent += 1
        for s in stmts:
            self.emit_stmt(s)
        self.indent -= 1
        if new_scope:
            self.declared_vars.pop()

    def emit_stmt(self, stmt: ast.stmt) -> None:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if self.target == "js":
                    local = alias.asname or alias.name
                    self._emit(f'// import {local} from "{alias.name}";')
                elif self.target == "cpp":
                    self._emit(f"// #include <{alias.name}>")
                elif self.target == "java":
                    self._emit(f"// import {alias.name};")
                elif self.target == "csharp":
                    self._emit(f"// using {alias.name};")
                elif self.target == "php":
                    self._emit(f"// require_once '{alias.name}.php';")
            return

        if isinstance(stmt, ast.ImportFrom):
            mod = stmt.module or ""
            names = ", ".join(a.name for a in stmt.names)
            self._emit(f"// from {mod} import {names}")
            return

        if isinstance(stmt, ast.Pass):
            self._emit("// pass")
            return

        if isinstance(stmt, ast.Break):
            self._emit("break;")
            return

        if isinstance(stmt, ast.Continue):
            self._emit("continue;")
            return

        if isinstance(stmt, ast.Return):
            if stmt.value is None:
                self._emit("return;")
            else:
                self._emit(f"return {self.emit_expr(stmt.value)};")
            return

        if isinstance(stmt, ast.Raise):
            exc = self.emit_expr(stmt.exc) if stmt.exc else '"Error"'
            if self.target == "js":
                self._emit(f"throw {exc};")
            elif self.target == "php":
                self._emit(f"throw {exc};")
            else:
                self._emit(f"throw {exc};")
            return

        if isinstance(stmt, ast.Expr):
            # Ignore module/function docstring comments cleanly
            if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                for ln in stmt.value.value.strip().splitlines():
                    self._emit(f"// {ln}")
                return
            self._emit(f"{self.emit_expr(stmt.value)};")
            return

        if isinstance(stmt, ast.Assign):
            val = self.emit_expr(stmt.value)
            target = stmt.targets[0]
            if isinstance(target, ast.Name):
                name = target.id
                if self.target == "js" and not self._is_declared(name):
                    self._declare(name)
                    self._emit(f"let {name} = {val};")
                elif self.target == "cpp" and not self._is_declared(name):
                    self._declare(name)
                    self._emit(f"auto {name} = {val};")
                elif self.target == "java" and not self._is_declared(name):
                    self._declare(name)
                    jtype = self._infer_java_type(stmt.value)
                    self._emit(f"{jtype} {name} = {val};")
                elif self.target == "csharp" and not self._is_declared(name):
                    self._declare(name)
                    self._emit(f"var {name} = {val};")
                else:
                    self._emit(f"{self._var(name)} = {val};")
            elif isinstance(target, (ast.Tuple, ast.List)) and self.target == "js":
                vars_str = ", ".join(self.emit_expr(e) for e in target.elts)
                self._emit(f"let [{vars_str}] = {val};")
            else:
                self._emit(f"{self.emit_expr(target)} = {val};")
            return

        if isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name):
                name = stmt.target.id
                val = self.emit_expr(stmt.value)
                self._declare(name)
                if self.target == "js":
                    self._emit(f"let {name} = {val};")
                elif self.target == "cpp":
                    self._emit(f"auto {name} = {val};")
                elif self.target == "java":
                    self._emit(f"{self._infer_java_type(stmt.value)} {name} = {val};")
                elif self.target == "csharp":
                    self._emit(f"var {name} = {val};")
                else:
                    self._emit(f"{self._var(name)} = {val};")
                return

        if isinstance(stmt, ast.AugAssign):
            op = self._bin_op(stmt.op)
            if op == "//":
                lhs = self.emit_expr(stmt.target)
                rhs = self.emit_expr(stmt.value)
                if self.target == "js":
                    self._emit(f"{lhs} = Math.floor({lhs} / {rhs});")
                else:
                    self._emit(f"{lhs} = (int)({lhs} / {rhs});")
            else:
                self._emit(f"{self.emit_expr(stmt.target)} {op}= {self.emit_expr(stmt.value)};")
            return

        if isinstance(stmt, ast.If):
            self._emit_if(stmt, is_elif=False)
            return

        if isinstance(stmt, ast.While):
            self._emit(f"while ({self.emit_expr(stmt.test)}) {{")
            self._emit_block(stmt.body)
            self._emit("}")
            return

        if isinstance(stmt, ast.For):
            self._emit_for(stmt)
            return

        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._emit_func(stmt, in_class=False)
            return

        if isinstance(stmt, ast.ClassDef):
            self._emit_class(stmt)
            return

        if isinstance(stmt, ast.Try):
            self._emit("try {")
            self._emit_block(stmt.body)
            for handler in stmt.handlers:
                exc_name = handler.name or "e"
                if self.target == "js":
                    self._emit(f"}} catch ({exc_name}) {{")
                elif self.target == "php":
                    self._emit(f"}} catch (Exception ${exc_name}) {{")
                elif self.target == "cpp":
                    self._emit(f"}} catch (const std::exception& {exc_name}) {{")
                else:
                    self._emit(f"}} catch (Exception {exc_name}) {{")
                self._emit_block(handler.body)
            if stmt.finalbody:
                self._emit("} finally {")
                self._emit_block(stmt.finalbody)
            self._emit("}")
            return

        # Fallback for less common AST statements
        self._emit(f"// {ast.unparse(stmt)}")

    def _emit_if(self, stmt: ast.If, is_elif: bool) -> None:
        prefix = "} else if" if is_elif else "if"
        self._emit(f"{prefix} ({self.emit_expr(stmt.test)}) {{")
        self._emit_block(stmt.body)
        if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
            self._emit_if(stmt.orelse[0], is_elif=True)
        elif stmt.orelse:
            self._emit("} else {")
            self._emit_block(stmt.orelse)
            self._emit("}")
        else:
            self._emit("}")

    def _emit_for(self, stmt: ast.For) -> None:
        var = self.emit_expr(stmt.target)
        # Detect range(...)
        if (
            isinstance(stmt.iter, ast.Call)
            and isinstance(stmt.iter.func, ast.Name)
            and stmt.iter.func.id == "range"
        ):
            args = stmt.iter.args
            start, stop, step = "0", "0", "1"
            if len(args) == 1:
                stop = self.emit_expr(args[0])
            elif len(args) == 2:
                start, stop = self.emit_expr(args[0]), self.emit_expr(args[1])
            elif len(args) >= 3:
                start, stop, step = (
                    self.emit_expr(args[0]),
                    self.emit_expr(args[1]),
                    self.emit_expr(args[2]),
                )

            neg = step.startswith("-")
            cmp_op = ">" if neg else "<"
            inc = (
                f"{var}++"
                if step == "1"
                else (f"{var}--" if step == "-1" else f"{var} += {step}")
            )
            if self.target == "js":
                decl = f"let {var}"
            elif self.target == "php":
                decl = f"{var}"
            elif self.target in ("cpp", "java"):
                decl = f"int {var}"
            else:  # csharp
                decl = f"int {var}"
            self._emit(f"for ({decl} = {start}; {var} {cmp_op} {stop}; {inc}) {{")
            self._emit_block(stmt.body)
            self._emit("}")
            return

        iterable = self.emit_expr(stmt.iter)
        if self.target == "js":
            self._emit(f"for (const {var} of {iterable}) {{")
        elif self.target == "php":
            self._emit(f"foreach ({iterable} as {var}) {{")
        elif self.target == "cpp":
            self._emit(f"for (const auto& {var} : {iterable}) {{")
        elif self.target == "java":
            self._emit(f"for (var {var} : {iterable}) {{")
        else:  # csharp
            self._emit(f"foreach (var {var} in {iterable}) {{")
        self._emit_block(stmt.body)
        self._emit("}")

    def _emit_func(
        self,
        stmt: ast.FunctionDef | ast.AsyncFunctionDef,
        in_class: bool,
        class_name: str = "",
    ) -> None:
        is_async = isinstance(stmt, ast.AsyncFunctionDef)
        is_static = any(
            isinstance(d, ast.Name) and d.id == "staticmethod" for d in stmt.decorator_list
        )
        args = [a.arg for a in stmt.args.args]
        if in_class and not is_static and args and args[0] == "self":
            args = args[1:]

        defaults = stmt.args.defaults
        params: list[str] = []
        default_offset = len(args) - len(defaults)
        for idx, arg in enumerate(args):
            p_name = f"${arg}" if self.target == "php" else arg
            if self.target in ("cpp", "java", "csharp"):
                p_name = f"auto {p_name}" if self.target == "cpp" else f"Object {p_name}" if self.target == "java" else f"dynamic {p_name}"
            if idx >= default_offset:
                def_val = self.emit_expr(defaults[idx - default_offset])
                params.append(f"{p_name} = {def_val}")
            else:
                params.append(p_name)
        params_str = ", ".join(params)

        name = stmt.name
        if self.target == "js":
            if in_class:
                if name == "__init__":
                    header = f"constructor({params_str}) {{"
                else:
                    mod = "static " if is_static else ""
                    akw = "async " if is_async else ""
                    header = f"{mod}{akw}{name}({params_str}) {{"
            else:
                akw = "async " if is_async else ""
                header = f"{akw}function {name}({params_str}) {{"
        elif self.target == "php":
            if in_class:
                mod = "public static " if is_static else "public "
                fname = "__construct" if name == "__init__" else name
                header = f"{mod}function {fname}({params_str}) {{"
            else:
                header = f"function {name}({params_str}) {{"
        elif self.target == "cpp":
            if in_class and name == "__init__":
                header = f"{class_name}({params_str}) {{"
            else:
                header = f"auto {name}({params_str}) {{"
        elif self.target == "java":
            if in_class and name == "__init__":
                header = f"public {class_name}({params_str}) {{"
            else:
                mod = "public static " if is_static or not in_class else "public "
                ret = "void" if not any(isinstance(n, ast.Return) and n.value for n in ast.walk(stmt)) else "Object"
                header = f"{mod}{ret} {name}({params_str}) {{"
        else:  # csharp
            if in_class and name == "__init__":
                header = f"public {class_name}({params_str}) {{"
            else:
                mod = "public static " if is_static or not in_class else "public "
                ret = "void" if not any(isinstance(n, ast.Return) and n.value for n in ast.walk(stmt)) else "dynamic"
                header = f"{mod}{ret} {name}({params_str}) {{"

        self._emit(header)
        self.declared_vars.append(set(args))
        self.indent += 1
        for s in stmt.body:
            self.emit_stmt(s)
        self.indent -= 1
        self.declared_vars.pop()
        self._emit("}")

    def _emit_class(self, stmt: ast.ClassDef) -> None:
        base = self.emit_expr(stmt.bases[0]) if stmt.bases else ""
        if base:
            if self.target == "cpp":
                self._emit(f"class {stmt.name} : public {base} {{")
            elif self.target == "csharp":
                self._emit(f"class {stmt.name} : {base} {{")
            else:
                self._emit(f"class {stmt.name} extends {base} {{")
        else:
            self._emit(f"class {stmt.name} {{")

        if self.target == "cpp":
            self._emit("public:")
        self.indent += 1
        for s in stmt.body:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._emit_func(s, in_class=True, class_name=stmt.name)
            else:
                self.emit_stmt(s)
        self.indent -= 1
        self._emit("};" if self.target == "cpp" else "}")

    def _infer_java_type(self, node: ast.expr) -> str:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return "boolean"
            if isinstance(node.value, int):
                return "int"
            if isinstance(node.value, float):
                return "double"
            if isinstance(node.value, str):
                return "String"
        return "var"

    def _bin_op(self, op: ast.operator) -> str:
        mapping = {
            ast.Add: "+",
            ast.Sub: "-",
            ast.Mult: "*",
            ast.Div: "/",
            ast.FloorDiv: "//",
            ast.Mod: "%",
            ast.Pow: "**",
            ast.BitAnd: "&",
            ast.BitOr: "|",
            ast.BitXor: "^",
            ast.LShift: "<<",
            ast.RShift: ">>",
        }
        return mapping.get(type(op), "+")

    def emit_expr(self, node: ast.expr) -> str:
        if isinstance(node, ast.Constant):
            v = node.value
            if v is True:
                return "true"
            if v is False:
                return "false"
            if v is None:
                if self.target == "cpp":
                    return "nullptr"
                return "null"
            if isinstance(v, str):
                escaped = v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
                return f'"{escaped}"'
            return repr(v)

        if isinstance(node, ast.Name):
            return self._var(node.id)

        if isinstance(node, ast.JoinedStr):
            return self._emit_fstring(node)

        if isinstance(node, ast.BinOp):
            left = self.emit_expr(node.left)
            right = self.emit_expr(node.right)
            if isinstance(node.op, ast.Pow):
                if self.target == "cpp":
                    return f"std::pow({left}, {right})"
                if self.target == "java":
                    return f"Math.pow({left}, {right})"
                if self.target == "csharp":
                    return f"Math.Pow({left}, {right})"
                return f"({left} ** {right})"
            if isinstance(node.op, ast.FloorDiv):
                if self.target == "js":
                    return f"Math.floor({left} / {right})"
                if self.target == "php":
                    return f"intdiv({left}, {right})"
                return f"(int)({left} / {right})"
            if isinstance(node.op, ast.Add) and self.target == "php":
                if isinstance(node.left, (ast.Constant, ast.JoinedStr)) and (
                    isinstance(node.left, ast.JoinedStr) or isinstance(node.left.value, str)
                ):
                    return f"{left} . {right}"
            return f"{left} {self._bin_op(node.op)} {right}"

        if isinstance(node, ast.UnaryOp):
            operand = self.emit_expr(node.operand)
            if isinstance(node.op, ast.Not):
                return f"!{operand}"
            if isinstance(node.op, ast.USub):
                return f"-{operand}"
            if isinstance(node.op, ast.UAdd):
                return f"+{operand}"
            return f"~{operand}"

        if isinstance(node, ast.BoolOp):
            sep = " && " if isinstance(node.op, ast.And) else " || "
            return sep.join(self.emit_expr(v) for v in node.values)

        if isinstance(node, ast.Compare):
            parts: list[str] = []
            left = self.emit_expr(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = self.emit_expr(comp)
                if isinstance(op, ast.Eq):
                    eq = "===" if self.target == "js" else "=="
                    parts.append(f"{left} {eq} {right}")
                elif isinstance(op, ast.NotEq):
                    neq = "!==" if self.target == "js" else "!="
                    parts.append(f"{left} {neq} {right}")
                elif isinstance(op, ast.Is):
                    eq = "===" if self.target == "js" else "=="
                    parts.append(f"{left} {eq} {right}")
                elif isinstance(op, ast.IsNot):
                    neq = "!==" if self.target == "js" else "!="
                    parts.append(f"{left} {neq} {right}")
                elif isinstance(op, ast.In):
                    if self.target == "js":
                        parts.append(f"{right}.includes({left})")
                    elif self.target == "php":
                        parts.append(f"in_array({left}, {right})")
                    elif self.target == "csharp":
                        parts.append(f"{right}.Contains({left})")
                    elif self.target == "java":
                        parts.append(f"{right}.contains({left})")
                    else:
                        parts.append(f"/* {left} in {right} */")
                elif isinstance(op, ast.NotIn):
                    if self.target == "js":
                        parts.append(f"!{right}.includes({left})")
                    elif self.target == "php":
                        parts.append(f"!in_array({left}, {right})")
                    elif self.target == "csharp":
                        parts.append(f"!{right}.Contains({left})")
                    elif self.target == "java":
                        parts.append(f"!{right}.contains({left})")
                    else:
                        parts.append(f"/* {left} not in {right} */")
                else:
                    cmp_map = {
                        ast.Lt: "<",
                        ast.LtE: "<=",
                        ast.Gt: ">",
                        ast.GtE: ">=",
                    }
                    parts.append(f"{left} {cmp_map.get(type(op), '==')} {right}")
                left = right
            return " && ".join(parts)

        if isinstance(node, ast.IfExp):
            return f"({self.emit_expr(node.test)} ? {self.emit_expr(node.body)} : {self.emit_expr(node.orelse)})"

        if isinstance(node, ast.List) or isinstance(node, ast.Tuple):
            items = ", ".join(self.emit_expr(e) for e in node.elts)
            if self.target == "cpp":
                return f"{{{items}}}"
            if self.target == "java":
                return f"List.of({items})"
            if self.target == "csharp":
                return f"new List<object> {{ {items} }}"
            return f"[{items}]"

        if isinstance(node, ast.Dict):
            pairs = [
                f"{self.emit_expr(k)}: {self.emit_expr(v)}"
                if self.target != "php"
                else f"{self.emit_expr(k)} => {self.emit_expr(v)}"
                for k, v in zip(node.keys, node.values)
                if k is not None
            ]
            if self.target == "php":
                return "[" + ", ".join(pairs) + "]"
            return "{ " + ", ".join(pairs) + " }"

        if isinstance(node, ast.Set):
            items = ", ".join(self.emit_expr(e) for e in node.elts)
            if self.target == "js":
                return f"new Set([{items}])"
            return f"{{{items}}}"

        if isinstance(node, ast.Lambda):
            params = ", ".join(
                (f"${a.arg}" if self.target == "php" else a.arg) for a in node.args.args
            )
            body = self.emit_expr(node.body)
            if self.target == "js":
                return f"({params}) => {body}"
            if self.target == "php":
                return f"fn({params}) => {body}"
            if self.target in ("java", "csharp"):
                return f"({params}) => {body}" if self.target == "csharp" else f"({params}) -> {body}"
            return f"[&](auto {params}) {{ return {body}; }}"

        if isinstance(node, ast.ListComp) and len(node.generators) == 1:
            gen = node.generators[0]
            var = self.emit_expr(gen.target)
            it = self.emit_expr(gen.iter)
            elt = self.emit_expr(node.elt)
            if self.target == "js":
                base = it
                if gen.ifs:
                    cond = " && ".join(self.emit_expr(c) for c in gen.ifs)
                    base = f"{base}.filter({var} => {cond})"
                return f"{base}.map({var} => {elt})"
            return f"/* [{elt} for {var} in {it}] */"

        if isinstance(node, ast.Attribute):
            obj = self.emit_expr(node.value)
            sep = "->" if self.target == "php" else "."
            return f"{obj}{sep}{node.attr}"

        if isinstance(node, ast.Subscript):
            return f"{self.emit_expr(node.value)}[{self.emit_expr(node.slice)}]"

        if isinstance(node, ast.Call):
            return self._emit_call(node)

        return ast.unparse(node)

    def _emit_fstring(self, node: ast.JoinedStr) -> str:
        if self.target == "js":
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts.append(v.value.replace("`", "\\`"))
                elif isinstance(v, ast.FormattedValue):
                    parts.append("${" + self.emit_expr(v.value) + "}")
            return "`" + "".join(parts) + "`"

        if self.target == "csharp":
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts.append(v.value.replace('"', '\\"'))
                elif isinstance(v, ast.FormattedValue):
                    parts.append("{" + self.emit_expr(v.value) + "}")
            return '$"' + "".join(parts) + '"'

        if self.target == "php":
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    escaped = v.value.replace('"', '\\"')
                    parts.append(f'"{escaped}"')
                elif isinstance(v, ast.FormattedValue):
                    parts.append(self.emit_expr(v.value))
            return " . ".join(parts) if parts else '""'

        if self.target == "cpp":
            parts = []
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    escaped = v.value.replace('"', '\\"')
                    parts.append(f'"{escaped}"')
                elif isinstance(v, ast.FormattedValue):
                    parts.append(self.emit_expr(v.value))
            return " << ".join(parts) if parts else '""'

        # Java
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                escaped = v.value.replace('"', '\\"')
                parts.append(f'"{escaped}"')
            elif isinstance(v, ast.FormattedValue):
                parts.append(self.emit_expr(v.value))
        return " + ".join(parts) if parts else '""'

    def _emit_call(self, node: ast.Call) -> str:
        args_str = ", ".join(self.emit_expr(a) for a in node.args)

        if isinstance(node.func, ast.Name):
            fn = node.func.id
            if fn == "print":
                if self.target == "js":
                    return f"console.log({args_str})"
                if self.target == "cpp":
                    sep = " << \" \" << ".join(self.emit_expr(a) for a in node.args)
                    return f"std::cout << {sep} << std::endl" if sep else "std::cout << std::endl"
                if self.target == "java":
                    sep = " + \" \" + ".join(self.emit_expr(a) for a in node.args)
                    return f"System.out.println({sep})"
                if self.target == "csharp":
                    sep = " + \" \" + ".join(self.emit_expr(a) for a in node.args)
                    return f"Console.WriteLine({sep})"
                if self.target == "php":
                    sep = ' . " " . '.join(self.emit_expr(a) for a in node.args)
                    return f"echo {sep} . PHP_EOL"

            if fn == "len" and len(node.args) == 1:
                x = self.emit_expr(node.args[0])
                if self.target == "js":
                    return f"{x}.length"
                if self.target == "php":
                    return f"count({x})"
                if self.target == "cpp":
                    return f"{x}.size()"
                if self.target == "java":
                    return f"{x}.size()"
                if self.target == "csharp":
                    return f"{x}.Count"

            if fn == "int" and len(node.args) == 1:
                x = self.emit_expr(node.args[0])
                return {
                    "js": f"parseInt({x}, 10)",
                    "php": f"(int)({x})",
                    "cpp": f"std::stoi({x})",
                    "java": f"Integer.parseInt({x})",
                    "csharp": f"int.Parse({x})",
                }[self.target]

            if fn == "float" and len(node.args) == 1:
                x = self.emit_expr(node.args[0])
                return {
                    "js": f"parseFloat({x})",
                    "php": f"(float)({x})",
                    "cpp": f"std::stod({x})",
                    "java": f"Double.parseDouble({x})",
                    "csharp": f"double.Parse({x})",
                }[self.target]

            if fn == "str" and len(node.args) == 1:
                x = self.emit_expr(node.args[0])
                return {
                    "js": f"String({x})",
                    "php": f"(string)({x})",
                    "cpp": f"std::to_string({x})",
                    "java": f"String.valueOf({x})",
                    "csharp": f"Convert.ToString({x})",
                }[self.target]

            if fn == "input":
                prompt = args_str
                return {
                    "js": f"prompt({prompt})",
                    "php": f"readline({prompt})",
                    "cpp": "/* cin >> x */ \"\"",
                    "java": "scanner.nextLine()",
                    "csharp": "Console.ReadLine()",
                }[self.target]

            if fn in ("abs", "max", "min", "round"):
                if self.target == "js":
                    return f"Math.{fn}({args_str})"
                if self.target == "java":
                    return f"Math.{fn}({args_str})"
                if self.target == "csharp":
                    return f"Math.{fn.capitalize()}({args_str})"
                if self.target == "cpp":
                    return f"std::{fn}({args_str})"

            if fn == "Exception":
                if self.target == "js":
                    return f"new Error({args_str})"
                if self.target == "cpp":
                    return f"std::runtime_error({args_str})"
                return f"new Exception({args_str})"

            if fn == "range":
                return f"range({args_str})"

            return f"{fn}({args_str})"

        if isinstance(node.func, ast.Attribute):
            obj = self.emit_expr(node.func.value)
            attr = node.func.attr

            if obj in ("math", "$math"):
                if self.target == "js":
                    return f"Math.{attr}({args_str})"
                if self.target == "java":
                    return f"Math.{attr}({args_str})"
                if self.target == "csharp":
                    return f"Math.{attr.capitalize()}({args_str})"
                if self.target == "cpp":
                    return f"std::{attr}({args_str})"

            if attr == "append":
                if self.target == "js":
                    return f"{obj}.push({args_str})"
                if self.target == "cpp":
                    return f"{obj}.push_back({args_str})"
                if self.target == "java":
                    return f"{obj}.add({args_str})"
                if self.target == "csharp":
                    return f"{obj}.Add({args_str})"
                if self.target == "php":
                    return f"array_push({obj}, {args_str})"

            if attr == "upper":
                return {
                    "js": f"{obj}.toUpperCase()",
                    "php": f"strtoupper({obj})",
                    "cpp": f"{obj} /* upper */",
                    "java": f"{obj}.toUpperCase()",
                    "csharp": f"{obj}.ToUpper()",
                }[self.target]

            if attr == "lower":
                return {
                    "js": f"{obj}.toLowerCase()",
                    "php": f"strtolower({obj})",
                    "cpp": f"{obj} /* lower */",
                    "java": f"{obj}.toLowerCase()",
                    "csharp": f"{obj}.ToLower()",
                }[self.target]

            if attr == "strip":
                return {
                    "js": f"{obj}.trim()",
                    "php": f"trim({obj})",
                    "cpp": f"{obj} /* trim */",
                    "java": f"{obj}.trim()",
                    "csharp": f"{obj}.Trim()",
                }[self.target]

            if attr == "startswith":
                return {
                    "js": f"{obj}.startsWith({args_str})",
                    "php": f"str_starts_with({obj}, {args_str})",
                    "cpp": f"{obj}.rfind({args_str}, 0) == 0",
                    "java": f"{obj}.startsWith({args_str})",
                    "csharp": f"{obj}.StartsWith({args_str})",
                }[self.target]

            if attr == "endswith":
                return {
                    "js": f"{obj}.endsWith({args_str})",
                    "php": f"str_ends_with({obj}, {args_str})",
                    "cpp": f"{obj} /* endswith({args_str}) */",
                    "java": f"{obj}.endsWith({args_str})",
                    "csharp": f"{obj}.EndsWith({args_str})",
                }[self.target]

            if attr == "join" and len(node.args) == 1:
                arr = self.emit_expr(node.args[0])
                if self.target == "js":
                    return f"{arr}.join({obj})"
                if self.target == "php":
                    return f"implode({obj}, {arr})"
                if self.target == "java":
                    return f"String.join({obj}, {arr})"
                if self.target == "csharp":
                    return f"string.Join({obj}, {arr})"

            sep = "->" if self.target == "php" else "."
            return f"{obj}{sep}{attr}({args_str})"

        return f"{self.emit_expr(node.func)}({args_str})"


def python_to_target(code: str, target: str) -> ConversionResult:
    """Python kodini `ast` yordamida JS / C++ / Java / PHP / C# ga o'giradi."""
    notes: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        notes.append(
            f"Python sintaksis xatosi (qator {exc.lineno}) topildi — oddiy satr bo'yicha konvertatsiya qilindi."
        )
        fallback = _python_line_fallback(code, target)
        return ConversionResult(source_lang="python", target_lang=target, code=fallback, notes=notes)

    emitter = _PyAstEmitter(target)
    converted = emitter.emit_module(tree)
    notes.append("Python AST orqali oflayn konvertatsiya qilindi — murakkab kutubxona qismlarini tekshirib ko'ring.")
    return ConversionResult(source_lang="python", target_lang=target, code=converted, notes=notes)


def _python_line_fallback(code: str, target: str) -> str:
    """To'liq bo'lmagan Python snippetlari uchun sodda satrma-satr konverter."""
    lines = []
    for raw in code.splitlines():
        s = raw.strip()
        indent = len(raw) - len(raw.lstrip())
        pad = " " * indent
        if not s:
            lines.append("")
            continue
        if s.startswith("#"):
            lines.append(f"{pad}// {s[1:].strip()}")
            continue
        s = re.sub(r"\bTrue\b", "true", s)
        s = re.sub(r"\bFalse\b", "false", s)
        s = re.sub(r"\bNone\b", "null", s)
        if target == "js":
            s = re.sub(r"\bprint\s*\(", "console.log(", s)
            s = re.sub(r"^def\s+", "function ", s)
        elif target == "java":
            s = re.sub(r"\bprint\s*\(", "System.out.println(", s)
        elif target == "csharp":
            s = re.sub(r"\bprint\s*\(", "Console.WriteLine(", s)
        elif target == "cpp":
            s = re.sub(r"\bprint\s*\((.*)\)", r"std::cout << \1 << std::endl", s)
        elif target == "php":
            s = re.sub(r"\bprint\s*\((.*)\)", r"echo \1", s)
        if s.endswith(":"):
            s = s[:-1] + " {"
        elif not s.endswith(("}", "{", ";")):
            s += ";"
        lines.append(f"{pad}{s}")
    return "\n".join(lines)


def convert_code(code: str, source_lang: str, target_lang: str) -> ConversionResult:
    """Har qanday qo'llab-quvvatlanadigan til juftligi o'rtasida kodni o'giradi."""
    if source_lang not in LANGUAGES:
        raise ValueError(f"Noma'lum manba til: {source_lang}")
    if target_lang not in LANGUAGES:
        raise ValueError(f"Noma'lum maqsad til: {target_lang}")

    cleaned = _strip_code_fence(code)
    if not cleaned.strip():
        raise ValueError("Kod bo'sh bo'lishi mumkin emas.")

    if source_lang == target_lang:
        return ConversionResult(
            source_lang=source_lang,
            target_lang=target_lang,
            code=cleaned,
            notes=["Manba va maqsad til bir xil tanlangan — kod o'zgarishsiz qaytarildi."],
        )

    if target_lang == "python":
        return clike_to_python(cleaned, lang=source_lang)

    if source_lang == "python":
        return python_to_target(cleaned, target=target_lang)

    # Non-Python -> Non-Python: route via Python AST intermediate representation
    mid = clike_to_python(cleaned, lang=source_lang)
    final = python_to_target(mid.code, target=target_lang)
    notes = [
        f"{LANGUAGES[source_lang]['name']} → Python → {LANGUAGES[target_lang]['name']} zanjiri orqali oflayn o'girildi."
    ] + [n for n in final.notes if "Oflayn" not in n]
    return ConversionResult(
        source_lang=source_lang,
        target_lang=target_lang,
        code=final.code,
        notes=notes,
    )
