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

try:
    from .h3_official_vocab import (
        VISUAL_RETENTION_DETAILS,
        VISUAL_RETENTION_MARKERS,
        normalise_subject_category,
        subject_retention_for,
    )
except ImportError:  # direct pure-module tests
    from h3_official_vocab import (  # type: ignore[no-redef]
        VISUAL_RETENTION_DETAILS,
        VISUAL_RETENTION_MARKERS,
        normalise_subject_category,
        subject_retention_for,
    )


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

#: 「使用原声」选择哪一路当音轨。值域与提示词里的编号对齐：
#:
#: - ``""``：自动（参考视频原声优先，其次第一路独立参考声音）
#: - ``"video:N"``：第 N 个**已启用参考视频**的原声（N 与 ``<Video N>`` 一致）
#: - ``"audio:N"``：第 N 路**已启用独立参考声音**（顺序即素材槽位顺序）
#:
#: 老版本存过 ``"1"/"2"/"3"``，含义是「第 N 路独立参考声音」，导入时迁移成 ``audio:N``。
SOURCE_AUDIO_KIND_VIDEO = "video"
SOURCE_AUDIO_KIND_AUDIO = "audio"
#: 参考视频与独立参考声音都是三路（节点上限），超出这个序号的取值直接丢弃。
MAX_SOURCE_AUDIO_INDEX = 3
_SOURCE_AUDIO_PATTERN = re.compile(r"^(video|audio):([1-9][0-9]*)$")


def parse_source_audio(value: Any) -> tuple[str, int] | None:
    """原声轨选择 → ``(kind, index)``；空/非法返回 ``None``。

    老值（纯数字）按「第 N 路独立参考声音」迁移，与旧界面的语义保持一致。
    这里只做**语法**校验；序号是否真的有那一路，由调用方按候选列表判断。
    """

    text = str(value or "").strip().lower()
    if not text:
        return None
    if text.isdigit():
        index = int(text)
        return (SOURCE_AUDIO_KIND_AUDIO, index) if index > 0 else None
    match = _SOURCE_AUDIO_PATTERN.match(text)
    if not match:
        return None
    return match.group(1), int(match.group(2))


def format_source_audio(kind: Any, index: Any) -> str:
    """``(kind, index)`` → 规范字符串；非法组合返回空串。"""

    label = str(kind or "").strip().lower()
    try:
        number = int(index)
    except (TypeError, ValueError):
        return ""
    if label not in (SOURCE_AUDIO_KIND_VIDEO, SOURCE_AUDIO_KIND_AUDIO) or number <= 0:
        return ""
    return f"{label}:{number}"


def normalise_source_audio(value: Any) -> str:
    """任意输入 → 规范值（``""`` / ``video:N`` / ``audio:N``）。

    序号超过三路（节点上限）时归空：存下来也选不到，不如让界面显示「自动」。
    """

    parsed = parse_source_audio(value)
    if not parsed or parsed[1] > MAX_SOURCE_AUDIO_INDEX:
        return ""
    return format_source_audio(*parsed)


def select_source_audio(
    selection: Any = "",
    video_positions: Sequence[int] = (),
    audio_positions: Sequence[int] = (),
) -> dict[str, Any]:
    """决定「使用原声」到底用哪一路 —— **预览与运行期共用的唯一规则**。

    - ``video_positions``：带原声的参考视频序号（按顺序，1 起，即 ``<Video N>`` 的 N）
    - ``audio_positions``：启用的独立参考声音序号（按顺序，1 起）

    返回：

    - ``kind`` / ``index``：选中那一路的类型与序号（空串 / 0＝没有可用原声）
    - ``position``：它在**同类候选**里的 0 基位置（取 pack key 与元信息用）
    - ``token_index``：提示词里 ``<Audio k>`` 的 k（视频原声排在独立声音之前）
    - ``requested`` / ``fallback`` / ``problem``：用于告警文案

    规则：显式指定且存在就用它；否则回退「第一个视频原声 → 第一路独立声音」。
    """

    videos = [int(item) for item in video_positions]
    audios = [int(item) for item in audio_positions]
    requested = normalise_source_audio(selection)
    parsed = parse_source_audio(requested)

    kind, index, position = "", 0, -1
    if parsed:
        want_kind, want_index = parsed
        if want_kind == SOURCE_AUDIO_KIND_VIDEO and want_index in videos:
            kind, index, position = SOURCE_AUDIO_KIND_VIDEO, want_index, videos.index(want_index)
        elif want_kind == SOURCE_AUDIO_KIND_AUDIO and want_index in audios:
            kind, index, position = SOURCE_AUDIO_KIND_AUDIO, want_index, audios.index(want_index)

    fallback = False
    if position < 0:
        fallback = bool(requested)
        if videos:
            kind, index, position = SOURCE_AUDIO_KIND_VIDEO, videos[0], 0
        elif audios:
            kind, index, position = SOURCE_AUDIO_KIND_AUDIO, audios[0], 0

    if position < 0:
        return {
            "requested": requested,
            "kind": "",
            "index": 0,
            "position": -1,
            "token_index": 0,
            "fallback": False,
            "problem": "none",
        }

    token_index = position + 1 if kind == SOURCE_AUDIO_KIND_VIDEO else len(videos) + position + 1
    return {
        "requested": requested,
        "kind": kind,
        "index": index,
        "position": position,
        "token_index": token_index,
        "fallback": fallback,
        "problem": "selected_missing" if fallback else "",
    }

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

