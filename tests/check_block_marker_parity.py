"""块定界符残渣规则：前端镜像与后端必须逐字一致（真浏览器跑一遍 JS）。

前端的 strayMarkerCount / stripStrayInlineBlockMarkers 是后端
strip_stray_block_markers 的镜像。两边漂移的后果是「界面说有残渣、
编译时不清」或反过来 —— 零宽结构字符就会漏进最终提示词。

用法::

    python tests/check_block_marker_parity.py [项目根目录]

没找到 Edge / Chrome 就跳过（这台机器可能没装浏览器）。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "stubs"))

import _pkg  # noqa: E402

_pkg.ensure_package()
from h3_shot_director import control_desk_dialogue as dlg  # noqa: E402

BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

#: 前端里要抽出来跑的常量。
CONSTANTS = (
    "INLINE_BLOCK_ALPHABET",
    "INLINE_BLOCK_MAGIC",
    "INLINE_BLOCK_MARKER_LEN",
    "INLINE_BLOCK_OLD_OPEN",
    "INLINE_BLOCK_OLD_CLOSE",
    "INLINE_BLOCK_OLD_ID",
)

#: 前端里要抽出来跑的函数（普通 function 声明）。
FUNCTIONS = (
    "inlineBlockId",
    "scanInlineBlocks",
    "strayMarkerCount",
    "stripStrayInlineBlockMarkers",
)

#: 前端里要抽出来跑的箭头函数（写成 const NAME = (...) => {...}）。
ARROWS = (
    "decodeInlineMarker",
)


def _samples():
    """一批正文样本：干净的、脏的、块内容里带残渣的。"""

    open1 = dlg.block_marker("dialogue", "d1")
    close = dlg.block_end_marker()
    open2 = dlg.block_marker("dialogue", "d2")
    open9 = dlg.block_marker("dialogue", "d9")
    magic = "\u2060"
    return [
        "",
        "纯正文，没有块。",
        "干净：" + open1 + "你好" + close,
        "两个块：" + open1 + "甲" + close + "中间" + open2 + "乙" + close,
        "开头有残渣：" + magic + "\u200b" + "正文",
        "块内容里有残渣：" + open1 + magic + "\u200b\u200b\u200b" + close,
        "块内容里嵌了一个块：" + open1 + open9 + "你好" + close,
        "孤立的闭定界符：" + close + "正文",
        "不成对的开定界符：" + open1 + "你好",
        "旧式可见定界符：«台词:d1»你好«/台词»",
        "混合：" + magic + open1 + "甲" + close + magic + "\u200b" + "尾巴",
    ]


def _extract_function(source: str, name: str) -> str:
    """从 JS 源码里抽出 function <name>(...) {...} 整段。"""

    marker = "export function %s(" % name
    start = source.find(marker)
    if start < 0:
        marker = "function %s(" % name
        start = source.find(marker)
    if start < 0:
        raise AssertionError("前端里找不到函数：%s" % name)
    depth = 0
    opened = False
    for index in range(start, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
            opened = True
        elif char == "}":
            depth -= 1
            if opened and depth == 0:
                return source[start : index + 1].replace("export ", "", 1)
    raise AssertionError("函数 %s 的花括号没配平" % name)


def _extract_arrow(source: str, name: str) -> str:
    """抽出 const <name> = (...) => {...} 整段（箭头函数写法）。"""

    prefix = "const %s = " % name
    start = source.find(prefix)
    if start < 0:
        raise AssertionError("前端里找不到箭头函数：%s" % name)
    index = source.find("{", start)
    if index < 0:
        raise AssertionError("箭头函数 %s 的函数体没找到" % name)
    depth = 0
    for position in range(index, len(source)):
        char = source[position]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start : position + 1]
    raise AssertionError("箭头函数 %s 的花括号没配平" % name)


def _extract_const(source: str, name: str) -> str:
    """从 JS 源码里抽出 const <name> = ... ; 整段。"""

    for prefix in ("export const %s = " % name, "const %s = " % name):
        start = source.find(prefix)
        if start < 0:
            continue
        index = start + len(prefix)
        depth = 0
        while index < len(source):
            char = source[index]
            if char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
            elif char == ";" and depth == 0:
                # export 前缀要去掉：这是普通脚本，不是 ES 模块。
                return source[start : index + 1].replace("export ", "", 1)
            index += 1
    raise AssertionError("前端里找不到常量：%s" % name)


def _find_browser():
    for candidate in BROWSERS:
        if Path(candidate).is_file():
            return candidate
    return None


def _build_html(code: str, samples: list) -> str:
    safe = code.replace("</script", "<" + chr(92) + "/script")
    data = json.dumps(samples, ensure_ascii=False)
    runner = (
        "const payload = " + data + ";\n"
        "const out = [];\n"
        "payload.forEach(function (text) {\n"
        "  out.push(String(strayMarkerCount(text)));\n"
        "  out.push(String(stripStrayInlineBlockMarkers(text)));\n"
        "});\n"
        'document.getElementById("out").textContent = out.join("\\n");\n'
    )
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        + "<script>" + safe + "</script>"
        + "<script>" + runner + "</script>"
    )


def main(argv) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    common = (root / "custom_nodes" / "h3_shot_director" / "web" / "h3sd_common.js").read_text(
        encoding="utf-8"
    )
    code = "\n".join([_extract_const(common, name) for name in CONSTANTS])
    code += "\n" + "\n".join(_extract_arrow(common, name) for name in ARROWS)
    code += "\n" + "\n".join(_extract_function(common, name) for name in FUNCTIONS)

    samples = _samples()
    browser = _find_browser()
    if not browser:
        print("[SKIP] 没找到 Edge / Chrome，跳过前后端规则比对。")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "marker_parity.html"
        html_path.write_text(_build_html(code, samples), encoding="utf-8")
        profile = Path(tmp) / "profile"
        result = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--user-data-dir=%s" % profile,
                "--virtual-time-budget=8000",
                "--dump-dom",
                html_path.as_uri(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        dom = result.stdout or ""

    match = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
    if not match:
        print("[FAIL] 浏览器没吐出结果（--dump-dom 无输出）。")
        print(dom[:2000])
        return 1
    lines = match.group(1).split("\n")
    if len(lines) != len(samples) * 2:
        print("[FAIL] 前端返回的条数不对：%d（期望 %d）" % (len(lines), len(samples) * 2))
        print(dom[:3000])
        return 1

    mismatches = []
    for index, text in enumerate(samples):
        js_count = int(lines[index * 2])
        js_clean = lines[index * 2 + 1]
        py_clean, py_count = dlg.strip_stray_block_markers(text)
        if js_count != py_count or js_clean != py_clean:
            mismatches.append(
                (index, js_count, py_count, js_clean, py_clean)
            )
    if mismatches:
        print("[FAIL] 前端与后端不一致 %d 条：" % len(mismatches))
        for index, js_count, py_count, js_clean, py_clean in mismatches:
            print("  #%d 前端(%d) 后端(%d)" % (index, js_count, py_count))
            print("     前端: %r" % js_clean)
            print("     后端: %r" % py_clean)
        return 1
    print("[OK] %d 条样本前后端一致（残渣个数与清理结果）。" % len(samples))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
