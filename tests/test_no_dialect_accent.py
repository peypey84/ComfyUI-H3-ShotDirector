# -*- coding: utf-8 -*-
"""官方没有「方言」这个设定：假开关必须拆干净。

2026-11-29 的决定（依据官方核实，不是猜的）：

* 官方提示词指南（``docs/official/``）与 MiniMax H3 官方模型卡里
  ``dialect`` 均 **0 命中**；base §5.4 只把 ``accent`` 列为说话人识别信息之一，
  没给任何方言词表；官方模型卡只写「稳定支持 11 种语言的对白」。
* H3 是照台词原文念的 —— 挂一个「四川话／东北话」下拉，只会让人以为设了就会
  说出方言，实际不会。方言要靠台词原文自己写成方言。

这一组把「假开关已经拆干净」钉住：词表、正文、界面、老数据兼容。
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from h3_shot_director import control_desk_dialogue as dlg
from h3_shot_director import control_desk_director_pack as pack
from h3_shot_director import control_desk_state as st
from h3_shot_director import core as node_core
from h3_shot_director import h3_five_mode_core as five
from h3_shot_director import h3_official_vocab as vocab
from h3_shot_director.h3_reference_pack import build_reference_pack

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")
DESK_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")

DIALECTS = ("粤语", "四川话", "东北话")


def _walk_accents(value):
    """找出结构里所有还叫 accent 的键。"""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) == "accent":
                found.append(item)
            found.extend(_walk_accents(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            found.extend(_walk_accents(item))
    return found


def _prompt(dialogue):
    """走真实内核编译一条台词的提示词。"""
    people = [
        {
            "id": "s1",
            "name": "女主角",
            "category": "people_animals_objects",
            "description": "long dark hair",
            "picture_tokens": ["<Picture 1>"],
        }
    ]
    reference = build_reference_pack(
        images=[{"pool_id": "m1", "alias": "@主角", "filename": "a.png"}],
        subjects=people,
    )
    registry = {}
    for index, speaker in enumerate(dialogue.get("speakers") or [], start=1):
        key = dlg.speaker_identity_key(speaker)
        registry.setdefault(key, "S%d" % (len(registry) + 1))
    enriched = dlg.enrich_dialogue(dialogue, {"speaker_ids": registry, "spoken_before": []})
    return five.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode="时间轴分镜",
        duration_seconds=5.0,
        content="A woman opens the door.",
        reference_pack=reference,
        subjects=json.dumps(people, ensure_ascii=False),
        dialogue=json.dumps(enriched, ensure_ascii=False),
        prompt_rows=json.dumps(
            [{"start": 0.0, "end": 5.0, "text": "女主角笑着问："}], ensure_ascii=False
        ),
    ).prompt


def _state_with_accent():
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "短片"},
        "globals": {"prompt_text": "", "duration_seconds": 5, "seed": -1},
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "T2VA",
                "prompt_text": "空镜",
                "continuity": {"mode": "独立分镜"},
                "dialogue": {
                    "enabled": True,
                    "language": "Auto",
                    "speakers": [
                        {
                            "name": "女主角",
                            "subject": "",
                            "voice": "青年女声",
                            "emotion": "喜悦",
                            "accent": "东北话",
                            "lines": [
                                {"start": 0.0, "end": 2.5, "text": "你终于来了。", "kind": "dialogue"}
                            ],
                        }
                    ],
                },
            }
        ],
    }


def test_vocab_has_no_accent_table():
    """词表里不再有口音对照表，但音色与情绪两张表必须还在。"""
    assert not hasattr(vocab, "DIALOGUE_ACCENT_PHRASES"), "口音对照表还在"
    assert "DIALOGUE_ACCENT_PHRASES" not in vocab.__all__, "__all__ 还登记着口音表"
    assert vocab.DIALOGUE_VOICE_PHRASES["青年女声"] == "clear youthful female voice"
    assert vocab.DIALOGUE_EMOTION_PHRASES["喜悦"] == "cheerful"


def test_delivery_phrase_has_no_accent():
    """语气短语里没有口音尾巴。"""
    core_phrase, full = five._delivery_phrase("青年女声", "喜悦")
    assert "accent" not in full.lower(), full
    assert "accent" not in core_phrase.lower(), core_phrase
    assert full == "in a cheerful clear youthful female voice", full


def test_language_options_have_no_dialect():
    """老节点的语言下拉没有方言档位。"""
    for value in DIALECTS:
        assert value not in node_core.LANGUAGE_OPTIONS, value
        assert value not in node_core._LANGUAGE_TAGS, value
    assert node_core.LANGUAGE_OPTIONS[0] == "普通话"


def test_old_node_rejects_dialect_language():
    """老节点收到方言档位要明确报错，不能悄悄当成普通话。"""
    try:
        node_core.build_h3_dialogue_audio_prompt(
            duration_seconds=5,
            enabled=True,
            speaker_count=1,
            speakers=(("旁白", "自动匹配角色", "自然", "今天天气不错。"),),
            alias_to_token={},
            language_accent="四川话",
        )
    except ValueError as error:
        assert "四川话" in str(error), str(error)
    else:
        raise AssertionError("方言档位没有被拒绝")


def test_auto_language_tag_is_not_written_as_auto():
    """「跟随台词自动判断」要真的判断，不能把 [Auto] 写进正文。"""
    result = node_core.build_h3_dialogue_audio_prompt(
        duration_seconds=5,
        enabled=True,
        speaker_count=1,
        speakers=(("旁白", "自动匹配角色", "自然", "今天天气不错。"),),
        alias_to_token={},
        language_accent="跟随台词自动判断",
    )
    assert "[Auto]" not in result.prompt, result.prompt
    assert "[Chinese]" in result.prompt, result.prompt


def test_compiled_prompt_has_no_accent_phrase():
    """台词块编译出来的正文里没有 with a … accent，台词原文一字不改。"""
    dialogue = {
        "enabled": True,
        "language": "Auto",
        "speakers": [
            {
                "name": "女主角",
                "subject": "女主角",
                "voice": "青年女声",
                "emotion": "喜悦",
                # 老项目里可能还留着 accent（这里故意塞一个方言值）
                "accent": "四川话",
                "lines": [
                    {
                        "start": 0.0,
                        "end": 2.5,
                        "text": "今年跟我回家过年吗?",
                        "kind": "dialogue",
                    }
                ],
            }
        ],
    }
    prompt = _prompt(dialogue)
    assert "accent" not in prompt.lower(), prompt
    assert "今年跟我回家过年吗?" in prompt, prompt


def test_state_drops_accent():
    """老状态里的 accent 归一化后不再出现。"""
    parsed = st.parse_control_desk_state(_state_with_accent())
    assert not _walk_accents(parsed), "状态里还留着 accent"


def test_pack_module_has_no_accent_field():
    """导演包代码里不再有 accent 字段（导出不写、导入不读）。"""
    source = (EXT_DIR / "control_desk_director_pack.py").read_text(encoding="utf-8")
    assert "accent" not in source, "导演包里还有 accent 字段"


def _inject_accent(value):
    """给包里所有「说话人」条目塞回老字段 accent（模拟老包）。"""
    if isinstance(value, dict):
        if "voice" in value and "lines" in value:
            value["accent"] = "四川话"
        for item in value.values():
            _inject_accent(item)
    elif isinstance(value, list):
        for item in value:
            _inject_accent(item)


def _pack_json(payload):
    """把导出的 zip 拆成 {文件名: json}。"""
    files = {}
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for name in archive.namelist():
            if name.endswith(".json"):
                files[name] = json.loads(archive.read(name).decode("utf-8"))
    return files


def test_old_pack_with_accent_still_imports():
    """老包带 accent 照样能导入（导入时忽略）；新包不再写 accent。"""
    state = st.parse_control_desk_state(_state_with_accent())
    payload, report = pack.export_pack(state, "短片")
    assert report.get("ok"), report
    files = _pack_json(payload)
    assert files, "包里没有 json"
    for name, data in files.items():
        assert not _walk_accents(data), f"新包 {name} 里还在写 accent"
    # 造一个老包：把 accent 塞回所有说话人条目，再重新打包。
    for data in files.values():
        _inject_accent(data)
    assert any(_walk_accents(data) for data in files.values()), "老包形态没造出来"
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as source:
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in source.infolist():
                content = source.read(item.filename)
                if item.filename.endswith(".json"):
                    content = json.dumps(
                        files[item.filename], ensure_ascii=False, indent=2
                    ).encode("utf-8")
                archive.writestr(item, content)
    merged, import_report = pack.import_pack(
        buffer.getvalue(), state=None, overwrite_globals=True
    )
    assert import_report.get("ok"), import_report
    assert not _walk_accents(merged), "导入后还留着 accent"


def test_frontend_has_no_accent_control():
    """前端没有口音下拉、没有口音档位表。"""
    assert "accentOptions" not in COMMON_JS, "前端还导出着 accentOptions"
    assert "language_accents" not in COMMON_JS, "前端还留着 language_accents 档位表"
    assert '"口音"' not in DESK_JS, "台词块还有「口音」字段"
    assert "accent:" not in DESK_JS, "台词块默认值里还有 accent"


def test_no_accent_phrase_in_any_source():
    """任何源码里都不该再有 with a … accent 这类正文短语。"""
    for path in EXT_DIR.rglob("*.py"):
        if "vendor" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for phrase in (
            "with a Sichuan accent",
            "with a Cantonese accent",
            "with a Northeastern Mandarin accent",
            "with a standard Mandarin accent",
            "with an English accent",
            "with a Japanese accent",
            "with a Korean accent",
        ):
            assert phrase not in text, f"{path.name} 里还有 {phrase}"
