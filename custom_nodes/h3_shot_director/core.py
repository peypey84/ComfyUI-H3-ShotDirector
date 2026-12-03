"""Pure, dependency-free rules for the H3 分镜工作台 workflow.

This module intentionally does not import ComfyUI or torch so that the product
rules can be tested before the custom nodes are installed into a runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Iterable, Mapping, Sequence

try:
    from .brand import OUTPUT_ROOT
    from .h3_official_vocab import (
        CAMERA_AMPLITUDES,
        CAMERA_MOTION_TYPES,
        CAMERA_SPEEDS,
        LEGACY_MOTION_IR_MAP,
        LEGACY_MOVEMENT_MAP,
        SHOT_SIZE_PHRASES,
        normalise_amplitude,
        normalise_motion_type,
        normalise_shot_size,
        normalise_speed,
    )
    from .mention_core import compile_connected_mentions
except ImportError:  # direct pure-module tests
    from brand import OUTPUT_ROOT  # type: ignore[no-redef]
    from h3_official_vocab import (  # type: ignore[no-redef]
        CAMERA_AMPLITUDES,
        CAMERA_MOTION_TYPES,
        CAMERA_SPEEDS,
        LEGACY_MOTION_IR_MAP,
        LEGACY_MOVEMENT_MAP,
        SHOT_SIZE_PHRASES,
        normalise_amplitude,
        normalise_motion_type,
        normalise_shot_size,
        normalise_speed,
    )
    from mention_core import compile_connected_mentions  # type: ignore[no-redef]


FPS = 24
H3_FRAME_BASE = 5
H3_FRAME_STRIDE = 17
MAX_PICTURE_COUNT = 9
MAX_REFERENCE_AUDIO_COUNT = 3

DURATION_CHOICES = (5, 10, 15)
MIN_DURATION_SECONDS = 2.0
MAX_DURATION_SECONDS = 15.0
# 4 步只属于 Ref2VA 4 步 Turbo 路线（euler + simple 调度器），
# 标准路线仍然走 8/10/12/15/20 步。
STEP_CHOICES = (4, 8, 10, 12, 15, 20)
GPU_CHOICES = (
    "自动检测GPU",
    "RTX 4090D 48GB",
    "RTX 4090 48GB",
    "RTX 5090D 32GB",
    "RTX 5090 32GB",
    "RTX Pro 6000D 84GB",
    # 12GB 消费卡：与上面几档一样固定走 INT8 ConvRot 内核，
    # 只是把运行档位写对，避免「无法识别显卡」的误导提示。
    "RTX 4070 SUPER 12GB",
    "RTX 4070 12GB",
)
# Kept as an input-only migration value so old saved workflows still open. New
# workflows must not expose this undersized profile as a selectable target.
LEGACY_GPU_CHOICES = ("RTX 4090D 24GB",)
H3_INT8_MODEL = "minimax_h3_ref2va_pruned_int8_convrot.safetensors"
H3_FP8_MODEL = "minimax_h3_ref2va_pruned_fp8_scaled.safetensors"
H3_FL2VA_INT8_MODEL = "minimax_h3_fl2va_pruned_int8_convrot.safetensors"
H3_FL2VA_FP8_MODEL = "minimax_h3_fl2va_pruned_fp8_scaled.safetensors"
H3_INT8_MODEL_ALIASES = (
    H3_INT8_MODEL,
    "minimax_h3_ref2va_int8_convrot.safetensors",
)
H3_FP8_MODEL_ALIASES = (H3_FP8_MODEL,)
H3_FL2VA_INT8_MODEL_ALIASES = (
    H3_FL2VA_INT8_MODEL,
    "minimax_h3_fl2va_int8_convrot.safetensors",
)
H3_FL2VA_FP8_MODEL_ALIASES = (H3_FL2VA_FP8_MODEL,)
REFERENCE_ROLES = (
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
REFERENCE_ALIASES = (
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
AUDIO_REFERENCE_ROLES = (
    "主角声线",
    "配角/对手声线",
    "旁白/第三角色声线",
)
AUDIO_REFERENCE_ALIASES = (
    "@主角声音",
    "@配角声音",
    "@旁白声音",
)

NATIVE_H3_CANVASES = {
    "16:9 原生横屏": (1344, 768),
    "9:16 原生竖屏": (768, 1344),
    "4:3 原生横屏": (1024, 768),
    "3:4 原生竖屏": (768, 1024),
    "1:1 原生方形": (768, 768),
}
NATIVE_H3_SCHEDULERS = {
    "官方基准（推荐先测）": "simple",
    "多参考强化（推荐成片）": "beta",
    "稳定对照": "normal",
}
FIVE_MODE_GENERATION_STRATEGIES = {
    "测试视频": "simple",
    "质量强化": "beta",
    "稳定长时": "normal",
}

PROMPT_STRATEGIES = (
    "自动：镜头描述优先，空白时用自由提示词",
    "结构化＋自由补充",
    "只用自由提示词",
)
N_GRID_CHOICES = ("不使用N宫格", "2宫格", "3宫格", "4宫格", "6宫格", "9宫格")
GRID_PICTURE_CHOICES = tuple(f"Picture {index}" for index in range(1, 10))
GRID_ORDER_CHOICES = (
    "从左到右、从上到下",
    "从上到下、从左到右",
    "自定义顺序（写入自由提示词）",
)
#: 「不指定」这一档的字面量：所有镜头参数共用同一个词，界面与状态都认它。
UNSPECIFIED_CHOICE = "自动/未指定"

# 镜头参数的选项**一律从官方词表派生**（`h3_official_vocab` 是唯一源）：
# 界面下拉、ComfyUI 节点 widget、状态校验、导演包导入都读这几张表，
# 官方更新词表时只改 h3_official_vocab.py，不会各处漂移。
#
# 值＝官方词（进提示词原样用），中文只出现在 UI 标签层。
CAMERA_MOVEMENT_CHOICES = (UNSPECIFIED_CHOICE, *CAMERA_MOTION_TYPES)
CAMERA_SPEED_CHOICES = (UNSPECIFIED_CHOICE, *CAMERA_SPEEDS)
CAMERA_AMPLITUDE_CHOICES = (UNSPECIFIED_CHOICE, *CAMERA_AMPLITUDES)
# 景别官方没有词表（要求用自然语言描述取景），所以值仍是中文键——
# 键名同时是 SHOT_SIZE_PHRASES 的 key，改键会丢老项目。
SHOT_SIZE_CHOICES = (UNSPECIFIED_CHOICE, *SHOT_SIZE_PHRASES)
#: **历史键名**：「运镜幅度」在节点 widget 与项目状态里一直叫 motion_strength，
#: 改名会让老工作流和老项目失效，所以这里只做别名，语义等同官方 amplitude。
MOTION_STRENGTH_CHOICES = CAMERA_AMPLITUDE_CHOICES


def migrate_camera_choices(value: Any = None) -> dict[str, str]:
    """把任意来源的镜头参数收成官方词：老值自动映射，认不出就回落「自动/未指定」。

    老运镜词自带速度（「缓慢推近」＝推近＋慢速），所以映射时会拆出一个
    *隐含速度*；用户自己没有明确选过速度时采纳它，明确选过（含「正常」＝官方
    要求省略）就以用户为准。

    状态解析与导演包导入共用这一份逻辑，避免两处各写一套迁移。
    """

    raw = value if isinstance(value, Mapping) else {}

    movement_text = str(raw.get("movement") or "").strip()
    implied_speed = ""
    if movement_text in LEGACY_MOVEMENT_MAP:
        movement_text, implied_speed = LEGACY_MOVEMENT_MAP[movement_text]
    elif movement_text in LEGACY_MOTION_IR_MAP:
        movement_text = LEGACY_MOTION_IR_MAP[movement_text]

    speed_text = str(raw.get("speed") or "").strip()
    if speed_text and speed_text != UNSPECIFIED_CHOICE:
        # 用户明确设过速度：以用户为准（「正常」按官方口径＝省略，落回未指定）。
        speed = normalise_speed(speed_text) or UNSPECIFIED_CHOICE
    else:
        speed = implied_speed or UNSPECIFIED_CHOICE

    amplitude = normalise_amplitude(raw.get("motion_strength"))
    if not amplitude:
        amplitude = normalise_amplitude(raw.get("amplitude"))

    return {
        "shot_size": normalise_shot_size(raw.get("shot_size")) or UNSPECIFIED_CHOICE,
        "movement": normalise_motion_type(movement_text) or UNSPECIFIED_CHOICE,
        "speed": speed,
        "motion_strength": amplitude or UNSPECIFIED_CHOICE,
    }

FRAME_SELECTION_MODES = (
    "自动：最适合续动作（推荐）",
    "自动：最稳定帧",
    "自动：最接近原始尾帧",
    "自动：清晰度最佳（推荐）",
    "手动：使用候选序号",
)
FRAME_SEARCH_REGIONS = (
    "结尾2秒（推荐）",
    "结尾1秒",
    "最后25%",
    "全片",
)
HIGH_MOTION_TYPES = (
    "高速追逐（推荐）",
    "空中穿梭",
    "御剑追击",
    "瞬移交锋",
    "高速逃亡",
    "载具竞速",
    "自定义",
)
HIGH_MOTION_CAMERA_PATHS = (
    "高速自由运镜（推荐）",
    "保持上一镜头运镜",
    "追逐位移",
    "俯冲与抬升",
    "环绕换位",
    "横向穿越",
    "穿障碍转场",
)
HIGH_MOTION_RHYTHMS = (
    "爆发—短暂清晰—再加速（推荐）",
    "持续高速",
    "逐步加速",
    "先快后慢",
)
HIGH_MOTION_CONTINUITY = (
    "身份、场景和方向强锁定（推荐）",
    "身份与服装强锁定",
    "场景与运动方向强锁定",
    "适度连续，允许镜头换位",
)
CONTINUATION_DURATION_MODES = (
    "瞬间切镜（0.1秒）",
    "瞬发冲击（0.3秒）",
    "快速运镜（0.8秒）",
    "短镜头（1.5秒）",
    "标准续镜（3秒）",
    "完整动作（5秒）",
    "长镜头（10秒）",
    "自定义（0.1-10秒）",
)
CONTINUATION_DURATION_SECONDS = {
    "瞬间切镜（0.1秒）": 0.1,
    "瞬发冲击（0.3秒）": 0.3,
    "快速运镜（0.8秒）": 0.8,
    "短镜头（1.5秒）": 1.5,
    "标准续镜（3秒）": 3.0,
    "完整动作（5秒）": 5.0,
    "长镜头（10秒）": 10.0,
}

DIALOGUE_MODES = (
    "自动：按已填写内容",
    "单人台词",
    "双人对话",
    "无台词：仅环境声/音乐",
    "完全自定义",
)
SOUND_DIRECTOR_STATES = (
    "开启：使用声音导演",
    "关闭：只用导演台提示词",
)
MAX_DIALOGUE_SPEAKERS = MAX_PICTURE_COUNT
#: 台词语言选项（**项目口径**）。
#:
#: 2026-11-29：原表里的「粤语／四川话／东北话」三个方言档位已删除。官方提示词
#: 指南与 MiniMax H3 模型卡都没有方言设定（官方文档里 ``dialect`` 0 命中），
#: 而这三条在本项目里映射到的语言标签都是 ``Chinese`` —— 选它们与选「普通话」
#: 产出的提示词逐字相同，是个空转的下拉。
LANGUAGE_OPTIONS = (
    "普通话",
    "英语",
    "日语",
    "韩语",
    "跟随台词自动判断",
)
VOICE_STYLES = (
    "自动匹配角色",
    "青年男声",
    "青年女声",
    "中年男声",
    "中年女声",
    "少年声",
    "少女声",
    "老年男声",
    "老年女声",
    "非人声线",
)
VOICE_EMOTIONS = (
    "自然",
    "冷静",
    "紧张",
    "愤怒",
    "悲伤",
    "喜悦",
    "威严",
    "恐惧",
    "低声耳语",
)
LIP_SYNC_PRIORITIES = (
    "自然同步（推荐）",
    "口型优先",
    "声音表现优先",
    "不强调口型",
)

_LANGUAGE_TAGS = {
    "普通话": "Chinese",
    "英语": "English",
    "日语": "Japanese",
    "韩语": "Korean",
    "跟随台词自动判断": "Auto",
}


def _detect_spoken_language(text: str) -> str:
    """按字形证据判定台词语言（与台词块同一套规则）。

    「跟随台词自动判断」要真的去判断 —— 不能把 ``[Auto]`` 当语言标签写进正文。
    """

    value = str(text or "")
    if re.search(r"[\u3040-\u30ff]", value):
        return "Japanese"
    if re.search(r"[\uac00-\ud7af]", value):
        return "Korean"
    latin = len(re.findall(r"[A-Za-z]", value))
    cjk = len(re.findall(r"[\u3400-\u9fff]", value))
    if latin >= 2 and latin > cjk:
        return "English"
    return "Chinese"

ASPECT_RATIOS = {
    "16:9 横屏": (16, 9),
    "9:16 竖屏": (9, 16),
    "1:1 方形": (1, 1),
    "4:3 横屏": (4, 3),
    "3:4 竖屏": (3, 4),
}
RESOLUTION_LEVELS = {
    "360p": 360,
    "480p": 480,
    "512p": 512,
    "720p": 720,
    "768p（原生分辨率）": 768,
    "1080p": 1080,
}
FIVE_MODE_RESOLUTION_LEVELS = {
    "360p": 360,
    "480p": 480,
    "768p（原生分辨率）": 768,
    "1080p": 1080,
}
H3_CANVAS_MULTIPLE = 32
H3_OFFICIAL_REFERENCE_CANVAS_PIXELS = 768 * 1344

DELIVERY_TIERS = (
    "512p－极速",
    "768p－极速",
    "1080p－极速",
    "768p－原生",
    "1080p－高质",
)
KEYFRAME_FIT_POLICIES = ("follow_ratio", "contain_pad", "cover_crop")
LEGACY_RESOLUTION_TO_DELIVERY_TIER = {
    "360p": "512p－极速",
    "480p": "512p－极速",
    "512p": "512p－极速",
    "720p": "768p－原生",
    "768p（原生分辨率）": "768p－原生",
    "1080p": "1080p－高质",
}

_PICTURE_PATTERN = re.compile(r"<\s*picture\s*([0-9]+)\s*>", re.IGNORECASE)
_AUDIO_PATTERN = re.compile(r"<\s*audio\s*([0-9]+)\s*>", re.IGNORECASE)
_AT_MENTION_PATTERN = re.compile(r"@[^\s，。；;：:！？!?,、\n]+")
_INVALID_FILENAME_CHARS = re.compile(r"[<>:\"/\\|?*\x00-\x1f]")
_SPOKEN_CHARACTER = re.compile(r"[\w\u3400-\u9fff]", re.UNICODE)


def _resolve_available_model(
    available_models: Iterable[str],
    accepted_names: Sequence[str],
) -> str | None:
    """Resolve exact files and cloud-mounted subfolder paths by basename."""

    available = tuple(str(item).replace("\\", "/") for item in available_models)
    by_full_name = {item.casefold(): item for item in available}
    by_basename: dict[str, list[str]] = {}
    for item in available:
        basename = item.rsplit("/", 1)[-1].casefold()
        by_basename.setdefault(basename, []).append(item)

    for accepted in accepted_names:
        normalized = str(accepted).replace("\\", "/")
        exact = by_full_name.get(normalized.casefold())
        if exact:
            return exact
    for accepted in accepted_names:
        basename = str(accepted).replace("\\", "/").rsplit("/", 1)[-1].casefold()
        matches = by_basename.get(basename, ())
        if matches:
            return sorted(matches, key=lambda item: (item.count("/"), len(item), item.casefold()))[0]
    return None


def _resolve_user_selected_model(
    preferred_model: str,
    available: tuple[str, ...],
) -> str | None:
    """把用户手动点名的模型文件解析成实际可加载的路径。"""

    name = str(preferred_model or "").strip().replace("\\", "/")
    if not name:
        return None
    resolved = _resolve_available_model(available, (name,))
    if resolved is not None:
        return resolved
    # 允许只给文件名：按 basename 再找一次。
    base = name.rsplit("/", 1)[-1]
    return _resolve_available_model(available, (base,))


def _pick_main_model(
    available: tuple[str, ...],
    int8_aliases: tuple[str, ...],
    fp8_aliases: tuple[str, ...],
    int8_name: str,
    fp8_name: str,
    prefer_fp8: bool,
    warnings: list[str],
) -> str:
    """在可用权重里挑主模型：用户指定优先，其次按显卡家族，最后回退。"""

    int8 = _resolve_available_model(available, int8_aliases)
    fp8 = _resolve_available_model(available, fp8_aliases)

    if prefer_fp8 and fp8 is not None:
        if int8 is not None:
            warnings.append("检测到 5090 系列显卡，已按原版规则改用 H3 FP8 主模型")
        return fp8
    if int8 is not None:
        return int8
    if fp8 is not None:
        warnings.append(f"未安装 {int8_name}，已回退使用 FP8 主模型 {fp8_name}")
        return fp8
    raise ValueError(
        f"缺少 H3 主模型：{int8_name}；"
        "请把 INT8 ConvRot 权重放进 models/diffusion_models 后重试"
    )


def select_h3_gpu_model(
    requested_profile: str,
    detected_gpu: str,
    available_models: Iterable[str],
    preferred_model: str = "",
) -> tuple[str, tuple[str, ...]]:
    """Choose the Ref2VA main model for the current run.

    ``preferred_model`` is the file the user picked in the model panel.  When it
    is empty the original rule applies: 5090 prefers FP8, every other GPU keeps
    the INT8 ConvRot route.
    """

    if requested_profile not in GPU_CHOICES + LEGACY_GPU_CHOICES:
        raise ValueError(f"不支持的 GPU 档位：{requested_profile}")

    available = tuple(available_models)
    detected = str(detected_gpu)
    warnings: list[str] = []

    actual_family = _gpu_family(detected)
    if actual_family == "未知":
        warnings.append(f"无法从 {detected or '未知设备'} 识别目标显卡；按 INT8 ConvRot 主模型运行")

    if requested_profile != "自动检测GPU":
        requested_family = _gpu_family(requested_profile)
        if actual_family != "未知" and requested_family != actual_family:
            warnings.append(
                f"手动档位 {requested_profile} 与实际显卡 {detected} 不一致，已按实际显卡选择模型"
            )

    user_picked = _resolve_user_selected_model(preferred_model, available)
    if user_picked is not None:
        return user_picked, tuple(warnings)
    if str(preferred_model or "").strip():
        raise ValueError(
            f"指定的 H3 主模型不存在于 diffusion_models 目录：{preferred_model}"
        )

    prefer_fp8 = actual_family in {"5090", "5090D"}
    selected = _pick_main_model(
        available,
        H3_INT8_MODEL_ALIASES,
        H3_FP8_MODEL_ALIASES,
        H3_INT8_MODEL,
        H3_FP8_MODEL,
        prefer_fp8,
        warnings,
    )

    if requested_profile in LEGACY_GPU_CHOICES:
        warnings.append("旧版4090D 24GB档位仅为兼容读取；新任务请改用当前支持的目标显卡档位")

    return selected, tuple(warnings)


def select_h3_fl2va_gpu_model(
    requested_profile: str,
    detected_gpu: str,
    available_models: Iterable[str],
    preferred_model: str = "",
) -> tuple[str, tuple[str, ...]]:
    """Choose the FL2VA main model for the current run."""

    if requested_profile not in GPU_CHOICES + LEGACY_GPU_CHOICES:
        raise ValueError(f"不支持的 GPU 档位：{requested_profile}")

    available = tuple(available_models)
    detected = str(detected_gpu)
    warnings: list[str] = []

    actual_family = _gpu_family(detected)
    if actual_family == "未知":
        warnings.append(f"无法从 {detected or '未知设备'} 识别目标显卡；按 INT8 ConvRot 主模型运行")

    if requested_profile != "自动检测GPU":
        requested_family = _gpu_family(requested_profile)
        if actual_family != "未知" and requested_family != actual_family:
            warnings.append(
                f"手动档位 {requested_profile} 与实际显卡 {detected} 不一致，已按实际显卡选择FL2VA模型"
            )

    user_picked = _resolve_user_selected_model(preferred_model, available)
    if user_picked is not None:
        return user_picked, tuple(warnings)
    if str(preferred_model or "").strip():
        raise ValueError(
            f"指定的 H3 主模型不存在于 diffusion_models 目录：{preferred_model}"
        )

    prefer_fp8 = actual_family in {"5090", "5090D"}
    selected = _pick_main_model(
        available,
        H3_FL2VA_INT8_MODEL_ALIASES,
        H3_FL2VA_FP8_MODEL_ALIASES,
        H3_FL2VA_INT8_MODEL,
        H3_FL2VA_FP8_MODEL,
        prefer_fp8,
        warnings,
    )

    if requested_profile in LEGACY_GPU_CHOICES:
        warnings.append("旧版4090D 24GB档位仅为兼容读取；新任务请改用当前支持的目标显卡档位")

    return selected, tuple(warnings)


def _gpu_family(value: str) -> str:
    """Return a stable family key for UI profiles and CUDA device names."""

    normalized = str(value or "").upper().replace("GEFORCE", "")
    if "PRO 6000" in normalized or "PRO6000" in normalized:
        return "PRO6000"
    if "5090D" in normalized or "5090 D" in normalized:
        return "5090D"
    if "5090" in normalized:
        return "5090"
    if "4090D" in normalized or "4090 D" in normalized:
        return "4090D"
    if "4090" in normalized:
        return "4090"
    if "4070" in normalized:
        return "4070"
    return "未知"


def select_runtime_memory_strategy(total_vram_gb: int | float) -> dict[str, str]:
    """Return the transparent runtime residency policy for the detected VRAM."""

    capacity = max(0.0, float(total_vram_gb or 0.0))
    if capacity <= 0:
        return {
            "code": "cpu_or_unknown",
            "label": "未检测到CUDA显存",
            "policy": "由ComfyUI设备管理器决定加载与卸载",
        }
    if capacity <= 16:
        return {
            "code": "tight_offload",
            "label": "12GB紧致卸载",
            "policy": "优先把扩散内核留在显存，辅助模型与视频VAE按需换入换出，压低常驻占用",
        }
    if capacity <= 36:
        return {
            "code": "balanced_offload",
            "label": "32GB平衡驻留",
            "policy": "共享当前H3内核，并允许ComfyUI按显存压力自动卸载辅助模型",
        }
    if capacity < 80:
        return {
            "code": "hot_reuse",
            "label": "48GB热复用",
            "policy": "同模型家族跨镜头复用内核，优先避免重复加载",
        }
    return {
        "code": "maximum_residency",
        "label": "84GB最大驻留",
        "policy": "同模型家族保持最大驻留并跨镜头复用，仍服从ComfyUI安全显存管理",
    }


def build_video_fps_resample_indices(
    frame_count: int,
    source_fps: int | float,
    target_fps: int | float = FPS,
) -> tuple[int, ...]:
    """Return nearest-frame indices that preserve duration at the target FPS."""

    count = int(frame_count)
    source = float(source_fps)
    target = float(target_fps)
    if count < 1:
        raise ValueError("reference video must contain at least one frame")
    if source <= 0 or target <= 0:
        raise ValueError("reference video FPS must be greater than zero")
    target_count = max(1, int(round(count * target / source)))
    return tuple(
        min(count - 1, max(0, int(round(index * source / target))))
        for index in range(target_count)
    )


def normalize_reference_video_24fps(
    frames: Any,
    audio: Any,
    source_fps: int | float,
) -> tuple[Any, Any, dict[str, Any]]:
    """Normalize reference frames to H3's 24fps timeline and trim linked audio."""

    source_count = int(frames.shape[0]) if hasattr(frames, "shape") else len(frames)
    indices = build_video_fps_resample_indices(source_count, source_fps, FPS)
    try:
        normalized_frames = frames[list(indices)]
    except (TypeError, IndexError):
        normalized_frames = [frames[index] for index in indices]

    normalized_duration = len(indices) / float(FPS)
    normalized_audio = audio
    if isinstance(audio, Mapping) and audio.get("waveform") is not None:
        sample_rate = int(audio.get("sample_rate") or 0)
        if sample_rate > 0:
            sample_count = max(1, int(round(normalized_duration * sample_rate)))
            normalized_audio = dict(audio)
            normalized_audio["waveform"] = audio["waveform"][..., :sample_count]

    return normalized_frames, normalized_audio, {
        "source_fps": round(float(source_fps), 6),
        "source_frames": source_count,
        "source_duration_seconds": round(source_count / float(source_fps), 6),
        "target_fps": FPS,
        "normalized_frames": len(indices),
        "normalized_duration_seconds": round(normalized_duration, 6),
        "method": "nearest_frame_duration_preserving",
    }


