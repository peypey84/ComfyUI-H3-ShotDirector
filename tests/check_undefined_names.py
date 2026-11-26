"""扫出「用了但没定义／没导入」的名字。

``py_compile`` 只查语法，查不出 NameError：名字写错、漏 import、漏常量，
编译全过，跑起来才炸。这个脚本用 ``symtable`` 把每个模块里自由使用的
名字收集起来，和「模块级已绑定名 + 内建名」求差集。

用法：
    & 'G:\\tools\\ComfyUI_windows_portable\\python_embeded\\python.exe' check_undefined_names.py [目标目录]
"""

from __future__ import annotations

import builtins
import sys
from pathlib import Path

BUILTINS = set(dir(builtins)) | {
    "__file__",
    "__name__",
    "__doc__",
    "__package__",
    "__builtins__",
    "__spec__",
    "__loader__",
    "__debug__",
    "__path__",
    "__all__",
    "__annotations__",
    "__class__",
    "__dict__",
    "__module__",
}


def _module_bound(table) -> set[str]:
    """模块级已绑定的名字（赋值 / import / 定义 / 形参表）。"""

    names: set[str] = set()
    for symbol in table.get_symbols():
        if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace():
            names.add(symbol.get_name())
    return names


def _scan_table(table, bound: set[str], path: Path, found: list[str]) -> None:
    for symbol in table.get_symbols():
        name = symbol.get_name()
        if not symbol.is_referenced():
            continue
        if symbol.is_assigned() or symbol.is_imported() or symbol.is_parameter():
            continue
        if not symbol.is_global():
            # 局部自由变量：由上层作用域绑定，不算未定义。
            continue
        if name in bound or name in BUILTINS:
            continue
        if name.startswith("__conditional_"):
            # ``from __future__ import annotations`` 在 symtable 里留下的
            # 编译器内部名字，不是用户代码里的未定义引用。
            continue
        found.append(f"{path.name}:{table.get_name()} -> 未定义的名字 {name}")


def check_file(path: Path) -> list[str]:
    import symtable

    source = path.read_text(encoding="utf-8-sig")
    try:
        table = symtable.symtable(source, str(path), "exec")
    except SyntaxError as exc:
        return [f"{path.name}: 语法错误 {exc}"]
    bound = _module_bound(table) | BUILTINS
    found: list[str] = []
    _scan_table(table, bound, path, found)
    for child in table.get_children():
        _scan_table(child, bound, path, found)
    return found


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
    targets = sorted(root.rglob("*.py"))
    skip = {"__pycache__", "stubs"}
    problems: list[str] = []
    checked = 0
    for path in targets:
        relative = path.relative_to(root)
        if any(part in skip for part in relative.parts):
            continue
        checked += 1
        problems.extend(check_file(path))
    for item in problems:
        print(item)
    print(f"扫描 {checked} 个文件，发现 {len(problems)} 处未定义名字")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
