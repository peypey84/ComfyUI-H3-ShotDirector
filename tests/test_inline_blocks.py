# -*- coding: utf-8 -*-
"""内联块（台词块／画面文字块）：提示词正文里的整块参数化写法。

第 48 节确认的口径，这一组把它钉住：

* 块在正文里以定界符包着（用户看不见），编译时**就地替换**成官方句；
* 用户自己写的引导语（「主体1对主体2说：」）原样保留；
* 台词块与画面文字块都就地替换；
* 音色来源复用某路参考音频 → 正文写 <Audio N>，definitions 句同时出现；
* 旧抽屉数据继续按时间追加（老项目零改动）；
* 定界符与占位符绝不漏给模型；
* 前端与后端的扫描规则**逐字一致**（同一份正则）。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from h3_shot_director import control_desk_dialogue as dlg
from h3_shot_director import control_desk_prompt as desk_prompt
from h3_shot_director import control_desk_state as st
from h3_shot_director import h3_five_mode_core as core
from h3_shot_director.h3_reference_pack import build_reference_pack

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")

PEOPLE = "people_animals_objects"
# 旧式可见定界符（老项目）：可见就占宽，框内留黑空白，现在只作兼容用。
OPEN = "«台词:d1»"
CLOSE = "«/台词»"
OPEN_TEXT = "«文字:v1»"
CLOSE_TEXT = "«/文字»"
# 现行零宽定界符：块的前后不留任何空白。
OPEN0 = dlg.block_marker("dialogue", "d1")
CLOSE0 = dlg.block_end_marker("dialogue")
OPEN_TEXT0 = dlg.block_marker("visible_text", "v1")
CLOSE_TEXT0 = dlg.block_end_marker("visible_text")


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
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


def _images():
    return [{"pool_id": "m1", "alias": "@主角", "filename": "a.png"}]


def _audios():
    return [
        {
            "pool_id": "a1",
            "alias": "@参考声音1",
            "filename": "voice.wav",
            "role": "旁白声线",
        }
    ]


def _block(block_id="d1", kind="dialogue", **kwargs):
    """一份内联块的参数（界面浮层里的那些字段）。"""

    data = {
        "id": block_id,
        "kind": kind,
        "speaker": "女主角",
        "speaker_name": "",
        "kind_line": "dialogue",
        "language": "Auto",
        "voice": "自动匹配角色",
        "emotion": "自然",
        "accent": "普通话",
        "timbre_audio": "",
        "lip_sync": "自然同步（推荐）",
        "continuity": "",
        "start": 0.0,
        "end": 2.5,
        "context": "",
    }
    data.update(kwargs)
    return data


def _desk_state(shots=1, mode="T2VA"):
    """一份能跑通工作台链路的状态。"""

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
            {"start": 0.0, "end": 5.0, "text": "A woman opens the door."}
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


def _preview(state, shot_index=1):
    parsed = st.parse_control_desk_state(state)
    return desk_prompt.preview_shot_prompt(parsed, shot_index)


def _with_speaker_ids(dialogue):
    """给台词块补上系统分配的编号（与工作台 enrich_dialogue 同一套规则）。"""

    speakers = list(dialogue.get("speakers") or [])
    registry = {}
    for index, speaker in enumerate(speakers, start=1):
        # 同一个身份只占一个编号（与 resolve_speaker_registry 同一套规则）。
        key = dlg.speaker_identity_key(speaker)
        registry.setdefault(key, "S%d" % (len(registry) + 1))
    return dlg.enrich_dialogue(dialogue, {"speaker_ids": registry, "spoken_before": []})


def _kernel_prompt(dialogue=None, visible_text=None, rows=None, subjects=None, **kwargs):
    """多参模式的提示词（走真实内核）。"""

    people = subjects if subjects is not None else _subjects()
    pack = build_reference_pack(
        images=_images(), audios=_audios(), subjects=people
    )
    base = {
        "mode": "Ref2VA",
        "input_mode": "时间轴分镜",
        "duration_seconds": 5.0,
        "content": "A woman opens the door.",
        "reference_pack": pack,
        "subjects": json.dumps(people, ensure_ascii=False),
    }
    if dialogue is not None:
        base["dialogue"] = json.dumps(_with_speaker_ids(dialogue), ensure_ascii=False)
    if visible_text is not None:
        base["visible_text"] = json.dumps(visible_text, ensure_ascii=False)
    if rows is not None:
        base["prompt_rows"] = json.dumps(rows, ensure_ascii=False)
    base.update(kwargs)
    return core.build_balanced_chinese_prompt(**base).prompt


# --------------------------------------------------------------------------- #
# 1. 扫描规则：定界符成对、同种
# --------------------------------------------------------------------------- #
def test_scan_inline_blocks_reads_paired_block():
    text = "主角说：" + OPEN + "你终于来了。" + CLOSE
    blocks = dlg.scan_inline_blocks(text)
    assert len(blocks) == 1, blocks
    assert blocks[0]["kind"] == "dialogue"
    assert blocks[0]["id"] == "d1"
    assert blocks[0]["content"] == "你终于来了。"
    assert text[blocks[0]["start"] : blocks[0]["end"]] == OPEN + "你终于来了。" + CLOSE


def test_scan_inline_blocks_reads_visible_text_block():
    blocks = dlg.scan_inline_blocks("信纸上写着：" + OPEN_TEXT + "营业中" + CLOSE_TEXT)
    assert len(blocks) == 1, blocks
    assert blocks[0]["kind"] == "visible_text"
    assert blocks[0]["content"] == "营业中"


def test_unpaired_or_mismatched_delimiters_stay_plain_text():
    """定界符不成对（或闭定界符不同种）→ 这段退回纯文本，不报错。"""

    assert dlg.scan_inline_blocks("只有开：" + OPEN + "你终于来了。") == []
    assert dlg.scan_inline_blocks("只有闭：你终于来了。" + CLOSE) == []
    # 闭定界符必须同种：台词开 + 文字闭 → 不成对。
    assert dlg.scan_inline_blocks(OPEN + "文字" + CLOSE_TEXT) == []
    assert dlg.scan_inline_blocks(OPEN_TEXT + "台词" + CLOSE) == []


def test_scan_inline_blocks_reads_two_blocks_in_one_row():
    text = OPEN + "甲" + CLOSE + "中间" + OPEN_TEXT + "乙" + CLOSE_TEXT
    blocks = dlg.scan_inline_blocks(text)
    assert len(blocks) == 2, blocks
    assert blocks[0]["kind"] == "dialogue"
    assert blocks[1]["kind"] == "visible_text"


# --------------------------------------------------------------------------- #
# 2. 编译：块区域换成占位符，条目另存
# --------------------------------------------------------------------------- #
def test_compile_inline_blocks_swaps_region_for_placeholder():
    rows = [{"start": 0.0, "end": 5.0, "text": "主角说：" + OPEN + "你终于来了。" + CLOSE}]
    out_rows, dialogue, visible, warnings = dlg.compile_inline_blocks(rows, [_block()])
    assert len(out_rows) == 1
    assert "«" not in out_rows[0]["text"]
    assert dlg.PLACEHOLDER_START in out_rows[0]["text"]
    assert out_rows[0]["text"].startswith("主角说：")
    assert dialogue["enabled"] is True
    speaker = dialogue["speakers"][0]
    assert speaker["subject"] == "女主角"
    assert speaker["lines"][0]["text"] == "你终于来了。"
    assert speaker["lines"][0]["marker"] in out_rows[0]["text"]
    assert visible == []
    assert warnings == []


def test_compile_inline_blocks_keeps_unpaired_text_untouched():
    rows = [{"start": 0.0, "end": 5.0, "text": "半截：" + OPEN + "你终于来了。"}]
    out_rows, dialogue, visible, _warnings = dlg.compile_inline_blocks(rows, [_block()])
    assert out_rows[0]["text"] == "半截：" + OPEN + "你终于来了。"
    assert dialogue["speakers"] == []


def test_merge_dialogue_blocks_keeps_legacy_first():
    legacy = {
        "enabled": True,
        "language": "Auto",
        "speakers": [{"name": "旧说话人", "lines": []}],
    }
    merged = dlg.merge_dialogue_blocks(legacy, dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": OPEN + "甲" + CLOSE}], [_block()]
    )[1])
    names = [item["name"] for item in merged["speakers"]]
    assert names[0] == "旧说话人"
    assert len(names) == 2


# --------------------------------------------------------------------------- #
# 3. 就地替换：官方句落在原位，引导语保留
# --------------------------------------------------------------------------- #
def test_inline_block_is_replaced_in_place_and_lead_in_stays():
    state = _desk_state(shots=1)
    shot = state["shots"][0]
    shot["prompt_rows"] = [
        {
            "start": 0.0,
            "end": 5.0,
            "text": "主角把信纸递给对方，说：" + OPEN + "你终于来了。" + CLOSE,
        }
    ]
    shot["inline_blocks"] = [_block()]
    prompt = _preview(state)["prompt"]
    assert "说：" in prompt, prompt
    assert "你终于来了" in prompt, prompt
    assert "<d>" in prompt, prompt
    # 官方句在引导语之后（就地替换，不是追加到段尾）。
    assert prompt.index("说：") < prompt.index("<d>"), prompt


def test_visible_text_block_is_replaced_in_place():
    state = _desk_state(shots=1)
    shot = state["shots"][0]
    shot["prompt_rows"] = [
        {
            "start": 0.0,
            "end": 5.0,
            "text": "主角从信封里拿出信纸，信纸上写着：" + OPEN_TEXT + "营业中" + CLOSE_TEXT,
        }
    ]
    shot["inline_blocks"] = [_block("v1", kind="visible_text", context="on the shop sign")]
    prompt = _preview(state)["prompt"]
    assert "信纸上写着：" in prompt, prompt
    assert '"营业中"' in prompt, prompt
    assert "on the shop sign" in prompt, prompt


def test_no_delimiter_or_placeholder_leaks_into_prompt():
    state = _desk_state(shots=1)
    shot = state["shots"][0]
    shot["prompt_rows"] = [
        {
            "start": 0.0,
            "end": 5.0,
            "text": "说：" + OPEN + "你终于来了。" + CLOSE,
        }
    ]
    shot["inline_blocks"] = [_block()]
    prompt = _preview(state)["prompt"]
    assert "«" not in prompt and "»" not in prompt, prompt
    assert dlg.PLACEHOLDER_START not in prompt, prompt
    assert dlg.PLACEHOLDER_END not in prompt, prompt


def test_empty_inline_block_is_skipped_not_crashed():
    state = _desk_state(shots=1)
    shot = state["shots"][0]
    shot["prompt_rows"] = [
        {"start": 0.0, "end": 5.0, "text": "说：" + OPEN + CLOSE}
    ]
    shot["inline_blocks"] = [_block()]
    prompt = _preview(state)["prompt"]
    assert "«" not in prompt, prompt


# --------------------------------------------------------------------------- #
# 4. 音色来源：复用某路参考音频
# --------------------------------------------------------------------------- #
def test_timbre_source_becomes_audio_token_in_body():
    """音色来源＝某路参考音频 → 正文写 <Audio N>，并说明用的是那路音色。"""

    rows, dialogue, _visible, _warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": "说：" + OPEN + "你终于来了。" + CLOSE}],
        [_block(timbre_audio="@参考声音1", voice="青年女声")],
    )
    prompt = _kernel_prompt(dialogue=dialogue, rows=rows)
    assert "<Audio 1>" in prompt, prompt
    assert "referenced from <Audio 1>" in prompt, prompt
    # 官方 definitions 句：这一路是这位说话人的音色参考。
    assert "used as the reference timbre and speaking style of <Subject 1>" in prompt, prompt


def test_timbre_source_without_manual_voice_uses_reference_timbre():
    rows, dialogue, _visible, _warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": "说：" + OPEN + "你终于来了。" + CLOSE}],
        [_block(timbre_audio="@参考声音1", voice="自动匹配角色", emotion="自然")],
    )
    prompt = _kernel_prompt(dialogue=dialogue, rows=rows)
    assert "in the reference timbre of <Audio 1>" in prompt, prompt


def test_timbre_source_with_manual_voice_uses_official_wording():
    rows, dialogue, _visible, _warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": "说：" + OPEN + "你终于来了。" + CLOSE}],
        [_block(timbre_audio="@参考声音1", voice="青年女声", emotion="冷静")],
    )
    prompt = _kernel_prompt(dialogue=dialogue, rows=rows)
    assert "using the calm clear youthful female voice timbre referenced from <Audio 1>" in prompt, prompt


# --------------------------------------------------------------------------- #
# 5. 旧抽屉数据不受影响（老项目零改动）
# --------------------------------------------------------------------------- #
def test_legacy_dialogue_still_appends_by_time():
    """旧抽屉的台词没有占位符 → 仍按时间追加到段尾。"""

    rows, dialogue, _visible, _warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": "A woman opens the door."}], []
    )
    legacy = {
        "enabled": True,
        "language": "Auto",
        "lip_sync": "",
        "continuity": "",
        "speakers": [
            {
                "name": "女主角",
                "subject": "女主角",
                "voice": "自动匹配角色",
                "emotion": "自然",
                "accent": "普通话",
                "lines": [
                    {
                        "start": 0.0,
                        "end": 2.5,
                        "text": "老项目的台词",
                        "kind": "dialogue",
                    }
                ],
            }
        ],
    }
    merged = dlg.merge_dialogue_blocks(legacy, dialogue)
    prompt = _kernel_prompt(dialogue=merged, rows=rows)
    assert "老项目的台词" in prompt, prompt
    assert "<d>" in prompt, prompt


def test_legacy_and_inline_blocks_coexist():
    """旧抽屉数据 + 新内联块：两者都在，各自的位置正确。"""

    rows, inline_dialogue, _visible, _warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": "说：" + OPEN + "新块的台词" + CLOSE}],
        [_block()],
    )
    legacy = {
        "enabled": True,
        "language": "Auto",
        "speakers": [
            {
                "name": "女主角",
                "subject": "女主角",
                "voice": "自动匹配角色",
                "emotion": "自然",
                "accent": "普通话",
                "lines": [
                    {"start": 0.0, "end": 2.5, "text": "老抽屉的台词", "kind": "dialogue"}
                ],
            }
        ],
    }
    merged = dlg.merge_dialogue_blocks(legacy, inline_dialogue)
    prompt = _kernel_prompt(dialogue=merged, rows=rows)
    assert "新块的台词" in prompt, prompt
    assert "老抽屉的台词" in prompt, prompt


# --------------------------------------------------------------------------- #
# 6. 快捷句不能吞掉内联块
# --------------------------------------------------------------------------- #
def test_dialogue_shortcut_does_not_swallow_inline_block():
    """「@人物说：」后面跟着块 → 快捷句不再包一层（否则官方句式重复）。"""

    rows, dialogue, _visible, _warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": "@主角说：" + OPEN + "你终于来了。" + CLOSE}],
        [_block()],
    )
    prompt = _kernel_prompt(dialogue=dialogue, rows=rows)
    assert prompt.count("<d>") == 1, prompt
    assert prompt.count("says") <= 2, prompt


def test_legacy_shortcut_still_expands():
    """没有块的老快捷句照旧展开（不能被新口径误伤）。"""

    prompt = _kernel_prompt(
        dialogue={"enabled": True, "language": "Auto", "speakers": []},
        rows=[{"start": 0.0, "end": 5.0, "text": "@主角说：你好"}],
    )
    assert "says" in prompt, prompt
    assert "<d>" in prompt, prompt


# --------------------------------------------------------------------------- #
# 7. 状态层：参数表清洗
# --------------------------------------------------------------------------- #
def test_inline_blocks_params_are_cleaned_not_crashed():
    state = _desk_state(shots=1)
    state["shots"][0]["inline_blocks"] = [
        {
            "id": "d1",
            "kind": "不存在的类型",
            "kind_line": "不存在的类型",
            "language": "Klingon",
            "lip_sync": "乱填",
            "continuity": "乱填",
            "start": "不是数字",
            "end": "也不是数字",
        }
    ]
    parsed = st.parse_control_desk_state(state)
    blocks = parsed["shots"][0]["inline_blocks"]
    assert len(blocks) == 1, blocks
    assert blocks[0]["kind"] == "dialogue"
    assert blocks[0]["kind_line"] == "dialogue"
    assert blocks[0]["language"] == "Auto"
    assert blocks[0]["start"] == 0.0


def test_duplicate_block_ids_are_dropped():
    state = _desk_state(shots=1)
    state["shots"][0]["inline_blocks"] = [_block(), _block()]
    parsed = st.parse_control_desk_state(state)
    assert len(parsed["shots"][0]["inline_blocks"]) == 1


# --------------------------------------------------------------------------- #
# 8. 前端与后端规则一致（同一份正则）
# --------------------------------------------------------------------------- #
def test_frontend_uses_the_same_block_patterns_as_backend():
    """前端扫描规则必须与后端逐字一致，否则界面上是块、内核却当纯文本。"""

    assert "INLINE_BLOCK_LABELS" in COMMON_JS
    # 旧格式（兼容用）：前端的兼容正则与后端同一份写法。
    assert dlg._RE_BLOCK_OPEN.pattern in COMMON_JS, dlg._RE_BLOCK_OPEN.pattern


# --------------------------------------------------------------------------- #
# 9. 零宽定界符：块的前后不留黑空白（用户实测截图那两处）
# --------------------------------------------------------------------------- #
def test_block_markers_are_zero_width():
    """定界符不能带任何可见字符 —— 可见就占宽，框内就会留下一段空白。"""

    invisible = set("\u200b\u2060\u200c\ufeff")
    for marker in (OPEN0, CLOSE0, OPEN_TEXT0, CLOSE_TEXT0):
        assert len(marker) == dlg.BLOCK_MARKER_LEN, repr(marker)
        assert set(marker) <= invisible, repr(marker)


def test_new_format_block_scans_and_compiles():
    rows = [{"start": 0.0, "end": 5.0, "text": "主角说：" + OPEN0 + "你终于来了。" + CLOSE0}]
    out_rows, dialogue, _visible, warnings = dlg.compile_inline_blocks(rows, [_block()])
    assert dialogue["speakers"][0]["lines"][0]["text"] == "你终于来了。"
    assert "«" not in out_rows[0]["text"]
    assert warnings == []


def test_old_format_still_works():
    """老项目的可见定界符照旧认（零改动）。"""

    blocks = dlg.scan_inline_blocks("说：" + OPEN + "你好" + CLOSE)
    assert len(blocks) == 1
    assert blocks[0]["id"] == "d1"
    assert blocks[0]["content"] == "你好"


def test_migration_converts_old_markers_to_zero_width():
    """旧定界符迁到零宽写法：内容与 id 不变。"""

    old = "说：" + OPEN + "你好" + CLOSE
    new = dlg.migrate_inline_markers(old)
    assert "«" not in new
    blocks = dlg.scan_inline_blocks(new)
    assert len(blocks) == 1
    assert blocks[0]["id"] == "d1"
    assert blocks[0]["content"] == "你好"
    # 迁移是幂等的：新写法再迁一次不动。
    assert dlg.migrate_inline_markers(new) == new


def test_migration_fills_placeholder_into_empty_block():
    """空块迁到零宽写法时要补上可见占位符（空块也要看得见）。"""

    new = dlg.migrate_inline_markers("说：" + OPEN + CLOSE)
    assert dlg.BLOCK_PLACEHOLDER in new
    blocks = dlg.scan_inline_blocks(new)
    assert len(blocks) == 1
    assert blocks[0]["content"] == dlg.BLOCK_PLACEHOLDER


def test_placeholder_is_stripped_and_empty_block_skipped():
    """空块里的可见占位符不产台词，也不漏进正文。"""

    rows = [{"start": 0.0, "end": 5.0, "text": "说：" + OPEN0 + dlg.BLOCK_PLACEHOLDER + CLOSE0}]
    out_rows, dialogue, _visible, _warnings = dlg.compile_inline_blocks(rows, [_block()])
    assert dialogue["speakers"] == []
    assert dlg.BLOCK_PLACEHOLDER not in out_rows[0]["text"]


def test_frontend_and_backend_share_the_same_zero_width_alphabet():
    """前端的定界符编码必须与后端逐字一致。"""

    import re

    found = re.search(r"INLINE_BLOCK_ALPHABET\s*=\s*\[(.*?)\]", COMMON_JS, re.S)
    assert found, "前端找不到 INLINE_BLOCK_ALPHABET"
    symbols = re.findall(r'"(.*?)"', found.group(1))
    decoded = [bytes(item, "utf-8").decode("unicode_escape") for item in symbols]
    assert tuple(decoded) == dlg.BLOCK_ALPHABET, decoded
    assert "\\u2060" in COMMON_JS, "前端的魔数与后端不一致"
    assert str(dlg.BLOCK_PLACEHOLDER) in COMMON_JS, "前端的占位符与后端不一致"
