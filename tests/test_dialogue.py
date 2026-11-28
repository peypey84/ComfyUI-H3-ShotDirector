# -*- coding: utf-8 -*-
"""台词与画面文字：官方 base §5.4／§5.5 的落地契约。

这一组钉住的是**官方句式**与**编号口径**：

* 说话人 ID (S1)／(S2)：按目标视频里**真实发声事件的顺序**分配一次，
  跨镜头复用同一个 ID（官方：not independently assigned or renumbered）；
* d 标签里**只有**语言标签 ＋ 用户原文，身份短语／ID／语气都在外面；
* 旁白固定句式 says in an off-screen voiceover ＋ 嘴唇保持闭合；
* 跨切镜用 scenetrans（两段连接点都写）＋ 官方延续短语；
* 被结尾截断写 cutoff；
* 画面可见文字用英文双引号包住、原样保留、不翻译；
* d 标签内标点统一到 , . ? !（ref §6.4）；
* 台词不重复写进 overall_soundscape。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from h3_shot_director import control_desk_prompt as desk_prompt
from h3_shot_director import control_desk_state as st
from h3_shot_director import h3_five_mode_core as core
from h3_shot_director import h3_official_vocab as vocab
from h3_shot_director.control_desk_dialogue import (
    dialogue_context,
    enrich_dialogue,
    resolve_speaker_registry,
    speaker_table,
)
from h3_shot_director.h3_reference_pack import build_reference_pack

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")

PEOPLE = "people_animals_objects"


def _images():
    return [{"pool_id": "m1", "alias": "@主角", "filename": "a.png"}]


def _subjects():
    return [
        {
            "id": "s1",
            "name": "女主角",
            "category": PEOPLE,
            "description": "long dark hair, a blue cardigan",
            "picture_tokens": ["<Picture 1>"],
        }
    ]


def _dialogue(speakers, language="Auto", continuity=""):
    return {
        "enabled": True,
        "language": language,
        "lip_sync": "自然同步（推荐）",
        "continuity": continuity,
        "speakers": speakers,
    }


def _speaker(name="", subject="", voice="青年女声", emotion="冷静", accent="普通话", lines=None):
    return {
        "name": name,
        "subject": subject,
        "voice": voice,
        "emotion": emotion,
        "accent": accent,
        "lines": lines if lines is not None else [],
    }


def _line(text, start=0.0, end=2.5, kind="dialogue"):
    return {"start": start, "end": end, "text": text, "kind": kind}


def _ref_prompt(dialogue=None, visible_text=None, speaker_ids=None, subjects=None, **kwargs):
    """多参模式的提示词（走真实内核）。"""

    people = subjects if subjects is not None else _subjects()
    pack = build_reference_pack(images=_images(), subjects=people)
    base = {
        "mode": "Ref2VA",
        "input_mode": "标准导演（推荐）",
        "duration_seconds": 5.0,
        "content": "A woman opens the door.",
        "reference_pack": pack,
        "subjects": json.dumps(people, ensure_ascii=False),
    }
    if dialogue is not None:
        base["dialogue"] = json.dumps(dialogue, ensure_ascii=False)
    if visible_text is not None:
        base["visible_text"] = json.dumps(visible_text, ensure_ascii=False)
    if speaker_ids is not None:
        base["speaker_ids"] = json.dumps(speaker_ids, ensure_ascii=False)
    base.update(kwargs)
    return core.build_balanced_chinese_prompt(**base).prompt


def _base_prompt(dialogue=None, visible_text=None, speaker_ids=None, **kwargs):
    """基础模式（文生）的提示词：同样能出 (S1) 与 d 标签。"""

    base = {
        "mode": "T2VA",
        "input_mode": "时间轴分镜",
        "duration_seconds": 5.0,
        "content": "A woman opens the door.",
    }
    if dialogue is not None:
        base["dialogue"] = json.dumps(dialogue, ensure_ascii=False)
    if visible_text is not None:
        base["visible_text"] = json.dumps(visible_text, ensure_ascii=False)
    if speaker_ids is not None:
        base["speaker_ids"] = json.dumps(speaker_ids, ensure_ascii=False)
    base.update(kwargs)
    return core.build_balanced_chinese_prompt(**base).prompt


def _desk_state(shots=2, mode="T2VA"):
    """一份能跑通工作台链路的状态（基础模式 ＋ 独立分镜）。"""

    state = st.default_control_desk_state()
    base = state["shots"][0]
    state["shots"] = [copy.deepcopy(base) for _ in range(shots)]
    state["globals"]["continuity_mode"] = "独立分镜"
    for index, shot in enumerate(state["shots"], start=1):
        shot["id"] = "shot-%d" % index
        shot["title"] = "镜头%d" % index
        shot["mode"] = mode
        shot["continuity"]["mode"] = "独立分镜"
        shot["production"]["duration_seconds"] = 5.0
        shot["prompt_rows"] = [
            {"start": 0.0, "end": 3.0, "text": "A woman opens the door."},
            {"start": 3.0, "end": 5.0, "text": "She turns to the window."},
        ]
        shot["prompt_text"] = "A woman opens the door."
        shot["subjects"] = [
            {
                "id": "s1",
                "name": "女主角",
                "category": PEOPLE,
                "description": "long dark hair",
                "pool_ids": [],
            }
        ]
    return state


# --------------------------------------------------------------------------- #
# 1. 编号：一次分配、跨镜复用
# --------------------------------------------------------------------------- #
def test_speaker_ids_are_assigned_once_and_reused_across_shots():
    """同一主体在第 1、2 镜发声 → 两处都是 (S1)。"""

    state = _desk_state(shots=2)
    for shot in state["shots"]:
        shot["dialogue"] = _dialogue([_speaker(subject="女主角", lines=[_line("你终于来了")])])
    parsed = st.parse_control_desk_state(state)
    plan = st.resolve_control_desk_plan(parsed)
    registry = resolve_speaker_registry(plan)
    assert registry, "说话人没有拿到编号"
    assert set(registry.values()) == {"S1"}, registry
    first = desk_prompt.preview_shot_prompt(parsed, 1)
    second = desk_prompt.preview_shot_prompt(parsed, 2)
    assert "(S1)" in first["prompt"], first["prompt"]
    assert "(S1)" in second["prompt"], second["prompt"]
    table = speaker_table(plan)
    assert len(table) == 1
    assert table[0]["id"] == "S1"
    assert table[0]["shot_ids"] == [1, 2]


def test_speaker_ids_follow_the_real_speaking_order():
    """编号按真实发声顺序分配：谁先开口谁拿 (S1)。"""

    state = _desk_state(shots=1)
    state["shots"][0]["dialogue"] = _dialogue(
        [
            _speaker(subject="女主角", lines=[_line("甲", start=2.0, end=3.0)]),
            _speaker(name="路人", lines=[_line("乙", start=0.0, end=1.0)]),
        ]
    )
    parsed = st.parse_control_desk_state(state)
    plan = st.resolve_control_desk_plan(parsed)
    registry = resolve_speaker_registry(plan)
    # 路人先开口（0.0 秒）→ 拿 (S1)；女主角后开口 → 拿 (S2)。
    assert registry["name:路人"] == "S1", registry
    assert registry["subject:女主角"] == "S2", registry


def test_the_speaker_table_is_read_only():
    """编号表只读：界面上没有编号选择控件。"""

    assert "speaker_table" in MAIN_JS
    assert 'key: "S1"' not in MAIN_JS, "界面不该有编号选择控件"
    assert 'key: "S2"' not in MAIN_JS, "界面不该有编号选择控件"


# --------------------------------------------------------------------------- #
# 2. 官方句式
# --------------------------------------------------------------------------- #
def test_a_bound_subject_speaks_with_the_official_sentence():
    """主体发声：Subject 标签 ＋ (S1) ＋ says: ＋ d 标签。"""

    prompt = _ref_prompt(
        dialogue=_dialogue([_speaker(subject="女主角", lines=[_line("你终于来了")])]),
        speaker_ids={"subject:女主角": "S1"},
    )
    assert "<Subject 1> (S1)" in prompt, prompt
    assert "says: <d>[Chinese] 你终于来了.</d>" in prompt, prompt


def test_base_mode_can_also_produce_dialogue():
    """基础模式（文生）也要能出 (S1) 与 d 标签。"""

    prompt = _base_prompt(
        dialogue=_dialogue([_speaker(name="女主角", lines=[_line("你终于来了")])]),
        speaker_ids={"name:女主角": "S1"},
    )
    assert "(S1)" in prompt, prompt
    assert "<d>[Chinese] 你终于来了.</d>" in prompt, prompt


def test_the_identity_phrase_and_the_id_stay_outside_the_d_tags():
    """d 标签里只有语言标签与原文。"""

    prompt = _ref_prompt(
        dialogue=_dialogue([_speaker(subject="女主角", lines=[_line("你终于来了")])]),
        speaker_ids={"subject:女主角": "S1"},
    )
    inside = prompt.split("<d>")[1].split("</d>")[0]
    assert inside.strip() == "[Chinese] 你终于来了.", inside
    assert "(S1)" not in inside


def test_the_first_appearance_gives_enough_identification():
    """首次出现给足识别信息；后续出现简写成 in the same voice。"""

    state = _desk_state(shots=2)
    for shot in state["shots"]:
        shot["dialogue"] = _dialogue(
            [_speaker(subject="女主角", lines=[_line("第一句", start=0.0, end=1.0)])]
        )
    parsed = st.parse_control_desk_state(state)
    first = desk_prompt.preview_shot_prompt(parsed, 1)["prompt"]
    second = desk_prompt.preview_shot_prompt(parsed, 2)["prompt"]
    assert "in a calm clear youthful female voice" in first, first
    assert "in the same voice" in second, second


def test_narration_uses_the_official_voiceover_sentence():
    """旁白：固定句式 ＋ 嘴唇保持闭合。"""

    prompt = _ref_prompt(
        dialogue=_dialogue(
            [_speaker(subject="女主角", lines=[_line("我仍记得那条路", kind="narration")])]
        ),
        speaker_ids={"subject:女主角": "S1"},
    )
    assert "says in an off-screen voiceover:" in prompt, prompt
    assert "lips remain completely closed." in prompt, prompt


def test_lyrics_use_the_singing_verb():
    """歌词用 sings。"""

    prompt = _ref_prompt(
        dialogue=_dialogue(
            [_speaker(subject="女主角", lines=[_line("月光照进来", kind="lyric")])]
        ),
        speaker_ids={"subject:女主角": "S1"},
    )
    assert "sings: <d>[Chinese] 月光照进来.</d>" in prompt, prompt


def test_two_speakers_at_the_same_moment_use_a_compound_id():
    """同一时刻两人发声：官方用复合编号 (S1,S2)。"""

    prompt = _ref_prompt(
        dialogue=_dialogue(
            [
                _speaker(subject="女主角", lines=[_line("快跑", start=0.0, end=1.0)]),
                _speaker(name="路人", lines=[_line("等等我", start=0.0, end=1.0)]),
            ]
        ),
        speaker_ids={"subject:女主角": "S1", "name:路人": "S2"},
    )
    assert "(S1,S2)" in prompt, prompt
    assert "say together:" in prompt, prompt


def test_dialogue_crossing_a_cut_marks_both_connecting_points():
    """跨切镜：两段连接点都写 scenetrans，并写明延续短语。"""

    prompt = _base_prompt(
        dialogue=_dialogue(
            [_speaker(name="女主角", lines=[_line("你终于来了", start=0.0, end=4.0)])],
            continuity="carries over from the previous shot",
        ),
        speaker_ids={"name:女主角": "S1"},
        prompt_rows=json.dumps(
            [
                {"start": 0.0, "end": 3.0, "text": "A woman opens the door."},
                {"start": 3.0, "end": 5.0, "text": "She turns to the window."},
            ]
        ),
    )
    assert prompt.count("<scenetrans>") == 2, prompt
    assert "carries over from the previous shot" in prompt, prompt


def test_speech_truncated_by_the_end_marks_cutoff():
    """被本镜结尾截断：句末写 cutoff。"""

    prompt = _base_prompt(
        dialogue=_dialogue(
            [_speaker(name="女主角", lines=[_line("你终于来了", start=0.0, end=5.0)])]
        ),
        speaker_ids={"name:女主角": "S1"},
    )
    assert "<cutoff>" in prompt, prompt


def test_visible_text_is_quoted_and_kept_verbatim():
    """画面可见文字：英文双引号包住、原样保留、不翻译。"""

    prompt = _base_prompt(
        visible_text=[
            {
                "start": 0.0,
                "end": 5.0,
                "text": "营业中",
                "context": "A red neon sign above the doorway",
            }
        ],
    )
    assert 'reading "营业中"' in prompt, prompt
    assert not vocab.find_cjk(prompt), vocab.find_cjk(prompt)


def test_dialogue_never_repeats_into_the_soundscape():
    """台词／唱歌不写进 overall_soundscape（官方 §5.6）。"""

    prompt = _base_prompt(
        dialogue=_dialogue([_speaker(name="女主角", lines=[_line("你终于来了")])]),
        speaker_ids={"name:女主角": "S1"},
    )
    soundscape = prompt.split("overall_soundscape:")[1].split("non_diegetic_music:")[0]
    assert "你终于来了" not in soundscape, soundscape


def test_the_punctuation_inside_d_tags_follows_the_official_marks():
    """官方 ref §6.4：句末统一到 . ? !，不再是中文句号。"""

    prompt = _base_prompt(
        dialogue=_dialogue([_speaker(name="女主角", lines=[_line("你终于来了")])]),
        speaker_ids={"name:女主角": "S1"},
    )
    assert "你终于来了.</d>" in prompt, prompt
    assert "你终于来了。</d>" not in prompt, prompt


def test_the_inline_shortcut_shares_the_same_speaker_id():
    """内联快捷式与抽屉共用同一个编号。"""

    prompt = _ref_prompt(
        dialogue=_dialogue(
            [_speaker(subject="女主角", lines=[_line("抽屉里的一句", start=0.0, end=1.0)])]
        ),
        speaker_ids={"subject:女主角": "S1"},
        content="@女主角 台词:内联的一句",
    )
    assert prompt.count("(S1)") >= 2, prompt
    assert "内联的一句" in prompt, prompt
    assert "(S2)" not in prompt, prompt


# --------------------------------------------------------------------------- #
# 3. 工作台：没有「创作方式」了
# --------------------------------------------------------------------------- #
def test_the_workbench_has_no_creation_style_dropdown():
    """工作台不再暴露创作方式下拉（三档不是官方参数）。"""

    assert "INPUT_STYLES" not in COMMON_JS, "前端的创作方式词表要下线"
    assert "INPUT_STYLES" not in MAIN_JS, "主界面还在用创作方式下拉"
    assert 'field("创作方式"' not in MAIN_JS, "工作台不该再有创作方式下拉"
    # 2026-11-29：抽屉名里的「（高级）」四个字按用户要求去掉，就叫「宫格」（抽屉本身留着）。
    assert 'el("summary", "", "宫格")' in MAIN_JS, "抽屉要叫「宫格」"
    assert "宫格（高级）" not in MAIN_JS, "旧名「宫格（高级）」要下线"


def test_the_workbench_always_uses_the_timeline_mode():
    """工作台一律走时间轴模式：形态由行数涌现。"""

    assert desk_prompt.WORKBENCH_INPUT_MODE == "时间轴分镜"
    state = _desk_state(shots=1)
    state["shots"][0]["input_style"] = "passthrough"
    parsed = st.parse_control_desk_state(state)
    entry = st.resolve_control_desk_plan(parsed)["shots"][0]
    inputs = desk_prompt.build_director_inputs(entry, entry["config"], {})
    assert inputs["input_mode"] == "时间轴分镜", inputs["input_mode"]


def test_one_row_equals_a_simple_description():
    """一行＝简单描述：形态由行数涌现（锁死本轮结论）。"""

    rows = json.dumps([{"start": 0.0, "end": 5.0, "text": "A woman opens the door."}])
    timeline = core.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="时间轴分镜",
        duration_seconds=5.0,
        content="A woman opens the door.",
        prompt_rows=rows,
    ).prompt
    simple = core.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="A woman opens the door.",
    ).prompt
    assert timeline == simple, "单行与简单描述必须逐字节相同"


def test_old_input_style_values_still_open():
    """老项目的三种创作方式都能打开，内容不丢。"""

    for value in ("natural", "timeline", "passthrough"):
        state = _desk_state(shots=1)
        state["shots"][0]["input_style"] = value
        parsed = st.parse_control_desk_state(state)
        assert parsed["shots"][0]["input_style"] == value
        assert parsed["shots"][0]["prompt_rows"], "老项目的提示词原文不能丢"


def test_a_disabled_dialogue_changes_nothing():
    """台词为空时，提示词与改造前一致（回归）。"""

    plain = _base_prompt()
    empty = _base_prompt(
        dialogue=_dialogue([_speaker(name="女主角", lines=[_line("不该出现")])]),
    )
    assert "不该出现" not in empty, empty
    assert empty == plain


def test_the_dialogue_context_marks_the_first_appearance():
    """跨镜上下文：本镜之前发过声的人不再给足识别信息。"""

    state = _desk_state(shots=2)
    for shot in state["shots"]:
        shot["dialogue"] = _dialogue(
            [_speaker(subject="女主角", lines=[_line("一句", start=0.0, end=1.0)])]
        )
    parsed = st.parse_control_desk_state(state)
    plan = st.resolve_control_desk_plan(parsed)
    first = dialogue_context(plan, 1)
    second = dialogue_context(plan, 2)
    assert first["spoken_before"] == []
    assert second["spoken_before"] == ["subject:女主角"]
    enriched = enrich_dialogue(parsed["shots"][1]["dialogue"], second)
    assert enriched["speakers"][0]["speaker_id"] == "S1"
    assert enriched["speakers"][0]["first"] is False


def test_the_block_panel_has_no_speaker_id_control():
    """台词块参数里没有编号控件：编号是系统算出来的。

    第 48 节：台词不再走独立抽屉，改成写在提示词正文里的**内联块**。
    编号仍然由系统按真实发声顺序分配 —— 界面里**没有**编号输入口，
    也不许前端自己存编号。
    """

    assert "＋台词" in MAIN_JS, "提示词区没有插入台词块的按钮"
    assert "＋画面文字" in MAIN_JS, "提示词区没有插入画面文字块的按钮"
    assert "speaker_id" not in MAIN_JS, "界面不该自己存编号"
    assert "台词与画面文字" not in MAIN_JS, "台词抽屉已经取消（参数进内联块）"
