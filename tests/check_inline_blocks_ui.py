# -*- coding: utf-8 -*-
"""真浏览器自测：内联块（台词块／画面文字块）的镜像层、点击命中、复制剥离、插入。

为什么要有这个脚本：

* 语法检查、单测、源码契约都绿，界面照样可以是坏的。
* 镜像层与 textarea 必须渲染**完全相同的字符** —— 差一个字符，
  光标就会和可见文字错位（用户实测过的坑）。这条只有真浏览器能验。
* 点块命中靠的是「光标落在哪几个字之间」，脚本算一遍，最省事。

不是 pytest 风格（和 check_dom_panel.py 一样是独立脚本），
tests/run_tests.py 不收它，要手动跑：

    python tests/check_inline_blocks_ui.py

机器上没有 Edge 或没装 ComfyUI 就 SKIP，不算失败。
"""

from __future__ import annotations

import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path


#: 已安装的 ComfyUI 根目录（与 check_dom_panel.py 同源）。
COMFY_CANDIDATES = (
    Path("G:/tools/ComfyUI_windows_portable/ComfyUI"),
)

#: Edge 候选路径。
EDGE_CANDIDATES = (
    Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    Path(os.path.expandvars(r"%LOCALAPPDATA%/Microsoft/Edge/Application/msedge.exe")),
)

