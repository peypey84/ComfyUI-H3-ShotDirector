"""MiniMax H3 官方提示词语法的**唯一**词表层。

来源（2026-11-26 直连 HuggingFace 原文抓取，不是搜索快照）：

* 基础模式（T2VA / I2VA / FL2VA / L2VA）
  https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md
* 全参考模式（Ref2VA）
  https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md

**为什么要单独一个文件**：官方词表是硬约定（运镜、幅度、速度、切镜短语、
风格词、保留标记、Subject 四类），一旦官方更新，只需要改这一个文件，
前后端与内核不会各自抄一份而漂移。

**存储约定**：状态里一律存**英文官方词**（"Push In"、"with small amplitude"、
"at slow speed"、"live-action"），不用中文、不用自创 IR。中文只出现在 UI 标签层。

前端**不得**硬编码第二份词表副本，一律经后端接口取本模块的常量。
"""

from __future__ import annotations

import re
from typing import Any, Sequence

#: 词表来源 URL（写进文档与验收记录，便于日后核对官方是否更新）。
SOURCE_URLS = (
    "https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md",
    "https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md",
)
#: 抓取日期。
SOURCE_DATE = "2026-11-26"

# --------------------------------------------------------------------------- #
# 运镜：官方 20 个具体值
# --------------------------------------------------------------------------- #
CAMERA_MOTION_TYPES: dict[str, str] = {
    "Zoom In": "变焦推近（机身不动）",
    "Zoom Out": "变焦拉远（机身不动）",
    "Push In": "推近（机身前进）",
    "Pull Out": "拉远（机身后退）",
    "Pan Left": "左摇（原地水平摇）",
    "Pan Right": "右摇（原地水平摇）",
    "Truck Left": "左横移（机身平移）",
    "Truck Right": "右横移（机身平移）",
    "Tilt Up": "上摇（原地垂直摇）",
    "Tilt Down": "下摇（原地垂直摇）",
    "Pedestal Up": "升镜（整机上升）",
    "Pedestal Down": "降镜（整机下降）",
    "Arc Shot": "环绕（绕主体走弧线）",
    "Tracking Shot": "跟拍（跟随运动主体）",
    "Static Shot": "固定机位（机位与镜头都不动）",
    "Shake Slightly": "轻微晃动",
    "Shake Strongly": "剧烈晃动",
    "POV": "主观视角（主体视点）",
    "Roll Clockwise": "顺时针滚转",
    "Roll Counterclockwise": "逆时针滚转",
}

#: 官方词 → 自然句里的动词短语。官方原文要求运镜写成自然英文动作句，
#: 而不是把标签堆在句尾，所以这里必须给出动词形式。
CAMERA_MOTION_VERBS: dict[str, str] = {
    "Zoom In": "zooms in",
    "Zoom Out": "zooms out",
    "Push In": "pushes in",
    "Pull Out": "pulls out",
    "Pan Left": "pans left",
    "Pan Right": "pans right",
    "Truck Left": "trucks left",
    "Truck Right": "trucks right",
    "Tilt Up": "tilts up",
    "Tilt Down": "tilts down",
    "Pedestal Up": "pedestals up",
    "Pedestal Down": "pedestals down",
    "Arc Shot": "arcs around the subject",
    "Tracking Shot": "tracks the subject",
    "Static Shot": "holds a static shot",
    "Shake Slightly": "shakes slightly",
    "Shake Strongly": "shakes strongly",
    "POV": "adopts the subject's point of view",
    "Roll Clockwise": "rolls clockwise",
    "Roll Counterclockwise": "rolls counterclockwise",
}

#: 运镜幅度。官方只有 small / large 两档；medium 官方明说 usually omitted。
CAMERA_AMPLITUDES: dict[str, str] = {
    "with small amplitude": "小幅度",
    "with large amplitude": "大幅度",
}

#: 镜头速度。官方只有 slow / fast 两档；normal 官方明说 usually omitted。
CAMERA_SPEEDS: dict[str, str] = {
    "at slow speed": "慢速",
    "at fast speed": "快速",
}

#: 官方七种画面风格词。
STYLE_WORDS: dict[str, str] = {
    "Cinematic": "电影感",
    "live-action": "实拍",
    "2D-animated": "二维动画",
    "3D CG": "三维CG",
    "claymation": "黏土定格",
    "watercolor": "水彩",
    "vintage film": "胶片",
}

