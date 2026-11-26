"""前端不能有「用了别的模块导出的名字、却没 import」。

真机点测抓到的真实缺陷：``h3_shot_director.js`` 用了 ``effectiveContinuityMode`` /
``effectiveContextSettings`` 却没从 ``h3sd_common.js`` import ——
语法体检（``new Function()`` 真解析）**查不出来**（import 缺失不是语法错误），
运行时炸 ``ReferenceError``，右栏 ``renderInspector`` 整块白屏。

这是 Python 侧 ``check_undefined_names.py`` 的前端对应物。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB_DIR = HERE.parent / "custom_nodes" / "h3_shot_director" / "web"


def _load_checker():
    path = HERE / "check_js_imports.py"
    spec = importlib.util.spec_from_file_location("h3sd_check_js_imports", path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"无法加载 {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_missing_cross_module_imports():
    checker = _load_checker()
    problems = checker.check_dir(WEB_DIR)
    assert not problems, "前端有跨模块引用缺失：\n" + "\n".join(problems)
