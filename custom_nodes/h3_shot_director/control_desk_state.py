"""H3 镜导台的 v2 状态模型：默认值、校验与 v1 迁移。

本模块刻意不导入 ComfyUI / torch，使状态层可以在没有运行时的环境里直接测试。
文件系统相关的检查（素材文件是否真的存在）放在 ``control_desk_graph.py``
建图阶段完成，状态解析只负责结构与取值范围的合法性。
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Mapping, Sequence

try:
    from .brand import BRAND
except ImportError:  # direct pure-module tests
    from brand import BRAND  # type: ignore[no-redef]

try:
    from .h3_reference_pack import alias_key
except ImportError:  # direct pure-module tests
    from h3_reference_pack import alias_key  # type: ignore[no-redef]

try:
    from .core import (
        ASPECT_RATIOS,
        GRID_ORDER_CHOICES,
        LIP_SYNC_PRIORITIES,
        MOTION_STRENGTH_CHOICES,
        N_GRID_CHOICES,
        NATIVE_H3_SCHEDULERS,
        SHOT_SIZE_CHOICES,
        CAMERA_MOVEMENT_CHOICES,
        CAMERA_SPEED_CHOICES,
        VOICE_EMOTIONS,
        VOICE_STYLES,
        migrate_camera_choices,
        resolve_h3_dimensions,
    )
except ImportError:  # direct pure-module tests
    from core import (  # type: ignore[no-redef]
        ASPECT_RATIOS,
        GRID_ORDER_CHOICES,
        LIP_SYNC_PRIORITIES,
        MOTION_STRENGTH_CHOICES,
        N_GRID_CHOICES,
        NATIVE_H3_SCHEDULERS,
        SHOT_SIZE_CHOICES,
        CAMERA_MOVEMENT_CHOICES,
        CAMERA_SPEED_CHOICES,
        VOICE_EMOTIONS,
        VOICE_STYLES,
        migrate_camera_choices,
        resolve_h3_dimensions,
    )

try:
    from .h3_reference_pack import (
        ROLE_AMBIENT,
        ROLE_BACKGROUND,
        ROLE_CHARACTER,
        normalise_source_audio,
    select_source_audio,
    )
except ImportError:  # direct pure-module tests
    from h3_reference_pack import (  # type: ignore[no-redef]
        ROLE_AMBIENT,
        ROLE_BACKGROUND,
        ROLE_CHARACTER,
        normalise_source_audio,
    select_source_audio,
    )

try:
    from .h3_official_vocab import (
        AUDIO_RETENTION_MARKERS,
        CONTINUITY_PHRASES,
        DEFAULT_SUBJECT_CATEGORY,
        DIALOGUE_KINDS,
        DIALOGUE_LANGUAGES,
        SUBJECT_CATEGORIES,
        VISUAL_RETENTION_MARKERS,
        is_legacy_negative,
        normalise_retention_marker,
        normalise_subject_category,
    )
except ImportError:  # direct pure-module tests
    from h3_official_vocab import (  # type: ignore[no-redef]
        AUDIO_RETENTION_MARKERS,
        CONTINUITY_PHRASES,
        DEFAULT_SUBJECT_CATEGORY,
        DIALOGUE_KINDS,
        DIALOGUE_LANGUAGES,
        SUBJECT_CATEGORIES,
        VISUAL_RETENTION_MARKERS,
        is_legacy_negative,
        normalise_retention_marker,
        normalise_subject_category,
    )


try:
    from .control_desk_dialogue import compile_inline_blocks, merge_dialogue_blocks
except ImportError:  # direct pure-module tests
    from control_desk_dialogue import (  # type: ignore[no-redef]
        compile_inline_blocks,
        merge_dialogue_blocks,
    )

PRODUCT_VERSION = "5.0"
CONTROL_DESK_SCHEMA = "h3-shot-director/control-desk-v2.0"
#: 旧版状态 schema。第一个是本项目重命名后的 v1 字面量；第二个是作者原版
#: 体验版工作流里的字面量，仅作为迁移输入被识别，不会出现在任何交付物中。
LEGACY_CONTROL_DESK_SCHEMAS = (
    "h3-shot-desk/control-desk-v1.0",
    "ltoj-manga/control-desk-v1.0",
)
#: **同代**改名前的 schema 字面量：结构与当前 v2 完全一样，只是前缀从
#: ``h3-shot-desk`` 换成了 ``h3-shot-director``（扩展目录与公开节点同时改名）。
#:
#: 这类状态**不能**进 ``_migrate_v1_to_v2``——那是 v1 迁移器，按 v1 结构读
#: ``raw["director"]``，对 v2 载荷会全部取到默认值，把镜头与素材抹平。
#: 所以单独一条分支：只改写 schema 字段，其余原样走 v2 解析。
LEGACY_RENAMED_CONTROL_DESK_SCHEMAS = (
    "h3-shot-desk/control-desk-v2.0",
)

MODES = ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA")
#: 一镜结束后的卸载策略。
#:
#: 成片生成器已按「编码 → 采样 → 解码」分阶段加载并卸载，语言核心与主模型
#: 不会同时挂在显存里；这一项只决定镜与镜之间要不要再兜底卸一次：
#:
#: - ``每镜都卸载``：镜间屏障 + 再清一次显存（**默认，也是本地跑片最稳的一档**）；
#: - ``不卸载``：镜间只当顺序屏障，不额外卸载（两镜仍然不会并发）。
#:
#: 两档都会保留 ``H3SD_UnloadModels`` 节点，它是「两镜不并发」的屏障。
UNLOAD_BETWEEN_SHOTS = (
    "每镜都卸载",
    "不卸载",
)
#: 旧档位 → 现档位。``自动（模式家族变化时）`` 已取消（2026-12-03）：
#: 它只在「下一镜要换权重家族」时才卸载，跨镜仍然容易顶到显存上限，
#: 与「每镜都卸载」的实际收益差得太小。老项目读进来一律归到每镜卸载。
LEGACY_UNLOAD_BETWEEN_SHOTS = {
    "自动（模式家族变化时）": "每镜都卸载",
}
#: 生成路线（历史字段）。界面上的「生成路线」菜单已经删除，
#: 现在路线由「用户手动选的那个 Turbo 权重」自动推导。
MODEL_PROFILES = ("standard", "fl2va_turbo_8", "ref2va_turbo_4")
#: 各生成路线适用的模式家族（历史字段，同样由 Turbo 权重推导）。
MODEL_PROFILE_MODES = {
    "standard": MODES,
    "fl2va_turbo_8": ("T2VA", "I2VA", "FL2VA", "L2VA"),
    "ref2va_turbo_4": ("Ref2VA",),
}
#: Turbo 权重文件里的步数上限，例如 ``..._turbo_4step_...`` → 4。
TURBO_STEP_PATTERN = re.compile(r"(\d+)\s*step", re.IGNORECASE)
#: 分辨率档位。与 ``core.RESOLUTION_LEVELS`` 保持一致：
#: 768p（原生分辨率）对应 H3 的原生画布，1080p 为直接生成 1080 画布。
RESOLUTIONS = ("360p", "480p", "512p", "720p", "768p（原生分辨率）", "1080p")
#: 二采（第二次采样 / 精修）模式。None/空串在逐镜覆盖里表示「跟随全局」。
SECOND_PASS_MODES = ("off", "refine", "upscale", "latent_upscale")
#: 二采放大方法与种子策略。
SECOND_PASS_UPSCALE_METHODS = ("h3_latent", "lanczos", "nvidia_rtx_vsr")
SECOND_PASS_SEED_MODES = ("inherit", "offset", "independent")
MIN_DURATION_SECONDS = 2.0
MAX_DURATION_SECONDS = 15.0
DURATION_STEP_SECONDS = 0.1
#: 步数枚举。4 是给 4 步 Turbo 权重留的档（权重上限低于所选步数时仍会被静默下压，
#: 见 :func:`effective_steps_for`——那是有意保留的行为，不是遗漏）。
STEPS = (4, 8, 10, 12, 15, 20)
MIN_REFERENCE_SECONDS = 2.0
MAX_REFERENCE_SECONDS = 15.0
MAX_REFERENCE_TOTAL_SECONDS = 15.0
MAX_REFERENCE_FILES = 12

IMAGE_ROLES = (
    "主角身份",
    "配角/对手",
    "场景环境",
    "服装造型",
    "关键道具",
    "表情状态",
    "画风材质",
    "光影色调",
    "分镜图/N宫格",
)
VIDEO_ROLES = ("动作与节奏", "运镜与剪辑", "人物动作")
AUDIO_ROLES = ("主角声线", "配角/对手声线", "旁白/第三角色声线")

#: **旧用途桶**（已下线）：只用于读旧状态时的迁移，以及旧导演包的导入。
#:
#: 用途不再由「两个固定桶」表达，而是由逐镜的**主体条目**表达：
#: 一个主体 = 名称（身份短语）＋ 官方四类之一 ＋ 特征描述 ＋ 绑定的参考图。
#:
#: 迁移规则见 _migrate_subjects_from_usage：character → 人/动物/物，
#: background → 场景/背景/环境，素材的微调文本 → 主体的描述。
USAGE_BUCKETS = ("character", "background")
USAGE_BUCKET_LABELS = {
    "character": "参考人物",
    "background": "参考背景",
}

#: 旧桶 → 主体类目。迁移时按这个对应关系把旧用途搬进新体系。
USAGE_BUCKET_TO_CATEGORY = {
    "character": "people_animals_objects",
    "background": "scenes_backgrounds_environments",
}

#: 主体条目在状态里的字段。
SUBJECT_FIELDS = ("id", "name", "category", "description", "pool_ids")
#: 每个桶接受哪类素材。
USAGE_BUCKET_KINDS = {
    "character": ("image",),
    "background": ("image",),
}
#: 历史桶名：只用于读旧状态时忽略，不再产生任何用途句。
LEGACY_USAGE_BUCKETS = ("ambient",)
#: 衔接方式。五档，全部模式下语义统一：
#:   1. 独立分镜      —— 完全硬切；不承接上一镜的任何东西。
#:   2. 多参续镜      —— 上一镜尾帧作为额外参考帧送入（多参模式）。
#:   3. 首帧续镜      —— 锁定首帧模式；上一镜尾帧作为本镜首帧。
#:   4. 尾帧续镜      —— 锁定尾帧模式；上一镜尾帧作为本镜尾帧。
#:   5. 高级多参续镜  —— 段间引导（运动上下文）：音画潜空间钉进本镜；锁定多参模式。
#: 「独立分镜」就是硬切：以前用「引用上段」开关表达的那件事，现在由这一档承担。
CONTINUITY_MODES = (
    "独立分镜",
    "多参续镜",
    "首帧续镜",
    "尾帧续镜",
    "高级多参续镜",
)
#: 各衔接方式锁定的镜头模式。空元组＝不锁（该档在所有模式下都可选）。
#: 「多参续镜」只在多参模式下成立；「首帧续镜」锁定首帧；「尾帧续镜」锁定尾帧；
#: 「高级多参续镜」**与「多参续镜」同规则**（段间引导钉的是上一镜的多参结果）。
CONTINUITY_MODE_LOCKS = {
    "多参续镜": ("Ref2VA",),
    "首帧续镜": ("I2VA",),
    "尾帧续镜": ("L2VA",),
    "高级多参续镜": ("Ref2VA",),
    "独立分镜": ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"),
}
#: 段间引导这一档衔接方式的内部名字（用户界面叫「高级多参续镜」）。
CONTINUITY_CONTEXT_MODE = "高级多参续镜"
#: 独立分镜：完全硬切。
CONTINUITY_INDEPENDENT_MODE = "独立分镜"
#: 多参续镜：上一镜尾帧作为额外参考帧。
CONTINUITY_MULTI_REF_MODE = "多参续镜"
#: 首帧续镜：锁定首帧模式，上一镜尾帧作为本镜首帧。
CONTINUITY_FIRST_FRAME_MODE = "首帧续镜"
#: 尾帧续镜：锁定尾帧模式，上一镜尾帧作为本镜尾帧。
CONTINUITY_LAST_FRAME_MODE = "尾帧续镜"
#: 这两种衔接方式要「上一镜」才能生效；第一个镜头没有上一镜可承接。
CONTINUITY_NEEDS_PREVIOUS = (
    CONTINUITY_MULTI_REF_MODE,
    CONTINUITY_FIRST_FRAME_MODE,
    CONTINUITY_LAST_FRAME_MODE,
    CONTINUITY_CONTEXT_MODE,
)
#: 旧衔接方式 → 新衔接方式的迁移表。
#: 老状态里的四档文案按语义映射过来，不静默改用户的行为。
LEGACY_CONTINUITY_MODES = {
    "纯多参切帧": CONTINUITY_MULTI_REF_MODE,
    "尾帧续镜（关闭多参）": CONTINUITY_FIRST_FRAME_MODE,
    "手动首帧（关闭多参）": CONTINUITY_FIRST_FRAME_MODE,
    "段间引导（运动上下文）": CONTINUITY_CONTEXT_MODE,
}
#: 高级多参续镜（段间引导）的参数档位。
CONTEXT_FRAME_CHOICES = (5, 22, 39, 56)
DEFAULT_CONTEXT_FRAMES = 22
CONTEXT_MODES = ("guide", "continue")
DEFAULT_CONTEXT_MODE = "guide"
DEFAULT_CONTEXT_REDRAW = 0.10
MIN_CONTEXT_REDRAW = 0.0
MAX_CONTEXT_REDRAW = 0.95

#: 时间比较用的容差（秒）。分行提示词的秒数保留 3 位小数，
#: 比对时留一点余量，避免 0.1+0.2 这种浮点误差被判成「不连续」。
_EPS = 1e-6

#: 声音模式：生成声音 / 使用原声 / 对口型 / 静音（取代原来的静音布尔）。
#:
#: 「对口型」与「使用原声」取轨规则相同，区别在画面：使用原声是采样完再换轨
#: （画面按模型自己的节奏唱），对口型把原声编码进采样（画面跟着原声做口型）。
AUDIO_MODE_GENERATE = "generate"
AUDIO_MODE_SOURCE = "source"
AUDIO_MODE_LIPSYNC = "lipsync"
AUDIO_MODE_MUTE = "mute"
AUDIO_MODES = (
    AUDIO_MODE_GENERATE,
    AUDIO_MODE_SOURCE,
    AUDIO_MODE_LIPSYNC,
    AUDIO_MODE_MUTE,
)
#: 需要原声轨的两档：取轨、保留关系、「原声轨来自」都按同一套规则走。
AUDIO_SOURCE_MODES = (AUDIO_MODE_SOURCE, AUDIO_MODE_LIPSYNC)
AUDIO_MODE_LABELS = {
    AUDIO_MODE_GENERATE: "生成声音",
    AUDIO_MODE_SOURCE: "使用原声",
    AUDIO_MODE_LIPSYNC: "对口型（原声驱动）",
    AUDIO_MODE_MUTE: "静音",
}

ACCELERATIONS = ("自动（推荐）", "启用", "禁止")
#: 每个分镜的提示词填写方式，对应导演台的「创作方式」。
INPUT_STYLES = ("natural", "timeline", "passthrough")
SCHEDULER_LABELS = tuple(NATIVE_H3_SCHEDULERS)
REFERENCE_QUALITIES = ("match", "max")
SHOT_STATUSES = ("pending", "queued", "done", "failed")
MATERIAL_KINDS = ("image", "video", "audio")

#: 禁止项（Exclusions）的默认值：**留空**。
#:
#: 这一栏会整句拼进提示词的「稳定性约束」段，替用户预填等于替用户写了约束。
#: 老版本预填过的默认串一律由 _negative() 按「未填」处理。
_DEFAULT_NEGATIVE = ""
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def _bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() not in {"", "0", "false", "off", "no", "禁止", "关闭"}


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _negative(value: Any, default: str = _DEFAULT_NEGATIVE) -> str:
    """禁止项取值：老版本预填过的默认串按「未填」处理（当空）。"""

    text = _text(value, default)
    if is_legacy_negative(text):
        return ""
    return text


def _mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    try:
        import json

        parsed = json.loads(str(value or ""))
    except (TypeError, ValueError) as error:
        raise ValueError("总控台状态不是有效JSON") from error
    if not isinstance(parsed, Mapping):
        raise ValueError("总控台状态必须是JSON对象")
    return parsed


def _choice(value: Any, choices: tuple[str, ...], default: str, label: str) -> str:
    selected = _text(value, default).strip() or default
    if selected not in choices:
        raise ValueError(f"总控台不支持的{label}：{selected}")
    return selected


def _positive_int(value: Any, default: int) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _seed(value: Any, default: int = -1) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _duration(value: Any, default: float = 5.0) -> float:
    if value is None or value == "":
        value = default
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("视频时长必须是2到15秒之间的数字") from error
    if not math.isfinite(number) or not MIN_DURATION_SECONDS <= number <= MAX_DURATION_SECONDS:
        raise ValueError("视频时长必须位于2到15秒之间")
    return round(math.floor(number / DURATION_STEP_SECONDS + 0.5) * DURATION_STEP_SECONDS, 1)


def _steps(value: Any, default: int = 12) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    if number not in STEPS:
        raise ValueError(f"总控台只支持{STEPS}步")
    return number


#: 二采默认参数：与后端 second_pass.py / 前端抽屉的字段契约一一对应。
_DEFAULT_SECOND_PASS: dict[str, Any] = {
    "megapixels": 2.0,
    "upscale_method": "h3_latent",
    "latent_upscale_model": "",
    "upscale_model": "",
    "sampler": "euler",
    "scheduler": "beta",
    "steps": 3,
    "denoise": 0.20,
    "passes": 1,
    "seed_mode": "inherit",
    "seed": 0,
    "skip_fl2v": True,
    "keep_loaded": False,
    "enable_latent_chunking": False,
    "enable_tiling": False,
    "tile_count": 2,
    "tile_overlap": 128,
    "model": "",
    "lora": "",
    "confirm_first_pass": False,
}


def _default_second_pass() -> dict[str, Any]:
    return dict(_DEFAULT_SECOND_PASS)


def _second_pass_mode(value: Any, default: str | None) -> str | None:
    """二采档位归一：空/None 返回 ``default``，非法枚举也回 ``default``。"""

    if value is None:
        return default
    text = str(value).strip()
    return text if text in SECOND_PASS_MODES else default


def _second_pass_enum(value: Any, choices: tuple[str, ...], default: str) -> str:
    text = str(value or "").strip()
    return text if text in choices else default


def _second_pass_text(value: Any, default: str = "") -> str:
    if value is None or isinstance(value, (Mapping, list, tuple, dict, set)):
        return default
    text = str(value).strip()
    return text or default


def _second_pass_float(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return min(high, max(low, number))


def _second_pass_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


def normalise_second_pass(value: Any) -> dict[str, Any]:
    """二采全局参数白名单归一（导演包导入等外部来源共用同一份值域校验）。"""

    raw = value if isinstance(value, Mapping) else {}
    return {
        "megapixels": _second_pass_float(
            raw.get("megapixels", 2.0), 2.0, 1.0, 4.0
        ),
        "upscale_method": _second_pass_enum(
            raw.get("upscale_method", "h3_latent"), SECOND_PASS_UPSCALE_METHODS, "h3_latent"
        ),
        "latent_upscale_model": _second_pass_text(raw.get("latent_upscale_model")),
        "upscale_model": _second_pass_text(raw.get("upscale_model")),
        "sampler": _second_pass_text(raw.get("sampler", "euler"), "euler"),
        "scheduler": _second_pass_text(raw.get("scheduler", "beta"), "beta"),
        "steps": _second_pass_int(raw.get("steps", 3), 3, 1, 12),
        "denoise": _second_pass_float(raw.get("denoise", 0.20), 0.20, 0.01, 1.0),
        "passes": _second_pass_int(raw.get("passes", 1), 1, 1, 4),
        "seed_mode": _second_pass_enum(
            raw.get("seed_mode", "inherit"), SECOND_PASS_SEED_MODES, "inherit"
        ),
        "seed": _seed(raw.get("seed", 0), 0),
        "skip_fl2v": _bool(raw.get("skip_fl2v", True), True),
        "keep_loaded": _bool(raw.get("keep_loaded", False), False),
        "enable_latent_chunking": _bool(raw.get("enable_latent_chunking", False), False),
        "enable_tiling": _bool(raw.get("enable_tiling", False), False),
        "tile_count": _second_pass_int(raw.get("tile_count", 2), 2, 1, 8),
        "tile_overlap": _second_pass_int(raw.get("tile_overlap", 128), 128, 0, 512),
        "model": _second_pass_text(raw.get("model")),
        "lora": _second_pass_text(raw.get("lora")),
        "confirm_first_pass": _bool(raw.get("confirm_first_pass", False), False),
    }


def second_pass_target_canvas(width: int, height: int, megapixels: float) -> tuple[int, int]:
    """按目标百万像素与一采宽高比推算二采画布（宽高对齐到 32 的倍数）。

    与 ``second_pass.py`` / 建图端共用同一公式：
    ``scale = sqrt(megapixels * 1024 * 1024 / (W * H))``，
    再分别向上取整到 32 的倍数（例：864×480 + 2.0 → 1952×1088）。
    """

    base_width = max(32, int(width))
    base_height = max(32, int(height))
    target_pixels = max(0.0, float(megapixels)) * 1024 * 1024
    scale = math.sqrt(target_pixels / (base_width * base_height))
    target_width = max(32, math.ceil(base_width * scale / 32) * 32)
    target_height = max(32, math.ceil(base_height * scale / 32) * 32)
    return target_width, target_height


def _sanitize_component(value: Any, fallback: str = "未命名项目") -> str:
    cleaned = _INVALID_FILENAME_CHARS.sub("_", _text(value).strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = cleaned.strip(". _")
    return cleaned or fallback


#: 历史版本把「没起名字」的项目写成了这个字符串。
#: 现在「未命名」不再是一个独立项目，而是「待命名项目」，
#: 所以读到这个名字一律当成**没有名字**（用户必须先命名才能生成）。
LEGACY_UNNAMED_PROJECT = "未命名项目"


def _project_name(value: Any) -> str:
    """项目名归一化：空串与历史写法「未命名项目」都算**未命名**（返回空串）。"""

    name = _text(value).strip()
    if not name or name == LEGACY_UNNAMED_PROJECT:
        return ""
    return name


# --------------------------------------------------------------------------- #
# 素材池
# --------------------------------------------------------------------------- #
def _default_pool_entry(index: int, kind: str, filename: str, alias: str = "") -> dict[str, Any]:
    return {
        "id": f"m{index}",
        "kind": kind,
        "filename": filename,
        "alias": alias or _alias_from_filename(filename),
        "duration_seconds": 0.0,
        "added_at": "",
    }


def _alias_from_filename(filename: str) -> str:
    """把文件名主干变成可用的 @别名（与前端、运行期同一套规则）。

    规则只有一条：去扩展名 → 空格与标点换成下划线 → 去首尾下划线。
    运行期 ``h3_reference_pack.alias_key`` 用的就是这套规则；三边不一致时，
    提示词里写的 @名字 对不上运行期的别名表，@引用会**静默失效**。
    """

    return alias_key(filename, "素材")


def _normalise_pool(value: Any) -> list[dict[str, Any]]:
    source = value if isinstance(value, list) else []
    pool: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in source:
        if not isinstance(raw, Mapping):
            continue
        filename = _text(raw.get("filename")).strip()
        if not filename:
            continue
        kind = _text(raw.get("kind"), "image").strip() or "image"
        if kind not in MATERIAL_KINDS:
            kind = "image"
        entry_id = _text(raw.get("id")).strip()
        if not entry_id or entry_id in seen:
            entry_id = f"m{len(pool) + 1}"
            while entry_id in seen:
                entry_id = f"m{len(pool) + 1}_{len(seen)}"
        seen.add(entry_id)
        pool.append(
            {
                "id": entry_id,
                "kind": kind,
                "filename": filename,
                # 别名一律归一（空格/标点 → 下划线）：存下来的名字必须和运行期
                # 别名表里的那个一模一样，否则 @引用会静默失效。
                "alias": alias_key(_text(raw.get("alias")).strip()) or _alias_from_filename(filename),
                "duration_seconds": max(0.0, float(raw.get("duration_seconds") or 0.0)),
                "added_at": _text(raw.get("added_at")),
            }
        )
    return pool


def _pool_index(pool: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {entry["id"]: entry for entry in pool}


# --------------------------------------------------------------------------- #
# 素材位（角色位）
# --------------------------------------------------------------------------- #
def _default_slot() -> dict[str, Any]:
    return {"pool_id": "", "enabled": False}


def _default_usage() -> dict[str, list[str]]:
    """用途桶都是空的：用户不选＝素材只占编号，不产生任何用途句。

    「参考背景声」已下线，桶里不再有 ``ambient``。
    """

    return {"character": [], "background": []}


def _normalise_usage(value: Any) -> dict[str, list[str]]:
    """归一化用途桶：只保留已知键，桶内去重且保持顺序。

    旧状态里的 ``ambient`` 桶被**忽略**（内容清空），不会报错。
    """

    raw = value if isinstance(value, Mapping) else {}
    usage: dict[str, list[str]] = {}
    for bucket in USAGE_BUCKETS:
        source = raw.get(bucket)
        items = source if isinstance(source, (list, tuple)) else []
        picked: list[str] = []
        for item in items:
            text = _text(item).strip()
            if text and text not in picked:
                picked.append(text)
        usage[bucket] = picked
    return usage


def _normalise_usage_tweaks(value: Any) -> dict[str, str]:
    """归一化「每个素材的微调提示词」：``{素材池 id: 文本}``。"""

    raw = value if isinstance(value, Mapping) else {}
    tweaks: dict[str, str] = {}
    for key, item in raw.items():
        pool_id = _text(key).strip()
        text = _text(item)
        if pool_id and text.strip():
            tweaks[pool_id] = text
    return tweaks


def _default_subjects() -> list[dict[str, Any]]:
    """主体清单默认是空的（用户自己逐条添加）。"""

    return []


def _normalise_subjects(
    value: Any,
    pool: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """归一化逐镜的主体清单。

    * **名称保留原文**——它就是提示词里的身份短语（官方 *what its label denotes*），
      @ 引用键用规范化名（`aliasKey`），两者不混；
    * 同名自动加 `_2` 后缀（与素材别名同一套规则），并回写状态；
    * 类目非法回落默认类；
    * 绑定的素材 id 只保留素材池里还在的**图片**（官方主体由参考图定义）；
    * 空行保留（界面上还占一行），但不进提示词、不占编号。
    """

    pool_index = pool or {}
    source = value if isinstance(value, list) else []
    subjects: list[dict[str, Any]] = []
    used: set[str] = set()
    for index, item in enumerate(source, start=1):
        if not isinstance(item, Mapping):
            continue
        raw_name = _text(item.get("name")).strip()
        name = raw_name
        if raw_name:
            key = alias_key(raw_name)
            candidate = key
            suffix = 2
            while candidate in used:
                candidate = f"{key}_{suffix}"
                suffix += 1
            used.add(candidate)
            if candidate != key:
                name = f"{raw_name}_{suffix - 1}"
        raw_ids = item.get("pool_ids")
        ids = raw_ids if isinstance(raw_ids, (list, tuple)) else []
        pool_ids: list[str] = []
        for pool_id in ids:
            text = _text(pool_id).strip()
            if not text or text in pool_ids:
                continue
            entry = pool_index.get(text)
            if entry is None or str(entry.get("kind") or "") != "image":
                continue
            pool_ids.append(text)
        subjects.append(
            {
                "id": _text(item.get("id")).strip() or f"s{index}",
                "name": name,
                "category": normalise_subject_category(item.get("category")),
                "description": _text(item.get("description")).strip(),
                "pool_ids": pool_ids,
                # 视觉保留四档：用户在「视觉保留」抽屉里给这一行主体选的那一档。
                # 空串＝按主体类目自动推导（官方 §6.3 要求标记与定义的角色一致）。
                "retention": normalise_retention_marker(item.get("retention"), "visual"),
            }
        )
    return subjects


def _optional_float(value: Any) -> float | None:
    """把任意值转成 float；无法转换（或缺省）时返回 ``None``。

    ``None`` 在分行提示词里表示「这个时间还没定」，
    和「时间是 0」是两回事，不能混。
    """

    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _default_dialogue() -> dict[str, Any]:
    """台词块默认值（官方 base §5.4／§5.5）。

    官方要求「说话人 ID 由系统按真实发声顺序分配」，所以这里**没有**编号字段：
    抽屉里不提供 S1／S2 选择，编号是算出来的。
    """

    return {
        "enabled": False,
        "language": "Auto",
        "lip_sync": LIP_SYNC_PRIORITIES[0],
        "continuity": "",
        "speakers": [],
    }


def _normalise_dialogue(value: Any) -> dict[str, Any]:
    """归一化逐镜台词块。

    老状态没有这个键 → 返回默认值（零迁移）。台词行的**时间只解析不钳制**：
    越界要报错，不能被悄悄改成合法值（与 prompt_rows 同一口径）。
    """

    raw = value if isinstance(value, Mapping) else {}
    language = _text(raw.get("language")).strip() or "Auto"
    if language not in DIALOGUE_LANGUAGES:
        language = "Auto"
    lip_sync = _text(raw.get("lip_sync")).strip() or LIP_SYNC_PRIORITIES[0]
    if lip_sync not in LIP_SYNC_PRIORITIES:
        lip_sync = LIP_SYNC_PRIORITIES[0]
    continuity = _text(raw.get("continuity")).strip()
    if continuity not in CONTINUITY_PHRASES:
        continuity = ""
    speakers: list[dict[str, Any]] = []
    raw_speakers = raw.get("speakers")
    for item in raw_speakers if isinstance(raw_speakers, (list, tuple)) else ():
        if not isinstance(item, Mapping):
            continue
        lines: list[dict[str, Any]] = []
        raw_lines = item.get("lines")
        for line in raw_lines if isinstance(raw_lines, (list, tuple)) else ():
            if not isinstance(line, Mapping):
                continue
            kind = _text(line.get("kind")).strip() or "dialogue"
            if kind not in DIALOGUE_KINDS:
                kind = "dialogue"
            lines.append(
                {
                    "start": _optional_float(line.get("start")),
                    "end": _optional_float(line.get("end")),
                    "text": _text(line.get("text")),
                    "kind": kind,
                }
            )
        voice = _text(item.get("voice")).strip() or VOICE_STYLES[0]
        if voice not in VOICE_STYLES:
            voice = VOICE_STYLES[0]
        emotion = _text(item.get("emotion")).strip() or VOICE_EMOTIONS[0]
        if emotion not in VOICE_EMOTIONS:
            emotion = VOICE_EMOTIONS[0]
        speakers.append(
            {
                "name": _text(item.get("name")).strip(),
                "subject": _text(item.get("subject")).strip(),
                "voice": voice,
                "emotion": emotion,
                "lines": lines,
            }
        )
    return {
        "enabled": bool(raw.get("enabled")),
        "language": language,
        "lip_sync": lip_sync,
        "continuity": continuity,
        "speakers": speakers,
    }


def _normalise_inline_blocks(value: Any) -> list[dict[str, Any]]:
    """归一化内联块的参数表（与正文里的块按 id 对应）。

    值域清洗：非法值回落默认，**绝不报错** —— 参数表与正文不一致时，
    以正文里的块 id 为准（正文是唯一真源，参数表只是附着的设置）。
    """

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in value if isinstance(value, (list, tuple)) else ():
        if not isinstance(item, Mapping):
            continue
        block_id = _text(item.get("id")).strip()
        if not block_id or block_id in seen:
            continue
        seen.add(block_id)
        kind = _text(item.get("kind")).strip() or "dialogue"
        if kind not in ("dialogue", "visible_text"):
            kind = "dialogue"
        line_kind = _text(item.get("kind_line")).strip() or "dialogue"
        if line_kind not in DIALOGUE_KINDS:
            line_kind = "dialogue"
        language = _text(item.get("language")).strip() or "Auto"
        if language not in DIALOGUE_LANGUAGES:
            language = "Auto"
        lip_sync = _text(item.get("lip_sync")).strip() or LIP_SYNC_PRIORITIES[0]
        if lip_sync not in LIP_SYNC_PRIORITIES:
            lip_sync = LIP_SYNC_PRIORITIES[0]
        continuity = _text(item.get("continuity")).strip()
        if continuity not in CONTINUITY_PHRASES:
            continuity = ""
        try:
            start = float(item.get("start"))
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(item.get("end"))
        except (TypeError, ValueError):
            end = start
        # 块的时间只是参考（真位置在正文里），所以**夹平不报错**：
        # end < start 会让「时长」算成负数，界面上的时间条画不出来。
        if end < start:
            end = start
        result.append(
            {
                "id": block_id,
                "kind": kind,
                "speaker": _text(item.get("speaker")).strip(),
                "speaker_name": _text(item.get("speaker_name")).strip(),
                "kind_line": line_kind,
                "language": language,
                "voice": _text(item.get("voice")).strip(),
                "emotion": _text(item.get("emotion")).strip(),
                # 音色来源：某路参考音频的素材池 id（空＝用人工描述的音色）。
                "timbre_audio": _text(item.get("timbre_audio")).strip(),
                "lip_sync": lip_sync,
                "continuity": continuity,
                "start": start,
                "end": end,
                "context": _text(item.get("context")).strip(),
            }
        )
    return result

def _normalise_visible_text(value: Any) -> list[dict[str, Any]]:
    """归一化「画面可见文字」列表。

    官方要求：画面上真实可见的招牌／字幕／霓虹字，用英文双引号包住，
    **原样保留、不翻译**。所以 text 是原文，context 是英文描述。
    """

    raw = value if isinstance(value, (list, tuple)) else []
    items: list[dict[str, Any]] = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            continue
        items.append(
            {
                "start": _optional_float(entry.get("start")),
                "end": _optional_float(entry.get("end")),
                "text": _text(entry.get("text")),
                "context": _text(entry.get("context")).strip(),
            }
        )
    return items


def _normalise_visual_markers(value: Any) -> dict[str, str]:
    """视觉保留四档覆盖：按**素材池 id** 存。

    **不按序号存** —— sound.audio_markers 按序号存，删掉靠前的素材后标记会
    错位到下一路（ACCEPTANCE §40.5 记的已知限制）。视觉侧不能再犯一次，
    所以这里按素材 id 索引。
    """

    raw = value if isinstance(value, Mapping) else {}
    markers: dict[str, str] = {}
    for key, marker in raw.items():
        pool_id = str(key or "").strip()
        if not pool_id:
            continue
        text = normalise_retention_marker(marker, "visual")
        if text:
            markers[pool_id] = text
    return markers


def _normalise_prompt_rows(value: Any, duration_seconds: Any = None) -> list[dict[str, Any]]:
    """归一化分行提示词。

    每一行是 ``{"start": 起始秒, "end": 结束秒, "text": 提示词}``。
    ``start``/``end`` 允许为 ``None``，表示「还没定」——
    缺省时（解析旧状态的阶段）由 :func:`_resolve_prompt_rows` 在拿到时长后补齐。

    这里**只做解析，不做钳制**：越界的时间要报错，不能被悄悄改成合法值，
    否则用户会以为自己填的是 7 秒、实际跑的是 5 秒。
    """

    source = value if isinstance(value, list) else []
    rows: list[dict[str, Any]] = []
    for item in source:
        if not isinstance(item, Mapping):
            continue
        rows.append(
            {
                "start": _optional_float(item.get("start")),
                "end": _optional_float(item.get("end")),
                "text": _text(item.get("text")),
            }
        )
    return rows


def _resolve_prompt_rows(value: Any, duration_seconds: Any) -> list[dict[str, Any]]:
    """拿到本镜时长之后，把分行提示词补齐成可以直接拼提示词的形态。

    规则（与界面上的联动规则一一对应）：

    * 首行起始秒固定 0；
    * 末行结束秒固定＝本镜时长；
    * 相邻行首尾相接：第 i 行结束秒＝第 i+1 行起始秒；
    * 所有秒数必须落在 ``[0, 本镜时长]``，起点严格递增。

    缺省的时间会被补齐（上一行结束秒 / 下一行起始秒），
    但**越界**和**不连续**会直接报错——这两类是用户填错了，必须让用户看见。
    """

    try:
        duration = max(0.0, float(duration_seconds))
    except (TypeError, ValueError):
        duration = 5.0
    rows = _normalise_prompt_rows(value, duration)
    if not rows:
        return []

    last_index = len(rows) - 1

    # 第一遍：越界检查。先查所有行的原始值，再谈补齐——
    # 「9 秒」比「不连续」更贴近用户真正填错的东西，报错要说人话。
    for index, row in enumerate(rows):
        label = f"第{index + 1}行"
        start = row["start"]
        end = row["end"]
        if start is not None and not (-_EPS <= start <= duration + _EPS):
            raise ValueError(f"{label}起始秒 {start:g} 超出本镜时长（0–{duration:g} 秒）")
        # 末行的结束秒是「由分镜时长决定」的固定值，不算用户填错，直接覆盖。
        if index != last_index and end is not None and not (-_EPS <= end <= duration + _EPS):
            raise ValueError(f"{label}结束秒 {end:g} 超出本镜时长（0–{duration:g} 秒）")

    # 第二遍：把时间轴串成一条首尾相接的链。
    previous_end = 0.0
    for index, row in enumerate(rows):
        label = f"第{index + 1}行"
        start = row["start"]
        end = row["end"]

        if index == 0:
            # 首行起始秒固定 0（界面里不可编辑）。
            start = 0.0
        elif start is None:
            start = previous_end
        elif start < previous_end - _EPS:
            raise ValueError(
                f"{label}起始秒 {start:g} 早于上一行结束秒 {previous_end:g}，"
                "分镜时间轴必须首尾相接"
            )

        if index == last_index:
            # 末行结束秒固定＝本镜时长（界面里不可编辑）。
            end = duration
        else:
            next_start = rows[index + 1]["start"]
            if end is None:
                end = next_start if next_start is not None else duration
            elif next_start is not None and abs(next_start - end) > _EPS:
                raise ValueError(
                    f"{label}结束秒 {end:g} 与下一行起始秒 {next_start:g} 不连续，"
                    "分镜时间轴必须首尾相接"
                )
            end = min(max(end, start), duration)

        row["start"] = round(start, 3)
        row["end"] = round(end, 3)
        previous_end = row["end"]
    return rows


def _normalise_slot(value: Any) -> dict[str, Any]:
    raw = value if isinstance(value, Mapping) else {}
    return {
        "pool_id": _text(raw.get("pool_id")).strip(),
        "enabled": _bool(raw.get("enabled")),
    }


def _normalise_slots(value: Any, count: int) -> list[dict[str, Any]]:
    """归一化一排素材位。

    位数不足补空位；**超出**节点上限的位**不截断**——
    截断会让「用户开了 10 张图」变成「悄悄丢掉第 10 张」，
    用户以为图都用上了，实际没生效。超限由 :func:`_validate_shot` 明确报错。
    """

    source = value if isinstance(value, list) else []
    result: list[dict[str, Any]] = []
    for index in range(max(count, len(source))):
        raw = source[index] if index < len(source) and isinstance(source[index], Mapping) else {}
        slot = _normalise_slot(raw)
        slot["include_audio"] = _bool(raw.get("include_audio"))
        result.append(slot)
    return result


def _normalise_frame_slot(value: Any) -> dict[str, Any]:
    slot = _normalise_slot(value)
    slot.pop("include_audio", None)
    return slot


# --------------------------------------------------------------------------- #
# 分镜
# --------------------------------------------------------------------------- #
def _default_camera() -> dict[str, str]:
    return {
        "shot_size": SHOT_SIZE_CHOICES[0],
        "movement": CAMERA_MOVEMENT_CHOICES[0],
        # 运镜焦点：下拉之外的自由文本（可 @ 素材），落在 detailed_description 的
        # Director note 里，与景别/运镜/速度/幅度并列。
        "movement_focus": "",
        "speed": CAMERA_SPEED_CHOICES[0],
        "motion_strength": MOTION_STRENGTH_CHOICES[0],
        "n_grid": N_GRID_CHOICES[0],
        "grid_order": GRID_ORDER_CHOICES[0],
    }


def _default_shot(index: int) -> dict[str, Any]:
    return {
        "id": f"shot-{index}",
        "title": f"镜头{index}",
        # 作者原版的默认模式就是多参（Ref2VA）：参考素材默认参与生成。
        "mode": "Ref2VA",
        "prompt_text": "",
        # 分行提示词：每一行是「起始秒 / 结束秒 / 提示词」。
        # 空列表表示还没分行（旧状态由 prompt_text 回填成一行）。
        "prompt_rows": [],
        # 创作方式（老字段）：工作台已不再暴露这个下拉，形态改由**行数**涌现
        # （一行＝单段描述，多行＝时间轴分行）。这里保留原值，供导演包往返与
        # 老包兼容，不再被界面消费。
        "input_style": "natural",
        # 「原样直通」老项目的一次性告警确认位：原文一直保留在 prompt_rows 里，
        # 只是输出改成官方三段／六段结构。用户点过「知道了」就不再提醒。
        "input_style_ack": False,
        "camera": _default_camera(),
        "continuity": {
            # 衔接方式：None＝跟随全局（globals.continuity_mode）。
            "mode": None,
            # 段间引导参数（移植自参考工作流）：None＝跟随全局。
            "context_frames": None,
            "context_mode": None,
            "context_redraw": None,
            "keep_tail": None,
            # 续镜基准：承接上一镜的哪个成片（None＝自动取最新）。
            "prev_output": None,
            # 「引用上段」开关已取消：硬切改由「独立分镜」表达，这里恒为真。
            "reference_prev": True,
        },
        # 声音与配乐：两个官方段 + 原声轨选择 + 逐路音频保留标记。
        "sound": {"environment": "", "music": "", "source_audio": "", "audio_markers": ["", "", ""]},
        "negative": _DEFAULT_NEGATIVE,
        "advanced_supplement": "",
        "production": {
            "duration_seconds": None,
            "steps": None,
            "seed": None,
            "aspect_ratio": None,
            "resolution": None,
            "scheduler": None,
            "reference_quality": None,
            # 逐镜静音覆盖：None＝跟随全局；True＝单独静音；False＝单独有声。
            "mute": None,
            # 逐镜声音模式覆盖：None＝跟随全局；否则 generate / source / mute。
            "audio_mode": None,
            # 逐镜二采模式覆盖：None＝跟随全局；否则 off/refine/upscale/latent_upscale。
            "second_pass_mode": None,
        },
        # 主体清单（逐条添加）：名称（身份短语）＋ 官方四类之一 ＋ 描述 ＋ 绑定的参考图。
        # 旧状态里的「参考人物 / 参考背景」用途桶在解析时迁移成这里的主体条目。
        "subjects": _default_subjects(),
        # 台词与画面文字（官方 base §5.4／§5.5）：逐镜结构化台词。
        "dialogue": _default_dialogue(),
        # 画面可见文字（官方要求原样保留，用英文双引号包住）。
        "visible_text": [],
        # 内联块参数（台词块／画面文字块）：按块 id 与正文里的块对应。
        # 正文是唯一真源，这里只是附着的设置（说话人／音色／时间……）。
        "inline_blocks": [],
        # 视觉保留四档：按素材池 id 存（不按序号 —— 删除靠前的素材不会串位）。
        "visual_markers": {},
        # 导入来的导演稿原文（六段），导出时原样带回；新写的镜头留空。
        "director_draft": "",
        "assets": {
            "images": [_default_slot() for _ in IMAGE_ROLES],
            "videos": [_default_slot() for _ in VIDEO_ROLES],
            "audios": [_default_slot() for _ in AUDIO_ROLES],
            "first_frame": _default_slot(),
            "last_frame": _default_slot(),
            # 被模式规则自动关掉的参考位（切回多参时恢复）。
            "auto_disabled": [],
        },
        "status": "pending",
        "last_output": None,
    }


def _normalise_camera(value: Any) -> dict[str, str]:
    """镜头参数：一律收成官方词，老值自动迁移。

    老项目里存的是旧中文档位（缓慢推近 / 轻微 / 先慢后快 …）。``_choice`` 对
    不认识的值是**抛错**，所以这里先过 ``migrate_camera_choices``（把旧运镜拆成
    官方运镜＋隐含速度、旧幅度改成官方幅度），再做宫格类校验。
    """

    raw = value if isinstance(value, Mapping) else {}
    migrated = migrate_camera_choices(raw)
    return {
        "shot_size": migrated["shot_size"],
        "movement": migrated["movement"],
        # 运镜焦点：自由文本，原样保留（允许 @别名）。
        "movement_focus": _text(raw.get("movement_focus")),
        "speed": migrated["speed"],
        # 键名沿用 motion_strength（历史兼容），语义＝官方运镜幅度 amplitude。
        "motion_strength": migrated["motion_strength"],
        "n_grid": _choice(raw.get("n_grid"), tuple(N_GRID_CHOICES), N_GRID_CHOICES[0], "宫格类型"),
        "grid_order": _choice(
            raw.get("grid_order"), tuple(GRID_ORDER_CHOICES), GRID_ORDER_CHOICES[0], "宫格顺序"
        ),
    }


def _normalise_context_frames(value: Any) -> int:
    """上下文帧数：取官方支持的最近一档（5 / 22 / 39 / 56）。"""

    try:
        number = int(float(value))
    except (TypeError, ValueError):
        number = DEFAULT_CONTEXT_FRAMES
    return min(CONTEXT_FRAME_CHOICES, key=lambda item: (abs(item - number), -item))


def _normalise_context_redraw(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = DEFAULT_CONTEXT_REDRAW
    number = max(MIN_CONTEXT_REDRAW, min(MAX_CONTEXT_REDRAW, number))
    return round(number, 2)


def _normalise_prev_output(value: Any) -> dict[str, Any] | None:
    """续镜基准：本镜要承接上一镜的**哪一个成片**。

    ``None`` ＝ 自动（优先上一镜的 ``last_output``，再退到成片账本里最新的、
    文件真实存在的那个 Take）。用户显式选过某一 Take 时，这里记它的文件名 /
    路径 / 序号。

    允许**只有 filename 没有 path**：导演包跨机器往返时路径一定不同，
    接收方按文件名去账本里认回本地路径。
    """

    raw = value if isinstance(value, Mapping) else {}
    path = str(raw.get("path") or "").strip().replace("\\", "/").strip("/")
    filename = str(raw.get("filename") or "").strip().replace("\\", "/")
    filename = filename.rsplit("/", 1)[-1]
    if not filename and path:
        filename = path.rsplit("/", 1)[-1]
    if not filename:
        return None
    try:
        take = int(raw.get("take") or 0)
    except (TypeError, ValueError):
        take = 0
    return {
        "filename": filename,
        "path": path,
        "take": max(0, take),
    }


def _normalise_continuity(value: Any) -> dict[str, Any]:
    """逐镜的衔接设置。

    mode 与段间引导参数都允许是 None：**None＝跟随全局**
    （globals.continuity_mode 与全局的段间引导默认值）。
    """
    raw = value if isinstance(value, Mapping) else {}
    mode = raw.get("mode")
    resolved_mode: str | None = None
    if mode is not None and str(mode).strip():
        text = str(mode).strip()
        # 旧四档文案先迁移到新五档，再校验；迁移后的值必然合法。
        text = LEGACY_CONTINUITY_MODES.get(text, text)
        resolved_mode = _choice(text, CONTINUITY_MODES, CONTINUITY_MODES[0], "衔接方式")
    return {
        "mode": resolved_mode,
        # 段间引导参数：None＝跟随全局。
        "context_frames": (
            None
            if raw.get("context_frames") is None
            else _normalise_context_frames(raw.get("context_frames"))
        ),
        "context_mode": (
            None
            if raw.get("context_mode") is None
            else _choice(raw.get("context_mode"), CONTEXT_MODES, DEFAULT_CONTEXT_MODE, "引导方式")
        ),
        "context_redraw": (
            None if raw.get("context_redraw") is None else _normalise_context_redraw(raw.get("context_redraw"))
        ),
        "keep_tail": None if raw.get("keep_tail") is None else _bool(raw.get("keep_tail", False), False),
        # 续镜基准：本镜承接上一镜的哪个成片；None＝自动取最新。
        # 只对本镜有意义（每镜的上一镜不同），所以不跟随全局。
        "prev_output": _normalise_prev_output(raw.get("prev_output")),
        # 「引用上段」开关已取消（硬切＝独立分镜）；这个字段只保留给旧状态。
        "reference_prev": True,
    }


def resolve_continuity_mode(
    shot: Mapping[str, Any],
    globals_block: Mapping[str, Any] | None = None,
) -> str:
    """本镜实际生效的衔接方式：逐镜优先，其次全局。

    逐镜 continuity.mode 为 None（跟随全局）时，取全局的 continuity_mode；
    两边都没有则回落到默认档「多参续镜」。
    """
    raw = (shot.get("continuity") or {}).get("mode")
    if raw is not None and str(raw).strip():
        return str(raw)
    global_mode = str((globals_block or {}).get("continuity_mode") or "").strip()
    return global_mode if global_mode in CONTINUITY_MODES else CONTINUITY_MULTI_REF_MODE


def _effective_continuity_mode(
    shot: Mapping[str, Any],
    globals_block: Mapping[str, Any] | None = None,
    index: int | None = None,
) -> tuple[str, bool]:
    """本镜生效的衔接方式，以及它是不是**逐镜自己写死**的。

    第一个镜头没有上一镜可承接：全局的「续镜 / 段间引导」在这里**静默失效**，
    退回第一档「独立分镜」——本镜自己的模式与参考素材保持不变，
    只是不注入任何来自上一镜的东西。

    逐镜自己写死的情况不兜底：那是用户明确选的，建图时报错让他自己改。
    （没有这个区分，全局设一次「段间引导」，第一个镜头就会把整条任务卡死。）
    """
    raw = str((shot.get("continuity") or {}).get("mode") or "").strip()
    explicit = bool(raw)
    mode = resolve_continuity_mode(shot, globals_block)
    if index == 1 and not explicit and mode in CONTINUITY_NEEDS_PREVIOUS:
        mode = CONTINUITY_INDEPENDENT_MODE
    return mode, explicit

def continuity_candidates(
    mode: str,
    index: int,
    globals_block: Mapping[str, Any] | None = None,
) -> list[str]:
    """这个镜头的镜头模式可以配哪几档衔接方式（冲突指引用）。

    候选 = { 与 mode 相容的档 } ∩ { 对第 index 镜真的生效的档 }：

    * 相容性来自 CONTINUITY_MODE_LOCKS（独立分镜对五个模式全都成立）；
    * 「有效性」指这一档能不能用 —— 首个镜头没有上一镜可承接，
      所以需要上一镜的四档（多参 / 首帧 / 尾帧 / 高级多参）对它无效。

    顺序是确定性的：全局档优先，其次按镜头模式的常见对应，
    「独立分镜」永远排最后（它是「放弃续镜」的兜底）。
    """

    target = str(mode or "")
    allowed = [
        item
        for item in CONTINUITY_MODES
        if target in (CONTINUITY_MODE_LOCKS.get(item) or MODES)
    ]
    if index <= 1:
        allowed = [item for item in allowed if item not in CONTINUITY_NEEDS_PREVIOUS]
    global_mode = str((globals_block or {}).get("continuity_mode") or "")
    preferred: list[str] = []
    if global_mode in allowed:
        preferred.append(global_mode)
    common = {
        "I2VA": CONTINUITY_FIRST_FRAME_MODE,
        "L2VA": CONTINUITY_LAST_FRAME_MODE,
    }.get(target)
    if common and common in allowed and common not in preferred:
        preferred.append(common)
    if target == "Ref2VA":
        order = (
            (CONTINUITY_CONTEXT_MODE, CONTINUITY_MULTI_REF_MODE)
            if global_mode == CONTINUITY_CONTEXT_MODE
            else (CONTINUITY_MULTI_REF_MODE, CONTINUITY_CONTEXT_MODE)
        )
        for item in order:
            if item in allowed and item not in preferred:
                preferred.append(item)
    rest = [item for item in allowed if item not in preferred]
    rest = [item for item in rest if item != CONTINUITY_INDEPENDENT_MODE]
    if CONTINUITY_INDEPENDENT_MODE in allowed:
        rest.append(CONTINUITY_INDEPENDENT_MODE)
    return preferred + rest


def continuity_conflicts(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """状态里所有「镜头模式 × 生效衔接方式」不相容的镜头。

    冲突是**派生状态**：不写进状态 JSON，也不进导演包。
    界面用它画红框、提示行与禁用生成按钮；后端在生成前用同一份判定拦截。

    每条返回：index 镜头序号（1 基）／mode 镜头模式／continuity 生效衔接方式／
    allowed 这一档允许的镜头模式／root 冲突根因（shot＝本镜自己写了档，
    global＝跟随全局）／candidates 这镜可以改成哪几档。
    """

    globals_block = state.get("globals") or {}
    conflicts: list[dict[str, Any]] = []
    for index, shot in enumerate(state.get("shots") or [], start=1):
        if not isinstance(shot, Mapping):
            continue
        mode = str(shot.get("mode") or "")
        continuity, explicit = _effective_continuity_mode(shot, globals_block, index)
        allowed = CONTINUITY_MODE_LOCKS.get(continuity) or MODES
        if mode in allowed:
            continue
        conflicts.append(
            {
                "index": index,
                "mode": mode,
                "continuity": continuity,
                "allowed": list(allowed),
                "root": "shot" if explicit else "global",
                "candidates": continuity_candidates(mode, index, globals_block),
            }
        )
    return conflicts


def _shot_index(state: Mapping[str, Any], shot: Mapping[str, Any]) -> int:
    """这个分镜在状态里的序号（1 基）；找不到时返回 0。"""
    shots = list(state.get("shots") or [])
    for position, item in enumerate(shots, start=1):
        if item is shot:
            return position
    for position, item in enumerate(shots, start=1):
        if isinstance(item, Mapping) and item == shot:
            return position
    return 0


def _normalise_sound(value: Any) -> dict[str, Any]:
    """声音与配乐：两个官方段 + 原声轨选择 + 逐路音频保留标记。

    * ``environment`` → ``overall_soundscape``（官方 1–4 句）
    * ``music`` → ``non_diegetic_music``（官方 1–3 句，没有就 ``N/A``）
    * ``source_audio`` → 「使用原声」时用哪一路当音轨：
      ``""``（自动）/ ``"video:N"``（第 N 个启用视频的原声）/ ``"audio:N"``（第 N 路启用声音）
    * ``audio_markers`` → 逐路覆盖音频保留四档；``""``＝按角色自动推导

    ``enabled`` 是历史死字段（没有任何读取方），解析时直接丢弃。
    """

    raw = value if isinstance(value, Mapping) else {}
    markers_raw = raw.get("audio_markers")
    markers: list[str] = []
    if isinstance(markers_raw, (list, tuple)):
        for item in list(markers_raw)[: len(AUDIO_ROLES)]:
            text = str(item or "").strip()
            markers.append(text if text in AUDIO_RETENTION_MARKERS else "")
    markers.extend([""] * (len(AUDIO_ROLES) - len(markers)))
    # 老项目存的是纯数字（第 N 路独立参考声音），normalise 会迁移成 ``audio:N``。
    source = normalise_source_audio(raw.get("source_audio"))
    return {
        "environment": _text(raw.get("environment")),
        "music": _text(raw.get("music")),
        "source_audio": source,
        "audio_markers": markers,
    }


def normalise_sound_block(value: Any) -> dict[str, Any]:
    """声音块的公开归一化入口（导演包导入等外部来源共用同一份值域校验）。"""

    return _normalise_sound(value)


def _normalise_production_override(value: Any) -> dict[str, Any]:
    raw = value if isinstance(value, Mapping) else {}
    duration = raw.get("duration_seconds")
    steps = raw.get("steps")
    seed = raw.get("seed")
    aspect = raw.get("aspect_ratio")
    resolution = raw.get("resolution")
    scheduler = raw.get("scheduler")
    reference_quality = raw.get("reference_quality")
    mute = raw.get("mute")
    audio_mode = raw.get("audio_mode")
    if audio_mode is not None:
        audio_mode = _choice(audio_mode, AUDIO_MODES, AUDIO_MODE_GENERATE, "声音模式")
    return {
        "duration_seconds": None if duration in (None, "") else _duration(duration),
        "steps": None if steps in (None, "") else _steps(steps),
        "seed": None if seed in (None, "") else _seed(seed),
        "aspect_ratio": None if aspect in (None, "") else _text(aspect),
        "resolution": None if resolution in (None, "") else _text(resolution),
        # 生成策略与参考素材策略也可以逐镜覆盖：留空＝跟随全局。
        "scheduler": None if scheduler in (None, "") else _text(scheduler),
        "reference_quality": None if reference_quality in (None, "") else _text(reference_quality),
        # 静音同样是三态：None＝跟随全局。
        "mute": None if mute is None else bool(mute),
        # 声音模式三态：None＝跟随全局。
        "audio_mode": audio_mode,
        # 二采模式三态以上：None/空串＝跟随全局，绝不能把 None 填成默认值。
        "second_pass_mode": _second_pass_mode(raw.get("second_pass_mode"), None),
    }


def _migrate_usage_from_slots(assets: Mapping[str, Any]) -> dict[str, list[str]]:
    """把旧状态里「按位置派用途」的素材搬进用途桶。

    旧规则：图位 0/1 是人物、图位 2..8 是场景与造型。
    迁移**只新增用途标注**，不改动素材位的启用状态——否则旧项目一打开，
    参考素材就会集体从 H3 里消失。

    音频位不再迁移（「参考背景声」已下线）。
    """

    usage = _default_usage()
    for index, slot in enumerate(assets.get("images") or []):
        if not slot.get("enabled") or not slot.get("pool_id"):
            continue
        bucket = "character" if index < 2 else "background"
        if slot["pool_id"] not in usage[bucket]:
            usage[bucket].append(slot["pool_id"])
    return usage


def _migrate_subjects_from_usage(
    usage: Mapping[str, Any] | None,
    tweaks: Mapping[str, Any] | None,
    pool: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """旧用途桶 → 新主体条目（一次性迁移）。

    * `character` → 人/动物/物，`background` → 场景/背景/环境；
    * 素材别名 → 主体名称（所以旧提示词里的 @别名 照样解析得到主体）；
    * 素材的微调文本 → 主体描述（旧的 "Refine: …" 语义并进描述里）。

    旧状态里的 `ambient` 桶不在映射表里 → 直接忽略，不报错。
    """

    pool_index = pool or {}
    usage_map = usage if isinstance(usage, Mapping) else {}
    tweaks_map = tweaks if isinstance(tweaks, Mapping) else {}
    subjects: list[dict[str, Any]] = []
    for bucket in USAGE_BUCKETS:
        category = USAGE_BUCKET_TO_CATEGORY.get(bucket, DEFAULT_SUBJECT_CATEGORY)
        for pool_id in usage_map.get(bucket) or []:
            text = _text(pool_id).strip()
            entry = pool_index.get(text)
            if entry is None:
                continue
            name = alias_key(entry.get("alias")) or alias_key(entry.get("filename"))
            subjects.append(
                {
                    "id": f"s{len(subjects) + 1}",
                    "name": name,
                    "category": category,
                    "description": _text(tweaks_map.get(text)).strip(),
                    "pool_ids": [text],
                }
            )
    return subjects


def _normalise_shot(
    value: Any,
    index: int,
    pool: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    raw = value if isinstance(value, Mapping) else {}
    assets_raw = raw.get("assets") if isinstance(raw.get("assets"), Mapping) else {}
    shot_id = _text(raw.get("id")).strip() or f"shot-{index}"
    last_output = raw.get("last_output") if isinstance(raw.get("last_output"), Mapping) else None
    assets = {
        "images": _normalise_slots(assets_raw.get("images"), len(IMAGE_ROLES)),
        "videos": _normalise_slots(assets_raw.get("videos"), len(VIDEO_ROLES)),
        "audios": _normalise_slots(assets_raw.get("audios"), len(AUDIO_ROLES)),
        "first_frame": _normalise_frame_slot(assets_raw.get("first_frame")),
        "last_frame": _normalise_frame_slot(assets_raw.get("last_frame")),
        # 被「模式不支持参考素材」自动关掉的那些位：切回多参时自动恢复，
        # 不能让用户在切模式的过程中悄悄丢掉自己的勾选。
        "auto_disabled": [
            _text(item).strip()
            for item in (
                assets_raw.get("auto_disabled")
                if isinstance(assets_raw.get("auto_disabled"), (list, tuple))
                else ()
            )
            if _text(item).strip()
        ],
    }
    usage_raw = raw.get("usage")
    usage = _migrate_usage_from_slots(assets) if usage_raw is None else _normalise_usage(usage_raw)
    # 主体条目是新的用途载体。旧状态没有这个字段 → 把旧用途桶迁移过来
    # （character → 人/动物/物，background → 场景/背景/环境，微调 → 描述）。
    subjects_raw = raw.get("subjects")
    if subjects_raw is None:
        subjects = _migrate_subjects_from_usage(
            usage,
            _normalise_usage_tweaks(raw.get("usage_tweaks")),
            pool,
        )
    else:
        subjects = _normalise_subjects(subjects_raw, pool)
    prompt_text = _text(raw.get("prompt_text"))
    prompt_rows = _normalise_prompt_rows(raw.get("prompt_rows"))
    if not prompt_rows and prompt_text.strip():
        # 旧状态只有一整段提示词：回填成一行，时间轴从 0 到本镜时长。
        prompt_rows = [{"start": 0.0, "end": None, "text": prompt_text}]
    elif prompt_rows and not prompt_text.strip():
        # 反向回填：只存了分行提示词时，纯文本视图按行拼出来
        # （旧工作流与导演包还在读这个字段，不能空着）。
        prompt_text = "\n".join(
            str(item.get("text") or "") for item in prompt_rows
        ).strip()
    return {
        "id": shot_id,
        "title": _text(raw.get("title")).strip() or f"镜头{index}",
        "mode": _choice(raw.get("mode"), MODES, "T2VA", "生成模式"),
        "prompt_text": prompt_text,
        "prompt_rows": prompt_rows,
        "input_style": _choice(raw.get("input_style"), INPUT_STYLES, "natural", "填写方式"),
        "input_style_ack": bool(raw.get("input_style_ack")),
        "camera": _normalise_camera(raw.get("camera")),
        "continuity": _normalise_continuity(raw.get("continuity")),
        "sound": _normalise_sound(raw.get("sound")),
        "negative": _negative(raw.get("negative")),
        "advanced_supplement": _text(raw.get("advanced_supplement")),
        "production": _normalise_production_override(raw.get("production")),
        "subjects": subjects,
        "dialogue": _normalise_dialogue(raw.get("dialogue")),
        "visible_text": _normalise_visible_text(raw.get("visible_text")),
        "inline_blocks": _normalise_inline_blocks(raw.get("inline_blocks")),
        "visual_markers": _normalise_visual_markers(raw.get("visual_markers")),
        "director_draft": _text(raw.get("director_draft")),
        "assets": assets,
        "status": _choice(raw.get("status"), SHOT_STATUSES, "pending", "分镜状态"),
        "last_output": dict(last_output) if last_output else None,
    }


# --------------------------------------------------------------------------- #
# 全局参数
# --------------------------------------------------------------------------- #
def _default_globals() -> dict[str, Any]:
    return {
        # 全局生成模式：与逐镜默认模式（Ref2VA）和默认全局档「多参续镜」一致。
        "mode": "Ref2VA",
        "aspect_ratio": "16:9 横屏",
        "resolution": "480p",
        "duration_seconds": 5.0,
        "steps": 12,
        "seed": -1,
        "scheduler": SCHEDULER_LABELS[0],
        "gpu_profile": "自动检测GPU",
        # 历史字段：界面上的「生成路线」菜单已删除，路线改由 Turbo 权重推导。
        "model_profile": "standard",
        "reference_quality": "match",
        "acceleration": ACCELERATIONS[0],
        # 一镜结束是否卸载模型、清空显存。
        "unload_between_shots": UNLOAD_BETWEEN_SHOTS[0],
        # 全局提示词：所有镜头共用，排在各镜提示词之前。
        "prompt_text": "",
        # 全局静音：勾选后所有镜头都不加载声音核心，输出无音轨 mp4。
        "mute": False,
        # 全局声音模式：生成声音 / 使用原声 / 静音。
        # 逐镜可以用 production.audio_mode 覆盖（None＝跟随全局）。
        "audio_mode": AUDIO_MODE_GENERATE,
        # 全局衔接方式：所有镜头默认用这一档。
        # 逐镜可以在「分镜参数」里覆盖（None＝跟随全局）。
        # 默认「多参续镜」：上一镜尾帧作为额外参考帧，参考素材照常开启。
        "continuity_mode": CONTINUITY_MULTI_REF_MODE,
        # 高级多参续镜（段间引导）的全局默认值。
        # 逐镜没有单独设置时（None）就用这一份。
        "context_frames": DEFAULT_CONTEXT_FRAMES,
        "context_mode": DEFAULT_CONTEXT_MODE,
        "context_redraw": DEFAULT_CONTEXT_REDRAW,
        "keep_tail": False,
        "reference_prev": True,
        # 二采（第二次采样 / 精修）：默认关闭，参数白名单归一。
        "second_pass_mode": "off",
        "second_pass": _default_second_pass(),
        # 手动点名的模型文件：留空＝自动。
        # 多参与其余四种模式用不同家族的主模型，分开点名才不会拿错权重。
        "model_files": {
            "main_ref2va": "",
            "main_fl2va": "",
            "language": "",
            "vision": "",
            "audio": "",
            # Turbo 加速权重按家族拆成两个下拉：镜头只会拿到自己家族的权重，
            # 「Turbo 权重不支持某模式」的报错路径因此自然消失。
            "lora_ref2va": "",
            "lora_fl2va": "",
            # 二采组件：潜空间放大权重 / 二采 UNET / 二采 LoRA。
            "latent_upscale": "",
            "refine_model": "",
            "refine_lora": "",
        },
    }


def _normalise_model_files(value: Any) -> dict[str, str]:
    raw = value if isinstance(value, Mapping) else {}
    # 旧状态只有一个 ``main``：按文件名自动分派到两个家族的主模型里，
    # 旧工作流打开后不会报错，也不会悄悄换掉用户选过的权重。
    legacy = _text(raw.get("main")).strip()
    ref2va = _text(raw.get("main_ref2va")).strip()
    fl2va = _text(raw.get("main_fl2va")).strip()
    if legacy:
        if not ref2va and not fl2va:
            lowered = legacy.lower()
            if "ref2va" in lowered or "ref2v" in lowered:
                ref2va = legacy
            else:
                fl2va = legacy
        elif not ref2va and "ref2va" in legacy.lower():
            ref2va = legacy
        elif not fl2va and "ref2va" not in legacy.lower():
            fl2va = legacy
    # Turbo 权重：旧状态只有一个 ``lora``，按文件名里的家族落到对应桶里。
    legacy_lora = _text(raw.get("lora")).strip()
    lora_ref2va = _text(raw.get("lora_ref2va")).strip()
    lora_fl2va = _text(raw.get("lora_fl2va")).strip()
    if legacy_lora:
        family = turbo_family(legacy_lora)
        if family == "ref2va" and not lora_ref2va:
            lora_ref2va = legacy_lora
        elif family == "fl2va" and not lora_fl2va:
            lora_fl2va = legacy_lora
        elif not lora_ref2va and not lora_fl2va:
            # 看不出家族的旧权重放到 fl2va 桶：文生/首帧/首尾帧/尾帧都能用，
            # 多参镜不会误挂不兼容的权重。
            lora_fl2va = legacy_lora
    return {
        "main_ref2va": ref2va,
        "main_fl2va": fl2va,
        "language": _text(raw.get("language")).strip(),
        "vision": _text(raw.get("vision")).strip(),
        "audio": _text(raw.get("audio")).strip(),
        "lora_ref2va": lora_ref2va,
        "lora_fl2va": lora_fl2va,
        "latent_upscale": _text(raw.get("latent_upscale")).strip(),
        "refine_model": _text(raw.get("refine_model")).strip(),
        "refine_lora": _text(raw.get("refine_lora")).strip(),
    }


def turbo_step_cap(lora_name: str) -> int:
    """Turbo 权重文件的步数上限；不是 Turbo 权重或看不出步数时返回 0。

    ``minimax_h3_ref2v_turbo_4step_...`` → 4，``..._turbo_8step_...`` → 8。
    """

    match = TURBO_STEP_PATTERN.search(str(lora_name or ""))
    return int(match.group(1)) if match else 0


def turbo_family(lora_name: str) -> str:
    """Turbo 权重属于哪个模式家族：``ref2va`` / ``fl2va`` / 空。"""

    name = str(lora_name or "").lower()
    if "ref2v" in name:
        return "ref2va"
    if "fl2v" in name:
        return "fl2va"
    return ""


def allowed_modes_for_lora(lora_name: str) -> tuple[str, ...]:
    """所选 Turbo 权重支持哪些模式；不挂权重时五种模式都支持。"""

    family = turbo_family(lora_name)
    if family == "ref2va":
        return ("Ref2VA",)
    if family == "fl2va":
        return ("T2VA", "I2VA", "FL2VA", "L2VA")
    return MODES


def effective_steps_for(steps: Any, lora_name: str) -> int:
    """实际采样步数：``min(参数步数, 权重上限)``。

    枚举里已经有 4 步了（4 步权重可以直接选 4），但**下压仍然保留**：
    选了 8/10/12… 又挂上 4 步权重时，按权重上限静默跑 4 步，不报错也不改界面值。
    这里只保证「参数步数」是一个正整数；参数非法时回落到默认 12 步。
    """

    try:
        base = int(steps)
    except (TypeError, ValueError):
        base = 12
    if base <= 0:
        base = 12
    cap = turbo_step_cap(lora_name)
    if cap > 0 and base > cap:
        return cap
    return base


def _normalise_globals(value: Any) -> dict[str, Any]:
    raw = value if isinstance(value, Mapping) else {}
    return {
        "mode": _choice(raw.get("mode"), MODES, "Ref2VA", "生成模式"),
        "aspect_ratio": _choice(raw.get("aspect_ratio"), tuple(ASPECT_RATIOS), "16:9 横屏", "画面比例"),
        "resolution": _choice(raw.get("resolution"), RESOLUTIONS, "480p", "分辨率档位"),
        "duration_seconds": _duration(raw.get("duration_seconds"), 5.0),
        "steps": _steps(raw.get("steps"), 12),
        "seed": _seed(raw.get("seed"), -1),
        "scheduler": _choice(raw.get("scheduler"), SCHEDULER_LABELS, SCHEDULER_LABELS[0], "生成策略"),
        # 运行档位（显卡）已从界面删除：一律按实际显卡自动检测。
        # 旧工作流里存的档位值会被忽略，避免界面上已经删掉的选项还在生效。
        "gpu_profile": "自动检测GPU",
        "model_profile": _choice(raw.get("model_profile"), MODEL_PROFILES, "standard", "模型路线"),
        "reference_quality": _choice(raw.get("reference_quality"), REFERENCE_QUALITIES, "match", "参考素材策略"),
        "acceleration": _choice(raw.get("acceleration"), ACCELERATIONS, ACCELERATIONS[0], "加速策略"),
        "unload_between_shots": _choice(
            # 老项目里存的「自动（模式家族变化时）」已取消：先迁到现档再校验，
            # 否则老项目一打开就报「每镜卸载策略」不合法。
            LEGACY_UNLOAD_BETWEEN_SHOTS.get(
                _text(raw.get("unload_between_shots")).strip(),
                raw.get("unload_between_shots"),
            ),
            UNLOAD_BETWEEN_SHOTS,
            UNLOAD_BETWEEN_SHOTS[0],
            "每镜卸载策略",
        ),
        "prompt_text": _text(raw.get("prompt_text")),
        "mute": _bool(raw.get("mute"), False),
        "audio_mode": _choice(
            raw.get("audio_mode"), AUDIO_MODES, AUDIO_MODE_GENERATE, "声音模式"
        ),
        "continuity_mode": _choice(
            LEGACY_CONTINUITY_MODES.get(
                str(raw.get("continuity_mode") or "").strip(),
                raw.get("continuity_mode"),
            ),
            CONTINUITY_MODES,
            CONTINUITY_MULTI_REF_MODE,
            "衔接方式",
        ),
        "context_frames": _normalise_context_frames(raw.get("context_frames")),
        "context_mode": _choice(
            raw.get("context_mode"), CONTEXT_MODES, DEFAULT_CONTEXT_MODE, "引导方式"
        ),
        "context_redraw": _normalise_context_redraw(raw.get("context_redraw")),
        "keep_tail": _bool(raw.get("keep_tail", False), False),
        "reference_prev": True,
        "second_pass_mode": _second_pass_mode(raw.get("second_pass_mode"), "off"),
        "second_pass": normalise_second_pass(raw.get("second_pass")),
        "model_files": _normalise_model_files(raw.get("model_files")),
    }


# --------------------------------------------------------------------------- #
# 默认状态 / 迁移
# --------------------------------------------------------------------------- #
def default_control_desk_state() -> dict[str, Any]:
    """返回一份可以直接使用的 v2 默认状态。"""

    return {
        "schema": CONTROL_DESK_SCHEMA,
        "product_version": PRODUCT_VERSION,
        "project": {"name": "", "episode": 1, "scene": 1},
        "globals": _default_globals(),
        "shots": [_default_shot(1)],
        "materials": {"pool": []},
        "ui": {
            "active_shot": "shot-1",
            "active_asset_tab": "images",
            "focus_index": 1,
        },
        "run_plan": "all",
    }


def _migrate_v1_to_v2(raw: Mapping[str, Any]) -> dict[str, Any]:
    """把作者体验版（v1）状态迁移到 v2。"""

    director = raw.get("director") if isinstance(raw.get("director"), Mapping) else {}
    production = director.get("production") if isinstance(director.get("production"), Mapping) else {}
    camera = director.get("camera") if isinstance(director.get("camera"), Mapping) else {}
    sound = director.get("sound") if isinstance(director.get("sound"), Mapping) else {}
    shot_meta = director.get("shot") if isinstance(director.get("shot"), Mapping) else {}
    assets_raw = raw.get("assets") if isinstance(raw.get("assets"), Mapping) else {}

    pool: list[dict[str, Any]] = []
    index = _pool_index(pool)

    def _import_slot(raw_slot: Any, kind: str) -> dict[str, Any]:
        if not isinstance(raw_slot, Mapping):
            return _default_slot()
        filename = _text(raw_slot.get("filename")).strip()
        if not filename:
            return _default_slot()
        alias = _text(raw_slot.get("bound_image_alias")).strip().lstrip("@")
        entry = _default_pool_entry(len(pool) + 1, kind, filename, alias)
        pool.append(entry)
        index[entry["id"]] = entry
        return {"pool_id": entry["id"], "enabled": _bool(raw_slot.get("enabled"))}

    shot = _default_shot(1)
    shot["mode"] = _choice(director.get("mode"), MODES, "Ref2VA", "生成模式")
    shot["prompt_text"] = _text(director.get("prompt_text"))
    shot["camera"] = _normalise_camera(camera)
    shot["sound"] = _normalise_sound(sound)
    shot["negative"] = _negative(director.get("negative"))
    shot["advanced_supplement"] = _text(director.get("advanced_supplement"))
    shot["assets"]["images"] = [
        _import_slot(slot, "image") for slot in (assets_raw.get("images") or [])
    ]
    shot["assets"]["videos"] = [
        _import_slot(slot, "video") for slot in (assets_raw.get("videos") or [])
    ]
    shot["assets"]["audios"] = [
        _import_slot(slot, "audio") for slot in (assets_raw.get("audios") or [])
    ]
    shot["assets"]["first_frame"] = _import_slot(assets_raw.get("first_frame"), "image")
    shot["assets"]["last_frame"] = _import_slot(assets_raw.get("last_frame"), "image")

    globals_block = _default_globals()
    globals_block.update(
        {
            "mode": shot["mode"],            "aspect_ratio": _text(production.get("aspect_ratio"), "16:9 横屏"),
            "resolution": _text(production.get("resolution"), "480p"),
            "duration_seconds": _duration(production.get("duration_seconds"), 5.0),
            "steps": _steps(production.get("steps"), 12),
            "seed": _seed(production.get("seed"), -1),
            "scheduler": _text(production.get("scheduler"), SCHEDULER_LABELS[0]),
            "gpu_profile": _text(production.get("gpu_profile"), "自动检测GPU"),
            "model_profile": _text(production.get("model_profile"), "standard"),
            "reference_quality": _text(production.get("reference_quality"), "match"),
        }
    )

    ui_raw = raw.get("ui") if isinstance(raw.get("ui"), Mapping) else {}
    project = {
        "name": _project_name(shot_meta.get("project")),
        # 「第几集 / 第几场」已经从界面删掉：这里固定为 1，只为兼容旧工作流。
        "episode": 1,
        "scene": 1,
    }

    migrated = default_control_desk_state()
    migrated["project"] = project
    migrated["globals"] = globals_block
    migrated["shots"] = [shot]
    migrated["materials"] = {"pool": pool}
    migrated["ui"] = {
        "active_shot": shot["id"],
        "active_asset_tab": _text(ui_raw.get("active_asset_tab"), "images") or "images",
        "focus_index": 1,
    }
    migrated["run_plan"] = "all"
    return migrated


# --------------------------------------------------------------------------- #
# 校验
# --------------------------------------------------------------------------- #
def _validate_reference_durations(items: list[dict[str, Any]], label: str) -> None:
    enabled = [item for item in items if item["enabled"]]
    measured = [item["duration_seconds"] for item in enabled if item["duration_seconds"] > 0]
    for index, item in enumerate(enabled, start=1):
        duration = item["duration_seconds"]
        if duration and not MIN_REFERENCE_SECONDS <= duration <= MAX_REFERENCE_SECONDS:
            raise ValueError(f"{label}{index}时长为{duration:.2f}秒；H3要求每段为2到15秒")
    if measured and len(measured) == len(enabled) and sum(measured) > MAX_REFERENCE_TOTAL_SECONDS + 1e-6:
        raise ValueError(f"{label}总时长不能超过15秒，当前为{sum(measured):.2f}秒")


def _apply_continuity_rules(
    shot: dict[str, Any],
    label: str,
    continuity_mode: str | None = None,
) -> None:
    """按衔接方式锁定分镜的镜头模式，并关掉用不上的参考位。

    continuity_mode 是**解析后**的衔接方式（逐镜优先，其次全局）；
    不传时退回逐镜自身的设置。

    锁定规则（见 CONTINUITY_MODE_LOCKS）：
      · 多参续镜      → 锁定多参模式；
      · 首帧续镜      → 锁定首帧模式；
      · 尾帧续镜      → 锁定尾帧模式；
      · 高级多参续镜  → 与多参续镜同规则，锁定多参模式；
      · 独立分镜      → 不锁，所有模式都行。
    **不再改写镜头模式**（模式优先语义）：模式与档位不兼容时保留用户选的值，
    由 ``continuity_conflicts`` 报冲突、生成前拦截 —— 系统不替用户做决定。
    """

    mode = continuity_mode or shot["continuity"]["mode"] or CONTINUITY_MULTI_REF_MODE
    if not CONTINUITY_MODE_LOCKS.get(mode):
        return
    assets = shot["assets"]
    autos = assets.setdefault("auto_disabled", [])
    # 只有多参模式会把参考素材送进 H3；其余模式下一律关掉，
    # 否则建图时会报「该模式不会使用参考素材」。
    #
    # 但**关掉不等于取消勾选**：被系统关掉的那几位记在 ``auto_disabled`` 里，
    # 切回多参模式时自动恢复。以前是直接置 False 且不记账——切一次模式再切回来，
    # 用户勾好的参考素材就全没勾了，而且没有任何提示。
    if shot["mode"] != "Ref2VA":
        for slot in (*assets["images"], *assets["videos"], *assets["audios"]):
            if not slot.get("pool_id"):
                continue
            if slot.get("enabled"):
                slot["enabled"] = False
                if slot["pool_id"] not in autos:
                    autos.append(slot["pool_id"])
        return
    if autos:
        for slot in (*assets["images"], *assets["videos"], *assets["audios"]):
            if slot.get("pool_id") in autos:
                slot["enabled"] = True
        assets["auto_disabled"] = []


def _validate_shot(
    shot: dict[str, Any],
    index: int,
    pool: Mapping[str, dict[str, Any]],
    globals_block: Mapping[str, Any] | None = None,
) -> None:
    label = f"镜头{index}"
    # 衔接方式：逐镜优先，其次全局；首镜继承全局时静默失效（见 _effective_continuity_mode）。
    continuity_mode, _explicit = _effective_continuity_mode(shot, globals_block, index)
    _apply_continuity_rules(shot, label, continuity_mode)

    # 提示词是否填写属于"生成前"的要求，由 control_desk_graph 在建图时检查；
    # 状态解析保持宽容，界面才能在空状态下正常打开。

    images = shot["assets"]["images"]
    videos = shot["assets"]["videos"]
    audios = shot["assets"]["audios"]
    first = shot["assets"]["first_frame"]
    last = shot["assets"]["last_frame"]

    for slot in images + videos + audios:
        if slot["pool_id"] and slot["pool_id"] not in pool:
            raise ValueError(f"{label}引用了不存在的素材：{slot['pool_id']}")

    resolved_videos = [_resolve_pool_entry(pool, slot) for slot in videos if slot["enabled"]]
    resolved_audios = [_resolve_pool_entry(pool, slot) for slot in audios if slot["enabled"]]
    _validate_reference_durations(resolved_videos, "参考视频")
    _validate_reference_durations(resolved_audios, "参考声音")

    enabled_references = [
        slot
        for slot in (*images, *videos, *audios)
        if slot["enabled"] and slot["pool_id"]
    ]
    if len(enabled_references) > MAX_REFERENCE_FILES:
        raise ValueError(f"{label}的图片、视频和声音合计不能超过{MAX_REFERENCE_FILES}个文件")
    # 每类素材的开启数量上限＝节点槽位上限（九图 / 三视频 / 三声音）。
    # 槽位本身就那么多位，这里再兜一道，避免将来有人绕过槽位直接塞引用。
    for group_slots, limit, group_label in (
        (images, len(IMAGE_ROLES), "图片"),
        (videos, len(VIDEO_ROLES), "视频"),
        (audios, len(AUDIO_ROLES), "声音"),
    ):
        count = len([slot for slot in group_slots if slot["enabled"] and slot["pool_id"]])
        if count > limit:
            raise ValueError(f"{label}启用的{group_label}参考不能超过{limit}个（节点上限）")

    mode = shot["mode"]
    # 「首帧续镜」的帧由上一镜尾帧在建图时注入，不要求用户手动绑定。
    first_from_previous = continuity_mode == CONTINUITY_FIRST_FRAME_MODE
    # 「尾帧续镜」同理：本镜尾帧由上一镜尾帧注入。
    last_from_previous = continuity_mode == CONTINUITY_LAST_FRAME_MODE
    if mode == "I2VA" and not first_from_previous:
        if not first["enabled"] or not first["pool_id"]:
            raise ValueError(f"{label}是首帧模式，需要在素材栏上传并启用首帧")
    if mode == "FL2VA":
        if not first_from_previous and (not first["enabled"] or not first["pool_id"]):
            raise ValueError(f"{label}是首尾帧模式，需要同时上传并启用首帧与尾帧")
        if not last["enabled"] or not last["pool_id"]:
            raise ValueError(f"{label}是首尾帧模式，需要同时上传并启用首帧与尾帧")
    if mode == "L2VA" and not last_from_previous:
        if not last["enabled"] or not last["pool_id"]:
            raise ValueError(f"{label}是尾帧模式，需要在素材栏上传并启用尾帧")
    if mode != "Ref2VA" and enabled_references:
        # 只有多参模式会把参考图/参考视频/参考声音送进 H3。
        # 这里必须报错而不是悄悄忽略：否则用户会看到"成片与参考素材毫无关系"。
        raise ValueError(
            f"{label}是{mode_label(mode)}模式，不会使用参考素材；"
            f"请把该镜切成「多参」，或关闭这{len(enabled_references)}项参考素材"
        )
    # 「多参模式至少要有一项参考素材」放在建图阶段检查（只针对本次要生成的镜头），
    # 状态解析保持宽容，界面才能在空状态下正常打开。


def mode_label(mode: str) -> str:
    """把内部模式代码翻译成界面上的中文名。"""

    return {
        "T2VA": "文生",
        "I2VA": "首帧",
        "FL2VA": "首尾帧",
        "L2VA": "尾帧",
        "Ref2VA": "多参",
    }.get(str(mode), str(mode))


def _resolve_pool_entry(pool: Mapping[str, dict[str, Any]], slot: Mapping[str, Any]) -> dict[str, Any]:
    """取素材池里那条记录，并补上 ``enabled``。

    调用方传进来的已经是「启用的槽位」，所以这里返回的条目一律算启用；
    少了这个键，参考时长校验会把它当成未启用而报 KeyError。
    """

    entry = pool.get(slot.get("pool_id", ""))
    if entry is None:
        return {"duration_seconds": 0.0, "enabled": True}
    resolved = dict(entry)
    resolved["enabled"] = True
    return resolved


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def parse_control_desk_state(value: Any = None) -> dict[str, Any]:
    """把任意来源的状态解析成合法的 v2 状态。"""

    if value is None or value == "":
        raw = default_control_desk_state()
    else:
        raw = _mapping(value)

    schema = _text(raw.get("schema")).strip()
    if schema in LEGACY_CONTROL_DESK_SCHEMAS:
        raw = _migrate_v1_to_v2(raw)
    elif schema in LEGACY_RENAMED_CONTROL_DESK_SCHEMAS:
        # 同代改名：只认新的 schema 字段，其余数据一字不动。
        raw = {**raw, "schema": CONTROL_DESK_SCHEMA}
    elif schema and schema != CONTROL_DESK_SCHEMA:
        raise ValueError(f"不支持的总控台状态版本：{schema}")

    globals_block = _normalise_globals(raw.get("globals"))
    project_raw = raw.get("project") if isinstance(raw.get("project"), Mapping) else {}
    project = {
        "name": _project_name(project_raw.get("name")),
        # 「第几集 / 第几场」已经从界面删掉：这里固定为 1，只为兼容旧工作流。
        "episode": 1,
        "scene": 1,
    }

    materials_raw = raw.get("materials") if isinstance(raw.get("materials"), Mapping) else {}
    pool = _normalise_pool(materials_raw.get("pool"))
    pool_index = _pool_index(pool)

    shots_raw = raw.get("shots") if isinstance(raw.get("shots"), list) else []
    shots = [
        _normalise_shot(item, index, pool_index)
        for index, item in enumerate(shots_raw, start=1)
    ]
    if not shots:
        shots = [_default_shot(1)]

    turbo_lora = str((globals_block.get("model_files") or {}).get("lora") or "")
    allowed_modes = allowed_modes_for_lora(turbo_lora)

    for index, shot in enumerate(shots, start=1):
        _validate_shot(shot, index, pool_index, globals_block)

    ui_raw = raw.get("ui") if isinstance(raw.get("ui"), Mapping) else {}
    active_shot = _text(ui_raw.get("active_shot")).strip() or shots[0]["id"]
    if not any(shot["id"] == active_shot for shot in shots):
        active_shot = shots[0]["id"]
    focus_index = _positive_int(ui_raw.get("focus_index"), 1)
    if focus_index > len(shots):
        focus_index = len(shots)

    run_plan = _text(raw.get("run_plan"), "all").strip() or "all"

    return {
        "schema": CONTROL_DESK_SCHEMA,
        "product_version": PRODUCT_VERSION,
        "project": project,
        "globals": globals_block,
        "shots": shots,
        "materials": {"pool": pool},
        "ui": {
            "active_shot": active_shot,
            "active_asset_tab": _text(ui_raw.get("active_asset_tab"), "images") or "images",
                "focus_index": focus_index,
        },
        "run_plan": run_plan,
    }


# --------------------------------------------------------------------------- #
# 派生数据
# --------------------------------------------------------------------------- #
def merge_prompt_text(global_text: Any, shot_text: Any) -> str:
    """把全局提示词与本镜提示词拼成最终送进导演台的正文。

    顺序固定为「全局 → 本镜」：全局是所有镜头共用的总设定（人物身份、画风、
    世界观），本镜是这一镜的具体内容。空段不会留下多余换行。
    """

    parts = [str(global_text or "").strip(), str(shot_text or "").strip()]
    return "\n".join(part for part in parts if part)


def resolve_shot_config(
    state: Mapping[str, Any],
    shot: Mapping[str, Any],
    index: int | None = None,
) -> dict[str, Any]:
    """把全局参数与分镜覆盖合并成一份生效配置。"""

    globals_block = state.get("globals") or {}
    override = shot.get("production") or {}
    config = {
        "mode": _text(shot.get("mode"), globals_block.get("mode", "Ref2VA")),
        "aspect_ratio": override.get("aspect_ratio") or globals_block.get("aspect_ratio"),
        "resolution": override.get("resolution") or globals_block.get("resolution"),
        "duration_seconds": override.get("duration_seconds") or globals_block.get("duration_seconds"),
        "steps": override.get("steps") or globals_block.get("steps"),
        "seed": override.get("seed") if override.get("seed") is not None else globals_block.get("seed", -1),
        "scheduler": override.get("scheduler") or globals_block.get("scheduler"),
        "gpu_profile": globals_block.get("gpu_profile"),
        "model_profile": globals_block.get("model_profile"),
        "reference_quality": override.get("reference_quality") or globals_block.get("reference_quality"),
        "acceleration": globals_block.get("acceleration"),
        "model_files": dict(globals_block.get("model_files") or {}),
        "camera": dict(shot.get("camera") or {}),
        "continuity": dict(shot.get("continuity") or {}),
        "sound": dict(shot.get("sound") or {}),
        "negative": _text(shot.get("negative")),
        "advanced_supplement": _text(shot.get("advanced_supplement")),
        "global_prompt_text": _text(globals_block.get("prompt_text")),
        "prompt_text": merge_prompt_text(globals_block.get("prompt_text"), shot.get("prompt_text")),
        "usage_tweaks": dict(shot.get("usage_tweaks") or {}),
        "assets": shot.get("assets") or {},
    }
    config["resolution"] = _choice(config["resolution"], RESOLUTIONS, "480p", "分辨率档位")
    config["aspect_ratio"] = _choice(config["aspect_ratio"], tuple(ASPECT_RATIOS), "16:9 横屏", "画面比例")
    config["duration_seconds"] = _duration(config["duration_seconds"], 5.0)
    config["steps"] = _steps(config["steps"], 12)
    config["scheduler"] = _choice(config["scheduler"], SCHEDULER_LABELS, SCHEDULER_LABELS[0], "生成策略")
    config["reference_quality"] = _choice(
        config["reference_quality"], REFERENCE_QUALITIES, "match", "参考素材策略"
    )
    # Turbo 权重：按镜头模式家族取对应那个下拉里的权重。
    # 多参（Ref2VA）走 ref2va 家族，其余四种模式走 fl2va 家族——
    # 镜头只可能拿到自己家族的权重，「Turbo 权重不支持某模式」的报错因此消失。
    model_files = config.get("model_files") or {}
    turbo_lora = ""
    if config["mode"] == "Ref2VA":
        turbo_lora = str(model_files.get("lora_ref2va") or "")
    else:
        turbo_lora = str(model_files.get("lora_fl2va") or "")
    config["turbo_lora"] = turbo_lora
    config["turbo_step_cap"] = turbo_step_cap(turbo_lora)
    config["allowed_modes"] = allowed_modes_for_lora(turbo_lora)
    config["steps"] = effective_steps_for(config["steps"], turbo_lora)
    # 静音：全局勾选＝所有镜头静音；逐镜可以单独覆盖（True/False）。
    # 新的声音模式三选一（生成声音 / 使用原声 / 静音）优先级更高；
    # 旧的静音布尔仍然兼容：逐镜静音＝mute，逐镜"单独有声"＝不静音。
    global_audio = _choice(
        globals_block.get("audio_mode"), AUDIO_MODES, AUDIO_MODE_GENERATE, "声音模式"
    )
    if bool(globals_block.get("mute")):
        global_audio = AUDIO_MODE_MUTE
    mute_override = override.get("mute")
    audio_override = override.get("audio_mode")
    if audio_override is not None:
        audio_mode = str(audio_override)
    elif mute_override is True:
        audio_mode = AUDIO_MODE_MUTE
    elif mute_override is False:
        # 旧状态里的「单独有声」：全局若是静音，则这一镜回到生成声音。
        audio_mode = (
            AUDIO_MODE_GENERATE if global_audio == AUDIO_MODE_MUTE else global_audio
        )
    else:
        audio_mode = global_audio
    config["audio_mode"] = audio_mode
    config["mute"] = audio_mode == AUDIO_MODE_MUTE
    # 「使用原声」/「对口型」但这一镜根本没有可用参考音频：运行期会回退成生成声音。
    # 这里先算出来，界面据此提前告警（不阻断），提示词也不会再空头写 audio reuse。
    config["source_audio_missing"] = bool(
        audio_mode in AUDIO_SOURCE_MODES and not source_audio_available(shot)
    )
    # 分行提示词：拿到本镜时长后补齐（末行结束＝时长，相邻行首尾相接）。
    rows = _resolve_prompt_rows(shot.get("prompt_rows"), config["duration_seconds"])
    config["prompt_rows"] = rows
    # 衔接方式与段间引导参数：逐镜没设置（None）时用全局的。
    continuity = config["continuity"]
    shot_index = index if index is not None else _shot_index(state, shot)
    config["continuity_mode"], config["continuity_mode_explicit"] = _effective_continuity_mode(
        shot, globals_block, shot_index
    )
    global_frames = globals_block.get("context_frames")
    global_context_mode = globals_block.get("context_mode")
    global_redraw = globals_block.get("context_redraw")
    global_keep_tail = globals_block.get("keep_tail")
    global_reference_prev = globals_block.get("reference_prev")
    frames = continuity.get("context_frames")
    config["context_frames"] = int(
        frames
        if frames is not None
        else (DEFAULT_CONTEXT_FRAMES if global_frames is None else global_frames)
    )
    context_mode = continuity.get("context_mode")
    config["context_mode"] = str(
        context_mode
        if context_mode is not None
        else (DEFAULT_CONTEXT_MODE if global_context_mode is None else global_context_mode)
    )
    redraw = continuity.get("context_redraw")
    config["context_redraw"] = float(
        redraw
        if redraw is not None
        else (DEFAULT_CONTEXT_REDRAW if global_redraw is None else global_redraw)
    )
    keep_tail = continuity.get("keep_tail")
    config["keep_tail"] = bool(
        keep_tail if keep_tail is not None else bool(global_keep_tail)
    )
    # 「引用上段」开关已经取消：硬切改由「独立分镜」这一档表达，
    # 段间引导一旦选中就一定引用上一镜。这里保留字段只为兼容旧状态。
    config["reference_prev"] = True
    # 主模型按模式家族分流：多参用 ref2va 家族，其余四种用 fl2va 家族。
    main_key = "main_ref2va" if config["mode"] == "Ref2VA" else "main_fl2va"
    config["main_model"] = str(model_files.get(main_key) or "")
    # 二采生效配置：逐镜覆盖优先，否则跟随全局；目标画布按一采宽高比与 megapixels 推算。
    effective_mode = _second_pass_mode(override.get("second_pass_mode"), None)
    if effective_mode is None:
        effective_mode = _second_pass_mode(globals_block.get("second_pass_mode"), "off")
    second_pass = normalise_second_pass(globals_block.get("second_pass"))
    try:
        base_width, base_height = resolve_h3_dimensions(
            config["aspect_ratio"], config["resolution"]
        )
    except (KeyError, TypeError, ValueError):
        base_width, base_height = 864, 480
    target_width, target_height = second_pass_target_canvas(
        base_width, base_height, second_pass["megapixels"]
    )
    config["effective_second_pass"] = {
        **second_pass,
        "mode": effective_mode,
        "target_width": target_width,
        "target_height": target_height,
    }
    return config


def resolve_run_shots(state: Mapping[str, Any]) -> list[int]:
    """把 ``run_plan`` 解析成要生成的镜头序号列表（1 基）。"""

    shots = state.get("shots") or []
    total = len(shots)
    plan = _text(state.get("run_plan"), "all").strip() or "all"
    if plan.lower() == "all":
        return list(range(1, total + 1))
    selected: list[int] = []
    for chunk in re.split(r"[,，\s]+", plan):
        if not chunk:
            continue
        try:
            index = int(chunk)
        except ValueError:
            continue
        if 1 <= index <= total and index not in selected:
            selected.append(index)
    return sorted(selected)


def shot_pool_entries(state: Mapping[str, Any], shot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """返回该分镜已启用素材的池条目（按图片/视频/声音顺序）。"""

    pool = _pool_index(_normalise_pool((state.get("materials") or {}).get("pool")))
    assets = shot.get("assets") or {}
    entries: list[dict[str, Any]] = []
    for group in ("images", "videos", "audios"):
        for slot in assets.get(group) or []:
            if not slot.get("enabled"):
                continue
            entry = pool.get(slot.get("pool_id", ""))
            if entry is not None:
                entries.append(entry)
    for key in ("first_frame", "last_frame"):
        slot = assets.get(key) or {}
        if not slot.get("enabled"):
            continue
        entry = pool.get(slot.get("pool_id", ""))
        if entry is not None:
            entries.append(entry)
    return entries


def normalise_material_pool(value: Any) -> list[dict[str, Any]]:
    """公开的素材池归一化入口（供素材导入接口复用同一套编号规则）。"""

    return _normalise_pool(value)


def find_pool_entry_by_alias(state: Mapping[str, Any], token: str) -> dict[str, Any] | None:
    """按别名或文件名主干查找素材池条目（供前端 @ 联动使用）。

    比对前先把两边都**归一成同一个别名**：历史素材池里可能存着带空格的别名，
    归一之后 @引用照样绑得上。
    """

    needle = alias_key(token)
    if not needle:
        return None
    pool = _normalise_pool((state.get("materials") or {}).get("pool"))
    for entry in pool:
        if alias_key(entry["alias"]) == needle:
            return entry
    for entry in pool:
        if entry["filename"] == needle:
            return entry
    for entry in pool:
        if _alias_from_filename(entry["filename"]) == needle:
            return entry
    return None


# --------------------------------------------------------------------------- #
# 逐镜执行计划
# --------------------------------------------------------------------------- #
#: 衔接方式 → 尾帧来源。
CONTINUITY_SOURCE_NONE = "none"
#: 上一镜尾帧 → 本镜首帧口（多参续镜 / 首帧续镜）。
CONTINUITY_SOURCE_PREVIOUS = "previous_tail"
#: 上一镜尾帧 → 本镜尾帧口（尾帧续镜）。L2VA 只有尾帧一个帧口。
CONTINUITY_SOURCE_PREVIOUS_LAST = "previous_tail_last"
CONTINUITY_SOURCE_MANUAL = "manual_first_frame"
#: 段间引导：上一镜的音画潜空间钉进下一镜。
CONTINUITY_SOURCE_CONTEXT = "segment_context"


def _pool_lookup(state: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return _pool_index(_normalise_pool((state.get("materials") or {}).get("pool")))


def source_audio_available(shot: Mapping[str, Any]) -> bool:
    """这一镜能不能取到「原声」。

    运行期 ``_select_source_audio`` 的判定顺序是「参考视频原声 → 独立参考音频」，
    所以只要有任一条**已开启**的参考视频勾了「同时参考原声」，或任一路**已开启**的
    参考声音绑了素材，就说明取得到。供提示词层与前端告警共用。
    """

    assets = shot.get("assets") or {}
    for slot in assets.get("videos") or ():
        if isinstance(slot, Mapping) and slot.get("enabled") and slot.get("include_audio"):
            return True
    for slot in assets.get("audios") or ():
        if isinstance(slot, Mapping) and slot.get("enabled") and str(slot.get("pool_id") or "").strip():
            return True
    return False


def resolve_source_audio(
    references: Mapping[str, Any],
    selection: Any = "",
) -> dict[str, Any]:
    """「使用原声」到底会用哪一路 —— 与运行期 ``_select_source_audio`` **同规则**。

    规则本体在 ``h3_reference_pack.select_source_audio``（预览、运行期、状态层共用一份），
    这里只负责把它换算成提示词里的 ``<Audio N>`` 与告警所需的字段。
    """

    videos = [item for item in (references.get("videos") or ()) if isinstance(item, Mapping)]
    audios = [item for item in (references.get("audios") or ()) if isinstance(item, Mapping)]
    soundtrack_slots = [int(item.get("slot") or 0) for item in videos if item.get("include_audio")]
    audio_slots = [int(item.get("slot") or 0) for item in audios]

    picked = select_source_audio(selection, soundtrack_slots, audio_slots)
    token = f"<Audio {picked['token_index']}>" if picked["token_index"] else ""
    return {
        "requested": picked["requested"],
        "effective": (
            f"{picked['kind']}:{picked['index']}" if picked["kind"] and picked["index"] else ""
        ),
        "kind": picked["kind"],
        "index": picked["index"],
        "token": token,
        "fallback": picked["fallback"],
        "problem": picked["problem"],
    }


def _apply_source_audio_retention(
    references: dict[str, Any],
    config: Mapping[str, Any],
    mode: str = "Ref2VA",
) -> None:
    """「使用原声」实际会用的那一路 → 保留标记强制 ``fully_copy``。

    官方语义：``fully_copy`` ＝原信号直接做成片音轨。这一步必须在**生成 references
    的地方**做（而不是只改提示词），运行期建图与提示词预览才会拿到同一份标记。

    注意：**没显式指定时也要动作** —— 运行期会回退到第一路可用原声，提示词必须
    跟着把它写成 ``fully_copy``，否则会出现「按只借音色写、实际却当整轨用」。
    视频原声天然就是 ``fully_copy``，只有独立参考声音需要覆盖。

    **一个成片只能有一路音轨**（第 42 节）：目标那一路 ``fully_copy``，其余每一路
    （参考视频原声与独立参考声音一视同仁）一律降成 ``reference`` —— 用户手动把
    第二路选成 ``fully_copy`` / ``partially_copy`` 也不例外：运行期只取一路，
    多写的「原样复用成片音轨」就是撒谎。
    """

    if str(config.get("audio_mode") or "") not in AUDIO_SOURCE_MODES:
        return
    if str(mode or "Ref2VA") != "Ref2VA":
        return
    kind = str(config.get("source_audio_kind") or "")
    try:
        slot_number = int(config.get("source_audio_index") or 0)
    except (TypeError, ValueError):
        slot_number = 0
    # 只有一路能当「最终音轨」。其余参考视频原声降成 reference：
    # 它们的信号不进入成片，只作为画面/氛围的条件参考，不能也写 fully_copy。
    for item in references.get("videos") or ():
        if not isinstance(item, Mapping) or not item.get("include_audio"):
            continue
        if kind == "video" and int(item.get("slot") or 0) == slot_number:
            continue
        item["audio_retention"] = "reference"
    # 独立参考声音同理：目标那一路整轨复用，其余一律降成「仅作参考」。
    # 目标不是独立声音时（比如选了视频原声），独立声音同样不许声明整轨。
    for item in references.get("audios") or ():
        if not isinstance(item, Mapping):
            continue
        try:
            position = int(item.get("slot") or 0)
        except (TypeError, ValueError):
            continue
        if kind == "audio" and position == slot_number:
            item["retention"] = "fully_copy"
        else:
            item["retention"] = "reference"


def _apply_generate_audio_retention(
    references: dict[str, Any],
    config: Mapping[str, Any],
    mode: str = "Ref2VA",
) -> None:
    """「生成声音」模式下：**任何一路都不许声明复用**。

    生成声音的成片音轨是模型自己生成的（运行期不复制参考信号），所以
    ``fully_copy`` / ``partially_copy`` 这两档在运行期根本做不到 —— 写进提示词
    就是撒谎（第 40 节确立的原则：提示词不许撒谎）。

    这一步把用户选中的复用档收敛成 ``reference``（只借音色/氛围）：参考视频原声
    与独立参考声音一视同仁；「主参考」那一路也是 ``reference``（它只是本镜的主导
    音色来源，不是成片音轨）。
    """

    if str(config.get("audio_mode") or "") != AUDIO_MODE_GENERATE:
        return
    if str(mode or "Ref2VA") != "Ref2VA":
        return
    for item in references.get("videos") or ():
        if not isinstance(item, Mapping) or not item.get("include_audio"):
            continue
        # 参考视频原声在生成模式下只作氛围/画面参考，不做成片音轨。
        item["audio_retention"] = "reference"
    for item in references.get("audios") or ():
        if not isinstance(item, Mapping):
            continue
        stored = str(item.get("retention") or "").strip()
        if stored in ("fully_copy", "partially_copy"):
            item["retention"] = "reference"


def _collect_references(
    shot: Mapping[str, Any],
    pool: Mapping[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """收集该分镜已启用的图片、视频、声音素材。

    **不再按位置派用途**：图片的用途来自用户显式标注的用途桶
    （出镜人物 / 参考背景）；没有进桶的素材只占编号，不产生任何用途句。
    视频维持现状——节点自带用途下拉。

    每条素材还会带上 ``tweak``：该素材的微调提示词（追加到用途声明句里）。
    """

    assets = shot.get("assets") or {}
    # 主体 → 绑定的图片：一张图可以同时属于多个主体（官方 §2.1 允许）。
    subjects = shot.get("subjects") or []
    subject_by_pool: dict[str, list[dict[str, Any]]] = {}
    for subject in subjects:
        for pool_id in subject.get("pool_ids") or []:
            subject_by_pool.setdefault(str(pool_id), []).append(subject)
    result: dict[str, list[dict[str, Any]]] = {"images": [], "videos": [], "audios": []}
    for group, roles in (
        ("images", IMAGE_ROLES),
        ("videos", VIDEO_ROLES),
        ("audios", AUDIO_ROLES),
    ):
        slots = assets.get(group) or []
        # 编号按**开启顺序**（紧凑的 1、2、3…），不是槽位下标。
        #
        # 槽位数组中间可能有空位（旧项目、导演包导入、手工改过的状态），
        # 按下标编号会算出「第一个启用的图是 <Picture 2>」这种编号：
        # * 建图时 picture_1 没接东西，官方节点会判「图片参考必须连续接入」；
        # * 槽位默认别名（@主角身份）也会对不上号。
        used = 0
        for slot in slots:
            if not slot.get("enabled"):
                continue
            entry = pool.get(slot.get("pool_id", ""))
            if entry is None:
                continue
            used += 1
            role = ""
            bound_subjects = subject_by_pool.get(entry["id"], []) if group == "images" else []
            if group != "images":
                role = roles[used - 1] if used - 1 < len(roles) else roles[-1]
            item = {
                "slot": used,
                "role": role,
                "pool_id": entry["id"],
                "filename": entry["filename"],
                "alias": entry["alias"],
                "duration_seconds": entry.get("duration_seconds", 0.0),
                # 主体归属：一张图可属多个主体（官方 §2.1）。
                "subject_ids": [str(subject.get("id") or "") for subject in bound_subjects],
                "subject_names": [str(subject.get("name") or "") for subject in bound_subjects],
            }
            if group in ("images", "videos"):
                # 视觉保留四档覆盖：按**素材池 id** 索引（不是序号），
                # 删除靠前的素材后其余素材的档位不会串位。
                marker = str((shot.get("visual_markers") or {}).get(entry["id"]) or "")
                item["retention"] = marker if marker in VISUAL_RETENTION_MARKERS else ""
            if group == "videos":
                item["include_audio"] = bool(slot.get("include_audio"))
                # 视频原声默认 fully_copy；「使用原声」选了别的路时会被降成 reference
                # （见 _apply_source_audio_retention），避免两路都声明「作为最终音轨」。
                item["audio_retention"] = ""
            if group == "audios":
                # 逐路保留标记覆盖：下标＝**已开启声音的顺序**（1 起），空串＝按角色自动推导。
                markers = (shot.get("sound") or {}).get("audio_markers") or []
                position = used - 1
                marker = str(markers[position] or "") if position < len(markers) else ""
                item["retention"] = marker if marker in AUDIO_RETENTION_MARKERS else ""
            result[group].append(item)
    return result


def _resolve_subject_tokens(
    subjects: Sequence[Mapping[str, Any]],
    references: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """把主体绑定的素材池 id 换成官方编号（``<Picture N>``）。

    编号按**开启顺序**（紧凑的 1、2、3…），与参考素材包、建图接入顺序
    完全一致——预览与运行期因此拿到同一份 ``<Subject N>`` ↔ ``<Picture N>`` 映射。
    """

    token_by_pool: dict[str, str] = {}
    for item in references.get("images") or []:
        pool_id = str(item.get("pool_id") or "").strip()
        if not pool_id:
            continue
        try:
            index = int(item.get("slot") or 0)
        except (TypeError, ValueError):
            index = 0
        if index > 0:
            token_by_pool[pool_id] = f"<Picture {index}>"
    resolved: list[dict[str, Any]] = []
    for subject in subjects or ():
        if not isinstance(subject, Mapping):
            continue
        item = dict(subject)
        tokens: list[str] = []
        for pool_id in subject.get("pool_ids") or []:
            token = token_by_pool.get(str(pool_id).strip())
            if token and token not in tokens:
                tokens.append(token)
        item["picture_tokens"] = tokens
        resolved.append(item)
    return resolved


def _collect_frame(
    slot: Mapping[str, Any] | None,
    pool: Mapping[str, dict[str, Any]],
) -> dict[str, Any] | None:
    if not slot or not slot.get("enabled"):
        return None
    entry = pool.get(slot.get("pool_id", ""))
    if entry is None:
        return None
    return {
        "pool_id": entry["id"],
        "filename": entry["filename"],
        "alias": entry["alias"],
    }


def resolve_control_desk_plan(state: Mapping[str, Any]) -> dict[str, Any]:
    """把 v2 状态解析成逐镜执行计划。

    这是纯计算：只读状态，不访问文件系统，也不依赖 ComfyUI 运行时。
    建图阶段（``control_desk_graph``）再据此落成真实的节点连线。
    """

    shots = list(state.get("shots") or [])
    if not shots:
        raise ValueError("总控台至少需要一个镜头")
    pool = _pool_lookup(state)
    run_indices = resolve_run_shots(state)
    if not run_indices:
        raise ValueError("请至少选择一个要生成的镜头")

    focus_index = int((state.get("ui") or {}).get("focus_index") or 1)
    if focus_index < 1 or focus_index > len(shots):
        focus_index = 1
    output_index = focus_index if focus_index in run_indices else run_indices[-1]

    entries: list[dict[str, Any]] = []
    for index in run_indices:
        shot = shots[index - 1]
        config = resolve_shot_config(state, shot, index)
        mode = str(config["mode"])
        allowed_modes = config.get("allowed_modes") or MODES
        turbo_lora = str(config.get("turbo_lora") or "")
        if turbo_lora and mode not in allowed_modes:
            # 正常情况下不会走到这里：Turbo 权重按家族分流，镜头只拿自己家族的权重。
            # 仍然保留这道闸，防止有人手工把不兼容的权重塞进另一个桶。
            raise ValueError(
                f"所选 Turbo 权重「{turbo_lora}」不支持镜头{index}的{mode_label(mode)}模式；"
                f"它只支持{'、'.join(mode_label(item) for item in allowed_modes)}"
            )
        # 衔接方式：逐镜优先，其次全局（resolve_shot_config 已经解析好）。
        continuity_mode = str(config.get("continuity_mode") or CONTINUITY_MULTI_REF_MODE)
        # 模式优先：镜头模式与生效衔接方式不相容 → 直接拦下。
        # 不静默改写任何一方（模式不改、档位也不改），把决定权交回用户。
        allowed_continuity_modes = CONTINUITY_MODE_LOCKS.get(continuity_mode) or MODES
        if mode not in allowed_continuity_modes:
            raise ValueError(
                f"镜头{index}：镜头模式「{mode_label(mode)}」({mode}) 与 生效衔接方式"
                f"「{continuity_mode}」冲突，请改其中一项后再生成"
            )
        previous_index = index - 1 if index > 1 else None

        if continuity_mode == CONTINUITY_INDEPENDENT_MODE:
            # 独立分镜：完全硬切，不承接上一镜的任何东西。
            source = CONTINUITY_SOURCE_NONE
        elif continuity_mode == CONTINUITY_MULTI_REF_MODE:
            # 多参续镜：上一镜尾帧作为额外参考帧送入，多参考素材保持开启。
            source = CONTINUITY_SOURCE_PREVIOUS
        elif continuity_mode == CONTINUITY_FIRST_FRAME_MODE:
            # 首帧续镜：上一镜尾帧作为本镜首帧。
            source = CONTINUITY_SOURCE_PREVIOUS
        elif continuity_mode == CONTINUITY_LAST_FRAME_MODE:
            # 尾帧续镜：上一镜尾帧作为本镜尾帧（L2VA 唯一的帧口）。
            source = CONTINUITY_SOURCE_PREVIOUS_LAST
        elif continuity_mode == CONTINUITY_CONTEXT_MODE:
            # 高级多参续镜（段间引导）：上一镜的音画潜空间作为上下文钉进本镜。
            source = CONTINUITY_SOURCE_CONTEXT
        else:
            source = CONTINUITY_SOURCE_NONE

        if source in (
            CONTINUITY_SOURCE_PREVIOUS,
            CONTINUITY_SOURCE_PREVIOUS_LAST,
            CONTINUITY_SOURCE_CONTEXT,
        ) and previous_index is None:
            raise ValueError(
                f"镜头{index}选择了{'续镜' if source != CONTINUITY_SOURCE_CONTEXT else '段间引导'}，"
                f"但它是第一个镜头，没有可以承接的上一镜"
            )

        assets = shot.get("assets") or {}
        references = _collect_references(shot, pool)
        # 静音镜头不出音轨：参考声音与视频原声一起摘掉。
        # 提示词（<Audio N> 定义句 / retention_analysis / audio reuse 前缀）与建图
        # 共用这一份 references，所以两边会同时消失，不会「界面静音、提示词里还在写」。
        if config["mute"]:
            references["audios"] = []
            for item in references["videos"]:
                item["include_audio"] = False
        # 「使用原声」/「对口型」实际会在运行期选中的那一路 → 写进 config，并据此落成 fully_copy。
        # 预览与建图共用同一份 config.references，运行期因此不会选到另一条音轨。
        if config["audio_mode"] in AUDIO_SOURCE_MODES and not config["mute"]:
            if mode == "Ref2VA":
                info = resolve_source_audio(
                    references, (config.get("sound") or {}).get("source_audio")
                )
                config.update(
                    source_audio_requested=info["requested"],
                    source_audio_effective=info["effective"],
                    source_audio_kind=info["kind"],
                    source_audio_index=info["index"],
                    source_audio_token=info["token"],
                    source_audio_fallback=info["fallback"],
                    source_audio_problem=info["problem"],
                )
                config["source_audio_missing"] = info["problem"] == "none"
            else:
                config.update(
                    source_audio_requested="",
                    source_audio_effective="",
                    source_audio_kind="",
                    source_audio_index=0,
                    source_audio_token="",
                    source_audio_fallback=False,
                    source_audio_problem="base_mode",
                    source_audio_missing=True,
                )
        elif not config["mute"] and mode == "Ref2VA":
            # 生成声音：同一批字段含义变成「本镜主参考」（第 42 节）。
            # 「自动」＝不锁定主参考（各路按素材角色推导）；显式指定但那一路已经
            # 不在 → 告警并忽略，**不回退到视频原声**（生成模式没有原声轨可回退）。
            info = resolve_source_audio(
                references, (config.get("sound") or {}).get("source_audio")
            )
            if not info["requested"]:
                config.update(
                    source_audio_requested="",
                    source_audio_effective="",
                    source_audio_kind="",
                    source_audio_index=0,
                    source_audio_token="",
                    source_audio_fallback=False,
                    source_audio_problem="",
                    source_audio_missing=False,
                )
            elif info["fallback"]:
                # 指定的那一路已经不在候选里：忽略（不当主参考），但记下问题供界面告警。
                config.update(
                    source_audio_requested=info["requested"],
                    source_audio_effective="",
                    source_audio_kind="",
                    source_audio_index=0,
                    source_audio_token="",
                    source_audio_fallback=True,
                    source_audio_problem="selected_missing",
                    source_audio_missing=False,
                )
            else:
                config.update(
                    source_audio_requested=info["requested"],
                    source_audio_effective=info["effective"],
                    source_audio_kind=info["kind"],
                    source_audio_index=info["index"],
                    source_audio_token=info["token"],
                    source_audio_fallback=False,
                    source_audio_problem="",
                    source_audio_missing=False,
                )
        else:
            config.update(
                source_audio_requested="",
                source_audio_effective="",
                source_audio_kind="",
                source_audio_index=0,
                source_audio_token="",
                source_audio_fallback=False,
                source_audio_problem="",
                source_audio_missing=False,
            )
        _apply_source_audio_retention(references, config, mode)
        _apply_generate_audio_retention(references, config, mode)
        reference_total = sum(len(references.get(group) or []) for group in ("images", "videos", "audios"))
        if mode == "Ref2VA" and reference_total == 0:
            # 多参模式没有参考素材就没有意义。必须在这里明确报错，
            # 不能悄悄退化成文生，否则成片会和参考素材完全无关。
            if config["mute"]:
                raise ValueError(
                    f"镜头{index}是静音镜头，参考声音不参与生成；本镜没有其它参考素材。"
                    f"请补一张参考图/参考视频，或把该镜的声音模式改成「生成声音」"
                )
            raise ValueError(
                f"镜头{index}是多参模式，但没有任何已启用的参考素材；"
                f"请在左栏绑定至少一张参考图/参考视频/参考声音，"
                f"或把该镜改成「文生」模式"
            )
        # 内联块（提示词正文里的台词／画面文字块）：块区域先换成占位符，
        # 内核编译出官方句后再**就地**换回去 —— 引导语原样保留（用户写的正文不动）。
        inline_rows, inline_dialogue, inline_visible, _inline_warnings = compile_inline_blocks(
            config.get("prompt_rows") or [],
            shot.get("inline_blocks") or [],
        )
        entries.append(
            {
                "index": index,
                "shot_id": str(shot.get("id") or f"shot-{index}"),
                "title": str(shot.get("title") or f"镜头{index}"),
                "mode": mode,
                "input_style": str(shot.get("input_style") or "natural"),
                "prompt_text": str(shot.get("prompt_text") or ""),
                "prompt_rows": inline_rows,
                # 台词与画面文字（官方 base §5.4／§5.5）：旧抽屉数据继续按原样编译
                # （老项目零改动），内联块的条目排在后面。
                "dialogue": merge_dialogue_blocks(shot.get("dialogue") or {}, inline_dialogue),
                "visible_text": [*list(shot.get("visible_text") or []), *inline_visible],
                "config": config,
                "continuity_mode": continuity_mode,
                "continuity_source": source,
                "previous_index": previous_index
                if source
                in (
                    CONTINUITY_SOURCE_PREVIOUS,
                    CONTINUITY_SOURCE_PREVIOUS_LAST,
                    CONTINUITY_SOURCE_CONTEXT,
                )
                else None,
                "references": references,
                # 主体清单：名称（身份短语）＋ 类目 ＋ 描述 ＋ 绑定的参考图。
                # 编号（<Subject N>）由参考包统一算，界面与内核共用同一份。
                "subjects": _resolve_subject_tokens(
                    shot.get("subjects") or [], references
                ),
                "first_frame": _collect_frame(assets.get("first_frame"), pool),
                "last_frame": _collect_frame(assets.get("last_frame"), pool),
            }
        )

    return {
        "run_indices": list(run_indices),
        "output_index": output_index,
        "focus_index": focus_index,
        "shots": entries,
        "project": dict(state.get("project") or {}),
        "globals": dict(state.get("globals") or {}),
    }


#: 素材类型 → 分镜里的素材分组。
_ASSET_GROUPS_BY_KIND = {
    "image": "images",
    "video": "videos",
    "audio": "audios",
}


def _bind_pool_entry(shot: dict[str, Any], entry: Mapping[str, Any]) -> bool:
    """把素材池条目绑定到分镜的素材位并启用；已绑过就复用那个位置。"""

    assets = shot.get("assets") or {}
    group = _ASSET_GROUPS_BY_KIND.get(str(entry.get("kind") or ""), "images")
    slots = assets.get(group) or []
    for slot in slots:
        if slot.get("pool_id") == entry.get("id"):
            slot["enabled"] = True
            return True
    free = next((slot for slot in slots if not slot.get("pool_id")), None)
    if free is None:
        return False
    free["pool_id"] = entry["id"]
    free["enabled"] = True
    return True


#: 提示词里 @引用的切词规则：``@`` 后面连续的非空白、非标点字符算一个引用。
_MENTION_PATTERN = re.compile(r"@([^\s，。；、,;:：!！?？@\"'（）()\[\]]+)")


def _mention_tokens(text: str) -> set[str]:
    """把提示词里的 ``@引用`` 切成**规范化**后的别名集合。

    归一是必须的：提示词里可能写全名（带扩展名），素材池里存的是主干别名，
    两边不归一就永远对不上，``@素材`` 会静默失效（不报错、素材也不生效）。
    """

    tokens = {alias_key(token) for token in _MENTION_PATTERN.findall(str(text or ""))}
    tokens.discard("")
    return tokens


def _entry_names(entry: Mapping[str, Any]) -> set[str]:
    """一条素材能被哪些名字引用到（别名 / 文件名 / 文件名主干）。"""

    names = {alias_key(entry.get("alias")), alias_key(entry.get("filename"))}
    names.discard("")
    return names


def activate_mentioned_materials(state: Mapping[str, Any]) -> dict[str, Any]:
    """把提示词里 ``@文件名`` 提到的素材自动置为「参与本次生成」。

    这是纯函数：返回一份新的状态，原状态不被修改。
    全局提示词里的 @素材 对**所有镜头**生效：本镜提示词里的 @素材 只影响本镜。
    """

    result = json.loads(json.dumps(state, ensure_ascii=False))
    pool = _pool_lookup(result)
    shots = result.get("shots") or []
    pool_entries = list((result.get("materials") or {}).get("pool") or [])
    global_prompt = str((result.get("globals") or {}).get("prompt_text") or "")
    global_tokens = _mention_tokens(global_prompt)
    for shot in shots:
        prompt = str(shot.get("prompt_text") or "")
        tokens = _mention_tokens(prompt)
        assets = shot.get("assets") or {}
        for group in ("images", "videos", "audios"):
            for slot in assets.get(group) or []:
                entry = pool.get(slot.get("pool_id", ""))
                if entry is None:
                    continue
                if _entry_names(entry) & tokens:
                    slot["enabled"] = True
        # 提示词里 @到主体 → 开启这个主体绑定的参考图（主体是逐镜的，
        # 全局提示词只认素材，不在这里处理）。
        for subject in shot.get("subjects") or []:
            names = {alias_key(subject.get("name"))}
            names.discard("")
            if not (names & tokens):
                continue
            for pool_id in subject.get("pool_ids") or []:
                entry = pool.get(str(pool_id))
                if entry is None:
                    continue
                _bind_pool_entry(shot, entry)
        # 全局 @素材：每一镜都绑上并启用，界面上不用再逐镜重复绑一次。
        for entry in pool_entries:
            if _entry_names(entry) & global_tokens:
                _bind_pool_entry(shot, entry)
    return result


__all__ = [
    "ACCELERATIONS",
    "AUDIO_MODES",
    "AUDIO_MODE_LABELS",
    "mode_label",
    "AUDIO_MODE_GENERATE",
    "AUDIO_MODE_LIPSYNC",
    "AUDIO_MODE_MUTE",
    "AUDIO_MODE_SOURCE",
    "AUDIO_SOURCE_MODES",
    "AUDIO_ROLES",
    "BRAND",
    "CONTEXT_FRAME_CHOICES",
    "CONTEXT_MODES",
    "CONTINUITY_CONTEXT_MODE",
    "CONTINUITY_MODES",
    "CONTINUITY_SOURCE_CONTEXT",
    "CONTINUITY_SOURCE_MANUAL",
    "CONTINUITY_SOURCE_NONE",
    "CONTINUITY_SOURCE_PREVIOUS",
    "CONTINUITY_SOURCE_PREVIOUS_LAST",
    "CONTROL_DESK_SCHEMA",
    "DEFAULT_CONTEXT_FRAMES",
    "DEFAULT_CONTEXT_MODE",
    "DEFAULT_CONTEXT_REDRAW",
    "DURATION_STEP_SECONDS",
    "IMAGE_ROLES",
    "LEGACY_CONTROL_DESK_SCHEMAS",
    "LEGACY_RENAMED_CONTROL_DESK_SCHEMAS",
    "MAX_DURATION_SECONDS",
    "MAX_REFERENCE_FILES",
    "MAX_REFERENCE_SECONDS",
    "MAX_REFERENCE_TOTAL_SECONDS",
    "MIN_DURATION_SECONDS",
    "MIN_REFERENCE_SECONDS",
    "MODES",
    "MODEL_PROFILES",
    "MODEL_PROFILE_MODES",
    "PRODUCT_VERSION",
    "RESOLUTIONS",
    "SECOND_PASS_MODES",
    "SECOND_PASS_SEED_MODES",
    "SECOND_PASS_UPSCALE_METHODS",
    "ROLE_AMBIENT",
    "ROLE_BACKGROUND",
    "ROLE_CHARACTER",
    "CONTINUITY_MODE_LOCKS",
    "CONTINUITY_INDEPENDENT_MODE",
    "CONTINUITY_MULTI_REF_MODE",
    "CONTINUITY_FIRST_FRAME_MODE",
    "CONTINUITY_LAST_FRAME_MODE",
    "LEGACY_CONTINUITY_MODES",
    "STEPS",
    "USAGE_BUCKETS",
    "USAGE_BUCKET_KINDS",
    "USAGE_BUCKET_LABELS",
    "VIDEO_ROLES",
    "activate_mentioned_materials",
    "default_control_desk_state",
    "find_pool_entry_by_alias",
    "normalise_material_pool",
    "normalise_second_pass",
    "parse_control_desk_state",
    "resolve_control_desk_plan",
    "resolve_run_shots",
    "resolve_shot_config",
    "second_pass_target_canvas",
    "shot_pool_entries",
]