#: 切镜方式。官方普通切镜限定五种；cross-dissolve / fade / wipe 只有在
#: 用户明确要求时才可用，所以这里单列并由 UI 标注。
TRANSITION_TYPES: dict[str, str] = {
    "the camera cuts to": "硬切（相机切）",
    "the shot cuts to": "硬切（镜头切）",
    "the shot transitions to": "过渡",
    "the shot changes to": "切换",
    "the shot switches to": "转场",
}
#: 用户明确要求时才可用的非硬切转场。
EXPLICIT_TRANSITION_TYPES: dict[str, str] = {
    "cross-dissolve": "叠化（需明确要求）",
    "fade": "淡入淡出（需明确要求）",
    "wipe": "划像（需明确要求）",
}

#: 官方只允许的普通切镜短语。
OFFICIAL_CUT_PHRASES: tuple[str, ...] = tuple(TRANSITION_TYPES)

#: 景别 → 英文取景短语。官方没有词表，只说用自然语言描述取景范围，
#: 所以这里给的是「英文取景短语」而不是标签堆。
SHOT_SIZE_PHRASES: dict[str, str] = {
    "远景": "an extreme wide shot",
    "全景": "a wide shot",
    "中景": "a medium shot",
    "半身": "a medium close-up",
    "近景": "a close shot",
    "特写": "a close-up",
    "由远到近": "a wide shot that moves to a close-up",
    "由近到远": "a close-up that opens to a wide shot",
}

#: 跨切镜的音频连续性短语（官方四个）。
CONTINUITY_PHRASES: tuple[str, ...] = (
    "continues seamlessly across the cut",
    "continues uninterrupted into the next shot",
    "carries over from the previous shot",
    "remains audible across the transition",
)
#: 连续性短语的中文说明（UI 下拉用）。
CONTINUITY_LABELS: dict[str, str] = {
    "continues seamlessly across the cut": "无缝跨切镜延续",
    "continues uninterrupted into the next shot": "不间断延续到下一镜",
    "carries over from the previous shot": "从上一镜带过来",
    "remains audible across the transition": "转场期间持续可闻",
}

# --------------------------------------------------------------------------- #
# Subject：官方四类
# --------------------------------------------------------------------------- #
#: 官方 §2.1 列出的四类「可复用可见内容」。
SUBJECT_CATEGORIES: dict[str, str] = {
    "people_animals_objects": "人 / 动物 / 物",
    "scenes_backgrounds_environments": "场景 / 背景 / 环境",
    "clothing_props_interfaces_effects": "服装 / 道具 / 界面 / 效果",
    "styles_actions_expressions_poses": "风格 / 动作 / 表情 / 姿态",
}
#: 类别 → 定义句里的连接词。官方示例里场景类用 featuring，其余用 with。
SUBJECT_CATEGORY_CONNECTORS: dict[str, str] = {
    "people_animals_objects": "with",
    "scenes_backgrounds_environments": "featuring",
    "clothing_props_interfaces_effects": "with",
    "styles_actions_expressions_poses": "with",
}
#: 默认类别。
DEFAULT_SUBJECT_CATEGORY = "people_animals_objects"

#: 类目 → (身份短语回退值, 摘要角色短语)。
#:
#: **身份短语**是官方定义句里 "is the …" 后面那截。官方示例写的是具体名词短语
#: （the young blonde woman、the coffee-shop environment），但界面上主体名称
#: 由用户命名（可能是中文），所以名称为空时回退到这里的类目短语。
#:
#: **角色短语**写进 summary 段：<Subject N> supplies <角色短语> for this shot.
SUBJECT_CATEGORY_ENGLISH: dict[str, tuple[str, str]] = {
    "people_animals_objects": (
        "the character",
        "the character's identity and appearance",
    ),
    "scenes_backgrounds_environments": (
        "the environment",
        "the environment, layout and atmosphere",
    ),
    "clothing_props_interfaces_effects": (
        "the costume or prop",
        "the costume, prop and effect details",
    ),
    "styles_actions_expressions_poses": (
        "the style or pose",
        "the style, action and pose traits",
    ),
}

#: 类目 → (保留标记, 英文说明)。
#:
#: **这是项目口径，不是官方原文**：官方只要求「标记要与 subject_definitions 里
#: 定义的角色一致」，并没有按类固定（官方完整示例里环境主体也用 fully_preserved，
#: 因为它把砖墙、沙发、霓虹灯逐项列成了要保留的特征）。
#:
#: 这里按类固定，是为了让界面上「选一个类型」就能得到确定的保留关系。
SUBJECT_CATEGORY_RETENTION: dict[str, tuple[str, str]] = {
    "people_animals_objects": (
        "fully_preserved",
        "retain the identity, appearance and body proportions",
    ),
    "scenes_backgrounds_environments": (
        "weak_reference",
        "borrow the space, atmosphere and lighting only",
    ),
    "clothing_props_interfaces_effects": (
        "partially_preserved",
        "keep the shape, material and colour of the referenced items",
    ),
    "styles_actions_expressions_poses": (
        "attribute_transfer",
        "transfer style, action, expression or pose traits without copying identity",
    ),
}

