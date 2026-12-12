"""ComfyUI nodes for the ShotDirector / H3镜导台 manga workflow."""

from __future__ import annotations

import importlib
import inspect
import json
import math
import os
import re
import time

import folder_paths
import nodes as comfy_nodes
import torch
import torch.nn.functional as F
from comfy_api.latest import io
from comfy_extras.nodes_audio import VAEDecodeAudio, load as load_audio
from comfy_extras.nodes_custom_sampler import (
    BasicGuider,
    BasicScheduler,
    KSamplerSelect,
    SamplerCustomAdvanced,
)
from comfy_extras.nodes_minimax_h3 import MiniMaxH3ImageToVideo, MiniMaxH3ReferenceToVideo
from comfy_extras.nodes_video import CreateVideo, LoadVideo, SaveVideo

from .brand import BRAND, CATEGORY_ROOT, NODE_PREFIX, OUTPUT_ROOT
from .core import (
    ASPECT_RATIOS,
    AUDIO_REFERENCE_ROLES,
    CAMERA_MOVEMENT_CHOICES,
    CAMERA_SPEED_CHOICES,
    CONTINUATION_DURATION_MODES,
    FRAME_SEARCH_REGIONS,
    FRAME_SELECTION_MODES,
    GRID_ORDER_CHOICES,
    GPU_CHOICES,
    HIGH_MOTION_CAMERA_PATHS,
    HIGH_MOTION_CONTINUITY,
    HIGH_MOTION_RHYTHMS,
    HIGH_MOTION_TYPES,
    LANGUAGE_OPTIONS,
    LIP_SYNC_PRIORITIES,
    MAX_DIALOGUE_SPEAKERS,
    MAX_REFERENCE_AUDIO_COUNT,
    MOTION_STRENGTH_CHOICES,
    N_GRID_CHOICES,
    PROMPT_STRATEGIES,
    REFERENCE_ALIASES,
    REFERENCE_ROLES,
    RESOLUTION_LEVELS,
    SHOT_SIZE_CHOICES,
    SOUND_DIRECTOR_STATES,
    VOICE_EMOTIONS,
    VOICE_STYLES,
    audit_picture_mapping,
    build_frame_candidate_indices,
    build_high_motion_continuation_prompt,
    build_compact_h3_prompt,
    build_audio_reference_dict,
    build_h3_dialogue_audio_prompt,
    build_output_prefix,
    build_production_profile,
    build_reference_dict,
    compact_enabled_references,
    compact_enabled_audio_references,
    select_h3_gpu_model,
    select_h3_fl2va_gpu_model,
    select_runtime_memory_strategy,
    select_frame_candidate,
    select_frame_objectives,
    resolve_continuation_duration,
)
from . import control_desk_outputs as outputs
from .h3_reference_pack import (
    ROLE_NONE_LABEL as _ROLE_NONE_LABEL,
)
from .h3_reference_pack import (
    AUDIO_RETENTION_MARKERS,
)
from .h3_reference_pack import (
    AUDIO_ROLE_OPTIONS as _AUDIO_ROLE_OPTIONS,
)
from .h3_reference_pack import (
    IMAGE_ROLE_OPTIONS as _IMAGE_ROLE_OPTIONS,
)
from .h3_reference_pack import (
    role_from_label as _role_from_label,
)


CATEGORY = f"{CATEGORY_ROOT}/H3漫剧"
H3_REFERENCE_PACK = io.Custom("H3SD_H3_REFERENCE_PACK")
H3_REFERENCE_ITEM = io.Custom("H3SD_H3_REFERENCE_ITEM")
H3_AUDIO_REFERENCE_PACK = io.Custom("H3SD_H3_AUDIO_REFERENCE_PACK")
H3_AUDIO_REFERENCE_ITEM = io.Custom("H3SD_H3_AUDIO_REFERENCE_ITEM")

_DURATION_OPTIONS = ["5秒", "10秒", "15秒"]
_STEP_OPTIONS = ["10步", "12步", "15步", "20步"]
_ROLE_DEFAULTS = REFERENCE_ROLES
_REFERENCE_ALIASES = REFERENCE_ALIASES
_AUDIO_REFERENCE_ROLES = AUDIO_REFERENCE_ROLES
_NO_AUDIO_SELECTED = "未选择音频"
_NO_VIDEO_SELECTED = "未选择视频"
_MIN_REFERENCE_SECONDS = 2.0
_MAX_REFERENCE_SECONDS = 15.0
_MAX_REFERENCE_TOTAL_SECONDS = 15.0

# Fixed production assets stay inside the branded loaders so public workflows do
# not expose the implementation stack as editable widgets.
_H3SD_LANGUAGE_CORE = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
_H3SD_VISION_CORE = "minimax_h3_video_vae_fp16.safetensors"
_H3SD_AUDIO_CORE = "minimax_h3_audio_vae_fp32.safetensors"


def _display(english: str, chinese: str) -> str:
    """节点显示名：``ShotDirector_<英文标识>|<中文名>``。"""

    return f"{NODE_PREFIX}{english}|{chinese}"


class _H3SDSaveVideoHiddenContext:
    """Minimal hidden-input holder for safe direct SaveVideo delegation."""

    def __init__(self, source=None):
        self.prompt = getattr(source, "prompt", None) if source is not None else None
        self.extra_pnginfo = (
            getattr(source, "extra_pnginfo", None) if source is not None else None
        )

    def __getattr__(self, _name):
        return None


def _save_video_with_context(owner_cls, *, video, filename_prefix, format, codec):
    """Call ComfyUI's SaveVideo with an isolated, always-valid hidden context.

    ComfyUI normally supplies ``cls.hidden`` when it executes a V3 node through
    its graph runner.  The director workbench also delegates to these exporters
    directly, where that runtime clone does not exist.  Newer SaveVideo versions
    read ``cls.hidden.extra_pnginfo`` unconditionally, so pass a per-call adapter
    instead of mutating SaveVideo's process-wide class state.

    返回 ``(节点输出, 预览图片列表)``：预览图片要在摘掉 ``ui`` **之前**取出来，
    成片记账要的就是里面的文件名。摘掉 ``ui`` 之后 ComfyUI 不再给这个节点发
    ``executed`` 事件，也就不会在画布节点下方挂输出预览面板——那正是「缩略图
    抖动」的根源。
    """

    hidden = _H3SDSaveVideoHiddenContext(getattr(owner_cls, "hidden", None))
    save_context = type("_H3SDSaveVideoExecutionContext", (SaveVideo,), {"hidden": hidden})
    execute = getattr(SaveVideo.execute, "__func__", SaveVideo.execute)
    result = execute(
        save_context,
        video=video,
        filename_prefix=str(filename_prefix),
        format=format,
        codec=codec,
    )
    preview_images = _preview_images(getattr(result, "ui", None))
    return _without_ui_preview(result), preview_images


def _describe_quantization(model_filename: str) -> str:
    """按实际选中的权重文件名给出量化说明（不再一律宣称 INT8 固定）。"""

    name = str(model_filename or "").rsplit("/", 1)[-1].lower()
    if "fp8" in name:
        return "FP8 Scaled（按显存/显卡选择或用户指定）"
    if "int8" in name:
        return "INT8 ConvRot"
    return "按所选权重文件"


def _preview_images(ui: object) -> list[dict]:
    """取出 SaveVideo 的 UI 预览图片列表。

    ComfyUI 的 ``SaveVideo`` 返回的是 ``PreviewVideo`` 对象，它把结果放在
    ``values`` 里，只有 ``as_dict()`` 之后才是 ``{"images": [...], "animated": True}``。
    直接取 ``ui.images`` 会拿到 ``None``（属性名其实是 ``values``）。
    """

    if isinstance(ui, dict):
        data = ui
    else:
        as_dict = getattr(ui, "as_dict", None)
        data = as_dict() if callable(as_dict) else {}
    images = data.get("images") if isinstance(data, dict) else None
    if not isinstance(images, list):
        return []
    return [dict(item) for item in images if isinstance(item, dict)]


def _without_ui_preview(result: object) -> object:
    """把 SaveVideo 的循环播放预览整个摘掉（不再产生任何 ui 输出）。

    ComfyUI 的 ``SaveVideo`` 会返回 ``ui=PreviewVideo(...)``。前端（1.57）拿到
    这段 UI 输出后，会在**节点下方**挂一个输出预览面板（``<video loop>``），
    而且每次执行都会重新挂一遍——面板反复重挂就是画布上「缩略图一直在抖」的
    真正原因，跑完之后它还会常驻在画布上，空闲时同样在抖。

    中间版本只是把图片挪到 ``ui.h3sd_videos``，画布认不出来就不渲染；但
    ComfyUI 依然会为这个节点发 ``executed`` 事件，前端照旧收到 ``ui``，
    面板仍可能被挂上去。现在直接不产生 ``ui``：

    * 画布拿不到任何预览输出 → 预览面板彻底不再挂载，抖动从根上消失；
    * ComfyUI 也就不会再为这个节点发 ``executed``（``execution.py`` 只在
      ``output_ui`` 非空时发），工作台不会被多余事件带偏；
    * 成片本身照常落盘，记账走服务端账本（``control_desk_outputs``），
      「本镜成片」播放器与成片库都不依赖事件机制。
    """

    if not isinstance(result, io.NodeOutput):
        return result
    if result.ui is None:
        return result
    return io.NodeOutput(*result.args, ui=None)


def _bump_take_if_taken(prefix: str) -> str:
    """落盘前二次校验：这一镜的这个 Take 已经被用过，就把编号 +1。

    建图时算好的 Take 只是**快照**；两镜并发跑同一个项目、
    或者用户手动重跑同一镜，都可能撞号。撞号时 ComfyUI 只会把文件
    写成 ``..._00001.mp4``——文件名里看不出是第几次生成，
    成片库也就分不出「重生成」。这里在落盘前把 Take 顶上去。
    """

    text = str(prefix or "").replace("\\", "/")
    match = re.search(r"^(.*/)?SH(\d+)_Take(\d+)(_.*)$", text)
    if not match:
        return text
    head = match.group(1) or ""
    shot = match.group(2)
    take = int(match.group(3))
    tail = match.group(4)
    try:
        output_root = os.path.abspath(folder_paths.get_output_directory())
    except Exception:  # noqa: BLE001 - 拿不到输出目录就按原样落盘
        return text
    directory = os.path.join(output_root, *head.rstrip("/").split("/")) if head else output_root
    if not os.path.isdir(directory):
        return text
    stem = f"SH{shot}_Take{take}{tail}"
    try:
        taken = [
            name
            for name in os.listdir(directory)
            if name == stem or name.startswith(f"{stem}_")
        ]
    except OSError:
        return text
    if not taken:
        return text
    return f"{head}SH{shot}_Take{take + 1}{tail}"


def _record_saved_output(images: list[dict], prefix: str, stage: str = "") -> list[dict]:
    """把刚落盘的成片登记进成片记录表。

    工作台的「本镜成片」按镜号回填，靠的就是这张表；
    不再依赖 ComfyUI 的 ``executed`` 事件（多镜批量会互相覆盖，缓存命中还不发）。

    ``stage`` 记的是链路阶段（落盘时是「落盘」），工作台据此显示真实阶段名。
    """

    recorded: list[dict] = []
    for item in images or []:
        if not isinstance(item, dict):
            continue
        try:
            record = outputs.record_output(
                prefix=str(prefix or ""),
                filename=str(item.get("filename") or ""),
                subfolder=str(item.get("subfolder") or ""),
                media_type=str(item.get("type") or "output"),
                stage=str(stage or ""),
            )
        except Exception:  # 记账失败不能影响出片
            continue
        if record:
            recorded.append(record)
    return recorded