def build_frame_candidate_indices(
    frame_count: int,
    search_region: str,
    candidate_count: int,
    avoid_tail_frames: int = 2,
) -> tuple[int, ...]:
    """Return chronological candidate indices for continuation-frame review."""

    if frame_count <= 0:
        raise ValueError("frame_count must be greater than zero")
    if search_region not in FRAME_SEARCH_REGIONS:
        raise ValueError(f"不支持的抽帧范围：{search_region}")
    if candidate_count < 1:
        raise ValueError("candidate_count must be greater than zero")
    if avoid_tail_frames < 0:
        raise ValueError("avoid_tail_frames cannot be negative")

    end = max(0, frame_count - 1 - int(avoid_tail_frames))
    if search_region == "结尾2秒（推荐）":
        start = max(0, end - FPS * 2 + 1)
    elif search_region == "结尾1秒":
        start = max(0, end - FPS + 1)
    elif search_region == "最后25%":
        start = max(0, int(math.floor((end + 1) * 0.75)))
    else:
        start = 0

    available = end - start + 1
    if available <= 0:
        return (max(0, min(frame_count - 1, end)),)
    count = min(int(candidate_count), available)
    if count == 1:
        return (end,)

    span = end - start
    indices = [round(start + span * item / (count - 1)) for item in range(count)]
    return tuple(dict.fromkeys(int(value) for value in indices))


