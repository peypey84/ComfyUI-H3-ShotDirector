"""H3 镜导台的逐镜建图器。

本模块把 v2 状态翻译成一张真正可执行的 ComfyUI 展开图：

* 每个待生成镜头一条独立链路：参考素材 → 导演台 → 成片内核 → 生成器 → 时长裁切 → 母版；
* ``run_plan`` 决定哪些镜头真的参与本次运行，实现「单镜重生成」；
* 「衔接方式」决定是否把上一镜的尾帧注入当前镜，实现「上下镜衔接」。

建图本身不接触模型权重，只负责把参数落到节点连线上。
"""

from __future__ import annotations

import json
import os
import re
import secrets
from typing import Any, Mapping

from comfy_execution.graph_utils import GraphBuilder

from .control_desk_continuity import resolve_output_video_path
from .control_desk_dialogue import dialogue_context
from .control_desk_prompt import INPUT_STYLE_TO_MODE, build_director_inputs
from .control_desk_state import (
    CONTINUITY_SOURCE_CONTEXT,
    CONTINUITY_SOURCE_MANUAL,
    CONTINUITY_SOURCE_NONE,
    CONTINUITY_SOURCE_PREVIOUS,
    CONTINUITY_SOURCE_PREVIOUS_LAST,
    DEFAULT_CONTEXT_FRAMES,
    DEFAULT_CONTEXT_MODE,
    DEFAULT_CONTEXT_REDRAW,
    MIN_REFERENCE_SECONDS,
    UNLOAD_BETWEEN_SHOTS,
    resolve_control_desk_plan,
    resolve_shot_config,
    turbo_family as turbo_family_of,
)
from .core import (
    NATIVE_H3_SCHEDULERS,
    build_output_prefix,
    build_production_profile,
)
from .h3_reference_pack import ROLE_NONE_LABEL


try:
    from .brand import BRAND
except ImportError:  # direct pure-module tests
    from brand import BRAND  # type: ignore[no-redef]

#: 运行时成片内核使用的公开模式名（画布上显示中文，内部仍是 H3 代码）。
PUBLIC_MODE_LABELS = {
    "T2VA": "文生音视频",
    "I2VA": "首帧音视频",
    "FL2VA": "首尾帧音视频",
    "L2VA": "尾帧音视频",
    "Ref2VA": "多参音视频",
}

MODE_DIRECTORS = {
    "T2VA": "H3SD_H3T2VABalancedChineseDirector",
    "I2VA": "H3SD_H3I2VABalancedChineseDirector",
    "FL2VA": "H3SD_H3FL2VABalancedChineseDirector",
    "L2VA": "H3SD_H3L2VABalancedChineseDirector",
    "Ref2VA": "H3SD_H3Ref2VABalancedChineseDirector",
}

MODE_GENERATORS = {
    "T2VA": "H3SD_H3T2VABalancedGenerator",
    "I2VA": "H3SD_H3I2VABalancedGenerator",
    "FL2VA": "H3SD_H3FL2VABalancedGenerator",
    "L2VA": "H3SD_H3L2VABalancedGenerator",
    "Ref2VA": "H3SD_H3Ref2VABalancedGenerator",
}

#: 分镜的「创作方式」→ 导演台的「创作方式」已移到 ``control_desk_prompt``，
#: 这里保留同名导出，避免旧代码引用失效。


def _resolve_generation_plan(value: Any) -> str:
    """把界面上的生成策略翻译成 H3 调度器代码。"""

    selected = str(value or "")
    try:
        return NATIVE_H3_SCHEDULERS[selected]
    except KeyError as error:
        raise ValueError(f"总控台不支持的生成策略：{selected or '空'}") from error


def _resolve_seed(value: Any) -> int:
    """种子为负数表示「每次随机」。"""

    try:
        seed = int(value)
    except (TypeError, ValueError):
        seed = -1
    return seed if seed >= 0 else secrets.randbits(64)


def _next_take(project_name: str, shot_index: int) -> int:
    """扫描磁盘上这一镜已经用掉的 Take，返回下一个编号（第一个是 1）。

    同一镜重跑一次就多一个 Take，成片库据此排序并标出「重生成」。
    """

    from .control_desk_projects import project_output_dir

    try:
        directory = project_output_dir(project_name)
    except ValueError:
        return 1
    if not os.path.isdir(directory):
        return 1
    pattern = re.compile(rf"^SH{int(shot_index):04d}_Take(\d+)_")
    highest = 0
    try:
        for name in os.listdir(directory):
            match = pattern.match(name)
            if match:
                highest = max(highest, int(match.group(1)))
    except OSError:
        return 1
    return highest + 1