def _short_upload_alias(title: str, fallback: str) -> str:
    short = re.split(r"[｜|]", str(title or ""), maxsplit=1)[0].strip()
    if not short:
        return fallback
    return short if short.startswith("@") else f"@{short}"


def _connected_upload_aliases(source_slots: tuple[int, ...], hidden) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve aliases from the actual upstream upload-node titles when available."""

    alias_to_token: dict[str, str] = {}
    source_nodes: dict[str, str] = {}
    workflow_nodes = {}
    extra = getattr(hidden, "extra_pnginfo", None) or {}
    workflow = extra.get("workflow") if isinstance(extra, dict) else None
    if isinstance(workflow, dict):
        workflow_nodes = {str(node.get("id")): node for node in workflow.get("nodes", [])}

    graph_prompt = getattr(hidden, "prompt", None) or {}
    unique_id = str(getattr(hidden, "unique_id", ""))
    manager_prompt = graph_prompt.get(unique_id, {}) if isinstance(graph_prompt, dict) else {}
    manager_inputs = manager_prompt.get("inputs", {}) if isinstance(manager_prompt, dict) else {}

    for target_slot, source_slot in enumerate(source_slots, start=1):
        token = f"<Picture {target_slot}>"
        fixed_alias = _REFERENCE_ALIASES[source_slot - 1]
        alias_to_token[fixed_alias] = token
        source_title = fixed_alias
        link_value = manager_inputs.get(f"picture_{source_slot}") if isinstance(manager_inputs, dict) else None
        if isinstance(link_value, (list, tuple)) and link_value:
            upstream = workflow_nodes.get(str(link_value[0]))
            if upstream:
                source_title = str(upstream.get("title") or upstream.get("type") or fixed_alias)
                alias_to_token[_short_upload_alias(source_title, fixed_alias)] = token
        source_nodes[token] = source_title
    return alias_to_token, source_nodes


class H3SDWorkflowGuide(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_WorkflowGuide",
            display_name=_display("WorkflowGuide", "工作流说明牌"),
            category=CATEGORY,
            description="在不依赖第三方 Markdown 节点的情况下，把使用方法和分组说明直接放在画布上。",
            inputs=[
                io.String.Input(
                    "text",
                    display_name="说明内容",
                    multiline=True,
                    default="H3镜导台｜工作流使用说明",
                )
            ],
            outputs=[io.String.Output(display_name="说明文本")],
        )

    @classmethod
    def execute(cls, text):
        return io.NodeOutput(text)


class H3SDH3ProductionProfile(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3ProductionProfile",
            display_name=_display("H3ProductionProfile", "H3生产档位"),
            category=CATEGORY,
            description=(
                "分别选择 GPU、时长、步数、画面比例与 360p/480p/720p/1080p 分辨率档位，"
                "再自动换算为 H3 所需的 32 倍数实际宽高。"
            ),
            inputs=[
                io.Combo.Input("gpu", display_name="GPU档位", options=list(GPU_CHOICES), default=GPU_CHOICES[0]),
                io.Combo.Input(
                    "duration",
                    display_name="视频时长",
                    options=_DURATION_OPTIONS,
                    default="5秒",
                ),
                io.Combo.Input(
                    "steps_choice",
                    display_name="采样步数",
                    options=_STEP_OPTIONS,
                    default="12步",
                ),
                io.Combo.Input(
                    "aspect_ratio",
                    display_name="画面比例",
                    options=list(ASPECT_RATIOS),
                    default="16:9 横屏",
                ),
                io.Combo.Input(
                    "resolution",
                    display_name="分辨率档位",
                    options=list(RESOLUTION_LEVELS),
                    default="480p",
                ),
                io.Combo.Input(
                    "ref_image_size",
                    display_name="参考图尺寸策略",
                    options=["match", "max"],
                    default="match",
                ),
            ],
            outputs=[
                io.Int.Output(display_name="宽"),
                io.Int.Output(display_name="高"),
                io.Int.Output(display_name="H3帧数"),
                io.Int.Output(display_name="采样步数"),
                io.Int.Output(display_name="选择秒数"),
                io.String.Output(display_name="参考图策略"),
                io.String.Output(display_name="档位报告"),
                io.String.Output(display_name="GPU执行档位"),
            ],
        )

    @classmethod
    def execute(cls, gpu, duration, steps_choice, aspect_ratio, resolution, ref_image_size):
        duration_seconds = int(str(duration).removesuffix("秒"))
        steps = int(str(steps_choice).removesuffix("步"))
        profile = build_production_profile(
            gpu=gpu,
            duration_seconds=duration_seconds,
            steps=steps,
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            ref_image_size=ref_image_size,
        )
        return io.NodeOutput(
            profile.width,
            profile.height,
            profile.frames,
            profile.steps,
            profile.duration_seconds,
            profile.ref_image_size,
            f"{BRAND}\n{profile.render()}",
            profile.gpu,
        )


class H3SDProjectShotCard(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ProjectShotCard",
            display_name=_display("ProjectShotCard", "项目镜头卡"),
            category=CATEGORY,
            description="统一项目、集、场、镜、Take 和输出文件名，避免批量制作时覆盖结果。",
            inputs=[
                io.String.Input("project", display_name="项目名称", default="H3漫剧项目"),
                io.Int.Input("episode", display_name="集", default=1, min=1, max=9999),
                io.Int.Input("scene", display_name="场", default=1, min=1, max=9999),
                io.Int.Input("shot", display_name="镜", default=1, min=1, max=9999),
                io.Int.Input("take", display_name="Take", default=1, min=1, max=999),
                io.Int.Input("duration_seconds", display_name="选择秒数", force_input=True),
                io.Int.Input("steps", display_name="采样步数", force_input=True),
            ],
            outputs=[
                io.String.Output(display_name="镜头ID"),
                io.String.Output(display_name="输出前缀"),
                io.String.Output(display_name="项目报告"),
            ],
        )

    @classmethod
    def execute(cls, project, episode, scene, shot, take, duration_seconds, steps):
        # 集/场/Take 仍留在画布节点上（不改节点 schema，避免破坏既有工作流），
        # 但文件命名已经不再带它们：项目名 + 分镜序号。
        shot_id = f"SH{int(shot):04d}"
        prefix = build_output_prefix(
            project=project,
            shot=shot,
            duration_seconds=duration_seconds,
            steps=steps,
            take=take,
        )
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/project-shot-v0.1",
                "project": project,
                "shot_id": shot_id,
                "take": int(take),
                "duration_seconds": int(duration_seconds),
                "steps": int(steps),
                "output_prefix": prefix,
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(shot_id, prefix, report)


class H3SDH3DialogueAudioDirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        speaker_inputs = []
        for index in range(1, MAX_DIALOGUE_SPEAKERS + 1):
            speaker_inputs.extend(
                [
                    io.String.Input(
                        f"speaker_{index}_identity",
                        display_name=f"角色{index}绑定图片（输入@选择）",
                        dynamic_prompts=True,
                        multiline=True,
                        default="@主角身份" if index == 1 else "",
                    ),
                    io.Combo.Input(
                        f"speaker_{index}_voice",
                        display_name=f"角色{index}声线",
                        options=list(VOICE_STYLES),
                        default=VOICE_STYLES[0],
                    ),
                    io.Combo.Input(
                        f"speaker_{index}_emotion",
                        display_name=f"角色{index}情绪",
                        options=list(VOICE_EMOTIONS),
                        default=VOICE_EMOTIONS[0],
                    ),
                    io.String.Input(
                        f"speaker_{index}_line",
                        display_name=f"角色{index}台词（原文）",
                        multiline=True,
                        default="",
                    ),
                ]
            )
        return io.Schema(
            node_id="H3SD_H3DialogueAudioDirector",
            display_name=_display("H3DialogueAudioDirector", "H3台词与声音导演"),
            category=CATEGORY,
            description=(
                "默认一名说话角色，可按九参考图槽位增加到九名。每名角色用真实@图片绑定身份，"
                "再编排H3官方S1–S9说话者标记、原文台词、环境声与音乐；也可整体关闭。"
            ),
            inputs=[
                io.Int.Input("duration_seconds", display_name="视频时长（自动连接）", force_input=True),
                H3_REFERENCE_PACK.Input("reference_pack", display_name="已连接参考图与@别名"),
                io.Combo.Input(
                    "enabled",
                    display_name="声音导演",
                    options=list(SOUND_DIRECTOR_STATES),
                    default=SOUND_DIRECTOR_STATES[0],
                ),
                io.Int.Input(
                    "speaker_count",
                    display_name=f"说话角色数量（1–{MAX_DIALOGUE_SPEAKERS}，按箭头增减）",
                    default=1,
                    min=1,
                    max=MAX_DIALOGUE_SPEAKERS,
                ),
                io.Combo.Input(
                    "language_accent",
                    display_name="语言（台词）",
                    options=list(LANGUAGE_OPTIONS),
                    default=LANGUAGE_OPTIONS[0],
                ),
                io.Combo.Input(
                    "lip_sync_priority",
                    display_name="口型与声音优先级",
                    options=list(LIP_SYNC_PRIORITIES),
                    default=LIP_SYNC_PRIORITIES[0],
                ),
                *speaker_inputs,
                io.String.Input(
                    "environment_sound",
                    display_name="环境声（可空）",
                    multiline=True,
                    default="跟随画面生成自然、克制的环境声",
                ),
                io.String.Input(
                    "background_music",
                    display_name="背景音乐（可空）",
                    multiline=True,
                    default="",
                ),
                io.String.Input(
                    "custom_audio_prompt",
                    display_name="自由声音提示词（可空）",
                    multiline=True,
                    default="",
                ),
            ],
            outputs=[
                io.String.Output(display_name="台词与声音提示词"),
                io.String.Output(display_name="台词导演报告"),
            ],
        )

    @classmethod
    def execute(
        cls,
        duration_seconds,
        reference_pack,
        enabled,
        speaker_count,
        language_accent,
        lip_sync_priority,
        environment_sound,
        background_music,
        custom_audio_prompt,
        **kwargs,
    ):
        if reference_pack.get("schema") != "h3sd-h3/reference-pack-v0.2":
            raise ValueError("请连接新版 H3SD_H3@参考图管理 节点")
        speakers = tuple(
            (
                kwargs[f"speaker_{index}_identity"],
                kwargs[f"speaker_{index}_voice"],
                kwargs[f"speaker_{index}_emotion"],
                kwargs[f"speaker_{index}_line"],
            )
            for index in range(1, MAX_DIALOGUE_SPEAKERS + 1)
        )
        result = build_h3_dialogue_audio_prompt(
            duration_seconds=duration_seconds,
            enabled=enabled == SOUND_DIRECTOR_STATES[0],
            speaker_count=speaker_count,
            speakers=speakers,
            alias_to_token=reference_pack["alias_to_token"],
            language_accent=language_accent,
            lip_sync_priority=lip_sync_priority,
            environment_sound=environment_sound,
            background_music=background_music,
            custom_audio_prompt=custom_audio_prompt,
        )
        return io.NodeOutput(result.prompt, f"{BRAND}\n{result.render()}")


class H3SDH3StoryboardPromptBuilder(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3StoryboardPromptBuilder",
            display_name=_display("H3StoryboardPromptBuilder", "H3漫剧导演提示词"),
            category=CATEGORY,
            description=(
                "输入 @ 后只显示真实连接的上传节点；执行时自动转换成 H3 官方 Picture 标记。"
                "用一段镜头描述配合运镜下拉即可，不再手写 Picture 编号。"
            ),
            inputs=[
                H3_REFERENCE_PACK.Input("reference_pack", display_name="已连接参考图与@别名"),
                io.Combo.Input(
                    "strategy",
                    display_name="提示词采用方式",
                    options=list(PROMPT_STRATEGIES),
                    default=PROMPT_STRATEGIES[0],
                ),
                io.String.Input(
                    "shot_description",
                    display_name="镜头描述（输入@选择已连接图片）",
                    multiline=True,
                    dynamic_prompts=True,
                    default="@主角身份在镜头中央自然行动，保持人物身份和服装一致。",
                ),
                io.String.Input(
                    "dialogue_audio",
                    display_name="对白、环境声或音乐",
                    force_input=True,
                ),
                io.String.Input(
                    "constraints",
                    display_name="不希望出现（可空）",
                    default="人物复制、肢体变形、面部漂移、闪烁、字幕和水印",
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
                io.Combo.Input(
                    "n_grid",
                    display_name="@分镜图的N宫格类型",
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
                    "free_prompt",
                    display_name="自由提示词（支持@，可空）",
                    multiline=True,
                    dynamic_prompts=True,
                    default="",
                ),
            ],
            outputs=[
                io.String.Output(display_name="最终H3提示词"),
                io.String.Output(display_name="提示词编排报告"),
            ],
        )

    @classmethod
    def execute(
        cls,
        reference_pack,
        strategy,
        shot_description,
        dialogue_audio,
        constraints,
        shot_size,
        camera_movement,
        camera_speed,
        motion_strength,
        n_grid,
        grid_order,
        free_prompt,
    ):
        if reference_pack.get("schema") != "h3sd-h3/reference-pack-v0.2":
            raise ValueError("请连接新版 H3SD_H3@参考图管理 节点")
        result = build_compact_h3_prompt(
            alias_to_token=reference_pack["alias_to_token"],
            token_to_role=reference_pack["token_to_role"],
            strategy=strategy,
            shot_description=shot_description,
            dialogue_audio=dialogue_audio,
            constraints=constraints,
            shot_size=shot_size,
            camera_movement=camera_movement,
            camera_speed=camera_speed,
            motion_strength=motion_strength,
            n_grid=n_grid,
            grid_order=grid_order,
            free_prompt=free_prompt,
        )
        return io.NodeOutput(result.prompt, f"{BRAND}\n{result.render()}")


class H3SDReferenceImageUpload(io.ComfyNode):
    """Upload one H3 reference image and keep its participation switch beside it."""

    @classmethod
    def define_schema(cls):
        input_dir = folder_paths.get_input_directory()
        files = [
            name
            for name in os.listdir(input_dir)
            if os.path.isfile(os.path.join(input_dir, name))
        ]
        files = folder_paths.filter_files_content_types(files, ["image"])
        return io.Schema(
            node_id="H3SD_ReferenceImageUpload",
            display_name=_display("ReferenceImageUpload", "上传参考图"),
            category=CATEGORY,
            description=(
                "上传一张 H3 参考图，并在同一张卡片上用“启用/禁止”控制本次是否参与推理。"
                "禁止后可长期保留连线，不进入@选择、参考图审计或H3生成。"
            ),
            inputs=[
                io.Combo.Input(
                    "image",
                    display_name="上传参考图",
                    options=sorted(files),
                    upload=io.UploadType.image,
                ),
                io.String.Input(
                    "alias",
                    display_name="@素材名（可空）",
                    default="",
                    advanced=True,
                    tooltip="自动化工作台会传入界面中显示的@名称；留空时仍按文件名生成。",
                ),
                io.Boolean.Input(
                    "enabled",
                    display_name="本次参与H3",
                    default=False,
                    label_on="启用",
                    label_off="禁止",
                    tooltip="禁止后仍保留连线，但本次不会把这张图片送入 H3。",
                ),
                io.Combo.Input(
                    "role",
                    display_name="参考用途",
                    options=list(_IMAGE_ROLE_OPTIONS),
                    default=_ROLE_NONE_LABEL,
                    tooltip=(
                        "用途由工作台的「主体」条目决定（主体类型 + 描述 + 绑定的参考图）；"
                        "留空时这张图只占一个 <Picture N> 编号，不产生任何定义句。"
                    ),
                ),
            ],
            outputs=[
                H3_REFERENCE_ITEM.Output(display_name="参考图与启用状态"),
                io.Image.Output(display_name="图像"),
                io.Mask.Output(display_name="遮罩"),
            ],
        )

    @classmethod
    def execute(cls, image, alias="", enabled=False, role=_ROLE_NONE_LABEL):
        loaded_image, loaded_mask = comfy_nodes.LoadImage().load_image(image)
        item = {
            "schema": "h3sd-h3/reference-item-v1.0",
            "image": loaded_image,
            "enabled": bool(enabled),
            "filename": str(image),
            "alias": str(alias or "").strip(),
            "role": _role_from_label(role),
        }
        return io.NodeOutput(item, loaded_image, loaded_mask)

    @classmethod
    def fingerprint_inputs(cls, image, alias="", enabled=False, role=_ROLE_NONE_LABEL):
        return (
            f"{comfy_nodes.LoadImage.IS_CHANGED(image)}:{str(alias or '').strip()}:"
            f"{int(bool(enabled))}:{str(role or '')}"
        )

    @classmethod
    def validate_inputs(cls, image, enabled, role=_ROLE_NONE_LABEL):
        del enabled, role
        return comfy_nodes.LoadImage.VALIDATE_INPUTS(image)


class H3SDReferenceAudioUpload(io.ComfyNode):
    """Upload one of H3's three standalone reference audios."""

    @classmethod
    def define_schema(cls):
        input_dir = folder_paths.get_input_directory()
        os.makedirs(input_dir, exist_ok=True)
        files = folder_paths.filter_files_content_types(os.listdir(input_dir), ["audio", "video"])
        return io.Schema(
            node_id="H3SD_ReferenceAudioUpload",
            display_name=_display("ReferenceAudioUpload", "上传参考声音"),
            category=CATEGORY,
            description=(
                "可选上传一段清晰、单人、少噪声的参考声音。未选择时直接放行；"
                "是否让参考音色进入H3，由三路参考声音管理节点的总开关统一控制；"
                "人物、参考声音和台词之间的关系统一在导演台用@选择。"
            ),
            inputs=[
                io.Combo.Input(
                    "audio",
                    display_name="上传参考声音",
                    options=[_NO_AUDIO_SELECTED, *sorted(files)],
                    default=_NO_AUDIO_SELECTED,
                    upload=io.UploadType.audio,
                ),
                io.String.Input(
                    "bound_subject_alias",
                    display_name="旧版人物绑定（由导演台接管）",
                    default="",
                ),
                io.String.Input(
                    "alias",
                    display_name="@素材名（可空）",
                    default="",
                    advanced=True,
                    tooltip="自动化工作台会传入界面中显示的@名称；留空时按 @参考声音N 编号。",
                ),
                io.Combo.Input(
                    "role",
                    display_name="参考用途",
                    options=list(_AUDIO_ROLE_OPTIONS),
                    default=_ROLE_NONE_LABEL,
                    tooltip=(
                        "用途由工作台的「参考背景声」三选项决定；"
                        "留空时这段声音只占一个 <Audio N> 编号，不产生任何定义句。"
                    ),
                ),
                io.Combo.Input(
                    "retention",
                    display_name="保留标记（空＝按角色自动）",
                    options=["", *AUDIO_RETENTION_MARKERS],
                    default="",
                    advanced=True,
                    tooltip=(
                        "官方音频保留四档：fully_copy / partially_copy / reference / weak_reference。"
                        "工作台「背景声与配乐 → 参考声音」选了档位就从这里传进来；"
                        "留空时按参考用途自动推导。"
                    ),
                ),
            ],
            outputs=[
                H3_AUDIO_REFERENCE_ITEM.Output(display_name="参考声音与启用状态"),
                io.Audio.Output(display_name="参考声音"),
            ],
        )

    @classmethod
    def execute(cls, audio, bound_subject_alias="", alias="", role=_ROLE_NONE_LABEL, retention=""):
        filename = str(audio)
        bound_alias = str(bound_subject_alias or "").strip()
        if bound_alias and not bound_alias.startswith("@"):
            raise ValueError("声音归属人物必须使用@选择已启用的人物图片")
        audio_data = None
        duration_seconds = 0.0
        if filename != _NO_AUDIO_SELECTED:
            audio_path = folder_paths.get_annotated_filepath(filename)
            waveform, sample_rate = load_audio(audio_path)
            duration_seconds = float(waveform.shape[-1]) / float(sample_rate) if sample_rate else 0.0
            if not _MIN_REFERENCE_SECONDS <= duration_seconds <= _MAX_REFERENCE_SECONDS:
                raise ValueError(
                    f"参考声音时长为{duration_seconds:.2f}秒；H3要求每段为2到15秒"
                )
            audio_data = {"waveform": waveform.unsqueeze(0), "sample_rate": sample_rate}
        marker = str(retention or "").strip()
        item = {
            "schema": "h3sd-h3/reference-audio-item-v1.0",
            "audio": audio_data,
            "enabled": audio_data is not None,
            "filename": filename,
            "duration_seconds": duration_seconds,
            "bound_subject_alias": bound_alias,
            "alias": str(alias or "").strip(),
            "role": _role_from_label(role),
            # 逐路保留标记：空串＝按角色自动推导（由 build_reference_pack 决定）。
            "retention": marker if marker in AUDIO_RETENTION_MARKERS else "",
        }
        return io.NodeOutput(item, audio_data)

    @classmethod
    def fingerprint_inputs(
        cls,
        audio,
        bound_subject_alias="",
        alias="",
        role=_ROLE_NONE_LABEL,
        retention="",
    ):
        filename = str(audio)
        extra = (
            f":{str(bound_subject_alias or '').strip()}:{str(alias or '').strip()}"
            f":{str(role or '')}:{str(retention or '').strip()}"
        )
        if filename == _NO_AUDIO_SELECTED:
            return f"empty{extra}"
        path = folder_paths.get_annotated_filepath(filename)
        return f"{os.path.getmtime(path)}:{os.path.getsize(path)}{extra}"

    @classmethod
    def validate_inputs(cls, audio, bound_subject_alias="", alias="", role=_ROLE_NONE_LABEL):
        bound_alias = str(bound_subject_alias or "").strip()
        if bound_alias and not bound_alias.startswith("@"):
            return "声音归属人物必须使用@选择已启用的人物图片"
        if str(audio) == _NO_AUDIO_SELECTED:
            return True
        if not folder_paths.exists_annotated_filepath(audio):
            return f"无效的参考声音文件：{audio}"
        return True


