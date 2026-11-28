# -*- coding: utf-8 -*-
"""视觉保留四档：官方 ref §6.3 的逐条覆盖入口。

这一组钉住的是**标记与说明句必须一致**：

* 主体那一行改了档位 → retention_analysis 里的标记变，**英文说明句跟着变**
  （改了标记却还写着旧档的解释＝提示词自相矛盾）；
* 视频那一行同理（内核本来就有覆盖通道，这里验证 pack 把用户值带进去了）；
* **未绑主体的参考图**：不选档位 → 仍不写保留句（现状不回退）；
  选了档位 → 写出保留行（官方 §6.5 的例句里 Picture N 就是有保留行的）；
* 绑给主体的图：保留关系由**主体那一行**决定（图那行改了也不生效）；
* 基础模式：正文里没有 retention_analysis 段，抽屉置灰；
* 老状态（没有 visual_markers）：照旧能打开，保留行与改造前一致；
* **不错位**：视觉侧按素材池 id 存，删掉靠前的素材后其余素材的档位不串位
  （音频的 audio_markers 按序号存，是个已知限制，视觉侧不能再犯）。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from h3_shot_director import control_desk_prompt as desk_prompt
from h3_shot_director import control_desk_state as st
from h3_shot_director import h3_five_mode_core as core
from h3_shot_director import h3_official_vocab as vocab
from h3_shot_director.h3_reference_pack import build_reference_pack

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")

PEOPLE = "people_animals_objects"


def _pool(count=3):
    return [
        {
            "id": "m%d" % (index + 1),
            "kind": "image",
            "filename": "pic%d.png" % (index + 1),
            "alias": "@图%d" % (index + 1),
            "duration_seconds": 0.0,
            "added_at": "",
        }
        for index in range(count)
    ]


def _ref_state(mode="Ref2VA", images=3, subjects=None, markers=None):
    """多参模式的工作台状态（带参考图素材池）。"""

    state = st.default_control_desk_state()
    base = state["shots"][0]
    state["shots"] = [copy.deepcopy(base)]
    state["globals"]["continuity_mode"] = "独立分镜"
    shot = state["shots"][0]
    shot["mode"] = mode
    shot["continuity"]["mode"] = "独立分镜"
    shot["production"]["duration_seconds"] = 5.0
    shot["prompt_rows"] = [
        {"start": 0.0, "end": 5.0, "text": "A woman opens the door."}
    ]
    shot["prompt_text"] = "A woman opens the door."
    if subjects is not None:
        shot["subjects"] = subjects
    state["materials"]["pool"] = _pool(3)
    for index in range(images):
        slot = shot["assets"]["images"][index]
        slot["enabled"] = True
        slot["pool_id"] = "m%d" % (index + 1)
    if markers:
        shot["visual_markers"] = markers
    return state


def _retention_lines(prompt):
    """取出 retention_analysis 段的每一行。"""

    if "retention_analysis:" not in prompt:
        return []
    block = prompt.split("retention_analysis:")[1].split("detailed_description:")[0]
    return [line.strip() for line in block.splitlines() if line.strip()]


def _preview(state):
    parsed = st.parse_control_desk_state(state)
    return desk_prompt.preview_shot_prompt(parsed, 1)["prompt"]


# --------------------------------------------------------------------------- #
# 1. 主体：改了档位，说明句也要跟着变
# --------------------------------------------------------------------------- #
def test_a_subject_override_changes_the_marker_and_the_explanation():
    """主体改了保留档 → 标记变，英文说明句跟着变。"""

    subjects = [
        {
            "id": "s1",
            "name": "女主角",
            "category": PEOPLE,
            "description": "long dark hair",
            "pool_ids": ["m1"],
            "retention": "attribute_transfer",
        }
    ]
    state = _ref_state(subjects=subjects)
    prompt = _preview(state)
    lines = _retention_lines(prompt)
    subject_line = [line for line in lines if "Subject 1" in line]
    assert subject_line, lines
    assert "attribute_transfer" in subject_line[0], subject_line
    # 说明句必须跟着标记走，不能还写着 fully_preserved 的解释。
    assert vocab.VISUAL_RETENTION_DETAILS["attribute_transfer"] in subject_line[0], subject_line
    assert vocab.VISUAL_RETENTION_DETAILS["fully_preserved"] not in subject_line[0], subject_line


def test_the_subject_marker_defaults_to_the_category():
    """没选档位 → 按主体类目自动推导（现状不回退）。"""

    subjects = [
        {
            "id": "s1",
            "name": "女主角",
            "category": PEOPLE,
            "description": "long dark hair",
            "pool_ids": ["m1"],
        }
    ]
    state = _ref_state(subjects=subjects)
    lines = _retention_lines(_preview(state))
    subject_line = [line for line in lines if "Subject 1" in line]
    assert subject_line, lines
    assert "fully_preserved" in subject_line[0], subject_line


# --------------------------------------------------------------------------- #
# 2. 未绑主体的参考图：有覆盖才写保留句
# --------------------------------------------------------------------------- #
def test_an_unbound_picture_writes_no_retention_line_without_a_choice():
    """没绑主体、也没选档位的图：仍然不写保留句（现状不回退）。"""

    state = _ref_state()
    lines = _retention_lines(_preview(state))
    assert not [line for line in lines if "Picture" in line], lines


def test_an_unbound_picture_writes_a_retention_line_when_chosen():
    """未绑主体的图选了档位 → 写出保留行（官方 §6.5 的例句里 Picture N 有保留行）。"""

    state = _ref_state(markers={"m1": "weak_reference"})
    lines = _retention_lines(_preview(state))
    picture_lines = [line for line in lines if "Picture" in line]
    assert picture_lines, lines
    assert "weak_reference" in picture_lines[0], picture_lines
    assert vocab.VISUAL_RETENTION_DETAILS["weak_reference"] in picture_lines[0], picture_lines


def test_a_picture_bound_to_a_subject_is_governed_by_the_subject_row():
    """绑给主体的图：改图那行不生效，主体那行才生效。"""

    subjects = [
        {
            "id": "s1",
            "name": "女主角",
            "category": PEOPLE,
            "description": "long dark hair",
            "pool_ids": ["m1"],
            "retention": "partially_preserved",
        }
    ]
    state = _ref_state(subjects=subjects, markers={"m1": "attribute_transfer"})
    lines = _retention_lines(_preview(state))
    # 图由主体覆盖 → 只剩主体那一行，图自己不再单写一行。
    assert not [line for line in lines if "Picture" in line], lines
    subject_line = [line for line in lines if "Subject 1" in line]
    assert subject_line, lines
    assert "partially_preserved" in subject_line[0], subject_line


# --------------------------------------------------------------------------- #
# 3. 视频：覆盖通道本来就通
# --------------------------------------------------------------------------- #
def test_a_video_override_reaches_the_retention_line():
    """视频那一行改了档位 → 保留行跟着变，说明句也跟着变。"""

    state = _ref_state(images=1)
    shot = state["shots"][0]
    video_slot = shot["assets"]["videos"][0]
    video_slot["enabled"] = True
    video_slot["pool_id"] = "m1"
    state["materials"]["pool"][0]["kind"] = "video"
    state["materials"]["pool"][0]["filename"] = "clip.mp4"
    shot["visual_markers"] = {"m1": "attribute_transfer"}
    lines = _retention_lines(_preview(state))
    video_lines = [line for line in lines if "Video 1" in line]
    assert video_lines, lines
    assert "attribute_transfer" in video_lines[0], video_lines
    assert vocab.VISUAL_RETENTION_DETAILS["attribute_transfer"] in video_lines[0], video_lines


# --------------------------------------------------------------------------- #
# 4. 基础模式 / 老状态 / 不错位
# --------------------------------------------------------------------------- #
def test_base_mode_has_no_retention_section():
    """基础模式：正文里没有 retention_analysis 段。"""

    state = _ref_state(mode="T2VA")
    prompt = _preview(state)
    assert "retention_analysis:" not in prompt, prompt


def test_the_drawer_is_disabled_outside_ref2va():
    """非多参模式：抽屉整段置灰并说明为什么。"""

    assert 'key: "visual"' in MAIN_JS
    assert "视觉保留" in MAIN_JS
    assert 'current.mode !== "Ref2VA"' in MAIN_JS, "基础模式要把这一段置灰"


def test_an_old_state_without_markers_opens_and_keeps_its_lines():
    """老状态（没有 visual_markers）：能打开，保留行与改造前一致。"""

    state = _ref_state()
    state["shots"][0].pop("visual_markers", None)
    parsed = st.parse_control_desk_state(state)
    assert parsed["shots"][0]["visual_markers"] == {}, "老状态要补成空表"
    lines = _retention_lines(desk_prompt.preview_shot_prompt(parsed, 1)["prompt"])
    assert not [line for line in lines if "Picture" in line], lines


def test_the_markers_do_not_shift_when_an_earlier_asset_is_removed():
    """删掉靠前的素材后，其余素材的档位不串位（按素材池 id 存）。"""

    state = _ref_state(images=3, markers={"m2": "weak_reference", "m3": "attribute_transfer"})
    parsed = st.parse_control_desk_state(state)
    shot = parsed["shots"][0]
    # 关掉第一张图：第二、三张的档位不能挪到别人身上。
    shot["assets"]["images"][0]["enabled"] = False
    shot["assets"]["images"][0]["pool_id"] = ""
    lines = _retention_lines(desk_prompt.preview_shot_prompt(parsed, 1)["prompt"])
    picture_lines = [line for line in lines if "Picture" in line]
    assert len(picture_lines) == 2, picture_lines
    assert "weak_reference" in picture_lines[0], picture_lines
    assert "attribute_transfer" in picture_lines[1], picture_lines


def test_the_official_vocabulary_exposes_the_visual_details():
    """视觉侧要有自己的说明句表（否则改了标记、说明还写旧档）。"""

    assert vocab.VISUAL_RETENTION_DETAILS
    for marker in vocab.VISUAL_RETENTION_MARKERS:
        assert marker in vocab.VISUAL_RETENTION_DETAILS, marker
    assert "VISUAL_RETENTION_DETAILS" in vocab.__all__


def test_the_pack_carries_the_user_choice():
    """参考包里要带着用户选的档位（预览与运行期共用这一份）。"""

    pack = build_reference_pack(
        images=[{"pool_id": "m1", "alias": "@图1", "filename": "a.png", "retention": "weak_reference"}],
    )
    assert pack["picture_retentions"]["<Picture 1>"] == "weak_reference"
    assert pack["picture_retention_explicit"]["<Picture 1>"] is True