def _shot_prefix(project: Mapping[str, Any], index: int, profile: Any) -> str:
    name = str(project.get("name") or "").strip()
    if not name:
        # 与 build_control_desk_graph 的守卫一致：没有项目名就没有输出归属。
        raise ValueError("项目未命名：请先给项目命名再开始生成。")
    return build_output_prefix(
        name,
        int(index),
        profile.duration_seconds,
        profile.steps,
        take=_next_take(name, int(index)),
    )


def _output_record_paths(state: Mapping[str, Any], previous_index: int) -> list[str]:
    """成片账本里「上一镜」的可用路径，按时间从新到旧。

    账本是最后一道回退：``last_output`` 指向的文件被删掉之后（清理旧 Take、
    或换了机器），仍然可能有一条更新的 Take 躺在磁盘上。
    """

    try:
        from . import control_desk_outputs as outputs

        project = str((state.get("project") or {}).get("name") or "")
        records = outputs.recent_outputs(project=project)
    except Exception:  # noqa: BLE001 - 账本坏了不该拦住建图，后面还有报错兜底
        return []
    paths: list[str] = []
    for record in records:
        if int(record.get("shot_index") or 0) != int(previous_index):
            continue
        path = str(record.get("path") or "").strip()
        if path and path not in paths:
            paths.append(path)
    return paths


def _resolve_previous_output(
    state: Mapping[str, Any],
    entry: Mapping[str, Any],
    previous_index: int,
) -> tuple[str, str]:
    """这一镜要承接的上一镜成片：返回 ``(路径, 来源说明)``。

    优先级（**每一层都要求文件真实存在**，不存在的直接跳过）：

    1. 本镜「续镜基准」里指定的那一个 Take；
    2. 上一镜的 ``last_output``（最近一次落盘）；
    3. 成片账本里该镜最新的、文件还在的那一条。

    第 3 层是兜底：用户删掉旧 Take 之后，只要还有一条在，就不该让整轮生成失败。
    """

    index = int(entry.get("index") or 0)
    continuity = (entry.get("config") or {}).get("continuity") or {}
    chosen = continuity.get("prev_output") if isinstance(continuity, Mapping) else None
    chosen = chosen if isinstance(chosen, Mapping) else {}

    candidates: list[tuple[str, str]] = []
    overridden = str(chosen.get("path") or "").strip()
    if overridden:
        candidates.append((overridden, f"续镜基准指定的 {chosen.get('filename') or overridden}"))
    filename = str(chosen.get("filename") or "").strip()
    if filename and not overridden:
        # 导演包跨机器带过来的只有文件名：按文件名去账本里认回本地路径。
        for path in _output_record_paths(state, previous_index):
            if os.path.basename(path) == filename:
                candidates.append((path, f"续镜基准指定的 {filename}"))
                break

    shots = list(state.get("shots") or [])
    previous_shot = shots[previous_index - 1] if previous_index <= len(shots) else {}
    record = previous_shot.get("last_output") if isinstance(previous_shot, Mapping) else None
    record = record if isinstance(record, Mapping) else {}
    remembered = str(record.get("path") or "").strip()
    if remembered:
        candidates.append((remembered, f"镜头{previous_index}最近一次落盘的成片"))

    for path, source in candidates:
        try:
            resolve_output_video_path(path)
        except ValueError:
            continue
        return path, source

    for path in _output_record_paths(state, previous_index):
        try:
            resolve_output_video_path(path)
        except ValueError:
            continue
        return path, "成片账本里还在的最新一条"

    detail = "、".join(str(path) for path, _source in candidates) or "（没有任何记录）"
    raise ValueError(
        f"镜头{index}需要镜头{previous_index}的成片做衔接，但找到的记录都指向已删除的文件："
        f"{detail}。\n"
        f"请重新生成镜头{previous_index}，或在中栏「续镜基准」里换一个 Take，"
        f"或把镜头{index}改成「独立分镜」。"
    )


