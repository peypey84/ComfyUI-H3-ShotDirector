#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导演包结构与相容性校验器（**只查不改**）。

用法：
    python scripts/validate_pack.py <包.zip>
    python scripts/validate_pack.py <包.zip> --json

退出码：
    0 = 没有 ERROR（WARN 不影响退出码）
    1 = 有 ERROR
    2 = 包打不开 / 参数不对

只依赖标准库（zipfile / json / importlib / pathlib），Windows 与 Linux 都能直接跑。
校验规则全部对齐扩展源码：
    custom_nodes/h3_shot_director/control_desk_director_pack.py   包结构与读哪些字段
    custom_nodes/h3_shot_director/control_desk_state.py            镜头模式、衔接锁定、取值范围
    custom_nodes/h3_shot_director/h3_official_vocab.py             台词类型 / 语言 / 延续短语 / 保留四档

**官方词表按路径读扩展的那一份**（见下面 _find_official_vocab）：
本脚本不抄第二份枚举——抄一份就会与扩展漂移，漂移的枚举给出的结论是假的。
读不到词表时，依赖它的那几项值域检查整段跳过，并在报告里说明。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------- #
# 规则表（与扩展源码保持一致）
# --------------------------------------------------------------------------- #
PACK_FORMAT = "h3sd-director-pack"
PACK_VERSION = 1
PACK_SCHEMA = "h3sd-director-pack/1.0"

MODES = ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA")

SUBJECT_CATEGORIES = (
    "people_animals_objects",
    "scenes_backgrounds_environments",
    "clothing_props_interfaces_effects",
    "styles_actions_expressions_poses",
)

CONTINUITY_MODES = ("独立分镜", "多参续镜", "首帧续镜", "尾帧续镜", "高级多参续镜")
CONTINUITY_MODE_LOCKS = {
    "多参续镜": ("Ref2VA",),
    "高级多参续镜": ("Ref2VA",),
    "首帧续镜": ("I2VA",),
    "尾帧续镜": ("L2VA",),
    "独立分镜": MODES,
}

CONTEXT_FRAME_CHOICES = (5, 22, 39, 56)
CONTEXT_MODES = ("guide", "continue")
MIN_CONTEXT_REDRAW = 0.0
MAX_CONTEXT_REDRAW = 0.95

MAX_DURATION_SECONDS = 15.0
MIN_REFERENCE_SECONDS = 2.0
MAX_REFERENCE_FILES = 12

SECTION_KEYS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)
EXTRA_SECTION_KEYS = ("character_scene_fusion", "scene_and_props")

MATERIAL_KINDS = ("image", "video", "audio")
ROLE_BUCKET = {
    "主角身份": "character",
    "配角/对手": "character",
    "角色": "character",
    "人物": "character",
    "场景环境": "background",
    "服装造型": "background",
    "关键道具": "background",
    "表情状态": "background",
    "画风材质": "background",
    "光影色调": "background",
    "分镜图/N宫格": "background",
    "环境/背景声": "ambient",
    "独立参考声音": "ambient",
}
USAGE_BUCKETS = ("character", "background", "ambient")

#: 自产包里「只写不读」的字段：写了不会报错，但导入后没有对应落位。
#: （keyframes 已从这份名单里移除：首尾帧的图片实体会随包走、导入端会绑。）
WRITE_ONLY_GROUP_FIELDS = ("loras", "timeline")

#: 逐镜时长的兜底值：包里没写时长时按导入端的兜底算（秒）。
#: 与扩展 `control_desk_director_pack.DEFAULT_SHOT_SECONDS` 一致。
DEFAULT_DURATION_SECONDS = 5.0

#: 秒数比较的容差（浮点补齐后会留下 1e-15 级的尾巴，不能拿 == 比）。
_EPS_SECONDS = 1e-6


# --------------------------------------------------------------------------- #
# 官方词表：按路径读扩展的那一份，**不抄第二份**
# --------------------------------------------------------------------------- #
#: 台词类型 / 语言标签 / 跨切镜延续短语 / 视觉保留四档的**唯一来源**是扩展的
#: `h3_official_vocab.py`。本脚本**不另抄一份字面量**——抄一份就会与扩展漂移，
#: 而漂移的枚举给出的结论是假的。所以这里按路径找到它、动态加载、读它的常量。
#:
#: 扩展目录里那份（`custom_nodes/h3_shot_director/tools/`）的上一级就是词表；
#: skill 目录里那份（`.minimax/skills/h3sd-director-pack/scripts/`）则要往上
#: 找仓库里的 `custom_nodes/h3_shot_director/`。两条路径都试。
def _find_official_vocab() -> Path | None:
    here = Path(__file__).resolve()
    candidates = [here.parent.parent / "h3_official_vocab.py"]
    for base in here.parents:
        candidates.append(base / "custom_nodes" / "h3_shot_director" / "h3_official_vocab.py")
    for path in candidates:
        if path.is_file():
            return path
    return None


