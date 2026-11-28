"""主体（Subject）：从界面条目到官方六段提示词的全链路。

主体是本轮的核心改动：编辑区的「主体参考素材」从固定两行改成逐条添加的清单，
每一行 = 名称（身份短语）＋ 类型（官方四类）＋ 描述（要跟随的特征）＋ 绑定的参考图。

这里钉住的是**官方句式**与**编号口径**：

* 定义句：``<Subject 1> is the … in <Picture 1>, with|featuring …``；
* 保留句：``<Subject 1> (appears in [Shot 1]): fully_preserved - …``；
* 摘要句：``<Subject 1> supplies … for this shot.``；
* 编号：只有**有效主体**（有描述或有绑定图）才占号；
* @ 作用域：逐镜可 @主体，全局只能 @素材。
"""

from __future__ import annotations

import json

from h3_shot_director import control_desk_state as st
from h3_shot_director import control_desk_prompt as prompt_mod
from h3_shot_director import h3_five_mode_core as core
from h3_shot_director.h3_reference_pack import build_reference_pack


PEOPLE = "people_animals_objects"
SCENES = "scenes_backgrounds_environments"
CLOTHING = "clothing_props_interfaces_effects"
STYLES = "styles_actions_expressions_poses"


def _images() -> list[dict]:
    return [
        {"pool_id": "m1", "alias": "@主角", "filename": "a.png"},
        {"pool_id": "m2", "alias": "@侧面", "filename": "b.png"},
        {"pool_id": "m3", "alias": "@街景", "filename": "c.png"},
    ]


def _subjects() -> list[dict]:
    return [
        {
            "id": "s1",
            "name": "女主角",
            "category": PEOPLE,
            "description": "long dark hair, a blue cardigan",
            "picture_tokens": ["<Picture 1>"],
        },
        {
            "id": "s2",
            "name": "old alley",
            "category": SCENES,
            "description": "an exposed brick wall",
            "picture_tokens": ["<Picture 3>"],
        },
    ]


def _prompt(**kwargs) -> str:
    subjects = kwargs.pop("subjects", _subjects())
    pack = build_reference_pack(images=_images(), subjects=subjects)
    base = {
        "mode": "Ref2VA",
        "input_mode": "标准导演（推荐）",
        "duration_seconds": 5.0,
        "content": "",
        "reference_pack": pack,
        "subjects": json.dumps(subjects, ensure_ascii=False),
    }
    base.update(kwargs)
    return core.build_balanced_chinese_prompt(**base).prompt


# --------------------------------------------------------------------------- #
# 状态层：主体归一化
# --------------------------------------------------------------------------- #
def _parse_shot(shot: dict, pool: list[dict] | None = None) -> dict:
    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "shots": [shot],
            "materials": {"pool": pool or []},
        }
    )
    return state["shots"][0]


def test_subject_name_is_kept_verbatim():
    """名称保留原文：它就是提示词里的身份短语。"""

    shot = _parse_shot(
        {
            "id": "shot-1",
            "subjects": [
                {"name": "女主角", "category": PEOPLE, "description": "x", "pool_ids": []},
            ],
        }
    )
    assert shot["subjects"][0]["name"] == "女主角"


def test_duplicate_subject_names_get_a_suffix():
    shot = _parse_shot(
        {
            "id": "shot-1",
            "subjects": [
                {"name": "女主角", "category": PEOPLE, "description": "a"},
                {"name": "女主角", "category": PEOPLE, "description": "b"},
            ],
        }
    )
    assert [item["name"] for item in shot["subjects"]] == ["女主角", "女主角_2"]


def test_illegal_category_falls_back_to_the_default():
    shot = _parse_shot(
        {
            "id": "shot-1",
            "subjects": [{"name": "甲", "category": "自创类目", "description": "x"}],
        }
    )
    assert shot["subjects"][0]["category"] == PEOPLE


def test_stale_pool_ids_are_dropped():
    """绑定的素材没了，绑定关系要跟着掉。"""

    shot = _parse_shot(
        {
            "id": "shot-1",
            "subjects": [{"name": "甲", "description": "x", "pool_ids": ["m1", "gone"]}],
        },
        pool=[{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}],
    )
    assert shot["subjects"][0]["pool_ids"] == ["m1"]


