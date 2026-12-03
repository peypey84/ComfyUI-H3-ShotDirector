# -*- coding: utf-8 -*-
"""失效的块定界符残渣：不能进最终提示词。

定界符是零宽的，用户看不见。从别处粘贴、手改文本、拆开一个块，
都会在正文里留下残渣（不成对的开定界符、落在块内容里的嵌套定界符）。
这些字符一路走进最终提示词，甚至钻进 <d> 里 —— 官方要求
<d> 内只有语言标签 + 用户原文。

这一组钉住两件事：

* 合法输入**逐字节不变**（清理残渣不能动正文结构）；
* 脏输入清理后，最终提示词里一个零宽字符都不剩，台词原文一字不改。
"""

from __future__ import annotations

import re
from pathlib import Path

from h3_shot_director import control_desk_dialogue as dlg
from h3_shot_director import control_desk_prompt as desk_prompt
from h3_shot_director import control_desk_state as st

ZERO_WIDTH = re.compile(r"[\u200b\u200c\u2060\ufeff]")
MAGIC = "\u2060"


def _block(kind: str, block_id: str, text: str) -> str:
    """一个合法块：开定界符 + 内容 + 闭定界符。"""

    return dlg.block_marker(kind, block_id) + text + dlg.block_end_marker()


def _legal_text() -> str:
    return (
        "问男主角："
        + _block("dialogue", "d1", "今年跟我回家过年吗?")
        + "男主角笑着说："
        + _block("dialogue", "d2", "今年过节咱爸妈收脑白金吗?")
    )


def _state(text: str):
    state = st.default_control_desk_state()
    state["globals"]["continuity_mode"] = "独立分镜"
    shot = state["shots"][0]
    shot["id"] = "shot-1"
    shot["title"] = "镜头1"
    shot["mode"] = "T2VA"
    shot["continuity"]["mode"] = "独立分镜"
    shot["production"]["duration_seconds"] = 5.0
    shot["subjects"] = [
        {
            "id": "s1",
            "name": "男主角",
            "category": "people_animals_objects",
            "description": "左边",
            "pool_ids": [],
        }
    ]
    shot["prompt_rows"] = [{"start": 0.0, "end": 5.0, "text": text}]
    shot["prompt_text"] = text
    shot["inline_blocks"] = [
        {
            "id": "d1", "kind": "dialogue", "speaker": "男主角", "speaker_name": "",
            "kind_line": "dialogue", "language": "Auto", "voice": "青年男声",
            "emotion": "自然", "timbre_audio": "",
            "lip_sync": "自然同步（推荐）", "continuity": "",
            "start": 0.0, "end": 5.0, "context": "",
        },
        {
            "id": "d2", "kind": "dialogue", "speaker": "男主角", "speaker_name": "",
            "kind_line": "dialogue", "language": "Auto", "voice": "青年男声",
            "emotion": "自然", "timbre_audio": "",
            "lip_sync": "自然同步（推荐）", "continuity": "",
            "start": 0.0, "end": 5.0, "context": "",
        },
    ]
    return state


def test_legal_text_is_byte_identical_after_strip():
    """合法输入逐字节不变：清理残渣不能动正文结构。"""

    text = _legal_text()
    cleaned, removed = dlg.strip_stray_block_markers(text)
    assert cleaned == text, "合法正文被改了"
    assert removed == 0, removed


def test_stray_markers_are_stripped_from_body_and_content():
    """正文里与块内容里的残渣都要剥掉，台词原文一字不改。"""

    dirty = (
        MAGIC
        + "\u200b"
        + _legal_text().replace(
            dlg.block_marker("dialogue", "d2"),
            dlg.block_marker("dialogue", "d2") + dlg.block_marker("dialogue", "d9"),
        )
    )
    cleaned, removed = dlg.strip_stray_block_markers(dirty)
    assert removed > 0, "残渣没有被发现"
    assert cleaned.count(dlg.block_marker("dialogue", "d1")) == 1
    assert cleaned.count(dlg.block_marker("dialogue", "d2")) == 1
    assert cleaned.count(dlg.block_marker("dialogue", "d9")) == 0
    assert "今年跟我回家过年吗?" in cleaned
    assert "今年过节咱爸妈收脑白金吗?" in cleaned
    again, removed_again = dlg.strip_stray_block_markers(cleaned)
    assert again == cleaned and removed_again == 0


def test_final_prompt_has_no_zero_width_characters():
    """端到端：脏正文进最终提示词，零宽字符一个都不剩，台词照常编译。"""

    dirty = (
        MAGIC
        + "\u200b"
        + _legal_text().replace(
            dlg.block_marker("dialogue", "d2"),
            dlg.block_marker("dialogue", "d2") + dlg.block_marker("dialogue", "d9"),
        )
    )
    parsed = st.parse_control_desk_state(_state(dirty))
    prompt = desk_prompt.preview_shot_prompt(parsed, 1)["prompt"]
    assert not ZERO_WIDTH.search(prompt), "最终提示词里还有零宽字符"
    assert "今年跟我回家过年吗?" in prompt, prompt
    assert "今年过节咱爸妈收脑白金吗?" in prompt, prompt


def test_compile_warns_when_residue_is_stripped():
    """清理过残渣要给出告警：用户得知道正文被改过。"""

    dirty = MAGIC + "\u200b" + "正文"
    _rows, _dialogue, _visible, warnings = dlg.compile_inline_blocks(
        [{"start": 0.0, "end": 5.0, "text": dirty}], []
    )
    assert warnings, "清理了残渣却没有告警"


def test_frontend_mirror_exists():
    """前端镜像（strayMarkerCount / stripStrayInlineBlockMarkers）必须存在。"""

    common = (
        Path(__file__).resolve().parent.parent
        / "custom_nodes"
        / "h3_shot_director"
        / "web"
        / "h3sd_common.js"
    ).read_text(encoding="utf-8")
    assert "export function strayMarkerCount(" in common
    assert "export function stripStrayInlineBlockMarkers(" in common
