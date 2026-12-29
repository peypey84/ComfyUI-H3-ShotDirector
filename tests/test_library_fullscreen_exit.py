"""成片库连播结束／关闭面板时主动退出原生全屏。

成片库连播用的是浏览器原生 ``<video controls>`` 全屏按钮。播完最后一条只把
``<video>`` 隐藏掉的话，它仍占着 ``document.fullscreenElement``，成片库看得见
却点不动，必须按 ESC 才能恢复交互。现在连播收尾与关闭面板都会先退出全屏。
"""

from __future__ import annotations

from pathlib import Path

LIBRARY_JS = (
    Path(__file__).resolve().parent.parent
    / "custom_nodes" / "h3_shot_director" / "web" / "h3sd_library.js"
)


def test_library_exits_fullscreen_when_playlist_ends():
    text = LIBRARY_JS.read_text(encoding="utf-8")
    assert "document.fullscreenElement" in text
    assert "exitFullscreen" in text
    assert "const exitPlayerFullscreen" in text
    # 收尾分支里必须调用，不能只在关面板时调：播完最后一条通常面板还开着。
    end_branch = text.split("if (playIndex >= playlist.length)", 1)[1].split("return;", 1)[0]
    assert "exitPlayerFullscreen()" in end_branch
    assert "player.hidden = true" in end_branch


def test_library_close_paths_release_fullscreen():
    text = LIBRARY_JS.read_text(encoding="utf-8")
    assert "const close = () => {" in text
    close_body = text.split("const close = () => {", 1)[1].split("};", 1)[0]
    assert "exitPlayerFullscreen()" in close_body
    assert "overlay.remove()" in close_body
    # 三个出口（关闭按钮 / 点遮罩 / ESC）都走 close()，不再直接 remove。
    assert 'button("h3sd-btn", "关闭", () => close())' in text
    assert "if (event.target === overlay) close();" in text
    assert 'if (event.key === "Escape") close();' in text
