"""镜头轨的两条行为契约。

1. **左侧标题块要冻结**：横向滚动卡片时，「镜头轨 / 成片库 / 添加分镜 / 全选 / 全不选」
   这一块不能跟着往左滑走（用户反馈：一滚就找不到按钮了）。
2. **点「本次生成」不能跳回开头**：勾选走就地同步，不重建整条轨；任何一次重画
   （改设置、冲突刷新）也要把横向滚动位置放回去——清空子节点会让 scrollLeft 归零。

这两条在真浏览器里量过（`.workbuddy/tmp/track_check.py` 是那次的验证脚本），
这里把关键形态钉在源码里，免得以后重画逻辑一改又退回旧行为。
"""

from __future__ import annotations

import re
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web" / "h3_shot_director.js"


def _read() -> str:
    return MAIN.read_text(encoding="utf-8")


def _style_rule(source: str, selector: str) -> str:
    """取出注入样式里某条规则的声明（去空白）。"""

    for literal in re.findall(r"`([^`]*)`", source):
        cleaned = re.sub(r"/\*.*?\*/", " ", literal, flags=re.S)
        for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", cleaned):
            if selector in [part.strip() for part in match.group(1).split(",")]:
                return re.sub(r"\s+", "", match.group(2))
    raise AssertionError(f"找不到样式：{selector}")


def test_track_head_is_frozen_on_the_left():
    """标题块 sticky 在左侧，且背景不透明（否则滑过来的卡片会透出来）。"""

    rule = _style_rule(_read(), ".h3sd-track-head")
    assert "position:sticky" in rule, "镜头轨标题块没有冻结（横向滚动会整块滑走）"
    assert "left:-16px" in rule, "冻结位置要盖住轨道的左内边距，否则左边漏一条卡片"
    assert "margin-left:-16px" in rule and "padding-left:16px" in rule, (
        "负外边距 + 正内边距要成对出现：背景垫到最左，内容位置不变"
    )
    assert "background:#101820" in rule, "标题块背景必须不透明"


def test_track_scroll_position_survives_a_redraw():
    """renderTrack 重建卡片前后要保住横向滚动位置。"""

    source = _read()
    assert "const keepScroll = track.scrollLeft;" in source, "重画前没有记下横向滚动位置"
    assert "track.scrollLeft = keepScroll;" in source, "重画后没有把横向滚动位置放回去"


def test_toggling_a_plan_check_does_not_rebuild_the_track():
    """勾选「本次生成」只同步勾选状态，不重建镜头轨（重建＝跳回开头）。"""

    source = _read()
    start = source.index("const toggleRun = (index, enabled) => {")
    end = source.index("}", source.index("save();", start))
    block = source[start:end]
    assert "renderTrack()" not in block, "勾选「本次生成」还在重建整条轨，一点就跳回开头"
    assert "syncTrackChecks()" in block, "勾选后要就地同步勾选状态"

    # 全选 / 全不选同样只同步状态。
    for label in ("全选", "全不选"):
        head = source.index(f'button("h3sd-mini", "{label}"')
        tail = source.index("});", head)
        assert "renderTrack()" not in source[head:tail], f"「{label}」还在重建整条轨"