class H3SDThreeReferenceAudioManager(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ThreeReferenceAudioManager",
            display_name=_display("ThreeReferenceAudioManager", "H3三路参考声音管理"),
            category=CATEGORY,
            description=(
                "参考音色是可选增强项。总开关默认禁止；禁止时即使长期保留全部连线，"
                "也会忽略三张声音卡片并让H3根据台词和声音描述自行生成声音。"
                "启用后，导演台可直接@参考声音1、@参考声音2或@参考声音3。"
            ),
            inputs=[
                io.Combo.Input(
                    "enabled",
                    display_name="参考音色总开关",
                    options=["禁止", "启用"],
                    default="禁止",
                ),
                *[
                    H3_AUDIO_REFERENCE_ITEM.Input(
                        f"audio_{index}",
                        display_name=f"参考声音{index}｜{role}",
                        optional=True,
                    )
                    for index, role in enumerate(_AUDIO_REFERENCE_ROLES, start=1)
                ],
            ],
            outputs=[
                H3_AUDIO_REFERENCE_PACK.Output(display_name="三路参考声音"),
                io.String.Output(display_name="可用声音引用清单"),
                io.Int.Output(display_name="有效参考声音数"),
            ],
        )

    @classmethod
    def execute(cls, enabled, audio_1=None, audio_2=None, audio_3=None):
        items = (audio_1, audio_2, audio_3)
        audios = tuple(item.get("audio") if isinstance(item, dict) else None for item in items)
        is_enabled = str(enabled) == "启用"
        slot_enabled = tuple(
            is_enabled and bool(item.get("enabled")) if isinstance(item, dict) else False
            for item in items
        )
        source_slots, compact_audios, source_to_token = compact_enabled_audio_references(audios, slot_enabled)
        active_slots = tuple(range(1, len(source_slots) + 1))
        aliases: dict[str, str] = {}
        token_to_role: dict[str, str] = {}
        source_filenames: dict[str, str] = {}
        bound_subject_aliases: dict[str, str] = {}
        raw_items: list[dict[str, Any]] = []
        used_aliases: set[str] = set()
        total_duration = 0.0
        for source_slot in source_slots:
            item = items[source_slot - 1]
            token = source_to_token[source_slot]
            # Automation workbenches may give the slot a shot-facing alias.
            # Public standalone workflows keep the stable numbered fallback.
            requested_alias = str(item.get("alias") or "").strip()
            alias = requested_alias if requested_alias.startswith("@") else (
                f"@{requested_alias}" if requested_alias else f"@参考声音{source_slot}"
            )
            base_alias = alias
            suffix = 2
            while alias in used_aliases:
                alias = f"{base_alias}_{suffix}"
                suffix += 1
            used_aliases.add(alias)
            aliases[alias] = token
            # 用途由上传节点给出；老工作流没有这个字段时才回落到槽位默认角色。
            if "role" in item:
                role = str(item.get("role") or "")
            else:
                role = _AUDIO_REFERENCE_ROLES[source_slot - 1]
            token_to_role[token] = role
            source_filenames[token] = str(item.get("filename") or "")
            duration_seconds = float(item.get("duration_seconds") or 0.0)
            if duration_seconds and not _MIN_REFERENCE_SECONDS <= duration_seconds <= _MAX_REFERENCE_SECONDS:
                raise ValueError(
                    f"{alias}时长为{duration_seconds:.2f}秒；H3要求每段为2到15秒"
                )
            total_duration += duration_seconds
            bound_alias = str(item.get("bound_subject_alias") or "").strip()
            if bound_alias:
                bound_subject_aliases[token] = bound_alias
            raw_items.append(
                {
                    "alias": requested_alias,
                    "filename": str(item.get("filename") or ""),
                    "role": role,
                    "bound_alias": bound_alias,
                    "slot": source_slot,
                    # 逐路保留标记一路透传到参考包（空串＝按角色自动推导）。
                    "retention": str(item.get("retention") or ""),
                }
            )
        if total_duration > _MAX_REFERENCE_TOTAL_SECONDS + 1e-6:
            raise ValueError(f"参考声音总时长不能超过15秒，当前为{total_duration:.2f}秒")
        pack = {
            "brand": BRAND,
            "schema": "h3sd-h3/reference-audio-pack-v1.0",
            "enabled": is_enabled,
            "ref_audios": build_audio_reference_dict(compact_audios),
            "active_slots": active_slots,
            "source_slots": source_slots,
            "source_slot_to_token": source_to_token,
            "alias_to_token": aliases,
            "token_to_role": token_to_role,
            "source_filenames": source_filenames,
            "bound_subject_aliases": bound_subject_aliases,
            "items": raw_items,
            "total_duration_seconds": total_duration,
        }
        lines = [
            f"槽位{source_slot} 启用｜{next(alias for alias, value in aliases.items() if value == source_to_token[source_slot])} "
            f"→ {source_to_token[source_slot]}（{token_to_role[source_to_token[source_slot]]}）"
            for source_slot in source_slots
        ]
        if is_enabled:
            summary = (
                "\n".join(lines)
                if lines
                else "总开关已启用，但没有同时选择并启用的音频；H3将根据提示词自行生成声音"
            )
            state = "启用"
        else:
            summary = "总开关已禁止；所有参考音频均已过滤，连线可以长期保留"
            state = "禁止"
        report = (
            f"{BRAND}\nH3参考音色：{state}\n"
            f"本次生效：{len(active_slots)} / {MAX_REFERENCE_AUDIO_COUNT}\n{summary}"
        )
        return io.NodeOutput(pack, report, len(active_slots))