def select_frame_candidate(
    candidate_indices: Sequence[int],
    scores: Sequence[float],
    selection_mode: str,
    manual_candidate: int,
) -> tuple[int, int]:
    """Return (candidate position, original frame index) using a one-based manual index."""

    if selection_mode not in FRAME_SELECTION_MODES:
        raise ValueError(f"不支持的选帧方式：{selection_mode}")
    if not candidate_indices or len(candidate_indices) != len(scores):
        raise ValueError("candidate indices and scores must be non-empty and aligned")

    if selection_mode == "手动：使用候选序号":
        position = max(0, min(len(candidate_indices) - 1, int(manual_candidate) - 1))
    else:
        position = max(range(len(scores)), key=lambda index: float(scores[index]))
    return position, int(candidate_indices[position])


def select_frame_objectives(
    candidate_indices: Sequence[int],
    quality_scores: Sequence[float],
    motion_scores: Sequence[float],
    continuity_scores: Sequence[float],
) -> tuple[int, int, int]:
    """Return candidate positions for stable, action-continuation, and near-tail goals.

    This intentionally uses lightweight visual/temporal evidence only.  It does not
    claim face, hand, or weapon recognition without a dedicated semantic model.
    """

    count = len(candidate_indices)
    if count < 1 or not (
        len(quality_scores) == len(motion_scores) == len(continuity_scores) == count
    ):
        raise ValueError("frame objective inputs must be non-empty and aligned")

    def normalize(values: Sequence[float]) -> tuple[float, ...]:
        numeric = tuple(float(value) for value in values)
        low, high = min(numeric), max(numeric)
        if high - low <= 1e-12:
            return tuple(0.5 for _ in numeric)
        return tuple((value - low) / (high - low) for value in numeric)

    quality = normalize(quality_scores)
    motion = normalize(motion_scores)
    continuity = normalize(continuity_scores)
    stable_position = max(range(count), key=lambda index: quality[index])

    # A continuation frame needs enough detail to stay identifiable, visible
    # motion to carry the action forward, and similar motion energy on both sides.
    action_position = max(
        range(count),
        key=lambda index: (
            quality[index] * 0.50
            + motion[index] * 0.25
            + continuity[index] * 0.20
            + (index / max(1, count - 1)) * 0.05
        ),
    )

    # Prefer the latest candidate that is not a severe quality outlier.  If every
    # late frame is degraded, fall back to the stable choice.
    acceptable = [
        index
        for index in range(count)
        if quality[index] >= 0.25 and continuity[index] >= 0.20
    ]
    tail_position = acceptable[-1] if acceptable else stable_position
    return stable_position, action_position, tail_position