#: Picture N 可以单独成条的六种官方情形。
FRAME_ANCHOR_ROLES: dict[str, str] = {
    "first_frame": "首帧",
    "keyframe": "关键帧",
    "last_frame": "末帧",
    "edited_keyframe": "编辑后关键帧",
    "composition_anchor": "构图锚点",
    "storyboard_reference": "分镜图参考",
}
#: 帧锚点在正文里的自然措辞（官方 §5.3 原文示例）。
FRAME_ANCHOR_PHRASES: dict[str, str] = {
    "first_frame": "the shot begins from",
    "keyframe": "the shot's keyframe corresponds to",
    "last_frame": "the shot ends on",
    "edited_keyframe": "the shot uses the edited keyframe",
    "composition_anchor": "the composition follows",
    "storyboard_reference": "the shot follows the storyboard reference",
}
#: 保留行里的角色注记（官方形态：Picture 2 (Shot 1 first frame): …）。
FRAME_ANCHOR_RETENTION_NOTES: dict[str, str] = {
    "first_frame": "first frame",
    "keyframe": "keyframe",
    "last_frame": "last frame",
    "edited_keyframe": "edited keyframe",
    "composition_anchor": "composition anchor",
    "storyboard_reference": "storyboard reference",
}

#: 官方六种任务类型（summary 段前缀枚举）。
TASK_TYPES: tuple[str, ...] = (
    "keyframe completion",
    "reference generation",
    "video editing",
    "video continuation",
    "audio reuse",
    "audio reference",
)

#: 官方保留标记。视觉与音频各四档，只有 weak_reference 共用。
VISUAL_RETENTION_MARKERS: tuple[str, ...] = (
    "fully_preserved",
    "partially_preserved",
    "attribute_transfer",
    "weak_reference",
)
AUDIO_RETENTION_MARKERS: tuple[str, ...] = (
    "fully_copy",
    "partially_copy",
    "reference",
    "weak_reference",
)
#: 保留标记的中文说明（UI 下拉用）。
RETENTION_LABELS: dict[str, str] = {
    "fully_preserved": "完全保留",
    "partially_preserved": "部分保留",
    "attribute_transfer": "特征迁移",
    "weak_reference": "弱参考",
    "fully_copy": "原样复用",
    "partially_copy": "部分复用",
    "reference": "仅作参考",
}

#: 视觉保留四档 → 写进 ``retention_analysis`` 的英文说明。
#:
#: 音频侧有 ``AUDIO_RETENTION_DETAILS``（在 ``h3_reference_pack``），
#: 视觉侧原先**缺**这一份：用户改了保留标记，说明句却还写着旧档的解释，
#: 两处自相矛盾（提示词不许撒谎）。补上这一份，说明句才能跟着标记走。
VISUAL_RETENTION_DETAILS: dict[str, str] = {
    "fully_preserved": "retain the identity, appearance and body proportions",
    "partially_preserved": "keep the shape, material and colour of the referenced items",
    "attribute_transfer": "transfer style, action, expression or pose traits without copying identity",
    "weak_reference": "borrow the space, atmosphere and lighting only",
}

#: 中文声线 → 英文「音色描述」（**项目口径**：官方没有给这张对照表，
#: 但官方要求「首次出现要给足识别信息：音高／音色／语速／口音」，
#: 所以界面上的中文档位必须能落到英文正文里）。
DIALOGUE_VOICE_PHRASES: dict[str, str] = {
    # 「自动匹配角色」＝不额外描述音色（由主体身份短语承担）。
    "自动匹配角色": "",
    "青年男声": "clear youthful male voice",
    "青年女声": "clear youthful female voice",
    "中年男声": "steady middle-aged male voice",
    "中年女声": "steady middle-aged female voice",
    "少年声": "soft adolescent voice",
    "少女声": "soft young-girl voice",
    "老年男声": "weathered elderly male voice",
    "老年女声": "weathered elderly female voice",
    "非人声线": "non-human vocal timbre",
}

