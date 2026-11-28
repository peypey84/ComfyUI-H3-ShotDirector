"""「其他设定」抽屉：改名、位置、禁止项不预填、反向提示词的警告。

这一轮用户提了四件事，这里钉成契约：

1. 原来的「禁止出现的内容」抽屉改名成「其他设定」；
2. 位置挪到「最终提示词」抽屉正上方；
3. 「禁止项」输入框不再预填内容（前端与后端的默认值都留空）；
4. 「反向提示词会污染模型理解、甚至与预期相反」的警告写进输入框自己的备注。
"""

from __future__ import annotations

from pathlib import Path

from h3_shot_director import control_desk_state as st

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")


def _note() -> str:
    """取出禁止项备注的正文。"""

    return MAIN_JS.split("const NEGATIVE_NOTE = ")[1].split(";")[0]


# --------------------------------------------------------------------------- #
# 1. 改名
# --------------------------------------------------------------------------- #
def test_drawer_is_renamed_to_other_settings():
    """抽屉叫「其他设定」，旧名不再出现在界面上。"""

    assert 'el("summary", "", "其他设定")' in MAIN_JS, "抽屉标题必须是「其他设定」"
    assert "禁止出现的内容" not in MAIN_JS, "旧名「禁止出现的内容」要下线"
    # 抽屉键沿用旧名，只为保住已记住的开合状态。
    assert 'key: "negative"' in MAIN_JS, "抽屉键要留着（开合状态）"


# --------------------------------------------------------------------------- #
# 2. 位置：紧挨在「最终提示词」上方
# --------------------------------------------------------------------------- #
def test_other_settings_sits_just_above_the_final_prompt_drawer():
    """中栏顺序：… → 其他设定 → 最终提示词（仍然收在最后）。"""

    # 2026-11-28：新增「视觉参考设定」抽屉，排在「声音与配乐」上方（用户指定位置）。
    assert (
        "editor.append(visualDrawer, soundDrawer, styleDrawer, otherDrawer);" in MAIN_JS
    ), "其他设定要排在最后一个抽屉之前"
    tail = MAIN_JS.split(
        "editor.append(visualDrawer, soundDrawer, styleDrawer, otherDrawer);"
    )[1]
    assert "editor.append(previewDrawer);" in tail, "最终提示词仍然追加在最后"


# --------------------------------------------------------------------------- #
# 3. 禁止项不预填
# --------------------------------------------------------------------------- #
def test_negative_input_is_not_prefilled():
    """输入框默认留空：前端与后端的默认值都是空串。"""

    assert 'negative: "",' in COMMON_JS, "前端默认禁止项要留空"
    assert st._DEFAULT_NEGATIVE == "", "后端默认禁止项要留空"


def test_legacy_prefilled_negative_counts_as_empty():
    """老版本替用户预填的默认串 → 按「未填」处理。"""

    legacy = "人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、字幕和水印"
    state = st.parse_control_desk_state({
        "schema": st.CONTROL_DESK_SCHEMA,
        "globals": {},
        "shots": [{"id": "shot-1", "title": "镜头1", "mode": "T2VA", "negative": legacy}],
        "materials": {"pool": []},
    })
    assert state["shots"][0]["negative"] == "", "老默认串必须当没填"

    # 用户自己写的照旧保留。
    state = st.parse_control_desk_state({
        "schema": st.CONTROL_DESK_SCHEMA,
        "globals": {},
        "shots": [{"id": "shot-1", "title": "镜头1", "mode": "T2VA", "negative": "画面中只有一个人"}],
        "materials": {"pool": []},
    })
    assert state["shots"][0]["negative"] == "画面中只有一个人", "用户写的内容不能被抹掉"


def test_frontend_treats_legacy_negative_as_empty():
    """前端同样按「未填」处理：老项目打开不再凭空多出约束。"""

    assert "LEGACY_NEGATIVE_DEFAULTS" in COMMON_JS, "前端要有老默认串清单"
    assert "normaliseNegative(raw?.negative ?? base.negative)" in COMMON_JS, "读取状态时要归一化"
    assert "normaliseNegative(director?.negative ?? shot.negative)" in COMMON_JS, "迁移老状态时也要归一化"


# --------------------------------------------------------------------------- #
# 4. 警告写进输入框自己的备注
# --------------------------------------------------------------------------- #
def test_reverse_prompt_warning_lives_in_the_input_note():
    """警告不是另开一块说明，而是挂在禁止项输入框下面。"""

    assert 'el("p", "h3sd-field-note", NEGATIVE_NOTE)' in MAIN_JS, "备注要贴着禁止项输入框"
    assert ".h3sd-field-note{" in MAIN_JS, "备注要有自己的样式"
    note = _note()
    assert "污染" in note, "备注要说明会污染模型理解"
    assert "相反" in note, "备注要说明可能与预期相反"
    assert "反向提示词" in note, "备注要点明这是反向提示词的问题"