#: 页面里那份被测脚本（已安装副本的前端）。
TEST_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>t</title></head>
<body><pre id="out">pending</pre>
<script type="module">
const out = document.getElementById("out");
try {
  const BASE = "/custom_nodes/h3_shot_director/web/";
  const common = await import(BASE + "h3sd_common.js");
  const OPEN = "\u00ab\u53f0\u8bcd:d1\u00bb";
  const CLOSE = "\u00ab/\u53f0\u8bcd\u00bb";
  const TEXT = "\u4f60\u7ec8\u4e8e\u6765\u4e86\u3002";
  const LEAD = "\u4e3b\u89d2\u8bf4\uff1a";
  const full = LEAD + OPEN + TEXT + CLOSE;

  let clicked = null;
  const box = common.promptBox({
    value: full,
    onChange(){}, onCommit(){},
    onBlockClick(block){ clicked = { id: block.id, kind: block.kind, content: block.content }; },
  });
  document.body.prepend(box.wrap);
  box.refresh();

  const overlay = box.wrap.querySelector(".h3sd-highlight");
  const chips = [...overlay.querySelectorAll(".h3sd-block-chip")];
  const delims = [...overlay.querySelectorAll(".h3sd-block-delim")];

  // 1) 点块：光标落在块的内容里 → onBlockClick 命中。
  const caret = full.indexOf(TEXT) + 2;
  box.input.focus();
  box.input.setSelectionRange(caret, caret);
  box.input.dispatchEvent(new MouseEvent("click", { bubbles: true }));

  // 2) 复制：定界符要剥掉。
  const store = {};
  const dt = { data: store, setData(type, value){ this.data[type] = value; } };
  const copyEvent = new Event("copy", { bubbles: true, cancelable: true });
  Object.defineProperty(copyEvent, "clipboardData", { value: dt });
  box.input.setSelectionRange(0, full.length);
  box.input.dispatchEvent(copyEvent);

  // 3) 插入：定界符插进最后一行，光标落在两个定界符之间。
  const rbox = common.promptRowBox({
    rows: [{ start: 0, end: 5, text: "" }],
    duration: 5,
    onChange(){}, onCommit(){},
  });
  document.body.prepend(rbox.wrap);
  rbox.insertBlock("dialogue", "d1");
  const rowInput = rbox.wrap.querySelector("textarea");
  const rowValue = rowInput.value;
  const rowCaret = rowInput.selectionStart;

  // 4) 扫描规则：不成对 → 退回纯文本。
  const unpaired = common.scanInlineBlocks(OPEN + TEXT);
  const blocks = common.scanInlineBlocks(full);
  const visible = common.scanInlineBlocks("\u00ab\u6587\u5b57:v1\u00bb\u8425\u4e1a\u4e2d\u00ab/\u6587\u5b57\u00bb");

  out.textContent = JSON.stringify({
    sameChars: overlay.textContent === full,
    overlayLen: overlay.textContent.length,
    valueLen: full.length,
    chipCount: chips.length,
    chipText: chips.map((item) => item.textContent),
    chipClass: chips.map((item) => item.className),
    delimCount: delims.length,
    delimText: delims.map((item) => item.textContent),
    clicked,
    copied: store["text/plain"] ?? null,
    rowValue,
    rowCaret,
    rowCaretInside: rowCaret === OPEN.length,
    unpairedCount: unpaired.length,
    blockCount: blocks.length,
    blockKind: blocks[0] ? blocks[0].kind : null,
    blockId: blocks[0] ? blocks[0].id : null,
    blockContent: blocks[0] ? blocks[0].content : null,
    visibleCount: visible.length,
    visibleKind: visible[0] ? visible[0].kind : null,
    stripped: common.stripInlineBlockMarkers(full),
  });
} catch (e) {
  out.textContent = "ERR " + ((e && e.stack) || e);
}
</script></body></html>"""

#: ComfyUI 前端的 api.js 由前端包提供，本地目录里没有，这里用桩顶替。
API_STUB = """export const api = {
  apiURL: (p) => String(p || ""),
  fetchApi: async () => ({}),
  addEventListener: () => {},
  dispatchEvent: () => {},
  onProgress: () => {},
};
"""


def _find(candidates) -> Path | None:
    for item in candidates:
        if item.exists():
            return item
    return None


_COMFY_ROOT = Path(".")


class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(_COMFY_ROOT), **kwargs)

    def do_GET(self):
        if self.path.startswith("/custom_nodes/scripts/api.js"):
            body = API_STUB.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__test"):
            body = TEST_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, *args):
        pass


def run() -> dict:
    comfy = _find(COMFY_CANDIDATES)
    if comfy is None:
        print("[SKIP] 没找到 ComfyUI 安装目录，跳过真浏览器自测。")
        return {}
    edge = _find(EDGE_CANDIDATES)
    if edge is None:
        print("[SKIP] 没找到 Edge，跳过真浏览器自测。")
        return {}

    global _COMFY_ROOT
    _COMFY_ROOT = comfy
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    time.sleep(0.3)
    try:
        profile = os.path.join(os.environ.get("TEMP", "."), "edge_h3sd_inline_profile")
        proc = subprocess.run(
            [
                str(edge),
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-proxy-server",
                "--window-size=1600,1400",
                "--user-data-dir=" + profile,
                "--virtual-time-budget=15000",
                "--dump-dom",
                "http://127.0.0.1:%d/__test" % port,
            ],
            capture_output=True,
            timeout=180,
        )
    finally:
        httpd.shutdown()
    html = proc.stdout.decode("utf-8", errors="replace")
    found = re.search(r'<pre id="out">(.*?)</pre>', html, re.S)
    if not found:
        raise AssertionError(
            "页面没跑出结果：" + proc.stderr.decode("utf-8", errors="replace")[:400]
        )
    text = found.group(1)
    if text.startswith("ERR"):
        raise AssertionError("页面上报错了：" + text[:600])
    return json.loads(text)


def main() -> int:
    result = run()
    if not result:
        return 0
    assert result["sameChars"], (
        "镜像层与输入框的字符不一致（光标会错位）：%s vs %s"
        % (result["overlayLen"], result["valueLen"])
    )
    assert result["chipCount"] == 1, "内联块没有渲染成 chip：%s" % json.dumps(result, ensure_ascii=False)
    assert result["chipText"] == ["你终于来了。"], "chip 里显示的不是台词原文：%s" % result["chipText"]
    assert "h3sd-block-dialogue" in (result["chipClass"] or [""])[0], "chip 的类名不对：%s" % result["chipClass"]
    assert result["delimCount"] == 2, "定界符应该两段（开＋闭）：%s" % result["delimText"]
    assert result["clicked"], "点块没有命中（onBlockClick 没触发）"
    assert result["clicked"]["id"] == "d1", "命中的块 id 不对：%s" % result["clicked"]
    assert result["clicked"]["kind"] == "dialogue", "命中的块类型不对：%s" % result["clicked"]
    assert result["clicked"]["content"] == "你终于来了。", "命中的块内容不对：%s" % result["clicked"]
    assert result["copied"] == "主角说：你终于来了。", (
        "复制没有剥掉定界符：%r" % result["copied"]
    )
    assert result["rowValue"].startswith("«台词:d1»"), (
        "插入的定界符不对：%r" % result["rowValue"]
    )
    assert result["rowCaretInside"], "插入后光标没落在两个定界符之间：%s" % result["rowCaret"]
    assert result["unpairedCount"] == 0, "不成对的定界符被当成了块：%s" % result["unpairedCount"]
    assert result["blockCount"] == 1 and result["blockKind"] == "dialogue", "扫描规则不对"
    assert result["blockContent"] == "你终于来了。", "扫描出来的内容不对"
    assert result["visibleCount"] == 1 and result["visibleKind"] == "visible_text", "画面文字块没认出来"
    assert result["stripped"] == "主角说：你终于来了。", "剥定界符的结果不对"
    print("[OK] 镜像层与输入框字符完全一致（%d 字，光标不错位）" % result["valueLen"])
    print("[OK] 块渲染成 chip：%s（类名 %s）" % (result["chipText"][0], result["chipClass"][0]))
    print("[OK] 点块命中：id=%s kind=%s" % (result["clicked"]["id"], result["clicked"]["kind"]))
    print("[OK] 复制剥掉定界符：%s" % result["copied"])
    print("[OK] 插入后光标落在定界符之间")
    return 0


if __name__ == "__main__":
    sys.exit(main())