#: 中文情绪／语气 → 英文语气形容词（项目口径，同上）。
DIALOGUE_EMOTION_PHRASES: dict[str, str] = {
    "自然": "",
    "冷静": "calm",
    "紧张": "tense",
    "愤怒": "angry",
    "悲伤": "sorrowful",
    "喜悦": "cheerful",
    "威严": "authoritative",
    "恐惧": "frightened",
    "低声耳语": "hushed",
}

#: 中文口音 → 英文口音描述（项目口径，同上）。
DIALOGUE_ACCENT_PHRASES: dict[str, str] = {
    "普通话": "with a standard Mandarin accent",
    "粤语": "with a Cantonese accent",
    "四川话": "with a Sichuan accent",
    "东北话": "with a Northeastern Mandarin accent",
    "英语": "with an English accent",
    "日语": "with a Japanese accent",
    "韩语": "with a Korean accent",
    "跟随台词自动判断": "",
}

#: 台词类型（官方 base §4.4「Speakers, Dialogue, and Singing」）。
DIALOGUE_KINDS: dict[str, str] = {
    "dialogue": "对白",
    "narration": "旁白",
    "lyric": "歌词",
}
#: 台词语言标签。Auto 表示按台词原文自动判定。
DIALOGUE_LANGUAGES: dict[str, str] = {
    "Auto": "跟随台词自动判断",
    "Chinese": "中文",
    "English": "英语",
    "Japanese": "日语",
    "Korean": "韩语",
}

# --------------------------------------------------------------------------- #
# 老值 → 官方词 的迁移表
# --------------------------------------------------------------------------- #
#: 旧运镜词 → (官方 motion_type, 官方 speed)。旧值不保留在下拉里，
#: 只在加载老工作流时自动映射（方案 §6.2）。
LEGACY_MOVEMENT_MAP: dict[str, tuple[str, str]] = {
    "固定机位": ("Static Shot", ""),
    "缓慢推近": ("Push In", "at slow speed"),
    "快速推近": ("Push In", "at fast speed"),
    "缓慢拉远": ("Pull Out", "at slow speed"),
    "横向跟拍": ("Tracking Shot", ""),
    "环绕运镜": ("Arc Shot", ""),
    "摇镜": ("Pan Right", ""),
    "俯冲运镜": ("Tilt Down", ""),
    "升降运镜": ("Pedestal Up", ""),
    "手持跟随": ("Tracking Shot", ""),
    "一镜到底": ("Tracking Shot", ""),
}
#: 旧自创英文 IR 值 → 官方 motion_type。
LEGACY_MOTION_IR_MAP: dict[str, str] = {
    "locked": "Static Shot",
    "slow_dolly_in": "Push In",
    "fast_dolly_in": "Push In",
    "slow_dolly_out": "Pull Out",
    "lateral_tracking": "Tracking Shot",
    "orbit": "Arc Shot",
    "pan": "Pan Right",
    "dive": "Tilt Down",
    "crane": "Pedestal Up",
    "handheld_follow": "Tracking Shot",
    "continuous_take": "Tracking Shot",
}
#: 旧速度词 → 官方 speed（空字符串表示省略，因为官方说 normal speed usually omitted）。
LEGACY_SPEED_MAP: dict[str, str] = {
    "缓慢": "at slow speed",
    "正常": "",
    "快速": "at fast speed",
    "先慢后快": "at slow speed",
    "先快后慢": "at fast speed",
}
#: 旧英文速度 IR → 官方 speed。
LEGACY_SPEED_IR_MAP: dict[str, str] = {
    "slow": "at slow speed",
    "normal": "",
    "fast": "at fast speed",
    "slow_to_fast": "at slow speed",
    "fast_to_slow": "at fast speed",
}
#: 旧英文景别 IR → 官方英文取景短语。
LEGACY_SHOT_SIZE_IR_MAP: dict[str, str] = {
    "extreme_wide": SHOT_SIZE_PHRASES["远景"],
    "wide": SHOT_SIZE_PHRASES["全景"],
    "medium": SHOT_SIZE_PHRASES["中景"],
    "medium_close": SHOT_SIZE_PHRASES["半身"],
    "close": SHOT_SIZE_PHRASES["近景"],
    "close_up": SHOT_SIZE_PHRASES["特写"],
    "wide_to_close": SHOT_SIZE_PHRASES["由远到近"],
    "close_to_wide": SHOT_SIZE_PHRASES["由近到远"],
}
#: 旧速度里官方没有对应项的两种（先慢后快 / 先快后慢），
#: 迁移后要提示用户「官方无对应速度，改手动调整」。
LEGACY_SPEED_WARNINGS: tuple[str, ...] = ("先慢后快", "先快后慢")
#: 旧「人物动作幅度」四档 → 官方运镜幅度。
#:
#: 「自然」官方口径是**省略不说**（normal 通常不写），所以映射成空串：
#: 界面上就是「自动/未指定」。这是有意的信息丢失，不为它编一个官方没有的词。
LEGACY_AMPLITUDE_MAP: dict[str, str] = {
    "轻微": "with small amplitude",
    "自然": "",
    "明显": "with large amplitude",
    "强烈": "with large amplitude",
}
#: 旧自创英文幅度 IR → 官方幅度短语（同上，natural 落空）。
LEGACY_AMPLITUDE_IR_MAP: dict[str, str] = {
    "subtle": "with small amplitude",
    "natural": "",
    "strong": "with large amplitude",
    "extreme": "with large amplitude",
}