def _previous_tail_frame(
    graph: GraphBuilder,
    state: Mapping[str, Any],
    entry: Mapping[str, Any],
    built: Mapping[int, Mapping[str, Any]],
) -> list[Any]:
    """取得上一镜的尾帧。

    上一镜在本次运行里 → 直接用它的裁切成片画面取最后一帧（内存级承接）；
    上一镜不在本次运行里 → 回到磁盘上已保存的成片取最后一帧。
    """

    index = int(entry["index"])
    previous_index = int(entry["previous_index"] or 0)
    if previous_index <= 0:
        raise ValueError(f"镜头{index}需要上一镜的尾帧，但没有可以承接的上一镜")

    if previous_index in built:
        previous = built[previous_index]
        node = graph.node(
            "ImageFromBatch",
            f"shot{index}_prev_tail",
            image=previous["frames"],
            batch_index=-1,
            length=1,
        )
        return node.out(0)

    # 跨批续接：按「本镜指定 → 上一镜 last_output → 成片账本」逐个试，
    # 第一个真实存在的文件胜出。建图阶段就确认在位，避免等到出图才失败。
    path, _source = _resolve_previous_output(state, entry, previous_index)
    resolve_output_video_path(path)
    node = graph.node(
        "H3SD_OutputVideoLastFrame",
        f"shot{index}_prev_tail_file",
        video_path=path,
    )
    return node.out(0)


def _build_reference_chain(
    graph: GraphBuilder,
    entry: Mapping[str, Any],
) -> list[Any]:
    """搭建多参模式的参考素材链，返回全参考素材包。"""

    index = int(entry["index"])
    references = entry.get("references") or {}

    image_inputs: dict[str, Any] = {}
    for item in references.get("images") or []:
        upload = graph.node(
            "H3SD_ReferenceImageUpload",
            f"shot{index}_image_{item['slot']}",
            image=item["filename"],
            alias=item["alias"],
            enabled=True,
            # 用途来自工作台的三选项；没有标注就是「只占编号，不产生用途句」。
            role=item.get("role") or ROLE_NONE_LABEL,
        )
        image_inputs[f"picture_{item['slot']}"] = upload.out(0)
    image_manager = graph.node(
        "H3SD_H3FiveImageReferenceManager", f"shot{index}_image_manager", **image_inputs
    )

    video_inputs: dict[str, Any] = {}
    for item in references.get("videos") or []:
        upload = graph.node(
            "H3SD_H3ReferenceVideoUpload",
            f"shot{index}_video_{item['slot']}",
            video=item["filename"],
            enabled=True,
            include_audio=bool(item.get("include_audio")),
            role=item["role"],
            alias=item["alias"],
        )
        video_inputs[f"video_{item['slot']}"] = upload.out(0)
    video_manager = graph.node(
        "H3SD_H3VideoReferenceManager", f"shot{index}_video_manager", **video_inputs
    )

    audio_inputs: dict[str, Any] = {}
    for item in references.get("audios") or []:
        upload = graph.node(
            "H3SD_ReferenceAudioUpload",
            f"shot{index}_audio_{item['slot']}",
            audio=item["filename"],
            bound_subject_alias="",
            alias=item["alias"],
            role=item.get("role") or ROLE_NONE_LABEL,
            # 逐路保留标记（含「使用原声」强制出来的 fully_copy）要传到运行期，
            # 否则预览里选的档位在成片时会被角色默认值覆盖掉。
            retention=item.get("retention") or "",
        )
        audio_inputs[f"audio_{item['slot']}"] = upload.out(0)
    audio_manager = graph.node(
        "H3SD_ThreeReferenceAudioManager",
        f"shot{index}_audio_manager",
        enabled="启用" if audio_inputs else "禁止",
        **audio_inputs,
    )

    full_manager = graph.node(
        "H3SD_H3FullReferenceManager",
        f"shot{index}_full_reference_manager",
        image_pack=image_manager.out(0),
        video_pack=video_manager.out(0),
        audio_pack=audio_manager.out(0),
    )
    return full_manager.out(0)


def _shot_weight_key(entry: Mapping[str, Any]) -> str:
    """这一镜会加载哪份主模型权重（用来判断两镜要不要先卸载再换）。

    键 = 「权重家族 + 主模型文件名」：
    多参走 ``main_ref2va``，其余四种模式走 ``main_fl2va``；
    文件名留空＝按家族自动选，所以家族本身也要算进键里。
    """

    mode = str(entry.get("mode") or "")
    family = "ref2va" if mode == "Ref2VA" else "fl2va"
    model_files = dict((entry.get("config") or {}).get("model_files") or {})
    main = str(model_files.get(f"main_{family}") or "").strip()
    return f"{family}|{main}"


