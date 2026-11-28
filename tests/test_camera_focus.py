"""运镜焦点与素材微调：落到官方六段里的哪个位置。

硬约束（计划目标 11）：新增内容**只落入既有段落**——
运镜焦点进 ``detailed_description`` 的 ``Director note``，
素材微调进 ``subject_definitions`` 的用途声明句。
六段段名与顺序一个字都不能改。
"""

from __future__ import annotations

from h3_shot_director import h3_five_mode_core as core
from h3_shot_director.h3_reference_pack import (
    ROLE_AMBIENT,
    ROLE_BACKGROUND,
    ROLE_CHARACTER,
    build_reference_pack,
)


def _pack_with_tweak(tweak: str) -> dict:
    return build_reference_pack(
        images=[
            {
                "filename": "hero.png",
                "alias": "@主角",
                "role": ROLE_CHARACTER,
                "slot": 1,
                "tweak": tweak,
            }
        ]
    )


def _ref_prompt(pack: dict, content: str = "人物推门进来") -> str:
    return core.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content=content,
        reference_pack=pack,
    ).prompt


def test_camera_focus_is_in_detailed_description():
    prompt = _ref_prompt(build_reference_pack(), content="人物推门进来")
    assert "detailed_description:" in prompt


def test_camera_focus_is_written_as_free_text():
    prompt = core.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        camera_focus="焦点始终落在人物眼睛",
    ).prompt
    assert "焦点始终落在人物眼睛" in prompt
    assert "Camera focus:" not in prompt
    assert "camera_control_ir:" not in prompt


def test_camera_focus_compiles_mentions():
    """运镜焦点里的 ``@别名`` 也要编译成 ``<Picture N>``。"""

    pack = build_reference_pack(
        images=[{"filename": "hero.png", "alias": "@主角", "role": "主角身份", "slot": 1}]
    )
    prompt = core.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        reference_pack=pack,
        camera_focus="焦点落在 @主角 的眼睛",
    ).prompt
    assert "焦点落在 <Picture 1> 的眼睛" in prompt
    assert "Camera focus:" not in prompt


def test_usage_tweak_appends_refine_clause():
    prompt = _ref_prompt(_pack_with_tweak("雪地逆光，冷蓝色调"))
    assert "Refine: 雪地逆光，冷蓝色调." in prompt
    assert "subject_definitions:" in prompt


def test_usage_tweak_compiles_mentions():
    prompt = _ref_prompt(_pack_with_tweak("和 @主角 保持一致"))
    assert "Refine: 和 <Picture 1> 保持一致." in prompt


def test_subject_is_only_for_on_screen_character():
    """``<Subject N>`` 只给「出镜人物」；参考背景只占 ``<Picture N>``。"""

    pack = build_reference_pack(
        images=[
            {"filename": "hero.png", "alias": "@主角", "role": ROLE_CHARACTER, "slot": 1},
            {"filename": "bg.png", "alias": "@场景", "role": ROLE_BACKGROUND, "slot": 2},
        ]
    )
    prompt = _ref_prompt(pack)
    assert "<Subject 1> is the 主角 defined by <Picture 1>" in prompt
    assert "<Subject 2>" not in prompt
    assert "<Picture 2> is the background reference for this shot" in prompt


def test_ambient_role_no_longer_produces_a_declaration():
    """「参考背景声」已下线：状态层不再给音频派这个用途。"""

    from h3_shot_director import control_desk_state as st

    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "materials": {
                "pool": [
                    {
                        "id": "m1",
                        "kind": "audio",
                        "filename": "H3ShotDirector/短片/环境声.mp3",
                        "alias": "@环境声",
                    }
                ]
            },
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "Ref2VA",
                    "prompt_text": "开场",
                    "assets": {"audios": [{"pool_id": "m1", "enabled": True}]},
                }
            ],
        }
    )
    plan = st.resolve_control_desk_plan(state)
    audios = plan["shots"][0]["references"]["audios"]
    assert audios
    # 音频仍按节点自带的「声线用途」走，但**不再**是「参考背景声」。
    assert audios[0]["role"] != ROLE_AMBIENT
