# -*- coding: utf-8 -*-
"""前端 JS 的「用了但没定义」扫描（并进全量测试入口）。

背景：第 46 轮改造里，``web/h3_shot_director.js`` 把 ``shotDurationSeconds`` 写成了
``dialogueDurationSeconds``。语法检查全过、单测全绿、装机副本逐字节一致，
但浏览器里一跑就是 ReferenceError —— 而且它正好打断 ``renderEditor()``，
于是**整个中栏从那一行往下全没了**（用户看到的「界面异常」其实是这个）。

所以这里把 ``tests/check_js_undefined.py`` 并进 ``tests/run_tests.py``：
以后拼错一个名字，跑全量测试就直接红。
"""

from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "custom_nodes" / "h3_shot_director" / "web"
GUARD = HERE / "check_js_undefined.py"


def _load_guard():
    spec = importlib.util.spec_from_file_location("h3sd_js_undefined_guard", GUARD)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"找不到守门脚本：{GUARD}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_undefined_js_names():
    """七个前端文件里不能有「调用了但从没定义／没导入」的名字。"""

    guard = _load_guard()
    found: list[str] = []
    for path in sorted(WEB.glob("*.js")):
        found.extend(guard.check_file(path))
    assert not found, "前端 JS 里有「用了但没定义」的名字：\n" + "\n".join(found)


def test_the_guard_really_catches_a_typo():
    """守门本身要能抓到拼错的名字 —— 拿真文件做一份临时反例来验。"""

    guard = _load_guard()
    source = (WEB / "h3_shot_director.js").read_text(encoding="utf-8-sig")
    broken = source.replace(
        "shotDurationSeconds(current, state.globals)",
        "shotDurationSecondsTypo(current, state.globals)",
    )
    assert broken != source, "没找到用来做反例的调用点（源码结构变了？）"
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "probe.js"
        target.write_text(broken, encoding="utf-8")
        found = guard.check_file(target)
    assert found, "守门没抓到故意拼错的名字 —— 守门本身失效了"
    assert any("shotDurationSecondsTypo" in line for line in found), found