def _should_unload(policy: str, previous_key: str, next_key: str) -> bool:
    """两镜之间要不要卸载模型、清空显存。

    * ``每镜都卸载``（默认）：无条件卸载；
    * ``不卸载``：永远不卸载（旧行为）。

    ``自动（模式家族变化时）`` 已取消（2026-12-03）：它只在下一镜要换权重家族
    时才卸载，而跨镜除了权重变化，成片解码与落盘同样吃显存——连续跑几镜
    仍会顶到上限。老值在状态层已被迁成「每镜都卸载」，这里再兜一道。
    """

    return policy != "不卸载"


def _shot_canvas(config: Mapping[str, Any]) -> tuple[int, int] | None:
    """按镜头配置算出画布尺寸（宽, 高）；拿不到就返回 None。"""

    try:
        profile = build_production_profile(
            gpu=str(config["gpu_profile"]),
            duration_seconds=float(config["duration_seconds"]),
            steps=int(config.get("steps") or 0),
            aspect_ratio=str(config["aspect_ratio"]),
            resolution=str(config["resolution"]),
            ref_image_size=str(config["reference_quality"]),
        )
    except (KeyError, TypeError, ValueError):
        return None
    return (int(profile.width), int(profile.height))


def _previous_canvas(
    state: Mapping[str, Any],
    built: Mapping[int, Mapping[str, Any]],
    previous_index: int,
) -> tuple[int, int] | None:
    """上一镜的画布尺寸。

    上一镜在本次运行内 → 直接用建好的那一镜的画布；
    不在 → 按它在状态里的配置算（官方要求相邻两镜同画布，
    画布不一致会自动降级为「不注入引导上下文」）。
    """

    previous = built.get(previous_index) or {}
    canvas = previous.get("canvas")
    if canvas:
        return (int(canvas[0]), int(canvas[1]))
    shots = list(state.get("shots") or [])
    if previous_index < 1 or previous_index > len(shots):
        return None
    shot = shots[previous_index - 1]
    if not isinstance(shot, Mapping):
        return None
    return _shot_canvas(resolve_shot_config(state, shot))


def _frames_to_target_seconds(frames: int) -> float:
    """把「想要的整帧数」换算成裁切节点的目标秒数。

    裁切节点按 ``ceil(秒 * 24)`` 取帧：直接给 ``124/24`` 会被浮点误差
    算成 125 帧，给 ``136/24`` 更是直接算出 137 帧而报「画面只有136帧」。
    这里减一个极小量，让取整结果精确落在想要的帧数上。
    """

    return max(1, int(frames)) / 24.0 - 1e-9


def _segment_context_plan(
    entry: Mapping[str, Any],
    profile: Any,
    built: Mapping[int, Mapping[str, Any]],
    state: Mapping[str, Any],
) -> dict[str, Any]:
    """段间引导的执行计划（纯计算，不建节点）。

    计划由 vendor 的适配层算：上下文帧数吸附、画布一致性降级、
    采样帧数与落盘前要裁的帧数，都在这里定下来。
    """

    from .vendor.minimax_motion_context import segment_continuity_bridge as bridge

    config = entry.get("config") or {}
    previous_index = int(entry.get("previous_index") or 0)
    prev_canvas = _previous_canvas(state, built, previous_index)
    return bridge.plan_segment_context(
        context_frames=int(config.get("context_frames") or DEFAULT_CONTEXT_FRAMES),
        context_mode=str(config.get("context_mode") or DEFAULT_CONTEXT_MODE),
        context_redraw=float(config.get("context_redraw") or DEFAULT_CONTEXT_REDRAW),
        keep_tail=bool(config.get("keep_tail", False)),
        reference_prev=bool(config.get("reference_prev", True)),
        duration_seconds=float(config.get("duration_seconds") or 5.0),
        prev_canvas=prev_canvas,
        canvas=(int(profile.width), int(profile.height)),
    )