#: 音频保留四档 → 写进 ``retention_analysis`` 的英文说明。
#:
#: 自动推导只用到 ``reference`` / ``weak_reference`` / ``fully_copy``；
#: ``partially_copy`` 只会出现在用户在「参考声音」里手动选了它的时候。
AUDIO_RETENTION_DETAILS: dict[str, str] = {
    "fully_copy": "reuse the original signal as the final soundtrack",
    "partially_copy": "reuse part of the original signal and regenerate the rest",
    "reference": "use the timbre as a condition only; do not copy the original recording",
    "weak_reference": "keep the ambience category only; do not copy the original signal or words",
}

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


def attach_subjects(
    pack: Mapping[str, Any],
    subjects: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """给参考包挂上主体表。

    主体是**逐镜**的：同一份素材在不同镜头里的 ``<Subject N>`` 编号可以不同。
    编号规则与官方一致——只有「有效主体」才占号：**有描述或有绑定图**。
    空主体（既没描述也没绑定图）在界面上还留着这一行，但不进提示词、不占号。

    绑定图的两种写法都认：

    * ``picture_tokens``：官方编号（运行期与预览共用这一份，一次算清）；
    * ``pool_ids``：素材池 id（预览侧拿得到池子里的图，按 pool_id 换编号）。
    """

    result = dict(pack or {})
    picture_token_by_pool = dict(result.get("picture_token_by_pool") or {})
    records: list[dict[str, Any]] = []
    alias_to_token: dict[str, str] = {}
    retentions: dict[str, str] = {}
    picture_subject: dict[str, str] = {}
    used_alias: set[str] = set()
    for item in subjects or ():
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        category = normalise_subject_category(item.get("category"))
        description = str(item.get("description") or "").strip()
        tokens: list[str] = []
        raw_tokens = item.get("picture_tokens")
        for raw_token in raw_tokens if isinstance(raw_tokens, (list, tuple)) else ():
            text = str(raw_token).strip()
            if text.startswith("<Picture ") and text not in tokens:
                tokens.append(text)
        if not tokens:
            raw_ids = item.get("pool_ids")
            for raw_id in raw_ids if isinstance(raw_ids, (list, tuple)) else ():
                token = picture_token_by_pool.get(str(raw_id).strip())
                if token and token not in tokens:
                    tokens.append(token)
        if not description and not tokens:
            continue
        index = len(records) + 1
        token = f"<Subject {index}>"
        alias = ""
        key = alias_key(name)
        if key:
            alias = dedupe_alias(f"@{key}", used_alias)
        marker, detail = subject_retention_for(category)
        # 主体也允许用户显式覆盖保留标记；覆盖后说明句要跟着标记走。
        stored = str(item.get("retention") or "").strip()
        if stored in VISUAL_RETENTION_MARKERS:
            marker = stored
            detail = VISUAL_RETENTION_DETAILS.get(marker, detail)
        records.append(
            {
                "token": token,
                "index": index,
                "id": str(item.get("id") or ""),
                "name": name,
                "alias": alias,
                "category": category,
                "description": description,
                "picture_tokens": list(tokens),
                "retention": marker,
                "retention_detail": detail,
            }
        )
        if alias:
            alias_to_token[alias] = token
        retentions[token] = marker
        # 一张图可以属多个主体（官方 §2.1）；说话人映射取第一个归属主体。
        for picture_token in tokens:
            picture_subject.setdefault(picture_token, token)
    result["subjects"] = records
    result["subject_alias_to_token"] = alias_to_token
    result["subject_retentions"] = retentions
    result["picture_subject"] = picture_subject
    return result


def build_reference_pack(
    images: Sequence[Mapping[str, Any]] = (),
    videos: Sequence[Mapping[str, Any]] = (),
    audios: Sequence[Mapping[str, Any]] = (),
    subjects: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """按统一规则构建 H3 全参考素材包。

    三类素材各自独立编号（``<Picture N>`` / ``<Video N>`` / ``<Audio N>``），
    与官方规范一致；未指定用途的素材只占编号，不产生任何定义句与保留句。
    """

    alias_to_token: dict[str, str] = {}
    token_to_alias: dict[str, str] = {}
    picture_roles: dict[str, str] = {}
    picture_retentions: dict[str, str] = {}
    # 「用户显式选过」的标记（区别于按用途自动推导出来的）。
    picture_retention_explicit: dict[str, bool] = {}
    picture_token_by_pool: dict[str, str] = {}
    video_roles: dict[str, str] = {}
    video_retentions: dict[str, str] = {}
    video_retention_explicit: dict[str, bool] = {}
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
        # 用户在「视觉保留」抽屉里显式选过保留标记：以用户为准
        # （空/非法＝按用途自动推导）。这是**用户覆盖**，与自动推导要分得开：
        # 未绑主体的图只有被显式覆盖时才写保留句（官方 §6.5 的例句里 <Picture N> 有保留行）。
        stored = str(item.get("retention") or "").strip()
        if stored in VISUAL_RETENTION_MARKERS:
            marker = stored
            picture_retention_explicit[token] = True
        alias_to_token[alias] = token
        # 槽位默认别名始终可用（界面预览曾因此误报「@主角身份 没有对应素材」）。
        if fallback not in alias_to_token:
            alias_to_token[fallback] = token
        # 素材池 id → <Picture N>：主体按 id 绑定参考图，靠这张表换成官方编号。
        pool_id = str(item.get("pool_id") or "").strip()
        if pool_id:
            picture_token_by_pool.setdefault(pool_id, token)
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
    # （这一行用来验证以 # 开头的锚点能不能正常替换）
    used = set(alias_to_token)

    # ---- 视频：<Video N>，原声另开一路 <Audio N> ----
    soundtrack_count = 0
    for index, item in enumerate(videos or (), start=1):
        token = f"<Video {index}>"
        requested = str(item.get("alias") or "").strip() or str(item.get("filename") or "")
        alias = dedupe_alias(normalize_alias(requested, f"@参考视频{index}"), used)
        role = _item_role(item) or "动作与节奏"
        marker, _detail = video_retention_for(role)
        # 同图片：用户在「视觉保留」抽屉里显式选过的档位以用户为准。
        stored = str(item.get("retention") or "").strip()
        if stored in VISUAL_RETENTION_MARKERS:
            marker = stored
            video_retention_explicit[token] = True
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
            # 「使用原声」选了别的路时，工作台会把这条标成 reference（不当最终音轨）。
            soundtrack_retention = str(item.get("audio_retention") or "").strip()
            audio_retentions[audio_token] = (
                soundtrack_retention
                if soundtrack_retention in AUDIO_RETENTION_MARKERS
                else VIDEO_SOUNDTRACK_RETENTION[0]
            )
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
        # 用户在「参考声音」里显式选过保留标记就以用户为准（空/非法＝按角色自动推导）。
        stored = str(item.get("retention") or "").strip()
        if stored in AUDIO_RETENTION_MARKERS:
            marker = stored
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
    pack = {
        "schema": REFERENCE_PACK_SCHEMA,
        "alias_to_token": alias_to_token,
        "token_to_alias": token_to_alias,
        "picture_roles": picture_roles,
        "picture_retentions": picture_retentions,
        "picture_retention_explicit": picture_retention_explicit,
        "video_roles": video_roles,
        "video_retentions": video_retentions,
        "video_retention_explicit": video_retention_explicit,
        "audio_roles": audio_roles,
        "audio_retentions": audio_retentions,
        "audio_sources": audio_sources,
        "audio_bindings": audio_bindings,
        "token_tweaks": token_tweaks,
        "token_map": token_map,
        "counts": counts,
        # 素材池 id → <Picture N>：主体按 id 绑定参考图时用。
        "picture_token_by_pool": picture_token_by_pool,
    }
    return attach_subjects(pack, subjects)


def _display_name(alias: Any, token: str) -> str:
    text = str(alias or "").strip().lstrip("@").strip()
    return text or str(token or "")


__all__ = [
    "AUDIO_RETENTION_MARKERS",
    "AUDIO_ROLE_OPTIONS",
    "DEFAULT_IMAGE_ALIASES",
    "IMAGE_ROLE_OPTIONS",
    "MAX_SOURCE_AUDIO_INDEX",
    "REFERENCE_PACK_SCHEMA",
    "ROLE_AMBIENT",
    "ROLE_BACKGROUND",
    "ROLE_CHARACTER",
    "ROLE_NONE",
    "ROLE_NONE_LABEL",
    "SOURCE_AUDIO_KIND_AUDIO",
    "SOURCE_AUDIO_KIND_VIDEO",
    "VIDEO_SOUNDTRACK_RETENTION",
    "VISUAL_RETENTION_MARKERS",
    "alias_key",
    "attach_subjects",
    "audio_retention_for",
    "build_reference_pack",
    "dedupe_alias",
    "format_source_audio",
    "normalise_source_audio",
    "normalize_alias",
    "parse_source_audio",
    "picture_retention_for",
    "role_from_label",
    "select_source_audio",
    "video_retention_for",
]
