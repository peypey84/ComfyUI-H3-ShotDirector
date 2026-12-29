"""「其他设定」抽屉已删除；状态字段仍向后兼容。

用户要求删掉中栏「其他设定」抽屉（禁止项 + 额外导演要求）。
界面上不再出现它，但 ``negative`` / ``advanced_supplement`` 这两个状态字段
还留在状态层与导演包契约里，老项目与导出包不受影响。
"""

from __future__ import annotations

from pathlib import Path

from h3_shot_director import control_desk_state as st

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")


def test_other_settings_drawer_is_removed():
    """中栏不再搭「其他设定」抽屉，相关死代码一并清掉。"""

    assert 'el("summary", "", "其他设定")' not in MAIN_JS
    assert "otherDrawer" not in MAIN_JS
    assert "NEGATIVE_NOTE" not in MAIN_JS
    assert "h3sd-field-stack" not in MAIN_JS
    assert "h3sd-field-note" not in MAIN_JS
    assert 'key: "negative"' not in MAIN_JS
    assert "editor.append(visualDrawer, soundDrawer, styleDrawer);" in MAIN_JS
    tail = MAIN_JS.split("editor.append(visualDrawer, soundDrawer, styleDrawer);")[1]
    assert "editor.append(previewDrawer);" in tail, "最终提示词仍然追加在最后"


def test_negative_input_is_not_prefilled():
    """状态默认值留空（老项目兼容，只是没有输入框了）。"""

    assert 'negative: "",' in COMMON_JS
    assert st._DEFAULT_NEGATIVE == ""


def test_legacy_prefilled_negative_counts_as_empty():
    """老版本替用户预填的默认串 → 按「未填」处理。"""

    legacy = "人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、字幕和水印"
    state = st.parse_control_desk_state({
        "schema": st.CONTROL_DESK_SCHEMA,
        "globals": {},
        "shots": [{"id": "shot-1", "title": "镜头1", "mode": "T2VA", "negative": legacy}],
        "materials": {"pool": []},
    })
    assert state["shots"][0]["negative"] == ""

    state = st.parse_control_desk_state({
        "schema": st.CONTROL_DESK_SCHEMA,
        "globals": {},
        "shots": [{"id": "shot-1", "title": "镜头1", "mode": "T2VA", "negative": "画面中只有一个人"}],
        "materials": {"pool": []},
    })
    assert state["shots"][0]["negative"] == "画面中只有一个人"


def test_frontend_treats_legacy_negative_as_empty():
    """前端读取老状态时同样归一化。"""

    assert "LEGACY_NEGATIVE_DEFAULTS" in COMMON_JS
    assert "normaliseNegative(raw?.negative ?? base.negative)" in COMMON_JS
    assert "normaliseNegative(director?.negative ?? shot.negative)" in COMMON_JS
