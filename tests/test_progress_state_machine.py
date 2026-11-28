"""分镜进度状态机的真行为回归测试。

本轮修的两个 BUG：

**一、第一镜出片后进度条不跳 100%、不归零、总进度不动**

根因有三处（都在 `web/h3_shot_director.js`）：

1. `stageFromNodes` 对**整张节点表**做并集判定，而 ComfyUI 的 progress_state
   只过滤 pending 的节点，**跑完的节点会一直留在表里**
   （comfy_execution/progress.py 的 _send_progress_state）：
   第一镜的 exporter 一跑完，write 就永远为真，后面每一镜都被判成「落盘 95%」。
2. 换镜时的「重置」写的是 shotPercent，而它被上一镜的 write 阶段钉在 95，
   于是「重置」其实重置成了 95，看上去就是进度条永远停在高位。
3. 总进度只由 `executed` 事件推进，而导出节点不产 ui，
   ComfyUI 根本不给它发 executed 事件
   （execution.py 里只有 len(output_ui) > 0 才发），
   于是 completedShots 一直是空，总进度只能等整轮跑完才一次性跳满。

**二、一轮中途报错后，进度条表现成「像卡住」**

实机那一轮：第 1 镜正常落盘，第 2 镜的 `duration_trim` 抛错
（`声音长度短于目标画面，无法同步裁切`），于是：

- 本镜进度条停在 85%（decode 阶段），标签却写「待命」——看不出是炸了；
- 总进度被 `execution_error` 一把清零成 0%——已经跑完的第 1 镜的成果被抹掉了。

现在：失败/中断时总进度**保留已完成镜数占比**，本镜那条标红并写「生成失败」。

这里**不把逻辑抄一份到 Python 里**：那样测的就不是线上跑的那份代码了。
而是把真实的前端源码塞进无头浏览器，按 ComfyUI 0.44 的事件语义
喂一串事件，断言进度条的实际数值。

没有 Edge / Chrome 时跳过（不算失败）：这台机器可能没浏览器，
但那不代表代码有问题。

用法::

    python tests/test_progress_state_machine.py
"""

from __future__ import annotations

import html as html_mod
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB_DIR = HERE.parent / "custom_nodes" / "h3_shot_director" / "web"

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from check_js_syntax import _find_browser, _strip_module_syntax  # noqa: E402

SLASH = chr(92)

#: 前端源码里这些名字是 import 进来的，剥掉 import 后要自己补上，
#: 不然模块一加载就会因为「injectStyles is not defined」整块崩掉。
_STUBS = (
    "window.app={registerExtension:function(){}};"
    "window.api={addEventListener:function(){},removeEventListener:function(){}};"
    "function injectStyles(){};"
    "function loadProductMeta(){return Promise.resolve();}"
)

#: 三个场景共用的部分：装好运行态、准备好喂事件和取快照的函数。
_DRIVER_HEAD = r"""
(function () {
  const out = [];
  const N = function (id, state, value, max) {
    return {
      node_id: id,
      state: state,
      value: value === undefined ? 0 : value,
      max: max === undefined ? 1 : max,
    };
  };
  const T = function (pairs) {
    const table = {};
    pairs.forEach(function (pair) { table[pair[0]] = N(pair[0], pair[1], pair[2], pair[3]); });
    return table;
  };
  try {
    const handlers = {};
    window.api = {
      addEventListener: function (name, fn) { handlers[name] = fn; },
      removeEventListener: function () {},
    };
    const node = { id: 7 };
    const runtime = installRuntimeTracking(node, function () {}, function () {});
    runtime.promptId = "p-1";
    runtime.phase = "running";
    function snap() {
      return {
        phase: runtime.phase,
        label: runtime.label,
        shotIndex: runtime.shotIndex,
        stage: runtime.stage,
        stagePercent: runtime.stagePercent,
        shotPercent: runtime.shotPercent,
        percent: runtime.percent,
        completed: Object.keys(runtime.completedShots).map(Number).sort(function (a, b) { return a - b; }),
      };
    }
    function fire(nodes) {
      handlers.progress_state({ detail: { prompt_id: "p-1", nodes: nodes } });
      out.push(snap());
    }
"""

_DRIVER_TAIL = r"""
  } catch (error) {
    out.push({ error: String(error && error.message) + " | " + String(error && error.stack) });
  }
  document.getElementById("out").textContent = JSON.stringify(out);
})();
"""

