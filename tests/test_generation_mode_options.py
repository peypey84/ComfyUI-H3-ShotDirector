"""全局生成模式列全 5 种；分镜参数里也有「生成模式」且能跟随全局。"""

from __future__ import annotations

from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def test_global_mode_dropdown_lists_all_five_modes():
    main = (WEB_DIR / "h3_shot_director.js").read_text(encoding="utf-8")
    block = main.split('field("全局生成模式"', 1)[1].split("conflictField(", 1)[0]
    assert "modeOptions()," in block
    assert "allowedModesForContinuity" not in block
    # 全局衔接方式改变时不再静默改写全局生成模式（冲突由红框与提示行指出）。
    continuity_block = main.split('conflictField("全局衔接方式"', 1)[1].split("field(\"全局声音模式\"", 1)[0]
    assert "state.globals.mode = allowed[0]" not in continuity_block


def test_shot_mode_follows_global_with_override_checkbox():
    main = (WEB_DIR / "h3_shot_director.js").read_text(encoding="utf-8")
    block = main.split('overrideRow("生成模式"', 1)[1].split('overrideRow("衔接方式"', 1)[0]
    assert "current.mode_own" in block
    assert "current.mode = state.globals.mode" in block
    assert "modeOptions()" in block
    assert "shotGrid.append(\n      modeRow," in main

    common = (WEB_DIR / "h3sd_common.js").read_text(encoding="utf-8")
    own = common.split("export function ownItemsOfShot", 1)[1].split("export function isGlobalShot", 1)[0]
    assert "shot?.mode_own === true" in own
    assert 'items.push("生成模式")' in own
