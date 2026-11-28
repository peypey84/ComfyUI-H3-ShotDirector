"""真浏览器自测：主体清单的增删行 + @ 菜单里的主体缩略图。

为什么要有这个脚本：

* 语法检查、单测、源码契约都绿，界面照样可以是坏的。
  本轮踩过：主体面板是**一次性构建**的 DOM，「＋添加主体」只往数组里
  push，界面不会长出新行——测试全过，点了没反应。
* 所以这里用**真浏览器**（Edge 无头）把已安装副本的前端跑一遍，
  真的点一次按钮，数一数 DOM 里到底有几行。

不是 pytest 风格（和 check_live_install.py 一样是独立脚本），
tests/run_tests.py 不收它，要手动跑：

    python tests/check_dom_panel.py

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


#: 已安装的 ComfyUI 根目录（与 check_live_install.py 同源）。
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
  const usage = await import(BASE + "h3sd_usage.js");
  const common = await import(BASE + "h3sd_common.js");
  const state = { materials: { pool: [ { id: "m1", kind: "image", alias: "@hero", filename: "hero.png" } ] } };
  const shot = { subjects: [ { id: "s1", name: "heroine", category: "people_animals_objects",
                              description: "long dark hair", pool_ids: ["m1"] } ] };
  const panel = usage.subjectPanel({ state, shot, onChange(){}, onPick(){}, onCommit(){} });
  document.body.appendChild(panel);
  const list = panel.querySelector(".h3sd-subject-list");
  const before = list.children.length;
  const mentions = common.subjectMentions(state, shot);
  const thumb = mentions.length ? mentions[0].filename : null;
  const pbox = common.promptBox({
    value: "", placeholder: "",
    mentions: () => common.subjectMentions(state, shot),
    candidates: () => common.subjectMentions(state, shot),
    onChange(){}, onCommit(){},
  });
  // 放到页面最前面：浮层菜单在锚点跑出视口时会自动收起，测试元素必须够高。
  document.body.prepend(pbox.wrap);
  pbox.input.focus();
  pbox.input.value = "@";
  pbox.input.setSelectionRange(1, 1);
  pbox.input.dispatchEvent(new Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 300));
  const menus = [...document.querySelectorAll(".h3sd-mentions")];
  const item = menus.map(m => m.querySelector(".h3sd-mention")).find(Boolean);
  const media = item ? item.querySelector(".h3sd-mention-media") : null;
  const img = media ? media.querySelector("img") : null;
  const findAdd = () => [...panel.querySelectorAll("button")]
    .find(b => b.textContent.includes("\u6dfb\u52a0\u4e3b\u4f53"));
  findAdd().click();
  const afterAdd = list.children.length;
  findAdd().click();
  const afterAdd2 = list.children.length;
  // 删最后一行（新建的空行）：留着有名字的主体，后面的 @ 菜单才有候选。
  const rowEls = [...list.querySelectorAll(".h3sd-subject-row")];
  rowEls[rowEls.length - 1].querySelector("button.danger").click();
  const afterDel = list.children.length;
  // 场景 A：选完一个 @ 引用后立刻再敲一个 @，菜单还要能弹出来。
  const visibleItems = () => [...document.querySelectorAll(".h3sd-mentions")]
    .filter(m => !m.hidden)
    .flatMap(m => [...m.querySelectorAll(".h3sd-mention")]);
  // 上面的按钮点击让输入框失焦，菜单被收起来了：这里重新触发一次输入。
  pbox.input.focus();
  pbox.input.value = "@";
  pbox.input.setSelectionRange(1, 1);
  pbox.input.dispatchEvent(new Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 200));
  const menuFirst = visibleItems().length;
  const firstItem = visibleItems()[0];
  if (firstItem) firstItem.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
  await new Promise(r => setTimeout(r, 150));
  const afterPick = pbox.input.value;
  pbox.input.value = afterPick + "@";
  pbox.input.setSelectionRange(pbox.input.value.length, pbox.input.value.length);
  pbox.input.dispatchEvent(new Event("input", { bubbles: true }));
  await new Promise(r => setTimeout(r, 250));
  const menuSecond = visibleItems().length;
  // 场景 B：多行内容建出来的框要能自己撑高（切换分镜会重建框）。
  const NL = String.fromCharCode(10);
  const single = common.promptBox({ value: "one line", onChange(){}, onCommit(){} });
  document.body.prepend(single.wrap);
  const multi = common.promptBox({ value: ["l1","l2","l3","l4","l5"].join(NL), onChange(){}, onCommit(){} });
  document.body.prepend(multi.wrap);
  const multiRows = multi.input.rows;
  // 在 DOM 里校准一次高度：grow 走的就是这条路。
  single.refresh();
  multi.refresh();
  const singleHeight = single.input.offsetHeight;
  const multiHeight = multi.input.offsetHeight;
  const diag = {
    mentionsNow: common.subjectMentions(state, shot).length,
    subjectsNow: shot.subjects.length,
    fragNow: JSON.stringify(common.mentionFragment(pbox.input)),
    menuCount: document.querySelectorAll(".h3sd-mentions").length,
    visibleMenuCount: [...document.querySelectorAll(".h3sd-mentions")].filter(m => !m.hidden).length,
    itemCount: document.querySelectorAll(".h3sd-mention").length,
  };
  out.textContent = JSON.stringify({ before, afterAdd, afterAdd2, afterDel,
                                   shotSubjects: shot.subjects.length,
                                   thumb, hasImg: Boolean(img),
                                   imgSrc: img ? img.getAttribute("src") : null,
                                   menuFirst, menuSecond, afterPick,
                                   singleHeight, multiHeight, multiRows, diag });
} catch (e) {
  out.textContent = "ERR " + ((e && e.stack) || e);
}
</script></body></html>"""