#: 场景一：三镜全部跑完（本镜跳 100%、下一镜归零、总进度逐镜推进）。
_BODY_OK = r"""
    runtime.plan = {
      steps: [{ index: 1, steps: 4 }, { index: 2, steps: 4 }, { index: 3, steps: 4 }],
    };
    const P1 = "12.0.0.shot1_";
    const P2 = "12.0.0.shot2_";
    const P3 = "12.0.0.shot3_";
    // 第 1 镜跑完的那张表：后面几镜都还在表里（跑完的节点不会消失）。
    const SHOT1_DONE = [
      [P1 + "runtime", "finished"],
      [P1 + "director", "finished"],
      [P1 + "generator", "finished", 4, 4],
      [P1 + "duration_trim", "finished"],
      [P1 + "quality_master_exporter", "finished"],
    ];
    const SHOT1 = SHOT1_DONE.slice(0, 4);
    const SHOT2_DONE = [
      [P2 + "runtime", "finished"],
      [P2 + "director", "finished"],
      [P2 + "generator", "finished", 4, 4],
      [P2 + "duration_trim", "finished"],
      [P2 + "quality_master_exporter", "finished"],
    ];

    // —— 第 1 镜：加载权重 → 条件构建 → 采样 → 解码 → 落盘 → 出片 ——
    fire(T([[P1 + "runtime", "running"]]));
    fire(T([[P1 + "runtime", "finished"], [P1 + "director", "running"]]));
    fire(T([[P1 + "runtime", "finished"], [P1 + "director", "finished"], [P1 + "generator", "running", 3, 4]]));
    fire(T(SHOT1.concat([[P1 + "generator", "finished", 4, 4], [P1 + "duration_trim", "finished"]])));
    fire(T(SHOT1.concat([[P1 + "duration_trim", "finished"], [P1 + "quality_master_exporter", "running"]])));
    fire(T(SHOT1_DONE));

    // —— 第 2 镜：上一镜的节点还留在表里，进度必须归零重来 ——
    fire(T(SHOT1_DONE.concat([[P2 + "runtime", "running"]])));
    fire(T(SHOT1_DONE.concat([[P2 + "runtime", "finished"], [P2 + "director", "finished"], [P2 + "generator", "running", 2, 4]])));
    fire(T(SHOT1_DONE.concat(SHOT2_DONE.slice(0, 4))));
    fire(T(SHOT1_DONE.concat(SHOT2_DONE)));

    // —— 第 3 镜 ——
    fire(T(SHOT1_DONE.concat(SHOT2_DONE.concat([[P3 + "runtime", "running"]]))));
    fire(T(SHOT1_DONE.concat(SHOT2_DONE.concat([[P3 + "runtime", "finished"], [P3 + "director", "finished"], [P3 + "generator", "running", 1, 4]]))));
    fire(T(SHOT1_DONE.concat(SHOT2_DONE.concat([[P3 + "generator", "finished", 4, 4], [P3 + "duration_trim", "finished"], [P3 + "quality_master_exporter", "running"]]))));
    fire(T(SHOT1_DONE.concat(SHOT2_DONE.concat([[P3 + "quality_master_exporter", "finished"]]))));

    // —— 整轮跑完后，迟到的采样事件不许把 100% 拉回采样中 ——
    handlers.progress({
      detail: { prompt_id: "p-1", value: 3, max: 4, node: P3 + "generator" },
    });
    out.push(snap());
"""

#: 场景二：第 2 镜在 duration_trim 抛错（实机那一轮就是这样断的）。
_BODY_FAIL = r"""
    runtime.plan = { steps: [{ index: 1, steps: 4 }, { index: 2, steps: 4 }] };
    const P1 = "1.0.0.shot1_";
    const P2 = "1.0.0.shot2_";
    const SHOT1_DONE = [
      [P1 + "runtime", "finished"],
      [P1 + "director", "finished"],
      [P1 + "generator", "finished", 4, 4],
      [P1 + "duration_trim", "finished"],
      [P1 + "quality_master_exporter", "finished"],
    ];
    // 第 1 镜完整跑完并落盘。
    fire(T([[P1 + "runtime", "running"]]));
    fire(T([[P1 + "runtime", "finished"], [P1 + "director", "running"]]));
    fire(T([[P1 + "runtime", "finished"], [P1 + "director", "finished"], [P1 + "generator", "running", 3, 4]]));
    fire(T([[P1 + "runtime", "finished"], [P1 + "director", "finished"], [P1 + "generator", "finished", 4, 4], [P1 + "duration_trim", "finished"]]));
    fire(T(SHOT1_DONE.concat([[P1 + "quality_master_exporter", "running"]])));
    fire(T(SHOT1_DONE));
    // 第 2 镜跑到解码就断了：duration_trim 抛错，导出节点从未启动。
    fire(T(SHOT1_DONE.concat([[P2 + "runtime", "running"]])));
    fire(T(SHOT1_DONE.concat([[P2 + "runtime", "finished"], [P2 + "director", "finished"], [P2 + "generator", "running", 2, 4]])));
    fire(T(SHOT1_DONE.concat([[P2 + "generator", "finished", 4, 4], [P2 + "duration_trim", "finished"]])));
    // 服务端报错。
    handlers.execution_error({ detail: { prompt_id: "p-1" } });
    out.push(snap());
"""

