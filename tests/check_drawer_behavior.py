"""抽屉开合状态的真浏览器行为体检。

抽屉每次重绘都会被重建（renderEditor 走 replaceChildren），用户改一个下拉就会
触发一次重建。bindDrawer 负责把「用户开合过」这件事记住并在重建后还原。

光看代码不够：toggle 是**异步事件**，重建发生在事件派发之前还是之后，
只有真浏览器说了算。所以这里把 h3sd_common.js 里**真实的**抽屉状态代码抽出来，
在无头 Edge 里跑一遍真实交互路径：

    S1  点开抽屉 → 改下拉 → 重建后仍然展开
    S2  手动收起 → 改下拉 → 重建后仍然收起
    S3  两个分镜各记各的，互不影响
    S4  默认展开的抽屉（镜头设定）改下拉后仍然展开
    S5  点开抽屉后**不等 toggle 派发**就改下拉（竞态），仍然展开
    S6  resetDrawerStates() 之后回到默认值

用法::

    python tests/check_drawer_behavior.py [项目根目录]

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

#: 抽屉状态代码块的起点标记（h3sd_common.js 里那一整段）。
BLOCK_START = "const drawerOpenByShot = new Map();"
BLOCK_END = "export function resetDrawerStates()"

#: 真浏览器里要跑的交互脚本。用单引号写，别用反引号（外层是 Python 三引号）。
RUNNER_JS = r'''
(async function () {
  const out = [];
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const ok = (cond, name, extra) => {
    out.push((cond ? "OK   " : "FAIL ") + name + (extra ? " | " + extra : ""));
  };
  const container = document.createElement("div");
  document.body.appendChild(container);

  // 重建一次抽屉：结构照抄工作台里的声音与配乐抽屉（summary + 控件），
  // 控件的 change 事件触发整块重建 —— 这就是 renderEditor 的 replaceChildren。
  function build(shotId, key, defaultOpen) {
    container.replaceChildren();
    const details = document.createElement("details");
    details.className = "h3sd-drawer";
    const summary = document.createElement("summary");
    summary.textContent = "声音与配乐";
    details.appendChild(summary);
    const picker = document.createElement("select");
    picker.appendChild(new Option("A", "A"));
    picker.appendChild(new Option("B", "B"));
    picker.addEventListener("change", () => {
      build(shotId, key, defaultOpen);
    });
    details.appendChild(picker);
    // 与工作台一致：先建好抽屉、再 bindDrawer，最后才插进容器。
    bindDrawer(details, { key: key, defaultOpen: defaultOpen, shotId: shotId });
    container.appendChild(details);
    return details;
  }
  const current = () => container.querySelector("details");
  const pick = (details) => details.querySelector("select");

  // S1 打开后改下拉，重建后仍然展开
  let details = build("s1", "sound", false);
  details.querySelector("summary").click();
  await sleep(40);
  ok(details.open === true, "S1a 用户点开抽屉后确实展开");
  pick(details).value = "B";
  pick(details).dispatchEvent(new Event("change"));
  await sleep(40);
  ok(current().open === true, "S1b 改下拉重建后抽屉仍然展开");

  // S2 手动收起后改下拉，仍然保持收起（用独立分镜，不继承前面的状态）
  details = build("s2", "sound", false);
  details.querySelector("summary").click();
  await sleep(40);
  details.querySelector("summary").click();
  await sleep(40);
  ok(details.open === false, "S2a 用户手动收起后确实收起了");
  pick(details).value = "B";
  pick(details).dispatchEvent(new Event("change"));
  await sleep(40);
  ok(current().open === false, "S2b 收起后改下拉仍保持收起");

  // S3 两个分镜各记各的
  details = build("s3", "sound", false);
  details.querySelector("summary").click();
  await sleep(40);
  build("s4", "sound", false);
  await sleep(40);
  ok(current().open === false, "S3a 另一个分镜的抽屉默认收起");
  build("s3", "sound", false);
  await sleep(40);
  ok(current().open === true, "S3b 切回原分镜仍然展开");

  // S4 默认展开的抽屉（镜头设定）改下拉后仍然展开
  details = build("s5", "lens", true);
  await sleep(40);
  ok(current().open === true, "S4a 默认展开的抽屉默认就是展开");
  pick(details).value = "B";
  pick(details).dispatchEvent(new Event("change"));
  await sleep(40);
  ok(current().open === true, "S4b 改下拉重建后仍然展开");

  // S5 竞态：点开抽屉后不等 toggle 派发，立刻改下拉
  details = build("s6", "sound", false);
  details.querySelector("summary").click();
  pick(details).value = "B";
  pick(details).dispatchEvent(new Event("change"));
  await sleep(60);
  ok(current().open === true, "S5 打开后立刻改下拉也不关（toggle 竞态）");

  // S6 resetDrawerStates 之后回到默认值
  resetDrawerStates();
  build("s1", "sound", false);
  await sleep(40);
  ok(current().open === false, "S6 resetDrawerStates 之后回到默认值");

  document.getElementById("out").textContent = out.join("\n");
})();
'''


def _extract_drawer_block(source: str) -> str:
    """从 h3sd_common.js 里抽出抽屉状态的真实代码（去掉 export 关键字）。"""
    start = source.index(BLOCK_START)
    fn_start = source.index(BLOCK_END, start)
    index = source.index("{", fn_start)
    depth = 0
    while True:
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index + 1
                break
        index += 1
    block = source[start:end]
    return block.replace("export function ", "function ")


def _find_browser():
    for candidate in BROWSERS:
        if Path(candidate).is_file():
            return candidate
    return None


def _build_html(block: str) -> str:
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        "<script>" + block + "</" + "script>"
        "<script>" + RUNNER_JS + "</" + "script>"
    )


def main(argv):
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    source_path = root / "custom_nodes" / "h3_shot_director" / "web" / "h3sd_common.js"
    if not source_path.is_file():
        print("[FAIL] 找不到 %s" % source_path)
        return 1
    block = _extract_drawer_block(source_path.read_text(encoding="utf-8"))

    browser = _find_browser()
    if not browser:
        print("[SKIP] 没找到 Edge / Chrome，跳过抽屉行为体检。")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "drawer_check.html"
        html_path.write_text(_build_html(block), encoding="utf-8")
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
        print("[FAIL] %d 项抽屉行为不对。" % len(failed))
        return 1
    print("[OK] 抽屉开合状态在真浏览器里全部符合预期。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