class H3SDPictureMappingAudit(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        picture_inputs = [
            H3_REFERENCE_ITEM.Input(
                f"picture_{index}",
                display_name=f"{_REFERENCE_ALIASES[index - 1]}｜{role}",
                optional=True,
            )
            for index, role in enumerate(_ROLE_DEFAULTS, start=1)
        ]
        return io.Schema(
            node_id="H3SD_PictureMappingAudit",
            display_name=_display("PictureMappingAudit", "H3@参考图汇总（自动）"),
            category=CATEGORY,
            description=(
                "自动汇总九张 H3SD 上传参考图。每张图是否参与推理，直接在对应上传卡片上设置。"
                "启用项会自动连续编号，并从真实上传节点标题建立 @别名。"
            ),
            inputs=picture_inputs,
            outputs=[
                H3_REFERENCE_PACK.Output(display_name="参考图与@别名"),
                io.String.Output(display_name="可用@引用清单"),
                io.Int.Output(display_name="有效参考图数"),
            ],
            hidden=[io.Hidden.unique_id, io.Hidden.prompt, io.Hidden.extra_pnginfo],
        )

    @classmethod
    def execute(
        cls,
        picture_1=None,
        picture_2=None,
        picture_3=None,
        picture_4=None,
        picture_5=None,
        picture_6=None,
        picture_7=None,
        picture_8=None,
        picture_9=None,
    ):
        items = (
            picture_1,
            picture_2,
            picture_3,
            picture_4,
            picture_5,
            picture_6,
            picture_7,
            picture_8,
            picture_9,
        )
        images = tuple(
            item.get("image") if isinstance(item, dict) else None
            for item in items
        )
        enabled_states = tuple(
            bool(item.get("enabled")) if isinstance(item, dict) else False
            for item in items
        )
        source_slots, compact_images, source_to_token = compact_enabled_references(
            images,
            enabled_states,
        )
        active_slots = tuple(range(1, len(source_slots) + 1))
        automatic_prompt = " ".join(f"<Picture {slot}>" for slot in active_slots)
        audit = audit_picture_mapping(automatic_prompt, active_slots)
        if not audit.ok:
            raise ValueError(audit.render())
        reference_dict = build_reference_dict(compact_images)
        alias_to_token, source_nodes = _connected_upload_aliases(source_slots, cls.hidden)
        token_to_role = {
            source_to_token[source_slot]: _ROLE_DEFAULTS[source_slot - 1]
            for source_slot in source_slots
        }
        disabled_source_slots = tuple(
            index for index, state in enumerate(enabled_states, start=1) if not state
        )
        pack = {
            "brand": BRAND,
            "schema": "h3sd-h3/reference-pack-v0.2",
            "ref_images": reference_dict,
            "active_slots": active_slots,
            "source_slots": source_slots,
            "source_slot_to_token": source_to_token,
            "disabled_source_slots": disabled_source_slots,
            "alias_to_token": alias_to_token,
            "token_to_role": token_to_role,
            "source_nodes": source_nodes,
        }
        alias_lines = []
        for source_slot in source_slots:
            token = source_to_token[source_slot]
            alias = _short_upload_alias(
                source_nodes.get(token, ""),
                _REFERENCE_ALIASES[source_slot - 1],
            )
            alias_lines.append(
                f"槽位{source_slot} 启用｜{alias} → {token}（{token_to_role[token]}）"
            )
        disabled_text = "、".join(f"槽位{slot}" for slot in disabled_source_slots) or "无"
        report = (
            f"{BRAND}\nH3 @参考图管理：通过\n"
            f"本次启用：{len(active_slots)} 张\n"
            f"本次禁止：{disabled_text}\n"
            "可用@引用：\n" + "\n".join(alias_lines)
        )
        return io.NodeOutput(pack, report, len(active_slots))


class H3SDNineReferenceH3Director(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_NineReferenceH3Director",
            display_name=_display("NineReferenceH3Director", "九参考图导演器"),
            category=CATEGORY,
            description="在参考图和提示词审计通过后生成导演条件与连续音画底片。",
            inputs=[
                io.Clip.Input("clip", display_name="H3SD语言核心"),
                io.Vae.Input("video_vae", display_name="H3SD画面核心"),
                io.Vae.Input("audio_vae", display_name="H3SD声音核心"),
                H3_REFERENCE_PACK.Input("reference_pack", display_name="参考图与@别名"),
                io.String.Input("prompt", display_name="导演提示词", force_input=True),
                io.Int.Input("width", display_name="宽", force_input=True),
                io.Int.Input("height", display_name="高", force_input=True),
                io.Int.Input("length", display_name="视频帧数", force_input=True),
                io.String.Input("ref_image_size", display_name="参考图策略", force_input=True),
            ],
            outputs=[
                io.Conditioning.Output(display_name="导演条件"),
                io.Latent.Output(display_name="音画底片"),
                io.String.Output(display_name="导演器预检报告"),
            ],
        )

    @classmethod
    def execute(
        cls,
        clip,
        video_vae,
        audio_vae,
        reference_pack,
        prompt,
        width,
        height,
        length,
        ref_image_size,
    ):
        if reference_pack.get("schema") != "h3sd-h3/reference-pack-v0.2":
            raise ValueError("参考图包版本不正确，请重新连接 H3SD_H3@参考图管理 节点")
        audit = audit_picture_mapping(prompt, reference_pack["active_slots"])
        if not audit.ok:
            raise ValueError(audit.render())
        result = MiniMaxH3ReferenceToVideo.execute(
            clip=clip,
            vae=video_vae,
            audio_vae=audio_vae,
            prompt=prompt,
            width=width,
            height=height,
            length=length,
            ref_image_size=ref_image_size,
            ref_images=reference_pack["ref_images"],
        )
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/director-preflight-v0.1",
                "status": "passed",
                "width": int(width),
                "height": int(height),
                "frames": int(length),
                "duration_seconds": round(int(length) / 24, 3),
                "reference_count": len(reference_pack["active_slots"]),
                "picture_roles": reference_pack["token_to_role"],
                "upload_nodes": reference_pack["source_nodes"],
                "engine": "H3SD导演引擎",
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(result[0], result[1], report)


class H3SDLanguageCoreLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_LanguageCoreLoader",
            display_name=_display("LanguageCoreLoader", "语言理解核心"),
            category=CATEGORY,
            description="加载导演台内置的语言理解核心。公开画布不展示底层文件与实现路线。",
            inputs=[
                io.String.Input(
                    "model_name",
                    display_name="语言核心模型（留空＝自动）",
                    default="",
                    tooltip="留空则使用内置的H3语言核心；填写text_encoders目录里的文件名则改用该文件。",
                ),
            ],
            outputs=[io.Clip.Output(display_name="H3SD语言核心")],
        )

    @classmethod
    def execute(cls, model_name: str = ""):
        name = str(model_name or "").strip() or _H3SD_LANGUAGE_CORE
        core = comfy_nodes.CLIPLoader().load_clip(name, "minimax", "default")[0]
        return io.NodeOutput(core)


class H3SDVisionCoreLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_VisionCoreLoader",
            display_name=_display("VisionCoreLoader", "画面还原核心"),
            category=CATEGORY,
            description="加载导演台内置的画面还原核心。公开画布不展示底层文件与实现路线。",
            inputs=[
                io.String.Input(
                    "model_name",
                    display_name="画面还原核心（留空＝自动）",
                    default="",
                    tooltip="留空则使用内置的H3画面VAE；填写vae目录里的文件名则改用该文件。",
                ),
            ],
            outputs=[io.Vae.Output(display_name="H3SD画面核心")],
        )

    @classmethod
    def execute(cls, model_name: str = ""):
        name = str(model_name or "").strip() or _H3SD_VISION_CORE
        core = comfy_nodes.VAELoader().load_vae(name)[0]
        return io.NodeOutput(core)


