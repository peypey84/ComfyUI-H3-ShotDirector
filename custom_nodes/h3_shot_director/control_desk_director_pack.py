"""导演包：把「成品导演稿 + 参考文件实体」打包、拆包、落到工作台。

一个导演包里有两样东西：

1. **成品导演稿**——每镜一份写好的提示词（官方六段结构）、时长、时间轴、
   LoRA、以及每份素材的**用途**（出镜人物 / 参考背景 / 参考背景声）。
2. **参考文件实体**——这些稿子真正依赖的参考图、参考视频、参考声音。

导入是**全链路自动**的：解包 → 媒体落到 ``input/H3ShotDirector/<项目名>/`` →
建素材池 → 按用途自动填进镜头的三选项 → 提示词分栏与分镜设置自动填好。
缺素材、缺文件都会写进报告，不静默跳过。

包格式
------
* ``h3sd-director-pack/1.0``：本工作台自有格式（ZIP 容器）。
* ``minimax-h3-director-pack``：第三方导演台插件的成品包，结构沿用。
* 第三方 v5 timeline：工作流 JSON 里 ``MiniMaxH3Director`` 节点的那段 JSON。
* 轻量导演稿：单个 JSON 文件（SKILL 产出的那种），只有稿子没有实体。
"""

from __future__ import annotations

import io
import json
import os
import re
import time
import zipfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import control_desk_materials as materials
from .control_desk_prompt import build_director_inputs, preview_shot_prompt
from .control_desk_state import (
    AUDIO_MODES,
    CONTINUITY_MODES,
    continuity_conflicts,
    DEFAULT_SUBJECT_CATEGORY,
    default_control_desk_state,
    mode_label,
    normalise_material_pool,
    normalise_sound_block,
    normalise_second_pass,
    parse_control_desk_state,
    REFERENCE_QUALITIES,
    RESOLUTIONS,
    resolve_control_desk_plan,
    resolve_shot_config,
    SECOND_PASS_MODES,
    SCHEDULER_LABELS,
    STEPS,
)
from .h3_official_vocab import normalise_retention_marker
from .h3_reference_pack import (
    ROLE_AMBIENT,
    ROLE_BACKGROUND,
    ROLE_CHARACTER,
    ROLE_NONE,
    alias_key,
)
from .core import ASPECT_RATIOS, GRID_ORDER_CHOICES, N_GRID_CHOICES, migrate_camera_choices


PACK_FORMAT = "h3sd-director-pack"
PACK_VERSION = 1
PACK_SCHEMA = "h3sd-director-pack/1.0"
#: 自产 ``timeline.json`` 的 schema 标记（只有镜头清单，没有导演稿）。
TIMELINE_SCHEMA = "h3sd-director-pack/timeline-v1.0"
THIRD_PARTY_FORMAT = "minimax-h3-director-pack"

#: 逐镜时长的兜底值：包里没写时长时按状态层的默认时长算
#: （台词与画面可见文字的时间边界要用它，见 ``_group_duration``）。
DEFAULT_SHOT_SECONDS = 5.0

#: 时间比较用的容差（秒）。秒数保留 3 位小数，比对时留一点余量，
#: 免得 0.1+0.2 这种浮点误差被判成「越界」。
_EPS = 1e-6

#: 官方六段结构（导出时按这些标题拆回去）。
SECTION_KEYS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)

#: 拆段时认识的中英文标题。
_SECTION_TITLES = {
    "主体定义": "subject_definitions",
    "subject definitions": "subject_definitions",
    "subject_definitions": "subject_definitions",
    "摘要": "summary",
    "summary": "summary",
    "保留分析": "retention_analysis",
    "retention analysis": "retention_analysis",
    "retention_analysis": "retention_analysis",
    "详细描述": "detailed_description",
    "detailed description": "detailed_description",
    "detailed_description": "detailed_description",
    "人物与场景融合": "character_scene_fusion",
    "场景与道具": "scene_and_props",
    "整体声景": "overall_soundscape",
    "overall soundscape": "overall_soundscape",
    "overall_soundscape": "overall_soundscape",
    "非叙事配乐": "non_diegetic_music",
    "non-diegetic music": "non_diegetic_music",
    "non_diegetic_music": "non_diegetic_music",
}

#: 用途推断用的关键词（第三方导演稿把用途写在自然语言里，只能按词推断）。
_CHARACTER_KEYWORDS = (
    "角色", "人物", "主角", "主体", "出镜", "脸", "服装", "服饰", "发型",
    "小朋友", "精灵", "男孩", "女孩", "演员", "三视图",
)
_BACKGROUND_KEYWORDS = (
    "背景", "场景", "环境", "风格板", "构图", "布局", "配色", "光线", "氛围",
    "美术", "画风", "道具", "世界观", "材质", "美术风格",
)
_AMBIENT_KEYWORDS = ("声音", "音色", "声线", "环境声", "氛围声", "旁白", "配音", "音频")

#: 用途词 → 三个桶。
_ROLE_TO_BUCKET = {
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


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def _seconds(value: Any) -> float | None:
    """任意值 → 秒数；缺省（或不是数字）时返回 ``None``（＝还没定）。"""

    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_zip_name(name: str) -> bool:
    """挡住 ``../`` 之类的越界路径。"""

    normalised = str(name or "").replace("\\", "/")
    if not normalised or normalised.startswith("/"):
        return False
    parts = normalised.split("/")
    return all(part not in ("", ".", "..") for part in parts)


#: 导演台原文里的素材标签（工作台的提示词框里写 ``@别名``，这些是原文的写法）。
_TOKEN_PATTERN = re.compile(r"<(Picture|Video|Audio)\s+(\d+)>")

#: 组内提示词的段落顺序：官方六段 + 第三方导演台另有两段。
_GROUP_SECTION_ORDER = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "character_scene_fusion",
    "scene_and_props",
)

#: 有公共提示词时，这三段属于「所有镜头共用」，进全局提示词，不在每镜里重复。
_PUBLIC_SECTION_KEYS = ("subject_definitions", "summary", "retention_analysis")


def _token_label(kind: str) -> str:
    """素材类型 → 导演台原文里的标签前缀。"""

    return {"image": "Picture", "video": "Video", "audio": "Audio"}.get(str(kind or ""), "Picture")


def _media_index(filename: str) -> int:
    """取文件名里的编号（``Picture4.jpg`` → 4）。

    第三方导演台的包把参考素材的编号直接写进文件名，而且编号是**跨目录连续**的：
    公共目录占前几位，每组自己的接着往后排。还原这个编号，导入后提示词里的
    ``<Picture N>`` 才不会指错素材——按出现顺序重编号会让每镜的引用全部错位。
    """

    stem = Path(str(filename or "")).stem
    match = re.search(r"(\d+)\s*$", stem)
    return int(match.group(1)) if match else 0


def _scope_numbers(paths: Sequence[str]) -> dict[str, int]:
    """给一个作用域（公共目录或某一组）里的媒体文件还原原始编号。

    编号取文件名里的数字；取不到或撞车时按「该作用域已用最大编号 + 1」往后排，
    绝不占用别的作用域的编号（公共目录与各组目录的编号空间是分开的）。
    """

    numbers: dict[str, int] = {}
    used: set[int] = set()
    pending: list[str] = []
    for path in paths:
        number = _media_index(path)
        if number <= 0 or number in used:
            pending.append(path)
            continue
        numbers[path] = number
        used.add(number)
    next_number = (max(used) if used else 0) + 1
    for path in pending:
        while next_number in used:
            next_number += 1
        numbers[path] = next_number
        used.add(next_number)
        next_number += 1
    return numbers


def _token_text(kind: str, number: int) -> str:
    """编号 → 导演台原文里的标签（``<Picture 4>``）。"""

    if number <= 0:
        return ""
    return f"<{_token_label(kind)} {number}>"


def _translate_picture_refs(text: str, index_map: Mapping[str, str]) -> str:
    """把导演台原文里的 ``<Picture 4>`` 翻译成工作台的 ``@别名``。

    工作台的提示词框里写 ``@别名``，送进 H3 之前才由参考包按**当前镜头的素材位
    顺序**重新编成 ``<Picture N>``。所以导入时必须翻译：编号对不上时**保持原样
    不动**——宁可让用户看见原文，也不要把引用指到错的素材上。
    """

    def replace(match: re.Match[str]) -> str:
        alias = index_map.get(f"{match.group(1)} {int(match.group(2))}")
        return f"@{alias}" if alias else match.group(0)

    return _TOKEN_PATTERN.sub(replace, str(text or ""))


def _join_sections(sections: Mapping[str, str], skip: Sequence[str] = ()) -> str:
    """把若干段拼成一段提示词正文（空段跳过）。"""

    parts: list[str] = []
    for key in _GROUP_SECTION_ORDER:
        if key in skip:
            continue
        body = str((sections or {}).get(key) or "").strip()
        if body:
            parts.append(body)
    return "\n\n".join(parts)


def split_prompt_sections(text: str) -> dict[str, str]:
    """把一段成品导演稿拆成六段。

    认识两种写法：本工作台的 ``subject_definitions:`` 这种英文键，
    以及第三方导演台的 ``主体定义:`` 这种中文标题。冒号有半角 ``:`` 与
    全角 ``：`` 两种，第三方包里两种都出现过，一样要认。
    """

    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        key = ""
        if line.endswith(":") or line.endswith("："):
            head = line[:-1].strip()
            key = _SECTION_TITLES.get(head.lower(), _SECTION_TITLES.get(head, ""))
        if key:
            if current:
                sections[current] = "\n".join(buffer).strip()
            current = key
            buffer = []
            continue
        if current:
            buffer.append(raw_line)
    if current:
        sections[current] = "\n".join(buffer).strip()
    return sections


def _infer_bucket(text: str, token: str, keywords: Sequence[str]) -> str:
    """按一个 token 在文本里出现的那一句来判断用途。"""

    sentences = re.split(r"[。\n；;]", str(text or ""))
    for sentence in sentences:
        if token not in sentence:
            continue
        hits = sum(1 for keyword in keywords if keyword in sentence)
        if hits:
            return "hit"
    return ""


def infer_usage_from_text(
    text: str,
    picture_tokens: Mapping[str, str],
    audio_tokens: Mapping[str, str],
) -> dict[str, list[str]]:
    """从成品稿的自然语言里推断每份素材的用途。

    第三方导演稿没有机器可读的用途字段，用词在正文里。此时按关键词判断：
    讲人物/角色/脸的算「出镜人物」，讲背景/场景/构图/风格的算「参考背景」，
    讲声音/音色的算「参考背景声」。判断不出来的图片按「参考背景」处理——
    它不会锁死主体，比误判成出镜人物安全。
    """

    usage: dict[str, list[str]] = {"character": [], "background": [], "ambient": []}
    for token, material_id in picture_tokens.items():
        character = _infer_bucket(text, token, _CHARACTER_KEYWORDS)
        background = _infer_bucket(text, token, _BACKGROUND_KEYWORDS)
        bucket = ""
        if character and not background:
            bucket = "character"
        elif background:
            bucket = "background"
        elif character:
            bucket = "character"
        else:
            bucket = "background"
        if material_id and material_id not in usage[bucket]:
            usage[bucket].append(material_id)
    for token, material_id in audio_tokens.items():
        if _infer_bucket(text, token, _AMBIENT_KEYWORDS):
            if material_id and material_id not in usage["ambient"]:
                usage["ambient"].append(material_id)
    return usage


def _usage_from_roles(
    role_by_token: Mapping[str, str],
    picture_tokens: Mapping[str, str],
    audio_tokens: Mapping[str, str],
) -> dict[str, list[str]]:
    """按包里的机器可读用途字段生成三个桶。"""

    usage: dict[str, list[str]] = {"character": [], "background": [], "ambient": []}
    for token, material_id in picture_tokens.items():
        bucket = _ROLE_TO_BUCKET.get(str(role_by_token.get(token) or ""), "")
        if not bucket:
            continue
        if material_id and material_id not in usage[bucket]:
            usage[bucket].append(material_id)
    for token, material_id in audio_tokens.items():
        bucket = _ROLE_TO_BUCKET.get(str(role_by_token.get(token) or ""), "")
        if bucket != "ambient":
            continue
        if material_id and material_id not in usage["ambient"]:
            usage["ambient"].append(material_id)
    return usage


def _media_kind(filename: str) -> str:
    return materials.detect_kind(filename)


#: 详细描述里的禁止项尾巴（内核合成时追加在正文后面）。
_EXCLUSIONS_PATTERN = re.compile(r"\n\nExclusions:.*$", re.DOTALL)
#: 详细描述开头的镜头标记（内核合成时自动加）。
_SHOT_MARKER_PATTERN = re.compile(r"^\[Shot\s+\d+\]\s*")


def detailed_to_prompt_text(text: str) -> str:
    """把成品稿里的「详细描述」还原成提示词框里该写的内容。

    两处要还原：开头的 ``[Shot N]`` 标记（内核会自己加），以及结尾的
    ``Exclusions:`` 禁止项（那是禁止项框的内容，不该混进提示词框）。
    """

    body = _EXCLUSIONS_PATTERN.sub("", str(text or "")).strip()
    body = _SHOT_MARKER_PATTERN.sub("", body).strip()
    return body


def _extension(filename: str) -> str:
    return Path(str(filename or "")).suffix or ".bin"