def _build_motion_context(
    graph: GraphBuilder,
    state: Mapping[str, Any],
    entry: Mapping[str, Any],
    built: Mapping[int, Mapping[str, Any]],
    plan: Mapping[str, Any],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """把上一镜的上下文潜空间接到本镜生成器上。

    * 上一镜在本次运行内 → 直接用它的音画潜空间输出（``av_latent``）；
    * 不在 → 从磁盘成片取尾帧，经画面核心重编码兜底。
    """

    index = int(entry["index"])
    previous_index = int(entry.get("previous_index") or 0)
    model_files = dict(config.get("model_files") or {})

    context_latent = None
    previous = built.get(previous_index) or {}
    generator = previous.get("generator")
    if generator is not None:
        # 上一镜在本次运行内：直接接它的音画潜空间（生成器的第 5 个输出）。
        context_latent = generator.out(4)

    if context_latent is None:
        # 上一镜不在本次运行内：从磁盘成片取尾帧，走重编码兜底。
        tail = _previous_tail_frame(graph, state, entry, built)
        vision = graph.node(
            "H3SD_VisionCoreLoader",
            f"shot{index}_motion_context_vae",
            model_name=str(model_files.get("vision") or ""),
        )
        tail_node = graph.node(
            "H3SD_H3MotionContextTail",
            f"shot{index}_motion_context_tail",
            tail_frames=tail,
            context_frames=int(plan.get("context_frames") or DEFAULT_CONTEXT_FRAMES),
            vae=vision.out(0),
        )
        context_latent = tail_node.out(0)

    return {
        "context_latent": context_latent,
        "context_frames": int(plan.get("context_frames") or DEFAULT_CONTEXT_FRAMES),
        "context_mode": str(plan.get("context_mode") or DEFAULT_CONTEXT_MODE),
        "context_redraw": float(plan.get("context_redraw") or DEFAULT_CONTEXT_REDRAW),
    }


def _build_shot(
    graph: GraphBuilder,
    state: Mapping[str, Any],
    plan: Mapping[str, Any],
    entry: Mapping[str, Any],
    built: Mapping[int, Mapping[str, Any]],
    barrier: Any = None,
) -> dict[str, Any]:
    index = int(entry["index"])
    config = entry["config"]
    mode = str(entry["mode"])
    camera = config.get("camera") or {}

    # Turbo 权重：留空＝不挂权重、按参数步数跑；选中＝按权重上限裁剪步数
    # （resolve_shot_config 已经算好，这里直接用，保证文件名与实际步数一致）。
    turbo_lora = str(config.get("turbo_lora") or "")
    effective_steps = int(config["steps"])
    profile = build_production_profile(
        gpu=str(config["gpu_profile"]),
        duration_seconds=float(config["duration_seconds"]),
        steps=effective_steps,
        aspect_ratio=str(config["aspect_ratio"]),
        resolution=str(config["resolution"]),
        ref_image_size=str(config["reference_quality"]),
    )
    prefix = _shot_prefix(plan.get("project") or {}, index, profile)

    model_files = dict(config.get("model_files") or {})
    # Turbo 权重按家族分流：多参用 ref2va 家族，其余四种模式用 fl2va 家族。
    # 路线不再一律压成 standard——内核自己就知道该挂哪条 Turbo 权重。
    turbo_family = turbo_family_of(turbo_lora)
    if turbo_family == "ref2va":
        inference_profile = "ref2va_turbo_4"
    elif turbo_family == "fl2va":
        inference_profile = "fl2va_turbo_8"
    else:
        inference_profile = str(config.get("model_profile") or "standard")
    # 声音三选一：生成声音 / 使用原声 / 静音。
    # 逐镜覆盖 > 旧静音布尔 > 全局，resolve_shot_config 已经算好了。
    audio_mode = str(config.get("audio_mode") or "generate")
    # 参考素材链要先建：声音模式选「使用原声」时，成片内核要靠它找原声轨。
    reference_pack = None
    if mode == "Ref2VA":
        reference_pack = _build_reference_chain(graph, entry)

    runtime = graph.node(
        "H3SD_H3RuntimeCore",
        f"shot{index}_runtime",
        # 上一镜的卸载屏障：接上它，这一镜的权重就会在上一镜清完显存之后才加载。
        **({"barrier": barrier} if barrier is not None else {}),
        gpu_profile=str(config["gpu_profile"]),
        mode=PUBLIC_MODE_LABELS.get(mode, mode),
        acceleration=str(config.get("acceleration") or "自动（推荐）"),
        inference_profile=inference_profile,
        # 主模型按模式家族分流：多参用 ref2va 家族，其余四种用 fl2va 家族。
        main_model=str(config.get("main_model") or ""),
        language_core=str(model_files.get("language") or ""),
        vision_core=str(model_files.get("vision") or ""),
        audio_core=str(model_files.get("audio") or ""),
        steps=effective_steps,
        lora_file=turbo_lora,
        # 声音模式：generate 照旧解码模型音频；mute 不加载声音核心、导出无音轨；
        # source 跳过模型音频解码，音轨取自参考视频原声 / 独立参考音频。
        audio_mode=audio_mode,
        # 原声优先级（参考视频原声 → 独立参考音频）就是从参考素材包里挑的。
        # 「原声轨来自」选的是哪一路（"" / video:N / audio:N），运行期按它取轨；
        # 取不到时内核会回退成生成声音，并在运行报告里写明原因。
        source_audio_select=str((config.get("sound") or {}).get("source_audio") or ""),
        **({"reference_pack": reference_pack} if reference_pack is not None else {}),
    )

    # 说话人编号：全片一次分配、每镜复用（官方要求同一说话人跨镜头同一个 ID）。
    director_inputs: dict[str, Any] = build_director_inputs(
        entry, config, dialogue_context(plan, int(entry.get("index") or 0))
    )
    if mode == "Ref2VA":
        director_inputs["reference_pack"] = reference_pack
        director_inputs["n_grid"] = str(camera.get("n_grid") or "不使用N宫格")
        director_inputs["grid_order"] = str(
            camera.get("grid_order") or "从左到右、从上到下"
        )
    director = graph.node(MODE_DIRECTORS[mode], f"shot{index}_director", **director_inputs)

    continuity_source = str(entry.get("continuity_source") or CONTINUITY_SOURCE_NONE)

    # 段间引导：上一镜的尾巴作为本镜的上下文（**镜间**衔接，
    # 与「时间轴分镜」的镜内分段正交）。计划先算清楚，再决定接哪些节点。
    context_plan: dict[str, Any] | None = None
    if continuity_source == CONTINUITY_SOURCE_CONTEXT:
        context_plan = _segment_context_plan(entry, profile, built, state)

    generator_inputs: dict[str, Any] = {
        "runtime": runtime.out(0),
        "prompt": director.out(0),
        "width": int(profile.width),
        "height": int(profile.height),
        "length": int(profile.frames),
        "steps": int(profile.steps),
        "generation_plan": _resolve_generation_plan(config.get("scheduler")),
        "filename_prefix": prefix,
        "seed": _resolve_seed(config.get("seed")),
    }
    # 二采配置：resolve_shot_config 已经算好逐镜覆盖 + 全局参数 + 目标画布。
    # shot_index 只用于前端把进度事件绑到当前镜，不参与二采参数解析。
    second_pass_config = dict(config.get("effective_second_pass") or {})
    second_pass_config["shot_index"] = int(index)
    generator_inputs["second_pass"] = json.dumps(second_pass_config, ensure_ascii=False)

    trim_seconds = float(config["duration_seconds"])
    if context_plan is not None and (context_plan.get("enabled") or context_plan.get("degraded")):
        # 采样帧数＝网格对齐后的总帧数（含上下文帧数）。
        generator_inputs["length"] = int(context_plan.get("sample_frames") or profile.frames)
        if context_plan.get("enabled"):
            # 真注入：把上一镜的音画潜空间接到生成器上。
            generator_inputs.update(
                _build_motion_context(graph, state, entry, built, context_plan, config)
            )
        # 成片时长：裁掉上下文前缀之后剩下的帧数；
        # 「保完整」关掉时再把对齐多出来的尾帧裁齐。
        # （口径与官方 continuity_export_len 一致：
        #   保完整 → 采样帧数 - 上下文帧数；关掉 → 网格对齐后的可见帧数。）
        remaining = int(context_plan.get("sample_frames") or profile.frames) - int(
            context_plan.get("context_frames") or 0
        )
        if not context_plan.get("keep_tail", False):
            remaining -= int(context_plan.get("trim_frames") or 0)
        trim_seconds = _frames_to_target_seconds(remaining)

    first_frame_entry = entry.get("first_frame")
    last_frame_entry = entry.get("last_frame")

    if continuity_source == CONTINUITY_SOURCE_PREVIOUS:
        # 上一镜的尾帧：多参模式下作为额外参考帧，首帧续镜下作为真实首帧。
        tail = _previous_tail_frame(graph, state, entry, built)
        if mode == "Ref2VA":
            generator_inputs["continuity_frame"] = tail
        else:
            generator_inputs["first_frame"] = tail
    elif mode in {"I2VA", "FL2VA"} and first_frame_entry:
        upload = graph.node(
            "H3SD_H3KeyframeUpload",
            f"shot{index}_first_frame_upload",
            image=first_frame_entry["filename"],
        )
        generator_inputs["first_frame"] = upload.out(0)

    if continuity_source == CONTINUITY_SOURCE_PREVIOUS_LAST:
        # 尾帧续镜：上一镜的尾帧接到本镜的尾帧口（L2VA 唯一的帧口）。
        # 这一口只接一条，所以用户绑定的尾帧在这里不参与。
        tail = _previous_tail_frame(graph, state, entry, built)
        generator_inputs["last_frame"] = tail
    elif mode in {"L2VA", "FL2VA"} and last_frame_entry:
        upload = graph.node(
            "H3SD_H3KeyframeUpload",
            f"shot{index}_last_frame_upload",
            image=last_frame_entry["filename"],
        )
        generator_inputs["last_frame"] = upload.out(0)

    if mode == "Ref2VA":
        generator_inputs["reference_pack"] = reference_pack
        generator_inputs["reference_size"] = str(config.get("reference_quality") or "match")

    generator = graph.node(MODE_GENERATORS[mode], f"shot{index}_generator", **generator_inputs)
    trim = graph.node(
        "H3SD_H3DurationTrim",
        f"shot{index}_duration_trim",
        images=generator.out(1),
        audio=generator.out(2),
        target_seconds=float(trim_seconds),
        generation_report=generator.out(3),
    )
    exporter = graph.node(
        "H3SD_H3QualityMasterExporter",
        f"shot{index}_quality_master_exporter",
        images=trim.out(0),
        audio=trim.out(1),
        filename_prefix=prefix,
    )
    return {
        "index": index,
        "runtime": runtime,
        "director": director,
        "generator": generator,
        "trim": trim,
        "exporter": exporter,
        "frames": trim.out(0),
        "prefix": prefix,
        "canvas": (int(profile.width), int(profile.height)),
    }


def _check_required_models(plan: Mapping[str, Any]) -> None:
    """建图前的模型兜底：必需组件缺失或文件不在磁盘上，直接拦停。

    界面的 preflight 已经拦一道；这里是后端再兜一层，防的是
    「绕过界面直接调接口」。模型没就绪的时候建出来的图必然跑失败，
    与其让它跑到一半报错，不如现在就说清楚缺哪一个。
    """

    from . import control_desk_models as models

    entries = list(plan.get("shots") or [])
    if not entries:
        return
    problems: dict[str, dict[str, Any]] = {}
    for entry in entries:
        config = entry.get("config") or {}
        model_files = dict(config.get("model_files") or {})
        selection = {
            key: str(model_files.get(key) or "")
            for key in models.REQUIRED_COMPONENTS
        }
        for item in models.missing_required_components(
            selection, str(entry.get("mode") or "Ref2VA")
        ):
            problems.setdefault(str(item.get("key") or ""), item)
    if not problems:
        return
    detail = "；".join(
        f"{item.get('label')}（{item.get('reason')}：{item.get('filename') or '未指定'}）"
        for item in problems.values()
    )
    raise ValueError(f"模型组件还没就绪，无法开始生成：{detail}。请到模型面板补齐后再试。")


def build_control_desk_graph(
    state: Mapping[str, Any],
) -> tuple[dict[str, Any], tuple[Any, ...]]:
    """按状态建图，返回 (展开图, 节点输出)。"""

    # 未命名项目（待命名项目）**不允许建图**：
    # 成片要落进 output/H3ShotDirector/<项目名>/，没有项目名就没有归属，
    # 也就不该在磁盘上造出「未命名项目」这种目录。
    # 前端本来就会先拦一道，这里是后端兜底（防止绕过界面直接调接口）。
    if not str((state.get("project") or {}).get("name") or "").strip():
        raise ValueError("项目未命名：请先给项目命名再开始生成。")

    plan = resolve_control_desk_plan(state)
    _check_short_reference_audio(state, plan)
    _check_required_models(plan)
    graph = GraphBuilder()
    built: dict[int, dict[str, Any]] = {}
    unload_policy = str(
        (state.get("globals") or {}).get("unload_between_shots") or UNLOAD_BETWEEN_SHOTS[0]
    )
    entries = list(plan["shots"])
    barrier: Any = None
    for position, entry in enumerate(entries):
        current_key = _shot_weight_key(entry)
        built[int(entry["index"])] = _build_shot(
            graph, state, plan, entry, built, barrier=barrier
        )
        barrier = None
        # 下一镜要不要先卸载上一镜的权重？换家族（FL2VA ↔ Ref2VA）时必须卸，
        # 否则两份大权重同时挂在显存里，12GB 的机器会 OOM。
        # 注意：不论选「卸载」还是「不卸载」，这个节点都要留下——
        # 它同时是「两镜不并发」的顺序屏障，删掉会让两镜同时抢显存。
        if position + 1 < len(entries):
            next_key = _shot_weight_key(entries[position + 1])
            previous = built[int(entry["index"])]
            unload = graph.node(
                "H3SD_UnloadModels",
                f"shot{entry['index']}_unload",
                video=previous["exporter"].out(0),
                unload=_should_unload(unload_policy, current_key, next_key),
            )
            barrier = unload.out(0)

    output_entry = built[int(plan["output_index"])]
    return graph.finalize(), (
        output_entry["exporter"].out(0),
        output_entry["trim"].out(0),
        output_entry["trim"].out(1),
        output_entry["trim"].out(2),
    )


def _check_short_reference_audio(state: Mapping[str, Any], plan: dict[str, Any]) -> None:
    """后端兜底：任意一镜的参考音频短于 2 秒就不许建图。

    前端点「开始生成」时已经拦了一道并弹窗；这里是防止绕过界面直接调接口。
    只读得到真实文件、量出 >0 的时长时才判短，未知时长仍交给运行期节点检查。
    """

    pool = {
        str(entry.get("id") or ""): str(entry.get("filename") or "")
        for entry in ((state.get("materials") or {}).get("pool") or [])
        if isinstance(entry, Mapping)
    }
    if not pool:
        return
    shots = list(state.get("shots") or [])
    needed: set[str] = set()
    for entry in plan["shots"]:
        index = int(entry["index"])
        if index < 1 or index > len(shots):
            continue
        assets = (shots[index - 1].get("assets") or {})
        for group in ("audios", "videos"):
            for slot in (assets.get(group) or []):
                if not isinstance(slot, Mapping) or not slot.get("enabled"):
                    continue
                if group == "videos" and not slot.get("include_audio"):
                    continue
                filename = pool.get(str(slot.get("pool_id") or ""))
                if filename:
                    needed.add(filename)
    if not needed:
        return
    from . import control_desk_materials as materials  # 延迟导入，避免与状态层循环引用

    durations = materials.probe_material_durations(sorted(needed))
    for entry in plan["shots"]:
        index = int(entry["index"])
        if index < 1 or index > len(shots):
            continue
        assets = (shots[index - 1].get("assets") or {})
        for group in ("audios", "videos"):
            for slot in (assets.get(group) or []):
                if not isinstance(slot, Mapping) or not slot.get("enabled"):
                    continue
                if group == "videos" and not slot.get("include_audio"):
                    continue
                filename = pool.get(str(slot.get("pool_id") or ""))
                duration = float(durations.get(filename) or 0.0) if filename else 0.0
                if 0 < duration < MIN_REFERENCE_SECONDS:
                    label = "参考声音" if group == "audios" else "参考视频原声"
                    raise ValueError(
                        f"镜头{index}的{label}「{filename}」时长为{duration:.2f}秒，"
                        f"H3要求每段至少{MIN_REFERENCE_SECONDS:g}秒，请更换音频后再生成。"
                    )


def summarize_control_desk_plan(state: Mapping[str, Any]) -> dict[str, Any]:
    """生成一份人可读的逐镜计划摘要，供报告输出与界面展示。"""

    plan = resolve_control_desk_plan(state)
    shots: list[dict[str, Any]] = []
    for entry in plan["shots"]:
        references = entry.get("references") or {}
        shots.append(
            {
                "index": entry["index"],
                "title": entry["title"],
                "mode": entry["mode"],
                "continuity_mode": entry["continuity_mode"],
                "continuity_source": entry["continuity_source"],
                "previous_index": entry.get("previous_index"),
                "duration_seconds": entry["config"].get("duration_seconds"),
                "steps": entry["config"].get("steps"),
                "aspect_ratio": entry["config"].get("aspect_ratio"),
                "resolution": entry["config"].get("resolution"),
                "reference_counts": {
                    "images": len(references.get("images") or []),
                    "videos": len(references.get("videos") or []),
                    "audios": len(references.get("audios") or []),
                },
            }
        )
    return {
        "brand": BRAND,
        "schema": "h3-shot-director/control-desk-plan-v1.0",
        "project": plan.get("project"),
        "run_indices": plan["run_indices"],
        "output_index": plan["output_index"],
        "focus_index": plan["focus_index"],
        "shots": shots,
    }


__all__ = [
    "INPUT_STYLE_TO_MODE",
    "MODE_DIRECTORS",
    "MODE_GENERATORS",
    "PUBLIC_MODE_LABELS",
    "build_control_desk_graph",
    "summarize_control_desk_plan",
]
