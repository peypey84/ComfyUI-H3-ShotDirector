"""Skill 里的导演包校验器必须和后端规则对齐。

校验器（`.minimax/skills/h3sd-director-pack/scripts/validate_pack.py`）是照着
扩展源码的规则写的。这套测试把两条链绑在一起：

* 后端真导出的包 → 校验器必须**零 ERROR**（否则说明校验规则写错了）；
* 人为做坏的包 → 校验器必须**报得出**问题（否则说明校验器漏检）。

校验器只查不改，所以这里也不会动到任何项目文件。
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import tempfile
import zipfile
from pathlib import Path

from h3_shot_director import control_desk_director_pack as pack
from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_state as st

HERE = Path(__file__).resolve().parent
VALIDATOR_PATH = (
    HERE.parent / ".minimax" / "skills" / "h3sd-director-pack" / "scripts" / "validate_pack.py"
)


def _load_validator():
    spec = importlib.util.spec_from_file_location("h3sd_validator", VALIDATOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"找不到校验器：{VALIDATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATOR = _load_validator()


def _make_input_file() -> str:
    relative = "H3ShotDirector/校验/主角.png"
    target = os.path.join(materials.input_root(), *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
    return relative


def _state() -> dict:
    relative = _make_input_file()
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "校验"},
        "globals": {
            "prompt_text": "统一画风",
            "duration_seconds": 5,
            "seed": -1,
        },
        "materials": {
            "pool": [
                {"id": "m1", "kind": "image", "filename": relative, "alias": "主角"},
            ]
        },
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "T2VA",
                "prompt_text": "空镜开场",
                "continuity": {"mode": "独立分镜"},
            },
            {
                "id": "shot-2",
                "title": "镜头2",
                "mode": "Ref2VA",
                "prompt_text": "主角登场",
                "continuity": {"mode": "多参续镜"},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
        ],
    }


def _export_to_temp_zip() -> str:
    state = st.parse_control_desk_state(_state())
    payload, report = pack.export_pack(state, "校验")
    assert report["ok"], report
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    try:
        handle.write(payload)
    finally:
        handle.close()
    return handle.name


def _zip_of(entries: dict[str, bytes]) -> str:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    try:
        handle.write(buffer.getvalue())
    finally:
        handle.close()
    return handle.name


def _group(index: int, **overrides) -> bytes:
    group = {
        "id": f"shot-{index}",
        "title": f"镜头{index}",
        "index": index,
        "mode": "Ref2VA",
        "duration_seconds": 5,
        "prompt": {"detailed_description": "内容"},
        "prompt_raw": "内容",
        "prompt_rows": [],
        "usage": {"character": [], "background": [], "ambient": []},
        "usage_tweaks": {},
        "camera": {"movement_focus": ""},
        "continuity": {
            "mode": "多参续镜",
            "context_frames": None,
            "context_mode": None,
            "context_redraw": None,
            "keep_tail": None,
            "reference_prev": True,
        },
        "audio_mode": "",
        "references": [],
        "negative": "",
        "sound": {"environment": "", "music": ""},
        "director_draft": "内容",
    }
    group.update(overrides)
    return json.dumps(group, ensure_ascii=False).encode("utf-8")


def _manifest(**overrides) -> bytes:
    manifest = {
        "format": "h3sd-director-pack",
        "formatVersion": 1,
        "schema": "h3sd-director-pack/1.0",
        "project": {"name": "校验"},
        "globals": {"seed": -1},
        "materials": [],
    }
    manifest.update(overrides)
    return json.dumps(manifest, ensure_ascii=False).encode("utf-8")


def test_validator_script_exists():
    assert VALIDATOR_PATH.is_file(), f"校验器不存在：{VALIDATOR_PATH}"


def test_exported_pack_has_no_errors():
    path = _export_to_temp_zip()
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    assert report.errors == 0, [item for item in report.items if item["level"] == "ERROR"]


def test_exported_pack_has_no_structural_warnings():
    """自家导出的包不得有**结构性**警告。

    导出端本来就在每镜的目录里各放一份素材副本，校验器不能把它当成错——
    这条断言就是为了守住这个边界（第一版就踩过：跨镜同 id 指向不同文件被误报）。
    只允许出现「某个全局字段不随包落位」这一类已知事实。
    """
    path = _export_to_temp_zip()
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    warns = [item for item in report.items if item["level"] == "WARN"]
    assert {item["code"] for item in warns} <= {"GLOB"}, warns
    assert not [
        item for item in report.items if item["level"] in ("CONT", "MAT", "PROMPT", "FILE")
    ], [item for item in report.items if item["level"] == "INFO"]


def test_shared_material_across_shots_is_not_a_problem():
    """同一份素材跨镜共用：各写各目录的副本，源 id 相同——这是正常做法。"""
    reference = {
        "material": "m1",
        "kind": "image",
        "alias": "主角",
        "role": "主角身份",
    }
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "shared_params/shared_params.json": '{"prompt_text": "统一画风"}'.encode("utf-8"),
            "asset_groups/01/group.json": _group(
                1,
                mode="Ref2VA",
                continuity={"mode": "多参续镜"},
                usage={"character": ["m1"], "background": [], "ambient": []},
                references=[dict(reference, file="asset_groups/01/Picture1.png")],
            ),
            "asset_groups/01/Picture1.png": b"\x89PNG\r\n\x1a\n",
            "asset_groups/02/group.json": _group(
                2,
                mode="Ref2VA",
                continuity={"mode": "多参续镜"},
                usage={"character": ["m1"], "background": [], "ambient": []},
                references=[dict(reference, file="asset_groups/02/Picture1.png")],
            ),
            "asset_groups/02/Picture1.png": b"\x89PNG\r\n\x1a\n",
        }
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    assert report.errors == 0, [item for item in report.items if item["level"] == "ERROR"]
    assert report.warnings == 0, [item for item in report.items if item["level"] == "WARN"]


def test_validator_flags_kind_mismatch_for_same_material():
    """同一个源 id 在两镜里类型不同：自相矛盾，必须报错。"""
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1,
                references=[
                    {
                        "material": "m1",
                        "kind": "image",
                        "file": "asset_groups/01/Picture1.png",
                        "alias": "主角",
                        "role": "主角身份",
                    }
                ],
            ),
            "asset_groups/01/Picture1.png": b"\x89PNG\r\n\x1a\n",
            "asset_groups/02/group.json": _group(
                2,
                references=[
                    {
                        "material": "m1",
                        "kind": "video",
                        "file": "asset_groups/02/Video1.mp4",
                        "alias": "主角",
                        "role": "主角身份",
                    }
                ],
            ),
            "asset_groups/02/Video1.mp4": b"\x00\x00\x00\x18ftypmp42",
        }
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    codes = {item["code"] for item in report.items if item["level"] == "ERROR"}
    assert "MAT" in codes, report.items


def test_validator_flags_mode_and_continuity_mismatch():
    """衔接方式锁死镜头模式：包里写错会被静默改写，必须报出来。"""
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "timeline.json": b"{}",
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1, mode="T2VA", continuity={"mode": "多参续镜"}
            ),
        }
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    codes = {item["code"] for item in report.items if item["level"] == "ERROR"}
    assert "CONT" in codes, report.items


def test_validator_flags_ref2va_without_material():
    """多参镜头没有素材：生成期才会报，必须在包这一层就挡下来。"""
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "timeline.json": b"{}",
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1, mode="Ref2VA", continuity={"mode": "独立分镜"}
            ),
        }
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    codes = {item["code"] for item in report.items if item["level"] == "ERROR"}
    assert "MAT" in codes, report.items


def test_validator_flags_empty_continuity_mode():
    """衔接方式必须每镜写死：留空会落到本机全局值并被静默改写。"""
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1,
                mode="T2VA",
                continuity={"mode": None},
                references=[
                    {
                        "material": "m1",
                        "kind": "image",
                        "file": "asset_groups/01/Picture1.png",
                        "alias": "主角",
                        "role": "主角身份",
                    }
                ],
            ),
            "asset_groups/01/Picture1.png": b"\x89PNG\r\n\x1a\n",
        }
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    messages = [
        item["message"]
        for item in report.items
        if item["level"] == "ERROR" and item["code"] == "CONT"
    ]
    assert any("continuity.mode 为空" in text for text in messages), report.items


def test_validator_flags_missing_media_file():
    """引用的素材文件不在包里：导入报告会报「素材实体缺失」。"""
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1,
                references=[
                    {
                        "material": "m1",
                        "kind": "image",
                        "file": "asset_groups/01/Picture1.png",
                        "alias": "主角",
                        "role": "主角身份",
                    }
                ],
            ),
        }
    )
    try:
        with zipfile.ZipFile(path) as archive:
            report = VALIDATOR.validate_pack(path)
            VALIDATOR.check_files_exist(archive, report)
    finally:
        os.unlink(path)
    codes = {item["code"] for item in report.items if item["level"] == "ERROR"}
    assert "FILE" in codes, report.items


def test_validator_flags_usage_id_without_reference():
    """usage 里的 id 没在 references 里声明：认不回素材。"""
    path = _zip_of(
        {
            "pack.json": _manifest(),
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1,
                usage={"character": ["m9"], "background": [], "ambient": []},
                references=[
                    {
                        "material": "m1",
                        "kind": "image",
                        "file": "asset_groups/01/Picture1.png",
                        "alias": "主角",
                        "role": "主角身份",
                    }
                ],
            ),
            "asset_groups/01/Picture1.png": b"\x89PNG\r\n\x1a\n",
        }
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    messages = [
        item["message"]
        for item in report.items
        if item["level"] == "ERROR" and item["code"] == "MAT"
    ]
    assert any("m9" in text for text in messages), report.items


def test_validator_rejects_unknown_format():
    path = _zip_of({"pack.json": _manifest(format="something-else")})
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    codes = {item["code"] for item in report.items if item["level"] == "ERROR"}
    assert "FMT" in codes, report.items


def test_validator_copies_are_identical():
    """扩展目录里的那份是**随扩展分发**的权威版；两份必须逐字节一致。

    分发时别人只拿到扩展目录，skill 目录不一定跟着走——所以扩展里那份才是
    "别人机器上的那个"。两份一旦漂移，skill 教出来的规则就会和扩展文档对不上。
    """
    extension_copy = (
        HERE.parent / "custom_nodes" / "h3_shot_director" / "tools" / "validate_pack.py"
    )
    assert extension_copy.is_file(), f"扩展里缺少校验器：{extension_copy}"
    assert VALIDATOR_PATH.read_bytes() == extension_copy.read_bytes(), (
        "两份校验器不一致：以扩展目录里的那份为准"
    )


def test_extension_ships_the_pack_manual():
    """说明书必须**随扩展一起走**——不然分发后别人的 AI 读不到规则。"""
    manual = HERE.parent / "custom_nodes" / "h3_shot_director" / "docs" / "导演包制作规范_完整版.md"
    assert manual.is_file(), f"扩展里缺少说明书：{manual}"
    text = manual.read_text(encoding="utf-8")
    for needle in (
        "continuity.mode",
        "Ref2VA",
        "usage_tweaks",
        "shared_params",
        "asset_groups",
        "只写不读",
        "validate_pack.py",
    ):
        assert needle in text, f"说明书里少了：{needle}"


def test_extension_manual_documents_the_current_landing_rules():
    """说明书里不能留旧口径（全局衔接方式现在会落位了）。"""
    manual = HERE.parent / "custom_nodes" / "h3_shot_director" / "docs" / "导演包制作规范_完整版.md"
    text = manual.read_text(encoding="utf-8")
    # 全局衔接方式：勾「覆盖全局」时随包落位（这是修好之后的口径）。
    assert "continuity_mode" in text
    assert "覆盖全局" in text
    # 旧的错误口径不能再出现。
    assert "globals.continuity_mode 在自产包导入端**不会落位**" not in text


def _prompt_pack(rows, duration=8):
    """只有一镜的包，镜头的 prompt_rows 由调用方给（其余字段最小可用）。"""

    return _zip_of(
        {
            "pack.json": _manifest(),
            "timeline.json": b"{}",
            "shared_params/shared_params.json": b'{"prompt_text": ""}',
            "asset_groups/01/group.json": _group(
                1,
                mode="T2VA",
                continuity={"mode": "独立分镜"},
                duration_seconds=duration,
                prompt_rows=rows,
                prompt={"detailed_description": ""},
            ),
        }
    )


def test_validator_flags_discontinuous_prompt_timeline():
    """分行提示词必须首尾相接：中间空一段，导入端会整包失败，校验器必须提前拦住。

    以前只查「是不是数组 / 有没有 text / 秒数是不是数字」，
    所以一条 0–3 / 5–8 的时间轴能全绿通过，直到导入才炸。
    """

    path = _prompt_pack(
        [
            {"start": 0, "end": 3, "text": "第一段"},
            {"start": 5, "end": 8, "text": "第二段"},
        ]
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    errors = [item for item in report.items if item["level"] == "ERROR"]
    assert any(item["code"] == "PROMPT" for item in errors), report.items
    assert any("不连续" in item["message"] for item in errors), errors


def test_validator_flags_prompt_timeline_out_of_range():
    """起点超出本镜时长：会拦下导入。

    注意末行的 `end` 是例外——它固定＝时长，写别的只会被静默改写
    （上面那条 WARN 测试覆盖的就是这种情况）。
    """

    path = _prompt_pack(
        [
            {"start": 0, "end": 5, "text": "第一段"},
            {"start": 9, "end": 9, "text": "第二段"},
        ],
        duration=8,
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    errors = [item for item in report.items if item["level"] == "ERROR"]
    assert any("超出本镜时长" in item["message"] for item in errors), errors


def test_validator_warns_when_prompt_timeline_will_be_rewritten():
    """首行不从 0 / 末行不等于时长：不拦导入，但会被静默改写——必须给 WARN。"""

    path = _prompt_pack(
        [
            {"start": 1, "end": 2.5, "text": "第一段"},
            {"start": 2.5, "end": 5, "text": "第二段"},
            {"start": 5, "end": 7.5, "text": "第三段"},
        ]
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    warns = [item for item in report.items if item["level"] == "WARN"]
    assert any("改成 0" in item["message"] for item in warns), warns
    assert any("改成 8" in item["message"] for item in warns), warns
    assert not [item for item in report.items if item["level"] == "ERROR" and item["code"] == "PROMPT"]


def test_validator_accepts_contiguous_prompt_timeline():
    """首尾相接、正好铺满整镜：不给 PROMPT 的 WARN / ERROR。"""

    path = _prompt_pack(
        [
            {"start": 0, "end": 2.5, "text": "第一段"},
            {"start": 2.5, "end": 5, "text": "第二段"},
            {"start": 5, "end": 8, "text": "第三段"},
        ]
    )
    try:
        report = VALIDATOR.validate_pack(path)
    finally:
        os.unlink(path)
    noisy = [
        item
        for item in report.items
        if item["code"] == "PROMPT" and item["level"] in ("WARN", "ERROR")
    ]
    assert not noisy, noisy


# --------------------------------------------------------------------------- #
# 调参说明的完备性：每个参数、每个档位都要在「第七章 参数调校」里有交代
# --------------------------------------------------------------------------- #
MANUAL = HERE.parent / "custom_nodes" / "h3_shot_director" / "docs" / "导演包制作规范_完整版.md"


def _tuning_chapter() -> str:
    """说明书第七章（参数调校）的正文。"""

    text = MANUAL.read_text(encoding="utf-8")
    start = text.index("## 七、参数调校")
    end = text.index("## 八、")
    return text[start:end]


def _pack_parameters() -> set[str]:
    """包里**真正能写**的全部参数名（以导出端与状态层的键为准）。"""

    import h3_shot_director.h3_official_vocab as vocab

    state = st.default_control_desk_state()
    shot = state["shots"][0]
    names: set[str] = set(state["globals"])
    for block in ("camera", "continuity", "sound", "production", "dialogue"):
        names |= set(shot[block])
    # group.json 顶层与各数组项的键（与导出端一致）
    names |= {
        "id", "title", "index", "mode", "duration_seconds", "prompt", "prompt_raw",
        "prompt_rows", "subjects", "dialogue", "visible_text", "inline_blocks",
        "visual_markers", "camera", "continuity", "production", "advanced_supplement",
        "audio_mode", "references", "keyframes", "timeline", "loras", "negative",
        "sound", "director_draft",
        "material", "file", "alias", "role", "existing", "token",
        "name", "category", "description", "pool_ids", "retention",
        "kind", "speaker", "speaker_name", "kind_line", "language", "voice", "emotion",
        "timbre_audio", "lip_sync", "context", "text", "start", "end",
        "aspect_ratio", "resolution", "scheduler", "gpu_profile", "turbo",
        "reference_quality", "acceleration", "unload_between_shots", "model_files",
    }
    # prompt 六段
    names |= {
        "subject_definitions", "summary", "retention_analysis",
        "detailed_description", "overall_soundscape", "non_diegetic_music",
    }
    assert vocab.CAMERA_MOTION_TYPES  # 词表可用（20 个运镜在 2.3 已列）
    return names


def test_manual_explains_every_pack_parameter():
    """每个参数都要在第七章出现。

    这一条守的是「AI 拿说明书做包时，不会遇到一个没解释过的参数」——
    加了新参数却忘了写怎么调，测试会直接红。
    """

    chapter = _tuning_chapter()
    missing = sorted(name for name in _pack_parameters() if name not in chapter)
    assert not missing, f"第七章没有解释这些参数：{missing}"


def test_manual_covers_every_option_of_the_key_enums():
    """关键枚举的**每一个档位**都要在第七章出现（知道往哪边调，才算会调）。"""

    chapter = _tuning_chapter()
    options: list[str] = []
    options += list(st.CONTINUITY_MODES)
    options += list(st.STEPS) and [str(item) for item in st.STEPS]
    options += list(st.RESOLUTIONS)
    options += list(st.ASPECT_RATIOS)
    options += list(st.SCHEDULER_LABELS)
    options += list(st.ACCELERATIONS)
    options += list(st.N_GRID_CHOICES)
    options += list(st.GRID_ORDER_CHOICES)
    options += list(st.UNLOAD_BETWEEN_SHOTS)
    options += [str(item) for item in st.CONTEXT_FRAME_CHOICES]
    options += list(st.REFERENCE_QUALITIES)
    options += list(st.AUDIO_MODES)
    asked = sorted({str(item) for item in options if str(item).strip()})
    missing = [value for value in asked if value not in chapter]
    assert not missing, f"第七章没有交代这些档位：{missing}"


def test_tuning_chapter_is_organised_for_an_ai_to_follow():
    """调参章节必须是「默认 / 什么时候动 / 往哪边调」三列，且有剧本信号表。"""

    chapter = _tuning_chapter()
    for column in ("默认", "什么时候动它", "往哪边调"):
        assert column in chapter, f"调参表缺少列：{column}"
    assert "剧本信号" in chapter
    # 打斗与 12GB 试跑这两条是最高频的组合，必须在信号表里。
    assert "打斗" in chapter and "12GB" in chapter
    # 也要明确「哪些不用调」，否则 AI 会去改 id / material 这类身份字段。
    assert "不用调" in chapter


def test_skill_covers_every_pack_parameter_too():
    """技能手册（SKILL.md）也要能单独回答「这个参数怎么调」。

    SKILL.md 是 AI 拿不到扩展目录时唯一能读的东西，所以参数名与关键档位
    必须全在——身份字段在「字段速查」里，调参在「调参决策」里。
    """

    skill = HERE.parent / ".minimax" / "skills" / "h3sd-director-pack" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    missing = sorted(name for name in _pack_parameters() if name not in text)
    assert not missing, f"SKILL.md 里没有这些参数：{missing}"
    assert "## 调参决策（剧本 → 菜单）" in text
    assert "怎么调" in text
    # 关键档位也要在（否则「知道有这参数」但不知道能选什么）。
    for value in list(st.CONTINUITY_MODES) + list(st.N_GRID_CHOICES) + list(st.UNLOAD_BETWEEN_SHOTS):
        assert value in text, f"SKILL.md 没有这个档位：{value}"
