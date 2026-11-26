"""H3 全参考素材包的**唯一**构建入口。

界面预览（``control_desk_prompt``）与运行期（三个参考素材管理节点）过去各自
实现了一套「别名 → 编号 → 用途」的推导规则，结果是界面看到的提示词和真正
送进模型的提示词会差出好几处（别名规范化、槽位默认别名、音频别名、视频
原声、素材计数……）。

本模块把那条推导链抽成一个纯函数：``build_reference_pack``。
预览与运行期都调用它，所以「预览 = 实际」不再靠人工对齐，而是由构造保证。

参考包的 schema 与内核既有结构保持一致（``h3sd-h3/full-reference-pack-v1.0``），
这样已经写好的工作流不需要改连线。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


REFERENCE_PACK_SCHEMA = "h3sd-h3/full-reference-pack-v1.0"

# --------------------------------------------------------------------------- #
# 用途词表
# --------------------------------------------------------------------------- #
#: 参考素材**没有用途**（只占一个编号，供正文 @ 引用，不产生任何定义句）。
ROLE_NONE = ""
#: 上传节点里代表「没有用途」的下拉文案。
ROLE_NONE_LABEL = "（仅作参考）"


def role_from_label(value: Any) -> str:
    """把上传节点下拉里的文案翻译成内部用途值。"""

    text = str(value or "").strip()
    if not text or text == ROLE_NONE_LABEL:
        return ROLE_NONE
    return text

#: 出镜人物：会被定义成 ``<Subject N>``，保留标记 ``fully_preserved``。
ROLE_CHARACTER = "主角身份"
#: 参考背景：只占 ``<Picture N>``，保留标记 ``weak_reference``。
ROLE_BACKGROUND = "场景环境"
#: 参考背景声：只占 ``<Audio N>``，音频保留标记 ``weak_reference``。
ROLE_AMBIENT = "环境/背景声"

#: 图片上传节点可选的用途（空＝只作参考）。
IMAGE_ROLE_OPTIONS = (ROLE_NONE, ROLE_CHARACTER, ROLE_BACKGROUND)
#: 音频上传节点可选的用途（空＝只作参考）。
AUDIO_ROLE_OPTIONS = (ROLE_NONE, ROLE_AMBIENT)

#: 槽位默认别名：即使用户没有给别名，@主角身份 之类的名字也始终可用。
DEFAULT_IMAGE_ALIASES = (
    "@主角身份",
    "@配角对手",
    "@场景环境",
    "@服装造型",
    "@关键道具",
    "@表情状态",
    "@画风材质",
    "@光影色调",
    "@分镜图",
)

#: 官方规范里的两套保留标记。视觉与音频各四档，只有 ``weak_reference`` 共用。
VISUAL_RETENTION_MARKERS = (
    "fully_preserved",
    "partially_preserved",
    "attribute_transfer",
    "weak_reference",
)
AUDIO_RETENTION_MARKERS = (
    "fully_copy",
    "partially_copy",
    "reference",
    "weak_reference",
)

#: 用途 → 视觉保留标记与说明（英文：官方规范要求六段正文全英文）。
_ROLE_RETENTION = {
    ROLE_CHARACTER: (
        "fully_preserved",
        "retain facial identity, hairstyle, clothing and body proportions",
    ),
    "配角/对手": (
        "fully_preserved",
        "retain facial identity, hairstyle, clothing and body proportions",
    ),
    ROLE_BACKGROUND: (
        "weak_reference",
        "borrow the space, atmosphere and lighting only; do not lock a single frame composition",
    ),
    "服装造型": (
        "attribute_transfer",
        "transfer clothing, hairstyle and makeup traits to the matching character",
    ),
    "关键道具": (
        "fully_preserved",
        "retain the shape, material, colour and identifying details of the prop",
    ),
    "表情状态": (
        "attribute_transfer",
        "transfer expression, emotion and facial state without copying the reference identity",
    ),
    "画风材质": (
        "weak_reference",
        "borrow the art style, material and visual texture only",
    ),
    "光影色调": (
        "weak_reference",
        "borrow the light direction, colour relation and contrast only",
    ),
    "分镜图/N宫格": (
        "weak_reference",
        "borrow panel order, composition and shot planning; keep no grid borders in the final video",
    ),
}

#: 用途 → 音频保留标记与说明。
_AUDIO_RETENTION = {
    ROLE_AMBIENT: (
        "weak_reference",
        "keep the ambience category only; do not copy the original signal or words",
    ),
    "主角声线": (
        "reference",
        "use the timbre as a condition only; do not copy the original recording",
    ),
    "配角/对手声线": (
        "reference",
        "use the timbre as a condition only; do not copy the original recording",
    ),
    "旁白/第三角色声线": (
        "reference",
        "use the timbre as a condition only; do not copy the original recording",
    ),
}

#: 视频原声＝原样复用成片音轨，标记必须是 ``fully_copy``。
VIDEO_SOUNDTRACK_RETENTION = (
    "fully_copy",
    "reuse the original signal as the final soundtrack",
)

#: 视频用途 → 保留标记。
_VIDEO_RETENTION = {
    "动作与节奏": ("weak_reference", "reference the motion rhythm and time structure only"),
    "运镜与剪辑": ("weak_reference", "reference the camera movement and cutting rhythm only"),
    "人物动作": ("attribute_transfer", "transfer the motion only; do not copy identity"),
    "场景运动": ("weak_reference", "reference the environmental motion only"),
    "续镜参考": ("partially_preserved", "keep the time structure and shot relation for continuation"),
}

#: 别名规范化：把空格与标点换成下划线，与运行期 ``_filename_alias`` 一致。
_ALIAS_NOISE = re.compile(r"[\s，。；;：:！？!?,、<>\[\]{}()（）]+")


def alias_key(value: Any, fallback: str = "") -> str:
    """别名规范化（**不带** ``@`` 前缀）。

    规则只有一条：去前导 ``@`` → 去扩展名 → 空格与标点换成下划线 →
    去首尾下划线。

    这条规则必须**前端、后端、运行期三边一致**：运行期别名表决定提示词里的
    ``@名字`` 能不能换成 ``<Picture N>``，前端要是算出另一个名字，
    @引用就会静默失效——不报错，素材也不生效。

    与前端 ``web/h3sd_common.js`` 的 ``aliasKey`` 一一对应。
    """

    text = str(value or "").strip().lstrip("@").strip()
    if not text:
        return fallback
    # 取文件名主干：路径分隔符两种都认，免得在别的系统上算出另一个名字。
    text = text.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not text:
        return fallback
    stem = Path(text).stem.strip()
    stem = _ALIAS_NOISE.sub("_", stem).strip("_")
    return stem or fallback


def normalize_alias(value: Any, fallback: str = "") -> str:
    """把文件名或别名变成统一的 ``@名字``。

    规则只有一条，预览与运行期共用：取主干（去掉扩展名）、把空格与标点换成
    下划线、去掉首尾下划线、加 ``@`` 前缀。
    """

    key = alias_key(value)
    return f"@{key}" if key else fallback


def dedupe_alias(alias: str, used: set[str]) -> str:
    """重名时加序号（``@主角_2``），保证别名表里不会互相覆盖。"""

    candidate = alias
    suffix = 2
    while candidate in used:
        candidate = f"{alias}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def picture_retention_for(role: str) -> tuple[str, str]:
    """图片用途 → 视觉保留标记与英文说明。"""

    return _ROLE_RETENTION.get(
        str(role or ""),
        ("partially_preserved", f"keep only the features required by the {role or 'reference'} role"),
    )


def audio_retention_for(role: str, source: str = "standalone") -> tuple[str, str]:
    """音频用途 → 音频保留标记与英文说明。"""

    if source == "video_soundtrack":
        return VIDEO_SOUNDTRACK_RETENTION
    return _AUDIO_RETENTION.get(
        str(role or ""),
        ("reference", "use the audio as a condition only; do not copy the original recording"),
    )


def video_retention_for(role: str) -> tuple[str, str]:
    """视频用途 → 视觉保留标记与英文说明。"""

    return _VIDEO_RETENTION.get(
        str(role or ""),
        ("weak_reference", "reference the motion rhythm and time structure only"),
    )


def _item_role(item: Mapping[str, Any]) -> str:
    return str(item.get("role") or "").strip()


def _item_slot(item: Mapping[str, Any], fallback: int) -> int:
    try:
        slot = int(item.get("slot") or 0)
    except (TypeError, ValueError):
        slot = 0
    return slot if slot > 0 else fallback


def build_reference_pack(
    images: Sequence[Mapping[str, Any]] = (),
    videos: Sequence[Mapping[str, Any]] = (),
    audios: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """按统一规则构建 H3 全参考素材包。

    三类素材各自独立编号（``<Picture N>`` / ``<Video N>`` / ``<Audio N>``），
    与官方规范一致；未指定用途的素材只占编号，不产生任何定义句与保留句。
    """

    alias_to_token: dict[str, str] = {}
    token_to_alias: dict[str, str] = {}
    picture_roles: dict[str, str] = {}
    picture_retentions: dict[str, str] = {}
    video_roles: dict[str, str] = {}
    video_retentions: dict[str, str] = {}
    audio_roles: dict[str, str] = {}
    audio_retentions: dict[str, str] = {}
    audio_sources: dict[str, str] = {}
    audio_bindings: dict[str, str] = {}
    token_map: list[dict[str, Any]] = []
    used: set[str] = set()

    # ---- 图片：<Picture N>，并登记槽位默认别名 ----
    for index, item in enumerate(images or (), start=1):
        token = f"<Picture {index}>"
        slot = _item_slot(item, index)
        fallback = (
            DEFAULT_IMAGE_ALIASES[slot - 1]
            if 0 < slot <= len(DEFAULT_IMAGE_ALIASES)
            else f"@参考图{index}"
        )
        requested = str(item.get("alias") or "").strip() or str(item.get("filename") or "")
        alias = dedupe_alias(normalize_alias(requested, fallback), used)
        role = _item_role(item)
        marker, _detail = picture_retention_for(role)
        alias_to_token[alias] = token
        # 槽位默认别名始终可用（界面预览曾因此误报「@主角身份 没有对应素材」）。
        if fallback not in alias_to_token:
            alias_to_token[fallback] = token
        token_to_alias[token] = alias
        picture_roles[token] = role
        picture_retentions[token] = marker
        token_map.append(
            {
                "token": token,
                "kind": "参考图",
                "alias": alias,
                "filename": str(item.get("filename") or ""),
                "role": role,
                "slot": slot,
                "tweak": str(item.get("tweak") or "").strip(),
            }
        )

    # 运行期后续的别名去重要把图片的别名（含槽位默认别名）一起算进去。
    used = set(alias_to_token)

    # ---- 视频：<Video N>，原声另开一路 <Audio N> ----
    soundtrack_count = 0
    for index, item in enumerate(videos or (), start=1):
        token = f"<Video {index}>"
        requested = str(item.get("alias") or "").strip() or str(item.get("filename") or "")
        alias = dedupe_alias(normalize_alias(requested, f"@参考视频{index}"), used)
        role = _item_role(item) or "动作与节奏"
        marker, _detail = video_retention_for(role)
        alias_to_token[alias] = token
        token_to_alias[token] = alias
        video_roles[token] = role
        video_retentions[token] = marker
        token_map.append(
            {
                "token": token,
                "kind": "参考视频",
                "alias": alias,
                "filename": str(item.get("filename") or ""),
                "role": role,
                "slot": _item_slot(item, index),
                "include_audio": bool(item.get("include_audio")),
                "tweak": str(item.get("tweak") or "").strip(),
            }
        )
        if item.get("include_audio"):
            soundtrack_count += 1
            audio_token = f"<Audio {soundtrack_count}>"
            sound_alias = dedupe_alias(f"{alias}原声", used)
            alias_to_token[sound_alias] = audio_token
            token_to_alias[audio_token] = sound_alias
            audio_roles[audio_token] = f"{role}对应的视频原声"
            audio_retentions[audio_token] = VIDEO_SOUNDTRACK_RETENTION[0]
            audio_sources[audio_token] = "video_soundtrack"
            token_map.append(
                {
                    "token": audio_token,
                    "kind": "参考视频原声",
                    "alias": sound_alias,
                    "filename": str(item.get("filename") or ""),
                    "role": audio_roles[audio_token],
                    "slot": _item_slot(item, index),
                }
            )

    # ---- 独立参考声音：<Audio N> ----
    for index, item in enumerate(audios or (), start=1):
        slot = _item_slot(item, index)
        audio_token = f"<Audio {soundtrack_count + index}>"
        requested = str(item.get("alias") or "").strip()
        alias = dedupe_alias(
            normalize_alias(requested, f"@参考声音{slot}") if requested else f"@参考声音{slot}",
            used,
        )
        role = _item_role(item)
        marker, _detail = audio_retention_for(role, "standalone")
        alias_to_token[alias] = audio_token
        token_to_alias[audio_token] = alias
        audio_roles[audio_token] = role
        audio_retentions[audio_token] = marker
        audio_sources[audio_token] = "standalone"
        bound_alias = str(item.get("bound_alias") or "").strip()
        bound_token = alias_to_token.get(bound_alias, "")
        if bound_alias and bound_token.startswith("<Picture "):
            audio_bindings[audio_token] = bound_token
        token_map.append(
            {
                "token": audio_token,
                "kind": "参考声音",
                "alias": alias,
                "filename": str(item.get("filename") or ""),
                "role": role,
                "slot": slot,
                "tweak": str(item.get("tweak") or "").strip(),
            }
        )

    counts = {
        "pictures": len(picture_roles),
        "videos": len(video_roles),
        "audios": len(audio_roles),
    }
    # 「每个素材的微调提示词」：按 token 归档，随包一起走，
    # 预览与运行期因此拿到同一份微调文本。
    token_tweaks: dict[str, str] = {}
    for item in token_map:
        tweak = str(item.get("tweak") or "").strip()
        if tweak:
            token_tweaks[str(item.get("token") or "")] = tweak
    return {
        "schema": REFERENCE_PACK_SCHEMA,
        "alias_to_token": alias_to_token,
        "token_to_alias": token_to_alias,
        "picture_roles": picture_roles,
        "picture_retentions": picture_retentions,
        "video_roles": video_roles,
        "video_retentions": video_retentions,
        "audio_roles": audio_roles,
        "audio_retentions": audio_retentions,
        "audio_sources": audio_sources,
        "audio_bindings": audio_bindings,
        "token_tweaks": token_tweaks,
        "token_map": token_map,
        "counts": counts,
    }


def _display_name(alias: Any, token: str) -> str:
    text = str(alias or "").strip().lstrip("@").strip()
    return text or str(token or "")


__all__ = [
    "AUDIO_RETENTION_MARKERS",
    "AUDIO_ROLE_OPTIONS",
    "DEFAULT_IMAGE_ALIASES",
    "IMAGE_ROLE_OPTIONS",
    "REFERENCE_PACK_SCHEMA",
    "ROLE_AMBIENT",
    "ROLE_BACKGROUND",
    "ROLE_CHARACTER",
    "ROLE_NONE",
    "ROLE_NONE_LABEL",
    "VIDEO_SOUNDTRACK_RETENTION",
    "VISUAL_RETENTION_MARKERS",
    "alias_key",
    "audio_retention_for",
    "build_reference_pack",
    "dedupe_alias",
    "normalize_alias",
    "picture_retention_for",
    "role_from_label",
    "video_retention_for",
]