@dataclass(frozen=True)
class AuditResult:
    ok: bool
    active_slots: tuple[int, ...]
    referenced_slots: tuple[int, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def render(self) -> str:
        status = "通过" if self.ok else "阻止运行"
        lines = [f"Picture 映射审计：{status}"]
        lines.append(f"有效图片：{_format_slots(self.active_slots)}")
        lines.append(f"提示词引用：{_format_slots(self.referenced_slots)}")
        lines.extend(f"错误：{message}" for message in self.errors)
        lines.extend(f"提示：{message}" for message in self.warnings)
        return "\n".join(lines)


@dataclass(frozen=True)
class PromptBuildResult:
    prompt: str
    source: str
    structured_used: bool
    free_prompt_used: bool
    n_grid: str
    grid_picture: str | None
    mention_aliases: tuple[str, ...] = ()
    automatic_reference_header: bool = False

    def render(self) -> str:
        lines = [
            "H3 分镜提示词编排：完成",
            f"最终来源：{self.source}",
            f"结构化填空：{'已使用' if self.structured_used else '未使用'}",
            f"自由提示词：{'已使用' if self.free_prompt_used else '未使用'}",
            f"N宫格模式：{self.n_grid}",
        ]
        if self.grid_picture:
            lines.append(f"N宫格所在参考图：{self.grid_picture}（单张复合分镜图）")
        if self.mention_aliases:
            lines.append(f"已转换@引用：{'、'.join(self.mention_aliases)}")
        if self.automatic_reference_header:
            lines.append("已自动写入全部已连接参考图的 Picture 映射")
        return "\n".join(lines)


@dataclass(frozen=True)
class H3DialogueAudioResult:
    prompt: str
    enabled: bool
    duration_seconds: float
    configured_speaker_count: int
    dialogue_count: int
    spoken_character_count: int
    recommended_character_limit: int
    warning: str | None = None

    def render(self) -> str:
        if not self.enabled:
            return "H3 台词与声音导演：已关闭\n对白由节点31的镜头描述或自由提示词直接控制"
        lines = [
            "H3 台词与声音导演：完成",
            f"视频时长：{self.duration_seconds}秒",
            f"配置角色：{self.configured_speaker_count}名",
            f"有效台词：{self.dialogue_count}句",
            (
                f"台词字数：{self.spoken_character_count} / "
                f"建议不超过 {self.recommended_character_limit} 字"
            ),
        ]
        if self.warning:
            lines.append(f"提示：{self.warning}")
        return "\n".join(lines)


@dataclass(frozen=True)
class ProductionProfile:
    gpu: str
    duration_seconds: float
    frames: int
    actual_seconds: float
    delivery_frames: int
    delivery_seconds: float
    steps: int
    aspect_ratio: str
    resolution: str
    width: int
    height: int
    ref_image_size: str
    relative_sampling_load: float
    warnings: tuple[str, ...]

    def render(self) -> str:
        lines = [
            f"GPU：{self.gpu}",
            f"画面比例：{self.aspect_ratio}",
            f"分辨率档位：{self.resolution}",
            f"H3实际画布：{self.width}x{self.height}（宽高已对齐到 {H3_CANVAS_MULTIPLE} 的倍数）",
            (
                f"时长：目标 {self.duration_seconds:g}s -> H3生成 {self.frames} 帧 / "
                f"{self.actual_seconds:.3f}s -> 音画同步交付 {self.delivery_frames} 帧 / "
                f"{self.delivery_seconds:.3f}s"
            ),
            f"采样：{self.steps} 步",
            f"参考图策略：{self.ref_image_size}",
            f"相对采样规模：{self.relative_sampling_load:.2f}x",
        ]
        lines.extend(f"提示：{message}" for message in self.warnings)
        return "\n".join(lines)


@dataclass(frozen=True)
class DeliveryRoute:
    tier: str
    aspect_ratio: str
    base_resolution: str
    base_width: int
    base_height: int
    output_width: int
    output_height: int
    upscale: bool
    route: str
    scale: float

    def render(self) -> str:
        action = (
            f"SeedVR2 3B INT8时序超分至{self.output_width}x{self.output_height}"
            if self.upscale
            else "直接交付，不运行超分"
        )
        return (
            f"交付档位：{self.tier}\n"
            f"H3基础底片：{self.base_width}x{self.base_height}\n"
            f"交付成片：{self.output_width}x{self.output_height}\n"
            f"路线：{self.route}｜{action}"
        )


def align_h3_frame_count(duration_seconds: int | float) -> int:
    """Convert a requested duration to the next valid H3 17k+5 frame count."""

    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be greater than zero")
    requested_frames = math.ceil(float(duration_seconds) * FPS)
    grid_index = max(0, math.ceil((requested_frames - H3_FRAME_BASE) / H3_FRAME_STRIDE))
    return H3_FRAME_BASE + H3_FRAME_STRIDE * grid_index


def extract_picture_slots(prompt: str) -> tuple[int, ...]:
    """Return unique Picture references in numeric order."""

    return tuple(sorted({int(value) for value in _PICTURE_PATTERN.findall(prompt or "")}))


def active_picture_slots(images: Sequence[Any] | Iterable[Any]) -> tuple[int, ...]:
    """Return 1-based positions whose value is not None."""

    values = tuple(images)
    if len(values) > MAX_PICTURE_COUNT:
        raise ValueError("H3 supports at most 9 reference images")
    return tuple(index for index, value in enumerate(values, start=1) if value is not None)


def compact_enabled_references(
    images: Sequence[Any] | Iterable[Any],
    enabled: Sequence[bool] | Iterable[bool],
) -> tuple[tuple[int, ...], tuple[Any, ...], dict[int, str]]:
    """Filter disabled source slots and assign contiguous H3 Picture tokens.

    The physical upload cables stay attached to their original 1–9 source slots.
    H3, however, numbers only the references that actually reach the official
    node.  Compacting here keeps those two views explicit and prevents a disabled
    middle slot from silently shifting every later ``<Picture N>`` reference.
    """

    values = tuple(images)
    states = tuple(bool(value) for value in enabled)
    if len(values) > MAX_PICTURE_COUNT or len(states) > MAX_PICTURE_COUNT:
        raise ValueError("H3 最多支持 9 张参考图")
    if len(values) != len(states):
        raise ValueError("参考图数量与启用开关数量不一致")

    missing = tuple(
        index
        for index, (image, is_enabled) in enumerate(zip(values, states), start=1)
        if is_enabled and image is None
    )
    if missing:
        raise ValueError(
            "以下参考图已设为“启用”，但没有连接图片："
            f"{_format_slots(missing)}"
        )

    source_slots = tuple(
        index
        for index, (image, is_enabled) in enumerate(zip(values, states), start=1)
        if is_enabled and image is not None
    )
    if not source_slots:
        raise ValueError("至少需要启用一张已连接的参考图")

    compact_images = tuple(values[index - 1] for index in source_slots)
    source_to_token = {
        source_slot: f"<Picture {target_slot}>"
        for target_slot, source_slot in enumerate(source_slots, start=1)
    }
    return source_slots, compact_images, source_to_token


def audit_picture_mapping(prompt: str, active_slots: Iterable[int]) -> AuditResult:
    """Validate H3's order-based Picture numbering before expensive sampling."""

    active = tuple(sorted(set(int(slot) for slot in active_slots)))
    referenced = extract_picture_slots(prompt)
    errors: list[str] = []
    warnings: list[str] = []

    invalid_active = tuple(slot for slot in active if slot < 1 or slot > MAX_PICTURE_COUNT)
    if invalid_active:
        errors.append(f"图片槽位超出 1–9：{_format_slots(invalid_active)}")

    invalid_references = tuple(slot for slot in referenced if slot < 1 or slot > MAX_PICTURE_COUNT)
    if invalid_references:
        errors.append(f"提示词 Picture 编号超出 1–9：{_format_slots(invalid_references)}")

    valid_active = tuple(slot for slot in active if 1 <= slot <= MAX_PICTURE_COUNT)
    if not valid_active:
        errors.append("至少需要接入 Picture 1")
    else:
        expected = tuple(range(1, max(valid_active) + 1))
        if valid_active != expected:
            missing = tuple(slot for slot in expected if slot not in valid_active)
            errors.append(
                "参考图必须从 Picture 1 开始连续接入；当前空洞："
                f"{_format_slots(missing)}"
            )

    missing_images = tuple(slot for slot in referenced if slot not in valid_active)
    if missing_images:
        errors.append(f"提示词引用了未接入的图片：{_format_slots(missing_images)}")

    if not referenced:
        warnings.append("提示词没有使用 <Picture N>，参考图身份约束可能变弱")
    else:
        unreferenced = tuple(slot for slot in valid_active if slot not in referenced)
        if unreferenced:
            warnings.append(f"图片已接入但提示词未明确引用：{_format_slots(unreferenced)}")

    return AuditResult(
        ok=not errors,
        active_slots=valid_active,
        referenced_slots=referenced,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def extract_audio_slots(prompt: str) -> tuple[int, ...]:
    """Return unique H3 standalone Audio references in numeric order."""

    return tuple(sorted({int(value) for value in _AUDIO_PATTERN.findall(prompt or "")}))


def compact_enabled_audio_references(
    audios: Sequence[Any] | Iterable[Any],
    enabled: Sequence[bool] | Iterable[bool],
) -> tuple[tuple[int, ...], tuple[Any, ...], dict[int, str]]:
    """Filter disabled audio cards and assign contiguous H3 Audio tokens."""

    values = tuple(audios)
    states = tuple(bool(value) for value in enabled)
    if len(values) > MAX_REFERENCE_AUDIO_COUNT or len(states) > MAX_REFERENCE_AUDIO_COUNT:
        raise ValueError("H3 最多支持 3 路独立参考音频")
    if len(values) != len(states):
        raise ValueError("参考音频数量与启用开关数量不一致")
    missing = tuple(
        index
        for index, (audio, is_enabled) in enumerate(zip(values, states), start=1)
        if is_enabled and audio is None
    )
    if missing:
        raise ValueError(
            "以下参考音频已设为“启用”，但没有选择音频："
            f"{_format_slots(missing)}"
        )
    source_slots = tuple(
        index
        for index, (audio, is_enabled) in enumerate(zip(values, states), start=1)
        if is_enabled and audio is not None
    )
    compact_audios = tuple(values[index - 1] for index in source_slots)
    source_to_token = {
        source_slot: f"<Audio {target_slot}>"
        for target_slot, source_slot in enumerate(source_slots, start=1)
    }
    return source_slots, compact_audios, source_to_token


def build_audio_reference_dict(audios: Iterable[Any]) -> dict[str, Any]:
    """Build the exact standalone-audio dict consumed by MiniMaxH3ReferenceToVideo."""

    values = tuple(audios)
    if len(values) > MAX_REFERENCE_AUDIO_COUNT:
        raise ValueError("H3 最多支持 3 路独立参考音频")
    return {f"ref_audio_{index}": value for index, value in enumerate(values, start=1)}


def audit_audio_mapping(prompt: str, active_slots: Iterable[int]) -> AuditResult:
    """Validate contiguous standalone Audio numbering before H3 sampling."""

    active = tuple(sorted(set(int(slot) for slot in active_slots)))
    referenced = extract_audio_slots(prompt)
    errors: list[str] = []
    warnings: list[str] = []
    invalid_active = tuple(
        slot for slot in active if slot < 1 or slot > MAX_REFERENCE_AUDIO_COUNT
    )
    if invalid_active:
        errors.append(f"音频槽位超出 1–3：{_format_slots(invalid_active)}")
    invalid_references = tuple(
        slot for slot in referenced if slot < 1 or slot > MAX_REFERENCE_AUDIO_COUNT
    )
    if invalid_references:
        errors.append(f"提示词 Audio 编号超出 1–3：{_format_slots(invalid_references)}")
    valid_active = tuple(
        slot for slot in active if 1 <= slot <= MAX_REFERENCE_AUDIO_COUNT
    )
    if valid_active:
        expected = tuple(range(1, max(valid_active) + 1))
        if valid_active != expected:
            missing = tuple(slot for slot in expected if slot not in valid_active)
            errors.append(f"参考音频必须从 Audio 1 连续接入；当前空洞：{_format_slots(missing)}")
    missing_audio = tuple(slot for slot in referenced if slot not in valid_active)
    if missing_audio:
        errors.append(f"提示词引用了未启用的参考音频：{_format_slots(missing_audio)}")
    unreferenced = tuple(slot for slot in valid_active if slot not in referenced)
    if unreferenced:
        warnings.append(f"参考音频已接入但提示词未明确引用：{_format_slots(unreferenced)}")
    return AuditResult(
        ok=not errors,
        active_slots=valid_active,
        referenced_slots=referenced,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def compile_reference_mentions(
    text: str,
    alias_to_token: dict[str, str],
) -> tuple[str, tuple[str, ...]]:
    """Convert connected upload-node ``@aliases`` to H3 ``<Picture N>`` tags.

    The longest aliases are replaced first so a renamed upload node can safely
    extend a shorter built-in alias. Unknown mentions are rejected rather than
    silently reaching H3 as ordinary text.
    """

    return compile_connected_mentions(
        text,
        alias_to_token,
        token_pattern=_PICTURE_PATTERN,
        noun="参考图",
        unavailable_message="以下@引用没有连接或可能已改名",
    )


def build_h3_dialogue_audio_prompt(
    *,
    duration_seconds: int | float,
    enabled: bool = True,
    speaker_count: int = 1,
    speakers: Sequence[tuple[str, str, str, str]] = (),
    alias_to_token: dict[str, str] | None = None,
    language_accent: str = LANGUAGE_OPTIONS[0],
    lip_sync_priority: str = LIP_SYNC_PRIORITIES[0],
    environment_sound: str = "",
    background_music: str = "",
    custom_audio_prompt: str = "",
) -> H3DialogueAudioResult:
    """Build H3-native multi-speaker dialogue and audio instructions.

    This describes audio to H3's joint audio/video condition. It deliberately
    does not pretend to be a deterministic TTS or lip-sync replacement.
    """

    duration = float(duration_seconds)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("视频时长必须大于0秒")
    count = int(speaker_count)
    if not 1 <= count <= MAX_DIALOGUE_SPEAKERS:
        raise ValueError(f"说话角色数量必须是1–{MAX_DIALOGUE_SPEAKERS}")
    if not enabled:
        return H3DialogueAudioResult(
            prompt="",
            enabled=False,
            duration_seconds=duration,
            configured_speaker_count=count,
            dialogue_count=0,
            spoken_character_count=0,
            recommended_character_limit=max(8, math.ceil(duration * 3)),
        )
    if language_accent not in LANGUAGE_OPTIONS:
        raise ValueError(f"不支持的语言：{language_accent}")
    if lip_sync_priority not in LIP_SYNC_PRIORITIES:
        raise ValueError(f"不支持的口型策略：{lip_sync_priority}")
    if len(speakers) < count:
        raise ValueError(f"缺少说话角色配置：需要{count}组，实际收到{len(speakers)}组")

    environment = str(environment_sound).strip()
    music = str(background_music).strip()
    custom = str(custom_audio_prompt).strip()
    aliases = dict(alias_to_token or {})
    selected_lines: list[tuple[int, str, str, str, str]] = []
    used_identities: set[str] = set()
    for index, raw in enumerate(speakers[:count], start=1):
        identity, voice, emotion, line = (str(value).strip() for value in raw)
        if voice not in VOICE_STYLES:
            raise ValueError(f"角色{index}使用了不支持的声线：{voice}")
        if emotion not in VOICE_EMOTIONS:
            raise ValueError(f"角色{index}使用了不支持的情绪：{emotion}")
        if not line:
            continue
        if not identity:
            raise ValueError(f"角色{index}填写了台词，但没有绑定@图片或填写角色名称")
        compiled_identity = identity
        is_voiceover = bool(re.search(r"旁白|画外音|voiceover", identity, re.IGNORECASE))
        if "@" in identity:
            compiled_identity, used = compile_reference_mentions(identity, aliases)
            if len(used) != 1:
                raise ValueError(f"角色{index}必须绑定一个明确的@图片")
        elif not is_voiceover:
            raise ValueError(f"角色{index}必须用 @图片名 绑定真实参考图；旁白可直接填写“旁白”")
        if compiled_identity in used_identities:
            raise ValueError(f"同一角色不能重复占用多个说话角色槽位：{identity}")
        used_identities.add(compiled_identity)
        selected_lines.append((index, compiled_identity, voice, emotion, line))

    spoken_character_count = sum(
        len(_SPOKEN_CHARACTER.findall(line)) for _, _, _, _, line in selected_lines
    )
    recommended_limit = max(8, math.ceil(duration * 3))
    warning = None
    if spoken_character_count > recommended_limit:
        warning = (
            f"当前台词约 {spoken_character_count} 字，{duration}秒镜头建议控制在 "
            f"{recommended_limit} 字以内；过长可能出现抢话、吞字或音画不同步"
        )

    language_tag = _LANGUAGE_TAGS[language_accent]
    if language_tag == "Auto":
        language_tag = _detect_spoken_language(
            " ".join(line for _, _, _, _, line in selected_lines)
        )
    dialogue_lines: list[str] = []
    for slot, identity, voice, emotion, line in selected_lines:
        speaker_id = f"S{slot}"
        if re.search(r"旁白|画外音|voiceover", identity, re.IGNORECASE):
            dialogue_lines.append(
                f"{identity}, with {voice} and {emotion} delivery ({speaker_id}) says in an "
                f"off-screen voiceover: <d>[{language_tag}] {line}</d> while all on-screen "
                "characters' lips remain completely closed."
            )
        else:
            dialogue_lines.append(
                f"The character identified by {identity}, with {voice} and {emotion} delivery "
                f"({speaker_id}) says: <d>[{language_tag}] {line}</d>"
            )

    sections = dialogue_lines or ["No character dialogue is specified; do not add unrelated speech or narration."]
    sections.append(
        "overall_soundscape: "
        + (environment or "Natural, restrained ambient sound matching the visible scene and actions.")
    )
    sections.append("non_diegetic_music: " + (music or "N/A"))
    if custom:
        sections.append(f"additional_audio_direction: {custom}")

    if lip_sync_priority == "口型优先":
        execution = "说话角色必须与台词对应，优先保持嘴型起止、节奏和台词同步。"
    elif lip_sync_priority == "声音表现优先":
        execution = "优先保证声线、情绪与语气自然，口型尽量同步。"
    elif lip_sync_priority == "不强调口型":
        execution = "不强制近景口型；保持台词、角色身份和声音方向一致。"
    else:
        execution = "保持说话角色、嘴型起止、语速与台词自然同步。"
    sections.append(f"audio_execution: {execution}不要增加未填写的台词，不要交换角色台词顺序。")

    return H3DialogueAudioResult(
        prompt="\n".join(sections),
        enabled=True,
        duration_seconds=duration,
        configured_speaker_count=count,
        dialogue_count=len(selected_lines),
        spoken_character_count=spoken_character_count,
        recommended_character_limit=recommended_limit,
        warning=warning,
    )


def compile_inline_dialogue_shortcuts(
    text: str,
    alias_to_token: dict[str, str],
) -> tuple[str, tuple[str, ...]]:
    """Expand ``@角色说：原文`` into H3's documented speaker/dialogue syntax."""

    source = str(text or "")
    aliases = sorted((str(alias) for alias in alias_to_token), key=len, reverse=True)
    if not aliases:
        return source, ()
    alias_group = "|".join(re.escape(alias) for alias in aliases)
    pattern = re.compile(
        rf"(?P<alias>{alias_group})\s*说\s*[：:]\s*"
        rf"(?P<line>[^\n]+?)(?=\s*(?:(?:{alias_group})\s*说\s*[：:]|$))"
    )
    speaker_ids: dict[str, str] = {}
    used: list[str] = []

    def replace(match: re.Match[str]) -> str:
        alias = match.group("alias")
        line = match.group("line").strip()
        if not line:
            return match.group(0)
        if alias not in speaker_ids:
            speaker_ids[alias] = f"S{len(speaker_ids) + 1}"
        used.append(alias)
        token = alias_to_token[alias]
        return (
            f"The character identified by {token} ({speaker_ids[alias]}) says: "
            f"<d>[Chinese] {line}</d>"
        )

    return pattern.sub(replace, source), tuple(dict.fromkeys(used))


def build_compact_h3_prompt(
    *,
    alias_to_token: dict[str, str],
    token_to_role: dict[str, str],
    strategy: str = PROMPT_STRATEGIES[0],
    shot_description: str = "",
    dialogue_audio: str = "",
    constraints: str = "",
    shot_size: str = SHOT_SIZE_CHOICES[0],
    camera_movement: str = CAMERA_MOVEMENT_CHOICES[0],
    camera_speed: str = CAMERA_SPEED_CHOICES[0],
    motion_strength: str = MOTION_STRENGTH_CHOICES[0],
    n_grid: str = N_GRID_CHOICES[0],
    grid_order: str = GRID_ORDER_CHOICES[0],
    free_prompt: str = "",
) -> PromptBuildResult:
    """Build the simplified manga prompt and resolve real connected @mentions."""

    # 老工作流里可能还存着旧中文档位（缓慢推近 / 轻微 …）：先按官方词表迁移，
    # 再走下面的枚举校验，避免升级后老工作流一提交就报错。
    migrated = migrate_camera_choices(
        {
            "shot_size": shot_size,
            "movement": camera_movement,
            "speed": camera_speed,
            "motion_strength": motion_strength,
        }
    )
    shot_size = migrated["shot_size"]
    camera_movement = migrated["movement"]
    camera_speed = migrated["speed"]
    motion_strength = migrated["motion_strength"]

    if strategy not in PROMPT_STRATEGIES:
        raise ValueError(f"不支持的提示词模式：{strategy}")
    if shot_size not in SHOT_SIZE_CHOICES:
        raise ValueError(f"不支持的景别：{shot_size}")
    if camera_movement not in CAMERA_MOVEMENT_CHOICES:
        raise ValueError(f"不支持的运镜：{camera_movement}")
    if camera_speed not in CAMERA_SPEED_CHOICES:
        raise ValueError(f"不支持的镜头速度：{camera_speed}")
    if motion_strength not in MOTION_STRENGTH_CHOICES:
        raise ValueError(f"不支持的动作幅度：{motion_strength}")
    if n_grid not in N_GRID_CHOICES:
        raise ValueError(f"不支持的N宫格模式：{n_grid}")
    if grid_order not in GRID_ORDER_CHOICES:
        raise ValueError(f"不支持的N宫格读取顺序：{grid_order}")

    description = str(shot_description).strip()
    audio = str(dialogue_audio).strip()
    negative = str(constraints).strip()
    free_text = str(free_prompt).strip()
    selected_controls = tuple(
        (label, value)
        for label, value in (
            ("景别", shot_size),
            ("运镜", camera_movement),
            ("镜头速度", camera_speed),
            ("运镜幅度", motion_strength),
        )
        if value != "自动/未指定"
    )
    structured_used = bool(description or audio or negative or selected_controls)
    structured_used = structured_used or n_grid != N_GRID_CHOICES[0]

    if strategy == "只用自由提示词":
        if not free_text:
            raise ValueError("当前选择了“只用自由提示词”，请填写自由提示词")
        body = free_text
        source = "只用自由提示词"
        structured_used = False
        free_used = True
    elif not structured_used:
        if not free_text:
            raise ValueError("镜头描述与自由提示词均为空，请至少填写一种")
        body = free_text
        source = "镜头描述为空，已自动使用自由提示词"
        free_used = True
    else:
        sections = ["请将以下要求生成一段连续、自然、可交付的漫剧视频。"]
        if description:
            sections.append(f"【镜头内容】{description}")
        if audio:
            sections.append(f"【对白与声音】{audio}")
        if negative:
            sections.append(f"【稳定性约束】{negative}")
        if selected_controls:
            sections.append(
                "【镜头语言】" + "；".join(f"{label}：{value}" for label, value in selected_controls)
            )
        free_used = strategy == "结构化＋自由补充" and bool(free_text)
        if free_used:
            sections.append(f"【自由补充】{free_text}")
        body = "\n".join(sections)
        source = "简化镜头描述＋下拉控制" + ("＋自由补充" if free_used else "")

    grid_picture: str | None = None
    if n_grid != N_GRID_CHOICES[0]:
        grid_token = alias_to_token.get("@分镜图")
        if not grid_token:
            raise ValueError("启用N宫格时，请先连接名为 @分镜图 的上传节点")
        panel_count = int(n_grid.removesuffix("宫格"))
        grid_picture = grid_token.removeprefix("<").removesuffix(">")
        grid_instruction = (
            f"【N宫格分镜执行】{grid_token} 是一张包含 {panel_count} 个镜头的复合分镜图，"
            f"按“{grid_order}”依次执行并补全画格间动作。最终视频不得出现宫格边框、拼贴或分屏，"
            "不得重排、重复或跳过画格。"
        )
        body = f"{body}\n{grid_instruction}"

    body, shortcut_aliases = compile_inline_dialogue_shortcuts(body, alias_to_token)
    compiled_body, mention_aliases = compile_reference_mentions(body, alias_to_token)
    used_aliases = tuple(dict.fromkeys((*shortcut_aliases, *mention_aliases)))
    ordered_tokens = sorted(
        token_to_role,
        key=lambda token: int(_PICTURE_PATTERN.fullmatch(token).group(1)),
    )
    if not ordered_tokens:
        raise ValueError("至少需要连接 @主角身份 参考图")
    reference_header = "【已连接参考图】" + "；".join(
        f"{token}：{token_to_role[token]}" for token in ordered_tokens
    )
    prompt = f"{reference_header}\n{compiled_body}"
    active_slots = tuple(int(_PICTURE_PATTERN.fullmatch(token).group(1)) for token in ordered_tokens)
    audit = audit_picture_mapping(prompt, active_slots)
    if not audit.ok:
        raise ValueError(audit.render())

    return PromptBuildResult(
        prompt=prompt,
        source=source,
        structured_used=structured_used,
        free_prompt_used=free_used,
        n_grid=n_grid,
        grid_picture=grid_picture,
        mention_aliases=used_aliases,
        automatic_reference_header=True,
    )


def build_high_motion_continuation_prompt(
    *,
    next_action: str,
    motion_type: str = HIGH_MOTION_TYPES[0],
    camera_path: str = HIGH_MOTION_CAMERA_PATHS[0],
    motion_rhythm: str = HIGH_MOTION_RHYTHMS[0],
    continuity_lock: str = HIGH_MOTION_CONTINUITY[0],
    sound_direction: str = "",
    custom_prompt: str = "",
    duration_mode: str = "快速运镜（0.8秒）",
    custom_duration_seconds: float = 0.8,
) -> tuple[str, str]:
    """Build a branded continuation prompt from one selected real frame."""

    if motion_type not in HIGH_MOTION_TYPES:
        raise ValueError(f"不支持的高速运动类型：{motion_type}")
    if camera_path not in HIGH_MOTION_CAMERA_PATHS:
        raise ValueError(f"不支持的高速运镜路径：{camera_path}")
    if motion_rhythm not in HIGH_MOTION_RHYTHMS:
        raise ValueError(f"不支持的速度节奏：{motion_rhythm}")
    if continuity_lock not in HIGH_MOTION_CONTINUITY:
        raise ValueError(f"不支持的连续性策略：{continuity_lock}")

    requested_seconds, frame_count, actual_seconds, delivery_frames, delivery_seconds = resolve_continuation_duration(
        duration_mode,
        custom_duration_seconds,
    )

    action = str(next_action).strip()
    custom = str(custom_prompt).strip()
    sound = str(sound_direction).strip()
    if not action and not custom:
        raise ValueError("请填写下一段动作，或提供自定义续镜提示词")

    sections = [
        "以输入首帧作为上一镜头的真实承接帧，从该帧的构图、人物姿态、运动朝向、惯性和摄影机空间位置无缝继续；不得重新开场。",
        (
            f"【续镜时间】{duration_mode}；核心动作和运镜必须从00:00.000开始，并在"
            f"00:{requested_seconds:06.3f}前完成。H3按24fps生成{frame_count}帧，实际片段约"
            f"{actual_seconds:.3f}秒；输出前裁切为{delivery_frames}帧、约{delivery_seconds:.3f}秒。"
            "对齐后多出的帧只用于生成余量，不得重复动作、延长停顿或增加第二个镜头。"
        ),
        f"【高速运动类型】{motion_type}",
        f"【下一段动作】{action}" if action else "",
        f"【高速运镜路径】{camera_path}",
        f"【速度节奏】{motion_rhythm}",
        f"【连续性锁定】{continuity_lock}",
        (
            "【画面质量】全程保持主体可识别和运动轨迹清晰；关键动作瞬间保留可辨识姿态；"
            "背景视差、景深、光影和运动模糊符合真实空间速度。高速不等于无目的甩镜或剧烈抖动。"
        ),
        (
            "【禁止】身份漂移、服装突变、运动方向反转、无因瞬移、跳帧、冻结、肢体复制、"
            "背景突然切换、镜头穿模、字幕和水印。"
        ),
        f"【声音】{sound}" if sound else "",
        f"【自由补充】{custom}" if custom else "",
    ]
    prompt = "\n".join(section for section in sections if section)
    report = "\n".join(
        [
            "H3SD高速续镜提示词：完成",
            "首帧来源：上一段视频抽取的真实帧",
            f"运动类型：{motion_type}",
            f"运镜路径：{camera_path}",
            f"速度节奏：{motion_rhythm}",
            f"连续性：{continuity_lock}",
            f"续镜时长模式：{duration_mode}",
            f"目标动作时间：{requested_seconds:.3f}秒",
            f"H3内部生成：{frame_count}帧 / {actual_seconds:.3f}秒",
            f"裁切后交付：{delivery_frames}帧 / {delivery_seconds:.3f}秒",
        ]
    )
    return prompt, report


def resolve_continuation_duration(
    duration_mode: str,
    custom_duration_seconds: float = 0.8,
) -> tuple[float, int, float, int, float]:
    """Resolve a 0.1-10 second continuation request onto H3's 17k+5 frame grid."""

    mode = str(duration_mode)
    if mode not in CONTINUATION_DURATION_MODES:
        raise ValueError(f"不支持的续镜时长模式：{mode}")
    if mode == "自定义（0.1-10秒）":
        requested_seconds = float(custom_duration_seconds)
    else:
        requested_seconds = CONTINUATION_DURATION_SECONDS[mode]
    if not math.isfinite(requested_seconds) or not 0.1 <= requested_seconds <= 10.0:
        raise ValueError("自定义续镜时长必须位于0.1到10秒之间")
    frame_count = align_h3_frame_count(requested_seconds)
    actual_seconds = frame_count / FPS
    delivery_frames = max(1, math.ceil(requested_seconds * FPS))
    delivery_seconds = delivery_frames / FPS
    return requested_seconds, frame_count, actual_seconds, delivery_frames, delivery_seconds


def build_h3_storyboard_prompt(
    *,
    strategy: str = PROMPT_STRATEGIES[0],
    subject_identity: str = "",
    scene_environment: str = "",
    start_frame: str = "",
    action_process: str = "",
    end_frame: str = "",
    emotion_expression: str = "",
    lighting_style: str = "",
    dialogue_audio: str = "",
    constraints: str = "",
    shot_size: str = SHOT_SIZE_CHOICES[0],
    camera_movement: str = CAMERA_MOVEMENT_CHOICES[0],
    camera_speed: str = CAMERA_SPEED_CHOICES[0],
    motion_strength: str = MOTION_STRENGTH_CHOICES[0],
    n_grid: str = N_GRID_CHOICES[0],
    grid_picture: str = GRID_PICTURE_CHOICES[0],
    grid_order: str = GRID_ORDER_CHOICES[0],
    free_prompt: str = "",
) -> PromptBuildResult:
    """Build an H3 prompt from optional form fields with an explicit fallback.

    N-grid means one composite storyboard image connected to one Picture slot.
    It never changes the number of H3 reference-image inputs.
    """

    # 与 build_compact_h3_prompt 共用同一份迁移：老中文档位 → 官方词。
    migrated = migrate_camera_choices(
        {
            "shot_size": shot_size,
            "movement": camera_movement,
            "speed": camera_speed,
            "motion_strength": motion_strength,
        }
    )
    shot_size = migrated["shot_size"]
    camera_movement = migrated["movement"]
    camera_speed = migrated["speed"]
    motion_strength = migrated["motion_strength"]

    if strategy not in PROMPT_STRATEGIES:
        raise ValueError(f"不支持的提示词模式：{strategy}")
    if shot_size not in SHOT_SIZE_CHOICES:
        raise ValueError(f"不支持的景别：{shot_size}")
    if camera_movement not in CAMERA_MOVEMENT_CHOICES:
        raise ValueError(f"不支持的运镜：{camera_movement}")
    if camera_speed not in CAMERA_SPEED_CHOICES:
        raise ValueError(f"不支持的镜头速度：{camera_speed}")
    if motion_strength not in MOTION_STRENGTH_CHOICES:
        raise ValueError(f"不支持的动作幅度：{motion_strength}")
    if n_grid not in N_GRID_CHOICES:
        raise ValueError(f"不支持的N宫格模式：{n_grid}")
    if grid_picture not in GRID_PICTURE_CHOICES:
        raise ValueError(f"不支持的N宫格图片槽位：{grid_picture}")
    if grid_order not in GRID_ORDER_CHOICES:
        raise ValueError(f"不支持的N宫格读取顺序：{grid_order}")

    fields = (
        ("主体与身份", subject_identity),
        ("场景与环境", scene_environment),
        ("起始画面", start_frame),
        ("动作过程", action_process),
        ("结束画面", end_frame),
        ("情绪与表情", emotion_expression),
        ("光影与画风", lighting_style),
        ("对白与声音", dialogue_audio),
        ("稳定性约束", constraints),
    )
    cleaned_fields = tuple((label, str(value).strip()) for label, value in fields)
    selected_controls = tuple(
        (label, value)
        for label, value in (
            ("景别", shot_size),
            ("运镜", camera_movement),
            ("镜头速度", camera_speed),
            ("运镜幅度", motion_strength),
        )
        if value != "自动/未指定"
    )
    has_structured_content = any(value for _, value in cleaned_fields) or bool(selected_controls)
    has_structured_content = has_structured_content or n_grid != N_GRID_CHOICES[0]
    free_text = str(free_prompt).strip()

    if strategy == "只用自由提示词":
        if not free_text:
            raise ValueError("当前选择了“只用自由提示词”，请填写自由提示词")
        return PromptBuildResult(
            prompt=free_text,
            source="只用自由提示词",
            structured_used=False,
            free_prompt_used=True,
            n_grid=N_GRID_CHOICES[0],
            grid_picture=None,
        )

    if not has_structured_content:
        if not free_text:
            raise ValueError("结构化填空与自由提示词均为空，请至少填写一种")
        return PromptBuildResult(
            prompt=free_text,
            source="结构化填空为空，已自动回退到自由提示词",
            structured_used=False,
            free_prompt_used=True,
            n_grid=N_GRID_CHOICES[0],
            grid_picture=None,
        )

    sections: list[str] = [
        "请将以下分镜要求生成一段连续、自然、可交付的视频。",
    ]
    sections.extend(f"【{label}】{value}" for label, value in cleaned_fields if value)
    if selected_controls:
        controls_text = "；".join(f"{label}：{value}" for label, value in selected_controls)
        sections.append(f"【镜头语言】{controls_text}")

    grid_picture_value: str | None = None
    if n_grid != N_GRID_CHOICES[0]:
        panel_count = int(n_grid.removesuffix("宫格"))
        grid_picture_value = grid_picture
        sections.append(
            f"【N宫格分镜执行】<{grid_picture}> 是一张内部包含 {panel_count} 个分镜画面的复合参考图，"
            f"不是 {panel_count} 张独立参考图。按“{grid_order}”将画格编号为 1–{panel_count}，"
            "严格依照画格顺序生成一条连续视频，把相邻画格之间补成连贯动作与自然镜头过渡。"
            "最终视频不得出现宫格边框、拼贴或分屏，不得重排、重复或跳过画格。"
        )

    custom_grid_order = grid_order == "自定义顺序（写入自由提示词）"
    if custom_grid_order and not free_text:
        raise ValueError("选择自定义画格顺序时，请在自由提示词中写明画格顺序")
    free_used = (
        strategy == "结构化＋自由补充" or custom_grid_order
    ) and bool(free_text)
    if free_used:
        label = "自定义画格顺序与自由补充" if custom_grid_order else "自由补充"
        sections.append(f"【{label}】{free_text}")

    source = "结构化填空"
    if free_used:
        source = "结构化填空＋自由补充"
    return PromptBuildResult(
        prompt="\n".join(sections),
        source=source,
        structured_used=True,
        free_prompt_used=free_used,
        n_grid=n_grid,
        grid_picture=grid_picture_value,
    )


def build_reference_dict(images: Sequence[Any] | Iterable[Any]) -> dict[str, Any]:
    """Build the exact dict expected by MiniMaxH3ReferenceToVideo.

    Gaps are rejected because the official node skips None entries and therefore
    compacts later inputs, which would silently change their <Picture N> number.
    """

    values = tuple(images)
    active = active_picture_slots(values)
    audit = audit_picture_mapping("", active)
    gap_errors = tuple(error for error in audit.errors if "连续接入" in error)
    if not active:
        raise ValueError("at least Picture 1 is required")
    if gap_errors:
        raise ValueError(gap_errors[0])
    return {f"ref_image_{index - 1}": values[index - 1] for index in active}


def build_production_profile(
    gpu: str,
    duration_seconds: int | float,
    steps: int,
    aspect_ratio: str,
    resolution: str,
    ref_image_size: str = "match",
) -> ProductionProfile:
    """Resolve selectable product presets and produce transparent warnings."""

    if gpu not in GPU_CHOICES + LEGACY_GPU_CHOICES:
        raise ValueError(f"unsupported gpu profile: {gpu}")
    try:
        target_seconds = round(float(duration_seconds), 6)
    except (TypeError, ValueError):
        raise ValueError("duration must be a number between 2 and 15 seconds") from None
    if not math.isfinite(target_seconds) or not MIN_DURATION_SECONDS <= target_seconds <= MAX_DURATION_SECONDS:
        raise ValueError("duration must be between 2 and 15 seconds")
    if steps not in STEP_CHOICES:
        raise ValueError("steps must be one of 4, 8, 10, 12, 15 or 20")
    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    if resolution not in RESOLUTION_LEVELS:
        raise ValueError(f"unsupported resolution: {resolution}")
    if ref_image_size not in {"match", "max"}:
        raise ValueError("ref_image_size must be 'match' or 'max'")

    width, height = resolve_h3_dimensions(aspect_ratio, resolution)
    delivery_frames = math.ceil(target_seconds * FPS)
    delivery_seconds = delivery_frames / FPS
    frames = align_h3_frame_count(target_seconds)
    actual_seconds = frames / FPS
    baseline = 864 * 480 * 124 * 12
    relative_load = (width * height * frames * steps) / baseline
    warnings: list[str] = []

    if target_seconds == 15:
        warnings.append("15 秒位于官方注明训练范围上沿，首轮按实验档处理")
    if steps == 20:
        warnings.append("20 步计算量较高；先比较 15 步是否已经达到目标")
    if ref_image_size == "max":
        warnings.append("max 会让高分辨率参考图 token 贯穿每一步，可能显著变慢")
    if width * height > H3_OFFICIAL_REFERENCE_CANVAS_PIXELS:
        warnings.append(
            "当前画布超过 H3 Base 原生 768 短边画布；这是直接扩大生成画布的实验档，显存与耗时会明显增加；正式成片更建议先生成原生768再后期超分"
        )
    elif resolution == "720p":
        warnings.append("720p 是旧版兼容档，不是 H3 原生档；新任务建议改用 768p 原生分辨率")

    if gpu == "自动检测GPU":
        warnings.append("实际显卡与主模型精度将由 H3 GPU加速加载器在执行时检测")
    elif gpu == "RTX 4090D 24GB":
        if resolution in {"720p", "768p（原生分辨率）", "1080p"}:
            warnings.append("4090D 24GB 直接生成原生768或1080实验画布风险很高，建议先用480p确认镜头，必要时用480p 再超分")
        if target_seconds >= 10 and width * height > 608 * 352:
            warnings.append("4090D 24GB 的 10/15 秒首测建议先用 360p，确认稳定后再提高画布")
    elif gpu in {"RTX 4090D 48GB", "RTX 4090 48GB"}:
        if target_seconds == 15 and width * height > 736 * 416:
            warnings.append("4090 48GB 系列的 15 秒首测建议先用 736x416 或更低档")
    elif gpu in {"RTX 5090D 32GB", "RTX 5090 32GB"}:
        if target_seconds == 10 and width * height > 736 * 416:
            warnings.append("5090 32GB 系列的 10 秒首测建议先用 736x416 或更低档")
        if target_seconds == 15 and width * height > 608 * 352:
            warnings.append("5090 32GB 系列的 15 秒首测建议先用 608x352")
    elif gpu == "RTX Pro 6000D 84GB":
        if target_seconds == 15 and steps == 20:
            warnings.append("84GB可提高驻留率，但15秒＋20步仍应通过服务器实测确认吞吐与峰值显存")

    if target_seconds == 15 and steps == 20:
        warnings.append("15 秒 + 20 步属于最高负载组合，不能作为开箱默认值")

    return ProductionProfile(
        gpu=gpu,
        duration_seconds=target_seconds,
        frames=frames,
        actual_seconds=actual_seconds,
        delivery_frames=delivery_frames,
        delivery_seconds=delivery_seconds,
        steps=steps,
        aspect_ratio=aspect_ratio,
        resolution=resolution,
        width=width,
        height=height,
        ref_image_size=ref_image_size,
        relative_sampling_load=round(relative_load, 2),
        warnings=tuple(warnings),
    )


def resolve_h3_dimensions(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    """Resolve a user-facing ratio and p-level to an H3-safe 32px canvas.

    The p-level controls the short edge in both landscape and portrait modes.
    """

    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    if resolution not in RESOLUTION_LEVELS:
        raise ValueError(f"unsupported resolution: {resolution}")

    if resolution == "768p（原生分辨率）":
        native_by_ratio = {
            "16:9 横屏": NATIVE_H3_CANVASES["16:9 原生横屏"],
            "9:16 竖屏": NATIVE_H3_CANVASES["9:16 原生竖屏"],
            "4:3 横屏": NATIVE_H3_CANVASES["4:3 原生横屏"],
            "3:4 竖屏": NATIVE_H3_CANVASES["3:4 原生竖屏"],
            "1:1 方形": NATIVE_H3_CANVASES["1:1 原生方形"],
        }
        return native_by_ratio[aspect_ratio]

    ratio_width, ratio_height = ASPECT_RATIOS[aspect_ratio]
    requested_short_edge = RESOLUTION_LEVELS[resolution]
    short_edge = _align_canvas_dimension(requested_short_edge)
    if ratio_width >= ratio_height:
        height = short_edge
        width = _align_canvas_dimension(short_edge * ratio_width / ratio_height)
    else:
        width = short_edge
        height = _align_canvas_dimension(short_edge * ratio_height / ratio_width)
    return width, height


def normalize_delivery_tier(value: Any, legacy_resolution: Any = "") -> str:
    """Resolve the five public tiers while migrating old resolution-only state."""

    tier = str(value or "").strip()
    if tier in DELIVERY_TIERS:
        return tier
    resolution = str(legacy_resolution or tier).strip()
    migrated = LEGACY_RESOLUTION_TO_DELIVERY_TIER.get(resolution)
    if migrated:
        return migrated
    raise ValueError(f"不支持的交付档位：{tier or resolution or '空'}")


def _exact_delivery_dimensions(aspect_ratio: str, short_edge: int) -> tuple[int, int]:
    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    ratio_width, ratio_height = ASPECT_RATIOS[aspect_ratio]
    if ratio_width >= ratio_height:
        height = int(short_edge)
        width = int(round(height * ratio_width / ratio_height / 2) * 2)
    else:
        width = int(short_edge)
        height = int(round(width * ratio_height / ratio_width / 2) * 2)
    return width, height


def resolve_delivery_route(aspect_ratio: str, tier: str) -> DeliveryRoute:
    """Map a public result tier to one H3 base canvas and optional SeedVR2 route."""

    selected = normalize_delivery_tier(tier)
    fast = selected in {"512p－极速", "768p－极速", "1080p－极速"}
    base_resolution = "512p" if fast else "768p（原生分辨率）"
    base_width, base_height = resolve_h3_dimensions(aspect_ratio, base_resolution)

    if selected == "512p－极速":
        output_width, output_height = base_width, base_height
        route = "h3_512_direct"
    elif selected in {"768p－极速", "768p－原生"}:
        output_width, output_height = NATIVE_H3_CANVASES[
            {
                "16:9 横屏": "16:9 原生横屏",
                "9:16 竖屏": "9:16 原生竖屏",
                "4:3 横屏": "4:3 原生横屏",
                "3:4 竖屏": "3:4 原生竖屏",
                "1:1 方形": "1:1 原生方形",
            }[aspect_ratio]
        ]
        route = "seedvr_512_to_768" if selected == "768p－极速" else "h3_768_direct"
    else:
        output_width, output_height = _exact_delivery_dimensions(aspect_ratio, 1080)
        route = "seedvr_512_to_1080" if selected == "1080p－极速" else "seedvr_768_to_1080"

    upscale = (output_width, output_height) != (base_width, base_height)
    scale = min(output_width / base_width, output_height / base_height)
    return DeliveryRoute(
        tier=selected,
        aspect_ratio=aspect_ratio,
        base_resolution=base_resolution,
        base_width=base_width,
        base_height=base_height,
        output_width=output_width,
        output_height=output_height,
        upscale=upscale,
        route=route,
        scale=round(scale, 4),
    )


def resolve_five_mode_dimensions(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    """Resolve the five-mode profile's independent ratio and resolution controls.

    The 768p choice deliberately returns MiniMax H3's documented native canvas
    for each supported ratio. Other choices keep the requested short-edge class
    and align both dimensions to H3's required 32-pixel grid.
    """

    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"unsupported aspect ratio: {aspect_ratio}")
    if resolution not in FIVE_MODE_RESOLUTION_LEVELS:
        raise ValueError(f"unsupported five-mode resolution: {resolution}")

    if resolution == "768p（原生分辨率）":
        native_by_ratio = {
            "16:9 横屏": NATIVE_H3_CANVASES["16:9 原生横屏"],
            "9:16 竖屏": NATIVE_H3_CANVASES["9:16 原生竖屏"],
            "4:3 横屏": NATIVE_H3_CANVASES["4:3 原生横屏"],
            "3:4 竖屏": NATIVE_H3_CANVASES["3:4 原生竖屏"],
            "1:1 方形": NATIVE_H3_CANVASES["1:1 原生方形"],
        }
        return native_by_ratio[aspect_ratio]

    ratio_width, ratio_height = ASPECT_RATIOS[aspect_ratio]
    short_edge = _align_canvas_dimension(FIVE_MODE_RESOLUTION_LEVELS[resolution])
    if ratio_width >= ratio_height:
        height = short_edge
        width = _align_canvas_dimension(short_edge * ratio_width / ratio_height)
    else:
        width = short_edge
        height = _align_canvas_dimension(short_edge * ratio_height / ratio_width)
    return width, height


def _align_canvas_dimension(value: int | float) -> int:
    units = math.floor(float(value) / H3_CANVAS_MULTIPLE + 0.5)
    return max(H3_CANVAS_MULTIPLE, int(units) * H3_CANVAS_MULTIPLE)


def build_output_prefix(
    project: str,
    shot: int,
    duration_seconds: int | float,
    steps: int,
    take: int = 1,
) -> str:
    """Create a stable, Windows/Linux-safe relative output prefix.

    命名规则：``H3ShotDirector/{项目名}/SH{镜号:04d}_Take{N}_{秒}s_{步数}step``。
    「第几集 / 第几场」不参与文件命名；**Take** 参与——同一镜多次生成
    按 Take 递增（第一个是 1），成片库据此排序并标出「重生成」。

    目录名取自 :data:`brand.OUTPUT_ROOT`，不在这里写死。
    """

    if int(shot) < 1:
        raise ValueError("shot must be positive")
    project_name = _sanitize_component(project) or "未命名项目"
    try:
        take_number = max(1, int(take))
    except (TypeError, ValueError):
        take_number = 1
    return (
        f"{OUTPUT_ROOT}/{project_name}/"
        f"SH{int(shot):04d}_Take{take_number}_{duration_seconds}s_{int(steps)}step"
    )


def _sanitize_component(value: str) -> str:
    cleaned = _INVALID_FILENAME_CHARS.sub("_", str(value).strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned.strip(". _")


def _format_slots(slots: Iterable[int]) -> str:
    values = tuple(slots)
    return "、".join(f"Picture {slot}" for slot in values) if values else "无"