# --------------------------------------------------------------------------- #
# 通用工具
# --------------------------------------------------------------------------- #
#: 项目自创的老禁止项默认串。加载老工作流时等于这些串的值一律视为「未填」。
LEGACY_NEGATIVE_DEFAULTS: tuple[str, ...] = (
    "人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、字幕和水印",
    "人物复制、脸部漂移、肢体变形、武器重复、闪烁、字幕和水印",
)


def option_label(chinese: str, english: str) -> str:
    """下拉选项的统一文案：中文名 · 英文官方写法。"""

    left = str(chinese or "").strip()
    right = str(english or "").strip()
    if not left:
        return right
    if not right:
        return left
    return left + " · " + right


def motion_option_labels() -> list[dict[str, str]]:
    """运镜下拉的选项（值＝官方词，标签＝中文名 · 英文官方写法）。"""

    return [
        {"value": word, "label": option_label(label, word), "zh": label}
        for word, label in CAMERA_MOTION_TYPES.items()
    ]


def amplitude_option_labels() -> list[dict[str, str]]:
    return [
        {"value": phrase, "label": option_label(label, phrase), "zh": label}
        for phrase, label in CAMERA_AMPLITUDES.items()
    ]


def speed_option_labels() -> list[dict[str, str]]:
    return [
        {"value": phrase, "label": option_label(label, phrase), "zh": label}
        for phrase, label in CAMERA_SPEEDS.items()
    ]


def style_option_labels() -> list[dict[str, str]]:
    return [
        {"value": word, "label": option_label(label, word), "zh": label}
        for word, label in STYLE_WORDS.items()
    ]


def transition_option_labels() -> list[dict[str, str]]:
    options = [
        {"value": phrase, "label": option_label(label, phrase), "zh": label}
        for phrase, label in TRANSITION_TYPES.items()
    ]
    options.extend(
        {"value": phrase, "label": option_label(label, phrase), "zh": label}
        for phrase, label in EXPLICIT_TRANSITION_TYPES.items()
    )
    return options


def shot_size_option_labels() -> list[dict[str, str]]:
    return [
        {"value": key, "label": option_label(key, phrase), "zh": key}
        for key, phrase in SHOT_SIZE_PHRASES.items()
    ]


def continuity_option_labels() -> list[dict[str, str]]:
    return [
        {
            "value": phrase,
            "label": option_label(CONTINUITY_LABELS[phrase], phrase),
            "zh": CONTINUITY_LABELS[phrase],
        }
        for phrase in CONTINUITY_PHRASES
    ]


def retention_option_labels(kind: str = "visual") -> list[dict[str, str]]:
    """保留标记下拉的选项。kind 取 visual / audio。"""

    markers = AUDIO_RETENTION_MARKERS if str(kind) == "audio" else VISUAL_RETENTION_MARKERS
    return [
        {
            "value": marker,
            "label": option_label(RETENTION_LABELS.get(marker, marker), marker),
            "zh": RETENTION_LABELS.get(marker, marker),
        }
        for marker in markers
    ]


def normalise_retention_marker(value: Any, kind: str = "visual") -> str:
    """保留标记 → 官方四档之一；非法值回落空串（= 按用途自动推导）。

    状态层、导演包校验器与内核共用这一份值域判定，避免三处各抄一遍。
    """

    text = str(value or "").strip()
    markers = AUDIO_RETENTION_MARKERS if str(kind) == "audio" else VISUAL_RETENTION_MARKERS
    return text if text in markers else ""


def subject_category_option_labels() -> list[dict[str, str]]:
    return [
        {"value": key, "label": option_label(label, key), "zh": label}
        for key, label in SUBJECT_CATEGORIES.items()
    ]


