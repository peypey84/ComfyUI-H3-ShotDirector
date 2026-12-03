# -*- coding: utf-8 -*-
"""中栏（编辑区）重画时要保住滚动位置。

整栏重画会先把内容清空，scrollTop 随之归 0 —— 用户改完「背景声与配乐」里的
选项就被弹回栏顶。右栏（inspector）早就有「改前记住、改后还原」的做法，
中栏这轮补上。

规则只有两条：

* **改一个设置**（背景声与配乐、镜头模式、全局档、素材变化…）→ 保持滚动位置；
* **整栏内容被换掉**（切镜头、换项目、导入导演包、清空）→ 仍然回栏顶。

这一组用源码结构把这两条钉住：真浏览器里验过一次（见 ACCEPTANCE 48.18）。
"""

from __future__ import annotations

from pathlib import Path


WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


def _tail_after(source: str, anchor: str, span: int = 600) -> str:
    index = source.index(anchor)
    return source[index : index + span]


def test_render_editor_keeps_scroll_by_default():
    """renderEditor 默认保滚动：改前记住、改后还原。"""
    source = _read("h3_shot_director.js")
    assert "function renderEditor(options)" in source, "renderEditor 没有收 options"
    assert (
        "const keepScroll = options?.resetScroll ? 0 : editor.scrollTop;" in source
    ), "renderEditor 没有在清空前记住滚动位置"
    assert "editor.scrollTop = keepScroll;" in source, "renderEditor 结束时没有还原滚动位置"
    # 还原必须发生在内容重新铺好之后（append 在前、还原在后）。
    source_body = source[source.index("function renderEditor(options)") :]
    source_body = source_body[: source_body.index("\n  }\n")]
    assert source_body.index("editor.append(previewDrawer)") < source_body.index(
        "editor.scrollTop = keepScroll;"
    ), "滚动位置在内容铺好之前就还原了"


def test_sound_drawer_change_keeps_scroll():
    """背景声与配乐里改选项 → 重画中栏但**不**回栏顶。"""
    source = _read("h3_shot_director.js")
    tail = _tail_after(source, "current.sound.source_audio = normaliseSourceAudio(next);")
    assert "renderEditor();" in tail, tail
    assert "resetScroll" not in tail, "声音抽屉的改动被当成『内容换掉』了，会弹回栏顶"


def test_wholesale_replacement_still_resets_scroll():
    """整栏内容被换掉时仍然回栏顶（切镜头、导入导演包…）。"""
    source = _read("h3_shot_director.js")
    assert source.count("renderEditor({ resetScroll: true });") >= 6, "回栏顶的流程少了几处"
    # 切镜头：换了镜就是换了内容。
    tail = _tail_after(source, 'state.ui.active_shot = shot()?.id ?? "";')
    assert "renderEditor({ resetScroll: true });" in tail, tail
    # 导入导演包：整套分镜被换掉。
    tail = _tail_after(source, "applyGlobalMentions();")
    assert "renderEditor({ resetScroll: true });" in tail, tail


def test_editor_is_the_scrolling_container():
    """中栏滚的是 editor 本身，保滚动的对象不能搞错。"""
    source = _read("h3_shot_director.js")
    assert ".h3sd-editor{" in source
    assert (
        ".h3sd-assets,.h3sd-editor,.h3sd-inspector{min-width:0;min-height:0;"
        "background:var(--h3sd-panel);overflow:auto}"
    ) in source, "中栏的滚动容器变了，保存/还原 scrollTop 的对象要跟着改"
