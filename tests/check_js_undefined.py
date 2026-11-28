# -*- coding: utf-8 -*-
"""扫出前端 JS 里「调用了但从没定义／没导入」的名字。

为什么要有这个脚本：

* ``tests/check_undefined_names.py`` 用 symtable 扫**Python**，JS 没有等价物；
* ``tests/check_js_imports.py`` 只核对「从别的模块 import 的名字对方有没有导出」；
* 于是 JS 里写错一个函数名（比如把 shotDurationSeconds 写成 dialogueDurationSeconds），
  语法检查全过、单测全绿，浏览器里一跑就 ReferenceError —— 而这个 ReferenceError
  正好打断 renderEditor()，于是**整个中栏从那一行往下全没了**，只剩上面半截。
  这次就是这么翻车的：界面看着像「布局坏了」，真因是一个字母拼错。

判据（宁枉勿纵）：

* 把注释、字符串、模板字符串、**正则字面量**的内容抹掉，只留结构；
* 收集「文件里任何地方以绑定形式出现过」的名字：import 绑定、函数/类声明、
  const/let/var 赋值、函数形参、catch 形参；
* 收集「自由调用位置」的名字：标识符紧跟左括号，且前面**不是** ``.`` / ``?.``；
* 对象方法简写（``{ foo() {`` ）与成员调用（``a.foo()`` ）不算自由调用；
* 自由调用的名字若既不在绑定集里、也不是 JS 内建/浏览器全局，就报出来。

用法：
    python tests/check_js_undefined.py [目录]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"

KEYWORDS = {
    "if", "else", "for", "while", "do", "switch", "case", "default", "break",
    "continue", "return", "throw", "try", "catch", "finally", "function", "class",
    "const", "let", "var", "new", "typeof", "instanceof", "in", "of", "delete",
    "void", "await", "async", "yield", "import", "export", "from", "as", "super",
    "this", "arguments", "eval", "require", "get", "set", "static", "extends",
    "with", "debugger",
}

GLOBALS = {
    "console", "document", "window", "globalThis", "self", "location", "history",
    "navigator", "localStorage", "sessionStorage", "fetch", "Request", "Response",
    "Headers", "URL", "URLSearchParams", "FormData", "Blob", "File", "FileReader",
    "Image", "XMLHttpRequest", "WebSocket", "AbortController", "MutationObserver",
    "ResizeObserver", "IntersectionObserver", "CustomEvent", "Event", "EventTarget",
    "Math", "JSON", "Object", "Array", "String", "Number", "Boolean", "Symbol",
    "BigInt", "Promise", "Map", "Set", "WeakMap", "WeakSet", "Date", "RegExp",
    "Error", "TypeError", "RangeError", "SyntaxError", "ReferenceError", "EvalError",
    "Proxy", "Reflect", "Intl", "Int", "parseInt", "parseFloat", "isNaN", "isFinite",
    "encodeURIComponent", "decodeURIComponent", "encodeURI", "decodeURI",
    "setTimeout", "clearTimeout", "setInterval", "clearInterval",
    "requestAnimationFrame", "cancelAnimationFrame", "queueMicrotask",
    "structuredClone", "atob", "btoa", "TextEncoder", "TextDecoder", "Uint8Array",
    "ArrayBuffer", "DataView", "Float32Array", "Float64Array", "Int8Array",
    "Int16Array", "Int32Array", "Uint8ClampedArray", "Uint16Array", "Uint32Array",
    "Notification", "CSS", "DOMParser", "XMLSerializer", "getComputedStyle",
    "matchMedia", "scrollTo", "scrollBy", "getSelection", "requestIdleCallback",
    "caches", "indexedDB", "open", "close", "postMessage",
    "addEventListener", "removeEventListener", "dispatchEvent", "preventDefault",
    "stopPropagation", "stopImmediatePropagation", "resolve", "reject",
    "allSettled", "any", "race", "entries", "values", "keys", "assign", "freeze",
    "fromEntries", "isArray",
}

#: 正则字面量能出现在这些字符之后（前面是标识符/数字/右括号就不是正则，是除号）。
REGEX_PRECEDERS = set("=(,:[!&|?{;}+-*%<>~")


def _blank(text: str) -> str:
    """把注释、字符串、模板字符串、正则字面量的内容抹成空格，保留结构。"""

    out = list(text)
    i = 0
    n = len(text)

    def _prev_significant(pos: int) -> str:
        j = pos - 1
        while j >= 0 and text[j] in " \t\r\n":
            j -= 1
        return text[j] if j >= 0 else ""

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            while i < n and text[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if ch == "/" and nxt == "*":
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            for _ in range(2):
                if i < n:
                    out[i] = " "
                i += 1
            continue
        if ch in ('"', "'", "`"):
            quote = ch
            i += 1
            while i < n:
                if text[i] == "\\":
                    out[i] = " "
                    if i + 1 < n and text[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if text[i] == quote:
                    break
                if text[i] != "\n":
                    out[i] = " "
                i += 1
            i += 1
            continue
        if ch == "/":
            prev = _prev_significant(i)
            if prev in REGEX_PRECEDERS or prev == "":
                j = i + 1
                in_class = False
                closed = False
                while j < n:
                    c = text[j]
                    if c == "\\":
                        j += 2
                        continue
                    if c == "\n":
                        break
                    if c == "[":
                        in_class = True
                    elif c == "]":
                        in_class = False
                    elif c == "/" and not in_class:
                        closed = True
                        break
                    j += 1
                if closed:
                    for k in range(i, j + 1):
                        if out[k] != "\n":
                            out[k] = " "
                    i = j + 1
                    continue
        i += 1
    return "".join(out)

RE_IMPORT = re.compile(r"\bimport\s*\{([^}]*)\}", re.S)
RE_IMPORT_DEFAULT = re.compile(r"\bimport\s+([A-Za-z_$][\w$]*)")
RE_FUNC = re.compile(r"\b(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)")
RE_CLASS = re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)")
RE_DECL = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)")
RE_CATCH = re.compile(r"\bcatch\s*\(\s*([A-Za-z_$][\w$]*)")
#: 解构形参：``{ a = 1, b = null } = {}`` —— 里面的名字同样是绑定。
#: （RE_PARAMS 抓不到它们：默认值里有箭头函数时外层括号不匹配。）
RE_OBJ_DESTRUCT = re.compile(r"\{([^{}]*)\}\s*=\s*\{\s*\}")
RE_PARAMS = re.compile(r"\(([^()]*)\)", re.S)
RE_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
RE_CALL = re.compile(r"([A-Za-z_$][\w$]*)\s*\(")


def _bound_names(source: str) -> set[str]:
    names: set[str] = set()
    for match in RE_IMPORT.finditer(source):
        for piece in match.group(1).split(","):
            piece = piece.strip()
            if not piece:
                continue
            if " as " in piece:
                piece = piece.split(" as ")[1].strip()
            names.add(piece)
    for match in RE_IMPORT_DEFAULT.finditer(source):
        names.add(match.group(1))
    for pattern in (RE_FUNC, RE_CLASS, RE_DECL, RE_CATCH):
        for match in pattern.finditer(source):
            names.add(match.group(1))
    for match in RE_PARAMS.finditer(source):
        for piece in match.group(1).split(","):
            piece = piece.strip()
            if not piece:
                continue
            piece = piece.split("=")[0].strip()
            piece = piece.split(":")[0].strip()
            if piece.startswith("..."):
                piece = piece[3:].strip()
            if RE_IDENT.fullmatch(piece or ""):
                names.add(piece)
    for match in RE_OBJ_DESTRUCT.finditer(source):
        for piece in match.group(1).split(","):
            piece = piece.strip()
            if not piece:
                continue
            piece = piece.split("=")[0].strip()
            piece = piece.split(":")[0].strip()
            if piece.startswith("..."):
                piece = piece[3:].strip()
            if RE_IDENT.fullmatch(piece or ""):
                names.add(piece)
    return names


def _free_calls(source: str) -> set[str]:
    """自由调用（不是成员调用、不是对象方法简写）的名字。"""

    calls: set[str] = set()
    for match in RE_CALL.finditer(source):
        name = match.group(1)
        if name in KEYWORDS or name in GLOBALS:
            continue
        start = match.start(1)
        j = start - 1
        while j >= 0 and source[j] in " \t\r\n":
            j -= 1
        if j < 0:
            continue
        prev = source[j]
        if prev == ".":
            continue          # a.foo()
        if prev in "{,;":
            continue          # 对象方法简写 { foo() {
        if source[max(0, j - 4):j + 1] == "async":
            continue          # 对象方法简写 async foo() {
        calls.add(name)
    return calls


def check_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    stripped = _blank(text)
    bound = _bound_names(stripped)
    called = _free_calls(stripped)
    missing = sorted(called - bound - GLOBALS - KEYWORDS)
    return [f"{path.name}: 调用了但从没定义的名字：{name}" for name in missing]


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else WEB
    files = sorted(root.glob("*.js"))
    if not files:
        print(f"[SKIP] {root} 里没有 .js 文件")
        return 0
    found: list[str] = []
    for path in files:
        found.extend(check_file(path))
    if found:
        print(f"[FAIL] 前端 JS 里有 {len(found)} 处「用了但没定义」的名字：")
        for line in found:
            print("   " + line)
        return 1
    print(f"[OK] 扫描 {len(files)} 个前端文件，0 处「用了但没定义」的名字。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