def frame_anchor_option_labels() -> list[dict[str, str]]:
    return [
        {"value": key, "label": option_label(label, key), "zh": label}
        for key, label in FRAME_ANCHOR_ROLES.items()
    ]


def dialogue_kind_option_labels() -> list[dict[str, str]]:
    return [
        {"value": key, "label": option_label(label, key), "zh": label}
        for key, label in DIALOGUE_KINDS.items()
    ]


def dialogue_language_option_labels() -> list[dict[str, str]]:
    return [
        {"value": key, "label": option_label(label, key), "zh": label}
        for key, label in DIALOGUE_LANGUAGES.items()
    ]


def official_vocab_payload() -> dict[str, Any]:
    """给前端用的词表载荷（前端不再硬编码第二份官方词表）。"""

    return {
        "schema": "h3sd-h3/official-vocab-v1.0",
        "source_urls": list(SOURCE_URLS),
        "source_date": SOURCE_DATE,
        "motion": motion_option_labels(),
        "amplitude": amplitude_option_labels(),
        "speed": speed_option_labels(),
        "style": style_option_labels(),
        "transition": transition_option_labels(),
        "shot_size": shot_size_option_labels(),
        "continuity": continuity_option_labels(),
        "retention_visual": retention_option_labels("visual"),
        "retention_audio": retention_option_labels("audio"),
        "subject_categories": subject_category_option_labels(),
        "frame_anchors": frame_anchor_option_labels(),
        "dialogue_kinds": dialogue_kind_option_labels(),
        "dialogue_languages": dialogue_language_option_labels(),
        "task_types": list(TASK_TYPES),
    }


# --------------------------------------------------------------------------- #
# 正文语言检查（官方要求正文全英文）
# --------------------------------------------------------------------------- #
_CJK_PATTERN = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")

#: 官方允许保留原语言的片段：d 标签内文本与英文双引号包住的可见文字。
_PROTECTED_PATTERNS = (
    re.compile(r"<d>.*?</d>", re.DOTALL),
    re.compile(r"\"[^\"\n]*\""),
)


def _strip_protected(text: str) -> str:
    for pattern in _PROTECTED_PATTERNS:
        text = pattern.sub(" ", text)
    return text


def find_cjk(text: str) -> list[str]:
    """返回正文里出现的 CJK 字符（台词与可见文字已被剔除）。"""

    cleaned = _strip_protected(str(text or ""))
    return _CJK_PATTERN.findall(cleaned)


def check_body_language(prompt: str, mode: str = "") -> tuple[str, ...]:
    """官方要求正文全英文。返回告警文案；不通过时**不阻断**生成。

    台词（d 标签内）与英文双引号包住的画面可见文字按官方保留原语言，
    因此检查前先剔除这两类片段。
    """

    hits = find_cjk(prompt)
    if not hits:
        return ()
    count = len(hits)
    suffix = "（" + str(mode) + "）" if mode else ""
    return (
        "官方要求正文全英文，当前检测到 "
        + str(count)
        + " 处中文"
        + suffix
        + "；请用「英文改写」或手动改成英文。",
    )


def normalise_motion_type(value: Any) -> str:
    """老值 / 自创 IR → 官方运镜词；无法映射时回空字符串（= 不指定）。"""

    text = str(value or "").strip()
    if not text or text in {"自动/未指定", "自动（推荐）"}:
        return ""
    if text in CAMERA_MOTION_TYPES:
        return text
    if text in LEGACY_MOTION_IR_MAP:
        return LEGACY_MOTION_IR_MAP[text]
    if text in LEGACY_MOVEMENT_MAP:
        return LEGACY_MOVEMENT_MAP[text][0]
    return ""


def normalise_speed(value: Any) -> str:
    """老值 / 自创 IR → 官方速度短语；正常速度映射成空（官方默认省略）。"""

    text = str(value or "").strip()
    if not text or text in {"自动/未指定", "自动（推荐）"}:
        return ""
    if text in CAMERA_SPEEDS:
        return text
    if text in LEGACY_SPEED_IR_MAP:
        return LEGACY_SPEED_IR_MAP[text]
    return LEGACY_SPEED_MAP.get(text, "")