def test_only_images_can_be_bound():
    shot = _parse_shot(
        {
            "id": "shot-1",
            "subjects": [{"name": "甲", "description": "x", "pool_ids": ["v1"]}],
        },
        pool=[{"id": "v1", "kind": "video", "filename": "a.mp4", "alias": "片子"}],
    )
    assert shot["subjects"][0]["pool_ids"] == []


# --------------------------------------------------------------------------- #
# 旧状态迁移
# --------------------------------------------------------------------------- #
def test_legacy_usage_becomes_subjects():
    shot = _parse_shot(
        {
            "id": "shot-1",
            "usage": {"character": ["m1"], "background": ["m2"], "ambient": ["m3"]},
            "usage_tweaks": {"m1": "戴墨镜"},
        },
        pool=[
            {"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"},
            {"id": "m2", "kind": "image", "filename": "b.png", "alias": "街景"},
            {"id": "m3", "kind": "audio", "filename": "c.mp3", "alias": "环境声"},
        ],
    )
    subjects = shot["subjects"]
    assert len(subjects) == 2
    assert subjects[0]["name"] == "主角"
    assert subjects[0]["category"] == PEOPLE
    assert subjects[0]["description"] == "戴墨镜"
    assert subjects[1]["name"] == "街景"
    assert subjects[1]["category"] == SCENES


def test_legacy_ambient_bucket_is_ignored():
    shot = _parse_shot(
        {
            "id": "shot-1",
            "usage": {"character": [], "background": [], "ambient": ["m3"]},
        },
        pool=[{"id": "m3", "kind": "audio", "filename": "c.mp3", "alias": "环境声"}],
    )
    assert shot["subjects"] == []


# --------------------------------------------------------------------------- #
# 定义句：官方句式
# --------------------------------------------------------------------------- #
def test_definition_sentence_follows_the_official_pattern():
    prompt = _prompt(content="@女主角 推门进来")
    assert "<Subject 1> is 女主角 in <Picture 1>, with long dark hair, a blue cardigan." in prompt


def test_scene_category_uses_featuring():
    prompt = _prompt(content="@old_alley 透进暖光")
    assert "<Subject 2> is the old alley in <Picture 3>, featuring an exposed brick wall." in prompt


def test_multiple_pictures_use_the_official_source_list():
    subjects = [
        {
            "id": "s1",
            "name": "the woman",
            "category": PEOPLE,
            "description": "thick white fur",
            "picture_tokens": ["<Picture 1>", "<Picture 2>"],
        },
    ]
    prompt = _prompt(subjects=subjects, content="@the_woman 走过来")
    assert "in <Picture 1> and <Picture 2>" in prompt


def test_three_pictures_use_the_official_and_list():
    subjects = [
        {
            "id": "s1",
            "name": "the woman",
            "category": PEOPLE,
            "description": "thick white fur",
            "picture_tokens": ["<Picture 1>", "<Picture 2>", "<Picture 3>"],
        },
    ]
    prompt = _prompt(subjects=subjects, content="@the_woman 走过来")
    assert "in <Picture 1>, <Picture 2>, and <Picture 3>" in prompt


def test_empty_name_falls_back_to_the_category_phrase():
    subjects = [
        {
            "id": "s1",
            "name": "",
            "category": PEOPLE,
            "description": "thick white fur",
            "picture_tokens": ["<Picture 1>"],
        },
    ]
    prompt = _prompt(subjects=subjects, content="一个人走过")
    assert "<Subject 1> is the character in <Picture 1>" in prompt


def test_bound_picture_does_not_get_its_own_line():
    """官方 §2.2：只当来源的图不另起 <Picture N> 行。"""

    prompt = _prompt(content="@女主角 推门进来")
    definitions = prompt.split("summary:")[0]
    assert "<Picture 1> is the" not in definitions
    assert "is the background reference" not in definitions


def test_empty_subject_does_not_take_a_number():
    """空主体（没描述也没绑定图）不进提示词、不占号。"""

    subjects = [
        {"id": "s0", "name": "空的", "category": PEOPLE, "description": "", "picture_tokens": []},
        {
            "id": "s1",
            "name": "女主角",
            "category": PEOPLE,
            "description": "long dark hair",
            "picture_tokens": ["<Picture 1>"],
        },
    ]
    prompt = _prompt(subjects=subjects, content="@女主角 推门进来")
    assert "<Subject 1> is 女主角" in prompt
    assert "空的" not in prompt
    assert "<Subject 2>" not in prompt


