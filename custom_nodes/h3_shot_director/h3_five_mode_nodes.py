"""Branded facade nodes for the five H3SD MiniMax H3 input modes.

Only these H3SD nodes need to appear on the public workflow canvas.  Official
ComfyUI execution nodes remain implementation details called from Python.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any, Mapping

import folder_paths
import nodes as comfy_nodes
import torch
import torch.nn.functional as F
from comfy_api.latest import io
from comfy_extras.nodes_custom_sampler import BasicScheduler, KSamplerSelect, RandomNoise
from comfy_extras.nodes_minimax_h3 import (
    MiniMaxH3ImageToVideo,
    MiniMaxH3ReferenceToVideo,
    MiniMaxH3SigmaShift,
)
try:
    from comfy_extras.nodes_minimax_h3 import MiniMaxH3AddGuide
except ImportError:
    # Ref2VA itself still works on the first H3-enabled ComfyUI builds.  Only
    # the newer exact "references + anchored frame" combination is gated.
    MiniMaxH3AddGuide = None
try:
    from comfy_extras.nodes_lt import LTXVConcatAVLatent
except ImportError:
    # 对口型要用它把原声潜空间拼进联合底片；没有它就退回「使用原声」的行为。
    LTXVConcatAVLatent = None
from comfy_extras.nodes_video import CreateVideo, GetVideoComponents, LoadVideo

from .brand import BRAND, CATEGORY_ROOT, NODE_PREFIX
from .control_desk_memory import unload_all_models
from .core import (
    ASPECT_RATIOS,
    CAMERA_MOVEMENT_CHOICES,
    CAMERA_SPEED_CHOICES,
    FIVE_MODE_GENERATION_STRATEGIES,
    FIVE_MODE_RESOLUTION_LEVELS,
    GPU_CHOICES,
    GRID_ORDER_CHOICES,
    MOTION_STRENGTH_CHOICES,
    NATIVE_H3_SCHEDULERS,
    N_GRID_CHOICES,
    REFERENCE_ALIASES,
    REFERENCE_ROLES,
    SHOT_SIZE_CHOICES,
    align_h3_frame_count,
    build_reference_dict,
    normalize_reference_video_24fps,
    resolve_five_mode_dimensions,
)
from .h3_five_mode_core import (
    BALANCED_INPUT_MODES,
    CHINESE_PROMPT_MODES,
    build_balanced_chinese_prompt,
    build_base_chinese_prompt,
    build_ref_chinese_prompt,
    validate_required_sections,
)
from .h3_reference_pack import build_reference_pack, select_source_audio
from .nodes import (
    H3_AUDIO_REFERENCE_PACK,
    H3_REFERENCE_ITEM,
    H3SDAudioCoreLoader,
    H3SDAudioRestorer,
    H3SDDirectorGuide,
    H3SDH3Fl2vaGpuOptimizedModelLoader,
    H3SDH3GpuOptimizedModelLoader,
    H3SDH3QualityMasterExporter,
    H3SDH3SageAttentionAccelerator,
    H3SDJointRenderer,
    H3SDLanguageCoreLoader,
    H3SDRenderKernel,
    H3SDVisionCoreLoader,
    H3SDVisionRestorer,
)
from .vendor.minimax_motion_context import segment_continuity_bridge as bridge
from .second_pass import continuity_output_latent, run_shot_second_pass

log = logging.getLogger("h3_shot_director.five_mode_nodes")


CATEGORY = f"{CATEGORY_ROOT}/H3五模式"
H3_FIVE_IMAGE_PACK = io.Custom("H3SD_H3_FIVE_IMAGE_PACK")
H3_VIDEO_REFERENCE_ITEM = io.Custom("H3SD_H3_VIDEO_REFERENCE_ITEM")
H3_VIDEO_REFERENCE_PACK = io.Custom("H3SD_H3_VIDEO_REFERENCE_PACK")
H3_FULL_REFERENCE_PACK = io.Custom("H3SD_H3_FULL_REFERENCE_PACK")
H3_RUNTIME_PACK = io.Custom("H3SD_H3_RUNTIME_PACK")

_NO_VIDEO_SELECTED = "未选择视频"
_DURATION_OPTIONS = ("5秒", "10秒", "15秒")
_STEP_OPTIONS = ("4步", "8步", "10步", "12步", "15步", "20步")
_VIDEO_ROLES = ("动作与节奏", "运镜与剪辑", "人物动作", "场景运动", "续镜参考")
_VIDEO_RETENTION_MODES = (
    "weak_reference",
    "attribute_transfer",
    "partially_preserved",
    "fully_preserved",
)
_MIN_REFERENCE_SECONDS = 2.0
_MAX_REFERENCE_SECONDS = 15.0
_MAX_REFERENCE_TOTAL_SECONDS = 15.0
_MAX_REFERENCE_FILES = 12
#: 声音四态：生成声音 / 使用原声 / 对口型 / 静音（取代原来的静音布尔）。
#:
#: ``lipsync`` 与 ``source`` 的区别：两者都拿参考音频当成品音轨，但 ``source``
#: 是采样完再换轨（画面按模型自己的节奏唱，口型对不上），``lipsync`` 把原声
#: 编码成音频潜空间、用零噪声掩膜钉进联合底片，采样时音频那一路不更新，
#: 画面只能跟着这条原声做口型。
AUDIO_MODE_GENERATE = "generate"
AUDIO_MODE_SOURCE = "source"
AUDIO_MODE_LIPSYNC = "lipsync"
AUDIO_MODE_MUTE = "mute"
AUDIO_MODE_CHOICES = (
    AUDIO_MODE_GENERATE,
    AUDIO_MODE_SOURCE,
    AUDIO_MODE_LIPSYNC,
    AUDIO_MODE_MUTE,
)
_AUDIO_MODE_LABELS = {
    AUDIO_MODE_GENERATE: "生成声音",
    AUDIO_MODE_SOURCE: "使用原声",
    AUDIO_MODE_LIPSYNC: "对口型（原声驱动）",
    AUDIO_MODE_MUTE: "静音",
}
#: 中文文案 → 内部值：接口直接传中文时也能识别。
_AUDIO_MODE_ALIASES = {
    "生成声音": AUDIO_MODE_GENERATE,
    "使用原声": AUDIO_MODE_SOURCE,
    "对口型": AUDIO_MODE_LIPSYNC,
    "对口型（原声驱动）": AUDIO_MODE_LIPSYNC,
    "对口型(原声驱动)": AUDIO_MODE_LIPSYNC,
    "静音": AUDIO_MODE_MUTE,
    AUDIO_MODE_GENERATE: AUDIO_MODE_GENERATE,
    AUDIO_MODE_SOURCE: AUDIO_MODE_SOURCE,
    AUDIO_MODE_LIPSYNC: AUDIO_MODE_LIPSYNC,
    AUDIO_MODE_MUTE: AUDIO_MODE_MUTE,
}
#: 需要原声轨的两档：取轨规则完全一样，只是用不用它驱动画面不同。
SOURCE_LIKE_MODES = frozenset({AUDIO_MODE_SOURCE, AUDIO_MODE_LIPSYNC})
#: 取不到原声时的统一提示（运行报告与底栏都用这一句）。
SOURCE_AUDIO_FALLBACK_REASON = "没有可用原声，已回退为生成声音"
_PUBLIC_MODE_TO_CODE = {
    "文生音视频": "T2VA",
    "首帧音视频": "I2VA",
    "首尾帧音视频": "FL2VA",
    "尾帧音视频": "L2VA",
    "多参音视频": "Ref2VA",
}
_LEGACY_MODE_CODES = frozenset(_PUBLIC_MODE_TO_CODE.values())
_INFERENCE_PROFILE_STANDARD = "standard"
_INFERENCE_PROFILE_FL2VA_TURBO_8 = "fl2va_turbo_8"
_INFERENCE_PROFILE_REF2VA_TURBO_4 = "ref2va_turbo_4"
_FL2VA_TURBO_8_LORA = "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"
_REF2VA_TURBO_4_LORA = "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors"
#: 每条 Turbo 路线适用的模式家族、步数与调度器。
_INFERENCE_PROFILES = {
    _INFERENCE_PROFILE_STANDARD: {
        "label": "标准 H3（INT8 ConvRot）",
        "modes": ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"),
        "steps": None,
        "sampler": "res_multistep",
        "scheduler": None,
        "lora": "",
    },
    _INFERENCE_PROFILE_FL2VA_TURBO_8: {
        "label": "FL2VA 8步 Turbo",
        "modes": ("T2VA", "I2VA", "FL2VA", "L2VA"),
        "steps": 8,
        "sampler": "euler",
        "scheduler": "simple",
        "lora": _FL2VA_TURBO_8_LORA,
    },
    _INFERENCE_PROFILE_REF2VA_TURBO_4: {
        "label": "Ref2VA 4步 Turbo",
        "modes": ("Ref2VA",),
        "steps": 4,
        "sampler": "euler",
        "scheduler": "simple",
        "lora": _REF2VA_TURBO_4_LORA,
    },
}


def _profile_spec(profile: str) -> Mapping[str, Any]:
    return _INFERENCE_PROFILES.get(str(profile), _INFERENCE_PROFILES[_INFERENCE_PROFILE_STANDARD])


#: Turbo 权重文件名里的步数上限，例如 ``..._turbo_4step_...`` → 4。
_TURBO_STEP_PATTERN = re.compile(r"(\d+)\s*step", re.IGNORECASE)
#: Turbo 权重所属的模式家族。
_TURBO_FAMILY_MODES = {
    "ref2va": ("Ref2VA",),
    "fl2va": ("T2VA", "I2VA", "FL2VA", "L2VA"),
}


def _turbo_step_cap(lora_name: str) -> int:
    """Turbo 权重文件的步数上限；不是 Turbo 权重时返回 0。"""

    match = _TURBO_STEP_PATTERN.search(str(lora_name or ""))
    return int(match.group(1)) if match else 0


def _turbo_family(lora_name: str) -> str:
    """Turbo 权重属于哪个模式家族：``ref2va`` / ``fl2va`` / 空。"""

    name = str(lora_name or "").lower()
    if "ref2v" in name:
        return "ref2va"
    if "fl2v" in name:
        return "fl2va"
    return ""

def _runtime_family(mode: str) -> str:
    return "ref2va" if str(mode) == "Ref2VA" else "fl2va"


def _resolve_named_lora(filename: str) -> str:
    available = [str(item) for item in folder_paths.get_filename_list("loras")]
    if filename in available:
        return filename
    basename_matches = [item for item in available if Path(item.replace("\\", "/")).name == filename]
    if basename_matches:
        # ComfyUI accepts the returned model-relative path.  A deterministic
        # ordering keeps cache identity stable when users keep archival copies
        # in more than one LoRA subfolder.
        return sorted(basename_matches, key=lambda item: (len(item), item.casefold()))[0]
    raise FileNotFoundError(
        "缺少8步Turbo LoRA："
        f"{filename}；请放入ComfyUI/models/loras后重启或刷新模型列表"
    )


def _fit_keyframe_to_canvas(image: Any, width: int, height: int, policy: str) -> Any:
    """Apply the explicit keyframe fit contract before H3 conditioning."""

    if image is None:
        return None
    if not isinstance(image, torch.Tensor) or image.ndim != 4:
        raise ValueError("关键帧必须是ComfyUI IMAGE批次")
    policy = str(policy or "follow_ratio")
    if policy not in {"follow_ratio", "contain_pad", "cover_crop"}:
        raise ValueError(f"不支持的关键帧适配方式：{policy}")
    target_width, target_height = int(width), int(height)
    source_height, source_width = int(image.shape[1]), int(image.shape[2])
    source = image[..., :3].permute(0, 3, 1, 2)

    if policy == "follow_ratio":
        fitted = F.interpolate(
            source,
            size=(target_height, target_width),
            mode="bicubic",
            align_corners=False,
            antialias=True,
        )
    else:
        scale = (
            min(target_width / source_width, target_height / source_height)
            if policy == "contain_pad"
            else max(target_width / source_width, target_height / source_height)
        )
        resized_width = max(1, int(round(source_width * scale)))
        resized_height = max(1, int(round(source_height * scale)))
        resized = F.interpolate(
            source,
            size=(resized_height, resized_width),
            mode="bicubic",
            align_corners=False,
            antialias=True,
        )
        if policy == "contain_pad":
            pad_x = target_width - resized_width
            pad_y = target_height - resized_height
            fitted = F.pad(
                resized,
                (pad_x // 2, pad_x - pad_x // 2, pad_y // 2, pad_y - pad_y // 2),
                mode="replicate",
            )
        else:
            start_x = max(0, (resized_width - target_width) // 2)
            start_y = max(0, (resized_height - target_height) // 2)
            fitted = resized[
                :,
                :,
                start_y : start_y + target_height,
                start_x : start_x + target_width,
            ]
    return fitted.permute(0, 2, 3, 1).clamp(0.0, 1.0).contiguous()


def _normalize_runtime_mode(value: str) -> str:
    """Keep the public canvas Chinese while preserving the internal H3 code."""

    raw = str(value)
    if raw in _PUBLIC_MODE_TO_CODE:
        return _PUBLIC_MODE_TO_CODE[raw]
    if raw in _LEGACY_MODE_CODES:
        return raw
    raise ValueError(f"不支持的生成模式：{raw}")


def _editor_block(title: str, content: str = "") -> str:
    body = str(content or "").strip()
    return f"【{title}】" + (f"\n{body}" if body else "\n")


def _display(english: str, chinese: str) -> str:
    """节点显示名：``ShotDirector_<英文标识>|<中文名>``。"""

    return f"{NODE_PREFIX}{english}|{chinese}"


def _display_for_node(node_id: str, chinese: str) -> str:
    """按节点 id 生成显示名。

    英文标识取 node_id 去掉 ``H3SD_`` 前缀后的部分，
    中文名是该节点自己的名字（不是产品名）。
    """

    english = str(node_id or "")
    if english.startswith("H3SD_"):
        english = english[5:]
    return _display(english, chinese)


def _filename_alias(filename: str, fallback: str) -> str:
    stem = Path(str(filename or "")).stem.strip()
    stem = re.sub(r"[\s，。；;：:！？!?,、<>\[\]{}()（）]+", "_", stem).strip("_")
    if not stem:
        return fallback
    return stem if stem.startswith("@") else f"@{stem}"


def _dedupe_alias(alias: str, used: set[str]) -> str:
    candidate = alias
    suffix = 2
    while candidate in used:
        candidate = f"{alias}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _normalize_audio_mode(audio_mode: Any, mute: Any = False) -> str:
    """把 ``audio_mode`` 与旧的 ``mute`` 布尔归一化成四态。

    老工作流里只有静音布尔，节点收到的是 ``audio_mode`` 的默认值
    ``generate``；因此归一化规则是：

    1. 显式的 ``source`` / ``lipsync`` / ``mute`` 优先（新的四态选择说了算）；
    2. 其余情况看旧布尔：``mute=True`` → ``mute``（老工作流照旧静音）；
    3. 都不是 → ``generate``。
    """

    raw = str(audio_mode or "").strip().lower()
    mode = _AUDIO_MODE_ALIASES.get(raw, "")
    if mode in {AUDIO_MODE_SOURCE, AUDIO_MODE_LIPSYNC, AUDIO_MODE_MUTE}:
        return mode
    if bool(mute):
        return AUDIO_MODE_MUTE
    return AUDIO_MODE_GENERATE


def _sorted_audio_items(audios: Mapping[str, Any] | None) -> list[tuple[str, Any]]:
    """按 key 结尾的序号排序，保证原声优先级稳定。"""

    def sort_key(item: tuple[str, Any]) -> tuple[int, str]:
        match = re.search(r"[0-9]+$", str(item[0]))
        return (int(match.group(0)) if match else 0, str(item[0]))

    return sorted(
        ((str(key), value) for key, value in dict(audios or {}).items()),
        key=sort_key,
    )


def _source_audio_metadata(pack: Mapping[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """从参考包里取出「视频原声」与「独立参考声音」的 token 元信息。

    参考包的 ``audio_sources`` 把 ``<Audio N>`` 标成 ``video_soundtrack``
    或 ``standalone``；``token_map`` 给出对应的别名与文件名。
    """

    token_map = list((pack or {}).get("token_map") or [])
    audio_sources = dict((pack or {}).get("audio_sources") or {})
    video_meta: list[dict[str, Any]] = []
    standalone_meta: list[dict[str, Any]] = []
    for entry in token_map:
        token = str(entry.get("token") or "")
        kind = str(entry.get("kind") or "")
        source = str(audio_sources.get(token) or "")
        info = {
            "token": token,
            "alias": str(entry.get("alias") or ""),
            "filename": str(entry.get("filename") or ""),
            "role": str(entry.get("role") or ""),
        }
        if kind == "参考视频原声" or source == "video_soundtrack":
            video_meta.append(info)
        elif kind == "参考声音" or source == "standalone":
            standalone_meta.append(info)
    return {"video_soundtrack": video_meta, "standalone": standalone_meta}


def _select_source_audio(
    reference_pack: Mapping[str, Any] | None = None,
    video_pack: Mapping[str, Any] | None = None,
    audio_pack: Mapping[str, Any] | None = None,
    selection: Any = "",
) -> tuple[Any, dict[str, Any]]:
    """按「参考视频原声 → 独立参考音频」的优先级挑一条原声。

    ``selection`` 是工作台存的 ``sound.source_audio``（``""`` / ``"video:N"`` / ``"audio:N"``）：

    * ``video:N``：第 N 个**勾了「同时参考原声」的启用视频**（与提示词 ``<Audio k>`` 的编号
      不是一回事——视频原声之间按顺序排 ``<Audio 1..k>``）；
    * ``audio:N``：第 N 路**启用的独立参考声音**；
    * 空串或指定路不可用：回退到原有优先级（第一条视频原声 → 第一路独立音频），
      ``info["fallback"]`` 为真，报告里能看到 requested 与 token。

    返回 ``(音轨, 说明)``；没有可用原声时音轨是 ``None``，说明里带原因。
    音轨本身来自参考视频上传节点已经抽好的音频（勾了「同时参考原声」才有）
    与独立参考声音包，因此这里不需要再解一次码。
    """

    pack = dict(reference_pack or {})
    video_audios = pack.get("ref_video_audios") or dict(video_pack or {}).get("ref_video_audios") or {}
    standalone_audios = pack.get("ref_audios") or dict(audio_pack or {}).get("ref_audios") or {}
    metadata = _source_audio_metadata(pack)
    if not metadata.get("video_soundtrack"):
        # 只接了视频参考包时，元信息从包里的条目取。
        items = [
            item
            for item in list((video_pack or {}).get("items") or [])
            if item.get("include_audio")
        ]
        if items:
            metadata["video_soundtrack"] = [
                {
                    "token": "",
                    "alias": str(items[0].get("alias") or ""),
                    "filename": str(items[0].get("filename") or ""),
                    "role": str(items[0].get("role") or ""),
                }
            ]
    video_items = _sorted_audio_items(video_audios)
    standalone_items = _sorted_audio_items(standalone_audios)
    candidates = {
        "video_soundtrack": len(video_items),
        "standalone": len(standalone_items),
    }
    requested = str(selection or "").strip()
    # 选择规则与状态层 / 前端共用同一份（h3_reference_pack.select_source_audio）。
    video_positions = [
        int(match.group(0)) for key, _ in video_items if (match := re.search(r"[0-9]+$", str(key)))
    ]
    audio_positions = list(range(1, len(standalone_items) + 1))
    picked = select_source_audio(requested, video_positions, audio_positions)

    if picked["token_index"] and picked["kind"] == "video":
        key, audio = video_items[picked["position"]]
        soundtracks = metadata.get("video_soundtrack") or []
        info = dict(soundtracks[picked["position"]] if picked["position"] < len(soundtracks) else {})
        info.update(
            {
                "kind": "video_soundtrack",
                "pack_key": key,
                "source_label": "参考视频原声",
                "requested": picked["requested"],
                "fallback": picked["fallback"],
                "token": f"<Audio {picked['token_index']}>",
                "candidates": candidates,
            }
        )
        return audio, info
    if picked["token_index"] and picked["kind"] == "audio":
        key, audio = standalone_items[picked["position"]]
        standalone_meta = metadata.get("standalone") or []
        info = dict(
            standalone_meta[picked["position"]]
            if picked["position"] < len(standalone_meta)
            else {}
        )
        info.update(
            {
                "kind": "standalone",
                "pack_key": key,
                "source_label": "独立参考音频",
                "requested": picked["requested"],
                "fallback": picked["fallback"],
                "token": f"<Audio {picked['token_index']}>",
                "candidates": candidates,
            }
        )
        return audio, info
    return None, {
        "kind": "",
        "source_label": "",
        "requested": picked["requested"],
        "fallback": picked["fallback"],
        "candidates": candidates,
        "reason": (
            "参考素材里没有可用原声：参考视频没有勾选「同时参考原声」，"
            "也没有独立参考音频"
        ),
    }


def _fit_audio_to_frames(audio: Any, frames: int) -> Any:
    """把原声音轨裁/补到与画面等长。

    短于画面的部分补静音：下游的时长裁切节点要求声音不短于画面，
    否则会直接报错。
    """

    if not isinstance(audio, Mapping) or audio.get("waveform") is None:
        return audio
    waveform = audio.get("waveform")
    sample_rate = int(audio.get("sample_rate") or audio.get("sampler_rate") or 0)
    if sample_rate <= 0 or not hasattr(waveform, "shape"):
        return audio
    target = max(1, int(round(float(frames) / 24.0 * sample_rate)))
    current = int(waveform.shape[-1])
    if current == target:
        return audio
    fitted = dict(audio)
    if current > target:
        fitted["waveform"] = waveform[..., :target]
    else:
        padding = waveform.new_zeros(*waveform.shape[:-1], target - current)
        fitted["waveform"] = torch.cat([waveform, padding], dim=-1)
    return fitted


class H3SDH3FiveModeProfile(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3FiveModeProfile",
            display_name=_display("H3FiveModeProfile", "H3五模式生产档位"),
            category=CATEGORY,
            description="五种H3导演台共用的比例、分辨率、时长、步数和执行档位。",
            inputs=[
                io.Combo.Input("gpu", display_name="运行档位", options=list(GPU_CHOICES), default=GPU_CHOICES[0]),
                io.Combo.Input("duration", display_name="视频时长", options=list(_DURATION_OPTIONS), default="5秒"),
                io.Combo.Input("steps", display_name="质量步数", options=list(_STEP_OPTIONS), default="15步"),
                io.Combo.Input(
                    "aspect_ratio",
                    display_name="画面比例",
                    options=list(ASPECT_RATIOS),
                    default="16:9 横屏",
                ),
                io.Combo.Input(
                    "resolution",
                    display_name="分辨率",
                    options=list(FIVE_MODE_RESOLUTION_LEVELS),
                    default="768p（原生分辨率）",
                ),
                io.Combo.Input(
                    "quality_strategy",
                    display_name="生成策略",
                    options=list(FIVE_MODE_GENERATION_STRATEGIES),
                    default="测试视频",
                ),
                io.Combo.Input(
                    "reference_quality",
                    display_name="参考素材质量",
                    options=["标准（推荐）", "身份强化（更慢）"],
                    default="标准（推荐）",
                ),
            ],
            outputs=[
                io.Int.Output(display_name="宽"),
                io.Int.Output(display_name="高"),
                io.Int.Output(display_name="H3帧数"),
                io.Int.Output(display_name="质量步数"),
                io.Int.Output(display_name="选择秒数"),
                io.String.Output(display_name="参考素材策略"),
                io.String.Output(display_name="生成计划"),
                io.String.Output(display_name="档位报告"),
                io.String.Output(display_name="运行档位"),
            ],
        )

    @classmethod
    def execute(cls, gpu, duration, steps, aspect_ratio, resolution, quality_strategy, reference_quality):
        duration_seconds = int(str(duration).removesuffix("秒"))
        step_count = int(str(steps).removesuffix("步"))
        if step_count not in {4, 8, 10, 12, 15, 20}:
            raise ValueError("H3五模式只接受4、8、10、12、15、20步")
        width, height = resolve_five_mode_dimensions(str(aspect_ratio), str(resolution))
        frames = align_h3_frame_count(duration_seconds)
        reference_size = "max" if str(reference_quality).startswith("身份强化") else "match"
        scheduler = FIVE_MODE_GENERATION_STRATEGIES[str(quality_strategy)]
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/five-mode-profile-v1.1",
                "aspect_ratio": str(aspect_ratio),
                "resolution": str(resolution),
                "canvas": f"{width}x{height}",
                "duration_seconds": duration_seconds,
                "frames": frames,
                "steps": step_count,
                "reference_quality": str(reference_quality),
                "generation_strategy": str(quality_strategy),
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(
            width,
            height,
            frames,
            step_count,
            duration_seconds,
            reference_size,
            scheduler,
            report,
            str(gpu),
        )


class H3SDH3KeyframeUpload(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        input_dir = folder_paths.get_input_directory()
        files = [name for name in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, name))]
        files = folder_paths.filter_files_content_types(files, ["image"])
        return io.Schema(
            node_id="H3SD_H3KeyframeUpload",
            display_name=_display("H3KeyframeUpload", "H3关键帧上传"),
            category=CATEGORY,
            description="上传首帧或尾帧。文件只作为本工作流指定的真实关键帧使用。",
            inputs=[
                io.Combo.Input("image", display_name="上传关键帧", options=sorted(files), upload=io.UploadType.image),
            ],
            outputs=[io.Image.Output(display_name="关键帧"), io.Mask.Output(display_name="遮罩")],
        )

    @classmethod
    def execute(cls, image):
        loaded_image, loaded_mask = comfy_nodes.LoadImage().load_image(image)
        return io.NodeOutput(loaded_image, loaded_mask)

    @classmethod
    def fingerprint_inputs(cls, image):
        return comfy_nodes.LoadImage.IS_CHANGED(image)

    @classmethod
    def validate_inputs(cls, image):
        return comfy_nodes.LoadImage.VALIDATE_INPUTS(image)


def _prompt_inputs():
    return [
        io.Float.Input(
            "duration_seconds", display_name="视频时长（自动连接）", force_input=True,
            min=2.0, max=15.0, step=0.1,
        ),
        io.Combo.Input(
            "input_mode",
            display_name="填写方式",
            options=list(CHINESE_PROMPT_MODES),
            default=CHINESE_PROMPT_MODES[0],
        ),
        io.String.Input(
            "simple_description",
            display_name="视频内容｜直接写自然中文",
            multiline=True,
            dynamic_prompts=True,
            default="描述人物、场景、动作、运镜、声音和结尾画面。",
        ),
        io.String.Input("shot_1", display_name="镜头1（分镜模式）", multiline=True, dynamic_prompts=True, default=""),
        io.Float.Input("shot_2_start", display_name="镜头2开始秒数", default=2.0, min=0.1, max=15.0, step=0.1),
        io.String.Input("shot_2", display_name="镜头2（可空）", multiline=True, dynamic_prompts=True, default=""),
        io.Float.Input("shot_3_start", display_name="镜头3开始秒数", default=4.0, min=0.2, max=15.0, step=0.1),
        io.String.Input("shot_3", display_name="镜头3（可空）", multiline=True, dynamic_prompts=True, default=""),
        io.String.Input(
            "constraints",
            display_name="不希望出现（可空）",
            multiline=True,
            default="人物复制、脸部漂移、肢体变形、武器重复、闪烁、字幕和水印",
        ),
        io.String.Input(
            "overall_soundscape",
            display_name="环境声与动作声音（可空）",
            multiline=True,
            default="",
        ),
        io.String.Input(
            "non_diegetic_music",
            display_name="观众配乐（可空）",
            multiline=True,
            default="",
        ),
        io.String.Input(
            "free_prompt",
            display_name="自由提示词（高级用户）",
            multiline=True,
            dynamic_prompts=True,
            default="",
        ),
    ]


class _H3SDBaseChinesePromptNode(io.ComfyNode):
    MODE = "T2VA"
    NODE_ID = ""
    DISPLAY = ""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=cls.NODE_ID,
            display_name=_display_for_node(cls.NODE_ID, cls.DISPLAY),
            category=CATEGORY,
            description=(
                "默认只需填写一段自然中文；节点内部自动生成本模式需要的H3三段结构。"
                "自由提示词模式原样放行，不翻译、不调用API。"
            ),
            inputs=_prompt_inputs(),
            outputs=[io.String.Output(display_name="H3中文导演稿"), io.String.Output(display_name="编排报告")],
        )

    @classmethod
    def execute(cls, **kwargs):
        result = build_base_chinese_prompt(mode=cls.MODE, **kwargs)
        return io.NodeOutput(result.prompt, f"{BRAND}\n{result.render()}")


class H3SDH3T2VAChinesePrompt(_H3SDBaseChinesePromptNode):
    MODE = "T2VA"
    NODE_ID = "H3SD_H3T2VAChinesePrompt"
    DISPLAY = "T2VA中文导演编排"


class H3SDH3I2VAChinesePrompt(_H3SDBaseChinesePromptNode):
    MODE = "I2VA"
    NODE_ID = "H3SD_H3I2VAChinesePrompt"
    DISPLAY = "I2VA中文首帧导演编排"


class H3SDH3FL2VAChinesePrompt(_H3SDBaseChinesePromptNode):
    MODE = "FL2VA"
    NODE_ID = "H3SD_H3FL2VAChinesePrompt"
    DISPLAY = "FL2VA中文首尾帧导演编排"


class H3SDH3L2VAChinesePrompt(_H3SDBaseChinesePromptNode):
    MODE = "L2VA"
    NODE_ID = "H3SD_H3L2VAChinesePrompt"
    DISPLAY = "L2VA中文尾帧导演编排"


def _balanced_prompt_inputs(mode: str):
    """A compact public editor that keeps professional controls visible."""

    content_hints = {
        "T2VA": "直接描述人物、场景、动作、运镜、声音和结尾画面。本模式是纯文字生成，不使用@素材。",
        "I2VA": "描述首帧之后发生的动作、运镜、声音和结尾画面。首帧已经由左侧图片确定，不需要填写@。",
        "FL2VA": "描述首帧如何自然发展到尾帧，写清中间动作、转折、运镜和声音，不需要填写@。",
        "L2VA": "围绕尾帧倒推前置动作，说明开场、发展过程和如何稳定落到尾帧，不需要填写@。",
        "Ref2VA": "输入@选择已经启用的图片、视频或声音，再描述人物、场景、动作、运镜、对白和结尾画面。",
    }

    inputs = [
        io.Float.Input(
            "duration_seconds", display_name="视频时长（自动连接）", force_input=True,
            min=2.0, max=15.0, step=0.1,
        ),
        io.Combo.Input(
            "input_mode",
            display_name="创作方式",
            options=list(BALANCED_INPUT_MODES),
            default=BALANCED_INPUT_MODES[0],
            tooltip=(
                "填了「分行提示词」就按行走；创作方式只在没填行时生效。"
                "工作台（镜导台）不再暴露这一项，一律走时间轴模式。"
            ),
        ),
        io.String.Input(
            "content",
            display_name="① 主要画面与动作｜必填",
            multiline=True,
            dynamic_prompts=True,
            default="",
            placeholder=content_hints.get(mode, content_hints["T2VA"]),
        ),
        io.String.Input(
            "overall_soundscape",
            display_name="② 环境声与动作声｜可选",
            multiline=True,
            default="",
            placeholder="例如：雨声、脚步声、衣料摩擦声、刀剑碰撞声；不需要可留空。",
        ),
        io.String.Input(
            "non_diegetic_music",
            display_name="③ 背景配乐｜可选",
            multiline=True,
            default="",
            placeholder="例如：低沉鼓点逐渐加速，结尾骤停；不需要配乐可留空。",
        ),
        io.String.Input(
            "constraints",
            display_name="④ 禁止出现｜建议保留",
            multiline=True,
            default="人物复制、脸部漂移、肢体变形、武器重复、闪烁、字幕和水印",
            placeholder="填写不希望出现的问题，例如人物复制、脸部漂移、肢体变形。",
        ),
        io.String.Input(
            "advanced_supplement",
            display_name="⑤ 额外导演要求｜可选",
            multiline=True,
            dynamic_prompts=True,
            default="",
            placeholder="例如：人物身份全程一致；关键动作保持清晰；结尾稳定停住。",
        ),
        io.Combo.Input(
            "shot_size",
            display_name="景别",
            options=list(SHOT_SIZE_CHOICES),
            default=SHOT_SIZE_CHOICES[0],
        ),
        io.Combo.Input(
            "camera_movement",
            display_name="运镜",
            options=list(CAMERA_MOVEMENT_CHOICES),
            default=CAMERA_MOVEMENT_CHOICES[0],
        ),
        io.Combo.Input(
            "camera_speed",
            display_name="镜头速度",
            options=list(CAMERA_SPEED_CHOICES),
            default=CAMERA_SPEED_CHOICES[0],
        ),
        io.Combo.Input(
            "motion_strength",
            display_name="运镜幅度",
            options=list(MOTION_STRENGTH_CHOICES),
            default=MOTION_STRENGTH_CHOICES[0],
        ),
        io.String.Input(
            "camera_focus",
            display_name="运镜焦点｜可选",
            multiline=True,
            dynamic_prompts=True,
            default="",
            placeholder="例如：焦点始终落在人物眼睛；或 焦点从手部移到面部。",
        ),
        io.String.Input(
            "prompt_rows",
            display_name="分行提示词｜JSON",
            multiline=True,
            default="",
            placeholder='[{"start":0.0,"end":2.5,"text":"第一段"},{"start":2.5,"end":5.0,"text":"第二段"}]',
        ),
        io.String.Input(
            "global_prompt_text",
            display_name="全局提示词（工作台自动连接）",
            multiline=True,
            default="",
            placeholder="全局提示词只能 @素材；主体名请写进分镜提示词里用。",
        ),
        io.String.Input(
            "dialogue",
            display_name="台词（工作台自动连接）",
            multiline=True,
            default="",
            advanced=True,
            socketless=True,
            tooltip="逐镜结构化台词（官方 §5.4／§5.5）。由工作台生成，手填可留空。",
        ),
        io.String.Input(
            "visible_text",
            display_name="画面可见文字（工作台自动连接）",
            multiline=True,
            default="",
            advanced=True,
            socketless=True,
            tooltip="画面上真实可见的文字（招牌／字幕／霓虹字），由工作台生成。",
        ),
        io.String.Input(
            "speaker_ids",
            display_name="说话人编号表（工作台自动连接）",
            multiline=True,
            default="",
            advanced=True,
            socketless=True,
            tooltip="全片说话人编号：官方要求同一说话人跨镜头保持同一个 (Sx)，所以编号一次分配、全片复用。",
        ),
    ]
    if mode == "Ref2VA":
        inputs.extend(
            [
                io.Combo.Input(
                    "n_grid",
                    display_name="分镜图的N宫格类型",
                    options=list(N_GRID_CHOICES),
                    default=N_GRID_CHOICES[0],
                ),
                io.Combo.Input(
                    "grid_order",
                    display_name="画格读取顺序",
                    options=list(GRID_ORDER_CHOICES),
                    default=GRID_ORDER_CHOICES[0],
                ),
                io.String.Input(
                    "subjects",
                    display_name="主体清单｜JSON",
                    multiline=True,
                    default="",
                    placeholder=(
                        '[{"name":"女主角","category":"people_animals_objects",'
                        '"description":"long dark hair","picture_tokens":["<Picture 1>"]}]'
                    ),
                ),
            ]
        )
    return inputs


class _H3SDBalancedChineseDirector(io.ComfyNode):
    MODE = "T2VA"
    NODE_ID = ""
    DISPLAY = ""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=cls.NODE_ID,
            display_name=_display_for_node(cls.NODE_ID, cls.DISPLAY),
            category=CATEGORY,
            description=(
                "标准导演适合直接描述画面；时间轴分镜按‘0秒｜内容’逐行填写；"
                "高级直通会原样使用完整提示词。内部不翻译、不调用API。"
            ),
            inputs=_balanced_prompt_inputs(cls.MODE),
            outputs=[io.String.Output(display_name="H3导演稿"), io.String.Output(display_name="编排报告")],
        )

    @classmethod
    def execute(cls, **kwargs):
        result = build_balanced_chinese_prompt(mode=cls.MODE, **kwargs)
        return io.NodeOutput(result.prompt, f"{BRAND}\n{result.render()}")


class H3SDH3T2VABalancedChineseDirector(_H3SDBalancedChineseDirector):
    MODE = "T2VA"
    NODE_ID = "H3SD_H3T2VABalancedChineseDirector"
    DISPLAY = "T2VA中文导演台"


class H3SDH3I2VABalancedChineseDirector(_H3SDBalancedChineseDirector):
    MODE = "I2VA"
    NODE_ID = "H3SD_H3I2VABalancedChineseDirector"
    DISPLAY = "I2VA中文导演台"


class H3SDH3FL2VABalancedChineseDirector(_H3SDBalancedChineseDirector):
    MODE = "FL2VA"
    NODE_ID = "H3SD_H3FL2VABalancedChineseDirector"
    DISPLAY = "FL2VA中文导演台"


class H3SDH3L2VABalancedChineseDirector(_H3SDBalancedChineseDirector):
    MODE = "L2VA"
    NODE_ID = "H3SD_H3L2VABalancedChineseDirector"
    DISPLAY = "L2VA中文导演台"


class H3SDH3FiveImageReferenceManager(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3FiveImageReferenceManager",
            display_name=_display("H3FiveImageReferenceManager", "H3九图参考管理"),
            category=CATEGORY,
            description="允许0到9张启用图片，自动压紧编号并生成中文@素材清单。",
            inputs=[
                H3_REFERENCE_ITEM.Input(f"picture_{index}", display_name=f"参考图{index}", optional=True)
                for index in range(1, 10)
            ],
            outputs=[
                H3_FIVE_IMAGE_PACK.Output(display_name="图像参考包"),
                io.String.Output(display_name="图像引用清单"),
            ],
        )

    @classmethod
    def execute(cls, **kwargs):
        items = [kwargs.get(f"picture_{index}") for index in range(1, 10)]
        compact_images: list[Any] = []
        raw_items: list[dict[str, Any]] = []
        for source_slot, item in enumerate(items, start=1):
            if not isinstance(item, dict) or not item.get("enabled") or item.get("image") is None:
                continue
            compact_images.append(item["image"])
            # 用途由上传节点给出（工作台按三选项标注）。老工作流里没有这个字段，
            # 那时才回落到「按位置派用途」，保证旧连线照旧可用。
            if "role" in item:
                role = str(item.get("role") or "")
            else:
                role = REFERENCE_ROLES[source_slot - 1]
            raw_items.append(
                {
                    "alias": str(item.get("alias") or ""),
                    "filename": str(item.get("filename") or ""),
                    "role": role,
                    "slot": source_slot,
                }
            )
        # 别名、编号、用途、计数全部走共享构建函数：预览与运行期同一份构造。
        preview = build_reference_pack(images=raw_items)
        aliases = dict(preview["alias_to_token"])
        roles = dict(preview["picture_roles"])
        token_to_alias = dict(preview["token_to_alias"])
        pack = {
            "schema": "h3sd-h3/five-image-pack-v1.0",
            # Ref2VA accepts references from images, videos and standalone
            # audio.  An empty image wall is valid when another reference
            # manager supplies the actual material; the full manager performs
            # the final "at least one reference" validation.
            "ref_images": build_reference_dict(compact_images) if compact_images else {},
            "alias_to_token": aliases,
            "token_to_role": roles,
            "token_to_alias": token_to_alias,
            "items": raw_items,
            "count": len(compact_images),
        }
        lines = [
            f"{token_to_alias.get(token, token)} → {token}｜{roles.get(token, '')}"
            for token in roles
        ]
        return io.NodeOutput(pack, "\n".join(lines) if lines else "本次未启用参考图")


class H3SDH3ReferenceVideoUpload(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        input_dir = folder_paths.get_input_directory()
        files = [name for name in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, name))]
        files = folder_paths.filter_files_content_types(files, ["video"])
        return io.Schema(
            node_id="H3SD_H3ReferenceVideoUpload",
            display_name=_display("H3ReferenceVideoUpload", "H3参考视频上传"),
            category=CATEGORY,
            description="可选参考动作、运镜或时间节奏；可决定是否同时引用视频原声。",
            inputs=[
                io.Combo.Input(
                    "video",
                    display_name="上传参考视频",
                    options=[_NO_VIDEO_SELECTED, *sorted(files)],
                    default=_NO_VIDEO_SELECTED,
                    upload=io.UploadType.video,
                ),
                io.Boolean.Input("enabled", display_name="本次参与H3", default=False, label_on="启用", label_off="禁止"),
                io.Boolean.Input("include_audio", display_name="同时参考原声", default=False, label_on="启用", label_off="禁止"),
                io.Combo.Input("role", display_name="参考用途", options=list(_VIDEO_ROLES), default=_VIDEO_ROLES[0]),
                io.String.Input(
                    "alias",
                    display_name="@素材名（可空）",
                    default="",
                    advanced=True,
                    tooltip="自动化工作台会传入界面中显示的@名称；留空时按文件名生成。",
                ),
            ],
            outputs=[H3_VIDEO_REFERENCE_ITEM.Output(display_name="参考视频与启用状态")],
        )

    @classmethod
    def execute(cls, video, enabled, include_audio, role, alias=""):
        filename = str(video)
        frames = None
        audio = None
        duration_seconds = 0.0
        normalization = {}
        if filename != _NO_VIDEO_SELECTED:
            video_object = LoadVideo.execute(file=filename)[0]
            components = GetVideoComponents.execute(video_object)
            frames = components[0]
            fps = float(components[2])
            duration_seconds = float(frames.shape[0]) / fps if fps > 0 else 0.0
            if bool(enabled) and not _MIN_REFERENCE_SECONDS <= duration_seconds <= _MAX_REFERENCE_SECONDS:
                raise ValueError(
                    f"参考视频时长为{duration_seconds:.2f}秒；H3要求每段为2到15秒"
                )
            frames, normalized_audio, normalization = normalize_reference_video_24fps(
                frames,
                components[1] if bool(include_audio) else None,
                fps,
            )
            duration_seconds = float(normalization["normalized_duration_seconds"])
            audio = normalized_audio if bool(include_audio) else None
        item = {
            "schema": "h3sd-h3/reference-video-item-v1.0",
            "frames": frames,
            "audio": audio,
            "enabled": bool(enabled) and frames is not None,
            "filename": filename,
            "role": str(role),
            "alias": str(alias or "").strip(),
            "duration_seconds": duration_seconds,
            "fps_normalization": normalization,
        }
        return io.NodeOutput(item)

    @classmethod
    def fingerprint_inputs(cls, video, enabled, include_audio, role, alias=""):
        extra = f":{int(bool(enabled))}:{int(bool(include_audio))}:{role}:{str(alias or '').strip()}"
        if str(video) == _NO_VIDEO_SELECTED:
            return f"empty{extra}"
        path = folder_paths.get_annotated_filepath(video)
        return f"{os.path.getmtime(path)}:{os.path.getsize(path)}{extra}"

    @classmethod
    def validate_inputs(cls, video, enabled, include_audio, role, alias=""):
        del enabled, include_audio, role, alias
        if str(video) == _NO_VIDEO_SELECTED:
            return True
        if not folder_paths.exists_annotated_filepath(video):
            return f"无效的参考视频文件：{video}"
        return True


class H3SDH3VideoReferenceManager(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3VideoReferenceManager",
            display_name=_display("H3VideoReferenceManager", "H3三路参考视频管理"),
            category=CATEGORY,
            inputs=[
                H3_VIDEO_REFERENCE_ITEM.Input(f"video_{index}", display_name=f"参考视频{index}", optional=True)
                for index in range(1, 4)
            ],
            outputs=[
                H3_VIDEO_REFERENCE_PACK.Output(display_name="视频参考包"),
                io.String.Output(display_name="视频引用清单"),
            ],
        )

    @classmethod
    def execute(cls, video_1=None, video_2=None, video_3=None):
        ref_videos: dict[str, Any] = {}
        ref_video_audios: dict[str, Any] = {}
        entries: list[dict[str, Any]] = []
        raw_items: list[dict[str, Any]] = []
        used_aliases: set[str] = set()
        total_duration = 0.0
        for source_slot, item in enumerate((video_1, video_2, video_3), start=1):
            if not isinstance(item, dict) or not item.get("enabled") or item.get("frames") is None:
                continue
            index = len(entries) + 1
            key = f"ref_video_{index}"
            ref_videos[key] = item["frames"]
            if item.get("audio") is not None:
                ref_video_audios[f"ref_video_audio_{index}"] = item["audio"]
            requested_alias = str(item.get("alias") or "").strip().lstrip("@")
            alias = _dedupe_alias(
                _filename_alias(requested_alias or item.get("filename", ""), f"@参考视频{index}"),
                used_aliases,
            )
            duration_seconds = float(item.get("duration_seconds") or 0.0)
            if duration_seconds and not _MIN_REFERENCE_SECONDS <= duration_seconds <= _MAX_REFERENCE_SECONDS:
                raise ValueError(f"{alias}时长为{duration_seconds:.2f}秒；H3要求每段为2到15秒")
            total_duration += duration_seconds
            raw_items.append(
                {
                    "alias": str(item.get("alias") or ""),
                    "filename": str(item.get("filename") or ""),
                    "role": str(item.get("role") or "动作与节奏"),
                    "include_audio": item.get("audio") is not None,
                    "slot": source_slot,
                }
            )
            entries.append(
                {
                    "index": index,
                    "alias": alias,
                    "role": str(item.get("role") or "动作与节奏"),
                    "retention_mode": (
                        str(item.get("retention_mode"))
                        if str(item.get("retention_mode")) in _VIDEO_RETENTION_MODES
                        else "weak_reference"
                    ),
                    "has_audio": item.get("audio") is not None,
                    "duration_seconds": duration_seconds,
                }
            )
        if total_duration > _MAX_REFERENCE_TOTAL_SECONDS + 1e-6:
            raise ValueError(f"参考视频总时长不能超过15秒，当前为{total_duration:.2f}秒")
        pack = {
            "schema": "h3sd-h3/video-reference-pack-v1.0",
            "ref_videos": ref_videos,
            "ref_video_audios": ref_video_audios,
            "entries": entries,
            "items": raw_items,
            "total_duration_seconds": total_duration,
        }
        lines = [
            f"{entry['alias']} → <Video {entry['index']}>｜{entry['role']}"
            + ("｜同时参考原声" if entry["has_audio"] else "")
            for entry in entries
        ]
        return io.NodeOutput(pack, "\n".join(lines) if lines else "本次未启用参考视频")


class H3SDH3FullReferenceManager(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3FullReferenceManager",
            display_name=_display("H3FullReferenceManager", "H3全参考素材管理"),
            category=CATEGORY,
            description="统一图片、视频、视频原声和独立声音的真实H3编号。",
            inputs=[
                H3_FIVE_IMAGE_PACK.Input("image_pack", display_name="图像参考包"),
                H3_VIDEO_REFERENCE_PACK.Input("video_pack", display_name="视频参考包"),
                H3_AUDIO_REFERENCE_PACK.Input("audio_pack", display_name="独立声音参考包"),
            ],
            outputs=[
                H3_FULL_REFERENCE_PACK.Output(display_name="全参考素材包"),
                io.String.Output(display_name="全部可用@引用"),
            ],
        )

    @classmethod
    def execute(cls, image_pack, video_pack, audio_pack):
        if image_pack.get("schema") != "h3sd-h3/five-image-pack-v1.0":
            raise ValueError("图像参考包版本不正确")
        if video_pack.get("schema") != "h3sd-h3/video-reference-pack-v1.0":
            raise ValueError("视频参考包版本不正确")
        if audio_pack.get("schema") != "h3sd-h3/reference-audio-pack-v1.0":
            raise ValueError("独立声音参考包版本不正确")

        # 编号、别名、用途、保留标记、计数：全部交给共享构建函数。
        # 界面预览调用的是同一个函数，所以「预览 = 实际」是构造保证的。
        pack = dict(
            build_reference_pack(
                images=list(image_pack.get("items") or []),
                videos=list(video_pack.get("items") or []),
                audios=list(audio_pack.get("items") or []),
            )
        )
        pack["ref_images"] = image_pack.get("ref_images", {})
        pack["ref_videos"] = video_pack.get("ref_videos", {})
        pack["ref_video_audios"] = video_pack.get("ref_video_audios", {})
        pack["ref_audios"] = audio_pack.get("ref_audios", {})

        # 声音绑定到某张人物图：绑定不上就是配置错了，必须当场说清楚。
        alias_to_token = pack.get("alias_to_token") or {}
        for item in audio_pack.get("items") or []:
            bound_alias = str(item.get("bound_alias") or "").strip()
            if not bound_alias:
                continue
            bound_token = alias_to_token.get(bound_alias)
            if not bound_token or not str(bound_token).startswith("<Picture "):
                raise ValueError(f"{bound_alias}绑定的人物图片未启用或不存在")

        standalone_audio_count = len(audio_pack.get("ref_audios", {}))
        counts = pack.get("counts") or {}
        if not any(counts.values()):
            raise ValueError("Ref2VA至少需要启用一项图片、视频或声音参考素材")
        if counts.get("pictures", 0) + counts.get("videos", 0) + standalone_audio_count > _MAX_REFERENCE_FILES:
            raise ValueError("H3多参模式的图片、视频和独立声音合计不能超过12个文件")
        pack["validation_notes"] = (
            ["audio_only_reference_requires_cloud_acceptance"]
            if standalone_audio_count and not (counts.get("pictures") or counts.get("videos"))
            else []
        )
        alias_to_token = pack.get("alias_to_token") or {}
        lines = [f"{alias} → {token}" for alias, token in alias_to_token.items()]
        return io.NodeOutput(pack, "\n".join(lines))


class H3SDH3SourceAudioTrack(io.ComfyNode):
    """提供「使用原声」模式要用的原声音轨。"""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3SourceAudioTrack",
            display_name=_display("H3SourceAudioTrack", "H3原声音轨"),
            category=CATEGORY,
            description=(
                "按「参考视频原声 → 独立参考音频」的优先级取一条原声："
                "先找勾了「同时参考原声」的参考视频，没有再用独立参考音频。"
                "取不到时默认放行（空音轨 + 报告写明原因），由调用方决定是否回退。"
            ),
            inputs=[
                H3_FULL_REFERENCE_PACK.Input("reference_pack", display_name="全参考素材包", optional=True),
                H3_VIDEO_REFERENCE_PACK.Input("video_pack", display_name="视频参考包", optional=True),
                H3_AUDIO_REFERENCE_PACK.Input("audio_pack", display_name="独立声音参考包", optional=True),
                io.Boolean.Input(
                    "strict",
                    display_name="取不到原声时报错",
                    default=False,
                    label_on="报错",
                    label_off="放行",
                    tooltip=(
                        "默认放行：取不到原声时交出空音轨并在报告里写明原因，"
                        "由调用方决定是否回退生成声音；勾选后直接报错中断。"
                    ),
                ),
                io.String.Input(
                    "selection",
                    display_name="原声轨选择（空＝自动）",
                    default="",
                    advanced=True,
                    tooltip=(
                        "空＝自动（参考视频原声优先）；video:N＝第 N 个启用参考视频的原声；"
                        "audio:N＝第 N 路启用参考声音。"
                    ),
                ),
            ],
            outputs=[
                io.Audio.Output(display_name="原声音轨"),
                io.String.Output(display_name="原声报告"),
            ],
        )

    @classmethod
    def execute(cls, reference_pack=None, video_pack=None, audio_pack=None, strict=False, selection=""):
        audio, info = _select_source_audio(
            reference_pack, video_pack, audio_pack, selection=selection
        )
        candidates = dict(info.get("candidates") or {})
        if audio is None:
            reason = str(info.get("reason") or "没有可用原声")
            if bool(strict):
                raise ValueError(
                    f"{reason}：请在参考视频上勾选「同时参考原声」，或添加独立参考音频"
                )
            report = json.dumps(
                {
                    "brand": BRAND,
                    "schema": "h3sd-h3/source-audio-track-v1.0",
                    "status": "没有可用原声",
                    "audio_mode": AUDIO_MODE_SOURCE,
                    "fallback_reason": SOURCE_AUDIO_FALLBACK_REASON,
                    "detail": reason,
                    "candidates": candidates,
                },
                ensure_ascii=False,
                indent=2,
            )
            return io.NodeOutput(None, report)
        waveform = audio.get("waveform") if isinstance(audio, Mapping) else None
        sample_rate = int(audio.get("sample_rate") or 0) if isinstance(audio, Mapping) else 0
        samples = int(waveform.shape[-1]) if hasattr(waveform, "shape") else 0
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/source-audio-track-v1.0",
                "status": "已取到原声",
                "audio_mode": AUDIO_MODE_SOURCE,
                "source": str(info.get("source_label") or ""),
                "kind": str(info.get("kind") or ""),
                "token": str(info.get("token") or ""),
                "alias": str(info.get("alias") or ""),
                "filename": str(info.get("filename") or ""),
                "pack_key": str(info.get("pack_key") or ""),
                "sample_rate": sample_rate,
                "duration_seconds": round(samples / sample_rate, 3) if sample_rate else 0.0,
                "candidates": candidates,
                "fallback_reason": "",
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(audio, report)


class H3SDH3Ref2VAChinesePrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3Ref2VAChinesePrompt",
            display_name=_display("H3Ref2VAChinesePrompt", "Ref2VA中文六段导演编排"),
            category=CATEGORY,
            description="普通用户只写中文；节点根据真实连接素材自动生成Ref2VA六段结构。",
            inputs=[
                H3_FULL_REFERENCE_PACK.Input("reference_pack", display_name="全参考素材包"),
                *_prompt_inputs(),
            ],
            outputs=[io.String.Output(display_name="H3中文六段导演稿"), io.String.Output(display_name="编排报告")],
        )

    @classmethod
    def execute(cls, reference_pack, **kwargs):
        result = build_ref_chinese_prompt(reference_pack=reference_pack, **kwargs)
        return io.NodeOutput(result.prompt, f"{BRAND}\n{result.render()}")


class H3SDH3Ref2VABalancedChineseDirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3Ref2VABalancedChineseDirector",
            display_name=_display("H3Ref2VABalancedChineseDirector", "Ref2VA中文导演台"),
            category=CATEGORY,
            description=(
                "根据已启用的图片、视频和声音自动建立引用关系。"
                "用户只需填写中文镜头内容；内部自动整理为Ref2VA六段结构。"
            ),
            inputs=[
                H3_FULL_REFERENCE_PACK.Input("reference_pack", display_name="全参考素材包"),
                *_balanced_prompt_inputs("Ref2VA"),
            ],
            outputs=[io.String.Output(display_name="H3六段导演稿"), io.String.Output(display_name="编排报告")],
        )

    @classmethod
    def execute(cls, reference_pack, **kwargs):
        result = build_balanced_chinese_prompt(mode="Ref2VA", reference_pack=reference_pack, **kwargs)
        return io.NodeOutput(result.prompt, f"{BRAND}\n{result.render()}")


def _base_director_report(mode: str, width: int, height: int, length: int, prompt: str) -> str:
    missing = validate_required_sections(prompt, mode)
    return json.dumps(
        {
            "brand": BRAND,
            "schema": "h3sd-h3/base-mode-director-v1.0",
            "mode": mode,
            "canvas": f"{int(width)}x{int(height)}",
            "frames": int(length),
            "structure_check": "自由提示词" if missing else "通过",
            "missing_sections_in_free_mode": list(missing),
        },
        ensure_ascii=False,
        indent=2,
    )


class H3SDH3T2VADirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3T2VADirector",
            display_name=_display("H3T2VADirector", "T2VA文生音画导演器"),
            category=CATEGORY,
            inputs=[
                io.Clip.Input("language_core", display_name="H3SD语言核心"),
                io.Vae.Input("vision_core", display_name="H3SD画面核心"),
                io.String.Input("prompt", display_name="中文导演稿", force_input=True),
                io.Int.Input("width", force_input=True),
                io.Int.Input("height", force_input=True),
                io.Int.Input("length", force_input=True),
            ],
            outputs=[io.Conditioning.Output(display_name="导演条件"), io.Latent.Output(display_name="音画底片"), io.String.Output(display_name="预检报告")],
        )

    @classmethod
    def execute(cls, language_core, vision_core, prompt, width, height, length):
        result = MiniMaxH3ImageToVideo.execute(
            clip=language_core,
            vae=vision_core,
            prompt=str(prompt),
            width=int(width),
            height=int(height),
            length=int(length),
        )
        return io.NodeOutput(result[0], result[1], _base_director_report("T2VA", width, height, length, prompt))


def _keyframe_director_schema(node_id: str, display_name: str, frame_inputs: list[io.Input]) -> io.Schema:
    return io.Schema(
        node_id=node_id,
        display_name=_display_for_node(node_id, display_name),
        category=CATEGORY,
        inputs=[
            io.Clip.Input("language_core", display_name="H3SD语言核心"),
            io.Vae.Input("vision_core", display_name="H3SD画面核心"),
            io.String.Input("prompt", display_name="中文导演稿", force_input=True),
            io.Int.Input("width", force_input=True),
            io.Int.Input("height", force_input=True),
            io.Int.Input("length", force_input=True),
            *frame_inputs,
        ],
        outputs=[io.Conditioning.Output(display_name="导演条件"), io.Latent.Output(display_name="音画底片"), io.String.Output(display_name="预检报告")],
    )


class H3SDH3I2VADirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return _keyframe_director_schema(
            "H3SD_H3I2VADirector",
            "I2VA首帧音画导演器",
            [io.Image.Input("first_frame", display_name="真实首帧")],
        )

    @classmethod
    def execute(cls, language_core, vision_core, prompt, width, height, length, first_frame):
        result = MiniMaxH3ImageToVideo.execute(
            clip=language_core, vae=vision_core, prompt=str(prompt), width=int(width), height=int(height),
            length=int(length), first_frame=first_frame,
        )
        return io.NodeOutput(result[0], result[1], _base_director_report("I2VA", width, height, length, prompt))


class H3SDH3FL2VADirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return _keyframe_director_schema(
            "H3SD_H3FL2VADirector",
            "FL2VA首尾帧音画导演器",
            [
                io.Image.Input("first_frame", display_name="真实首帧"),
                io.Image.Input("last_frame", display_name="真实尾帧"),
            ],
        )

    @classmethod
    def execute(cls, language_core, vision_core, prompt, width, height, length, first_frame, last_frame):
        result = MiniMaxH3ImageToVideo.execute(
            clip=language_core, vae=vision_core, prompt=str(prompt), width=int(width), height=int(height),
            length=int(length), first_frame=first_frame, last_frame=last_frame,
        )
        return io.NodeOutput(result[0], result[1], _base_director_report("FL2VA", width, height, length, prompt))


class H3SDH3L2VADirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return _keyframe_director_schema(
            "H3SD_H3L2VADirector",
            "L2VA尾帧音画导演器",
            [io.Image.Input("last_frame", display_name="真实尾帧")],
        )

    @classmethod
    def execute(cls, language_core, vision_core, prompt, width, height, length, last_frame):
        result = MiniMaxH3ImageToVideo.execute(
            clip=language_core, vae=vision_core, prompt=str(prompt), width=int(width), height=int(height),
            length=int(length), last_frame=last_frame,
        )
        return io.NodeOutput(result[0], result[1], _base_director_report("L2VA", width, height, length, prompt))


class H3SDH3FullReferenceDirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3FullReferenceDirector",
            display_name=_display("H3FullReferenceDirector", "Ref2VA全参考音画导演器"),
            category=CATEGORY,
            inputs=[
                io.Clip.Input("language_core", display_name="H3SD语言核心"),
                io.Vae.Input("vision_core", display_name="H3SD画面核心"),
                io.Vae.Input("audio_core", display_name="H3SD声音核心"),
                H3_FULL_REFERENCE_PACK.Input("reference_pack", display_name="全参考素材包"),
                io.String.Input("prompt", display_name="中文六段导演稿", force_input=True),
                io.Int.Input("width", force_input=True),
                io.Int.Input("height", force_input=True),
                io.Int.Input("length", force_input=True),
                io.String.Input("reference_size", force_input=True),
            ],
            outputs=[io.Conditioning.Output(display_name="导演条件"), io.Latent.Output(display_name="音画底片"), io.String.Output(display_name="预检报告")],
        )

    @classmethod
    def execute(cls, language_core, vision_core, audio_core, reference_pack, prompt, width, height, length, reference_size):
        if reference_pack.get("schema") != "h3sd-h3/full-reference-pack-v1.0":
            raise ValueError("全参考素材包版本不正确")
        result = MiniMaxH3ReferenceToVideo.execute(
            clip=language_core,
            vae=vision_core,
            audio_vae=audio_core,
            prompt=str(prompt),
            width=int(width),
            height=int(height),
            length=int(length),
            ref_image_size=str(reference_size),
            ref_images=reference_pack.get("ref_images"),
            ref_videos=reference_pack.get("ref_videos"),
            ref_video_audios=reference_pack.get("ref_video_audios"),
            ref_audios=reference_pack.get("ref_audios"),
        )
        missing = validate_required_sections(prompt, "Ref2VA")
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/full-reference-director-v1.0",
                "canvas": f"{int(width)}x{int(height)}",
                "frames": int(length),
                "references": reference_pack.get("counts", {}),
                "structure_check": "自由提示词" if missing else "通过",
                "missing_sections_in_free_mode": list(missing),
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(result[0], result[1], report)


class H3SDH3RandomSource(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3RandomSource",
            display_name=_display("H3RandomSource", "镜头种子"),
            category=CATEGORY,
            inputs=[
                io.Int.Input(
                    "seed",
                    display_name="镜头种子",
                    default=42,
                    min=0,
                    max=0xFFFFFFFFFFFFFFFF,
                    control_after_generate=True,
                )
            ],
            outputs=[io.Noise.Output(display_name="镜头随机源")],
        )

    @classmethod
    def execute(cls, seed):
        return RandomNoise.execute(noise_seed=int(seed))


class H3SDH3FiveModeRenderStrategy(io.ComfyNode):
    """Create the sampling schedule selected by the shared five-mode profile."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3FiveModeRenderStrategy",
            display_name=_display("H3FiveModeRenderStrategy", "H3五模式成片策略"),
            category=CATEGORY,
            description="执行五模式档位所选择的4/8/10/12/15/20步与成片策略。",
            inputs=[
                io.Model.Input("model", display_name="H3SD成片引擎"),
                io.Int.Input("steps", display_name="质量步数", force_input=True),
                io.String.Input("generation_plan", display_name="生成计划", force_input=True),
            ],
            outputs=[
                io.Sigmas.Output(display_name="H3SD成片计划"),
                io.String.Output(display_name="成片策略报告"),
            ],
        )

    @classmethod
    def execute(cls, model, steps, generation_plan):
        step_count = int(steps)
        scheduler = str(generation_plan)
        allowed = set(NATIVE_H3_SCHEDULERS.values())
        if scheduler not in allowed:
            raise ValueError("H3五模式生成计划无效，请重新连接生产档位")
        if step_count == 4:
            # 4 步只属于 Turbo 路线（euler + simple 调度器）。
            if scheduler != "simple":
                raise ValueError("4步只用于Turbo生成路线；标准路线请使用8、10、12、15或20步")
        elif step_count not in {8, 10, 12, 15, 20}:
            raise ValueError("H3五模式只接受4、8、10、12、15、20步")
        result = BasicScheduler.execute(model=model, scheduler=scheduler, steps=step_count, denoise=1.0)
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/five-mode-render-strategy-v1.0",
                "steps": step_count,
                "generation_plan": scheduler,
                "denoise": 1.0,
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(result[0], report)


