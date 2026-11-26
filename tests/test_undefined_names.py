"""扩展里不能有「用了但没定义／没导入」的名字。

``py_compile`` 只查语法：名字写错、漏 import、漏常量，编译全过，
跑起来才炸 NameError。这里把整棵扩展扫一遍，把这类隐患挡在测试里。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXT_DIR = HERE.parent / "custom_nodes" / "h3_shot_director"


def _load_checker():
    path = HERE / "check_undefined_names.py"
    spec = importlib.util.spec_from_file_location("h3sd_check_undefined_names", path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"无法加载 {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_undefined_names_in_the_extension():
    checker = _load_checker()
    problems: list[str] = []
    for path in sorted(EXT_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        problems.extend(checker.check_file(path))
    assert not problems, "扩展里出现了未定义的名字：\n" + "\n".join(problems)
