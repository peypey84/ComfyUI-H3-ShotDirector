"""台词块／画面文字块的秒数必须跟着时间轴走（真浏览器跑一遍 JS）。

块写在哪一行，就属于那一行的时间段。本镜时长一改、行边界一挪，
浮框里的「起始秒／结束秒」跟着变 —— 否则浮框还写着旧秒数，
送进 H3 的台词时间却按新时间段走，界面上对不上。

所以这里把 h3sd_common.js 整份搬进无头 Edge，跑六条真实路径：

    S1  时长 5 → 8：跟着行的块，秒数变成 0–8
    S2  用户自己填过的秒数：保留（只钳制回行区间）
    S3  行边界挪动：块跟着那一行走
    S4  新建块的默认秒数＝所在行的起止
    S5  超出行区间的秒数被钳制
    S6  重复同步不改变结果（幂等）

用法::

    python tests/check_inline_block_times.py [项目根目录]

没找到 Edge / Chrome 就跳过（这台机器可能没装浏览器）。
"""

from __future__ import annotations

import html as html_mod
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

#: 真浏览器里要跑的路径。用单引号写，别用反引号（外层是 Python 三引号）。
RUNNER_JS = r"""
(function () {
  const out = [];
  const ok = (cond, name, extra) => {
    out.push((cond ? "OK   " : "FAIL ") + name + (extra ? " | " + extra : ""));
  };

  const open = inlineBlockMarker("dialogue", "d1");
  const close = inlineBlockEndMarker();
  const text = open + "你好" + close;

  // S1 本镜时长 5 → 8：跟着行的块，秒数变成 0–8
  const shot = { inline_blocks: [{ id: "d1", kind: "dialogue", start: 0, end: 5 }] };
  const oldRows = [{ start: 0, end: 5, text: text }];
  const newRows = normalizePromptRows(oldRows, 8);
  ok(newRows[0].end === 8, "S0a 时长改到 8 秒后末行结束＝8", String(newRows[0].end));
  const touched = syncInlineBlockTimes(shot, oldRows, newRows);
  ok(touched === 1, "S1a 跟着行的块被同步了", "touched=" + touched);
  ok(
    shot.inline_blocks[0].start === 0 && shot.inline_blocks[0].end === 8,
    "S1b 块的秒数变成 0–8",
    JSON.stringify(shot.inline_blocks[0]),
  );

  // S2 用户自己填过的秒数：保留（只钳制回行区间）
  const shot2 = { inline_blocks: [{ id: "d1", kind: "dialogue", start: 1, end: 3 }] };
  syncInlineBlockTimes(shot2, oldRows, newRows);
  ok(
    shot2.inline_blocks[0].start === 1 && shot2.inline_blocks[0].end === 3,
    "S2 自己填的秒数保留",
    JSON.stringify(shot2.inline_blocks[0]),
  );

  // S3 行边界挪动：块跟着那一行走
  const text2 = inlineBlockMarker("dialogue", "d2") + "再见" + inlineBlockEndMarker();
  const shot3 = { inline_blocks: [{ id: "d2", kind: "dialogue", start: 2, end: 5 }] };
  const oldRows3 = [
    { start: 0, end: 2, text: "第一行" },
    { start: 2, end: 5, text: text2 },
  ];
  const newRows3 = [
    { start: 0, end: 1, text: "第一行" },
    { start: 1, end: 5, text: text2 },
  ];
  syncInlineBlockTimes(shot3, oldRows3, newRows3);
  ok(
    shot3.inline_blocks[0].start === 1 && shot3.inline_blocks[0].end === 5,
    "S3 行边界挪动后块跟着走",
    JSON.stringify(shot3.inline_blocks[0]),
  );

  // S4 新建块的默认秒数＝所在行的起止
  const times = inlineBlockRowTimes(oldRows3, "d2");
  ok(
    !!times && times.start === 2 && times.end === 5,
    "S4 新块默认秒数＝所在行的起止",
    JSON.stringify(times),
  );

  // S5 超出行区间的秒数被钳制
  const shot5 = { inline_blocks: [{ id: "d1", kind: "dialogue", start: 0, end: 9 }] };
  syncInlineBlockTimes(shot5, oldRows, newRows);
  ok(
    shot5.inline_blocks[0].start === 0 && shot5.inline_blocks[0].end === 8,
    "S5 超出行区间的秒数被钳制",
    JSON.stringify(shot5.inline_blocks[0]),
  );

  // S6 幂等：再同步一次不再变化
  const before = JSON.stringify(shot.inline_blocks[0]);
  syncInlineBlockTimes(shot, newRows, newRows);
  ok(
    JSON.stringify(shot.inline_blocks[0]) === before,
    "S6 重复同步不改变结果",
    before,
  );

  document.getElementById("out").textContent = out.join("\n");
})();
"""


def _strip_module_syntax(source: str) -> str:
    """剥掉 import / export，剩下的就是普通脚本。"""

    source = re.sub(
        r"(?ms)^[ \t]*import\b[^;]*?from\s*['\"][^'\"]+['\"]\s*;",
        "",
        source,
    )
    source = re.sub(r"(?m)^[ \t]*import\s*['\"][^'\"]+['\"]\s*;", "", source)
    source = re.sub(r"(?m)^[ \t]*export\s*\{[^}]*\}[ \t]*;?[ \t]*$", "", source)
    source = re.sub(
        r"(?m)^([ \t]*)export\s+(async\s+)?(function|const|let|var|class)\b",
        r"\1\2\3",
        source,
    )
    return source


def _find_browser():
    for candidate in BROWSERS:
        if Path(candidate).is_file():
            return candidate
    return None


def _build_html(code: str) -> str:
    safe = code.replace("</script", "<" + chr(92) + "/script")
    runner = RUNNER_JS.replace("</script", "<" + chr(92) + "/script")
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        + "<script>"
        + "const api = { fetchApi: async function () { return { json: async function () { return {}; } }; } };"
        + safe
        + "</script>"
        + "<script>"
        + runner
        + "</script>"
    )


def main(argv) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    common = (root / "custom_nodes" / "h3_shot_director" / "web" / "h3sd_common.js").read_text(
        encoding="utf-8"
    )
    code = _strip_module_syntax(common)

    browser = _find_browser()
    if not browser:
        print("[SKIP] 没找到 Edge / Chrome，跳过块秒数行为体检。")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "block_times.html"
        html_path.write_text(_build_html(code), encoding="utf-8")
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
        print((result.stderr or "")[-1200:])
        return 1

    report = html_mod.unescape(match.group(1)).strip()
    print(report)
    failed = [line for line in report.splitlines() if line.startswith("FAIL")]
    if failed:
        print("[FAIL] %d 条路径不对。" % len(failed))
        return 1
    print("[OK] 块秒数同步：%d 条路径全过。" % len(report.splitlines()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