class H3SDH3RuntimeCore(io.ComfyNode):
    """Build the staged loading recipe for one shot (no model is loaded here)."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3RuntimeCore",
            display_name=_display("H3RuntimeCore", "H3成片内核"),
            category=CATEGORY,
            description=(
                "只输出本镜的加载方案：模式、步数、采样器、Turbo 权重与声音来源。"
                "真正的加载由成片生成器按「编码 → 采样 → 解码」分阶段执行，"
                "每段用完立刻卸载，语言核心与主模型不会同时挂在显存里。"
            ),
            inputs=[
                io.String.Input(
                    "barrier",
                    display_name="上一镜卸载屏障（可选）",
                    optional=True,
                    force_input=True,
                    tooltip=(
                        "接上一镜「卸载模型并清显存」的输出："
                        "ComfyUI 会先跑完上一镜并清空显存，再加载本镜的权重，"
                        "避免两种模式的权重同时挂在显存里。"
                    ),
                ),
                io.String.Input("gpu_profile", display_name="运行档位", force_input=True),
                io.Combo.Input(
                    "mode",
                    display_name="生成模式",
                    options=list(_PUBLIC_MODE_TO_CODE),
                    default="多参音视频",
                ),
                io.Combo.Input(
                    "acceleration",
                    display_name="H3SD加速",
                    options=["自动（推荐）", "启用", "禁止"],
                    default="自动（推荐）",
                ),
                io.Combo.Input(
                    "inference_profile",
                    display_name="生成路线",
                    options=list(_INFERENCE_PROFILES),
                    default=_INFERENCE_PROFILE_STANDARD,
                    advanced=True,
                ),
                io.String.Input(
                    "main_model",
                    display_name="主模型文件（留空＝自动）",
                    default="",
                    advanced=True,
                ),
                io.String.Input(
                    "language_core",
                    display_name="语言核心文件（留空＝自动）",
                    default="",
                    advanced=True,
                ),
                io.String.Input(
                    "vision_core",
                    display_name="画面核心文件（留空＝自动）",
                    default="",
                    advanced=True,
                ),
                io.String.Input(
                    "audio_core",
                    display_name="声音核心文件（留空＝自动）",
                    default="",
                    advanced=True,
                ),
                io.Int.Input(
                    "steps",
                    display_name="请求步数（Turbo 权重会按上限裁剪）",
                    default=0,
                    min=0,
                    max=999,
                ),
                io.String.Input(
                    "lora_file",
                    display_name="Turbo 加速权重（留空＝不挂）",
                    default="",
                    advanced=True,
                ),
                io.Combo.Input(
                    "audio_mode",
                    display_name="声音模式",
                    options=list(AUDIO_MODE_CHOICES),
                    default=AUDIO_MODE_GENERATE,
                    tooltip=(
                        "generate＝生成声音（模型解码音轨）；"
                        "source＝使用原声（跳过模型音频解码，音轨取参考视频原声或独立参考音频）；"
                        "lipsync＝对口型（把原声编码成音频潜空间钉进采样，画面跟着原声做口型，音轨仍是原声）；"
                        "mute＝静音（不加载声音核心、导出无音轨 mp4）。"
                    ),
                ),
                io.Boolean.Input(
                    "mute",
                    display_name="静音（旧工作流兼容）",
                    default=False,
                    optional=True,
                    label_on="静音",
                    label_off="有声",
                    tooltip=(
                        "旧工作流里的静音布尔：勾选且声音模式还是默认的 generate 时按静音处理；"
                        "声音模式选了 source 或 mute 时以声音模式为准。"
                    ),
                ),
                H3_FULL_REFERENCE_PACK.Input(
                    "reference_pack",
                    display_name="全参考素材包（取原声用）",
                    optional=True,
                    tooltip=(
                        "使用原声时接这里：运行期据此判断有没有可用原声，"
                        "取不到就回退生成声音并在报告里写明。"
                    ),
                ),
                io.Audio.Input(
                    "source_audio",
                    display_name="原声音轨（取原声用）",
                    optional=True,
                    tooltip=(
                        "已经取好的原声音轨（例如 H3SD_H3SourceAudioTrack 的输出）；"
                        "接了它就按它走，不再自己去参考包里找。"
                    ),
                ),
                io.String.Input(
                    "source_audio_select",
                    display_name="原声轨选择（空＝自动）",
                    default="",
                    advanced=True,
                    tooltip=(
                        "空＝自动（参考视频原声优先）；video:N＝第 N 个启用参考视频的原声；"
                        "audio:N＝第 N 路启用参考声音。工作台按「背景声与配乐 → 原声轨来自」自动写入。"
                    ),
                ),
            ],
            outputs=[H3_RUNTIME_PACK.Output(display_name="H3SD成片内核"), io.String.Output(display_name="内核报告")],
        )

    @classmethod
    def execute(
        cls,
        gpu_profile,
        mode,
        acceleration,
        inference_profile=_INFERENCE_PROFILE_STANDARD,
        main_model="",
        language_core="",
        vision_core="",
        audio_core="",
        steps=0,
        lora_file="",
        audio_mode=AUDIO_MODE_GENERATE,
        mute=False,
        reference_pack=None,
        source_audio=None,
        source_audio_select="",
        barrier=None,
    ):
        runtime_started = time.perf_counter()
        selected_mode = _normalize_runtime_mode(mode)
        selected_profile = str(inference_profile or _INFERENCE_PROFILE_STANDARD)
        if selected_profile not in _INFERENCE_PROFILES:
            raise ValueError(f"不支持的H3生成路线：{selected_profile}")
        profile_spec = _profile_spec(selected_profile)
        # 手动选的 Turbo 权重：文件名里能读出步数上限与模式家族。
        manual_lora = str(lora_file or "").strip()
        lora_cap = _turbo_step_cap(manual_lora)
        lora_family = _turbo_family(manual_lora)
        requested_steps = int(steps or 0)
        if manual_lora:
            allowed_modes = _TURBO_FAMILY_MODES.get(lora_family, ())
            if allowed_modes and selected_mode not in allowed_modes:
                raise ValueError(
                    f"Turbo 权重「{manual_lora}」不支持{_PUBLIC_MODE_TO_CODE.get(selected_mode, selected_mode)}模式；"
                    f"它只支持{'、'.join(_PUBLIC_MODE_TO_CODE.get(item, item) for item in allowed_modes)}"
                )
            # 步数口径统一为 min(参数步数, 权重上限)：参数更小就按参数跑。
            if lora_cap > 0 and requested_steps > 0:
                effective_steps = min(requested_steps, lora_cap)
            elif lora_cap > 0:
                effective_steps = lora_cap
            else:
                effective_steps = requested_steps or None
            sampler_name = "euler"
            scheduler_name = "simple"
        else:
            if selected_mode not in profile_spec["modes"]:
                raise ValueError(
                    f"H3生成路线「{profile_spec['label']}」不支持{_PUBLIC_MODE_TO_CODE.get(selected_mode, selected_mode)}模式；"
                    f"该路线只支持{'、'.join(_PUBLIC_MODE_TO_CODE.get(item, item) for item in profile_spec['modes'])}"
                )
            effective_steps = profile_spec["steps"]
            sampler_name = profile_spec["sampler"]
            scheduler_name = profile_spec["scheduler"]
        picked_main = str(main_model or "").strip()
        active_lora = manual_lora or str(profile_spec["lora"] or "")
        # Turbo 权重在这里就解析成真实文件名：缺文件会立刻报错，
        # 不必等到编码阶段把语言核心都加载完才失败。
        resolved_lora = _resolve_named_lora(active_lora) if active_lora else ""
        turbo_report: dict[str, Any] = {
            "profile": selected_profile,
            "label": profile_spec["label"] if not manual_lora else f"手动 Turbo 权重（{manual_lora}）",
            "enabled": bool(active_lora),
            "lora_name": resolved_lora,
            "canonical_lora_name": active_lora,
            "lora_strength": 1.0,
            "lora_family": lora_family or _turbo_family(active_lora),
            # LoRA 挂载点：主模型加载之后、SageAttention 之前。
            "lora_attached_to": _runtime_family(selected_mode),
            "steps": effective_steps,
            "sampler": sampler_name,
            "scheduler": scheduler_name,
            "step_cap": lora_cap,
            "shift_video": 12.0,
            "shift_audio": 3.0,
        }
        # 声音四态：generate（生成声音）/ source（使用原声）/ lipsync（对口型）/ mute（静音）。
        requested_audio_mode = _normalize_audio_mode(audio_mode, mute)
        effective_audio_mode = requested_audio_mode
        audio_fallback_reason = ""
        source_info: dict[str, Any] = {}
        source_track = source_audio
        if requested_audio_mode in SOURCE_LIKE_MODES:
            if source_track is None and reference_pack:
                source_track, source_info = _select_source_audio(
                    reference_pack, selection=source_audio_select
                )
            elif source_track is not None:
                source_info = {
                    "kind": "connected",
                    "source_label": "外部接入的原声音轨",
                    "requested": str(source_audio_select or ""),
                }
            if source_track is None:
                # 取不到原声：回退生成声音，并把原因写进运行报告。
                effective_audio_mode = AUDIO_MODE_GENERATE
                detail = (
                    "（运行期没有连接参考素材包，取不到原声）"
                    if not reference_pack
                    else "（参考视频没有勾选「同时参考原声」，也没有独立参考音频）"
                )
                audio_fallback_reason = SOURCE_AUDIO_FALLBACK_REASON + detail
        muted = effective_audio_mode == AUDIO_MODE_MUTE
        # 静音与使用原声都不解码模型音轨：静音直接丢弃，
        # 使用原声的音轨由参考素材提供，因此这一阶段不加载声音核心。
        # 对口型相反：声音核心必须留着——它既要把原声编码成音频潜空间
        # （编码段），也要在解码段把成片音轨还原出来。
        audio_core_name = (
            None
            if muted or effective_audio_mode == AUDIO_MODE_SOURCE
            else str(audio_core or "")
        )
        pack = {
            "schema": "h3sd-h3/runtime-pack-v1.0",
            "mode": selected_mode,
            "model_family": _runtime_family(selected_mode),
            # 分阶段加载：这个包不再持有任何模型对象，只带「加载配方」。
            # 生成器按 编码 → 采样 → 解码 三段各自加载、各自卸载，
            # 避免语言核心与主模型同时挂在显存里。
            "staged_loading": True,
            "spec": {
                "gpu_profile": str(gpu_profile),
                "main_model": picked_main,
                "language_core": str(language_core or ""),
                "vision_core": str(vision_core or ""),
                "audio_core": audio_core_name,
                "resolved_lora": resolved_lora,
                "acceleration": str(acceleration),
            },
            "inference_profile": selected_profile,
            "effective_steps": effective_steps,
            "sampler_name": sampler_name,
            "scheduler": scheduler_name,
            "muted": muted,
            "audio_mode": effective_audio_mode,
            "requested_audio_mode": requested_audio_mode,
            "source_audio": source_track,
            "source_audio_info": source_info,
            "diagnostics": {"inference_profile": turbo_report},
        }
        total_seconds = time.perf_counter() - runtime_started
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/runtime-report-v1.2",
                "mode": selected_mode,
                "model_family": pack["model_family"],
                "inference_profile": selected_profile,
                "status": "H3SD成片内核方案已就绪（分阶段加载）",
                # 链路阶段：前端据此显示「正在加载」这类真实阶段名。
                "stage": "加载方案",
                "loading_order": [
                    "语言核心 + 画面VAE（多参再加声音VAE）→ 编码 / 段间引导",
                    "卸载全部核心",
                    "主模型 + Turbo 权重 + 加速 → 采样",
                    "卸载主模型",
                    "画面VAE + 声音VAE → 解码",
                    "卸载 VAE",
                ],
                "acceleration": str(acceleration),
                "muted": muted,
                "audio_mode": effective_audio_mode,
                "requested_audio_mode": requested_audio_mode,
                "audio_mode_label": _AUDIO_MODE_LABELS.get(effective_audio_mode, effective_audio_mode),
                "audio_fallback_reason": audio_fallback_reason,
                "audio_vae_skipped": audio_core_name is None,
                "source_audio": {
                    "available": source_track is not None,
                    "kind": str(source_info.get("kind") or ""),
                    "source": str(source_info.get("source_label") or ""),
                    "token": str(source_info.get("token") or ""),
                    "alias": str(source_info.get("alias") or ""),
                    "filename": str(source_info.get("filename") or ""),
                },
                "model_files": {
                    "main": picked_main,
                    "language": str(language_core or ""),
                    "vision": str(vision_core or ""),
                    "audio": audio_core_name,
                },
                "cache_policy": "分阶段加载：编码 → 采样 → 解码，阶段之间卸载显存",
                "turbo_report": turbo_report,
                "spec_seconds": round(total_seconds, 3),
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(pack, report)


def _balanced_generator_common_inputs():
    return [
        H3_RUNTIME_PACK.Input("runtime", display_name="H3SD成片内核"),
        io.String.Input("prompt", display_name="H3导演稿", force_input=True),
        io.Int.Input("width", display_name="宽", force_input=True),
        io.Int.Input("height", display_name="高", force_input=True),
        io.Int.Input("length", display_name="H3帧数", force_input=True),
        io.Int.Input("steps", display_name="质量步数", force_input=True),
        io.String.Input("generation_plan", display_name="生成计划", force_input=True),
        io.String.Input("filename_prefix", display_name="输出前缀", force_input=True),
        io.Int.Input(
            "seed",
            display_name="镜头种子",
            default=42,
            min=0,
            max=0xFFFFFFFFFFFFFFFF,
            control_after_generate=True,
        ),
        io.Latent.Input(
            "context_latent",
            display_name="上一镜音画潜空间（段间引导）",
            optional=True,
            tooltip="上一镜生成器的「音画潜空间」输出，或 H3SD_H3MotionContextTail 的上下文潜空间；不接＝不用段间引导。",
        ),
        io.Int.Input(
            "context_frames",
            display_name="上下文帧数",
            default=bridge.DEFAULT_CONTEXT_FRAMES,
            min=5,
            max=56,
            step=17,
            optional=True,
            tooltip="官方支持 5 / 22 / 39 / 56 四档，取值会自动吸附到最近一档。",
        ),
        io.Combo.Input(
            "context_mode",
            display_name="引导方式",
            options=list(bridge.CONTEXT_MODES),
            default=bridge.DEFAULT_CONTEXT_MODE,
            optional=True,
            tooltip="guide＝引导（硬锁接缝）；continue＝引导+重绘（按重绘幅度重画接缝）。",
        ),
        io.Float.Input(
            "context_redraw",
            display_name="接缝重绘幅度",
            default=bridge.DEFAULT_CONTEXT_REDRAW,
            min=bridge.CONTEXT_REDRAW_MIN,
            max=bridge.CONTEXT_REDRAW_MAX,
            step=0.05,
            optional=True,
            tooltip="只在引导+重绘时生效；0＝硬锁接缝，数值越大重绘越多。",
        ),
        io.Audio.Input(
            "context_audio",
            display_name="上下文音轨",
            optional=True,
            tooltip="上一镜的音轨；接了它就会带进上下文。",
        ),
        io.String.Input(
            "second_pass",
            display_name="二采配置（镜导台自动填写）",
            default="",
            optional=True,
            tooltip="JSON：由镜导台控制台把全局/分镜二采设置合并后写入；留空或 mode=off 表示不二采。",
        ),
    ]


def _balanced_generator_schema(node_id: str, display: str, extra_inputs: list[Any]):
    return io.Schema(
        node_id=node_id,
        display_name=_display_for_node(node_id, display),
        category=CATEGORY,
        description="把条件生成、采样、音画还原与高质量保存封装为一条可检查的H3SD成片链。",
        inputs=[*_balanced_generator_common_inputs(), *extra_inputs],
        is_output_node=True,
        outputs=[
            io.Video.Output(display_name="高质量音画母版"),
            io.Image.Output(display_name="成片画面"),
            io.Audio.Output(display_name="成片声音"),
            io.String.Output(display_name="生成报告"),
            io.Latent.Output(display_name="音画潜空间"),
        ],
    )


def _ensure_runtime(runtime: Mapping[str, Any], mode: str) -> None:
    if not isinstance(runtime, dict) or runtime.get("schema") != "h3sd-h3/runtime-pack-v1.0":
        raise ValueError("请连接H3SD_H3成片内核")
    if not isinstance(runtime.get("spec"), Mapping):
        raise ValueError("成片内核版本过旧：请删掉它重新添加，再连一次")
    actual_family = runtime.get("model_family") or _runtime_family(str(runtime.get("mode")))
    required_family = _runtime_family(mode)
    if actual_family != required_family:
        raise ValueError(
            f"成片内核当前模型家族是{actual_family}，{mode}需要{required_family}模型家族"
        )


def _stage_load_conditioning(
    runtime: Mapping[str, Any],
    *,
    need_audio: bool = False,
) -> tuple[Any, Any, Any, dict[str, float]]:
    """编码阶段要的核心：语言核心 + 画面 VAE（需要时再加声音 VAE）。

    声音 VAE 只有两种编码场景用得到：多参参考音轨、段间引导的上下文音轨；
    其他模式留到解码段再加载，少一次无谓的加载/卸载。
    """

    spec = dict(runtime.get("spec") or {})
    timings: dict[str, float] = {}
    started = time.perf_counter()
    clip = H3SDLanguageCoreLoader.execute(str(spec.get("language_core") or ""))[0]
    timings["language"] = round(time.perf_counter() - started, 3)
    started = time.perf_counter()
    vision = H3SDVisionCoreLoader.execute(str(spec.get("vision_core") or ""))[0]
    timings["vision_vae"] = round(time.perf_counter() - started, 3)
    audio = None
    # 注意：None＝这一镜不需要声音核心（静音/原声）；空字符串＝留空按内置默认。
    if need_audio and spec.get("audio_core") is not None:
        started = time.perf_counter()
        audio = H3SDAudioCoreLoader.execute(str(spec.get("audio_core") or ""))[0]
        timings["audio_vae"] = round(time.perf_counter() - started, 3)
    return clip, vision, audio, timings


def _stage_load_vision(runtime: Mapping[str, Any]) -> tuple[Any, float]:
    spec = dict(runtime.get("spec") or {})
    started = time.perf_counter()
    vision = H3SDVisionCoreLoader.execute(str(spec.get("vision_core") or ""))[0]
    return vision, round(time.perf_counter() - started, 3)


def _stage_load_audio(runtime: Mapping[str, Any]) -> tuple[Any, float]:
    spec = dict(runtime.get("spec") or {})
    # None＝这一镜不解码模型音轨；空字符串＝留空按内置默认声音核心。
    if spec.get("audio_core") is None:
        return None, 0.0
    started = time.perf_counter()
    audio = H3SDAudioCoreLoader.execute(str(spec.get("audio_core") or ""))[0]
    return audio, round(time.perf_counter() - started, 3)


def _stage_load_main(
    runtime: Mapping[str, Any],
) -> tuple[Any, dict[str, Any], dict[str, float]]:
    """采样阶段才加载主模型（连带 Turbo 权重与加速）。"""

    spec = dict(runtime.get("spec") or {})
    gpu_profile = str(spec.get("gpu_profile") or "")
    picked_main = str(spec.get("main_model") or "")
    started = time.perf_counter()
    if str(runtime.get("mode") or "") == "Ref2VA":
        loaded = H3SDH3GpuOptimizedModelLoader.execute(gpu_profile, picked_main)
    else:
        loaded = H3SDH3Fl2vaGpuOptimizedModelLoader.execute(gpu_profile, picked_main)
    model = loaded[0]
    timings = {"main_engine": round(time.perf_counter() - started, 3)}
    resolved_lora = str(spec.get("resolved_lora") or "")
    patch_seconds = 0.0
    patch_started = time.perf_counter()
    if resolved_lora:
        model = comfy_nodes.LoraLoaderModelOnly().load_lora_model_only(
            model, resolved_lora, 1.0
        )[0]
    # 音视频 sigma shift 必须**无条件**设置，不能挂在「有没有 LoRA」上。
    # H3 的音频流在采样器里按 audio_scale = shift_video / shift_audio = 12/3 = 4
    # 缩放进包（ModelSamplingAV.process_latent_in），而 DiT 内部按训练期的 12/3
    # 反算音频时间步与 velocity（MiniMaxH3Model.forward 的 carry）。两边只设一边，
    # 音频 latent 的数值尺度就差了 4 倍，条件等于作废——口播工作流的模板里
    # 这个节点（247）也是固定挂在采样链上的，不在任何条件分支里。
    model = MiniMaxH3SigmaShift.execute(
        model=model, shift_video=12.0, shift_audio=3.0
    )[0]
    if resolved_lora:
        patch_seconds = round(time.perf_counter() - patch_started, 3)
    accelerated = H3SDH3SageAttentionAccelerator.execute(
        model, str(spec.get("acceleration") or "自动（推荐）")
    )
    info = {
        "engine": _json_or_raw(loaded[1]),
        "acceleration": _json_or_raw(accelerated[1]),
        "lora_name": resolved_lora,
        "lora_patch_seconds": patch_seconds,
    }
    return accelerated[0], info, timings


def _json_or_raw(value: Any) -> Any:
    try:
        return json.loads(value)
    except Exception:  # noqa: BLE001 - 报告解析失败不该阻断生成
        return {"raw": str(value)}


def _attach_lip_sync_audio(
    *,
    runtime: Mapping[str, Any],
    source_film: Any,
    audio_vae: Any,
    context_state: dict[str, Any],
) -> Any:
    """对口型：把原声编码成音频潜空间，钉进音画底片的音频一路。

    H3 是音画联合扩散：底片是一对嵌套潜空间 ``(画面, 音频)``。默认两路都会
    被采样更新，所以画面按模型自己的节奏唱，成片再把音轨换成原声就对不上。
    这里把音频一路换成**原声的编码**，并给它一个全零噪声掩膜——零＝保留原值，
    采样只更新画面那一路。画面要与音频对齐，只能跟着这条原声做口型。

    必须在声音核心还加载着的阶段调用（编码用得到 ``audio_vae``）。
    返回处理后的底片；结果写进 ``context_state["lip_sync"]`` 供报告使用。
    """

    state: dict[str, Any] = {
        "applied": False,
        "reason": "",
        "mode": str(runtime.get("audio_mode") or ""),
        "pinned_audio_frames": 0,
        "audio_sample_rate": 0,
    }
    context_state["lip_sync"] = state
    if state["mode"] != AUDIO_MODE_LIPSYNC:
        state["reason"] = "未选择对口型"
        return source_film
    if LTXVConcatAVLatent is None:
        state["reason"] = "当前ComfyUI缺少LTXVConcatAVLatent，已退回「使用原声」"
        return source_film
    if context_state.get("context_applied"):
        # 段间引导会改写底片的主导音轨，两套机制叠在一起会互相拆台。
        state["reason"] = "段间引导与对口型不能同时用，已跳过对口型"
        return source_film
    audio = runtime.get("source_audio")
    if not isinstance(audio, Mapping) or audio.get("waveform") is None:
        state["reason"] = "没有可用的原声轨"
        return source_film
    if audio_vae is None:
        state["reason"] = "声音核心未加载，无法编码原声"
        return source_film
    waveform = audio.get("waveform")
    sample_rate = int(audio.get("sample_rate") or audio.get("sampler_rate") or 0)
    if sample_rate <= 0 or not hasattr(waveform, "shape"):
        state["reason"] = "原声轨格式不可用"
        return source_film
    try:
        import comfy.audio
        import comfy.model_management
        import comfy.nested_tensor

        state["stage"] = "normalize"
        vae_sample_rate = int(getattr(audio_vae, "audio_sample_rate", 32000) or 32000)
        if vae_sample_rate != sample_rate:
            waveform = comfy.audio.resample(waveform, sample_rate, vae_sample_rate)
        # 规范成 [B, 2, T]（batch / 声道 / 采样）。
        # 两个约束叠在一起，错一个都编不出来：
        #   1. VAE.encode 是**图像接口**，入口先 `movedim(-1, 1)` 把最后一维当通道，
        #      而 first_stage_model.encode 的签名是 [B, s, L]。所以必须像官方
        #      VAEEncodeAudio 节点那样传 `[B, T, C]` 进去，让它在内部换回 [B, C, T]；
        #      直接传 [B, C, T] 会被再换一次成 [B, T, C]，得到「T 个声道、每声道 C 个
        #      采样」，第一层 Conv1d(kernel=7) 立刻报 padded input size (6)。
        #   2. encode 只接受双声道：单声道要先复制成两路，多声道取前两路。
        wave = waveform
        if getattr(wave, "ndim", 0) == 2:
            wave = wave.unsqueeze(0)
        wave = wave[:1]
        if wave.shape[1] not in (1, 2) and wave.shape[-1] in (1, 2):
            # 上游若给的是 [B, T, C]，换回 [B, C, T]。
            wave = wave.movedim(-1, 1)
        if wave.shape[1] == 1:
            wave = wave.repeat(1, 2, 1)
        elif wave.shape[1] > 2:
            wave = wave[:, :2]
        try:
            vae_device = next(audio_vae.parameters()).device
        except Exception:
            vae_device = comfy.model_management.get_torch_device()
        wave = wave.to(device=vae_device, dtype=torch.float32)
        state["input_shape"] = [int(v) for v in wave.shape]
        state["stage"] = "encode"
        # [B, 2, T] → [B, T, 2]：VAE.encode 入口会 movedim(-1, 1) 换回来，与官方
        # VAEEncodeAudio 节点一致。少了这一步就是上面第 1 条说的那种形状灾难。
        encoded = audio_vae.encode(wave.movedim(1, -1))
        state["encoded_shape"] = [int(v) for v in encoded.shape]
        state["stage"] = "align"
        samples = source_film.get("samples")
        if samples is None:
            state["reason"] = "底片没有样本"
            return source_film
        streams = samples.unbind() if getattr(samples, "is_nested", False) else (samples,)
        video = streams[0]
        target = int(streams[1].shape[-1]) if len(streams) > 1 else int(encoded.shape[-1])
        # 音频潜空间对到本镜长度：长了裁掉，短了补零（补的部分也是零掩膜＝保持静音）。
        if encoded.shape[-1] > target:
            encoded = encoded.narrow(-1, 0, target)
        elif encoded.shape[-1] < target:
            pad = torch.zeros_like(encoded.narrow(-1, 0, 1)).repeat(
                1, 1, 1, target - int(encoded.shape[-1])
            )
            encoded = torch.cat([encoded, pad], dim=-1)
        audio_latent = {
            "samples": encoded,
            # 全零掩膜＝整条音频保持原样，采样阶段不重新生成。
            "noise_mask": torch.zeros_like(encoded),
        }
        state["stage"] = "concat"
        pinned = LTXVConcatAVLatent.execute(video_latent=source_film, audio_latent=audio_latent)[0]
        state["applied"] = True
        state["pinned_audio_frames"] = int(encoded.shape[-1])
        state["audio_sample_rate"] = vae_sample_rate
        state["requested_sample_rate"] = sample_rate
        return pinned
    except Exception as error:  # noqa: BLE001 - 对口型失败不阻断整镜，退回原行为
        import traceback

        tail = traceback.format_exc().strip().splitlines()
        # 把「卡在哪一步」写进报告：normalize / encode / align / concat。
        # 只写 str(error) 时，形状类错误往往是一句 unsqueeze/repeat 的空话，
        # 看不出是声道还是长度对不上。
        state["reason"] = "对口型注入失败（{0}）：{1}".format(state.get("stage", "?"), error)
        state["traceback_tail"] = "\n".join(tail[-3:])
        return source_film


def _attach_lip_sync_guide(
    *,
    conditioning: Any,
    source_film: Any,
    runtime: Mapping[str, Any],
    audio_vae: Any,
    context_state: dict[str, Any],
) -> Any:
    """对口型第二步：把整段原声锚成 frame 0 的音频引导（cond_audio）。

    只钉底片的音频一路是不够的。底片那一路在 H3 的 packed 序列里属于
    **target 区**（``audio_update=True``），语义是「待生成的内容」；零掩膜
    只是让采样器别再改写它，模型依然把它当目标而非条件。

    口播工作流（ComfyUI-H3-LongVideo）用的是另一条路：模板里的
    ``MiniMaxH3AddGuide(frame_idx=0, audio_vae, audio=原声)``。它把原声编码成
    ``keyframe["audio_latent"]`` 追加进 conditioning，``PackedLayout`` 里落到
    ``cond_audio`` 段（``audio_update=False``，不可更新），时间位置锚定在
    ``cursor + FRAME_RESCALE * 0``，也就是与画面第一帧齐平。模型每一步都把它
    当**已知条件**读，口型才有依据。

    必须与 ``_attach_lip_sync_audio`` 在同一阶段调用：编码要用 ``audio_vae``，
    而声音核心在编码结束后就卸载了。
    """

    state = context_state.get("lip_sync") or {}
    if not state.get("applied"):
        return conditioning
    if MiniMaxH3AddGuide is None:
        state["guide_reason"] = "当前ComfyUI缺少MiniMaxH3AddGuide，未加音频引导"
        return conditioning
    audio = runtime.get("source_audio")
    if not isinstance(audio, Mapping):
        state["guide_reason"] = "没有可用的原声轨"
        return conditioning
    waveform = audio.get("waveform")
    sample_rate = int(audio.get("sample_rate") or audio.get("sampler_rate") or 0)
    if waveform is None or sample_rate <= 0:
        state["guide_reason"] = "原声轨格式不可用"
        return conditioning
    try:
        guided = MiniMaxH3AddGuide.execute(
            positive=conditioning,
            latent=source_film,
            frame_idx=0,
            audio_vae=audio_vae,
            audio={"waveform": waveform, "sample_rate": sample_rate},
        )
        state["guide_applied"] = True
        return guided[0]
    except Exception as error:  # noqa: BLE001 - 音频引导失败不阻断整镜
        state["guide_reason"] = "音频引导失败：{0}".format(error)
        return conditioning


def _apply_context_stage(
    *,
    runtime: Mapping[str, Any],
    conditioning: Any,
    source_film: Any,
    length: int,
    context_latent: Any = None,
    context_frames: Any = None,
    context_mode: Any = None,
    context_redraw: Any = None,
    context_audio: Any = None,
    vision_vae: Any = None,
    audio_vae: Any = None,
) -> tuple[Any, Any, dict[str, Any], Any]:
    """段间引导：必须在 VAE 还加载着的时候做完，然后才能整批卸载。

    返回 ``(条件, 本镜底片, 上下文状态, 待重掩膜的底片)``。
    重掩膜要等主模型加载后再装（``install_continue_remask``），
    所以这里只把底片带回去。
    """

    context_state: dict[str, Any] = {
        "context_mode": "none",
        "context_frames": 0,
        "context_applied": False,
        "context_note": "未接入段间引导上下文。",
        "context_trim_frames": 0,
    }
    remask_film = None
    if context_latent is None:
        return conditioning, source_film, context_state, remask_film
    snapped = bridge.snap_context_frames(
        context_frames if context_frames is not None else bridge.DEFAULT_CONTEXT_FRAMES
    )
    selected_context_mode = bridge.normalize_context_mode(
        context_mode or bridge.DEFAULT_CONTEXT_MODE
    )
    redraw = bridge.clamp_context_redraw(
        context_redraw if context_redraw is not None else bridge.DEFAULT_CONTEXT_REDRAW
    )
    context_state.update(
        {"context_mode": selected_context_mode, "context_frames": snapped}
    )
    try:
        if selected_context_mode == "continue":
            # 引导+重绘：把上一镜尾巴写进本镜潜空间前缀，再装前缀重掩膜。
            new_film, info = bridge.apply_continue_context(
                latent=source_film,
                prev_av_latent=context_latent,
                tail_frames=None,
                vae=vision_vae,
                context_frames=snapped,
                context_redraw=redraw,
                context_audio=context_audio,
                audio_vae=audio_vae,
            )
            remask_film = new_film
            source_film = new_film
            context_state["context_note"] = (
                "段间引导（引导+重绘）已注入：上下文 {0} 帧，接缝重绘幅度 {1}。".format(
                    snapped, redraw
                )
            )
        else:
            # 引导：把上一镜尾巴钉进本镜正向条件。
            new_conditioning, info = bridge.apply_guide_context(
                positive=conditioning,
                prev_av_latent=context_latent,
                tail_frames=None,
                vae=vision_vae,
                current_latent=source_film,
                current_frame_count=int(length),
                context_frames=snapped,
                context_audio=context_audio,
                audio_vae=audio_vae,
            )
            conditioning = new_conditioning
            context_state["context_note"] = (
                "段间引导（引导）已注入：上下文 {0} 帧。".format(snapped)
            )
        context_state["context_applied"] = True
        context_state["context_trim_frames"] = int(info.get("trim_frames") or 0)
    except Exception as error:  # noqa: BLE001 - 段间引导失败不阻断整镜
        context_state["context_applied"] = False
        context_state["context_note"] = "段间引导已跳过：{0}".format(error)
    return conditioning, source_film, context_state, remask_film


def _finish_balanced_generation(
    *,
    runtime: Mapping[str, Any],
    mode: str,
    conditioning: Any,
    source_film: Any,
    steps: int,
    generation_plan: str,
    filename_prefix: str,
    seed: int,
    width: int,
    height: int,
    length: int,
    remask_film: Any = None,
    context_state: Mapping[str, Any] | None = None,
    stage_timings: Mapping[str, float] | None = None,
    stage_unloads: Mapping[str, Any] | None = None,
    save_master: bool = True,
    continuity_strategy: str = "none",
    second_pass: Any = "",
):
    timings = {str(key): round(float(value), 3) for key, value in (stage_timings or {}).items()}
    requested_steps = int(steps)
    requested_generation_plan = str(generation_plan)
    inference_profile = str(runtime.get("inference_profile") or _INFERENCE_PROFILE_STANDARD)
    profile_spec = _profile_spec(inference_profile)
    turbo_enabled = bool(profile_spec["lora"])
    if turbo_enabled and mode not in profile_spec["modes"]:
        raise ValueError(
            f"H3生成路线「{profile_spec['label']}」不能用于{mode}模式"
        )
    effective_steps = int(runtime.get("effective_steps") or requested_steps)
    effective_generation_plan = str(runtime.get("scheduler") or requested_generation_plan)
    sampler_name = str(runtime.get("sampler_name") or "res_multistep")
    context_state = dict(context_state or {})
    gpu_before: dict[str, float] = {}
    if torch.cuda.is_available():
        gpu_before = {
            "allocated_gb": round(torch.cuda.memory_allocated() / (1024**3), 3),
            "reserved_gb": round(torch.cuda.memory_reserved() / (1024**3), 3),
        }

    # ── 第二段：主模型进来，采样，然后立刻卸载 ──────────────────────
    finished_film = None
    first_pass_film = None
    sampling_seconds = 0.0
    model = None
    attention_stats: dict[str, Any] = {}
    second_pass_report: dict[str, Any] = {
        "mode": "off", "status": "skipped", "notes": [], "passes": 0,
        "steps": 0, "seed": int(seed), "error": "", "keep_loaded": False,
    }
    second_pass_ran = False
    try:
        model, load_info, load_timings = _stage_load_main(runtime)
        timings.update({key: round(float(value), 3) for key, value in load_timings.items()})
        if remask_film is not None:
            # continue 路径的前缀重掩膜要装在主模型上，必须等它加载完。
            model = bridge.install_continue_remask(model, remask_film, None)
        guide_started = time.perf_counter()
        guide = H3SDDirectorGuide.execute(model, conditioning)[0]
        render_core = (
            KSamplerSelect.execute(sampler_name)[0]
            if turbo_enabled
            else H3SDRenderKernel.execute()[0]
        )
        render_plan = H3SDH3FiveModeRenderStrategy.execute(
            model, effective_steps, effective_generation_plan
        )[0]
        random_source = RandomNoise.execute(noise_seed=int(seed))[0]
        timings["guide_and_schedule"] = round(time.perf_counter() - guide_started, 3)
        sampling_started = time.perf_counter()
        finished_film = H3SDJointRenderer.execute(
            random_source, guide, render_core, render_plan, source_film
        )[0]
        first_pass_film = finished_film
        sampling_seconds = time.perf_counter() - sampling_started
        timings["sampling"] = round(sampling_seconds, 3)
    finally:
        if model is not None:
            attention_stats = dict(
                getattr(model, "model_options", {}).get("h3sd_runtime_stats", {})
            )
        # 放掉引用再卸：guider 里还夹着主模型，不清掉它，权重会一直留在内存里。
        guide = render_plan = render_core = random_source = None
        model = None
        if finished_film is None:
            # 一采没有跑完（异常/中断）：绝不进入二采，照旧卸载显存。
            unload_after_sampling = unload_all_models("采样后")
        else:
            second_pass_started = time.perf_counter()
            finished_film, second_pass_report = run_shot_second_pass(
                runtime=runtime,
                mode=mode,
                conditioning=conditioning,
                first_pass_film=finished_film,
                seed=seed,
                width=width,
                height=height,
                context_state=context_state,
                second_pass=second_pass,
            )
            if second_pass_report.get("mode", "off") != "off":
                second_pass_ran = True
                timings["second_pass"] = round(time.perf_counter() - second_pass_started, 3)
            if second_pass_ran and bool(second_pass_report.get("keep_loaded")):
                unload_after_sampling = {
                    "stage": "采样后", "unloaded": False, "evicted": 0,
                    "vram_mb": 0.0, "note": "二采后保留模型（keep_loaded=true）",
                }
            else:
                unload_after_sampling = unload_all_models("采样后")

    # ── 第三段：VAE 重新进来，解码，然后立刻卸载 ────────────────────
    decode_started = time.perf_counter()
    vision_vae = None
    audio_vae = None
    try:
        vision_vae, vision_load_seconds = _stage_load_vision(runtime)
        audio_vae, audio_load_seconds = _stage_load_audio(runtime)
        timings["decode_vision_load"] = round(float(vision_load_seconds), 3)
        timings["decode_audio_load"] = round(float(audio_load_seconds), 3)
        images = H3SDVisionRestorer.execute(finished_film, vision_vae)[0]
        timings["video_decode"] = round(time.perf_counter() - decode_started, 3)
        audio_mode = str(runtime.get("audio_mode") or AUDIO_MODE_GENERATE)
        audio_started = time.perf_counter()
        if audio_vae is None or audio_mode == AUDIO_MODE_LIPSYNC:
            # 静音与使用原声：H3 的音画是联合扩散，音频潜空间仍会被采样，
            # 但这里直接丢弃，不解码、不封装模型音轨。
            # 对口型：音轨就是驱动画面的那条原声，解码模型音频纯属浪费。
            audio = None
            timings["audio_decode"] = 0.0
        else:
            audio = H3SDAudioRestorer.execute(finished_film, audio_vae)[0]
            timings["audio_decode"] = round(time.perf_counter() - audio_started, 3)
        audio_source = "none"
        if audio_mode in SOURCE_LIKE_MODES:
            # 使用原声 / 对口型：音轨都来自参考素材（参考视频原声 → 独立参考音频）。
            # 对口型时画面已经按这条原声生成，这里换回原声只是避开音频 VAE
            # 的编解码往返损失，音轨本身与驱动画面的那条是同一条。
            source_track = runtime.get("source_audio")
            if source_track is not None:
                audio = _fit_audio_to_frames(source_track, int(length))
                audio_source = "source_track"
        elif audio is not None:
            audio_source = "model"
    finally:
        vision_vae = audio_vae = None
        unload_after_decode = unload_all_models("解码后")

    # 段间引导的上下文前缀：采样出来的前若干帧是上一镜的尾巴，
    # 潜空间里前缀和本镜是连在一起的，解码之后才能分开裁。
    # 画面按帧数裁、声音按同样时长裁，两边裁一样多，音画不会错位。
    context_prefix_trimmed = 0
    context_visible_frames = int(images.shape[0]) if hasattr(images, "shape") else 0
    prefix_trim = int(context_state.get("context_trim_frames") or 0)
    if prefix_trim > 0:
        try:
            images, audio = bridge.trim_context_prefix(images, audio, prefix_trim)
            context_prefix_trimmed = prefix_trim
            context_visible_frames = (
                int(images.shape[0]) if hasattr(images, "shape") else context_visible_frames
            )
            context_state["context_note"] += " 已裁掉上下文前缀 {0} 帧。".format(prefix_trim)
        except Exception as error:  # noqa: BLE001 - 裁切失败只记录，不阻断成片
            context_state["context_note"] += " 上下文前缀裁切失败：{0}".format(error)
    compose_started = time.perf_counter()
    if save_master:
        video = H3SDH3QualityMasterExporter.execute(images, audio, filename_prefix)[0]
        status = "高质量音画母版已保存"
    else:
        # Ref2VA exposes an explicit final delivery node in the workflow so
        # users can see the preview and saved result.  Returning the composed
        # video here avoids writing the same MP4 twice.
        video = CreateVideo.execute(images=images, audio=audio, fps=24.0, bit_depth=10)[0]
        status = "音画成片已生成，等待最终交付节点保存"
    timings["compose_or_save"] = round(time.perf_counter() - compose_started, 3)
    timings["total_measured"] = round(sum(timings.values()), 3)
    gpu_after: dict[str, float] = {}
    if torch.cuda.is_available():
        gpu_after = {
            "allocated_gb": round(torch.cuda.memory_allocated() / (1024**3), 3),
            "reserved_gb": round(torch.cuda.memory_reserved() / (1024**3), 3),
            "peak_allocated_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 3),
            "peak_reserved_gb": round(torch.cuda.max_memory_reserved() / (1024**3), 3),
        }
    unloads = dict(stage_unloads or {})
    unloads["after_sampling"] = unload_after_sampling
    unloads["after_decode"] = unload_after_decode
    lip_sync = dict(context_state.get("lip_sync") or {})
    if lip_sync and str(lip_sync.get("mode") or "") == AUDIO_MODE_LIPSYNC:
        if lip_sync.get("applied"):
            # 成功也要留一行：以前只在失败时打印，结果「日志里什么都没有」既可能是
            # 钉进去了，也可能是这个分支压根没走到，两种完全不同的情况看起来一样。
            guide = (
                "＋音频引导(cond_audio)"
                if lip_sync.get("guide_applied")
                else "（音频引导未加：{0}）".format(lip_sync.get("guide_reason") or "未知")
            )
            print(
                "[H3SD] 对口型已钉入：波形 {0} → 音频潜空间 {1} 帧（{2} Hz）{3}".format(
                    "×".join(str(v) for v in (lip_sync.get("input_shape") or [])),
                    lip_sync.get("pinned_audio_frames"),
                    lip_sync.get("audio_sample_rate"),
                    guide,
                ),
                flush=True,
            )
        else:
            # 对口型失败一直是静默退回「使用原声」：画面按模型自己的节奏唱，
            # 用户只看到「口型又不对了」，得靠翻报告才知道是没钉进去。
            # 这里把它打到控制台，原因一眼可见。
            print(
                "[H3SD] 对口型未生效，已退回「使用原声」：{0}".format(
                    lip_sync.get("reason") or "未知原因"
                ),
                flush=True,
            )
    report = json.dumps(
        {
            "brand": BRAND,
            "schema": "h3sd-h3/balanced-generation-v1.1",
            "mode": mode,
            "canvas": f"{int(width)}x{int(height)}",
            "frames": int(length),
            "inference_profile": inference_profile,
            "requested_steps": requested_steps,
            "steps": effective_steps,
            "requested_generation_plan": requested_generation_plan,
            "generation_plan": effective_generation_plan,
            "sampler": sampler_name,
            "seed": int(seed),
            "continuity_strategy": str(continuity_strategy),
            "muted": bool(runtime.get("muted")),
            "audio_mode": audio_mode,
            "audio_source": audio_source,
            "audio_decoded": audio is not None,
            # 对口型的实际结果：原声有没有真的钉进采样（没钉进去会写原因）。
            "lip_sync": lip_sync,
            "context_mode": context_state.get("context_mode", "none"),
            "context_frames": context_state.get("context_frames", 0),
            "context_applied": bool(context_state.get("context_applied")),
            "context_note": str(context_state.get("context_note") or ""),
            "context_prefix_trimmed": int(context_prefix_trimmed),
            "context_visible_frames": int(context_visible_frames),
            # 二采实际结果：mode/status/notes/error 一眼看出有没有跑、为什么没跑、有没有退回一采。
            "second_pass": second_pass_report,
            "stage": "已出片",
            "loading_order": "语言核心+画面VAE（+声音VAE）→ 编码 → 卸载 → 主模型 → 采样 → 卸载 → VAE → 解码 → 卸载",
            "stage_timings_seconds": timings,
            "component_load_seconds": {
                "language": timings.get("language", 0.0),
                "vision_vae": timings.get("vision_vae", 0.0),
                "audio_vae": timings.get("audio_vae", 0.0),
                "main_engine": timings.get("main_engine", 0.0),
                "decode_vision_vae": timings.get("decode_vision_load", 0.0),
                "decode_audio_vae": timings.get("decode_audio_load", 0.0),
            },
            "stage_unloads": unloads,
            "model_load": load_info,
            "seconds_per_step": round(sampling_seconds / max(1, effective_steps), 3),
            "gpu_memory_before": gpu_before,
            "gpu_memory_after": gpu_after,
            "attention_runtime": attention_stats,
            "runtime_diagnostics": runtime.get("diagnostics", {}),
            "cache_policy": "分阶段加载：编码 → 采样 → 解码，阶段之间卸载显存",
            "status": status,
        },
        ensure_ascii=False,
        indent=2,
    )
    # 音画潜空间：下一镜的段间引导从这一镜的尾巴取上下文。
    av_source = continuity_output_latent(first_pass_film, finished_film, second_pass_ran)
    av_latent = av_source if isinstance(av_source, dict) else None
    return io.NodeOutput(video, images, audio, report, av_latent)


class _H3SDBaseBalancedGenerator(io.ComfyNode):
    MODE = "T2VA"
    NODE_ID = ""
    DISPLAY = ""
    FRAME_INPUTS: list[Any] = []

    @classmethod
    def define_schema(cls):
        return _balanced_generator_schema(cls.NODE_ID, cls.DISPLAY, cls.FRAME_INPUTS)

    @classmethod
    def execute(
        cls,
        runtime,
        prompt,
        width,
        height,
        length,
        steps,
        generation_plan,
        filename_prefix,
        seed,
        keyframe_fit="follow_ratio",
        context_latent=None,
        context_frames=None,
        context_mode=None,
        context_redraw=None,
        context_audio=None,
        second_pass="",
        **frames,
    ):
        _ensure_runtime(runtime, cls.MODE)
        fitted_frames = {
            name: _fit_keyframe_to_canvas(value, int(width), int(height), keyframe_fit)
            for name, value in frames.items()
        }
        stage_timings: dict[str, float] = {}
        # 第一段：语言核心 + 画面 VAE 进来，编码提示词与关键帧。
        try:
            clip, vision, audio_vae, load_timings = _stage_load_conditioning(
                runtime,
                need_audio=context_audio is not None
                or str(runtime.get("audio_mode") or "") == AUDIO_MODE_LIPSYNC,
            )
            stage_timings.update(load_timings)
            encode_started = time.perf_counter()
            result = MiniMaxH3ImageToVideo.execute(
                clip=clip,
                vae=vision,
                prompt=str(prompt),
                width=int(width),
                height=int(height),
                length=int(length),
                **fitted_frames,
            )
            stage_timings["conditioning"] = round(
                time.perf_counter() - encode_started, 3
            )
            # 段间引导也吃 VAE，必须在卸载之前做完。
            context_started = time.perf_counter()
            conditioning, source_film, context_state, remask_film = _apply_context_stage(
                runtime=runtime,
                conditioning=result[0],
                source_film=result[1],
                length=int(length),
                context_latent=context_latent,
                context_frames=context_frames,
                context_mode=context_mode,
                context_redraw=context_redraw,
                context_audio=context_audio,
                vision_vae=vision,
                audio_vae=audio_vae,
            )
            stage_timings["context"] = round(
                time.perf_counter() - context_started, 3
            )
            # 对口型：原声必须在声音核心卸载之前编码进底片。
            source_film = _attach_lip_sync_audio(
                runtime=runtime,
                source_film=source_film,
                audio_vae=audio_vae,
                context_state=context_state,
            )
            # 第二步：同一段原声再锚成 frame 0 的音频引导（cond_audio），
            # 让模型把它当「已知条件」读，而不只是钉住 target 那一路。
            conditioning = _attach_lip_sync_guide(
                conditioning=conditioning,
                source_film=source_film,
                runtime=runtime,
                audio_vae=audio_vae,
                context_state=context_state,
            )
        finally:
            # 先把本阶段的局部引用放掉，再卸载：否则权重还被 Python 变量攥着，
            # unload_all_models() 的 gc 收不走，下一段加载就会顶到内存上限。
            clip = vision = audio_vae = None
            unload_after_conditioning = unload_all_models("编码后")
        return _finish_balanced_generation(
            runtime=runtime,
            mode=cls.MODE,
            conditioning=conditioning,
            source_film=source_film,
            remask_film=remask_film,
            context_state=context_state,
            stage_timings=stage_timings,
            stage_unloads={"after_conditioning": unload_after_conditioning},
            second_pass=second_pass,
            steps=steps,
            generation_plan=generation_plan,
            filename_prefix=filename_prefix,
            seed=seed,
            width=width,
            height=height,
            length=length,
            # Saving must happen in the explicit graph output node.  Calling
            # an output node from inside this generator bypasses ComfyUI's
            # hidden prompt/extra_pnginfo injection on newer frontends.
            save_master=False,
        )


class H3SDH3T2VABalancedGenerator(_H3SDBaseBalancedGenerator):
    MODE = "T2VA"
    NODE_ID = "H3SD_H3T2VABalancedGenerator"
    DISPLAY = "T2VA一键成片"


class H3SDH3I2VABalancedGenerator(_H3SDBaseBalancedGenerator):
    MODE = "I2VA"
    NODE_ID = "H3SD_H3I2VABalancedGenerator"
    DISPLAY = "I2VA首帧一键成片"
    FRAME_INPUTS = [io.Image.Input("first_frame", display_name="真实首帧")]


class H3SDH3FL2VABalancedGenerator(_H3SDBaseBalancedGenerator):
    MODE = "FL2VA"
    NODE_ID = "H3SD_H3FL2VABalancedGenerator"
    DISPLAY = "FL2VA首尾帧一键成片"
    FRAME_INPUTS = [
        io.Image.Input("first_frame", display_name="真实首帧"),
        io.Image.Input("last_frame", display_name="真实尾帧"),
    ]


class H3SDH3L2VABalancedGenerator(_H3SDBaseBalancedGenerator):
    MODE = "L2VA"
    NODE_ID = "H3SD_H3L2VABalancedGenerator"
    DISPLAY = "L2VA尾帧一键成片"
    FRAME_INPUTS = [io.Image.Input("last_frame", display_name="真实尾帧")]


class H3SDH3Ref2VABalancedGenerator(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return _balanced_generator_schema(
            "H3SD_H3Ref2VABalancedGenerator",
            "Ref2VA全参考一键成片",
            [
                H3_FULL_REFERENCE_PACK.Input("reference_pack", display_name="全参考素材包"),
                io.String.Input("reference_size", display_name="参考素材策略", force_input=True),
                io.Image.Input("continuity_frame",
                    display_name="连续镜头精确首帧",
                    optional=True,
                    tooltip="与本镜头的多参考素材同时生效；选「多参续镜」时由上一镜的成片尾帧自动提供。",
                ),
            ],
        )

    @classmethod
    def execute(
        cls,
        runtime,
        prompt,
        width,
        height,
        length,
        steps,
        generation_plan,
        filename_prefix,
        seed,
        reference_pack,
        reference_size,
        continuity_frame=None,
        keyframe_fit="follow_ratio",
        context_latent=None,
        context_frames=None,
        context_mode=None,
        context_redraw=None,
        context_audio=None,
        second_pass="",
    ):
        _ensure_runtime(runtime, "Ref2VA")
        if reference_pack.get("schema") != "h3sd-h3/full-reference-pack-v1.0":
            raise ValueError("请连接H3SD_H3全参考素材管理")
        stage_timings: dict[str, float] = {}
        # 第一段：语言核心 + 画面/声音 VAE 进来，编码提示词、参考素材与精确首帧。
        try:
            clip, vision, audio_vae, load_timings = _stage_load_conditioning(
                runtime, need_audio=True
            )
            stage_timings.update(load_timings)
            reference_started = time.perf_counter()
            result = MiniMaxH3ReferenceToVideo.execute(
                clip=clip,
                vae=vision,
                audio_vae=audio_vae,
                prompt=str(prompt),
                width=int(width),
                height=int(height),
                length=int(length),
                ref_image_size=str(reference_size),
                ref_images=reference_pack.get("ref_images"),
                ref_videos=reference_pack.get("ref_videos"),
                ref_video_audios=reference_pack.get("ref_video_audios"),
                ref_audios=reference_pack.get("ref_audios"),
            )
            stage_timings["reference_encoding_and_conditioning"] = round(
                time.perf_counter() - reference_started, 3
            )
            conditioning = result[0]
            continuity_strategy = "none"
            if continuity_frame is not None:
                if MiniMaxH3AddGuide is None:
                    raise RuntimeError(
                        "当前ComfyUI缺少MiniMaxH3AddGuide，不能同时执行多参考图与精确首帧续镜；"
                        "请升级到包含官方MiniMax H3 Add Guide能力的ComfyUI后重试。"
                    )
                guide_started = time.perf_counter()
                guided = MiniMaxH3AddGuide.execute(
                    positive=conditioning,
                    latent=result[1],
                    frame_idx=0,
                    vae=vision,
                    image=_fit_keyframe_to_canvas(
                        continuity_frame, int(width), int(height), keyframe_fit
                    ),
                )
                conditioning = guided[0]
                continuity_strategy = "minimax_h3_add_guide"
                stage_timings["continuity_guide"] = round(
                    time.perf_counter() - guide_started, 3
                )
            # 段间引导也吃 VAE，必须在卸载之前做完。
            context_started = time.perf_counter()
            conditioning, source_film, context_state, remask_film = _apply_context_stage(
                runtime=runtime,
                conditioning=conditioning,
                source_film=result[1],
                length=int(length),
                context_latent=context_latent,
                context_frames=context_frames,
                context_mode=context_mode,
                context_redraw=context_redraw,
                context_audio=context_audio,
                vision_vae=vision,
                audio_vae=audio_vae,
            )
            stage_timings["context"] = round(
                time.perf_counter() - context_started, 3
            )
            # 对口型：原声必须在声音核心卸载之前编码进底片。
            source_film = _attach_lip_sync_audio(
                runtime=runtime,
                source_film=source_film,
                audio_vae=audio_vae,
                context_state=context_state,
            )
            # 第二步：同一段原声再锚成 frame 0 的音频引导（cond_audio），
            # 让模型把它当「已知条件」读，而不只是钉住 target 那一路。
            conditioning = _attach_lip_sync_guide(
                conditioning=conditioning,
                source_film=source_film,
                runtime=runtime,
                audio_vae=audio_vae,
                context_state=context_state,
            )
        finally:
            # 先把本阶段的局部引用放掉，再卸载：否则权重还被 Python 变量攥着，
            # unload_all_models() 的 gc 收不走，下一段加载就会顶到内存上限。
            clip = vision = audio_vae = None
            unload_after_conditioning = unload_all_models("编码后")
        return _finish_balanced_generation(
            runtime=runtime,
            mode="Ref2VA",
            conditioning=conditioning,
            source_film=source_film,
            remask_film=remask_film,
            context_state=context_state,
            stage_timings=stage_timings,
            stage_unloads={"after_conditioning": unload_after_conditioning},
            second_pass=second_pass,
            steps=steps,
            generation_plan=generation_plan,
            filename_prefix=filename_prefix,
            seed=seed,
            width=width,
            height=height,
            length=length,
            save_master=False,
            continuity_strategy=continuity_strategy,
        )


H3_FIVE_MODE_NODE_CLASSES = [
    H3SDH3FiveModeProfile,
    H3SDH3KeyframeUpload,
    H3SDH3T2VAChinesePrompt,
    H3SDH3I2VAChinesePrompt,
    H3SDH3FL2VAChinesePrompt,
    H3SDH3L2VAChinesePrompt,
    H3SDH3T2VABalancedChineseDirector,
    H3SDH3I2VABalancedChineseDirector,
    H3SDH3FL2VABalancedChineseDirector,
    H3SDH3L2VABalancedChineseDirector,
    H3SDH3FiveImageReferenceManager,
    H3SDH3ReferenceVideoUpload,
    H3SDH3VideoReferenceManager,
    H3SDH3FullReferenceManager,
    H3SDH3SourceAudioTrack,
    H3SDH3Ref2VAChinesePrompt,
    H3SDH3Ref2VABalancedChineseDirector,
    H3SDH3T2VADirector,
    H3SDH3I2VADirector,
    H3SDH3FL2VADirector,
    H3SDH3L2VADirector,
    H3SDH3FullReferenceDirector,
    H3SDH3RandomSource,
    H3SDH3FiveModeRenderStrategy,
    H3SDH3RuntimeCore,
    H3SDH3T2VABalancedGenerator,
    H3SDH3I2VABalancedGenerator,
    H3SDH3FL2VABalancedGenerator,
    H3SDH3L2VABalancedGenerator,
    H3SDH3Ref2VABalancedGenerator,
]
