"""内核：分行提示词 → 官方切镜句式，以及运镜焦点 / 素材微调的落点。

这些是「界面上的写法」与「真正送进 H3 的官方六段结构」之间的桥，
本轮改了行数限制、运镜焦点和素材微调，官方段名与顺序都不能动。
"""

from __future__ import annotations

from h3_shot_director import h3_five_mode_core as core
from h3_shot_director.h3_reference_pack import build_reference_pack


ROWS = [
    {"start": 0.0, "end": 2.5, "text": "开场全景"},
    {"start": 2.5, "end": 5.0, "text": "切到近景"},
]


def _prompt(**kwargs) -> str:
    base = {
        "mode": "T2VA",
        "input_mode": "标准导演（推荐）",
        "duration_seconds": 5.0,
        "content": "",
    }
    base.update(kwargs)
    return core.build_balanced_chinese_prompt(**base).prompt


def test_parse_prompt_rows_returns_start_and_text():
    entries = core.parse_prompt_rows(ROWS, 5.0)
    assert entries == [(0.0, "开场全景"), (2.5, "切到近景")]


def test_parse_prompt_rows_forces_first_start_to_zero():
    entries = core.parse_prompt_rows([{"start": 1.5, "end": None, "text": "开场"}], 5.0)
    assert entries[0][0] == 0.0


def test_parse_prompt_rows_accepts_json_string():
    entries = core.parse_prompt_rows(
        '[{"start": 0.0, "end": 2.5, "text": "A"}, {"start": 2.5, "end": 5.0, "text": "B"}]',
        5.0,
    )
    assert entries == [(0.0, "A"), (2.5, "B")]


def test_two_rows_use_the_official_cut_sentence():
    prompt = _prompt(prompt_rows=ROWS)
    assert "[Shot 1] 开场全景" in prompt
    assert "[Shot 2] At 00:02.500, the shot cuts to 切到近景" in prompt


def test_more_than_three_rows_are_allowed():
    """旧内核限制「最多 3 段」，现在行数不限。"""

    rows = [
        {"start": 0.0, "end": 1.0, "text": "a"},
        {"start": 1.0, "end": 2.0, "text": "b"},
        {"start": 2.0, "end": 3.0, "text": "c"},
        {"start": 3.0, "end": 4.0, "text": "d"},
        {"start": 4.0, "end": 5.0, "text": "e"},
    ]
    prompt = _prompt(prompt_rows=rows)
    assert "[Shot 5] At 00:04.000, the shot cuts to e" in prompt


def test_rows_win_over_natural_single_paragraph():
    """有行时走分镜编排路径，忽略「创作方式＝自然」的单段假设。"""

    prompt = _prompt(prompt_rows=ROWS, content="这一段应该被忽略")
    assert "[Shot 1] 开场全景" in prompt
    assert "这一段应该被忽略" not in prompt


def test_passthrough_keeps_row_text_verbatim():
    prompt = _prompt(
        input_mode="高级直通（原样使用）",
        prompt_rows=[{"start": 0.0, "end": 5.0, "text": "整段提示词"}],
    )
    assert "整段提示词" in prompt
    assert "[Shot 1]" not in prompt


def test_camera_focus_lands_in_the_director_note():
    prompt = _prompt(
        prompt_rows=ROWS,
        camera_focus="焦点始终落在人物眼睛",
        camera_movement="缓慢推近",
    )
    assert "Director note:" in prompt
    assert "The camera pushes in." in prompt
    assert "焦点始终落在人物眼睛" in prompt
    assert "Camera focus:" not in prompt


def test_camera_params_use_official_sentences_not_ir_labels():
    """官方对齐后不再输出 camera_control_ir 与 Shot size:/Camera movement: 标签堆。"""

    prompt = _prompt(
        prompt_rows=ROWS,
        shot_size="特写",
        camera_movement="Arc Shot",
        camera_speed="at slow speed",
        motion_strength="with small amplitude",
    )
    assert "camera_control_ir:" not in prompt
    assert "Shot size:" not in prompt
    assert "Camera movement:" not in prompt
    assert "The camera arcs around the subject with small amplitude at slow speed, framing a close-up." in prompt
    assert "The subject's movement stays" not in prompt


def test_camera_focus_alone_still_lands_in_the_director_note():
    prompt = _prompt(prompt_rows=ROWS, camera_focus="焦点在眼睛")
    assert "焦点在眼睛" in prompt
    assert "Camera focus:" not in prompt
    assert "camera_control_ir:" not in prompt


def test_official_sections_keep_their_names_and_order():
    prompt = _prompt(prompt_rows=ROWS, mode="Ref2VA", reference_pack=build_reference_pack())
    order = [
        "subject_definitions:",
        "summary:",
        "retention_analysis:",
        "detailed_description:",
        "overall_soundscape:",
        "non_diegetic_music:",
    ]
    positions = [prompt.index(name) for name in order]
    assert positions == sorted(positions)


def test_usage_tweak_is_appended_to_the_declaration_sentence():
    pack = build_reference_pack(
        images=[
            {
                "filename": "hero.png",
                "alias": "@主角",
                "role": "主角身份",
                "slot": 1,
                "tweak": "戴墨镜",
            }
        ]
    )
    prompt = _prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        reference_pack=pack,
        content="人物推门进来",
    )
    assert (
        "<Subject 1> is the 主角 defined by <Picture 1>, used as the on-screen character. "
        "Refine: 戴墨镜." in prompt
    )


def test_usage_tweak_compiles_mentions_into_official_tokens():
    pack = build_reference_pack(
        images=[
            {
                "filename": "hero.png",
                "alias": "@主角",
                "role": "主角身份",
                "slot": 1,
                "tweak": "和 @主角 保持一致",
            }
        ]
    )
    prompt = _prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        reference_pack=pack,
        content="人物推门进来",
    )
    assert "Refine: 和 <Picture 1> 保持一致." in prompt