#: ComfyUI 前端的 api.js 由前端包提供，本地目录里没有，这里用桩顶替。
#: 只需要 apiURL：viewUrl 拼 /view?filename=... 用它。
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


#: run() 里设定的 ComfyUI 根目录（Handler 建实例时还没有 server 属性）。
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
        profile = os.path.join(os.environ.get("TEMP", "."), "edge_h3sd_profile")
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
        raise AssertionError("页面没跑出结果：" + proc.stderr.decode("utf-8", errors="replace")[:400])
    text = found.group(1)
    if text.startswith("ERR"):
        raise AssertionError("页面上报错了：" + text[:600])
    return json.loads(text)


def main() -> int:
    result = run()
    if not result:
        return 0
    assert result["before"] == 1, "初始应该只有 1 行，实际 %s" % result["before"]
    assert result["afterAdd"] == 2, "点一次添加应该 2 行，实际 %s" % result["afterAdd"]
    assert result["afterAdd2"] == 3, "点两次添加应该 3 行，实际 %s" % result["afterAdd2"]
    assert result["afterDel"] == 2, "删一次应该剩 2 行，实际 %s" % result["afterDel"]
    assert result["shotSubjects"] == 2, "状态里的主体数应为 2，实际 %s" % result["shotSubjects"]
    assert result["thumb"] == "hero.png", "主体候选没取绑定图，实际 %r" % result["thumb"]
    assert result["hasImg"], "@ 菜单里主体没有缩略图"
    assert result["menuFirst"] > 0, "输入 @ 之后菜单没有候选：" + json.dumps(result, ensure_ascii=False)
    assert result["afterPick"].startswith("@"), "选中主体后没有插进提示词：" + repr(result["afterPick"])
    assert result["menuSecond"] > 0, "选完立刻再输入 @，菜单弹不出来了"
    assert result["multiRows"] >= 5, "多行内容的初始行数不够：%s" % result["multiRows"]
    assert result["multiHeight"] > result["singleHeight"] + 40, (
        "多行内容没撑高：单行 %s，多行 %s" % (result["singleHeight"], result["multiHeight"]))
    print("[OK] 主体面板：添加 1→2→3、删除 3→2，DOM 真的变了")
    print("[OK] @ 菜单：主体缩略图 = " + str(result["imgSrc"]))
    print("[OK] @ 菜单：选完再输入 @ 仍能弹出（%d 项）" % result["menuSecond"])
    print("[OK] 自动增高：单行 %spx → 多行 %spx" % (result["singleHeight"], result["multiHeight"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