# --------------------------------------------------------------------------- #
# 保留句 / 摘要句
# --------------------------------------------------------------------------- #
def test_retention_markers_follow_the_category():
    subjects = [
        {
            "id": "s1",
            "name": "a",
            "category": PEOPLE,
            "description": "x",
            "picture_tokens": ["<Picture 1>"],
        },
        {
            "id": "s2",
            "name": "b",
            "category": SCENES,
            "description": "y",
            "picture_tokens": ["<Picture 3>"],
        },
        {
            "id": "s3",
            "name": "c",
            "category": CLOTHING,
            "description": "z",
            "picture_tokens": ["<Picture 2>"],
        },
        {
            "id": "s4",
            "name": "d",
            "category": STYLES,
            "description": "w",
            "picture_tokens": ["<Picture 3>"],
        },
    ]
    prompt = _prompt(subjects=subjects, content="@a @b @c @d")
    assert "<Subject 1> (appears in [Shot 1]): fully_preserved -" in prompt
    assert "<Subject 2> (appears in [Shot 1]): weak_reference -" in prompt
    assert "<Subject 3> (appears in [Shot 1]): partially_preserved -" in prompt
    assert "<Subject 4> (appears in [Shot 1]): attribute_transfer -" in prompt


def test_appears_in_uses_the_shots_where_the_subject_shows_up():
    rows = [
        {"start": 0.0, "end": 2.5, "text": "@女主角 推门进来"},
        {"start": 2.5, "end": 5.0, "text": "特写街道"},
    ]
    prompt = _prompt(content="", prompt_rows=rows)
    assert "<Subject 1> (appears in [Shot 1]):" in prompt


def test_summary_lists_what_every_subject_supplies():
    prompt = _prompt(content="@女主角 推门进来")
    assert (
        "<Subject 1> supplies the character's identity and appearance for this shot."
        in prompt
    )


# --------------------------------------------------------------------------- #
# @ 解析
# --------------------------------------------------------------------------- #
def test_subject_mention_resolves_to_the_subject_token():
    prompt = _prompt(content="@女主角 推门进来")
    assert "<Subject 1> 推门进来" in prompt


def test_material_alias_still_resolves_to_a_picture_token():
    prompt = _prompt(content="@主角 推门进来")
    assert "<Picture 1> 推门进来" in prompt


def test_unknown_mention_reports_the_available_names():
    try:
        _prompt(content="@不存在 推门进来")
    except ValueError as exc:
        message = str(exc)
        assert "没有对应的主体或素材" in message
        assert "@女主角" in message
    else:  # pragma: no cover - 断言失败时给出明确信息
        raise AssertionError("没接上的 @引用必须报错")


def test_dialogue_shortcut_uses_the_subject_and_numbers_speakers():
    prompt = _prompt(content="@女主角 台词: 你好")
    assert "<Subject 1> (S1) says" in prompt


def test_dialogue_shortcut_numbers_speakers_by_first_appearance():
    rows = [
        {"start": 0.0, "end": 2.5, "text": "@old_alley 台词: 风很大"},
        {"start": 2.5, "end": 5.0, "text": "@女主角 台词: 你好"},
    ]
    prompt = _prompt(content="", prompt_rows=rows)
    assert "<Subject 2> (S1) says" in prompt
    assert "<Subject 1> (S2) says" in prompt


def test_dialogue_shortcut_accepts_a_bound_picture_alias():
    prompt = _prompt(content="@主角 台词: 你好")
    assert "<Subject 1> (S1) says" in prompt


# --------------------------------------------------------------------------- #
# @ 作用域：全局只能 @素材
# --------------------------------------------------------------------------- #
def test_global_prompt_can_use_material_aliases():
    prompt = _prompt(content="@女主角 推门进来", global_prompt_text="统一画风：@主角 的电影感")
    assert "统一画风：<Picture 1> 的电影感" in prompt
    # 全局段仍排在第一行的**内容**之前（与既有拼接口径一致：全局 → 本镜）。
    assert prompt.index("统一画风") < prompt.index("推门进来")