def normalise_shot_size(value: Any) -> str:
    """老值 / 自创 IR → 景别键名（键名保持中文，改键名会丢老状态）。"""

    text = str(value or "").strip()
    if not text or text in {"自动/未指定", "自动（推荐）"}:
        return ""
    if text in SHOT_SIZE_PHRASES:
        return text
    if text in LEGACY_SHOT_SIZE_IR_MAP:
        for key, phrase in SHOT_SIZE_PHRASES.items():
            if phrase == LEGACY_SHOT_SIZE_IR_MAP[text]:
                return key
    return ""


def normalise_amplitude(value: Any) -> str:
    """幅度 → 官方短语（空值＝省略）。

    兼容三代老值：官方短语本身、中文「小幅度 / 大幅度」、
    以及旧「人物动作幅度」四档（轻微 / 自然 / 明显 / 强烈）与旧英文 IR。
    """

    text = str(value or "").strip()
    if not text or text in {"自动/未指定", "自动（推荐）"}:
        return ""
    if text in CAMERA_AMPLITUDES:
        return text
    if text in {"小幅度", "小幅"}:
        return "with small amplitude"
    if text in {"大幅度", "大幅"}:
        return "with large amplitude"
    if text in LEGACY_AMPLITUDE_MAP:
        return LEGACY_AMPLITUDE_MAP[text]
    if text in LEGACY_AMPLITUDE_IR_MAP:
        return LEGACY_AMPLITUDE_IR_MAP[text]
    return ""


def normalise_transition(value: Any) -> str:
    """切镜方式 → 官方短语（默认硬切）。"""

    text = str(value or "").strip()
    if not text or text in {"自动/未指定", "自动（推荐）"}:
        return "the camera cuts to"
    if text in TRANSITION_TYPES or text in EXPLICIT_TRANSITION_TYPES:
        return text
    return "the camera cuts to"


def normalise_style(value: Any) -> str:
    """画面风格 → 官方风格词（空值＝不指定）。"""

    text = str(value or "").strip()
    if not text or text in {"自动/未指定", "自动（推荐）"}:
        return ""
    if text in STYLE_WORDS:
        return text
    for word, label in STYLE_WORDS.items():
        if text == label:
            return word
    return ""


def normalise_subject_category(value: Any) -> str:
    """Subject 类别 → 官方四类之一；非法值回落默认类。"""

    text = str(value or "").strip()
    if text in SUBJECT_CATEGORIES:
        return text
    for key, label in SUBJECT_CATEGORIES.items():
        if text == label:
            return key
    return DEFAULT_SUBJECT_CATEGORY


def _join_picture_tokens(tokens: Sequence[str]) -> str:
    """官方来源列表的写法：<Picture 2>, <Picture 3>, and <Picture 4>。

    官方完整示例是三张图带 and 的写法；两张时用 A and B（英文习惯）。
    """

    items = [str(token).strip() for token in tokens if str(token).strip()]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def _with_article(identity: str) -> str:
    """身份短语补冠词：官方句式是 is the <短语>。

    回退短语自带 the（the character / the environment…）→ 不重复加；
    用户写的英文短语若已带 a / an / the → 原样用；英文短语没有冠词 → 补 the；
    中文名不加冠词（the 女主角 不通顺，且正文本来就不是全英文）。
    """

    text = str(identity or "").strip()
    if not text:
        return text
    if text.lower().startswith(("the ", "a ", "an ")):
        return text
    if any(0x3400 <= ord(char) <= 0x9FFF for char in text):
        return text
    return f"the {text}"


def subject_definition_sentence(
    index: int,
    category: Any = "",
    name: Any = "",
    description: Any = "",
    picture_tokens: Sequence[str] = (),
) -> str:
    """官方主体定义句的**唯一**实现点。

    官方句式（ref 指南 §2.1 与 §7 完整示例）::

        <Subject 1> is the coffee-shop environment in <Picture 1>, featuring an
        exposed brick wall, an orange tufted sofa with patterned pillows, a neon
        sign, and a wooden coffee table.

    三段成分与界面的三个字段一一对应：

    * **身份短语**（is the …）＝ 主体名称原文；名称为空时回退类目短语；
    * **来源**（in <Picture N>）＝ 绑定的参考图；官方要求只当来源的图
      **不另起一行**，所以这里只写进主体定义；
    * **特征**（, with/featuring …）＝ 主体描述，即官方说的
      *the main features to follow*。

    连接词由类目决定：场景/背景/环境类用 featuring，其余用 with
    （官方示例逐条可证）。
    """

    key = normalise_subject_category(category)
    identity = str(name or "").strip()
    if not identity:
        identity = SUBJECT_CATEGORY_ENGLISH[key][0]
    sources = _join_picture_tokens(picture_tokens)
    sentence = f"<Subject {int(index)}> is {_with_article(identity)}"
    if sources:
        sentence += f" in {sources}"
    features = str(description or "").strip().rstrip(".")
    if features:
        connector = SUBJECT_CATEGORY_CONNECTORS.get(key, "with")
        sentence += f", {connector} {features}"
    return sentence.rstrip() + "."


