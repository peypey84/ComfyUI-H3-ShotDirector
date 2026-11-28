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

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
sys.path.insert(0, str(EXT_DIR))

import control_desk_dialogue as dlg  # noqa: E402

#: 期望的定界符（后端口径）：页面里算出来的必须与它逐字一致。
EXPECTED_OPEN = dlg.block_marker("dialogue", "d1")
EXPECTED_CLOSE = dlg.block_end_marker("dialogue")
EXPECTED_OPEN_TEXT = dlg.block_marker("visible_text", "v1")
EXPECTED_PLACEHOLDER = dlg.BLOCK_PLACEHOLDER
LEAD = "主角说："
TEXT = "你终于来了。"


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
  const M = __MARKERS__;
  const OPEN = common.inlineBlockMarker("dialogue", "d1");
  const CLOSE = common.inlineBlockEndMarker();
  const OPEN_TEXT = common.inlineBlockMarker("visible_text", "v1");
  const PH = common.INLINE_BLOCK_PLACEHOLDER;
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

  // 0) 定界符零宽：块紧贴引导语，中间不留空白（用户实测截图那处）。
  const cs = getComputedStyle(box.input);
  const contentLeft = box.input.getBoundingClientRect().left
    + parseFloat(cs.borderLeftWidth) + parseFloat(cs.paddingLeft);
  const probe = document.createElement("span");
  probe.style.cssText = "position:absolute;visibility:hidden;white-space:pre;font:" + cs.font + ";";
  probe.textContent = LEAD;
  document.body.appendChild(probe);
  const leadWidth = probe.getBoundingClientRect().width;
  probe.remove();
  const chipLeft = chips[0].getBoundingClientRect().left;
  const gap = chipLeft - contentLeft - leadWidth;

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

  // 3) 插入：定界符插进最后一行，光标落在两个定界符之间；空块要看得见。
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
  const rowChip = rbox.wrap.querySelector(".h3sd-block-chip");
  const rowChipWidth = rowChip ? rowChip.getBoundingClientRect().width : 0;
  const rowChipText = rowChip ? rowChip.textContent : "";

  // 4) 扫描规则：不成对 → 退回纯文本；旧格式照样认。
  const unpaired = common.scanInlineBlocks(OPEN + TEXT);
  const blocks = common.scanInlineBlocks(full);
  const visible = common.scanInlineBlocks(OPEN_TEXT + "\u8425\u4e1a\u4e2d" + CLOSE);
  const legacy = common.scanInlineBlocks("\u00ab\u53f0\u8bcd:d1\u00bb\u4f60\u597d\u00ab/\u53f0\u8bcd\u00bb");

  // 5) 占位符：光标在占位符前／后打字，占位符都要立刻让位；空块 → 占位符补回。
  const typedBefore = common.normaliseInlineContent(
    LEAD + OPEN + "\u4f60\u597d" + PH + CLOSE,
    LEAD.length + OPEN.length + 2
  );
  const typedAfter = common.normaliseInlineContent(
    LEAD + OPEN + PH + "\u4f60\u597d" + CLOSE,
    LEAD.length + OPEN.length + PH.length + 2
  );
  const refilled = common.normaliseInlineContent(LEAD + OPEN + CLOSE, 0);

  // 6) 块不能套块：光标在块里插新块 → 新块落在那个块**后面**。
  const nested = common.promptRowBox({
    rows: [{ start: 0, end: 5, text: LEAD + OPEN + TEXT + CLOSE }],
    duration: 5,
    onChange(){}, onCommit(){},
  });
  document.body.prepend(nested.wrap);
  const nestedInput = nested.wrap.querySelector("textarea");
  nestedInput.focus();
  nestedInput.setSelectionRange(LEAD.length + OPEN.length + 2, LEAD.length + OPEN.length + 2);
  nested.insertBlock("dialogue", "d9");
  const nestedBlocks = common.scanInlineBlocks(nestedInput.value);
  const nestedChips = [...nested.wrap.querySelectorAll(".h3sd-block-chip")].map(function (c) { return c.textContent; });

  // 7) 退出块输入：Esc 一次跳出块；方向键在块边界也一次跳出。
  let focusSeen = null;
  const exitBox = common.promptBox({
    value: LEAD + OPEN + TEXT + CLOSE,
    onChange(){}, onCommit(){},
    onBlockFocus(block){ focusSeen = block ? block.id : null; },
  });
  document.body.prepend(exitBox.wrap);
  const exitInput = exitBox.wrap.querySelector("textarea");
  const insideCaret = LEAD.length + OPEN.length + 2;
  exitInput.focus();
  exitInput.setSelectionRange(insideCaret, insideCaret);
  exitInput.dispatchEvent(new Event("select", { bubbles: true }));
  const focusInside = focusSeen;
  exitInput.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
  const escCaret = exitInput.selectionStart;
  const exitBlock = common.scanInlineBlocks(exitInput.value)[0];
  const escOutside = !!exitBlock && escCaret >= exitBlock.end;
  const focusOutside = focusSeen;
  const contentEnd = LEAD.length + OPEN.length + TEXT.length;
  exitInput.setSelectionRange(contentEnd, contentEnd);
  exitInput.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true, cancelable: true }));
  const arrowCaret = exitInput.selectionStart;
  const arrowOutside = !!exitBlock && arrowCaret >= exitBlock.end;

  // 8) ＋台词：选中的正文变成台词块（选中的字整段进块里）。
  const wrapBox = common.promptRowBox({
    rows: [{ start: 0, end: 5, text: LEAD + TEXT }],
    duration: 5,
    onChange(){}, onCommit(){},
  });
  document.body.prepend(wrapBox.wrap);
  const wrapInput = wrapBox.wrap.querySelector("textarea");
  wrapInput.focus();
  wrapInput.setSelectionRange(LEAD.length, LEAD.length + TEXT.length);
  const wrapResult = wrapBox.insertBlock("dialogue");
  const wrapBlocks = common.scanInlineBlocks(wrapInput.value);
  const wrapChips = [...wrapBox.wrap.querySelectorAll(".h3sd-block-chip")].map(function (c) { return c.textContent; });

  // 9) 选区落在已有块的内容里 → 把那个块改成另一种类（不套块）。
  const convBox = common.promptRowBox({
    rows: [{ start: 0, end: 5, text: LEAD + OPEN + TEXT + CLOSE }],
    duration: 5,
    onChange(){}, onCommit(){},
  });
  document.body.prepend(convBox.wrap);
  const convInput = convBox.wrap.querySelector("textarea");
  convInput.focus();
  convInput.setSelectionRange(LEAD.length + OPEN.length, LEAD.length + OPEN.length + TEXT.length);
  const convResult = convBox.insertBlock("visible_text");
  const convBlocks = common.scanInlineBlocks(convInput.value);

  // 10) 选区横跨定界符 → 不套块：正文一个字不动。
  const crossBox = common.promptRowBox({
    rows: [{ start: 0, end: 5, text: LEAD + OPEN + TEXT + CLOSE }],
    duration: 5,
    onChange(){}, onCommit(){},
  });
  document.body.prepend(crossBox.wrap);
  const crossInput = crossBox.wrap.querySelector("textarea");
  crossInput.focus();
  crossInput.setSelectionRange(LEAD.length + OPEN.length - 2, LEAD.length + OPEN.length + TEXT.length);
  const crossBefore = crossInput.value;
  const crossResult = crossBox.insertBlock("dialogue");
  const crossAfter = crossInput.value;

  // 11) 退格一次删掉整个块：零宽定界符不用一个一个啃。
  let removedId = null;
  const delBox = common.promptBox({
    value: LEAD + OPEN + TEXT + CLOSE,
    onChange(){}, onCommit(){},
    onBlockRemoved(id){ removedId = id; },
  });
  document.body.prepend(delBox.wrap);
  const delInput = delBox.wrap.querySelector("textarea");
  const delCaret = LEAD.length + OPEN.length + 2;
  delInput.focus();
  delInput.setSelectionRange(delCaret, delCaret);
  delInput.dispatchEvent(new KeyboardEvent("keydown", { key: "Backspace", bubbles: true, cancelable: true }));
  const afterDelete = delInput.value;
  const deleteBlocks = common.scanInlineBlocks(afterDelete);
  const deletedId = removedId;

  // 有选区时不动手：用户是在改字，选中什么删什么。
  let removedId2 = null;
  const selBox = common.promptBox({
    value: LEAD + OPEN + TEXT + CLOSE,
    onChange(){}, onCommit(){},
    onBlockRemoved(id){ removedId2 = id; },
  });
  document.body.prepend(selBox.wrap);
  const selInput = selBox.wrap.querySelector("textarea");
  selInput.focus();
  selInput.setSelectionRange(LEAD.length + OPEN.length, LEAD.length + OPEN.length + 2);
  selInput.dispatchEvent(new KeyboardEvent("keydown", { key: "Backspace", bubbles: true, cancelable: true }));
  const afterSelect = selInput.value;

  out.textContent = JSON.stringify({
    markerMatchesBackend: OPEN === M.open && CLOSE === M.close && OPEN_TEXT === M.openText,
    sameChars: overlay.textContent === full,
    overlayLen: overlay.textContent.length,
    valueLen: full.length,
    chipCount: chips.length,
    chipText: chips.map((item) => item.textContent),
    chipClass: chips.map((item) => item.className),
    delimCount: delims.length,
    gap: Math.round(gap * 100) / 100,
    clicked,
    copied: store["text/plain"] ?? null,
    rowValue,
    rowCaret,
    rowCaretInside: rowCaret === OPEN.length,
    rowChipWidth: Math.round(rowChipWidth * 100) / 100,
    rowChipText,
    unpairedCount: unpaired.length,
    blockCount: blocks.length,
    blockKind: blocks[0] ? blocks[0].kind : null,
    blockId: blocks[0] ? blocks[0].id : null,
    blockContent: blocks[0] ? blocks[0].content : null,
    visibleCount: visible.length,
    visibleKind: visible[0] ? visible[0].kind : null,
    legacyCount: legacy.length,
    legacyId: legacy[0] ? legacy[0].id : null,
    stripped: common.stripInlineBlockMarkers(full),
    typedBefore: typedBefore.value,
    typedAfter: typedAfter.value,
    nestedCount: nestedBlocks.length,
    nestedChips: nestedChips,
    nestedText: nestedInput.value,
    typedCaretBefore: typedBefore.caret,
    typedCaretAfter: typedAfter.caret,
    refilledValue: refilled.value,
    focusInside: focusInside,
    focusOutside: focusOutside,
    escOutside: escOutside,
    escCaret: escCaret,
    arrowOutside: arrowOutside,
    arrowCaret: arrowCaret,
    wrapAction: wrapResult ? wrapResult.action : null,
    wrapId: wrapResult ? wrapResult.id : null,
    wrapValue: wrapInput.value,
    wrapCount: wrapBlocks.length,
    wrapKind: wrapBlocks[0] ? wrapBlocks[0].kind : null,
    wrapContent: wrapBlocks[0] ? wrapBlocks[0].content : null,
    wrapChips: wrapChips,
    convAction: convResult ? convResult.action : null,
    convPreviousId: convResult ? convResult.previousId : null,
    convId: convResult ? convResult.id : null,
    convCount: convBlocks.length,
    convKind: convBlocks[0] ? convBlocks[0].kind : null,
    convContent: convBlocks[0] ? convBlocks[0].content : null,
    crossAction: crossResult ? crossResult.action : null,
    crossUnchanged: crossBefore === crossAfter,
    afterDelete: afterDelete,
    deleteCount: deleteBlocks.length,
    deletedId: deletedId,
    afterSelect: afterSelect,
    removedId2: removedId2,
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
            markers = json.dumps(
                {
                    "open": EXPECTED_OPEN,
                    "close": EXPECTED_CLOSE,
                    "openText": EXPECTED_OPEN_TEXT,
                    "placeholder": EXPECTED_PLACEHOLDER,
                }
            )
            body = TEST_PAGE.replace("__MARKERS__", markers).encode("utf-8")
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
    assert result["markerMatchesBackend"], (
        "前后端定界符编码不一致：页面算出来的与后端不是同一串字符"
    )
    assert result["sameChars"], (
        "镜像层与输入框的字符不一致（光标会错位）：%s vs %s"
        % (result["overlayLen"], result["valueLen"])
    )
    assert result["chipCount"] == 1, "内联块没有渲染成 chip：%s" % json.dumps(result, ensure_ascii=False)
    assert result["chipText"] == [TEXT], "chip 里显示的不是台词原文：%s" % result["chipText"]
    assert "h3sd-block-dialogue" in (result["chipClass"] or [""])[0], "chip 的类名不对：%s" % result["chipClass"]
    assert result["delimCount"] == 2, "定界符应该两段（开＋闭）"
    assert abs(result["gap"]) <= 1.0, (
        "块前面留了空白（定界符占宽）：%.2f px" % result["gap"]
    )
    assert result["clicked"], "点块没有命中（onBlockClick 没触发）"
    assert result["clicked"]["id"] == "d1", "命中的块 id 不对：%s" % result["clicked"]
    assert result["clicked"]["kind"] == "dialogue", "命中的块类型不对：%s" % result["clicked"]
    assert result["clicked"]["content"] == TEXT, "命中的块内容不对：%s" % result["clicked"]
    assert result["copied"] == LEAD + TEXT, (
        "复制没有剥掉定界符：%r" % result["copied"]
    )
    assert result["rowValue"].startswith(EXPECTED_OPEN), (
        "插入的定界符不对：%r" % result["rowValue"]
    )
    assert result["rowCaretInside"], "插入后光标没落在两个定界符之间：%s" % result["rowCaret"]
    assert result["rowChipWidth"] > 0, "空块看不见（chip 没有宽度）：%s" % result["rowChipWidth"]
    assert result["rowChipText"] == EXPECTED_PLACEHOLDER, (
        "空块里没有占位符：%r" % result["rowChipText"]
    )
    assert result["unpairedCount"] == 0, "不成对的定界符被当成了块：%s" % result["unpairedCount"]
    assert result["blockCount"] == 1 and result["blockKind"] == "dialogue", "扫描规则不对"
    assert result["blockContent"] == TEXT, "扫描出来的内容不对"
    assert result["visibleCount"] == 1 and result["visibleKind"] == "visible_text", "画面文字块没认出来"
    assert result["legacyCount"] == 1 and result["legacyId"] == "d1", (
        "旧格式定界符没认出来（老项目会受影响）：%s" % result["legacyCount"]
    )
    assert result["stripped"] == LEAD + TEXT, "剥定界符的结果不对"
    assert result["typedBefore"] == LEAD + EXPECTED_OPEN + "你好" + EXPECTED_CLOSE, (
        "在占位符前面打字，占位符没让位：%r" % result["typedBefore"]
    )
    assert result["typedAfter"] == LEAD + EXPECTED_OPEN + "你好" + EXPECTED_CLOSE, (
        "在占位符后面打字，占位符没让位：%r" % result["typedAfter"]
    )
    assert result["typedCaretBefore"] == LEAD.__len__() + len(EXPECTED_OPEN) + 2, (
        "占位符前面打字后光标位置不对：%s" % result["typedCaretBefore"]
    )
    assert EXPECTED_PLACEHOLDER in result["refilledValue"], (
        "空块没补回占位符：%r" % result["refilledValue"]
    )
    assert result["nestedCount"] == 2, (
        "块套块了（插到别的块里面去了）：%r" % result["nestedText"]
    )
    assert result["nestedChips"] == [TEXT, EXPECTED_PLACEHOLDER], (
        "新块没落在原块后面：%r" % result["nestedChips"]
    )
    assert result["focusInside"] == "d1", (
        "光标在块里时没有上报所在的块：%s" % result["focusInside"]
    )
    assert result["escOutside"], (
        "Esc 没有把光标带出块：%s" % result["escCaret"]
    )
    assert result["focusOutside"] is None, (
        "Esc 之后还报着在块里：%s" % result["focusOutside"]
    )
    assert result["arrowOutside"], (
        "方向键没有一次跳出块（要连按好几次穿零宽定界符）：%s" % result["arrowCaret"]
    )
    assert result["wrapAction"] == "wrapped", (
        "选中的正文没有被包成块：%s" % result["wrapAction"]
    )
    assert result["wrapCount"] == 1 and result["wrapKind"] == "dialogue", (
        "包出来的块不对：%s" % json.dumps(result, ensure_ascii=False)
    )
    assert result["wrapContent"] == TEXT, (
        "包出来的块内容不对：%s" % result["wrapContent"]
    )
    assert result["wrapChips"] == [TEXT], (
        "包出来的块没渲染成 chip：%s" % result["wrapChips"]
    )
    assert result["wrapValue"] == LEAD + EXPECTED_OPEN + TEXT + EXPECTED_CLOSE, (
        "包块后的正文不对：%r" % result["wrapValue"]
    )
    assert result["convAction"] == "converted", (
        "已有块没有转成另一种类：%s" % result["convAction"]
    )
    assert result["convPreviousId"] == "d1", (
        "转块时旧 id 不对：%s" % result["convPreviousId"]
    )
    assert result["convCount"] == 1 and result["convKind"] == "visible_text", (
        "转块后的块不对：%s" % json.dumps(result, ensure_ascii=False)
    )
    assert result["convContent"] == TEXT, (
        "转块后内容丢了：%s" % result["convContent"]
    )
    assert result["crossAction"] == "blocked", (
        "选区跨到块上时没有拦住：%s" % result["crossAction"]
    )
    assert result["crossUnchanged"], "选区跨到块上时正文被改了"
    assert result["deleteCount"] == 0, (
        "退格没有一次删掉整个块（还在啃看不见的定界符）：%r" % result["afterDelete"]
    )
    assert result["afterDelete"] == LEAD, (
        "退格后剩下的正文不对：%r" % result["afterDelete"]
    )
    assert result["deletedId"] == "d1", (
        "删块时没有上报块的 id：%s" % result["deletedId"]
    )
    assert result["afterSelect"] == LEAD + EXPECTED_OPEN + TEXT + EXPECTED_CLOSE, (
        "有选区时不该动整个块：%r" % result["afterSelect"]
    )
    assert result["removedId2"] is None, (
        "有选区时不该报删块：%s" % result["removedId2"]
    )
    print("[OK] 前后端定界符编码逐字一致（零宽 %d 字符）" % len(EXPECTED_OPEN))
    print("[OK] 镜像层与输入框字符完全一致（%d 字，光标不错位）" % result["valueLen"])
    print("[OK] 块前面不留空白：%.2f px" % result["gap"])
    print("[OK] 块渲染成 chip：%s（类名 %s）" % (result["chipText"][0], result["chipClass"][0]))
    print("[OK] 空块看得见：占位符 %s，chip 宽 %.1f px" % (result["rowChipText"], result["rowChipWidth"]))
    print("[OK] 点块命中：id=%s kind=%s" % (result["clicked"]["id"], result["clicked"]["kind"]))
    print("[OK] 复制剥掉定界符：%s" % result["copied"])
    print("[OK] 插入后光标落在定界符之间")
    print("[OK] 旧格式定界符照样认（老项目零改动）")
    print("[OK] Esc 一次退出块输入；方向键在块边界也一次跳出")
    print("[OK] ＋台词把选中的正文变成台词块：%s" % result["wrapContent"])
    print("[OK] 选区落在已有块里 → 改块种类，不套块（%s → %s）" % (result["convPreviousId"], result["convId"]))
    print("[OK] 选区跨到定界符上 → 拦下不套块")
    print("[OK] 退格一次删掉整个块（零宽定界符不用一个一个啃）")
    print("[OK] 有选区时不动块：改字仍然按字符来")
    return 0


if __name__ == "__main__":
    sys.exit(main())