def _export_prompt_rows(shot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """导出分行提示词。

    导的是**镜头自己的行**，不含全局提示词——全局那一段走 globals 通道，
    两边都带的话，导入后第一行会把公共提示词重复一遍。
    """

    rows: list[dict[str, Any]] = []
    for row in shot.get("prompt_rows") or []:
        if not isinstance(row, Mapping):
            continue
        try:
            start = float(row.get("start"))
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(row.get("end"))
        except (TypeError, ValueError):
            end = None
        rows.append(
            {
                "start": round(start, 3),
                "end": None if end is None else round(end, 3),
                "text": str(row.get("text") or ""),
            }
        )
    return rows


def _export_subjects(shot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """导出主体清单（名称 / 类目 / 描述 / 绑定的参考图）。

    主体是**逐镜**的：``pool_ids`` 指向本镜素材池里的图片，
    导入时按包里的素材编号换成本机新分配的池 id。
    """

    subjects = shot.get("subjects")
    if not isinstance(subjects, (list, tuple)):
        return []
    result: list[dict[str, Any]] = []
    for index, subject in enumerate(subjects, start=1):
        if not isinstance(subject, Mapping):
            continue
        pool_ids = [
            str(pool_id)
            for pool_id in (subject.get("pool_ids") or [])
            if str(pool_id or "").strip()
        ]
        entry = {
            "id": str(subject.get("id") or f"s{index}"),
            "name": str(subject.get("name") or ""),
            "category": str(subject.get("category") or DEFAULT_SUBJECT_CATEGORY),
            "description": str(subject.get("description") or ""),
            "pool_ids": pool_ids,
        }
        # 视觉保留四档：非空才导出（空串＝按主体类目自动推导，导出端不写）。
        retention = normalise_retention_marker(subject.get("retention"), "visual")
        if retention:
            entry["retention"] = retention
        result.append(entry)
    return result


def _import_subjects(
    group: Mapping[str, Any],
    usage_block: Mapping[str, Any],
    usage_tweaks: Mapping[str, Any],
    material_map: Mapping[str, str],
    pool_by_id: Mapping[str, Mapping[str, Any]],
    index: int = 0,
    report: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """从导演包读回主体清单。

    新包带 ``subjects``；旧包带 ``usage`` / ``usage_tweaks``，按迁移规则转成主体
    （名称＝素材别名，描述＝旧微调提示词）——老包导入后主体照样能用。
    """

    raw = group.get("subjects")
    if isinstance(raw, (list, tuple)):
        subjects: list[dict[str, Any]] = []
        for offset, item in enumerate(raw, start=1):
            if not isinstance(item, Mapping):
                continue
            pool_ids: list[str] = []
            for source_id in item.get("pool_ids") or []:
                # material_map 是「源素材 id → 本机池 id」；轻量稿直接写本机池 id，
                # 这时池里真有这一条就认它。
                pool_id = material_map.get(str(source_id), "")
                if not pool_id and str(source_id) in pool_by_id:
                    pool_id = str(source_id)
                if not pool_id:
                    # 主体绑的素材没在本镜 references 里出现：绑不上，也认不回。
                    # 以前原样留下源 id，随后被状态层按「池里不存在」静默过滤——
                    # 用户看不到任何提示，主体却已经空了一个绑定位。
                    if report is not None:
                        report["skipped"].append(
                            f"镜头{index}：主体「{item.get('name') or f's{offset}'}」绑定的素材"
                            f"「{source_id}」不在本镜的参考素材里，这个绑定已丢弃"
                        )
                    continue
                if pool_id not in pool_ids:
                    pool_ids.append(pool_id)
            subjects.append(
                {
                    "id": str(item.get("id") or f"s{offset}"),
                    "name": str(item.get("name") or ""),
                    "category": str(item.get("category") or DEFAULT_SUBJECT_CATEGORY),
                    "description": str(item.get("description") or ""),
                    "pool_ids": pool_ids,
                    # 视觉保留四档：不在官方四档内 → 清空（照 audio_markers 的做法）。
                    "retention": normalise_retention_marker(item.get("retention"), "visual"),
                }
            )
        return subjects
    subjects = []
    for bucket, category in (
        ("character", "people_animals_objects"),
        ("background", "scenes_backgrounds_environments"),
    ):
        for source_id in usage_block.get(bucket) or []:
            # 轻量导演稿的用途桶直接写本机池 id：不在 material_map 里、
            # 但池里真有这一条时照样认。
            pool_id = material_map.get(str(source_id), "")
            if not pool_id and str(source_id) in pool_by_id:
                pool_id = str(source_id)
            if not pool_id:
                # 旧包的用途桶指向了本镜没声明的素材：主体建不出来，说一声。
                if report is not None:
                    report["skipped"].append(
                        f"镜头{index}：旧包用途「{bucket}」里的素材「{source_id}」"
                        "不在本镜的参考素材里，已跳过"
                    )
                continue
            entry = pool_by_id.get(pool_id) or {}
            subjects.append(
                {
                    "id": f"s{len(subjects) + 1}",
                    "name": str(entry.get("alias") or ""),
                    "category": category,
                    "description": str(usage_tweaks.get(str(source_id)) or ""),
                    "pool_ids": [pool_id],
                    # 旧包没有保留标记这一项：按类目自动推导（空串）。
                    "retention": "",
                }
            )
    return subjects


#: 逐镜生成参数覆盖：包里写进 ``production`` 子对象，导入端逐项回填。
#: ``duration_seconds`` 仍以顶层为准（第三方包只认顶层那个键）。
PRODUCTION_EXPORT_KEYS = (
    "duration_seconds",
    "steps",
    "seed",
    "aspect_ratio",
    "resolution",
    "scheduler",
    "reference_quality",
    "mute",
    "audio_mode",
    "second_pass_mode",
)

#: 首/尾帧：状态里的槽位键 → 包内文件名前缀 + 给人看的名字。
FRAME_EXPORT_KEYS = {
    "first_frame": ("FirstFrame", "首帧"),
    "last_frame": ("LastFrame", "尾帧"),
}


def _export_production(shot: Mapping[str, Any]) -> dict[str, Any]:
    """导出逐镜覆盖的生成参数。

    只写**非 None** 的项：None 是「跟随全局」，写进去反而会让接收方以为
    这一镜单独设过。``audio_mode`` 空串同样是「跟随全局」，一并略过。
    """

    production = shot.get("production") if isinstance(shot.get("production"), Mapping) else {}
    result: dict[str, Any] = {}
    for key in PRODUCTION_EXPORT_KEYS:
        value = production.get(key)
        if value is None or value == "":
            continue
        result[key] = value
    return result


def _export_keyframes(
    shot: Mapping[str, Any],
    entry: Mapping[str, Any],
    pool: Mapping[str, Mapping[str, Any]],
    input_dir: str,
    group_name: str,
    archive: zipfile.ZipFile,
    missing: list[str],
) -> dict[str, Any]:
    """导出首/尾帧：文件名 + 素材 id + 包内实体路径，图片实体一起写进 ZIP。

    只写文件名不带实体的话，I2VA / FL2VA / L2VA 镜头导出去再导回来，
    生成前会被 ``_validate_shot`` 拦下「需要首帧/尾帧」——这正是以前
    「往返之后跑不起来」的根因。
    """

    assets = shot.get("assets") if isinstance(shot.get("assets"), Mapping) else {}
    record: dict[str, Any] = {}
    for key, (prefix, label) in FRAME_EXPORT_KEYS.items():
        frame = entry.get(key) if isinstance(entry.get(key), Mapping) else {}
        pool_id = str(frame.get("pool_id") or (assets.get(key) or {}).get("pool_id") or "")
        record[key] = str(frame.get("filename") or "")
        record[f"{key}_material"] = pool_id
        record[f"{key}_file"] = ""
        if not pool_id:
            continue
        pool_entry = pool.get(pool_id)
        if pool_entry is None:
            continue
        source = os.path.join(
            input_dir, *str(pool_entry["filename"]).replace("\\", "/").split("/")
        )
        if not os.path.isfile(source):
            missing.append(f"{label}素材文件缺失：{pool_entry['filename']}")
            continue
        target = f"{group_name}/{prefix}{_extension(pool_entry['filename'])}"
        with open(source, "rb") as handle:
            archive.writestr(target, handle.read())
        record[f"{key}_file"] = target
    return record


def _export_dialogue(shot: Mapping[str, Any]) -> dict[str, Any]:
    """导出本镜台词块。

    只导**本镜自己的**台词（不含全局）。说话人绑的主体导出成**主体名**
    （不是 `<Subject N>`）——编号是逐镜算的，跨机导入后可能对不上，
    主体名才稳定（导入端按名字认回本机主体）。
    """

    dialogue = shot.get("dialogue")
    if not isinstance(dialogue, Mapping):
        return {}
    speakers: list[dict[str, Any]] = []
    for speaker in dialogue.get("speakers") or []:
        if not isinstance(speaker, Mapping):
            continue
        lines: list[dict[str, Any]] = []
        for line in speaker.get("lines") or []:
            if not isinstance(line, Mapping):
                continue
            start = _seconds(line.get("start"))
            end = _seconds(line.get("end"))
            lines.append(
                {
                    "start": None if start is None else round(start, 3),
                    "end": None if end is None else round(end, 3),
                    "text": str(line.get("text") or ""),
                    "kind": str(line.get("kind") or "dialogue"),
                }
            )
        speakers.append(
            {
                "name": str(speaker.get("name") or ""),
                "subject": str(speaker.get("subject") or ""),
                "voice": str(speaker.get("voice") or ""),
                "emotion": str(speaker.get("emotion") or ""),
                "lines": lines,
            }
        )
    return {
        "enabled": bool(dialogue.get("enabled")),
        "language": str(dialogue.get("language") or "Auto"),
        "lip_sync": str(dialogue.get("lip_sync") or ""),
        "continuity": str(dialogue.get("continuity") or ""),
        "speakers": speakers,
    }


def _export_visible_text(shot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """导出「画面可见文字」列表（招牌／字幕／霓虹字，原样不翻译）。"""

    raw = shot.get("visible_text")
    if not isinstance(raw, (list, tuple)):
        return []
    items: list[dict[str, Any]] = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        start = _seconds(entry.get("start"))
        end = _seconds(entry.get("end"))
        items.append(
            {
                "start": None if start is None else round(start, 3),
                "end": None if end is None else round(end, 3),
                "text": str(entry.get("text") or ""),
                "context": str(entry.get("context") or ""),
            }
        )
    return items


def _export_inline_blocks(shot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """导出内联块参数（台词块／画面文字块）。

    块的**正文**在 `prompt_rows` 里（带定界符，原样带走）；这里只带参数：
    说话人、声线、音色来源、时间……

    说话人导出成**主体名**（不是 `<Subject N>`）—— 编号是逐镜算的，
    主体名才稳定（导入端按名字认回本机主体）。
    """

    raw = shot.get("inline_blocks")
    if not isinstance(raw, (list, tuple)):
        return []
    items: list[dict[str, Any]] = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        block_id = str(entry.get("id") or "").strip()
        if not block_id:
            continue
        start = _seconds(entry.get("start"))
        end = _seconds(entry.get("end"))
        items.append(
            {
                "id": block_id,
                "kind": str(entry.get("kind") or "dialogue"),
                "speaker": str(entry.get("speaker") or ""),
                "speaker_name": str(entry.get("speaker_name") or ""),
                "kind_line": str(entry.get("kind_line") or "dialogue"),
                "language": str(entry.get("language") or "Auto"),
                "voice": str(entry.get("voice") or ""),
                "emotion": str(entry.get("emotion") or ""),
                "timbre_audio": str(entry.get("timbre_audio") or ""),
                "lip_sync": str(entry.get("lip_sync") or ""),
                "continuity": str(entry.get("continuity") or ""),
                "start": None if start is None else round(start, 3),
                "end": None if end is None else round(end, 3),
                "context": str(entry.get("context") or ""),
            }
        )
    return items


def _export_visual_markers(shot: Mapping[str, Any]) -> dict[str, str]:
    """导出「视觉保留四档」覆盖。

    键是**素材池 id**，与 `references[].material` / `subjects[].pool_ids`
    同一个命名空间——导入时按源 id 换成本机新分配的池 id，跨机才对得上。
    """

    raw = shot.get("visual_markers")
    if not isinstance(raw, Mapping):
        return {}
    markers: dict[str, str] = {}
    for key, value in raw.items():
        pool_id = str(key or "").strip()
        marker = normalise_retention_marker(value, "visual")
        if pool_id and marker:
            markers[pool_id] = marker
    return markers


def _export_continuity(shot: Mapping[str, Any]) -> dict[str, Any]:
    """导出衔接方式与段间引导参数。

    None（跟随全局）要**原样**带出去，不能写成空串：
    空串会被读成「没设置过」，和「跟随全局」不是一回事。
    """

    continuity = shot.get("continuity") if isinstance(shot.get("continuity"), Mapping) else {}
    mode = continuity.get("mode")
    frames = continuity.get("context_frames")
    context_mode = continuity.get("context_mode")
    redraw = continuity.get("context_redraw")
    keep_tail = continuity.get("keep_tail")
    reference_prev = continuity.get("reference_prev")
    # 续镜基准：只带文件名与 Take 号，**不带本机路径**——
    # 接收方的 output 目录结构不同，路径带过去必然失效，由它自己按文件名认回。
    prev_output = continuity.get("prev_output")
    prev_output = prev_output if isinstance(prev_output, Mapping) else {}
    prev_name = str(prev_output.get("filename") or "").strip()
    return {
        "mode": str(mode) if mode else None,
        "context_frames": None if frames is None else int(frames),
        "context_mode": str(context_mode) if context_mode else None,
        "context_redraw": None if redraw is None else float(redraw),
        "keep_tail": None if keep_tail is None else bool(keep_tail),
        "reference_prev": None if reference_prev is None else bool(reference_prev),
        "prev_output": (
            {"filename": prev_name, "take": int(prev_output.get("take") or 0)}
            if prev_name
            else None
        ),
    }


def _import_prompt_rows(group: Mapping[str, Any]) -> list[dict[str, Any]]:
    """从导演包读回分行提示词。"""

    rows: list[dict[str, Any]] = []
    source = group.get("prompt_rows")
    if not isinstance(source, (list, tuple)):
        return rows
    for row in source:
        if not isinstance(row, Mapping):
            continue
        try:
            start = float(row.get("start"))
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(row.get("end"))
        except (TypeError, ValueError):
            end = None
        rows.append(
            {
                "start": round(start, 3),
                "end": None if end is None else round(end, 3),
                "text": str(row.get("text") or ""),
            }
        )
    return rows


def _group_duration(group: Mapping[str, Any]) -> float:
    """包里这一镜的时长（秒）。

    缺省时按状态层的默认时长（5 秒）算——台词与画面可见文字的时间边界要用它。
    """

    raw = group.get("duration_seconds")
    if raw in (None, ""):
        raw = group.get("durationSec")
    try:
        value = float(raw) if raw else 0.0
    except (TypeError, ValueError):
        value = 0.0
    return value if value > 0 else DEFAULT_SHOT_SECONDS


def _check_time_window(
    index: int,
    label: str,
    start: float,
    end: float | None,
    duration: float,
) -> None:
    """台词与画面可见文字的时间必须落在本镜时长内。

    越界**直接报错**：与分行提示词同一口径——用户填错了必须让用户看见，
    不能悄悄改成合法值（否则用户以为自己填的是 8 秒、实际跑的是 5 秒）。
    """

    if not (-_EPS <= start <= duration + _EPS):
        raise ValueError(
            f"镜头{index} 的{label}起始秒 {start:g} 超出本镜时长（0–{duration:g} 秒）"
        )
    if end is None:
        return
    if not (-_EPS <= end <= duration + _EPS):
        raise ValueError(
            f"镜头{index} 的{label}结束秒 {end:g} 超出本镜时长（0–{duration:g} 秒）"
        )
    if start >= end - _EPS:
        raise ValueError(
            f"镜头{index} 的{label}起始秒 {start:g} 不小于结束秒 {end:g}"
        )


def _import_dialogue(
    group: Mapping[str, Any],
    shot: Mapping[str, Any],
    index: int,
    duration: float,
    report: dict[str, Any],
) -> dict[str, Any] | None:
    """从导演包读回本镜台词。

    * 老包没有 `dialogue` → 返回 `None`（调用方保持状态层的默认块，零迁移、不报错）；
    * 说话人绑的主体是**主体名**：按名字认回本镜主体；认不到就**降级**成未绑主体
      说话人（保留 `name`、清空 `subject`）并在报告里记一条——
      跨机主体名不同是常态，不该阻断导入；
    * 台词时间必须落在本镜时长内：越界直接报错（与 `prompt_rows` 同一口径）。
    """

    raw = group.get("dialogue")
    if not isinstance(raw, Mapping):
        return None

    # 本镜主体名 → 主体名（规范化后匹配：`女主角` 与 `女主角 ` 认成同一个）。
    local_names: dict[str, str] = {}
    for subject in shot.get("subjects") or []:
        if not isinstance(subject, Mapping):
            continue
        name = str(subject.get("name") or "").strip()
        key = alias_key(name)
        if name and key and key not in local_names:
            local_names[key] = name

    speakers: list[dict[str, Any]] = []
    for order, speaker in enumerate(raw.get("speakers") or [], start=1):
        if not isinstance(speaker, Mapping):
            continue
        speaker_name = str(speaker.get("name") or "").strip()
        subject_name = str(speaker.get("subject") or "").strip()
        bound = ""
        if subject_name:
            matched = local_names.get(alias_key(subject_name), "")
            if matched:
                bound = matched
            else:
                report["skipped"].append(
                    f"镜头{index}：第 {order} 位说话人绑的主体「{subject_name}」"
                    "在本镜找不到同名主体，已按未绑主体处理"
                )
        label = f"第 {order} 位说话人"
        if speaker_name:
            label += f"「{speaker_name}」"
        lines: list[dict[str, Any]] = []
        for line_order, line in enumerate(speaker.get("lines") or [], start=1):
            if not isinstance(line, Mapping):
                continue
            start = _seconds(line.get("start"))
            end = _seconds(line.get("end"))
            start = 0.0 if start is None else start
            _check_time_window(
                index,
                f"{label}的第 {line_order} 句台词",
                start,
                end,
                duration,
            )
            lines.append(
                {
                    "start": round(start, 3),
                    "end": None if end is None else round(end, 3),
                    "text": str(line.get("text") or ""),
                    "kind": str(line.get("kind") or "dialogue"),
                }
            )
        speakers.append(
            {
                "name": speaker_name,
                "subject": bound,
                "voice": str(speaker.get("voice") or ""),
                "emotion": str(speaker.get("emotion") or ""),
                "lines": lines,
            }
        )
    return {
        "enabled": bool(raw.get("enabled")),
        "language": str(raw.get("language") or "Auto"),
        "lip_sync": str(raw.get("lip_sync") or ""),
        "continuity": str(raw.get("continuity") or ""),
        "speakers": speakers,
    }


def _import_visible_text(
    group: Mapping[str, Any],
    index: int,
    duration: float,
    report: dict[str, Any],
) -> list[dict[str, Any]]:
    """从导演包读回「画面可见文字」。

    老包没有这个键 → 空列表（零迁移）。`text` 为空的条目**丢弃**并在报告里
    记一条——空的可见文字没有意义（官方要求用英文双引号包住真实可见的字）。
    """

    raw = group.get("visible_text")
    if not isinstance(raw, (list, tuple)):
        return []
    items: list[dict[str, Any]] = []
    for order, entry in enumerate(raw, start=1):
        if not isinstance(entry, Mapping):
            continue
        text = str(entry.get("text") or "")
        if not text.strip():
            report["skipped"].append(
                f"镜头{index}：第 {order} 条画面可见文字是空的，已丢弃"
            )
            continue
        start = _seconds(entry.get("start"))
        end = _seconds(entry.get("end"))
        start = 0.0 if start is None else start
        _check_time_window(index, f"第 {order} 条画面可见文字", start, end, duration)
        items.append(
            {
                "start": round(start, 3),
                "end": None if end is None else round(end, 3),
                "text": text,
                "context": str(entry.get("context") or ""),
            }
        )
    return items


def _import_inline_blocks(
    group: Mapping[str, Any],
    shot: Mapping[str, Any],
    index: int,
    duration: float,
    report: dict[str, Any],
    pool: Any = (),
) -> list[dict[str, Any]]:
    """从导演包读回内联块参数。

    块的**正文**在 `prompt_rows` 里（带定界符，原样带走）；这里只带参数。

    * 说话人绑的主体按**主体名**认回本镜主体（认不到就降级 + 报告一条）；
    * 音色来源存的是**参考声音的别名**：本机没有同名素材就清空（报告一条），
      不阻断导入 —— 音色只是锦上添花，认不回来就退回人工描述的音色；
    * 时间只是参考（块在正文里的位置才是真的）：越界夹回本镜时长，不报错。
    """

    raw = group.get("inline_blocks")
    if not isinstance(raw, (list, tuple)):
        return []
    local_names: dict[str, str] = {}
    for subject in shot.get("subjects") or []:
        if not isinstance(subject, Mapping):
            continue
        name = str(subject.get("name") or "").strip()
        key = alias_key(name)
        if name and key and key not in local_names:
            local_names[key] = name
    audio_aliases = {
        alias_key(str(entry.get("alias") or ""))
        for entry in (pool or ())
        if isinstance(entry, Mapping) and str(entry.get("kind") or "") == "audio"
    }

    def clamp(value: Any) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        return min(max(number, 0.0), max(0.0, float(duration)))

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        block_id = str(entry.get("id") or "").strip()
        if not block_id or block_id in seen:
            continue
        seen.add(block_id)
        subject_name = str(entry.get("speaker") or "").strip()
        bound = ""
        if subject_name:
            matched = local_names.get(alias_key(subject_name), "")
            if matched:
                bound = matched
            else:
                report["skipped"].append(
                    f"镜头{index}：台词块「{block_id}」绑的主体「{subject_name}」"
                    "在本镜找不到同名主体，已按未绑主体处理"
                )
        timbre = str(entry.get("timbre_audio") or "").strip()
        if timbre and alias_key(timbre) not in audio_aliases:
            report["skipped"].append(
                f"镜头{index}：台词块「{block_id}」的音色来源「{timbre}」"
                "在本机找不到同名参考声音，已清空"
            )
            timbre = ""
        kind = str(entry.get("kind") or "dialogue")
        start = clamp(entry.get("start"))
        raw_end = entry.get("end")
        # end 留空＝还没定，跟「早于开始」不是一回事：前者按开始时间对齐、不报警。
        end = start if raw_end in (None, "") else clamp(raw_end)
        if end < start:
            # 块的时间只是参考（真位置在正文里）：夹平并把这件事说出来，
            # 不阻断导入——否则一个负数时长就能挡掉整个包。
            report["skipped"].append(
                f"镜头{index}：台词块「{block_id}」的结束时间早于开始时间，已按开始时间夹平"
            )
            end = start
        items.append(
            {
                "id": block_id,
                "kind": "visible_text" if kind == "visible_text" else "dialogue",
                "speaker": bound,
                "speaker_name": str(entry.get("speaker_name") or ""),
                "kind_line": str(entry.get("kind_line") or "dialogue"),
                "language": str(entry.get("language") or "Auto"),
                "voice": str(entry.get("voice") or ""),
                "emotion": str(entry.get("emotion") or ""),
                "timbre_audio": timbre,
                "lip_sync": str(entry.get("lip_sync") or ""),
                "continuity": str(entry.get("continuity") or ""),
                "start": start,
                "end": end,
                "context": str(entry.get("context") or ""),
            }
        )
    return items


def _import_visual_markers(
    group: Mapping[str, Any],
    index: int,
    material_map: Mapping[str, str],
    report: dict[str, Any],
) -> dict[str, str]:
    """从导演包读回「视觉保留四档」覆盖。

    键是**源素材 id**：按 `material_map` 换成本机新分配的池 id。
    值不在官方四档内 → 清空（照音频 `audio_markers` 的既有做法）。
    """

    raw = group.get("visual_markers")
    if not isinstance(raw, Mapping):
        return {}
    markers: dict[str, str] = {}
    for key, value in raw.items():
        marker = normalise_retention_marker(value, "visual")
        if not marker:
            continue
        source_id = str(key or "").strip()
        if not source_id:
            continue
        pool_id = material_map.get(source_id, "")
        if not pool_id:
            report["skipped"].append(
                f"镜头{index}：视觉保留标记引用的素材「{source_id}」"
                "不在本镜的参考素材里，已丢弃"
            )
            continue
        markers[pool_id] = marker
    return markers


# --------------------------------------------------------------------------- #
# 导出
# --------------------------------------------------------------------------- #
def format_continuity_conflicts(conflicts: Sequence[Mapping[str, Any]]) -> str:
    """把「镜头模式 × 衔接方式」的冲突列表排成给人看的一段话。

    每条写清：镜头号、镜头模式、生效衔接方式、根因（在本镜还是在全局），
    以及可以改成哪几档。
    """

    lines: list[str] = []
    for item in conflicts:
        root = "全局衔接方式" if str(item.get("root")) == "global" else "本镜的衔接方式"
        mode = str(item.get("mode") or "")
        lines.append(
            f"镜头{int(item.get("index") or 0)}：镜头模式「{mode_label(mode)}」({mode}) "
            f" 与 生效衔接方式「{item.get("continuity")}」冲突（根因：{root}）"
        )
        candidates = [str(name) for name in (item.get("candidates") or [])]
        if candidates:
            lines.append("    可以改成：" + " / ".join(candidates))
    return "\n".join(lines)


def export_pack(state: Mapping[str, Any], project_name: str = "") -> tuple[bytes, dict[str, Any]]:
    """把当前项目导出成导演包（ZIP 字节流）。

    素材实体直接从 input 目录里读出来写进包里；文件缺失的素材不写进包，
    并在报告的 ``missing`` 里列出来。

    **导出前先拦冲突**：包是往外送的，冲突的包流出去 → 对方导入后才发现问题，
    双方返工、还容易互相甩钲。在自己这一侧拦住最省事。
    """

    parsed = parse_control_desk_state(state)
    conflicts = continuity_conflicts(parsed)
    if conflicts:
        raise ValueError(
            f"项目里有 {len(conflicts)} 处「镜头模式 × 衔接方式」冲突，导出已拦下：\n"
            + format_continuity_conflicts(conflicts)
            + "\n请把每个冲突镜头的两项中的一项改掉后再导出。"
        )
    plan = resolve_control_desk_plan(parsed)
    # 未命名项目不再兜底成「未命名项目」：那样会在磁盘上造出一个
    # 没有主人的目录。现在保持空名（素材落到公共根目录），
    # 界面那边会在未命名时直接拦下导出。
    project = project_name or str((parsed.get("project") or {}).get("name") or "")
    globals_block = dict(parsed.get("globals") or {})
    model_files = dict(globals_block.get("model_files") or {})

    pool = {entry["id"]: entry for entry in normalise_material_pool((parsed.get("materials") or {}).get("pool"))}
    input_dir = materials.input_root()

    groups: list[dict[str, Any]] = []
    manifest_materials: list[dict[str, Any]] = []
    missing: list[str] = []
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:

        def write_json(name: str, payload: Any) -> None:
            archive.writestr(name, _json_bytes(payload))

        for entry in plan["shots"]:
            index = int(entry["index"])
            group_name = f"asset_groups/{index:02d}"
            shot = parsed["shots"][index - 1]
            config = entry.get("config") or {}

            # 提示词＝真正送进模型的那一份（与运行期同一条代码路径）。
            prompt_text = ""
            sections: dict[str, str] = {}
            try:
                preview = preview_shot_prompt(parsed, index)
                prompt_text = str(preview.get("prompt") or "")
                sections = split_prompt_sections(prompt_text)
            except (ValueError, KeyError) as error:
                missing.append(f"镜头{index}的提示词算不出来：{error}")

            group_files: list[dict[str, Any]] = []
            counters = {"image": 0, "video": 0, "audio": 0}
            prefixes = {"image": "Picture", "video": "Video", "audio": "Voice"}

            references = entry.get("references") or {}
            for group in ("images", "videos", "audios"):
                for item in references.get(group) or []:
                    kind = {"images": "image", "videos": "video", "audios": "audio"}[group]
                    pool_entry = pool.get(item.get("pool_id"))
                    if pool_entry is None:
                        continue
                    source = os.path.join(input_dir, *str(pool_entry["filename"]).replace("\\", "/").split("/"))
                    if not os.path.isfile(source):
                        missing.append(f"素材文件缺失：{pool_entry['filename']}")
                        continue
                    counters[kind] += 1
                    name = f"{prefixes[kind]}{counters[kind]}{_extension(pool_entry['filename'])}"
                    target = f"{group_name}/{name}"
                    with open(source, "rb") as handle:
                        archive.writestr(target, handle.read())
                    group_files.append(
                        {
                            "material": pool_entry["id"],
                            "kind": kind,
                            "file": target,
                            "alias": pool_entry["alias"],
                            "role": item.get("role") or ROLE_NONE,
                        }
                    )
                    manifest_materials.append(
                        {
                            "id": pool_entry["id"],
                            "kind": kind,
                            "file": target,
                            "alias": pool_entry["alias"],
                        }
                    )

            group = {
                "id": str(shot.get("id") or f"g{index:02d}"),
                "title": str(shot.get("title") or f"镜头{index}"),
                "index": index,
                "mode": str(entry.get("mode") or "Ref2VA"),
                "duration_seconds": float(config.get("duration_seconds") or 0.0),
                "prompt": {key: sections.get(key, "") for key in SECTION_KEYS},
                "prompt_raw": prompt_text,
                "prompt_rows": _export_prompt_rows(shot),
                "subjects": _export_subjects(shot),
                # 台词与画面文字：只导本镜自己的（不含全局）。
                "dialogue": _export_dialogue(shot),
                "visible_text": _export_visible_text(shot),
                # 内联块参数：正文在 prompt_rows 里（带定界符），这里只带参数。
                "inline_blocks": _export_inline_blocks(shot),
                # 视觉保留四档：键是素材池 id（与 references[].material 同一个命名空间）。
                "visual_markers": _export_visual_markers(shot),
                "camera": {
                    "shot_size": str((shot.get("camera") or {}).get("shot_size") or "自动/未指定"),
                    "movement": str((shot.get("camera") or {}).get("movement") or "自动/未指定"),
                    "speed": str((shot.get("camera") or {}).get("speed") or "自动/未指定"),
                    "motion_strength": str((shot.get("camera") or {}).get("motion_strength") or "自动/未指定"),
                    "movement_focus": str((shot.get("camera") or {}).get("movement_focus") or ""),
                    # N 宫格只对多参镜生效，但它属于「镜头设定」，往返必须带上。
                    "n_grid": str((shot.get("camera") or {}).get("n_grid") or "不使用N宫格"),
                    "grid_order": str(
                        (shot.get("camera") or {}).get("grid_order") or "从左到右、从上到下"
                    ),
                },
                "continuity": _export_continuity(shot),
                # 逐镜覆盖的生成参数（只写非 None 的项）。
                "production": _export_production(shot),
                # 「额外导演要求」：拼进 Director note，必须跟着包走。
                "advanced_supplement": str(shot.get("advanced_supplement") or ""),
                "audio_mode": str((shot.get("production") or {}).get("audio_mode") or ""),
                "references": group_files,
                # 首/尾帧：文件名 + 素材 id + 包内实体（实体一起打进包）。
                "keyframes": _export_keyframes(
                    shot, entry, pool, input_dir, group_name, archive, missing
                ),
                "timeline": {
                    "start": 0,
                    "length": int(config.get("duration_seconds") or 0) * 24,
                    "frame_count": int(config.get("duration_seconds") or 0) * 24,
                    "frame_rate": 24,
                },
                "loras": [
                    {
                        "name": str(config.get("turbo_lora") or ""),
                        "strength": 1.0,
                        "active": bool(config.get("turbo_lora")),
                    }
                ],
                "negative": str(shot.get("negative") or ""),
                "sound": {
                    "environment": str((shot.get("sound") or {}).get("environment") or ""),
                    "music": str((shot.get("sound") or {}).get("music") or ""),
                    # 「使用原声」用哪一路 ＋ 逐路音频保留四档（空串＝按角色自动）。
                    "source_audio": str((shot.get("sound") or {}).get("source_audio") or ""),
                    "audio_markers": list((shot.get("sound") or {}).get("audio_markers") or []),
                },
                "director_draft": str(shot.get("director_draft") or ""),
            }
            write_json(f"{group_name}/group.json", group)
            groups.append(group)

        timeline = {
            "schema": TIMELINE_SCHEMA,
            "project": {"name": project},
            "shots": [
                {
                    "index": group["index"],
                    "id": group["id"],
                    "title": group["title"],
                    "mode": group["mode"],
                    "duration_seconds": group["duration_seconds"],
                    "start": group["timeline"]["start"],
                    "length": group["timeline"]["length"],
                }
                for group in groups
            ],
        }
        write_json("timeline.json", timeline)
        write_json(
            "shared_params/shared_params.json",
            {
                "prompt_text": str(globals_block.get("prompt_text") or ""),
                "aspect_ratio": globals_block.get("aspect_ratio"),
                "resolution": globals_block.get("resolution"),
                "duration_seconds": globals_block.get("duration_seconds"),
                "steps": globals_block.get("steps"),
                "seed": globals_block.get("seed"),
                "scheduler": globals_block.get("scheduler"),
                "gpu_profile": globals_block.get("gpu_profile"),
                "mute": bool(globals_block.get("mute")),
                "audio_mode": str(globals_block.get("audio_mode") or ""),
                "continuity_mode": str(globals_block.get("continuity_mode") or ""),
                "context_frames": globals_block.get("context_frames"),
                "context_mode": str(globals_block.get("context_mode") or ""),
                "context_redraw": globals_block.get("context_redraw"),
                "keep_tail": bool(globals_block.get("keep_tail", False)),
                "reference_prev": bool(globals_block.get("reference_prev", True)),
                "second_pass_mode": globals_block.get("second_pass_mode"),
                "second_pass": globals_block.get("second_pass"),
            },
        )
        write_json(
            "pack.json",
            {
                "format": PACK_FORMAT,
                "formatVersion": PACK_VERSION,
                "schema": PACK_SCHEMA,
                "productVersion": str(parsed.get("product_version") or "4.0"),
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "project": {"name": project},
                "globals": {
                    "aspect_ratio": globals_block.get("aspect_ratio"),
                    "resolution": globals_block.get("resolution"),
                    "duration_seconds": globals_block.get("duration_seconds"),
                    "steps": globals_block.get("steps"),
                    "seed": globals_block.get("seed"),
                    "scheduler": globals_block.get("scheduler"),
                    "gpu_profile": globals_block.get("gpu_profile"),
                    "mute": bool(globals_block.get("mute")),
                    "audio_mode": str(globals_block.get("audio_mode") or ""),
                    "continuity_mode": str(globals_block.get("continuity_mode") or ""),
                    "context_frames": globals_block.get("context_frames"),
                    "context_mode": str(globals_block.get("context_mode") or ""),
                    "context_redraw": globals_block.get("context_redraw"),
                    "keep_tail": bool(globals_block.get("keep_tail", False)),
                    "reference_prev": bool(globals_block.get("reference_prev", True)),
                    "second_pass_mode": globals_block.get("second_pass_mode"),
                    "second_pass": globals_block.get("second_pass"),
                    "turbo": {
                        "ref2va": str(model_files.get("lora_ref2va") or ""),
                        "fl2va": str(model_files.get("lora_fl2va") or ""),
                    },
                    "prompt_text": str(globals_block.get("prompt_text") or ""),
                },
                "materials": manifest_materials,
            },
        )

    return buffer.getvalue(), {
        "ok": True,
        "project": project,
        "shots": len(groups),
        "materials": len(manifest_materials),
        "missing": missing,
    }


# --------------------------------------------------------------------------- #
# 导入
# --------------------------------------------------------------------------- #
def _blank_report() -> dict[str, Any]:
    return {
        "ok": True,
        "added_shots": 0,
        # 更新（同一个包重复导入）与新增分开记：以前更新也记进 added_shots，
        # 报告会把「覆盖了 3 镜」说成「新增 3 镜」。
        "updated_shots": 0,
        "added_materials": 0,
        "missing": [],
        "skipped": [],
        "dropped_sections": [],
        "globals_kept": True,
        # 导入后「镜头模式 × 衔接方式」冲突：导入不拦（照常完成），逐条列出来给用户改。
        "conflicts": [],
        # 全局提示词单独落位：包里带了公共提示词就写，没带就保持原样。
        "global_prompt": {"applied": False, "source": "", "chars": 0, "note": ""},
        "format": "",
        "project": "",
        # 素材实际复制进哪个项目文件夹（素材库按项目隔离，见 _import_target_project）。
        "material_project": "",
        "material_project_adopted": False,
        # 给用户看的一句话：素材落到哪儿、为什么不是包里的那个项目名。
        "material_note": "",
    }


def _import_target_project(
    base_state: Mapping[str, Any],
    pack_project: str,
) -> tuple[str, bool]:
    """导入的素材该落进哪个项目文件夹，返回 ``(项目名, 是否采用了包名)``。

    素材库只列**当前项目文件夹**里的素材，所以包里的参考素材必须复制进
    「当前项目」——不是包里的项目名。以前按包名落盘：文件确实写进了 input，
    但落在另一个项目名下，工作台的素材库里一条都看不到，看起来就像"没有复制"。

    当前项目还没命名（空壳状态）时，才采用包里的项目名，并把项目名一起写上，
    让状态、目录、素材库三处指向同一个文件夹。
    """

    current = str((base_state.get("project") or {}).get("name") or "").strip()
    if current:
        return current, False
    return str(pack_project or "").strip(), True


def _next_pool_id(pool: Sequence[Mapping[str, Any]]) -> str:
    used = {str(entry.get("id") or "") for entry in pool}
    index = len(used) + 1
    while f"m{index}" in used:
        index += 1
    return f"m{index}"


def _media_alias(filename: str, fallback: str = "") -> str:
    stem = Path(str(filename or "")).stem.strip()
    return stem.lstrip("@").strip() or fallback or "素材"


def _find_pool_by_filename(pool: Sequence[Mapping[str, Any]], filename: str) -> str:
    target = str(filename or "").replace("\\", "/")
    for entry in pool:
        if str(entry.get("filename") or "").replace("\\", "/") == target:
            return str(entry.get("id") or "")
    return ""


def _resolve_material_ref(
    ref: str,
    pool: Sequence[Mapping[str, Any]],
    reference: Mapping[str, Any] | None = None,
) -> str:
    """把一个素材引用（池 id / 文件名 / 文件名主干 / 别名）解析成池 id。"""

    needle = str(ref or "").strip()
    if not needle:
        return ""
    for entry in pool:
        if str(entry.get("id")) == needle:
            return str(entry.get("id"))
    for entry in pool:
        if str(entry.get("filename") or "") == needle:
            return str(entry.get("id"))
    for entry in pool:
        if Path(str(entry.get("filename") or "")).stem == needle:
            return str(entry.get("id"))
    for entry in pool:
        if str(entry.get("alias") or "") == needle:
            return str(entry.get("id"))
    if reference:
        file_name = str(reference.get("pool_material_file") or reference.get("file") or "")
        base = Path(file_name).name
        stem = Path(base).stem
        for entry in pool:
            if Path(str(entry.get("filename") or "")).name == base:
                return str(entry.get("id"))
        for entry in pool:
            if Path(str(entry.get("filename") or "")).stem == stem:
                return str(entry.get("id"))
    return ""


def _bind_material_to_shot(
    shot: dict[str, Any],
    pool_id: str,
    kind: str,
) -> bool:
    """把素材绑到镜头的空闲素材位并启用（按类型）。"""

    group = {"image": "images", "video": "videos", "audio": "audios"}[kind]
    slots = shot["assets"].get(group) or []
    for slot in slots:
        if slot.get("pool_id") == pool_id:
            slot["enabled"] = True
            return True
    for slot in slots:
        if not slot.get("pool_id"):
            slot["pool_id"] = pool_id
            slot["enabled"] = True
            return True
    return False


def _apply_usage(
    shot: dict[str, Any],
    usage: Mapping[str, Sequence[str]],
    pool_by_id: Mapping[str, Mapping[str, Any]],
    order: Sequence[str] = (),
) -> None:
    """把三个用途桶写进镜头，并把对应素材绑进素材位。

    ``order`` 是**绑定顺序**：公共素材必须排在前面。工作台按素材位顺序重编
    ``<Picture N>``，公共素材占住前几位，重编出来的编号才和导演包里的原始
    编号对得上。
    """

    usage_block = {"character": [], "background": [], "ambient": []}
    ordered: list[str] = []
    for pool_id in list(order):
        if pool_id not in ordered:
            ordered.append(pool_id)
    for bucket in ("character", "background", "ambient"):
        for pool_id in usage.get(bucket) or []:
            if pool_id not in ordered:
                ordered.append(pool_id)
    for pool_id in ordered:
        entry = pool_by_id.get(pool_id)
        if entry is None:
            continue
        for bucket in ("character", "background", "ambient"):
            if pool_id in usage.get(bucket) or []:
                if pool_id not in usage_block[bucket]:
                    usage_block[bucket].append(pool_id)
                break
        _bind_material_to_shot(shot, pool_id, str(entry.get("kind") or "image"))
    shot["usage"] = usage_block


def _import_production(
    source: Any,
    index: int,
    report: dict[str, Any] | None,
) -> dict[str, Any]:
    """读包里的逐镜生成参数覆盖，**逐项**容错。

    这些项彼此独立：某一项写歪只丢这一项、记进报告的 ``skipped``，
    不能让整包导入失败（以前一处写错整包报错，接收方连镜头都看不到）。
    """

    result: dict[str, Any] = {}
    if not isinstance(source, Mapping):
        return result

    def drop(key: str, value: Any, reason: str = "取值不合法") -> None:
        if report is not None:
            report["skipped"].append(
                f"镜头{index}：production.{key} 的「{value}」{reason}，已忽略"
            )

    for key in PRODUCTION_EXPORT_KEYS:
        if key not in source:
            continue
        value = source.get(key)
        if value is None or value == "":
            continue
        if key == "duration_seconds":
            try:
                result[key] = float(value)
            except (TypeError, ValueError):
                drop(key, value)
            continue
        if key == "seed":
            try:
                result[key] = int(value)
            except (TypeError, ValueError):
                drop(key, value, "不是整数")
            continue
        if key == "mute":
            result[key] = bool(value)
            continue
        if key == "second_pass_mode":
            text = str(value).strip()
            if text in SECOND_PASS_MODES:
                result[key] = text
            else:
                drop(key, value, "不在 " + " / ".join(SECOND_PASS_MODES) + " 里")
            continue
        if key == "steps":
            try:
                number = int(value)
            except (TypeError, ValueError):
                drop(key, value, "不是整数")
                continue
            if number in STEPS:
                result[key] = number
            else:
                drop(key, value, "不在 " + " / ".join(str(item) for item in STEPS) + " 里")
            continue
        allowed = {
            "aspect_ratio": tuple(ASPECT_RATIOS),
            "resolution": RESOLUTIONS,
            "scheduler": SCHEDULER_LABELS,
            "reference_quality": REFERENCE_QUALITIES,
            "audio_mode": AUDIO_MODES,
        }.get(key)
        text = str(value)
        if allowed is None or text in allowed:
            result[key] = text
        else:
            drop(key, value, "不在 " + " / ".join(str(item) for item in allowed) + " 里")
    return result


def _bind_keyframes(
    shot: dict[str, Any],
    group: Mapping[str, Any],
    media_reader,
    project: str,
    pool: list[dict[str, Any]],
    report: dict[str, Any],
    index: int,
) -> None:
    """把包里的首/尾帧图片落池，并绑到本镜的 ``assets.first_frame/last_frame``。

    老包只有文件名、没有实体（``*_file`` 为空）：这种情况不绑，
    由导入后的校验提示用户自己补图——不能假装绑上了。
    """

    keyframes = group.get("keyframes")
    if not isinstance(keyframes, Mapping):
        return
    assets = shot.setdefault("assets", {})
    for key, (_, label) in FRAME_EXPORT_KEYS.items():
        file_name = str(keyframes.get(f"{key}_file") or "").strip()
        if not file_name:
            continue
        data = media_reader(file_name)
        if data is None:
            report["missing"].append(f"镜头{index}：{label}实体缺失：{file_name}")
            continue
        filename = materials.import_bytes_into_input_dir(data, Path(file_name).name, project)
        pool_id = _find_pool_by_filename(pool, filename)
        if not pool_id:
            pool_id = _next_pool_id(pool)
            pool.append(
                {
                    "id": pool_id,
                    "kind": "image",
                    "filename": filename,
                    "alias": str(keyframes.get(key) or "") or _media_alias(filename),
                    "duration_seconds": 0.0,
                    "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            report["added_materials"] += 1
        assets[key] = {"pool_id": pool_id, "enabled": True}


def _local_output_available(filename: str) -> bool:
    """本机成片账本里有没有这个文件、且文件真实存在。

    导入端用来判断「包里指定的续镜基准」能不能在本机认回。账本不可用时
    一律返回 True —— 那是账本坏了，不该因此把整包导入标成失败，
    建图期还有最后一层兜底。
    """

    try:
        from . import control_desk_outputs as outputs
        from .control_desk_continuity import resolve_output_video_path
    except Exception:  # noqa: BLE001
        return True
    try:
        records = outputs.recent_outputs()
    except Exception:  # noqa: BLE001
        return True
    for record in records:
        if str(record.get("filename") or "") != filename:
            continue
        try:
            resolve_output_video_path(record.get("path"))
        except ValueError:
            continue
        return True
    return False


def _shot_from_group(
    group: Mapping[str, Any],
    index: int,
    usage: Mapping[str, Sequence[str]],
    prompt: Mapping[str, str],
    raw_prompt: str,
    shot_prompt_text: str | None = None,
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按一份导演稿建镜头。

    ``shot_prompt_text`` 给了就用它（第三方导演包把这一镜的各段拼好了）；
    没给就只取「详细描述」这一段（自产包的老行为，不动）。
    """

    shot = default_control_desk_state()["shots"][0]
    shot = dict(shot)
    shot["id"] = str(group.get("id") or f"shot-{index}")
    shot["title"] = str(group.get("title") or f"镜头{index}")
    shot["mode"] = str(group.get("mode") or "Ref2VA")
    prompt_rows = _import_prompt_rows(group)
    if prompt_rows:
        # 有分行提示词：以行为准。提示词框里的纯文本按行拼出来，
        # 两边保持一致，导入后再编辑不会跳。
        shot["prompt_rows"] = prompt_rows
        shot["prompt_text"] = "\n".join(row["text"] for row in prompt_rows).strip()
    else:
        shot["prompt_text"] = (
            detailed_to_prompt_text(str(shot_prompt_text))
            if shot_prompt_text is not None
            else detailed_to_prompt_text(str(prompt.get("detailed_description") or ""))
        )
    shot["negative"] = str(group.get("negative") or shot["negative"])
    # 导演稿原文优先取包里的 ``director_draft``：那是用户写的那一份。
    # ``prompt_raw`` 是**编译后**的提示词，只在老包没有 draft 时兜底——
    # 以前一律用 prompt_raw，往返一次用户的原始稿就被替换掉了。
    draft = str(group.get("director_draft") or "").strip()
    shot["director_draft"] = draft or str(raw_prompt or "")
    # 「额外导演要求」：进 Director note，往返必须带上。
    shot["advanced_supplement"] = str(group.get("advanced_supplement") or "")
    sound = group.get("sound") if isinstance(group.get("sound"), Mapping) else {}
    # 直接交给状态层的归一化：值域校验（原声轨 1–3、保留标记限四档）只写一遍。
    shot["sound"] = normalise_sound_block(
        {
            "environment": str(sound.get("environment") or prompt.get("overall_soundscape") or ""),
            "music": str(sound.get("music") or prompt.get("non_diegetic_music") or ""),
            "source_audio": sound.get("source_audio"),
            "audio_markers": sound.get("audio_markers"),
        }
    )
    duration = group.get("duration_seconds")
    if duration in (None, ""):
        duration = group.get("durationSec")
    try:
        shot["production"]["duration_seconds"] = float(duration) if duration else None
    except (TypeError, ValueError):
        shot["production"]["duration_seconds"] = None
    # 逐镜覆盖的生成参数（步数 / 种子 / 分辨率 / 策略 / 参考质量 / 静音）。
    # 顶层 duration_seconds 优先，production.duration_seconds 只作第三方兜底。
    overrides = _import_production(group.get("production"), index, report)
    overrides.pop("duration_seconds", None)
    shot["production"] = {**dict(shot.get("production") or {}), **overrides}
    # 镜头设定：景别/运镜/运镜幅度/镜头速度/运镜焦点 五个都跟着包走。
    # 先过官方词表迁移：别人用旧版导出的包（环绕运镜 / 轻微）也能正确落位，
    # 不会被 _coerce_camera_choice 静默清成「自动/未指定」。
    camera = group.get("camera") if isinstance(group.get("camera"), Mapping) else {}
    migrated = migrate_camera_choices(camera)
    # 宫格两项是新增键：老包没有 → 保持默认；写了但不认识 → 回落默认（不拦导入，
    # 因为宫格只影响提示词排版，拦下来代价太大）。
    n_grid = str(camera.get("n_grid") or "").strip()
    grid_order = str(camera.get("grid_order") or "").strip()
    shot["camera"] = {
        **dict(shot.get("camera") or {}),
        "shot_size": migrated["shot_size"],
        "movement": migrated["movement"],
        "speed": migrated["speed"],
        "motion_strength": migrated["motion_strength"],
        "movement_focus": str(camera.get("movement_focus") or ""),
        "n_grid": n_grid if n_grid in N_GRID_CHOICES else N_GRID_CHOICES[0],
        "grid_order": grid_order if grid_order in GRID_ORDER_CHOICES else GRID_ORDER_CHOICES[0],
    }
    # 衔接方式与段间引导参数
    continuity = group.get("continuity") if isinstance(group.get("continuity"), Mapping) else {}
    if continuity:
        shot["continuity"] = {
            **dict(shot.get("continuity") or {}),
            **{key: value for key, value in continuity.items() if key in shot.get("continuity", {})},
        }
    # 续镜基准：包里只带文件名与 Take 号（路径跨机器必然失效）。
    # 本机账本里认不回这个文件 → 清空并记一条，避免「以为选了、其实接的是别的」。
    prev_output = (shot.get("continuity") or {}).get("prev_output")
    if isinstance(prev_output, Mapping):
        filename = str(prev_output.get("filename") or "").strip()
        if filename and not _local_output_available(filename):
            shot["continuity"]["prev_output"] = None
            if report is not None:
                report["skipped"].append(
                    f"镜头{index}：续镜基准 {filename} 在本机找不到，已改为「自动（最新）」"
                )
    # 逐镜声音模式（空＝跟随全局）
    audio_mode = str(group.get("audio_mode") or "")
    if audio_mode:
        shot["production"] = {**dict(shot.get("production") or {}), "audio_mode": audio_mode}
    # 素材微调：键是**源项目**的素材 id，导入时再换成本机新分配的池 id。
    tweaks = group.get("usage_tweaks")
    shot["usage_tweaks"] = (
        {
            str(key): str(value)
            for key, value in tweaks.items()
            if str(key or "").strip() and str(value or "").strip()
        }
        if isinstance(tweaks, Mapping)
        else {}
    )
    shot["usage"] = {"character": [], "background": [], "ambient": []}
    shot["_pending_usage"] = {key: list(value) for key, value in usage.items()}
    return shot


def _is_pristine_default_shots(state: Mapping[str, Any]) -> bool:
    """当前状态是不是「一个都没动过的默认空壳」。

    是的话，导入导演包时直接用它替换这个占位镜头，而不是多留一个空镜头。
    """

    shots = list(state.get("shots") or [])
    if len(shots) != 1:
        return False
    shot = shots[0]
    if str(shot.get("id") or "") != "shot-1":
        return False
    if str(shot.get("prompt_text") or "").strip():
        return False
    if str(shot.get("title") or "") not in ("", "镜头1"):
        return False
    if str(shot.get("director_draft") or "").strip():
        return False
    assets = shot.get("assets") or {}
    for group in ("images", "videos", "audios"):
        for slot in assets.get(group) or []:
            if slot.get("enabled") or slot.get("pool_id"):
                return False
    for key in ("first_frame", "last_frame"):
        slot = assets.get(key) or {}
        if slot.get("enabled") or slot.get("pool_id"):
            return False
    return True


def _free_shot_id(taken: set[str], preferred: str) -> str:
    """给导入的镜头找一个不撞车的 id。"""

    candidate = str(preferred or "").strip()
    if candidate and candidate not in taken:
        return candidate
    index = 1
    while f"shot-{index}" in taken:
        index += 1
    return f"shot-{index}"


def _merge_state(
    base_state: Mapping[str, Any],
    shots: list[dict[str, Any]],
    pool: list[dict[str, Any]],
    globals_patch: Mapping[str, Any],
    overwrite_globals: bool,
    report: dict[str, Any],
) -> dict[str, Any]:
    """把导入结果合并进当前状态。

    合并规则：

    * 当前状态还是「默认空壳」→ 导入的镜头直接顶替它，导入完就是这些镜头；
    * 当前项目已经有内容 → 导入的镜头**追加**在后面，绝不覆盖用户自己的镜头
      （除非是同一个导演包重复导入，那次按更新处理）；
    * 全局参数默认不动，只有显式要求覆盖时才写；
    * **全局提示词走独立通道**：包里带了公共提示词就写进全局提示词框，
      与 ``overwrite_globals`` 无关（确认框里承诺「保持不变」的是分辨率、
      步数、种子、Turbo 权重，提示词不在其中）。
    """

    result = json.loads(json.dumps(base_state, ensure_ascii=False))
    pristine = _is_pristine_default_shots(base_state)
    existing_shots = [] if pristine else list(result.get("shots") or [])
    by_id = {str(shot.get("id") or ""): index for index, shot in enumerate(existing_shots)}
    # 判重的第二把钥匙：导演稿原文。首次导入到非空项目时 shot id 会被改成
    # shot-2，第二次再导同一个包就「同名对不上」了——只认 id 会一路追加出
    # 一堆重复镜头。稿子原文跨次导入是稳定的，用它兜住这种情况。
    by_draft: dict[str, int] = {}
    for position, existing in enumerate(existing_shots):
        text = str(existing.get("director_draft") or "").strip()
        if text and text not in by_draft:
            by_draft[text] = position
    replaced: set[int] = set()
    taken = set(by_id)
    for shot in shots:
        usage = shot.pop("_pending_usage", None)
        order = shot.pop("_pending_order", None)
        shot_id = str(shot.get("id") or "")
        imported_draft = str(shot.get("director_draft") or "").strip()
        target: int | None = None
        # ① 同一个导演包重复导入：id 与稿子原文都对得上 → 更新。
        if shot_id in by_id:
            position = by_id[shot_id]
            existing_draft = str(existing_shots[position].get("director_draft") or "").strip()
            if existing_draft and existing_draft == imported_draft:
                target = position
        # ② id 被改过名，但稿子原文一字不差 → 仍按更新处理。
        if target is None and imported_draft:
            position = by_draft.get(imported_draft)
            if position is not None and position not in replaced:
                target = position
        if target is not None:
            shot["id"] = str(existing_shots[target].get("id") or shot_id)
            existing_shots[target] = shot
            replaced.add(target)
            report["updated_shots"] += 1
        else:
            shot["id"] = _free_shot_id(taken, shot_id)
            taken.add(str(shot["id"]))
            existing_shots.append(shot)
            report["added_shots"] += 1
            if imported_draft:
                by_draft.setdefault(imported_draft, len(existing_shots) - 1)
        if usage:
            # 绑定顺序：公共素材在前，组内素材按包里的原始编号往后。
            _apply_usage(shot, usage, {entry["id"]: entry for entry in pool}, order or ())
    result["shots"] = existing_shots
    result["materials"] = {"pool": pool}

    # 全局提示词走独立通道：包里带了公共提示词就写，没带就保持原样。
    prompt_text = str((globals_patch or {}).get("prompt_text") or "")
    if overwrite_globals:
        result["globals"] = {**(result.get("globals") or {}), **dict(globals_patch)}
        report["globals_kept"] = False
    elif prompt_text:
        result["globals"] = {**(result.get("globals") or {}), "prompt_text": prompt_text}
        report["globals_kept"] = True
    else:
        report["globals_kept"] = True
    # 二采设置随包的落位情况：只有覆盖全局时才写进本机状态；否则如实回报「保持本机」。
    second_pass_patch = {
        key: value
        for key, value in dict(globals_patch or {}).items()
        if key.startswith("second_pass") and value is not None
    }
    if overwrite_globals and second_pass_patch:
        report["second_pass"] = {"applied": True, "mode": second_pass_patch.get("second_pass_mode", "")}
        report["second_pass_note"] = "已随包带入（二采模式：{0}）".format(
            second_pass_patch.get("second_pass_mode") or "全局"
        )
    else:
        report["second_pass"] = None
    report["global_prompt"] = {
        "applied": bool(prompt_text),
        "source": str((globals_patch or {}).get("source") or ""),
        "chars": len(prompt_text),
        "note": str(
            (globals_patch or {}).get("note")
            or ("全局提示词已按包落位" if prompt_text else "包里没有公共提示词，全局提示词保持原样")
        ),
    }
    return result


def _import_groups(
    base_state: Mapping[str, Any],
    groups: Sequence[Mapping[str, Any]],
    media_reader,
    project: str,
    overwrite_globals: bool,
    report: dict[str, Any],
    globals_patch: Mapping[str, Any] | None = None,
    shared_entries: Sequence[Mapping[str, Any]] | None = None,
    shared_prompt_text: str = "",
) -> dict[str, Any]:
    """把一组导演稿落进状态。

    ``media_reader`` 接收包内相对路径，返回字节流；返回 ``None`` 表示包里没有这个文件。

    ``shared_entries`` 是第三方导演包的**公共素材**（角色三视图、世界观风格板）：
    它们已经落好盘，这里负责建池条目，并绑到**每一镜最前面**的素材位——工作台按
    素材位顺序重编 ``<Picture N>``，公共素材占前几位，重编出来的编号才和包里
    的原始编号对得上。

    ``shared_prompt_text`` 是公共提示词**原文**（带 ``<Picture N>``）：公共素材的用途
    按它推断，结论套用到每一镜。
    """

    state = json.loads(json.dumps(base_state, ensure_ascii=False))
    pool = normalise_material_pool((state.get("materials") or {}).get("pool"))
    shots: list[dict[str, Any]] = []
    patch: dict[str, Any] = dict(globals_patch or {})

    # ---- 公共素材：先进池，后面每一镜都绑在最前面 ----
    shared_pool_ids: list[str] = []
    shared_tokens: dict[str, str] = {}
    for entry in list(shared_entries or []):
        filename = str(entry.get("filename") or "")
        if not filename:
            continue
        kind = str(entry.get("kind") or "image")
        pool_id = _find_pool_by_filename(pool, filename)
        if not pool_id:
            pool_id = _next_pool_id(pool)
            pool.append(
                {
                    "id": pool_id,
                    "kind": kind,
                    "filename": filename,
                    "alias": str(entry.get("alias") or "") or _media_alias(filename),
                    "duration_seconds": 0.0,
                    "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            report["added_materials"] += 1
        shared_pool_ids.append(pool_id)
        token = _token_text(kind, int(entry.get("token") or 0))
        if token:
            shared_tokens[token] = pool_id

    # 公共素材的用途：按公共提示词原文判定，套用到每一镜。
    shared_usage: dict[str, list[str]] = {"character": [], "background": [], "ambient": []}
    if shared_prompt_text and shared_tokens:
        shared_usage = infer_usage_from_text(
            shared_prompt_text,
            {token: pid for token, pid in shared_tokens.items() if token.startswith("<Picture")},
            {token: pid for token, pid in shared_tokens.items() if token.startswith("<Audio")},
        )

    # 源项目的素材 id → 本机新分配的池 id。
    # **跨镜头共用**：包里每镜各存了一份素材文件，按源 id 认回来，
    # 同一份素材就不会被重复建池、重复写盘（否则素材库里多出一堆重复条目）。
    material_map: dict[str, str] = {}

    for index, group in enumerate(groups, start=1):
        raw_prompt = str(group.get("prompt_raw") or "")
        prompt_block = group.get("prompt") if isinstance(group.get("prompt"), Mapping) else {}
        if not prompt_block and raw_prompt:
            prompt_block = split_prompt_sections(raw_prompt)
        prompt = {
            key: str(prompt_block.get(key) or "")
            for key in SECTION_KEYS + ("character_scene_fusion", "scene_and_props")
        }

        # 导演台原文里的 ``<Picture N>`` 翻译成工作台的 ``@别名``；
        # 编号对不上的保持原样（宁可留原文，也不要指错素材）。
        alias_map = dict(group.get("alias_map") or {})
        if alias_map:
            for key in list(prompt):
                prompt[key] = _translate_picture_refs(prompt[key], alias_map)

        picture_tokens: dict[str, str] = {}
        audio_tokens: dict[str, str] = {}
        role_by_token: dict[str, str] = {}
        usage_block = group.get("usage") if isinstance(group.get("usage"), Mapping) else {}
        # 本镜的素材按包里的原始编号排序绑定。
        group_pool_ids: list[str] = []
        next_number = {"Picture": 0, "Video": 0, "Audio": 0}

        for reference in group.get("references") or []:
            kind = str(reference.get("kind") or _media_kind(reference.get("file") or ""))
            file_name = str(reference.get("file") or "")
            source_material = str(reference.get("material") or "")
            local_only = bool(reference.get("existing"))
            number = int(reference.get("token") or 0)

            # 这份素材在别的镜头已经落过池：直接复用那个条目，
            # 不再把包里的文件重新写一份到 input 目录。
            known_pool_id = material_map.get(source_material, "") if source_material else ""
            if known_pool_id and any(entry.get("id") == known_pool_id for entry in pool):
                pool_id = known_pool_id
            elif local_only:
                # 文件已经在本机 input 目录里（第三方 v5 时间轴引用的是文件名）：
                # 直接复用，不再复制一份。
                relative = file_name.replace("\\", "/")
                if not os.path.isfile(os.path.join(materials.input_root(), *relative.split("/"))):
                    report["missing"].append(f"素材文件不在本机 input 目录：{file_name}")
                    continue
                pool_id = _find_pool_by_filename(pool, relative)
                if not pool_id:
                    pool_id = _next_pool_id(pool)
                    pool.append(
                        {
                            "id": pool_id,
                            "kind": kind,
                            "filename": relative,
                            "alias": str(reference.get("alias") or "") or _media_alias(relative),
                            "duration_seconds": 0.0,
                            "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        }
                    )
                    report["added_materials"] += 1
            elif file_name:
                data = media_reader(file_name)
                if data is None:
                    report["missing"].append(f"素材实体缺失：{file_name}")
                    continue
                filename = materials.import_bytes_into_input_dir(data, Path(file_name).name, project)
                pool_id = _find_pool_by_filename(pool, filename)
                if not pool_id:
                    pool_id = _next_pool_id(pool)
                    pool.append(
                        {
                            "id": pool_id,
                            "kind": kind,
                            "filename": filename,
                            "alias": str(reference.get("alias") or "") or _media_alias(filename),
                            "duration_seconds": 0.0,
                            "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        }
                    )
                    report["added_materials"] += 1
            elif source_material:
                # 轻量导演稿只写素材 id 或文件名：本机素材池里要能对上才接得上。
                pool_id = _resolve_material_ref(source_material, pool, reference)
                if not pool_id:
                    report["missing"].append(f"素材不在本机素材池里：{source_material}")
                    continue
            else:
                continue

            if source_material:
                material_map[source_material] = pool_id
            if pool_id not in group_pool_ids:
                group_pool_ids.append(pool_id)
            # 标签沿用包里的原始编号；没有编号才按出现顺序兜底。
            label = _token_label(kind)
            token = _token_text(kind, number)
            if token:
                next_number[label] = max(next_number[label], number)
            else:
                next_number[label] += 1
                token = f"<{label} {next_number[label]}>"
            if kind == "audio":
                audio_tokens[token] = pool_id
            else:
                picture_tokens[token] = pool_id
            role_by_token[token] = str(reference.get("role") or ROLE_NONE)

        if usage_block:
            usage = _usage_from_roles(role_by_token, picture_tokens, audio_tokens)
            for bucket, values in (usage_block or {}).items():
                if bucket not in usage:
                    continue
                for source_id in values if isinstance(values, (list, tuple)) else []:
                    pool_id = material_map.get(str(source_id), str(source_id))
                    if pool_id and pool_id not in usage[bucket]:
                        usage[bucket].append(pool_id)
        else:
            usage = infer_usage_from_text(raw_prompt, picture_tokens, audio_tokens)
            if not group.get("public_sections_moved"):
                report["dropped_sections"].append(
                    f"镜头{index}：主体定义 / 摘要 / 保留分析三段已按用途重生成，原文保留在导演稿里"
                )

        # 公共素材的用途对每一镜都生效。
        merged_usage = {
            bucket: list(
                dict.fromkeys(list(shared_usage.get(bucket) or []) + list(usage.get(bucket) or []))
            )
            for bucket in ("character", "background", "ambient")
        }

        # 本镜提示词：第三方包把这一镜的各段都带过来；自产包维持老行为。
        if group.get("prompt_mode") == "full":
            skip = _PUBLIC_SECTION_KEYS if group.get("public_sections_moved") else ()
            shot_text = detailed_to_prompt_text(_join_sections(prompt, skip))
        else:
            shot_text = detailed_to_prompt_text(str(prompt.get("detailed_description") or ""))

        shot = _shot_from_group(
            group, index, merged_usage, prompt, raw_prompt, shot_text, report=report
        )
        # 主体清单：新包直接读；旧包按 usage / usage_tweaks 迁移成主体。
        shot["subjects"] = _import_subjects(
            group,
            usage_block,
            group.get("usage_tweaks") if isinstance(group.get("usage_tweaks"), Mapping) else {},
            material_map,
            {str(entry.get("id")): entry for entry in pool},
            index,
            report,
        )
        # 微调提示词：键是源项目的素材 id，要换成本机新分配的池 id。
        if shot.get("usage_tweaks"):
            shot["usage_tweaks"] = {
                material_map.get(str(source_id), str(source_id)): str(text)
                for source_id, text in shot["usage_tweaks"].items()
            }
        # 台词与画面文字：台词要按**主体名**认回本镜主体（认不到就降级 + 报告一条），
        # 时间越界直接报错（与 prompt_rows 同一口径）。
        duration = _group_duration(group)
        dialogue = _import_dialogue(group, shot, index, duration, report)
        if dialogue is not None:
            shot["dialogue"] = dialogue
        shot["visible_text"] = _import_visible_text(group, index, duration, report)
        # 内联块参数：正文随 prompt_rows 走，这里只带参数。
        shot["inline_blocks"] = _import_inline_blocks(group, shot, index, duration, report, pool)
        shot["visual_markers"] = _import_visual_markers(group, index, material_map, report)
        # 首/尾帧：图片实体随包走，这里落池并绑到本镜的首帧/尾帧槽位。
        _bind_keyframes(shot, group, media_reader, project, pool, report, index)
        # 绑定顺序：公共素材在前，组内素材按包里的原始编号往后。
        shot["_pending_order"] = list(shared_pool_ids) + list(group_pool_ids)
        shots.append(shot)
        # 新增/更新的计数在 _merge_state 里做：那里才知道这一镜是新增还是更新。

    return _merge_state(state, shots, pool, patch, overwrite_globals, report)


def _read_shared_prompt(archive: zipfile.ZipFile) -> tuple[str, str]:
    """读包里的公共提示词，返回 (正文, 来源)。

    自产包把全局提示词写在 ``shared_params/shared_params.json`` 的 ``prompt_text``；
    第三方导演台写在同一个文件的 ``prompt`` 里。两种键都认——导出侧写了，
    导入侧不读就等于白写，这是全局提示词落不了位的根因之一。
    """

    if "shared_params/shared_params.json" not in set(archive.namelist()):
        return "", ""
    try:
        payload = json.loads(archive.read("shared_params/shared_params.json").decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return "", ""
    if not isinstance(payload, Mapping):
        return "", ""
    text = str(payload.get("prompt_text") or payload.get("prompt") or "")
    return (text, "shared_params") if text else ("", "")


def _read_shared_second_pass(archive: zipfile.ZipFile) -> dict[str, Any]:
    """读 ``shared_params/shared_params.json`` 里的二采全局参数。

    与 ``pack.json`` 的 globals 互为兜底：包里给了合法档位/参数才写进 patch，
    旧包没有这两键时返回空字典，保持本机原样。
    """

    if "shared_params/shared_params.json" not in set(archive.namelist()):
        return {}
    try:
        payload = json.loads(archive.read("shared_params/shared_params.json").decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(payload, Mapping):
        return {}
    patch: dict[str, Any] = {}
    mode = payload.get("second_pass_mode")
    if isinstance(mode, str) and mode.strip() in SECOND_PASS_MODES:
        patch["second_pass_mode"] = mode.strip()
    second_pass = payload.get("second_pass")
    if isinstance(second_pass, Mapping):
        patch["second_pass"] = normalise_second_pass(second_pass)
    return patch


def _read_third_party_shared(archive: zipfile.ZipFile) -> dict[str, Any]:
    """读第三方导演包的公共层：公共提示词 + 公共参考素材。

    第三方导演台把「所有镜头共用」的那部分提示词放在
    ``shared_params/shared_params.json`` 的 ``prompt`` 里，公共参考图放在
    ``shared_params/`` 目录下——这与工作台的「全局提示词 + 全局参考素材」
    正好一一对应。
    """

    names = set(archive.namelist())
    prompt, _source = _read_shared_prompt(archive)
    enabled = False
    if "shared_params/shared_params.json" in names:
        try:
            payload = json.loads(archive.read("shared_params/shared_params.json").decode("utf-8"))
            enabled = bool(payload.get("commonEnabled")) if isinstance(payload, Mapping) else False
        except (ValueError, UnicodeDecodeError):
            enabled = False
    files = sorted(
        name
        for name in names
        if name.startswith("shared_params/")
        and not name.endswith(".json")
        and _safe_zip_name(name)
    )
    return {"enabled": enabled, "prompt": prompt, "files": files}


def _import_our_zip(
    archive: zipfile.ZipFile,
    base_state: Mapping[str, Any],
    overwrite_globals: bool,
    report: dict[str, Any],
) -> dict[str, Any]:
    manifest = json.loads(archive.read("pack.json").decode("utf-8"))
    project = str((manifest.get("project") or {}).get("name") or "导入项目")
    report["project"] = project
    report["format"] = PACK_FORMAT

    groups: list[dict[str, Any]] = []
    for name in archive.namelist():
        if not name.endswith("group.json"):
            continue
        groups.append(json.loads(archive.read(name).decode("utf-8")))
    groups.sort(key=lambda item: int(item.get("index") or 0))

    # 素材落进**当前项目**文件夹；当前项目还没命名时才采用包名（见 _import_target_project）。
    target_project, adopt_project = _import_target_project(base_state, project)
    report["material_project"] = target_project
    report["material_project_adopted"] = adopt_project
    if target_project and adopt_project:
        report["material_note"] = f"项目还没命名，已采用包里的项目名「{target_project}」"
    elif target_project and target_project != project:
        report["material_note"] = (
            f"素材已复制进当前项目「{target_project}」（包里的项目名是「{project}」）"
        )

    def reader(file_name: str) -> bytes | None:
        if not file_name or not _safe_zip_name(file_name):
            return None
        try:
            return archive.read(file_name)
        except KeyError:
            return None

    # 全局提示词：导出时写在 ``shared_params/shared_params.json`` 里，
    # ``pack.json`` 的 globals 是兜底。两者都读，导入侧才接得上自己导出的包。
    globals_block = manifest.get("globals") if isinstance(manifest.get("globals"), Mapping) else {}
    shared_prompt, shared_source = _read_shared_prompt(archive)
    if not shared_prompt:
        shared_prompt = str(globals_block.get("prompt_text") or "")
        shared_source = "pack.json" if shared_prompt else ""
    globals_patch: dict[str, Any] = _read_shared_second_pass(archive)
    if shared_prompt:
        globals_patch.update({
            "prompt_text": shared_prompt,
            "source": shared_source,
            "note": "全局提示词已按包落位",
        })

    state = _import_groups(
        base_state, groups, reader, target_project, overwrite_globals, report, globals_patch=globals_patch
    )
    if adopt_project and target_project:
        # 空壳状态下导入：项目名跟着包走，素材才和项目挂在同一个文件夹里。
        state["project"] = {**(state.get("project") or {}), "name": target_project}

    if globals_block and overwrite_globals:
        turbo = globals_block.get("turbo") if isinstance(globals_block.get("turbo"), Mapping) else {}
        # 全局参数落位：**包里给了才写，没给保持本机原样**。
        #
        # 这里补齐了以前漏掉的几项：全局衔接方式、段间引导参数、全局时长。
        # 它们以前不落位 →「跟随全局」的镜头到了接收端会落到**接收方自己的**
        # 全局档，镜头模式随即被静默改写，而且不报任何错（验收记录 §24.7）。
        patch: dict[str, Any] = {}
        for key in (
            "aspect_ratio",
            "resolution",
            "duration_seconds",
            "steps",
            "seed",
            "scheduler",
            "continuity_mode",
            "context_frames",
            "context_mode",
            "context_redraw",
            "keep_tail",
            "mute",
            "audio_mode",
            "second_pass_mode",
            "second_pass",
        ):
            value = globals_block.get(key)
            if value is None:
                continue
            if key == "continuity_mode":
                # 只认合法的衔接方式档位；空串或乱写不落位，保持本机原样。
                text = str(value).strip()
                if text not in CONTINUITY_MODES:
                    continue
                patch[key] = text
                continue
            if key == "second_pass_mode":
                # 只认合法的二采档位；空串或乱写不落位，保持本机原样。
                text = str(value).strip()
                if text not in SECOND_PASS_MODES:
                    continue
                patch[key] = text
                continue
            if key == "second_pass":
                # 逐项按契约归一；包里没给或类型不对时保持本机原样。
                if isinstance(value, Mapping):
                    patch[key] = normalise_second_pass(value)
                continue
            patch[key] = value
        # 全局提示词：`shared_params` 里的那份已经通过 `globals_patch` 落位了。
        # 这里**只在 `pack.json` 也带了 prompt_text 时**才覆盖——
        # 否则「覆盖全局」会把刚落位的全局提示词清空。
        prompt_text = str(globals_block.get("prompt_text") or "")
        if prompt_text:
            patch["prompt_text"] = prompt_text
        state["globals"].update(patch)
        model_files = dict(state["globals"].get("model_files") or {})
        if turbo.get("ref2va"):
            model_files["lora_ref2va"] = str(turbo["ref2va"])
        if turbo.get("fl2va"):
            model_files["lora_fl2va"] = str(turbo["fl2va"])
        state["globals"]["model_files"] = model_files
    return state


def _import_third_party_zip(
    archive: zipfile.ZipFile,
    base_state: Mapping[str, Any],
    overwrite_globals: bool,
    report: dict[str, Any],
) -> dict[str, Any]:
    manifest = json.loads(archive.read("pack.json").decode("utf-8"))
    report["format"] = THIRD_PARTY_FORMAT
    report["project"] = str((manifest.get("project") or {}).get("name") or "第三方导演包")
    project = report["project"]
    # 与自产包同一条口径：素材落进**当前项目**文件夹（素材库按项目隔离）。
    target_project, adopt_project = _import_target_project(base_state, project)
    report["material_project"] = target_project
    report["material_project_adopted"] = adopt_project
    if target_project and adopt_project:
        report["material_note"] = f"项目还没命名，已采用包里的项目名「{target_project}」"
    elif target_project and target_project != project:
        report["material_note"] = (
            f"素材已复制进当前项目「{target_project}」（包里的项目名是「{project}」）"
        )

    # ---- 公共层：公共提示词 + 公共参考素材 ----
    # 第三方导演台把「所有镜头共用」的那部分提示词放在 shared_params 里，
    # 公共参考图也放在 shared_params/ 下。导入时它们对应工作台的
    # 「全局提示词 + 全局参考素材」，不接上就等于整段丢失。
    shared = _read_third_party_shared(archive)
    shared_prompt = str(shared.get("prompt") or "")
    shared_files = list(shared.get("files") or [])
    shared_numbers = _scope_numbers(shared_files)
    shared_entries: list[dict[str, Any]] = []
    shared_alias_map: dict[str, str] = {}
    for path in shared_files:
        data = archive.read(path)
        filename = materials.import_bytes_into_input_dir(data, Path(path).name, target_project)
        kind = _media_kind(path)
        number = int(shared_numbers.get(path) or 0)
        # 「全局_」前缀：公共图的编号接着各组自己的图往后走，名字必须区分开。
        alias = f"全局_{Path(path).stem}"
        shared_entries.append({"kind": kind, "filename": filename, "alias": alias, "token": number})
        shared_alias_map[f"{_token_label(kind)} {number}"] = alias

    globals_patch: dict[str, Any] = {}
    if shared_prompt:
        globals_patch = {
            # 公共提示词里指向公共图的编号翻译成 @别名；
            # 指向组内图的编号保持原样（公共提示词所有镜头共用，没法逐镜翻译）。
            "prompt_text": _translate_picture_refs(shared_prompt, shared_alias_map),
            "source": "shared_params",
            "note": "全局提示词已按包落位",
        }
        report["dropped_sections"].append(
            "所有镜头共用的「主体定义 / 摘要 / 保留分析」三段已落进全局提示词"
        )

    groups: list[dict[str, Any]] = []
    for name in archive.namelist():
        if not name.endswith("group.json"):
            continue
        raw = json.loads(archive.read(name).decode("utf-8"))
        folder = name.rsplit("/", 1)[0]
        group_no = folder.rsplit("/", 1)[-1]
        files = sorted(
            item for item in archive.namelist() if item.startswith(f"{folder}/") and not item.endswith(".json")
        )
        numbers = _scope_numbers(files)
        # 按包里的原始编号排序：标签是按编号写的，顺序错了引用就全错。
        files.sort(key=lambda item: numbers.get(item, 0))
        raw_prompt = str(raw.get("prompt") or "")
        references: list[dict[str, Any]] = []
        alias_map = dict(shared_alias_map)
        for item in files:
            kind = _media_kind(item)
            number = int(numbers.get(item) or 0)
            # 组号前缀：不同组都叫 Picture1，撞名会让 @ 引用同时命中好几条素材。
            alias = f"镜{group_no}_{Path(item).stem}"
            references.append(
                {"kind": kind, "file": item, "alias": alias, "role": ROLE_NONE, "token": number}
            )
            alias_map[f"{_token_label(kind)} {number}"] = alias
        groups.append(
            {
                "id": str(raw.get("id") or ""),
                "title": f"镜头{len(groups) + 1}",
                "index": len(groups) + 1,
                "mode": "Ref2VA",
                "duration_seconds": raw.get("durationSec") or raw.get("duration_seconds") or 0,
                "prompt_raw": raw_prompt,
                "negative": str(raw.get("negativePrompt") or raw.get("negative") or ""),
                "references": references,
                "loras": raw.get("loras") or [],
                "alias_map": alias_map,
                # 第三方包的提示词是「导演台写好的成品稿」，各段都要带过来。
                "prompt_mode": "full",
                "public_sections_moved": bool(shared_prompt),
            }
        )

    def reader(file_name: str) -> bytes | None:
        if not file_name or not _safe_zip_name(file_name):
            return None
        try:
            return archive.read(file_name)
        except KeyError:
            return None

    state = _import_groups(
        base_state,
        groups,
        reader,
        target_project,
        overwrite_globals,
        report,
        globals_patch=globals_patch,
        shared_entries=shared_entries,
        shared_prompt_text=shared_prompt,
    )
    if adopt_project and target_project:
        state["project"] = {**(state.get("project") or {}), "name": target_project}
    return state


def _import_timeline(
    timeline: Mapping[str, Any],
    base_state: Mapping[str, Any],
    overwrite_globals: bool,
    report: dict[str, Any],
) -> dict[str, Any]:
    """第三方 v5 timeline：只有稿子与文件**名字**，没有实体。

    引用的文件必须已经在这台机器的 input 目录里，否则报告里列为缺失。
    """

    report["format"] = "third-party-v5-timeline"
    project = str((timeline.get("global") or {}).get("project") or "第三方时间轴")
    report["project"] = project
    segments = list(timeline.get("segments") or []) or list(timeline.get("shots") or [])
    state = json.loads(json.dumps(base_state, ensure_ascii=False))
    pool = normalise_material_pool((state.get("materials") or {}).get("pool"))
    input_dir = materials.input_root()

    groups: list[dict[str, Any]] = []
    for index, segment in enumerate(segments, start=1):
        references: list[dict[str, Any]] = []
        raw_refs = segment.get("refs") or []
        if raw_refs and isinstance(raw_refs[0], Mapping):
            names = [
                str(item.get("imageFile") or item.get("fileName") or "")
                for item in raw_refs
            ]
        else:
            names = [str(item) for item in raw_refs]
        for name in names:
            if not name:
                continue
            kind = _media_kind(name)
            relative = name.replace("\\", "/")
            if not os.path.isfile(os.path.join(input_dir, *relative.split("/"))):
                report["missing"].append(f"素材文件不在本机 input 目录：{name}")
                continue
            references.append(
                {
                    "kind": kind,
                    "file": relative,
                    "alias": _media_alias(name),
                    "role": ROLE_NONE,
                    "existing": True,
                }
            )
        for name in segment.get("refAudios") or []:
            if isinstance(name, Mapping):
                name = name.get("fileName") or name.get("audioFile") or ""
            name = str(name)
            if not name:
                continue
            relative = name.replace("\\", "/")
            if not os.path.isfile(os.path.join(input_dir, *relative.split("/"))):
                report["missing"].append(f"素材文件不在本机 input 目录：{name}")
                continue
            references.append(
                {"kind": "audio", "file": relative, "alias": _media_alias(name), "role": ROLE_NONE, "existing": True}
            )
        groups.append(
            {
                "id": str(segment.get("id") or f"seg{index:02d}"),
                "title": f"镜头{index}",
                "index": index,
                "mode": "Ref2VA",
                "duration_seconds": segment.get("durationSec") or 0,
                "prompt_raw": str(segment.get("prompt") or ""),
                "negative": str(segment.get("negativePrompt") or ""),
                "references": references,
            }
        )

    def reader(file_name: str) -> bytes | None:
        relative = str(file_name or "").replace("\\", "/")
        if not relative:
            return None
        path = os.path.join(input_dir, *relative.split("/"))
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as handle:
            return handle.read()

    return _import_groups(base_state, groups, reader, project, overwrite_globals, report)


def _import_lightweight(
    payload: Mapping[str, Any],
    base_state: Mapping[str, Any],
    overwrite_globals: bool,
    report: dict[str, Any],
) -> dict[str, Any]:
    """轻量导演稿：只有稿子，没有实体（SKILL 产出的那种）。

    稿子里的素材用**文件名 / 别名**指代，本机素材池里要有对应的素材才接得上；
    接不上的写进 ``missing``，不静默跳过。
    """

    report["format"] = str(payload.get("format") or PACK_FORMAT)
    project = str((payload.get("project") or {}).get("name") or "轻量导演稿")
    report["project"] = project
    pool = normalise_material_pool((base_state.get("materials") or {}).get("pool"))
    pack_materials = payload.get("materials") if isinstance(payload.get("materials"), list) else []
    by_pack_id = {
        str(item.get("id")): item for item in pack_materials if isinstance(item, Mapping)
    }

    groups: list[dict[str, Any]] = []
    raw_groups = payload.get("groups") or payload.get("shots") or []
    for index, group in enumerate(raw_groups, start=1):
        prompt_block = group.get("prompt") if isinstance(group.get("prompt"), Mapping) else {}
        raw_usage = group.get("usage") if isinstance(group.get("usage"), Mapping) else {}
        references: list[dict[str, Any]] = []
        seen: set[str] = set()
        resolved_usage: dict[str, list[str]] = {"character": [], "background": [], "ambient": []}
        for bucket, values in (raw_usage or {}).items():
            if bucket not in resolved_usage:
                continue
            for ref in values if isinstance(values, (list, tuple)) else []:
                ref_text = str(ref)
                material = by_pack_id.get(ref_text)
                alias = ""
                kind = "audio" if bucket == "ambient" else "image"
                file_name = ""
                if material:
                    alias = str(material.get("alias") or "")
                    file_name = str(material.get("file") or "")
                    kind = str(material.get("kind") or kind)
                # 先按**文件名**、再按**别名**去找本机素材，最后才按 id 兜底。
                # 包里的 id 是包内编号，本机池里可能恰好有同号的另一份素材，
                # 直接按 id 匹配会把用途标到错的素材上。
                candidates = [item for item in (file_name, alias) if item]
                candidates.append(ref_text)
                pool_id = ""
                for candidate in candidates:
                    pool_id = _resolve_material_ref(
                        candidate,
                        pool,
                        {"pool_material_file": file_name, "file": file_name},
                    )
                    if pool_id:
                        break
                if not pool_id:
                    report["missing"].append(f"素材不在本机素材池里：{ref_text}")
                    continue
                if pool_id not in resolved_usage[bucket]:
                    resolved_usage[bucket].append(pool_id)
                if pool_id in seen:
                    continue
                seen.add(pool_id)
                references.append(
                    {
                        "material": pool_id,
                        "kind": kind,
                        "file": "",
                        "alias": alias,
                        "role": {
                            "character": ROLE_CHARACTER,
                            "background": ROLE_BACKGROUND,
                            "ambient": ROLE_AMBIENT,
                        }.get(bucket, ROLE_NONE),
                    }
                )
        groups.append(
            {
                "id": str(group.get("id") or f"g{index:02d}"),
                "title": str(group.get("title") or f"镜头{index}"),
                "index": index,
                "mode": str(group.get("mode") or "Ref2VA"),
                "duration_seconds": group.get("duration_seconds") or 0,
                "prompt": {key: str((prompt_block or {}).get(key) or "") for key in SECTION_KEYS},
                "prompt_raw": str(group.get("prompt_raw") or ""),
                "usage": resolved_usage,
                "references": references,
                "negative": str(group.get("negative") or ""),
                "loras": group.get("loras") or [],
            }
        )
    return _import_groups(base_state, groups, lambda name: None, project, overwrite_globals, report)


def _finalise(state: Mapping[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """把导入结果再走一遍状态解析：保证拿到的就是一份合法状态。"""

    parsed = parse_control_desk_state(dict(state))
    return parsed


def _import_our_timeline(
    timeline: Mapping[str, Any],
    base_state: Mapping[str, Any],
    overwrite_globals: bool,
    report: dict[str, Any],
) -> dict[str, Any]:
    """自产 ``timeline.json``：只有镜头清单，没有导演稿。

    以前这种包会被当成第三方 v5 时间轴：项目名丢失、每镜提示词与素材全空，
    报告却写「导入成功」。现在按自己的清单建镜头骨架，并明确告诉用户缺稿。
    """

    shots = timeline.get("shots") if isinstance(timeline.get("shots"), list) else []
    payload = {
        "format": TIMELINE_SCHEMA,
        "project": {
            "name": str((timeline.get("project") or {}).get("name") or "导入项目")
        },
        "groups": [dict(item) for item in shots if isinstance(item, Mapping)],
        "materials": [],
    }
    state = _import_lightweight(payload, base_state, overwrite_globals, report)
    report["dropped_sections"].append(
        "这个包只有镜头清单（timeline.json），没有导演稿："
        "已按清单建好镜头骨架，提示词与参考素材需要自己补"
    )
    return state


def import_pack(
    payload: Any,
    state: Mapping[str, Any] | None = None,
    overwrite_globals: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """导入一个导演包，返回 (合并后的状态, 导入报告)。

    ``payload`` 可以是 ZIP 字节流，也可以是一份 JSON 字典（轻量导演稿或
    第三方时间轴）。
    """

    report = _blank_report()
    base = parse_control_desk_state(state if state is not None else default_control_desk_state())

    def _done(final_state: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """导入收尾：状态再解析一遍，并把冲突写进报告。

        导入**不拦**冲突：导演包多半是 AI 制的，对方对衔接方式的理解可能有偏差，
        拦下来等于什么都做不了。冲突逐条写进报告，界面据此弹「冲突处理窗口」，
        用户可以当场逐条改、也可以放行后自己在工作台里改。
        """

        parsed = _finalise(final_state, report)
        report["conflicts"] = continuity_conflicts(parsed)
        return parsed, report

    if isinstance(payload, (bytes, bytearray)):
        try:
            archive = zipfile.ZipFile(io.BytesIO(bytes(payload)))
        except zipfile.BadZipFile as error:
            raise ValueError(f"这不是有效的 ZIP 包：{error}") from error
        with archive:
            names = set(archive.namelist())
            if "pack.json" in names:
                manifest = json.loads(archive.read("pack.json").decode("utf-8"))
                fmt = str(manifest.get("format") or "")
                if fmt == PACK_FORMAT:
                    return _done(_import_our_zip(archive, base, overwrite_globals, report))
                if fmt == THIRD_PARTY_FORMAT:
                    return _done(_import_third_party_zip(archive, base, overwrite_globals, report))
                raise ValueError(f"不认识的导演包格式：{fmt or '（空）'}")
            if "timeline.json" in names:
                timeline = json.loads(archive.read("timeline.json").decode("utf-8"))
                # 自产时间轴有 schema 标记：它是「镜头清单」，不是第三方 v5 结构，
                # 走错分支会把项目名与每镜内容全丢掉。
                if str(timeline.get("schema") or "") == TIMELINE_SCHEMA:
                    return _done(_import_our_timeline(timeline, base, overwrite_globals, report))
                return _done(_import_timeline(timeline, base, overwrite_globals, report))
            raise ValueError("包里没有 pack.json，也不是一份时间轴")

    if isinstance(payload, Mapping):
        data = dict(payload)
        # 工作流 JSON：找 MiniMaxH3Director 节点里那段 version 5 的 JSON 字符串。
        if "nodes" in data and isinstance(data.get("nodes"), list):
            for node in data["nodes"]:
                for value in (node or {}).get("widgets_values") or []:
                    if not isinstance(value, str) or len(value) < 20:
                        continue
                    try:
                        inner = json.loads(value)
                    except (TypeError, ValueError):
                        continue
                    if isinstance(inner, Mapping) and str(inner.get("version")) == "5":
                        return _done(_import_timeline(inner, base, overwrite_globals, report))
            raise ValueError("这份工作流里没有找到 MiniMaxH3Director 的 v5 时间轴")
        if str(data.get("format") or "") in (PACK_FORMAT, PACK_SCHEMA):
            return _done(_import_lightweight(data, base, overwrite_globals, report))
        if str(data.get("schema") or "") == TIMELINE_SCHEMA:
            return _done(_import_our_timeline(data, base, overwrite_globals, report))
        if isinstance(data.get("segments"), list) and str(data.get("version")) == "5":
            return _done(_import_timeline(data, base, overwrite_globals, report))
        if isinstance(data.get("groups"), list) or isinstance(data.get("shots"), list):
            return _done(_import_lightweight(data, base, overwrite_globals, report))
        raise ValueError("不认识的导演稿格式")

    raise ValueError("导演包内容必须是 ZIP 字节流或 JSON 对象")


__all__ = [
    "PACK_FORMAT",
    "PACK_SCHEMA",
    "PACK_VERSION",
    "SECTION_KEYS",
    "THIRD_PARTY_FORMAT",
    "export_pack",
    "import_pack",
    "infer_usage_from_text",
    "split_prompt_sections",
]