def subject_retention_for(category: Any) -> tuple[str, str]:
    """类目 → (保留标记, 英文说明)。未知类目回落到默认类。"""

    key = normalise_subject_category(category)
    return SUBJECT_CATEGORY_RETENTION[key]


def subject_role_phrase(category: Any) -> str:
    """类目 → summary 段里的角色短语。"""

    key = normalise_subject_category(category)
    return SUBJECT_CATEGORY_ENGLISH[key][1]


def subject_identity_phrase(category: Any) -> str:
    """类目 → 身份短语的回退值（主体名称为空时用）。"""

    key = normalise_subject_category(category)
    return SUBJECT_CATEGORY_ENGLISH[key][0]


def normalise_frame_anchor(value: Any) -> str:
    """帧锚点角色 → 官方六项之一；非法值回落空串。"""

    text = str(value or "").strip()
    if text in FRAME_ANCHOR_ROLES:
        return text
    for key, label in FRAME_ANCHOR_ROLES.items():
        if text == label:
            return key
    return ""


def is_legacy_negative(value: Any) -> bool:
    """老工作流里的禁止项默认串 → 视为「未填」。"""

    text = str(value or "").strip()
    if not text:
        return False
    return any(text == legacy for legacy in LEGACY_NEGATIVE_DEFAULTS)


__all__ = [
    "AUDIO_RETENTION_MARKERS",
    "CAMERA_AMPLITUDES",
    "CAMERA_MOTION_TYPES",
    "CAMERA_MOTION_VERBS",
    "CAMERA_SPEEDS",
    "CONTINUITY_LABELS",
    "CONTINUITY_PHRASES",
    "DEFAULT_SUBJECT_CATEGORY",
    "DIALOGUE_ACCENT_PHRASES",
    "DIALOGUE_EMOTION_PHRASES",
    "DIALOGUE_KINDS",
    "DIALOGUE_LANGUAGES",
    "DIALOGUE_VOICE_PHRASES",
    "EXPLICIT_TRANSITION_TYPES",
    "FRAME_ANCHOR_PHRASES",
    "FRAME_ANCHOR_RETENTION_NOTES",
    "FRAME_ANCHOR_ROLES",
    "LEGACY_AMPLITUDE_IR_MAP",
    "LEGACY_AMPLITUDE_MAP",
    "LEGACY_MOTION_IR_MAP",
    "LEGACY_MOVEMENT_MAP",
    "LEGACY_NEGATIVE_DEFAULTS",
    "LEGACY_SHOT_SIZE_IR_MAP",
    "LEGACY_SPEED_IR_MAP",
    "LEGACY_SPEED_MAP",
    "LEGACY_SPEED_WARNINGS",
    "OFFICIAL_CUT_PHRASES",
    "RETENTION_LABELS",
    "SHOT_SIZE_PHRASES",
    "SOURCE_DATE",
    "SOURCE_URLS",
    "STYLE_WORDS",
    "SUBJECT_CATEGORIES",
    "SUBJECT_CATEGORY_CONNECTORS",
    "SUBJECT_CATEGORY_ENGLISH",
    "SUBJECT_CATEGORY_RETENTION",
    "TASK_TYPES",
    "TRANSITION_TYPES",
    "VISUAL_RETENTION_DETAILS",
    "VISUAL_RETENTION_MARKERS",
    "amplitude_option_labels",
    "check_body_language",
    "continuity_option_labels",
    "dialogue_kind_option_labels",
    "dialogue_language_option_labels",
    "find_cjk",
    "frame_anchor_option_labels",
    "is_legacy_negative",
    "motion_option_labels",
    "normalise_amplitude",
    "normalise_frame_anchor",
    "normalise_motion_type",
    "normalise_retention_marker",
    "normalise_shot_size",
    "normalise_speed",
    "normalise_style",
    "normalise_subject_category",
    "normalise_transition",
    "official_vocab_payload",
    "option_label",
    "retention_option_labels",
    "shot_size_option_labels",
    "speed_option_labels",
    "style_option_labels",
    "subject_category_option_labels",
    "subject_definition_sentence",
    "subject_identity_phrase",
    "subject_retention_for",
    "subject_role_phrase",
    "transition_option_labels",
]