class H3SDAudioCoreLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_AudioCoreLoader",
            display_name=_display("AudioCoreLoader", "声音还原核心"),
            category=CATEGORY,
            description="加载导演台内置的声音还原核心。公开画布不展示底层文件与实现路线。",
            inputs=[
                io.String.Input(
                    "model_name",
                    display_name="声音还原核心（留空＝自动）",
                    default="",
                    tooltip="留空则使用内置的H3声音VAE；填写vae目录里的文件名则改用该文件。",
                ),
            ],
            outputs=[io.Vae.Output(display_name="H3SD声音核心")],
        )

    @classmethod
    def execute(cls, model_name: str = ""):
        name = str(model_name or "").strip() or _H3SD_AUDIO_CORE
        core = comfy_nodes.VAELoader().load_vae(name)[0]
        return io.NodeOutput(core)


class H3SDH3GpuOptimizedModelLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_CoreEngineLoader",
            display_name=_display("CoreEngineLoader", "核心引擎自动适配"),
            category=CATEGORY,
            description=(
                "根据当前服务器自动选择合适的H3SD核心引擎。"
                "公开画布不展示底层模型、精度路线与加载方案。"
            ),
            inputs=[
                io.String.Input("gpu_profile", display_name="运行档位", force_input=True),
                io.String.Input(
                    "model_name",
                    display_name="主模型文件（留空＝自动）",
                    default="",
                    tooltip="留空按显卡自动选（5090 用 FP8，其它用 INT8 ConvRot）；填写 diffusion_models 里的文件名则强制使用该权重。",
                ),
            ],
            outputs=[
                io.Model.Output(display_name="H3SD核心引擎"),
                io.String.Output(display_name="H3SD适配报告"),
            ],
        )

    @classmethod
    def execute(cls, gpu_profile, model_name: str = ""):
        if torch.cuda.is_available():
            device_name = torch.cuda.get_device_name(0)
            total_vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1)
        else:
            device_name = "CUDA不可用"
            total_vram_gb = 0.0

        requested = str(gpu_profile)
        available_models = set(folder_paths.get_filename_list("diffusion_models"))
        selected_model, warnings = select_h3_gpu_model(
            requested, device_name, available_models, str(model_name or "")
        )

        load_started = time.perf_counter()
        model = comfy_nodes.UNETLoader().load_unet(selected_model, "default")[0]
        load_seconds = time.perf_counter() - load_started
        memory_strategy = select_runtime_memory_strategy(total_vram_gb)
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd/core-engine-v0.3",
                "requested_tier": requested,
                "device": device_name,
                "capacity_gb": total_vram_gb,
                "actual_model": selected_model,
                "quantization": _describe_quantization(selected_model),
                "load_seconds": round(load_seconds, 3),
                "memory_strategy": memory_strategy,
                "status": "H3SD核心引擎已就绪",
                "warnings": list(warnings),
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(model, report)


class H3SDH3Fl2vaGpuOptimizedModelLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ContinuationEngineLoader",
            display_name=_display("ContinuationEngineLoader", "续镜引擎自动适配"),
            category=CATEGORY,
            description=(
                "为抽帧续镜自动选择合适的H3SD连续镜头引擎。"
                "公开画布不展示底层模型、精度路线与加载方案。"
            ),
            inputs=[
                io.String.Input("gpu_profile", display_name="运行档位", force_input=True),
                io.String.Input(
                    "model_name",
                    display_name="主模型文件（留空＝自动）",
                    default="",
                    tooltip="留空按显卡自动选；填写 diffusion_models 里的文件名则强制使用该权重。",
                ),
            ],
            outputs=[
                io.Model.Output(display_name="H3SD续镜引擎"),
                io.String.Output(display_name="H3SD续镜适配报告"),
            ],
        )

    @classmethod
    def execute(cls, gpu_profile, model_name: str = ""):
        if torch.cuda.is_available():
            device_name = torch.cuda.get_device_name(0)
            total_vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1)
        else:
            device_name = "CUDA不可用"
            total_vram_gb = 0.0

        requested = str(gpu_profile)
        available_models = set(folder_paths.get_filename_list("diffusion_models"))
        selected_model, warnings = select_h3_fl2va_gpu_model(
            requested,
            device_name,
            available_models,
            str(model_name or ""),
        )
        load_started = time.perf_counter()
        model = comfy_nodes.UNETLoader().load_unet(selected_model, "default")[0]
        load_seconds = time.perf_counter() - load_started
        memory_strategy = select_runtime_memory_strategy(total_vram_gb)
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd/continuation-engine-v0.3",
                "requested_tier": requested,
                "device": device_name,
                "capacity_gb": total_vram_gb,
                "actual_model": selected_model,
                "quantization": _describe_quantization(selected_model),
                "load_seconds": round(load_seconds, 3),
                "memory_strategy": memory_strategy,
                "status": "H3SD续镜引擎已就绪",
                "warnings": list(warnings),
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(model, report)