#: 场景三：第 1 镜跑完后被手动中断。
_BODY_STOP = r"""
    runtime.plan = { steps: [{ index: 1, steps: 4 }, { index: 2, steps: 4 }] };
    const P1 = "1.0.0.shot1_";
    const P2 = "1.0.0.shot2_";
    const SHOT1_DONE = [
      [P1 + "runtime", "finished"],
      [P1 + "director", "finished"],
      [P1 + "generator", "finished", 4, 4],
      [P1 + "duration_trim", "finished"],
      [P1 + "quality_master_exporter", "finished"],
    ];
    fire(T([[P1 + "runtime", "running"]]));
    fire(T([[P1 + "runtime", "finished"], [P1 + "director", "finished"], [P1 + "generator", "running", 3, 4]]));
    fire(T(SHOT1_DONE));
    fire(T(SHOT1_DONE.concat([[P2 + "runtime", "running"]])));
    handlers.execution_interrupted({ detail: { prompt_id: "p-1" } });
    out.push(snap());
"""


def _build_html(source: str, body: str) -> str:
    safe = source.replace("</script", "<" + SLASH + "/script")
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        "<script>" + _STUBS + "</script>"
        "<script>" + safe + "</script>"
        "<script>" + _DRIVER_HEAD + body + _DRIVER_TAIL + "</script>"
    )