def test_global_prompt_rejects_a_subject_name():
    try:
        _prompt(content="@女主角 推门进来", global_prompt_text="统一画风：@女主角")
    except ValueError as exc:
        message = str(exc)
        assert "全局提示词只能 @素材" in message
        assert "女主角" in message
    else:  # pragma: no cover
        raise AssertionError("全局提示词里写主体名必须报错")


# --------------------------------------------------------------------------- #
# 六段结构与中文告警
# --------------------------------------------------------------------------- #
def test_six_sections_keep_their_names_and_order():
    prompt = _prompt(content="@女主角 推门进来")
    sections = [
        "subject_definitions:",
        "summary:",
        "retention_analysis:",
        "detailed_description:",
        "overall_soundscape:",
        "non_diegetic_music:",
    ]
    positions = [prompt.index(name) for name in sections]
    assert positions == sorted(positions)
    for name in sections:
        assert prompt.count(name) == 1


def test_chinese_subject_name_only_warns():
    """名称含中文：告警但不阻断（官方要求正文全英文，这是格式不合规提醒）。"""

    subjects = _subjects()
    pack = build_reference_pack(images=_images(), subjects=subjects)
    result = core.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="@女主角 推门进来",
        reference_pack=pack,
        subjects=json.dumps(subjects, ensure_ascii=False),
    )
    assert any("全英文" in item for item in result.warnings)
    assert "<Subject 1> is 女主角" in result.prompt


# --------------------------------------------------------------------------- #
# 预览 = 运行期
# --------------------------------------------------------------------------- #
def _state_with_subject() -> dict:
    return st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "globals": {"prompt_text": "统一画风：@主角 的电影感"},
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "Ref2VA",
                    "prompt_rows": [
                        {"start": 0.0, "end": 2.5, "text": "@女主角 推门进来"},
                    ],
                    "assets": {
                        "images": [
                            {"pool_id": "m1", "enabled": True},
                            {"pool_id": "m3", "enabled": True},
                        ]
                    },
                    "subjects": [
                        {
                            "id": "s1",
                            "name": "女主角",
                            "category": PEOPLE,
                            "description": "long dark hair",
                            "pool_ids": ["m1"],
                        },
                        {
                            "id": "s2",
                            "name": "old alley",
                            "category": SCENES,
                            "description": "an exposed brick wall",
                            "pool_ids": ["m3"],
                        },
                    ],
                }
            ],
            "materials": {
                "pool": [
                    {"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"},
                    {"id": "m3", "kind": "image", "filename": "c.png", "alias": "街景"},
                ]
            },
        }
    )


def test_preview_matches_the_runtime_prompt_verbatim():
    state = _state_with_subject()
    preview = prompt_mod.preview_shot_prompt(state, 1)
    plan = st.resolve_control_desk_plan(state)
    entry = plan["shots"][0]
    config = entry["config"]
    inputs = prompt_mod.build_director_inputs(entry, config)
    runtime = core.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode=inputs["input_mode"],
        duration_seconds=inputs["duration_seconds"],
        content=inputs["content"],
        overall_soundscape=inputs["overall_soundscape"],
        non_diegetic_music=inputs["non_diegetic_music"],
        constraints=inputs["constraints"],
        advanced_supplement=inputs["advanced_supplement"],
        shot_size=inputs["shot_size"],
        camera_movement=inputs["camera_movement"],
        camera_speed=inputs["camera_speed"],
        motion_strength=inputs["motion_strength"],
        n_grid=inputs.get("n_grid", "不使用N宫格"),
        grid_order=inputs.get("grid_order", "从左到右、从上到下"),
        prompt_rows=inputs["prompt_rows"],
        subjects=inputs["subjects"],
        global_prompt_text=inputs["global_prompt_text"],
        reference_pack=prompt_mod._preview_reference_pack(entry),
    )
    assert preview["prompt"] == runtime.prompt
    assert "<Subject 1> is 女主角 in <Picture 1>" in preview["prompt"]


def test_plan_resolves_subject_picture_tokens():
    state = _state_with_subject()
    plan = st.resolve_control_desk_plan(state)
    subjects = plan["shots"][0]["subjects"]
    assert subjects[0]["picture_tokens"] == ["<Picture 1>"]
    assert subjects[1]["picture_tokens"] == ["<Picture 2>"]
