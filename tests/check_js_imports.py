"""扫出「用了别的模块导出的名字、却没 import」。

这是 Python 侧 ``check_undefined_names.py`` 的前端对应物。

这一轮真机点测抓到的真实缺陷就是这个：
``h3_shot_director.js`` 用了 ``effectiveContinuityMode`` / ``effectiveContextSettings``，
但没有从 ``h3sd_common.js`` import —— 语法体检（``new Function()`` 真解析）**查不出来**，
因为 import 缺失不是语法错误；运行时才炸 ``ReferenceError``，
整个右栏（``renderInspector``）直接白屏。

用法：
    & 'G:\\tools\\ComfyUI_windows_portable\\python_embeded\\python.exe' check_js_imports.py [web 目录]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

#: import { a, b } from "./x.js";
_IMPORT_RE = re.compile(r"import\s*\{([^}]*)\}\s*from\s*[\"']([^\"']+)[\"']")
#: export function / const / let / var / class
_EXPORT_RE = re.compile(r"export\s+(?:async\s+)?(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)")
#: export { a, b as c }
_EXPORT_LIST_RE = re.compile(r"export\s*\{([^}]*)\}")
#: 本地声明：function / const / let / var / class
_DECL_RE = re.compile(r"\b(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)")
#: 解构声明：const { a, b } = ...
_DESTRUCT_RE = re.compile(r"\b(?:const|let|var)\s*\{([^}]*)\}")
#: 函数形参：function foo(a, b) / (a, b) =>
_PARAM_RE = re.compile(r"(?:function\s*\w*\s*|\bfn\s*)?\(([^()]*)\)\s*(?:=>|\{)")


def _strip_noise(source: str) -> str:
    """去掉注释与字符串字面量，只留下结构性字符与标识符。"""

    out: list[str] = []
    index = 0
    length = len(source)
    previous = ""
    while index < length:
        char = source[index]
        nxt = source[index + 1] if index + 1 < length else ""
        if char == "/" and nxt == "/":
            end = source.find("\n", index)
            index = length if end < 0 else end
            continue
        if char == "/" and nxt == "*":
            end = source.find("*/", index + 2)
            index = length if end < 0 else end + 2
            continue
        if char in "'\"":
            quote = char
            index += 1
            while index < length:
                if source[index] == "\\":
                    index += 2
                    continue
                if source[index] == quote:
                    index += 1
                    break
                index += 1
            out.append(" ")
            continue
        if char == "`":
            index += 1
            while index < length:
                if source[index] == "\\":
                    index += 2
                    continue
                if source[index] == "`":
                    index += 1
                    break
                index += 1
            out.append(" ")
            continue
        if not char.isspace():
            previous = char
        out.append(char)
        index += 1
    return "".join(out)


def _imported_names(source: str) -> set[str]:
    """这个文件 import 进来的所有名字（含别名）。"""

    names: set[str] = set()
    for match in _IMPORT_RE.finditer(source):
        for item in match.group(1).split(","):
            item = item.strip()
            if not item:
                continue
            names.add(item.split(" as ")[-1].strip())
    return names


def _exported_names(source: str) -> set[str]:
    """这个文件 export 出去的所有名字。"""

    names = set(_EXPORT_RE.findall(source))
    for match in _EXPORT_LIST_RE.finditer(source):
        for item in match.group(1).split(","):
            item = item.strip()
            if not item:
                continue
            names.add(item.split(" as ")[-1].strip())
    return names


def _local_names(body: str) -> set[str]:
    """本地声明过的名字（函数 / 变量 / 解构 / 形参）。"""

    names = set(_DECL_RE.findall(body))
    for group in _DESTRUCT_RE.findall(body):
        for item in group.split(","):
            item = item.split(":")[-1].split("=")[-1].strip()
            if item:
                names.add(item)
    for group in _PARAM_RE.findall(body):
        for item in group.split(","):
            item = item.split("=")[0].strip()
            if item and item.isidentifier():
                names.add(item)
    return names


def check_file(path: Path, siblings: dict[str, set[str]]) -> list[str]:
    """查一个文件：用了别的模块的导出名却没 import。"""

    source = path.read_text(encoding="utf-8")
    body = _strip_noise(source)
    imported = _imported_names(source)
    local = _local_names(body)
    problems: list[str] = []
    for module, exports in siblings.items():
        if module == path.name:
            continue
        for name in sorted(exports):
            if name in imported or name in local:
                continue
            pattern = r"(?<![\w$.])" + re.escape(name) + r"(?![\w$])"
            if not re.search(pattern, body):
                continue
            problems.append(f"{path.name}: 用了 {module} 导出的 {name}，但没有 import")
    return problems


def check_dir(web_dir: Path) -> list[str]:
    """扫整个 web 目录。"""

    files = sorted(web_dir.glob("*.js"))
    exports: dict[str, set[str]] = {}
    for path in files:
        exports[path.name] = _exported_names(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    for path in files:
        problems.extend(check_file(path, exports))
    return problems


def main(argv: list[str]) -> int:
    web_dir = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"
    problems = check_dir(web_dir)
    if problems:
        for problem in problems:
            print("[缺 import]", problem)
        print(f"\n发现 {len(problems)} 处跨模块引用缺失。")
        return 1
    print(f"扫描 {len(list(web_dir.glob('*.js')))} 个前端文件，0 处跨模块引用缺失。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