def _run_scenario(body: str):
    """在无头浏览器里跑真实前端代码，返回每一步的进度快照。"""

    browser = _find_browser()
    if not browser:
        return None
    source = _strip_module_syntax((WEB_DIR / "h3_shot_director.js").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "progress_check.html"
        html_path.write_text(_build_html(source, body), encoding="utf-8")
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
        raise AssertionError(
            "浏览器没吐出进度状态机的结果（--dump-dom 无输出）。\n" + (result.stderr or "")[-800:]
        )
    payload = json.loads(html_mod.unescape(match.group(1)))
    if payload and isinstance(payload[0], dict) and payload[0].get("error"):
        raise AssertionError("前端脚本在浏览器里跑挂了：" + payload[0]["error"])
    return payload


def _close(left, right) -> bool:
    return abs(float(left) - float(right)) < 0.01


def test_shot_progress_restarts_and_total_advances_per_shot():
    """第一镜出片后：本镜跳 100%、下一镜归零、总进度逐镜推进。"""

    steps = _run_scenario(_BODY_OK)
    if steps is None:
        print("[SKIP] 没找到 Edge / Chrome，跳过进度状态机行为测试。")
        return
    assert len(steps) == 15, "事件序列的步数不对：%d" % len(steps)

    # 第 1 镜：加载权重 → 条件构建 → 采样 → 解码 → 落盘。
    assert steps[0]["shotIndex"] == 1, steps[0]
    assert steps[0]["stage"] == "load", steps[0]
    assert _close(steps[0]["stagePercent"], 10), steps[0]
    assert steps[1]["stage"] == "condition", steps[1]
    assert _close(steps[1]["stagePercent"], 15), steps[1]
    assert steps[2]["stage"] == "sample", steps[2]
    assert _close(steps[2]["stagePercent"], 60), steps[2]
    assert steps[3]["stage"] == "decode", steps[3]
    assert _close(steps[3]["stagePercent"], 85), steps[3]
    assert steps[4]["stage"] == "write", steps[4]
    assert _close(steps[4]["stagePercent"], 95), steps[4]

    # 第 1 镜出片：本镜进度条必须跳到 100%，总进度推进 1/3。
    assert steps[5]["stage"] == "done", steps[5]
    assert _close(steps[5]["stagePercent"], 100), steps[5]
    assert steps[5]["completed"] == [1], steps[5]
    assert _close(steps[5]["percent"], 100 / 3), steps[5]

    # 第 2 镜开跑：必须归零重来，不能停在上一镜的 95%/100%。
    assert steps[6]["shotIndex"] == 2, steps[6]
    assert _close(steps[6]["stagePercent"], 0), steps[6]
    assert _close(steps[6]["percent"], 100 / 3), steps[6]

    # 第 2 镜采样：进度按这一镜自己的步数走，不被上一镜的落盘阶段钉住。
    assert steps[7]["stage"] == "sample", steps[7]
    assert _close(steps[7]["stagePercent"], 45), steps[7]

    # 第 2 镜出片：总进度推进到 2/3。
    assert steps[9]["stage"] == "done", steps[9]
    assert _close(steps[9]["stagePercent"], 100), steps[9]
    assert steps[9]["completed"] == [1, 2], steps[9]
    assert _close(steps[9]["percent"], 200 / 3), steps[9]

    # 第 3 镜开跑：同样归零重来。
    assert steps[10]["shotIndex"] == 3, steps[10]
    assert _close(steps[10]["stagePercent"], 0), steps[10]
    assert _close(steps[10]["percent"], 200 / 3), steps[10]
    assert steps[11]["stage"] == "sample", steps[11]
    assert _close(steps[11]["stagePercent"], 30), steps[11]

    # 全部镜头完成：总进度 100%。
    assert steps[13]["stage"] == "done", steps[13]
    assert _close(steps[13]["stagePercent"], 100), steps[13]
    assert steps[13]["completed"] == [1, 2, 3], steps[13]
    assert _close(steps[13]["percent"], 100), steps[13]

    # 整轮结束后迟到的采样事件不许把 100% 拉回去。
    assert _close(steps[14]["stagePercent"], 100), steps[14]
    assert steps[14]["stage"] == "done", steps[14]


def test_a_failed_round_keeps_the_finished_shots_progress():
    """一轮中途报错：总进度**保留已完成镜数占比**，不再被清零成 0%。

    实机那一轮：第 1 镜正常落盘，第 2 镜的 duration_trim 抛错
    （「声音长度短于目标画面，无法同步裁切」）。
    以前 `execution_error` 一把把 percent 清零，
    于是「全部 2 镜 · 1/2」和「0%」自相矛盾，看上去像从头没跑过。
    """

    steps = _run_scenario(_BODY_FAIL)
    if steps is None:
        print("[SKIP] 没找到 Edge / Chrome，跳过失败场景测试。")
        return
    assert len(steps) == 10, "事件序列的步数不对：%d" % len(steps)

    # 第 1 镜落盘：已完成。
    assert steps[5]["completed"] == [1], steps[5]
    assert _close(steps[5]["percent"], 50), steps[5]

    # 第 2 镜断在解码：停在 85%，但这一镜**没有**出片。
    assert steps[8]["stage"] == "decode", steps[8]
    assert _close(steps[8]["stagePercent"], 85), steps[8]
    assert steps[8]["completed"] == [1], steps[8]

    # 报错之后：状态是失败，总进度保留 1/2（=50%），本镜停在断掉的地方。
    failed = steps[9]
    assert failed["phase"] == "failed", failed
    assert failed["label"] == "生成失败，请查看错误报告", failed
    assert failed["completed"] == [1], failed
    assert _close(failed["percent"], 50), failed
    assert _close(failed["stagePercent"], 85), failed


def test_an_interrupted_round_keeps_the_finished_shots_progress():
    """手动中断同样不能把已完成镜的进度清零。"""

    steps = _run_scenario(_BODY_STOP)
    if steps is None:
        print("[SKIP] 没找到 Edge / Chrome，跳过中断场景测试。")
        return
    stopped = steps[-1]
    assert stopped["phase"] == "stopped", stopped
    assert stopped["completed"] == [1], stopped
    assert _close(stopped["percent"], 50), stopped


if __name__ == "__main__":
    for title, body in (("OK", _BODY_OK), ("FAIL", _BODY_FAIL), ("STOP", _BODY_STOP)):
        print("=== " + title + " ===")
        for index, item in enumerate(_run_scenario(body) or []):
            print(index, json.dumps(item, ensure_ascii=False))
