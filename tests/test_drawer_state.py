"""第 41 节：抽屉的展开状态（改参数不再自动关闭，按分镜独立）。

抽屉每次重绘都会被重建（renderEditor 走 replaceChildren），open 属性回到代码里
写死的默认值 —— 于是「声音与配乐」改个参数就自己关上了；反过来，用户手动收起的
「镜头设定」改个参数又会被撑开。

这一组钉住：

1. 七个抽屉都有稳定的键，并且都经 bindDrawer 绑定（toggle 事件记住开合）；
   （2026-11-28 新增「视觉参考设定」抽屉；第 48 节取消「台词与画面文字」抽屉 ——
    台词与画面文字改成写在提示词正文里的内联块；本次删除「其他设定」抽屉。）
2. 重建时按记住的状态还原，而不是回到默认值；
3. 状态**按分镜独立**：每个分镜各记一份；「全局参数」是全局抽屉，单独一份；
4. 默认值不变：镜头设定 / 分镜参数 / 全局参数 默认展开，其余收起。
"""

from __future__ import annotations

import re
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


def test_every_drawer_has_a_stable_key():
    """七个抽屉都要有键：重建后才知道该还原谁的开合。"""

    main = _read("h3_shot_director.js")
    for key in (
        "preview",
        "lens",
        "sound",
        "style",
        "shot",
        "global",
        "visual",
    ):
        assert f'key: "{key}"' in main, f"抽屉 {key} 没有稳定的键"
    assert 'key: "negative"' not in main, "「其他设定」抽屉已删除"


def test_the_drawers_are_bound_through_one_helper():
    """统一走 bindDrawer：绑定、还原、记住用户的手动开合都在一处。"""

    main = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    assert main.count("bindDrawer(") >= 7, "不是所有抽屉都走了 bindDrawer"
    assert "export function bindDrawer(node" in common, "没有 bindDrawer 这个共用入口"
    assert "addEventListener(\"toggle\"" in common, "没有记住用户的开合"
    assert "node.open = typeof saved" in common, "重建时没有按记住的状态还原"


def test_the_state_is_kept_per_shot():
    """抽屉状态按分镜独立：镜 1 展开的抽屉，镜 2 不跟着展开。"""

    main = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    assert "const drawerOpenByShot = new Map();" in common, "没有按分镜分组的抽屉状态表"
    assert "const drawerOpenGlobal = new Map();" in common, "全局抽屉没有单独的状态表"
    assert "shotId ? drawerTable(shotId) : drawerOpenGlobal" in common, "状态表没有按分镜分流"
    # 中栏四个与右栏「分镜参数」都是本镜的：都带上 current.id。
    for key in ("preview", "lens", "sound", "style", "shot", "visual"):
        lines = [line for line in main.splitlines() if f'key: "{key}"' in line]
        assert lines, f"抽屉 {key} 没有绑定状态"
        assert any(
            "shotId: current.id" in line for line in lines
        ), f"抽屉 {key} 没有按分镜记状态"


def test_the_global_drawer_shares_one_state():
    """「全局参数」是所有镜头共用的：状态全局一份，不按分镜记。"""

    main = _read("h3_shot_director.js")
    lines = [line for line in main.splitlines() if 'key: "global"' in line]
    assert lines, "全局参数没有绑定状态"
    assert any("shotId: null" in line for line in lines), "全局参数没有用全局状态"


def test_the_defaults_do_not_change():
    """默认值不动：镜头设定 / 分镜参数 / 全局参数 展开，其余收起。"""

    main = _read("h3_shot_director.js")
    assert re.search(r"lensDrawer\.open\s*=\s*true", main), "镜头设定必须默认展开"
    assert re.search(r"shotDrawer\.open\s*=\s*true", main), "分镜参数必须默认展开"
    assert re.search(r"globalDrawer\.open\s*=\s*true", main), "全局参数必须默认展开"
    for key in ("preview", "sound", "style", "visual"):
        assert re.search(rf'key: "{key}", defaultOpen: false', main), f"抽屉 {key} 默认应当是收起的"

def test_the_visual_drawer_is_renamed():
    """「视觉保留」抽屉改名成「视觉参考设定」（用户要求）。"""

    main = _read("h3_shot_director.js")
    assert 'el("summary", "", "视觉参考设定")' in main, "抽屉标题必须是「视觉参考设定」"
    assert 'el("summary", "", "视觉保留")' not in main, "旧标题「视觉保留」要下线"
    # 官方叫法只留在说明文字里（官方口径与项目口径分开）。
    assert "官方视觉保留四档" in main, "官方口径要留在提示里"


def test_the_grid_drawer_title_drops_the_advanced_suffix():
    """宫格抽屉留着，只把标题里的「（高级）」四个字去掉。"""

    main = _read("h3_shot_director.js")
    assert 'el("summary", "", "宫格")' in main, "抽屉标题要叫「宫格」"
    assert "宫格（高级）" not in main, "旧标题「宫格（高级）」要下线"
    assert "N_GRIDS" in main, "宫格选项还得在（抽屉没删）"
    assert "GRID_ORDERS" in main, "宫格顺序还得在（抽屉没删）"
    assert 'key: "style"' in main, "宫格抽屉的键要留着"


def test_the_open_intent_is_recorded_synchronously():
    """点 summary 的意图必须**同步**记下来，不能只等 toggle 事件。

    toggle 是异步任务。用户「刚点开抽屉就改下拉」时，重建发生在 toggle 派发
    **之前**，那时候状态还没记住 → 抽屉又关上了。
    真浏览器里验过这条（tests/check_drawer_behavior.py 的 S5）。
    """

    common = _read("h3sd_common.js")
    assert 'addEventListener("click"' in common, "没有同步记录用户点 summary 的意图"
    assert "table.set(key, !node.open)" in common, "同步记录的必须是下一状态（取反）"


def test_the_state_is_cleared_when_the_whole_state_is_replaced():
    """状态整体换掉时，抽屉状态也要一起换掉。

    分镜 id 是 shot-1 / shot-2，**各项目都一样** —— 不清的话，换项目后
    会接着上一个项目的抽屉开合继续用。
    """

    main = _read("h3_shot_director.js")
    assert "resetDrawerStates," in main, "没有引入 resetDrawerStates"
    replaced = re.search(r"const replaceState = \(next\) => \{(.*?)\n  \};", main, re.S)
    assert replaced, "找不到 replaceState"
    assert "resetDrawerStates()" in replaced.group(1), "换项目后没有清抽屉状态"
    # 换项目 / 新建项目（都走 replaceState）、清空工作台、删掉当前项目、导入导演包。
    assert main.count("resetDrawerStates()") >= 4, "状态换掉的入口没有全清抽屉状态"
