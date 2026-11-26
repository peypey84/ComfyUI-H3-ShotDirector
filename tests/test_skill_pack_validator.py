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
    manual = HERE.parent / "custom_nodes" / "h3_shot_director" / "docs" / "导演包制作.md"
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
    manual = HERE.parent / "custom_nodes" / "h3_shot_director" / "docs" / "导演包制作.md"
    text = manual.read_text(encoding="utf-8")
    # 全局衔接方式：勾「覆盖全局」时随包落位（这是修好之后的口径）。
    assert "continuity_mode" in text
    assert "覆盖全局" in text
    # 旧的错误口径不能再出现。
    assert "globals.continuity_mode 在自产包导入端**不会落位**" not in text