class H3SDHighMotionFrameSelector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_HighMotionFrameSelector",
            display_name=_display("HighMotionFrameSelector", "高速运动三目标选帧"),
            category=CATEGORY,
            description=(
                "从上一段H3视频的无损解码帧中抽取候选帧，结合清晰度、曝光、运动量和前后运动连续性，"
                "分别给出最稳定帧、最适合续动作帧和最接近原始尾帧；也可按候选序号手动选择。"
            ),
            inputs=[
                io.Image.Input("images", display_name="上一段视频帧"),
                io.Combo.Input(
                    "selection_mode",
                    display_name="选帧方式",
                    options=list(FRAME_SELECTION_MODES),
                    default=FRAME_SELECTION_MODES[0],
                ),
                io.Combo.Input(
                    "search_region",
                    display_name="抽帧范围",
                    options=list(FRAME_SEARCH_REGIONS),
                    default=FRAME_SEARCH_REGIONS[0],
                ),
                io.Int.Input("candidate_count", display_name="候选帧数量", default=8, min=1, max=16),
                io.Int.Input(
                    "manual_candidate",
                    display_name="手动候选序号（从1开始）",
                    default=1,
                    min=1,
                    max=16,
                ),
                io.Int.Input(
                    "avoid_tail_frames",
                    display_name="避开结尾帧数",
                    default=2,
                    min=0,
                    max=24,
                ),
            ],
            outputs=[
                io.Image.Output(display_name="选中的承接帧"),
                io.Image.Output(display_name="候选清晰帧（按时间排序）"),
                io.Int.Output(display_name="原视频帧号（从1开始）"),
                io.String.Output(display_name="抽帧质检报告"),
                io.Image.Output(display_name="最稳定帧"),
                io.Image.Output(display_name="最适合续动作帧"),
                io.Image.Output(display_name="最接近原始尾帧"),
                io.Image.Output(display_name="三类推荐帧（稳定/续动作/近尾帧）"),
            ],
        )

    @staticmethod
    def _quality_scores(candidate_frames: torch.Tensor) -> list[float]:
        with torch.no_grad():
            rgb = candidate_frames[..., :3].float().movedim(-1, 1)
            gray = rgb[:, 0] * 0.299 + rgb[:, 1] * 0.587 + rgb[:, 2] * 0.114
            height, width = gray.shape[-2:]
            longest = max(height, width)
            if longest > 512:
                scale = 512 / longest
                gray = F.interpolate(
                    gray.unsqueeze(1),
                    size=(max(32, round(height * scale)), max(32, round(width * scale))),
                    mode="bilinear",
                    align_corners=False,
                ).squeeze(1)
            kernel = gray.new_tensor(
                [[0.0, 1.0, 0.0], [1.0, -4.0, 1.0], [0.0, 1.0, 0.0]]
            ).view(1, 1, 3, 3)
            laplacian = F.conv2d(gray.unsqueeze(1), kernel, padding=1).squeeze(1)
            sharpness = laplacian.flatten(1).var(dim=1, unbiased=False)
            contrast = gray.flatten(1).std(dim=1, unbiased=False)
            clipped = ((gray < 0.02) | (gray > 0.98)).float().flatten(1).mean(dim=1)
            score = torch.log1p(sharpness * 1000.0) + contrast * 2.0 - clipped * 2.5
            return [float(value) for value in score.detach().cpu().tolist()]

    @staticmethod
    def _temporal_scores(images: torch.Tensor, indices: tuple[int, ...]) -> tuple[list[float], list[float]]:
        """Estimate motion energy and temporal continuity around each candidate."""

        with torch.no_grad():
            rgb = images[..., :3].float().movedim(-1, 1)
            gray = rgb[:, 0] * 0.299 + rgb[:, 1] * 0.587 + rgb[:, 2] * 0.114
            height, width = gray.shape[-2:]
            longest = max(height, width)
            if longest > 256:
                scale = 256 / longest
                gray = F.interpolate(
                    gray.unsqueeze(1),
                    size=(max(32, round(height * scale)), max(32, round(width * scale))),
                    mode="bilinear",
                    align_corners=False,
                ).squeeze(1)

            last = int(gray.shape[0]) - 1
            gap = 2
            motion_scores: list[float] = []
            continuity_scores: list[float] = []
            for raw_index in indices:
                index = int(raw_index)
                before = max(0, index - gap)
                after = min(last, index + gap)
                before_motion = float((gray[index] - gray[before]).abs().mean().item())
                after_motion = float((gray[after] - gray[index]).abs().mean().item())
                motion = (before_motion + after_motion) / 2.0
                if before == index or after == index:
                    continuity = 0.0
                else:
                    continuity = 1.0 - abs(before_motion - after_motion) / (
                        before_motion + after_motion + 1e-8
                    )
                motion_scores.append(motion)
                continuity_scores.append(max(0.0, min(1.0, continuity)))
            return motion_scores, continuity_scores

    @classmethod
    def execute(
        cls,
        images,
        selection_mode,
        search_region,
        candidate_count,
        manual_candidate,
        avoid_tail_frames,
    ):
        if not isinstance(images, torch.Tensor) or images.ndim != 4 or images.shape[0] < 1:
            raise ValueError("上一段视频帧必须是 [帧数, 高, 宽, 通道] 的IMAGE批次")

        indices = build_frame_candidate_indices(
            int(images.shape[0]),
            str(search_region),
            int(candidate_count),
            int(avoid_tail_frames),
        )
        candidate_frames = images[list(indices)]
        scores = cls._quality_scores(candidate_frames)
        motion_scores, continuity_scores = cls._temporal_scores(images, indices)
        stable_position, action_position, tail_position = select_frame_objectives(
            indices, scores, motion_scores, continuity_scores
        )
        mode = str(selection_mode)
        if mode == "自动：最适合续动作（推荐）":
            selected_position = action_position
        elif mode == "自动：最稳定帧":
            selected_position = stable_position
        elif mode == "自动：最接近原始尾帧":
            selected_position = tail_position
        else:
            selected_position, _ = select_frame_candidate(
                indices,
                scores,
                mode,
                int(manual_candidate),
            )
        selected_index = int(indices[selected_position])
        selected_frame = images[selected_index : selected_index + 1]
        stable_frame = images[indices[stable_position] : indices[stable_position] + 1]
        action_frame = images[indices[action_position] : indices[action_position] + 1]
        tail_frame = images[indices[tail_position] : indices[tail_position] + 1]
        recommended_frames = torch.cat((stable_frame, action_frame, tail_frame), dim=0)
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/high-motion-frame-selector-v0.2",
                "source_frame_count": int(images.shape[0]),
                "selection_mode": str(selection_mode),
                "search_region": str(search_region),
                "avoid_tail_frames": int(avoid_tail_frames),
                "selected_candidate": selected_position + 1,
                "selected_source_frame": selected_index + 1,
                "recommendations": {
                    "most_stable": indices[stable_position] + 1,
                    "best_for_action_continuation": indices[action_position] + 1,
                    "closest_to_original_tail": indices[tail_position] + 1,
                },
                "candidates": [
                    {
                        "candidate": position + 1,
                        "source_frame": frame_index + 1,
                        "quality_score": round(scores[position], 6),
                        "motion_score": round(motion_scores[position], 6),
                        "temporal_continuity": round(continuity_scores[position], 6),
                    }
                    for position, frame_index in enumerate(indices)
                ],
                "note": (
                    "三类推荐基于无依赖的画质与时间连续性评估；人脸完整、肢体和兵器语义检查"
                    "需要另接视觉质检模型，本节点不会伪装成已完成语义识别。"
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(
            selected_frame,
            candidate_frames,
            selected_index + 1,
            report,
            stable_frame,
            action_frame,
            tail_frame,
            recommended_frames,
        )


class H3SDH3ContinuityOpeningLock(io.ComfyNode):
    """Guarantee that a real continuation starts on its selected source frame."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3ContinuityOpeningLock",
            display_name=_display("H3ContinuityOpeningLock", "连续镜头首帧锁定"),
            category=CATEGORY,
            description="锁定上一镜选中画面为新镜头第0帧，并用短过渡平滑进入生成画面。",
            inputs=[
                io.Image.Input("images", display_name="生成画面"),
                io.Image.Input("continuity_frame", display_name="真实承接帧"),
                io.Int.Input("blend_frames", display_name="平滑帧数", default=6, min=1, max=24),
            ],
            outputs=[io.Image.Output(display_name="真实连续画面")],
        )

    @classmethod
    def execute(cls, images, continuity_frame, blend_frames=6):
        if not isinstance(images, torch.Tensor) or images.ndim != 4 or images.shape[0] < 1:
            raise ValueError("生成画面必须是 [帧数, 高, 宽, 通道] 的IMAGE批次")
        if (
            not isinstance(continuity_frame, torch.Tensor)
            or continuity_frame.ndim != 4
            or continuity_frame.shape[0] < 1
        ):
            raise ValueError("真实承接帧必须是 [帧数, 高, 宽, 通道] 的IMAGE批次")

        # A future motion-guide implementation may provide a short clip.  Its
        # last frame is the exact cut boundary; today's selector provides one.
        anchor = continuity_frame[-1:].to(device=images.device, dtype=images.dtype)
        if anchor.shape[-1] != images.shape[-1]:
            anchor = anchor[..., : images.shape[-1]]
        if anchor.shape[1:3] != images.shape[1:3]:
            anchor = F.interpolate(
                anchor.movedim(-1, 1),
                size=(int(images.shape[1]), int(images.shape[2])),
                mode="bicubic",
                align_corners=False,
            ).movedim(1, -1)
        anchor = anchor.clamp(0.0, 1.0)

        output = images.clone()
        span = min(max(1, int(blend_frames)), int(output.shape[0]))
        if span == 1:
            output[0:1] = anchor
            return io.NodeOutput(output)

        weights = torch.linspace(
            0.0,
            1.0,
            span,
            device=output.device,
            dtype=output.dtype,
        )
        # Smoothstep avoids a visible speed change at either side of the
        # six-frame transition while preserving an exact first frame.
        weights = (weights * weights * (3.0 - 2.0 * weights)).view(span, 1, 1, 1)
        output[:span] = anchor * (1.0 - weights) + output[:span] * weights
        output[0:1] = anchor
        return io.NodeOutput(output.clamp(0.0, 1.0))


class H3SDH3HighMotionContinuationPrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3HighMotionContinuationPrompt",
            display_name=_display("H3HighMotionContinuationPrompt", "高速运动续镜导演"),
            category=CATEGORY,
            description=(
                "把抽出的真实视频帧作为续镜首帧，编排下一段高速追逐、飞行、穿梭或交锋动作。"
                "高速自由运镜不会被固定成跟拍。"
            ),
            inputs=[
                io.String.Input("frame_report", display_name="承接帧质检报告", force_input=True),
                io.Combo.Input(
                    "motion_type",
                    display_name="高速运动类型",
                    options=list(HIGH_MOTION_TYPES),
                    default=HIGH_MOTION_TYPES[0],
                ),
                io.String.Input(
                    "next_action",
                    display_name="下一段动作",
                    multiline=True,
                    default="主体沿原有运动方向继续高速穿越空间，完成一次明确的加速、变向、避障与收势。",
                ),
                io.Combo.Input(
                    "camera_path",
                    display_name="高速运镜路径",
                    options=list(HIGH_MOTION_CAMERA_PATHS),
                    default=HIGH_MOTION_CAMERA_PATHS[0],
                ),
                io.Combo.Input(
                    "motion_rhythm",
                    display_name="速度节奏",
                    options=list(HIGH_MOTION_RHYTHMS),
                    default=HIGH_MOTION_RHYTHMS[0],
                ),
                io.Combo.Input(
                    "continuity_lock",
                    display_name="连续性锁定",
                    options=list(HIGH_MOTION_CONTINUITY),
                    default=HIGH_MOTION_CONTINUITY[0],
                ),
                io.String.Input(
                    "sound_direction",
                    display_name="声音与环境声",
                    multiline=True,
                    default="高速风压、破空声与动作冲击声严格跟随画面，空间远近和速度变化自然。",
                ),
                io.String.Input(
                    "custom_prompt",
                    display_name="自由补充（可空）",
                    multiline=True,
                    default="",
                ),
                io.Combo.Input(
                    "duration_mode",
                    display_name="续镜时长模式",
                    options=list(CONTINUATION_DURATION_MODES),
                    default="快速运镜（0.8秒）",
                ),
                io.Float.Input(
                    "custom_duration_seconds",
                    display_name="自定义续镜时长（秒）",
                    default=0.8,
                    min=0.1,
                    max=10.0,
                    step=0.1,
                ),
            ],
            outputs=[
                io.String.Output(display_name="H3SD续镜提示词"),
                io.String.Output(display_name="续镜导演报告"),
                io.Int.Output(display_name="续镜H3帧数"),
                io.Float.Output(display_name="续镜实际秒数"),
                io.Float.Output(display_name="目标动作秒数"),
            ],
        )

    @classmethod
    def execute(
        cls,
        frame_report,
        motion_type,
        next_action,
        camera_path,
        motion_rhythm,
        continuity_lock,
        sound_direction,
        custom_prompt,
        duration_mode,
        custom_duration_seconds,
    ):
        requested_seconds, frame_count, _h3_seconds, _delivery_frames, delivery_seconds = resolve_continuation_duration(
            duration_mode,
            custom_duration_seconds,
        )
        prompt, report = build_high_motion_continuation_prompt(
            next_action=next_action,
            motion_type=motion_type,
            camera_path=camera_path,
            motion_rhythm=motion_rhythm,
            continuity_lock=continuity_lock,
            sound_direction=sound_direction,
            custom_prompt=custom_prompt,
            duration_mode=duration_mode,
            custom_duration_seconds=custom_duration_seconds,
        )
        report = f"{report}\n承接帧质检：已连接"
        return io.NodeOutput(prompt, report, frame_count, delivery_seconds, requested_seconds)


class H3SDContinuationShotCard(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ContinuationShotCard",
            display_name=_display("ContinuationShotCard", "续镜镜头卡"),
            category=CATEGORY,
            description="使用H3对齐后的真实续镜时长命名输出，避免0.1-10秒续镜仍被误写成5秒。",
            inputs=[
                io.String.Input("project", display_name="项目名称", default="H3高速续镜"),
                io.Int.Input("episode", display_name="集", default=1, min=1, max=9999),
                io.Int.Input("scene", display_name="场", default=1, min=1, max=9999),
                io.Int.Input("shot", display_name="镜", default=2, min=1, max=9999),
                io.Int.Input("take", display_name="Take", default=1, min=1, max=999),
                io.Float.Input("actual_seconds", display_name="续镜实际秒数", force_input=True),
                io.Int.Input("steps", display_name="采样步数", force_input=True),
            ],
            outputs=[
                io.String.Output(display_name="镜头ID"),
                io.String.Output(display_name="输出前缀"),
                io.String.Output(display_name="续镜项目报告"),
            ],
        )

    @classmethod
    def execute(cls, project, episode, scene, shot, take, actual_seconds, steps):
        duration = round(float(actual_seconds), 3)
        if duration <= 0:
            raise ValueError("续镜实际秒数必须大于0")
        shot_id = f"SH{int(shot):04d}"
        prefix = build_output_prefix(
            project=project,
            shot=shot,
            duration_seconds=duration,
            steps=steps,
            take=take,
        )
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/continuation-shot-v0.1",
                "project": str(project),
                "shot_id": shot_id,
                "take": int(take),
                "actual_seconds": duration,
                "steps": int(steps),
                "output_prefix": prefix,
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(shot_id, prefix, report)


def _trim_h3_audio_video_duration(images, audio, target_seconds, *, minimum, maximum, label):
    requested = float(target_seconds)
    if not math.isfinite(requested) or not minimum <= requested <= maximum:
        raise ValueError(f"{label}必须位于{minimum:g}到{maximum:g}秒之间")
    keep_frames = max(1, math.ceil(requested * 24))
    available_frames = int(images.shape[0])
    if available_frames < keep_frames:
        raise ValueError(
            f"画面只有{available_frames}帧，无法裁切到目标{keep_frames}帧"
        )
    trimmed_images = images[:keep_frames]

    if audio is None:
        # 静音成片：没有音轨可裁切，直接放行（画面照常裁到目标时长）。
        return trimmed_images, None, {
            "requested_seconds": round(requested, 6),
            "delivered_frames": keep_frames,
            "delivered_seconds": round(keep_frames / 24, 6),
            "fps": 24,
            "audio_samples": 0,
            "muted": True,
        }
    if not isinstance(audio, dict) or "waveform" not in audio or "sample_rate" not in audio:
        raise ValueError("声音格式无效，无法同步裁切")
    sample_rate = int(audio["sample_rate"])
    waveform = audio["waveform"]
    keep_samples = max(1, math.ceil((keep_frames / 24) * sample_rate))
    available_samples = int(waveform.shape[-1])
    # 声音比目标画面短：**补静音**，不要把整轮拖垮。
    # 这一镜是按用户设定的目标时长出片的，画面不能因此变短；
    # 声音缺的那一截补静音即可，和「无音轨→静音成片」是同一套降级口径。
    # 以前这里直接 raise：一镜的声音差 0.1 秒，整轮批量生成就全断了
    # （实机：第 2 镜 3 秒目标、声音短了一点 → ValueError → 本镜进度条停在 85%，
    #   总进度被报错清零，第 2 镜连成片都没落盘）。
    padded_samples = max(0, keep_samples - available_samples)
    if padded_samples:
        pad_shape = list(waveform.shape)
        pad_shape[-1] = padded_samples
        waveform = torch.cat([waveform, waveform.new_zeros(pad_shape)], dim=-1)
    trimmed_audio = dict(audio)
    trimmed_audio["waveform"] = waveform[..., :keep_samples]
    return trimmed_images, trimmed_audio, {
        "requested_seconds": round(requested, 6),
        "delivered_frames": keep_frames,
        "delivered_seconds": round(keep_frames / 24, 6),
        "fps": 24,
        "audio_samples": keep_samples,
        # 报告里写清楚声音原本多长、补了多少静音，别让「补出来的静音」没账可查。
        "audio_source_samples": available_samples,
        "padded_samples": padded_samples,
    }


class H3SDContinuationDurationTrim(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ContinuationDurationTrim",
            display_name=_display("ContinuationDurationTrim", "续镜时长裁切"),
            category=CATEGORY,
            description="H3先按合法帧网格生成，再把画面和声音同步裁切到0.1-10秒的用户目标时长。",
            inputs=[
                io.Image.Input("images", display_name="续镜画面"),
                io.Audio.Input("audio", display_name="续镜声音"),
                io.Float.Input("target_seconds", display_name="目标动作秒数", force_input=True),
            ],
            outputs=[
                io.Image.Output(display_name="裁切后画面"),
                io.Audio.Output(display_name="裁切后声音"),
                io.String.Output(display_name="时长裁切报告"),
            ],
        )

    @classmethod
    def execute(cls, images, audio, target_seconds):
        trimmed_images, trimmed_audio, payload = _trim_h3_audio_video_duration(
            images,
            audio,
            target_seconds,
            minimum=0.1,
            maximum=10.0,
            label="续镜目标时长",
        )
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/continuation-trim-v0.1",
                **payload,
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(trimmed_images, trimmed_audio, report)


class H3SDH3DurationTrim(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3DurationTrim",
            display_name=_display("H3DurationTrim", "H3自由时长音画裁切"),
            category=CATEGORY,
            description=(
                "允许2-15秒任意目标时长；H3先按17k+5合法帧网格生成，"
                "再以24fps把画面和声音同步裁切到不短于用户目标的最小整帧时长。"
            ),
            inputs=[
                io.Image.Input("images", display_name="H3生成画面"),
                io.Audio.Input("audio", display_name="H3生成声音", optional=True),
                io.Float.Input(
                    "target_seconds", display_name="目标镜头秒数", force_input=True,
                    min=2.0, max=15.0, step=0.1,
                ),
                io.String.Input("generation_report", display_name="生成报告", force_input=True),
            ],
            outputs=[
                io.Image.Output(display_name="交付画面"),
                io.Audio.Output(display_name="交付声音"),
                io.String.Output(display_name="自由时长报告"),
            ],
        )

    @classmethod
    def execute(cls, images, audio, target_seconds, generation_report):
        trimmed_images, trimmed_audio, payload = _trim_h3_audio_video_duration(
            images,
            audio,
            target_seconds,
            minimum=2.0,
            maximum=15.0,
            label="镜头目标时长",
        )
        try:
            generation = json.loads(str(generation_report or ""))
        except (TypeError, ValueError):
            generation = {"raw": str(generation_report or "")}
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd-h3/duration-trim-v1.1",
                "h3_frame_rule": "17k+5",
                "policy": "ceil_to_24fps_then_trim_audio_and_video",
                # 链路阶段：前端据此显示「正在落盘/裁切」。
                "stage": "裁切",
                "generation": generation,
                **payload,
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(trimmed_images, trimmed_audio, report)


class H3SDContinuationDirector(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ContinuationDirector",
            display_name=_display("ContinuationDirector", "连续镜头导演器"),
            category=CATEGORY,
            description="把选中的承接帧作为下一段真实起始画面，生成连续镜头条件。",
            inputs=[
                io.Clip.Input("clip", display_name="H3SD语言核心"),
                io.Vae.Input("vae", display_name="H3SD画面核心"),
                io.String.Input("prompt", display_name="续镜导演提示词", multiline=True),
                io.Int.Input("width", display_name="画面宽度", force_input=True),
                io.Int.Input("height", display_name="画面高度", force_input=True),
                io.Int.Input("length", display_name="视频帧数", force_input=True),
                io.Image.Input("first_frame", display_name="承接首帧"),
                io.Image.Input("last_frame", display_name="结束画面", optional=True),
            ],
            outputs=[
                io.Conditioning.Output(display_name="连续镜头条件"),
                io.Latent.Output(display_name="连续镜头底片"),
            ],
        )

    @classmethod
    def execute(
        cls,
        clip,
        vae,
        prompt,
        width,
        height,
        length,
        first_frame,
        last_frame=None,
    ):
        return MiniMaxH3ImageToVideo.execute(
            clip=clip,
            vae=vae,
            prompt=str(prompt),
            width=int(width),
            height=int(height),
            length=int(length),
            first_frame=first_frame,
            last_frame=last_frame,
        )


class H3SDH3ContinuationSaveGate(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_ContinuationSaveGate",
            display_name=_display("ContinuationSaveGate", "下一段生成开关与保存"),
            category=CATEGORY,
            description=(
                "默认禁止时不请求懒加载的视频输入，因此不会执行第二段续镜。"
                "看完候选帧并选定序号后切换为启用，才生成并保存下一段。"
            ),
            inputs=[
                io.Combo.Input(
                    "continuation_state",
                    display_name="下一段生成",
                    options=["禁止", "启用"],
                    default="禁止",
                ),
                io.Video.Input("video", display_name="第二段视频", lazy=True, optional=True),
                io.String.Input(
                    "filename_prefix",
                    display_name="第二段输出前缀",
                    default=f"{OUTPUT_ROOT}/H3高速运动连续镜头/第二段续镜",
                ),
            ],
            is_output_node=True,
            outputs=[io.Video.Output("video")],
        )

    @classmethod
    def check_lazy_status(cls, continuation_state, video=None, **_kwargs):
        if str(continuation_state) == "启用" and video is None:
            return ["video"]
        return []

    @classmethod
    def execute(cls, continuation_state, filename_prefix, video=None):
        state = str(continuation_state)
        if state == "禁止":
            return io.NodeOutput(None)
        if state != "启用":
            raise ValueError(f"不支持的下一段生成状态：{state}")
        if video is None:
            raise ValueError("下一段生成已启用，但没有连接第二段视频")
        result, _preview = _save_video_with_context(
            cls,
            video=video,
            filename_prefix=str(filename_prefix),
            format="auto",
            codec={"codec": "auto"},
        )
        return result


class H3SDH3SageAttentionAccelerator(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_RenderAccelerator",
            display_name=_display("RenderAccelerator", "流光渲染加速"),
            category=CATEGORY,
            description=(
                "只为当前导演台启用H3SD渲染加速，不修改其他工作流。"
                "自动模式会根据服务器环境安全适配。"
            ),
            inputs=[
                io.Model.Input("model", display_name="H3SD核心引擎"),
                io.Combo.Input(
                    "sage_attention",
                    display_name="加速模式",
                    options=["自动（推荐）", "启用", "禁止"],
                    default="自动（推荐）",
                ),
            ],
            outputs=[
                io.Model.Output(display_name="H3SD加速引擎"),
                io.String.Output(display_name="H3SD加速报告"),
            ],
        )

    @classmethod
    def execute(cls, model, sage_attention):
        requested = str(sage_attention)
        if requested not in {"自动（推荐）", "启用", "禁止"}:
            raise ValueError(f"不支持的H3SD加速模式：{requested}")

        report = {
            "brand": BRAND,
            "schema": "h3sd/render-accelerator-v0.2",
            "mode": requested,
            "scope": "current_h3sd_engine_only",
            "quality_policy": "保持所选分辨率、帧数、步数和声音输出",
            "status": "兼容模式",
            "backend": "pytorch",
        }

        if requested == "禁止":
            report["status"] = "用户已禁止H3SD渲染加速"
            return io.NodeOutput(model, json.dumps(report, ensure_ascii=False, indent=2))

        if not torch.cuda.is_available():
            message = "当前服务器不支持H3SD渲染加速"
            if requested == "启用":
                raise RuntimeError(message)
            report["fallback"] = message
            return io.NodeOutput(model, json.dumps(report, ensure_ascii=False, indent=2))

        try:
            sage_module = importlib.import_module("sageattention")
            sageattn = getattr(sage_module, "sageattn")
        except Exception as exc:
            message = "H3SD渲染加速组件尚未就绪，请联系镜像维护者更新环境"
            if requested == "启用":
                raise RuntimeError(message) from exc
            report["fallback"] = message
            return io.NodeOutput(model, json.dumps(report, ensure_ascii=False, indent=2))

        # ComfyUI's per-model attention override is safer than changing the
        # process-wide attention backend.  The core Sage implementation already
        # falls back to PyTorch for unsupported dtypes, masks or kernels.
        from comfy.ldm.modules import attention as comfy_attention

        comfy_attention.sageattn = sageattn
        comfy_attention.SAGE_ATTENTION_IS_AVAILABLE = True
        try:
            comfy_attention.SAGE_ATTENTION_SUPPORTS_MASK = (
                "attn_mask" in inspect.signature(sageattn).parameters
            )
        except (TypeError, ValueError):
            comfy_attention.SAGE_ATTENTION_SUPPORTS_MASK = False

        model_clone = model.clone()

        stats = {
            "backend": "sageattention",
            "calls": 0,
            "fallbacks": 0,
            "fallback_reasons": [],
        }

        def attention_override(_original_attention, *args, **kwargs):
            stats["calls"] += 1
            try:
                return comfy_attention.attention_sage.__wrapped__(*args, **kwargs)
            except Exception as exc:
                stats["fallbacks"] += 1
                reasons = stats["fallback_reasons"]
                reason = f"{type(exc).__name__}: {exc}"
                if reason not in reasons and len(reasons) < 3:
                    reasons.append(reason[:240])
                return _original_attention(*args, **kwargs)

        transformer_options = model_clone.model_options.setdefault("transformer_options", {})
        transformer_options["optimized_attention_override"] = attention_override
        model_clone.model_options["h3sd_runtime_stats"] = stats

        report.update(
            {
                "status": "H3SD渲染加速已启用",
                "backend": "sageattention",
                "runtime_counters": stats,
            }
        )
        return io.NodeOutput(model_clone, json.dumps(report, ensure_ascii=False, indent=2))


class H3SDDirectorGuide(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_DirectorGuide",
            display_name=_display("DirectorGuide", "镜头引导"),
            category=CATEGORY,
            inputs=[
                io.Model.Input("engine", display_name="H3SD加速引擎"),
                io.Conditioning.Input("director_condition", display_name="导演条件"),
            ],
            outputs=[io.Guider.Output(display_name="H3SD镜头引导")],
        )

    @classmethod
    def execute(cls, engine, director_condition):
        return BasicGuider.execute(model=engine, conditioning=director_condition)


class H3SDRenderKernel(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_RenderKernel",
            display_name=_display("RenderKernel", "渲染核心"),
            category=CATEGORY,
            description="调用导演台内置的高质量渲染核心，公开画布不展示底层算法名称。",
            outputs=[io.Sampler.Output(display_name="H3SD渲染核心")],
        )

    @classmethod
    def execute(cls):
        return KSamplerSelect.execute("res_multistep")


class _AudioZeroNoise:
    """对口型专用：把音频那一路的初始噪声清零。

    H3 的音频不是「一次性条件」，而是每采样一步由 denoise_mask 混回干净
    latent 的（``KSamplerX0Inpaint``：``x*mask + inpaint(...)*(1-mask)``，
    inpaint 走基类 ``noise_scaling``＝latent + noise*sigma）。所以 sigma 越大，
    混进来的噪声越多。4 步蒸馏时前几步 sigma 接近满值，原声几乎被噪声盖住，
    模型看不到口型，只能按文本自由表演——注入明明成功，画面却不对嘴。

    把音频一路的初始噪声清零后，音频每步都是「原声 + 0」，模型从第一步就能
    读到它。画面那一路不动，仍然由种子决定。
    """

    def __init__(self, inner):
        self.inner = inner
        self.seed = getattr(inner, "seed", 0)

    def generate_noise(self, latent):
        import comfy.nested_tensor

        noise = self.inner.generate_noise(latent)
        if getattr(noise, "is_nested", False):
            streams = noise.unbind()
            if len(streams) > 1:
                return comfy.nested_tensor.NestedTensor(
                    [streams[0], torch.zeros_like(streams[1])] + list(streams[2:])
                )
        return noise

    def __getattr__(self, name):
        return getattr(self.inner, name)


def _is_lip_sync_film(source_film) -> bool:
    """底片的音频掩膜整条为零＝对口型已钉入（画面掩膜仍有 1）。"""
    if not isinstance(source_film, dict):
        return False
    mask = source_film.get("noise_mask")
    if mask is None or not getattr(mask, "is_nested", False):
        return False
    streams = mask.unbind()
    if len(streams) < 2:
        return False
    try:
        video_max = float(streams[0].float().abs().max())
        audio_max = float(streams[1].float().abs().max())
    except Exception:
        return False
    return video_max > 0.0 and audio_max == 0.0


class H3SDJointRenderer(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_JointRenderer",
            display_name=_display("JointRenderer", "音画联合渲染"),
            category=CATEGORY,
            inputs=[
                io.Noise.Input("random_source", display_name="镜头种子"),
                io.Guider.Input("director_guide", display_name="H3SD镜头引导"),
                io.Sampler.Input("render_core", display_name="H3SD渲染核心"),
                io.Sigmas.Input("render_plan", display_name="H3SD渲染计划"),
                io.Latent.Input("source_film", display_name="音画底片"),
            ],
            outputs=[
                io.Latent.Output(display_name="成片底片"),
                io.Latent.Output(display_name="净化底片"),
            ],
        )

    @classmethod
    def execute(cls, random_source, director_guide, render_core, render_plan, source_film):
        noise = random_source
        # 对口型：音频一路从零噪声起手，别让 sigma 把原声盖成噪声（见 _AudioZeroNoise）。
        if _is_lip_sync_film(source_film):
            noise = _AudioZeroNoise(random_source)
        return SamplerCustomAdvanced.execute(
            noise=noise,
            guider=director_guide,
            sampler=render_core,
            sigmas=render_plan,
            latent_image=source_film,
        )


class H3SDVisionRestorer(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_VisionRestorer",
            display_name=_display("VisionRestorer", "画面还原"),
            category=CATEGORY,
            inputs=[
                io.Latent.Input("finished_film", display_name="成片底片"),
                io.Vae.Input("vision_core", display_name="H3SD画面核心"),
            ],
            outputs=[io.Image.Output(display_name="还原画面")],
        )

    @classmethod
    def execute(cls, finished_film, vision_core):
        return io.NodeOutput(comfy_nodes.VAEDecode().decode(vision_core, finished_film)[0])


class H3SDAudioRestorer(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_AudioRestorer",
            display_name=_display("AudioRestorer", "声音还原"),
            category=CATEGORY,
            inputs=[
                io.Latent.Input("finished_film", display_name="成片底片"),
                io.Vae.Input("audio_core", display_name="H3SD声音核心"),
            ],
            outputs=[io.Audio.Output(display_name="还原声音")],
        )

    @classmethod
    def execute(cls, finished_film, audio_core):
        return VAEDecodeAudio.execute(vae=audio_core, samples=finished_film)


class H3SDH3QualityMasterExporter(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3QualityMasterExporter",
            display_name=_display("H3QualityMasterExporter", "高质量音画母版"),
            category=CATEGORY,
            description=(
                "以24fps、10bit画面和高质量重编码保存交付母版，"
                "避免默认低码率进一步放大H3画面中的软化和色带。"
            ),
            inputs=[
                io.Image.Input("images", display_name="原生还原画面"),
                io.Audio.Input("audio", display_name="原生还原声音", optional=True),
                io.String.Input(
                    "filename_prefix",
                    display_name="输出前缀",
                    default=f"{OUTPUT_ROOT}/H3原生高质量/镜头",
                ),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
            outputs=[io.Video.Output(display_name="高质量音画母版")],
        )

    @classmethod
    def execute(cls, images, audio, filename_prefix):
        video = CreateVideo.execute(images=images, audio=audio, fps=24.0, bit_depth=10)[0]
        # 落盘前二次校验：撞号就把 Take 顶上去，别让 ComfyUI 写成 _00001。
        prefix = _bump_take_if_taken(filename_prefix)
        result, preview_images = _save_video_with_context(
            cls,
            video=video,
            filename_prefix=prefix,
            format="mp4",
            codec={
                "codec": "h264",
                "encoding": {"encoding": "re-encode", "crf": 14.0},
            },
        )
        # 记账：工作台按镜号回填「本镜成片」，不依赖 executed 事件。
        _record_saved_output(preview_images, prefix, stage="落盘")
        return result


class H3SDVideoMasterSaver(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_VideoMasterSaver",
            display_name=_display("VideoMasterSaver", "视频母版保存"),
            category=CATEGORY,
            description="以高质量H.264低压缩方式保存已经完成的原生视频或超分视频。",
            inputs=[
                io.Video.Input("video", display_name="待保存视频"),
                io.String.Input(
                    "filename_prefix",
                    display_name="输出前缀",
                    default=f"{OUTPUT_ROOT}/视频母版/成片",
                ),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
            outputs=[io.Video.Output(display_name="视频母版")],
        )

    @classmethod
    def execute(cls, video, filename_prefix):
        result, _preview = _save_video_with_context(
            cls,
            video=video,
            filename_prefix=str(filename_prefix),
            format="mp4",
            codec={
                "codec": "h264",
                "encoding": {"encoding": "re-encode", "crf": 14.0},
            },
        )
        return result


class H3SDVideoUpload(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        input_dir = folder_paths.get_input_directory()
        os.makedirs(input_dir, exist_ok=True)
        files = [name for name in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, name))]
        files = folder_paths.filter_files_content_types(files, ["video"])
        return io.Schema(
            node_id="H3SD_VideoUpload",
            display_name=_display("VideoUpload", "上传待超分视频"),
            category=CATEGORY,
            description="上传H3原生视频或其他待修复视频；未选择时不会在加载工作流阶段报缺文件。",
            inputs=[
                io.Combo.Input(
                    "video",
                    display_name="上传待超分视频",
                    options=[_NO_VIDEO_SELECTED, *sorted(files)],
                    default=_NO_VIDEO_SELECTED,
                    upload=io.UploadType.video,
                )
            ],
            outputs=[io.Video.Output(display_name="待超分视频")],
        )

    @classmethod
    def execute(cls, video):
        if str(video) == _NO_VIDEO_SELECTED:
            raise ValueError("请先在 H3SD_上传待超分视频 节点中选择视频")
        return LoadVideo.execute(file=video)

    @classmethod
    def fingerprint_inputs(cls, video):
        if str(video) == _NO_VIDEO_SELECTED:
            return "empty"
        path = folder_paths.get_annotated_filepath(video)
        return os.path.getmtime(path)

    @classmethod
    def validate_inputs(cls, video):
        if str(video) == _NO_VIDEO_SELECTED:
            return True
        if not folder_paths.exists_annotated_filepath(video):
            return f"无效的视频文件：{video}"
        return True


class H3SDH3SamplingStrategy(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_RenderStrategy",
            display_name=_display("RenderStrategy", "成片渲染策略"),
            category=CATEGORY,
            description="按照导演台所选质量步数生成实际渲染计划，底层策略保持内置。",
            inputs=[
                io.Model.Input("model", display_name="H3SD核心引擎"),
                io.Int.Input("steps", display_name="生产档位步数", force_input=True),
            ],
            outputs=[
                io.Sigmas.Output(display_name="H3SD渲染计划"),
                io.String.Output(display_name="渲染策略报告"),
            ],
        )

    @classmethod
    def execute(cls, model, steps):
        if int(steps) not in {8, 10, 12, 15, 20}:
            raise ValueError("H3 专业导演台只接受 8、10、12、15、20 步")
        result = BasicScheduler.execute(
            model=model,
            scheduler="beta",
            steps=int(steps),
            denoise=1.0,
        )
        report = json.dumps(
            {
                "brand": BRAND,
                "schema": "h3sd/render-strategy-v0.2",
                "steps": int(steps),
                "status": "H3SD渲染计划已生成",
            },
            ensure_ascii=False,
            indent=2,
        )
        return io.NodeOutput(result[0], report)


class H3SDGenerationManifest(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_GenerationManifest",
            display_name=_display("GenerationManifest", "生成清单"),
            category=CATEGORY,
            description="汇总项目、提示词、生产档位、Picture 映射和 H3 预检信息，方便复现与交付。",
            inputs=[
                io.String.Input("shot_id", display_name="镜头ID", force_input=True),
                io.String.Input("output_prefix", display_name="输出前缀", force_input=True),
                io.String.Input("project_report", display_name="项目报告", force_input=True),
                io.String.Input("profile_report", display_name="档位报告", force_input=True),
                io.String.Input("prompt_report", display_name="提示词编排报告", force_input=True),
                io.String.Input("picture_report", display_name="Picture报告", force_input=True),
                io.String.Input("director_report", display_name="导演器报告", force_input=True),
                io.String.Input("sampling_report", display_name="渲染策略报告", force_input=True),
                io.String.Input("hardware_report", display_name="核心引擎报告", force_input=True),
                io.String.Input("attention_report", display_name="渲染加速报告", force_input=True),
            ],
            outputs=[io.String.Output(display_name="完整生成清单")],
        )

    @classmethod
    def execute(
        cls,
        shot_id,
        output_prefix,
        project_report,
        profile_report,
        prompt_report,
        picture_report,
        director_report,
        sampling_report,
        hardware_report,
        attention_report,
    ):
        manifest = {
            "brand": BRAND,
            "schema": "h3sd-h3/generation-manifest-v0.2",
            "shot_id": shot_id,
            "output_prefix": output_prefix,
            "project": project_report,
            "production_profile": profile_report,
            "prompt_builder": prompt_report,
            "picture_audit": picture_report,
            "h3_director": director_report,
            "sampling_strategy": sampling_report,
            "core_engine": hardware_report,
            "render_acceleration": attention_report,
        }
        return io.NodeOutput(json.dumps(manifest, ensure_ascii=False, indent=2))


NODE_CLASSES = [
    H3SDWorkflowGuide,
    H3SDH3ProductionProfile,
    H3SDProjectShotCard,
    H3SDH3DialogueAudioDirector,
    H3SDH3StoryboardPromptBuilder,
    H3SDReferenceImageUpload,
    H3SDReferenceAudioUpload,
    H3SDPictureMappingAudit,
    H3SDThreeReferenceAudioManager,
    H3SDNineReferenceH3Director,
    H3SDLanguageCoreLoader,
    H3SDVisionCoreLoader,
    H3SDAudioCoreLoader,
    H3SDH3GpuOptimizedModelLoader,
    H3SDH3Fl2vaGpuOptimizedModelLoader,
    H3SDH3SageAttentionAccelerator,
    H3SDDirectorGuide,
    H3SDRenderKernel,
    H3SDJointRenderer,
    H3SDVisionRestorer,
    H3SDAudioRestorer,
    H3SDH3QualityMasterExporter,
    H3SDVideoMasterSaver,
    H3SDVideoUpload,
    H3SDHighMotionFrameSelector,
    H3SDH3ContinuityOpeningLock,
    H3SDH3HighMotionContinuationPrompt,
    H3SDContinuationShotCard,
    H3SDContinuationDurationTrim,
    H3SDH3DurationTrim,
    H3SDContinuationDirector,
    H3SDH3ContinuationSaveGate,
    H3SDH3SamplingStrategy,
    H3SDGenerationManifest,
]
