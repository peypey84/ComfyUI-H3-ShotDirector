"""前端 JS 的真语法体检（不需要 node）。

本机没有 node，'node --check' 用不了；但编译不过的前端文件会直接让整个
工作台白屏——比后端语法错更难查。所以这里借系统自带的 Chromium 内核
（Edge / Chrome）做一次真解析：

1. 把每个前端文件里的 import / export 语法糖剥掉（new Function 只吃函数体，
   模块语法它不认）；
2. 拼一张临时 HTML，用 new Function(code) 真解析一遍；
3. 无头浏览器跑完，把结果写进 DOM，--dump-dom 取回来。

Edge / Chrome 都找不到时跳过（不算失败）：这台机器可能没有浏览器，
但那不代表代码有问题。

用法::

    python tests/check_js_syntax.py [项目根目录]
"""

from __future__ import annotations

import html as html_mod
import re
import subprocess
import sys
import tempfile
from pathlib import Path

WEB_FILES = (
    "h3_shot_director.js",
    "h3sd_common.js",
    "h3sd_usage.js",
    "h3sd_pool.js",
    "h3sd_materials.js",
    "h3sd_library.js",
    "h3sd_pack.js",
)

BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

SLASH = chr(92)


def _strip_module_syntax(source: str) -> str:
    """剥掉 import / export，剩下的就是普通脚本。"""

    source = re.sub(
        r"(?ms)^[ \t]*import\b[^;]*?from\s*['\"][^'\"]+['\"]\s*;",
        "",
        source,
    )
    source = re.sub(r"(?m)^[ \t]*import\s*['\"][^'\"]+['\"]\s*;", "", source)
    source = re.sub(r"(?m)^[ \t]*export\s*\{[^}]*\}[ \t]*;?[ \t]*$", "", source)
    source = re.sub(r"(?m)^([ \t]*)export\s+default\s+", r"\1const __default__ = ", source)
    source = re.sub(
        r"(?m)^([ \t]*)export\s+(async\s+)?(function|const|let|var|class)\b",
        r"\1\2\3",
        source,
    )
    return source


def _build_html(sources):
    """拼一张把每份源码当纯文本放着、再用 new Function 真解析的页面。"""

    blocks = []
    for index, (name, code) in enumerate(sources.items()):
        safe = code.replace("</script", "<" + SLASH + "/script")
        blocks.append('<script type="text/plain" id="src%d">%s</script>' % (index, safe))
    names = ", ".join('"%s"' % name for name in sources)
    runner = (
        "const out = [];\n"
        "const names = [%s];\n"
        "names.forEach(function (name, index) {\n"
        '  const code = document.getElementById("src" + index).textContent;\n'
        "  try { new Function(code); out.push('OK   ' + name); }\n"
        "  catch (error) { out.push('FAIL ' + name + ': ' + error.message); }\n"
        "});\n"
        'document.getElementById("out").textContent = out.join("\\n");\n'
    ) % names
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        + "".join(blocks)
        + "<script>"
        + runner
        + "</script>"
    )


def _find_browser():
    for candidate in BROWSERS:
        if Path(candidate).is_file():
            return candidate
    return None


def main(argv):
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    web_dir = root / "custom_nodes" / "h3_shot_director" / "web"
    sources = {}
    for name in WEB_FILES:
        path = web_dir / name
        if not path.is_file():
            print("[FAIL] 前端文件不存在：%s" % name)
            return 1
        sources[name] = _strip_module_syntax(path.read_text(encoding="utf-8"))

    browser = _find_browser()
    if not browser:
        print("[SKIP] 没找到 Edge / Chrome，跳过 JS 语法体检。")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "js_check.html"
        html_path.write_text(_build_html(sources), encoding="utf-8")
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
        print("[FAIL] 浏览器没吐出体检结果（--dump-dom 无输出）。")
        print((result.stderr or "")[-800:])
        return 1

    report = html_mod.unescape(match.group(1)).strip()
    print(report)
    failed = [line for line in report.splitlines() if line.startswith("FAIL")]
    if failed:
        print("[FAIL] %d 个前端文件语法不过。" % len(failed))
        return 1
    print("[OK] %d 个前端文件语法通过。" % len(sources))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