def _load_official_vocab(path: Path | None) -> Any:
    """动态加载官方词表模块；读不到就返回 `None`（值域检查整段跳过）。"""

    if path is None:
        return None
    try:
        spec = importlib.util.spec_from_file_location("h3sd_official_vocab", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001 - 词表读不到不能让校验器整个跑不起来
        return None


def _find_state_module() -> Path | None:
    """找扩展的状态层 ``control_desk_state.py``（宫格/分辨率/步数等取值的唯一来源）。"""

    here = Path(__file__).resolve()
    candidates = [here.parent.parent / "control_desk_state.py"]
    for base in here.parents:
        candidates.append(base / "custom_nodes" / "h3_shot_director" / "control_desk_state.py")
    for path in candidates:
        if path.is_file():
            return path
    return None


def _load_state_module(path: Path | None) -> Any:
    """动态加载状态层模块；读不到就返回 `None`（相关值域检查整段跳过）。

    状态层自身只依赖同目录的纯模块（``core`` / ``h3_official_vocab`` / …），
    所以把扩展目录临时放进 ``sys.path`` 就能直接加载，不需要装 ComfyUI。
    """

    if path is None:
        return None
    root = str(path.parent)
    added = root not in sys.path
    if added:
        sys.path.insert(0, root)
    try:
        name = "h3sd_state_rules"
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        # dataclass 在 exec 期间要靠 sys.modules 找到自己的模块，先注册。
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001 - 状态层读不到不能让校验器整个跑不起来
        return None
    finally:
        if added:
            try:
                sys.path.remove(root)
            except ValueError:
                pass


VOCAB_PATH = _find_official_vocab()
_VOCAB = _load_official_vocab(VOCAB_PATH)
DIALOGUE_KINDS: tuple[str, ...] = tuple(getattr(_VOCAB, "DIALOGUE_KINDS", None) or ())
DIALOGUE_LANGUAGES: tuple[str, ...] = tuple(getattr(_VOCAB, "DIALOGUE_LANGUAGES", None) or ())
CONTINUITY_PHRASES: tuple[str, ...] = tuple(getattr(_VOCAB, "CONTINUITY_PHRASES", None) or ())
VISUAL_RETENTION_MARKERS: tuple[str, ...] = tuple(
    getattr(_VOCAB, "VISUAL_RETENTION_MARKERS", None) or ()
)
#: 词表读到了没有：没读到时依赖它的那几项值域检查**整段跳过**。
#: 宁可少查，也不能拿一套自己抄的枚举去判对错。
VOCAB_AVAILABLE = bool(
    _VOCAB is not None
    and DIALOGUE_KINDS
    and DIALOGUE_LANGUAGES
    and CONTINUITY_PHRASES
    and VISUAL_RETENTION_MARKERS
)

#: 状态层那份：宫格 / 画面比例 / 分辨率 / 步数 / 生成策略 / 参考素材策略。
#: 这些取值**只从源码读**，校验器不另抄一份（抄一份就会漂移）。
_STATE_PATH = _find_state_module()
_STATE = _load_state_module(_STATE_PATH)
N_GRID_CHOICES: tuple[str, ...] = tuple(getattr(_STATE, "N_GRID_CHOICES", None) or ())
GRID_ORDER_CHOICES: tuple[str, ...] = tuple(getattr(_STATE, "GRID_ORDER_CHOICES", None) or ())
ASPECT_RATIOS: tuple[str, ...] = tuple(getattr(_STATE, "ASPECT_RATIOS", None) or ())
RESOLUTIONS: tuple[str, ...] = tuple(getattr(_STATE, "RESOLUTIONS", None) or ())
STEPS: tuple[int, ...] = tuple(getattr(_STATE, "STEPS", None) or ())
SCHEDULER_LABELS: tuple[str, ...] = tuple(getattr(_STATE, "SCHEDULER_LABELS", None) or ())
REFERENCE_QUALITIES: tuple[str, ...] = tuple(
    getattr(_STATE, "REFERENCE_QUALITIES", None) or ()
)
AUDIO_MODES: tuple[str, ...] = tuple(getattr(_STATE, "AUDIO_MODES", None) or ())
#: 状态层读到了没有：没读到时这几项值域检查**整段跳过**（照词表的做法）。
STATE_AVAILABLE = bool(
    _STATE is not None
    and N_GRID_CHOICES
    and GRID_ORDER_CHOICES
    and ASPECT_RATIOS
    and RESOLUTIONS
    and STEPS
)


# --------------------------------------------------------------------------- #
# 结果收集
# --------------------------------------------------------------------------- #
class Report:
    def __init__(self) -> None:
        self.items: list[dict[str, str]] = []

    def ok(self, code: str, message: str) -> None:
        self.items.append({"level": "OK", "code": code, "message": message})

    def info(self, code: str, message: str) -> None:
        """已知无害的事实（只写不读的字段等）：说明一下，不算问题。"""

        self.items.append({"level": "INFO", "code": code, "message": message})

    def warn(self, code: str, message: str) -> None:
        self.items.append({"level": "WARN", "code": code, "message": message})

    def error(self, code: str, message: str) -> None:
        self.items.append({"level": "ERROR", "code": code, "message": message})

    @property
    def errors(self) -> int:
        return sum(1 for item in self.items if item["level"] == "ERROR")

    @property
    def warnings(self) -> int:
        return sum(1 for item in self.items if item["level"] == "WARN")

    @property
    def infos(self) -> int:
        return sum(1 for item in self.items if item["level"] == "INFO")

    def dump(self) -> None:
        for item in self.items:
            print(f"[{item['level']:<5}] {item['code']:<8} {item['message']}")


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _as_int(value: Any) -> int | None:
    number = _as_number(value)
    if number is None:
        return None
    if abs(number - round(number)) > 1e-9:
        return None
    return int(round(number))


def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


# --------------------------------------------------------------------------- #
# 校验主体
# --------------------------------------------------------------------------- #
def validate_pack(path: str) -> Report:
    report = Report()

    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as error:
        report.error("ZIP", f"这不是一个可读的 ZIP 包：{error}")
        return report

    with archive:
        names = archive.namelist()
        name_set = set(names)

        manifest = _read_json(archive, "pack.json", report)
        if manifest is None:
            report.error("PACK", "包缺少 pack.json（或内容不是合法 JSON）：自产包格式必须带这个清单")
            return report
        if not isinstance(manifest, dict):
            report.error("PACK", "pack.json 的顶层必须是对象")
            return report

        _check_manifest(manifest, report)
        if not VOCAB_AVAILABLE:
            report.info(
                "VOCAB",
                "找不到扩展的官方词表（h3_official_vocab.py）："
                "台词与保留标记的值域检查已跳过",
            )
        _check_shared_params(archive, manifest, report)
        groups = _check_group_files(archive, names, report)
        _check_globals(manifest, report)

        seen_index: dict[int, str] = {}
        for order, (group_name, group) in enumerate(groups, start=1):
            _check_group(group_name, group, order, report, seen_index)

        if seen_index:
            indexes = sorted(seen_index)
            if indexes != list(range(1, len(indexes) + 1)):
                report.error(
                    "IDX",
                    "镜头序号必须从 1 开始连续：现在是 "
                    + ", ".join(str(item) for item in indexes),
                )
            else:
                report.ok("IDX", f"镜头序号连续：1 – {len(indexes)}")

        _check_cross_shot(groups, report)

    return report


def _read_json(archive: zipfile.ZipFile, name: str, report: Report) -> Any:
    try:
        raw = archive.read(name)
    except KeyError:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        report.error("JSON", f"{name} 不是合法的 UTF-8 JSON：{error}")
        return None


def _check_manifest(manifest: dict[str, Any], report: Report) -> None:
    fmt = str(manifest.get("format") or "")
    if fmt == PACK_FORMAT:
        report.ok("FMT", "pack.json 的 format 正确")
    elif fmt:
        report.error(
            "FMT",
            f"pack.json 的 format 是「{fmt}」，自产包必须写「{PACK_FORMAT}」；"
            f"导入端会当成第三方包或时间轴包处理",
        )
    else:
        report.error("FMT", f"pack.json 缺少 format，必须写「{PACK_FORMAT}」")

    version = manifest.get("formatVersion")
    if version == PACK_VERSION:
        report.ok("VER", "formatVersion 正确")
    else:
        report.warn("VER", f"formatVersion 建议写 {PACK_VERSION}，现在写的是 {version!r}")

    schema = str(manifest.get("schema") or "")
    if schema == PACK_SCHEMA:
        report.ok("SCH", "schema 正确")
    else:
        report.warn("SCH", f"schema 建议写「{PACK_SCHEMA}」，现在写的是「{schema}」")

    project = str((manifest.get("project") or {}).get("name") or "")
    if project:
        report.ok("PRJ", f"项目名：{project}")
    else:
        report.warn(
            "PRJ",
            "项目名为空：导入端会用「导入项目」兜底，素材会落到 input/H3ShotDirector/导入项目/",
        )


def _check_shared_params(archive: zipfile.ZipFile, manifest: dict[str, Any], report: Report) -> None:
    payload = _read_json(archive, "shared_params/shared_params.json", report)
    if payload is None:
        report.warn(
            "SHARED",
            "包内没有 shared_params/shared_params.json：全局提示词无处落位",
        )
        return
    if not isinstance(payload, dict):
        report.error("SHARED", "shared_params/shared_params.json 的顶层必须是对象")
        return

    text = str(payload.get("prompt_text") or payload.get("prompt") or "")
    if text:
        report.ok("SHARED", f"全局提示词已写（{len(text)} 字），走独立通道落位")
    else:
        report.warn("SHARED", "shared_params/shared_params.json 里没有 prompt_text：全局提示词为空")

    only_prompt = [
        key
        for key in payload
        if key not in ("prompt_text", "prompt", "commonEnabled")
        and payload.get(key) not in (None, "", False, 0)
    ]
    if only_prompt:
        report.info(
            "SHARED",
            "shared_params 里的 "
            + ", ".join(sorted(only_prompt))
            + " 在自产包导入端不会被读取（只读 prompt_text）；全局参数请写进 pack.json 的 globals",
        )

    globals_prompt = str((manifest.get("globals") or {}).get("prompt_text") or "")
    if text and globals_prompt and text.strip() != globals_prompt.strip():
        report.warn(
            "SHARED",
            "全局提示词在 shared_params 与 pack.json/globals 里两处内容不同：导入端以 shared_params 为准",
        )


def _check_globals(manifest: dict[str, Any], report: Report) -> None:
    globals_block = manifest.get("globals")
    if not isinstance(globals_block, dict):
        report.warn("GLOB", "pack.json 里没有 globals：全局参数全部保持本机原样")
        return

    seed = globals_block.get("seed")
    if seed is None:
        report.warn("GLOB", "globals.seed 没有写：导入端保持本机种子")
    else:
        number = _as_int(seed)
        if number is None:
            report.error("GLOB", f"globals.seed 必须是整数，现在写的是 {seed!r}")
        elif number < 0:
            report.ok("GLOB", f"globals.seed = {number}：负数＝每次随机")
        else:
            report.ok("GLOB", f"globals.seed = {number}：非负数＝固定种子（可复现）")

    continuity = str(globals_block.get("continuity_mode") or "")
    if continuity:
        if continuity in CONTINUITY_MODES:
            report.ok(
                "GLOB",
                f"globals.continuity_mode =「{continuity}」：接收方勾了「覆盖全局」才落位",
            )
        else:
            report.error(
                "GLOB",
                f"globals.continuity_mode =「{continuity}」不是合法的衔接方式（"
                + " / ".join(CONTINUITY_MODES)
                + "）",
            )

    # 全局参数（分辨率 / 步数 / 种子 / 调度器 / 时长 / 段间引导 / Turbo 权重）
    # 只在接收方**勾选「覆盖全局」**时才落位；不勾则一律保持本机原样。
    # 以前这里写「不会落位」，与实现已经对不上——会让制包的人白折腾。
    landing = [
        key
        for key in (
            "aspect_ratio",
            "resolution",
            "duration_seconds",
            "steps",
            "scheduler",
            "context_frames",
            "context_mode",
            "context_redraw",
            "keep_tail",
            "mute",
            "audio_mode",
        )
        if globals_block.get(key) not in (None, "", False, 0)
    ]
    if landing:
        report.info(
            "GLOB",
            "全局参数 " + " / ".join(landing) + " 会在接收方勾选「覆盖全局」时落位；"
            "不勾则保持本机原样（这是导入确认框里的一个勾选项，默认不勾）",
        )
    if globals_block.get("gpu_profile") not in (None, "", False, 0):
        report.info("GLOB", "globals.gpu_profile 只写不读：GPU 由接收方自动检测")
    if globals_block.get("reference_prev") not in (None, "", False, 0):
        report.info("GLOB", "globals.reference_prev 只写不读：该开关已取消，恒为 true")


def _check_group_files(
    archive: zipfile.ZipFile, names: list[str], report: Report
) -> list[tuple[str, dict[str, Any]]]:
    group_names = [name for name in names if name.endswith("group.json")]
    if not group_names:
        report.error("GROUP", "包里没有任何 group.json：没有镜头可导入")
        return []
    report.ok("GROUP", f"找到 {len(group_names)} 个 group.json")

    groups: list[tuple[str, dict[str, Any]]] = []
    for name in sorted(group_names):
        payload = _read_json(archive, name, report)
        if payload is None:
            report.error("GROUP", f"{name} 读不出来或不是合法 JSON")
            continue
        if not isinstance(payload, dict):
            report.error("GROUP", f"{name} 的顶层必须是对象")
            continue
        groups.append((name, payload))
    return groups


def _check_group(
    group_name: str,
    group: dict[str, Any],
    order: int,
    report: Report,
    seen_index: dict[int, str],
) -> None:
    label = group_name.rsplit("/", 1)[-2] if "/" in group_name else group_name
    index = _as_int(group.get("index"))
    title = str(group.get("title") or "")
    if index is None:
        report.error("IDX", f"{group_name}：index 必须是正整数，现在写的是 {group.get('index')!r}")
    else:
        if index in seen_index:
            report.error(
                "IDX",
                f"{group_name}：index {index} 与 {seen_index[index]} 重复",
            )
        else:
            seen_index[index] = group_name
        if label.isdigit() and int(label) != index:
            report.warn(
                "IDX",
                f"{group_name}：目录编号 {label} 与 index {index} 不一致（导入按 index 排序，目录会错位）",
            )

    if not title:
        report.warn("TITLE", f"{group_name}：没有 title，导入后显示为「镜头{index or order}」")

    mode = str(group.get("mode") or "")
    if mode not in MODES:
        report.error(
            "MODE",
            f"{group_name}：mode =「{mode}」不是合法的镜头模式（"
            + " / ".join(MODES)
            + "）",
        )
    else:
        report.ok("MODE", f"{group_name}：镜头模式 {mode}")

    duration = _as_number(group.get("duration_seconds"))
    if duration is None:
        report.warn("DUR", f"{group_name}：没有 duration_seconds，导入后用全局时长")
    elif not 0 < duration <= MAX_DURATION_SECONDS:
        report.error(
            "DUR",
            f"{group_name}：duration_seconds = {duration} 超出 0 – {MAX_DURATION_SECONDS} 秒",
        )
    elif duration < MIN_REFERENCE_SECONDS:
        report.warn(
            "DUR",
            f"{group_name}：duration_seconds = {duration} 秒短于 H3 要求的 {MIN_REFERENCE_SECONDS} 秒",
        )

    _check_prompt(group_name, group, _group_duration(group), report)
    _check_camera(group_name, group, report)
    _check_production(group_name, group, report)
    _check_keyframes(group_name, group, report)
    _check_continuity(group_name, group, mode, report)
    _check_materials(group_name, group, mode, report)
    # 台词、画面可见文字、视觉保留：值域一律查扩展那份官方词表。
    duration = _group_duration(group)
    _check_dialogue(group_name, group, duration, report)
    _check_visible_text(group_name, group, duration, report)
    _check_inline_blocks(group_name, group, duration, report)
    _check_visual_markers(group_name, group, report)


def _check_prompt(
    group_name: str, group: dict[str, Any], duration: float, report: Report
) -> None:
    rows = group.get("prompt_rows")
    has_rows = isinstance(rows, list) and len(rows) > 0
    if rows is not None and not isinstance(rows, list):
        report.error("PROMPT", f"{group_name}：prompt_rows 必须是数组")
    elif has_rows:
        for position, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                report.error("PROMPT", f"{group_name}：prompt_rows 第 {position} 项不是对象")
                continue
            if "text" not in row:
                report.error("PROMPT", f"{group_name}：prompt_rows 第 {position} 项缺少 text")
            for key in ("start", "end"):
                if key in row and row[key] is not None and _as_number(row[key]) is None:
                    report.error(
                        "PROMPT",
                        f"{group_name}：prompt_rows 第 {position} 项的 {key} 不是数字",
                    )
        report.ok("PROMPT", f"{group_name}：分行提示词 {len(rows)} 行（优先于 prompt 落位）")
        _check_prompt_timeline(group_name, rows, duration, report)

    prompt = group.get("prompt")
    if prompt is not None and not isinstance(prompt, dict):
        report.error("PROMPT", f"{group_name}：prompt 必须是对象")
        prompt = None
    if isinstance(prompt, dict):
        unknown = [
            key
            for key in prompt
            if key not in SECTION_KEYS and key not in EXTRA_SECTION_KEYS
        ]
        if unknown:
            report.warn(
                "PROMPT",
                f"{group_name}：prompt 里有不认识的段名 {', '.join(sorted(unknown))}，不会被导入端使用",
            )
        detailed = str(prompt.get("detailed_description") or "")
        if not detailed and not has_rows:
            report.error(
                "PROMPT",
                f"{group_name}：提示词是空的（prompt.detailed_description 与 prompt_rows 都没内容）",
            )
        else:
            report.ok("PROMPT", f"{group_name}：提示词正文已写（{len(detailed)} 字）")

    if not has_rows and isinstance(prompt, dict):
        for key in ("subject_definitions", "summary", "retention_analysis"):
            if str(prompt.get(key) or "").strip():
                report.warn(
                    "PROMPT",
                    f"{group_name}：prompt.{key} 不会直接落位（这三段按用途重生成，原文留在 prompt_raw）",
                )


def _check_prompt_timeline(
    group_name: str, rows: list[Any], duration: float, report: Report
) -> None:
    """分行提示词的时间轴：与导入端**同一份规则**（直接调状态层的解析函数）。

    这样校验器与导入端不会漂移：状态层改规则，这里自动跟着改。
    越界 / 不连续 / 起点不递增 → ERROR（导入会整包失败，见
    ``control_desk_state._resolve_prompt_rows``）；
    首行 0、末行＝时长会被导入端**静默改写**，这里给 WARN 让人看见。
    """

    if _STATE is None:
        report.info("PROMPT", f"{group_name}：读不到状态层，分行提示词的时间轴未校验")
        return
    resolver = getattr(_STATE, "_resolve_prompt_rows", None)
    if resolver is None:
        report.info("PROMPT", f"{group_name}：状态层没有时间轴解析函数，这项未校验")
        return
    items = [dict(row) for row in rows if isinstance(row, dict)]
    # 副本交给状态层：它会就地补齐/取整，原值要留着比对「会不会被改写」。
    original = [dict(row) for row in items]
    try:
        resolver(items, duration)
    except ValueError as error:
        report.error("PROMPT", f"{group_name}：分行提示词{error}")
        return

    first_start = _as_number(original[0].get("start")) if original else None
    rewritten = False
    if first_start is not None and abs(first_start) > _EPS_SECONDS:
        report.warn(
            "PROMPT",
            f"{group_name}：分行提示词第1行起始秒 {first_start:g} 会被导入端改成 0（首行固定从 0 开始）",
        )
        rewritten = True
    last_end = _as_number(original[-1].get("end")) if original else None
    if last_end is not None and abs(last_end - duration) > _EPS_SECONDS:
        report.warn(
            "PROMPT",
            f"{group_name}：分行提示词末行结束秒 {last_end:g} 会被导入端改成 {duration:g}"
            "（末行固定＝本镜时长）",
        )
        rewritten = True
    if not rewritten:
        report.ok(
            "PROMPT",
            f"{group_name}：分行时间轴 {len(items)} 行首尾相接（0–{duration:g} 秒）",
        )


def _check_continuity(
    group_name: str, group: dict[str, Any], mode: str, report: Report
) -> None:
    continuity = group.get("continuity")
    if continuity is None:
        report.error(
            "CONT",
            f"{group_name}：没有 continuity 段：衔接方式没写死，"
            "导入端会落到本机全局值或「多参续镜」，并静默改写镜头模式",
        )
        return
    if not isinstance(continuity, dict):
        report.error("CONT", f"{group_name}：continuity 必须是对象")
        return

    raw_mode = continuity.get("mode")
    if raw_mode is None or not str(raw_mode).strip():
        report.error(
            "CONT",
            f"{group_name}：continuity.mode 为空——全局衔接方式不随包落位，"
            "必须每镜写死（例如「独立分镜」）",
        )
        effective = ""
    else:
        effective = str(raw_mode).strip()
        if effective not in CONTINUITY_MODES:
            report.error(
                "CONT",
                f"{group_name}：continuity.mode =「{effective}」不是合法的衔接方式（"
                + " / ".join(CONTINUITY_MODES)
                + "）",
            )
        else:
            report.ok("CONT", f"{group_name}：衔接方式「{effective}」")
            allowed = CONTINUITY_MODE_LOCKS.get(effective, ())
            if mode in MODES and allowed and mode not in allowed:
                report.error(
                    "CONT",
                    f"{group_name}：衔接方式「{effective}」只允许镜头模式 "
                    + " / ".join(allowed)
                    + f"，但包里写的是 {mode}——导入后会被提示冲突（生成前需逐条修改），"
                    + f"请把 mode 改成 {allowed[0]}，或换一档衔接方式",
                )
            elif mode in MODES and allowed:
                report.ok("CONT", f"{group_name}：镜头模式 {mode} 与衔接方式「{effective}」相容")

    frames = continuity.get("context_frames")
    if frames is not None:
        number = _as_int(frames)
        if number is None or number not in CONTEXT_FRAME_CHOICES:
            report.warn(
                "CONT",
                f"{group_name}：context_frames = {frames!r} 不是 "
                + " / ".join(str(item) for item in CONTEXT_FRAME_CHOICES)
                + "，导入后会被吸附到最近的一档",
            )
    context_mode = continuity.get("context_mode")
    if context_mode is not None and str(context_mode) not in CONTEXT_MODES:
        report.warn(
            "CONT",
            f"{group_name}：context_mode =「{context_mode}」不是 guide / continue",
        )
    redraw = _as_number(continuity.get("context_redraw"))
    if redraw is not None and not MIN_CONTEXT_REDRAW <= redraw <= MAX_CONTEXT_REDRAW:
        report.warn(
            "CONT",
            f"{group_name}：context_redraw = {redraw} 超出 {MIN_CONTEXT_REDRAW} – {MAX_CONTEXT_REDRAW}",
        )
    if "keep_tail" in continuity and not _is_bool(continuity.get("keep_tail")) and continuity.get("keep_tail") is not None:
        report.warn("CONT", f"{group_name}：keep_tail 应该是 true / false")

    inert = [key for key in WRITE_ONLY_GROUP_FIELDS if key in group]
    if inert:
        report.info(
            "CONT",
            f"{group_name}："
            + " / ".join(inert)
            + " 在自产包导入端只写不读，不会落位",
        )


def _check_materials(
    group_name: str, group: dict[str, Any], mode: str, report: Report
) -> None:
    references = group.get("references")
    if references is None:
        references = []
    if not isinstance(references, list):
        report.error("MAT", f"{group_name}：references 必须是数组")
        references = []

    material_ids: list[str] = []
    for position, reference in enumerate(references, start=1):
        if not isinstance(reference, dict):
            report.error("MAT", f"{group_name}：references 第 {position} 项不是对象")
            continue
        material = str(reference.get("material") or "").strip()
        if not material:
            report.error(
                "MAT",
                f"{group_name}：references 第 {position} 项缺少 material（源素材 id）",
            )
        else:
            material_ids.append(material)
        file_name = str(reference.get("file") or "").strip()
        if not file_name:
            report.error(
                "MAT",
                f"{group_name}：references 第 {position} 项缺少 file（包内相对路径）",
            )
        kind = str(reference.get("kind") or "")
        if kind and kind not in MATERIAL_KINDS:
            report.warn(
                "MAT",
                f"{group_name}：references 第 {position} 项的 kind =「{kind}」不是 "
                + " / ".join(MATERIAL_KINDS),
            )

    if len(references) > MAX_REFERENCE_FILES:
        report.error(
            "MAT",
            f"{group_name}：参考素材 {len(references)} 个，超过 {MAX_REFERENCE_FILES} 个上限",
        )

    if mode == "Ref2VA" and not references:
        report.error(
            "MAT",
            f"{group_name}：多参模式（Ref2VA）但没有任何参考素材，生成期会报"
            "「是多参模式，但没有任何已启用的参考素材」",
        )
    if mode in MODES and mode != "Ref2VA" and references:
        report.error(
            "MAT",
            f"{group_name}：{mode} 模式不会使用参考素材，导入后这些素材会被自动关掉",
        )

    usage = group.get("usage")
    if usage is not None and not isinstance(usage, dict):
        report.error("MAT", f"{group_name}：usage 必须是对象")
        usage = None
    if isinstance(usage, dict):
        for bucket in USAGE_BUCKETS:
            values = usage.get(bucket)
            if values is None:
                continue
            if not isinstance(values, list):
                report.error("MAT", f"{group_name}：usage.{bucket} 必须是数组")
                continue
            for value in values:
                key = str(value)
                if key not in material_ids:
                    report.error(
                        "MAT",
                        f"{group_name}：usage.{bucket} 里的素材 id「{key}」"
                        "没有在本镜 references 里声明，认不回素材",
                    )

    subjects = group.get("subjects")
    if subjects is not None and not isinstance(subjects, list):
        report.error("MAT", f"{group_name}：subjects 必须是数组")
        subjects = None
    if isinstance(subjects, list):
        for index, subject in enumerate(subjects, start=1):
            label = f"{group_name}：subjects[{index}]"
            if not isinstance(subject, dict):
                report.error("MAT", f"{label} 必须是对象")
                continue
            category = str(subject.get("category") or "")
            if category and category not in SUBJECT_CATEGORIES:
                report.error("MAT", f"{label} 的类型「{category}」不是官方四类之一")
            retention = str(subject.get("retention") or "")
            if VOCAB_AVAILABLE and retention and retention not in VISUAL_RETENTION_MARKERS:
                report.error(
                    "MAT",
                    f"{label} 的视觉保留标记「{retention}」不在官方四档内",
                )
            pool_ids = subject.get("pool_ids")
            if pool_ids is not None and not isinstance(pool_ids, list):
                report.error("MAT", f"{label} 的 pool_ids 必须是数组")
                continue
            for value in pool_ids or []:
                key = str(value)
                if key not in material_ids:
                    report.error(
                        "MAT",
                        f"{label} 绑定的素材 id「{key}」没有在本镜 references 里声明",
                    )

    tweaks = group.get("usage_tweaks")
    if tweaks is not None and not isinstance(tweaks, dict):
        report.error("MAT", f"{group_name}：usage_tweaks 必须是对象")
    elif isinstance(tweaks, dict):
        for key in tweaks:
            if str(key) not in material_ids:
                report.error(
                    "MAT",
                    f"{group_name}：usage_tweaks 的键「{key}」不是本镜 references 里声明的素材 id",
                )


def _group_duration(group: dict[str, Any]) -> float:
    """本镜时长（秒）。包里没写时长时按导入端的兜底值算。"""

    for key in ("duration_seconds", "durationSec"):
        value = _as_number(group.get(key))
        if value:
            return value
    return DEFAULT_DURATION_SECONDS


def _check_time_range(
    code: str, label: str, item: dict[str, Any], duration: float, report: Report
) -> None:
    """时间必须落在本镜时长内，且起始秒 < 结束秒。

    与导入端同一口径：越界**报错**，不悄悄改成合法值。
    """

    for key in ("start", "end"):
        value = item.get(key)
        if value is None:
            continue
        number = _as_number(value)
        if number is None:
            report.error(code, f"{label} 的 {key} 不是数字")
            continue
        if not -1e-6 <= number <= duration + 1e-6:
            report.error(
                code,
                f"{label} 的 {key} = {number:g} 超出本镜时长（0–{duration:g} 秒）",
            )
    start = _as_number(item.get("start"))
    end = _as_number(item.get("end"))
    if start is not None and end is not None and start >= end:
        report.error(code, f"{label} 的起始秒 {start:g} 不小于结束秒 {end:g}")


def _check_dialogue(
    group_name: str, group: dict[str, Any], duration: float, report: Report
) -> None:
    """台词块的结构与值域。"""

    dialogue = group.get("dialogue")
    if dialogue is None:
        return
    if not isinstance(dialogue, dict):
        report.error("DLG", f"{group_name}：dialogue 必须是对象")
        return

    language = str(dialogue.get("language") or "Auto")
    if VOCAB_AVAILABLE and language not in DIALOGUE_LANGUAGES:
        report.error(
            "DLG",
            f"{group_name}：dialogue.language =「{language}」不是合法语言标签（"
            + " / ".join(DIALOGUE_LANGUAGES)
            + "）",
        )
    continuity = str(dialogue.get("continuity") or "")
    if VOCAB_AVAILABLE and continuity and continuity not in CONTINUITY_PHRASES:
        report.error(
            "DLG",
            f"{group_name}：dialogue.continuity =「{continuity}」不是官方四短语之一",
        )

    speakers = dialogue.get("speakers")
    if speakers is None:
        speakers = []
    if not isinstance(speakers, list):
        report.error("DLG", f"{group_name}：dialogue.speakers 必须是数组")
        return

    subject_names = {
        str(item.get("name") or "").strip()
        for item in (group.get("subjects") or [])
        if isinstance(item, dict)
    }
    for index, speaker in enumerate(speakers, start=1):
        label = f"{group_name}：dialogue.speakers[{index}]"
        if not isinstance(speaker, dict):
            report.error("DLG", f"{label} 必须是对象")
            continue
        subject = str(speaker.get("subject") or "").strip()
        if subject and subject not in subject_names:
            report.warn(
                "DLG",
                f"{label} 绑的主体「{subject}」不在本镜 subjects 里，"
                "导入时会按未绑主体处理",
            )
        lines = speaker.get("lines")
        if lines is None:
            lines = []
        if not isinstance(lines, list):
            report.error("DLG", f"{label} 的 lines 必须是数组")
            continue
        for position, line in enumerate(lines, start=1):
            line_label = f"{label} 的第 {position} 句台词"
            if not isinstance(line, dict):
                report.error("DLG", f"{line_label} 必须是对象")
                continue
            kind = str(line.get("kind") or "dialogue")
            if VOCAB_AVAILABLE and kind not in DIALOGUE_KINDS:
                report.error(
                    "DLG",
                    f"{line_label} 的 kind =「{kind}」不合法（"
                    + " / ".join(DIALOGUE_KINDS)
                    + "）",
                )
            _check_time_range("DLG", line_label, line, duration, report)


def _check_visible_text(
    group_name: str, group: dict[str, Any], duration: float, report: Report
) -> None:
    """「画面可见文字」的结构与值域。"""

    items = group.get("visible_text")
    if items is None:
        return
    if not isinstance(items, list):
        report.error("TEXT", f"{group_name}：visible_text 必须是数组")
        return
    for index, item in enumerate(items, start=1):
        label = f"{group_name}：visible_text[{index}]"
        if not isinstance(item, dict):
            report.error("TEXT", f"{label} 必须是对象")
            continue
        if not str(item.get("text") or "").strip():
            report.error("TEXT", f"{label} 的 text 是空的（画面上可见的文字不能为空）")
        context = str(item.get("context") or "")
        if context and re.search(r"[\u3400-\u9fff]", context):
            report.warn(
                "TEXT",
                f"{label} 的 context 含中文：官方要求正文全英文，context 也要写成英文",
            )
        _check_time_range("TEXT", label, item, duration, report)


def _check_camera(group_name: str, group: dict[str, Any], report: Report) -> None:
    """镜头设定里的两项宫格：取值只认状态层那一份枚举。"""

    camera = group.get("camera")
    if camera is None:
        return
    if not isinstance(camera, dict):
        report.error("CAM", f"{group_name}：camera 必须是对象")
        return
    if not STATE_AVAILABLE:
        return
    for key, allowed, label in (
        ("n_grid", N_GRID_CHOICES, "N 宫格"),
        ("grid_order", GRID_ORDER_CHOICES, "宫格顺序"),
    ):
        value = str(camera.get(key) or "").strip()
        if not value:
            continue
        if value not in allowed:
            report.error(
                "CAM",
                f"{group_name}：camera.{key} =「{value}」不是合法的{label}（"
                + " / ".join(allowed)
                + "）",
            )
        else:
            report.ok("CAM", f"{group_name}：{label} {value}")


def _check_production(group_name: str, group: dict[str, Any], report: Report) -> None:
    """逐镜生成参数覆盖：写歪了只会丢那一项，但制包时就该改干净。"""

    production = group.get("production")
    if production is None:
        return
    if not isinstance(production, dict):
        report.error("PROD", f"{group_name}：production 必须是对象")
        return
    if not STATE_AVAILABLE:
        return
    checks = (
        ("aspect_ratio", ASPECT_RATIOS, "画面比例"),
        ("resolution", RESOLUTIONS, "分辨率"),
        ("scheduler", SCHEDULER_LABELS, "生成策略"),
        ("reference_quality", REFERENCE_QUALITIES, "参考素材策略"),
        ("audio_mode", AUDIO_MODES, "声音模式"),
    )
    for key, allowed, label in checks:
        if key not in production or production.get(key) in (None, ""):
            continue
        value = str(production.get(key))
        if value not in allowed:
            report.error(
                "PROD",
                f"{group_name}：production.{key} =「{value}」不是合法的{label}（"
                + " / ".join(str(item) for item in allowed)
                + "）",
            )
    steps = production.get("steps")
    if steps not in (None, ""):
        number = _as_int(steps)
        if number is None or number not in STEPS:
            report.error(
                "PROD",
                f"{group_name}：production.steps = {steps!r} 不在 "
                + " / ".join(str(item) for item in STEPS)
                + " 里",
            )
    seed = production.get("seed")
    if seed not in (None, ""):
        if _as_int(seed) is None:
            report.error("PROD", f"{group_name}：production.seed 必须是整数，现在写的是 {seed!r}")


def _check_keyframes(group_name: str, group: dict[str, Any], report: Report) -> None:
    """首/尾帧：写了实体路径就要真的在包里，否则导入后那一镜跑不起来。"""

    keyframes = group.get("keyframes")
    if keyframes is None:
        return
    if not isinstance(keyframes, dict):
        report.error("KEY", f"{group_name}：keyframes 必须是对象")
        return
    for key, label in (("first_frame", "首帧"), ("last_frame", "尾帧")):
        file_name = str(keyframes.get(f"{key}_file") or "").strip()
        name = str(keyframes.get(key) or "").strip()
        if name and not file_name:
            report.warn(
                "KEY",
                f"{group_name}：写了{label}文件名「{name}」但没写 "
                f"keyframes.{key}_file（图片实体不在包里，导入后要自己重新绑）",
            )
        elif file_name:
            report.ok("KEY", f"{group_name}：{label}实体 {file_name}")


def _check_inline_blocks(
    group_name: str, group: dict[str, Any], duration: float, report: Report
) -> None:
    """内联块参数（台词块／画面文字块）的结构与值域。

    块的**正文**在 prompt_rows 里（带定界符）；这里只管参数。
    """

    blocks = group.get("inline_blocks")
    if blocks is None:
        return
    if not isinstance(blocks, list):
        report.error("BLK", f"{group_name}：inline_blocks 必须是数组")
        return
    subject_names = {
        str(item.get("name") or "").strip()
        for item in (group.get("subjects") or [])
        if isinstance(item, dict)
    }
    seen: set[str] = set()
    for index, block in enumerate(blocks, start=1):
        label = f"{group_name}：inline_blocks[{index}]"
        if not isinstance(block, dict):
            report.error("BLK", f"{label} 必须是对象")
            continue
        block_id = str(block.get("id") or "").strip()
        if not block_id:
            report.error("BLK", f"{label} 缺 id（块与正文对不上，参数会丢）")
            continue
        if block_id in seen:
            report.error("BLK", f"{label} 的 id「{block_id}」重复")
            continue
        seen.add(block_id)
        kind = str(block.get("kind") or "dialogue")
        if kind not in ("dialogue", "visible_text"):
            report.error(
                "BLK", f"{label} 的 kind =「{kind}」不合法（dialogue / visible_text）"
            )
        subject = str(block.get("speaker") or "").strip()
        if subject and subject not in subject_names:
            report.warn(
                "BLK",
                f"{label} 绑的主体「{subject}」不在本镜 subjects 里，"
                "导入时会按未绑主体处理",
            )
        if kind == "dialogue":
            line_kind = str(block.get("kind_line") or "dialogue")
            if VOCAB_AVAILABLE and line_kind not in DIALOGUE_KINDS:
                report.error(
                    "BLK",
                    f"{label} 的 kind_line =「{line_kind}」不合法（"
                    + " / ".join(DIALOGUE_KINDS)
                    + "）",
                )
            language = str(block.get("language") or "Auto")
            if VOCAB_AVAILABLE and language not in DIALOGUE_LANGUAGES:
                report.error(
                    "BLK",
                    f"{label} 的 language =「{language}」不是合法语言标签（"
                    + " / ".join(DIALOGUE_LANGUAGES)
                    + "）",
                )
        continuity = str(block.get("continuity") or "")
        if continuity and VOCAB_AVAILABLE and continuity not in CONTINUITY_PHRASES:
            report.error(
                "BLK",
                f"{label} 的 continuity =「{continuity}」不是官方四短语之一",
            )
        start = _as_number(block.get("start"))
        end = _as_number(block.get("end"))
        if start is not None and end is not None and end < start:
            # 块的时间只是参考（真位置在正文里）：夹平即可，不拦导入。
            report.warn(
                "BLK",
                f"{label} 的结束时间 {end:g} 早于开始时间 {start:g}，"
                "导入时会按开始时间夹平（不拦导入）",
            )
        _check_time_range("BLK", label, block, duration, report)


def _check_visual_markers(group_name: str, group: dict[str, Any], report: Report) -> None:
    """「视觉保留四档」覆盖：值必须在官方四档内，键必须是本镜声明过的素材 id。"""

    markers = group.get("visual_markers")
    if markers is None:
        return
    if not isinstance(markers, dict):
        report.error("MAT", f"{group_name}：visual_markers 必须是对象")
        return
    material_ids = {
        str(item.get("material") or "").strip()
        for item in (group.get("references") or [])
        if isinstance(item, dict)
    }
    for key, value in markers.items():
        marker = str(value or "")
        if VOCAB_AVAILABLE and marker not in VISUAL_RETENTION_MARKERS:
            report.error(
                "MAT",
                f"{group_name}：visual_markers「{key}」的保留标记「{marker}」不在官方四档内",
            )
        if str(key).strip() not in material_ids:
            report.error(
                "MAT",
                f"{group_name}：visual_markers 的键「{key}」不是本镜 references 里声明的素材 id",
            )


def _check_cross_shot(groups: list[tuple[str, dict[str, Any]]], report: Report) -> None:
    """跨镜检查：同一个源素材 id 在各镜之间是否自相矛盾。

    **同一个 id 指向不同文件是正常的**——导出端本来就在每镜的目录里各放一份
    副本（`asset_groups/01/Picture1.png`、`asset_groups/02/Picture1.png`），
    导入端按源 id 认回来，第二份不会重复建池。所以这里只查真正矛盾的东西：
    类型（kind）或别名（alias）在各镜之间对不上。
    """

    kinds_by_material: dict[str, set[str]] = {}
    aliases_by_material: dict[str, set[str]] = {}
    files_by_material: dict[str, set[str]] = {}

    for group_name, group in groups:
        references = group.get("references")
        if not isinstance(references, list):
            continue
        for reference in references:
            if not isinstance(reference, dict):
                continue
            material = str(reference.get("material") or "").strip()
            if not material:
                continue
            file_name = str(reference.get("file") or "").strip()
            if file_name:
                files_by_material.setdefault(material, set()).add(file_name)
            kind = str(reference.get("kind") or "").strip()
            if kind:
                kinds_by_material.setdefault(material, set()).add(kind)
            alias = str(reference.get("alias") or "").strip()
            if alias:
                aliases_by_material.setdefault(material, set()).add(alias)

    for material, kinds in sorted(kinds_by_material.items()):
        if len(kinds) > 1:
            report.error(
                "MAT",
                f"素材 id「{material}」在不同镜头的类型对不上："
                + " / ".join(sorted(kinds))
                + "——同一个 id 只能是同一种素材",
            )
    for material, aliases in sorted(aliases_by_material.items()):
        if len(aliases) > 1:
            report.warn(
                "MAT",
                f"素材 id「{material}」在不同镜头的别名对不上："
                + " / ".join(sorted(aliases))
                + "——别名是提示词里 @ 引用的名字，建议各镜保持一致",
            )
    shared = [
        material
        for material, file_names in sorted(files_by_material.items())
        if len(file_names) > 1
    ]
    if shared:
        report.ok(
            "MAT",
            "跨镜共用素材 "
            + " / ".join(shared)
            + "：各镜各有一份副本，按源 id 认回来，素材池里只会落一条",
        )


def check_files_exist(archive: zipfile.ZipFile, report: Report) -> None:
    """素材实体是否真的在包里（需要打开着 archive 才有意义）。"""

    name_set = set(archive.namelist())
    for name in sorted(name_set):
        if not name.endswith("group.json"):
            continue
        try:
            group = json.loads(archive.read(name).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, KeyError):
            continue
        if not isinstance(group, dict):
            continue
        references = group.get("references")
        if not isinstance(references, list):
            references = []
        for reference in references:
            if not isinstance(reference, dict):
                continue
            file_name = str(reference.get("file") or "").strip()
            if not file_name:
                continue
            if file_name not in name_set:
                report.error(
                    "FILE",
                    f"{name}：素材文件「{file_name}」不在包里（导入报告会报「素材实体缺失」）",
                )
        # 首/尾帧的图片实体也要在包里：缺了的话那一镜导入后生成前会被拦下。
        keyframes = group.get("keyframes")
        if isinstance(keyframes, dict):
            for key, label in (("first_frame", "首帧"), ("last_frame", "尾帧")):
                file_name = str(keyframes.get(f"{key}_file") or "").strip()
                if file_name and file_name not in name_set:
                    report.error("FILE", f"{name}：{label}实体「{file_name}」不在包里")


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="校验 H3镜导台 导演包（只查不改）",
    )
    parser.add_argument("pack", help="导演包 .zip 的路径")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    report = validate_pack(args.pack)

    # 素材实体存在性：单独跑一次，因为要开着 archive。
    try:
        with zipfile.ZipFile(args.pack) as archive:
            check_files_exist(archive, report)
    except (zipfile.BadZipFile, OSError):
        pass

    if args.json:
        print(
            json.dumps(
                {
                    "pack": args.pack,
                    "errors": report.errors,
                    "warnings": report.warnings,
                    "infos": report.infos,
                    "items": report.items,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        report.dump()
        print()
        if report.errors:
            print(
                f"✗ 有 {report.errors} 个错误、{report.warnings} 个警告："
                "包不能直接拿去导入。"
            )
            return 1
        if report.warnings:
            print(
                f"✓ 没有错误，有 {report.warnings} 个警告：可以导入，但建议先看警告。"
            )
            return 0
        print("✓ 全部通过。")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
