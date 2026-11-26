"""H3 镜导台的段间引导（运动上下文）适配层。

ported from comfyui_minimaxh3_director (Apache-2.0) 的运动上下文能力改写而来；
本文件是本项目自己的代码（不受「原样移植」约束）。

参考实现把一个任务切成多段 segment，在段与段之间钉上下文；H3 镜导台是逐镜结构，
一个镜头一次独立成片，段间引导＝把上一镜的尾巴钉进本镜开头。所以这里只做三件事：

1. 帧数档位吸附与计划计算（snap_context_frames / plan_segment_context）；
2. 相邻两镜画布一致性判定与自动降级；
3. 把参考实现的 guide / continue 两条路径包装成本项目节点与建图需要的形状。

参考实现里与 plan/segment 绑定的模块（director/segment_continuity.py、
director/segment_cache.py）没有照搬。
"""

from __future__ import annotations

import math
from typing import Any, Sequence

#: 官方支持的上下文帧数档位（与参考实现 CONTINUITY_FRAME_CHOICES 同值）。
CONTEXT_FRAME_CHOICES: tuple[int, ...] = (5, 22, 39, 56)
DEFAULT_CONTEXT_FRAMES = 22
#: 两种引导方式：guide＝引导（硬锁上一镜尾巴），continue＝引导+重绘（接缝重掩膜）。
CONTEXT_MODES: tuple[str, ...] = ("guide", "continue")
DEFAULT_CONTEXT_MODE = "guide"
#: 接缝重绘幅度默认值（只在 continue 模式有意义）。
DEFAULT_CONTEXT_REDRAW = 0.10
CONTEXT_REDRAW_MIN = 0.0
CONTEXT_REDRAW_MAX = 0.95
#: H3 视频帧率与 17k+5 帧网格。
FPS = 24.0
H3_FRAME_BASE = 5
H3_FRAME_STRIDE = 17
#: 标记「这段上下文潜空间没有真实音轨」（尾帧重编码兜底产物）。
NO_AUDIO_MARKER = "h3sd_context_no_audio"


def minimax_align_frame_count(frame_count: int) -> int:
    """把帧数向上对齐到 H3 的 17k+5 网格（5 / 22 / 39 / 56 …）。

    与参考实现 director/frame_align.py 的 minimax_align_frame_count 同语义。
    """
    n = max(H3_FRAME_BASE, int(frame_count))
    while n % H3_FRAME_STRIDE != H3_FRAME_BASE:
        n += 1
    return n


def snap_context_frames(
    frames: float | int | None,
    choices: Sequence[int] = CONTEXT_FRAME_CHOICES,
) -> int:
    """把任意帧数吸附到官方支持的最近一档。

    与参考实现 h3_motion_context.snap_context_frames 同语义：先截断取整，
    再取距离最近的一档；距离相同时取更大的那一档。
    """
    try:
        n = int(frames) if frames is not None else DEFAULT_CONTEXT_FRAMES
    except (TypeError, ValueError):
        n = DEFAULT_CONTEXT_FRAMES
    options = [int(c) for c in (choices or ())]
    if not options:
        options = [DEFAULT_CONTEXT_FRAMES]
    return min(options, key=lambda g: (abs(g - n), -g))


def clamp_context_redraw(value: Any) -> float:
    """接缝重绘幅度：0（硬锁接缝）到 0.95（大幅重绘）。"""
    try:
        n = float(value)
    except (TypeError, ValueError):
        n = DEFAULT_CONTEXT_REDRAW
    if not math.isfinite(n):
        n = DEFAULT_CONTEXT_REDRAW
    return max(CONTEXT_REDRAW_MIN, min(CONTEXT_REDRAW_MAX, round(n, 2)))


def normalize_context_mode(mode: Any) -> str:
    """把界面上的引导方式归一成 guide / continue。"""
    text = str(mode or "").strip().lower()
    if text in ("continue", "引导+重绘", "引导＋重绘", "重绘"):
        return "continue"
    return "guide"


def frames_for_duration(duration_seconds: Any, fps: float = FPS) -> int:
    """时长（秒）换算成帧数。"""
    try:
        seconds = float(duration_seconds)
    except (TypeError, ValueError):
        seconds = 0.0
    if not math.isfinite(seconds) or seconds <= 0:
        return 1
    return max(1, int(round(seconds * float(fps))))


def _canvas_pair(canvas: Any) -> tuple[int, int] | None:
    """把画布信息归一成 (宽, 高)；拿不到就返回 None。"""
    if canvas is None:
        return None
    try:
        width, height = int(canvas[0]), int(canvas[1])
    except (TypeError, ValueError, IndexError):
        return None
    if width <= 0 or height <= 0:
        return None
    return (width, height)


def canvas_matches(prev_canvas: Any, canvas: Any) -> bool:
    """相邻两镜画布是否一致（分辨率与比例都要一致）。"""
    prev = _canvas_pair(prev_canvas)
    current = _canvas_pair(canvas)
    if prev is None or current is None:
        return False
    return prev == current


def plan_segment_context(
    *,
    context_frames: int,
    context_mode: str,
    context_redraw: float,
    keep_tail: bool,
    reference_prev: bool,
    duration_seconds: float,
    prev_canvas: tuple[int, int] | None,
    canvas: tuple[int, int],
) -> dict:
    """算出这一镜的段间引导执行计划。

    返回字段：
      enabled                   是否真的注入上下文
      degraded                  是否因为画布不一致被自动降级
      reason                    降级/关闭的原因（中文，可直接写进运行报告）
      context_frames            吸附后的上下文帧数
      context_mode              guide | continue
      context_redraw            接缝重绘幅度（0-0.95）
      keep_tail                 是否保留多出来的约 12 帧余量
      sample_frames             本镜要采样的总帧数（17k+5 网格对齐后）
      trim_frames               落盘前要裁掉的尾帧数（keep_tail=False 时裁齐时间轴）
      visible_frames            成片应有的时长帧数（网格对齐后）
      duration_frames           时长换算出的原始帧数（未对齐）
      requested_sample_frames   对齐前的「时长帧数 + 上下文帧数」
      overshoot_frames          对齐多出来的帧数（keep_tail=True 时留在成片里，约 0.5s）
      prev_canvas / canvas / reference_prev

    enabled 为 False 的情形：首镜（没有上一镜）、reference_prev 为 False、
    画布不一致（此时 degraded=True，reason 写明降级原因）。
    画布不一致时按计划仍保留上下文帧数，只是不注入 Guide。
    """
    snapped = snap_context_frames(context_frames)
    mode = normalize_context_mode(context_mode)
    redraw = clamp_context_redraw(context_redraw)
    keep = bool(keep_tail)
    refer = bool(reference_prev)
    duration_frames = frames_for_duration(duration_seconds)
    visible = minimax_align_frame_count(duration_frames)
    current = _canvas_pair(canvas)
    previous = _canvas_pair(prev_canvas)

    enabled = True
    degraded = False
    if previous is None:
        enabled = False
        reason = "本镜没有上一镜可作运动上下文（首镜），未注入段间引导。"
    elif not refer:
        enabled = False
        reason = "本镜未引用上一镜（硬切），未注入段间引导。"
    elif current is None:
        enabled = False
        degraded = True
        reason = "拿不到本镜画布信息，无法校验与上一镜是否一致，已自动降级为不注入引导上下文。"
    elif previous != current:
        enabled = False
        degraded = True
        reason = (
            "上一镜与本镜画布不一致（上一镜 {0}x{1}，本镜 {2}x{3}），"
            "已自动降级为不注入引导上下文。"
        ).format(previous[0], previous[1], current[0], current[1])
    else:
        reason = "已启用段间引导（运动上下文）：{0} 帧上下文，{1}。".format(
            snapped, "引导" if mode == "guide" else "引导+重绘"
        )

    keep_context_budget = enabled or degraded
    requested = visible + snapped if keep_context_budget else visible
    sample = minimax_align_frame_count(requested) if keep_context_budget else visible
    overshoot = max(0, sample - requested)
    trim = 0 if keep else overshoot
    return {
        "enabled": enabled,
        "degraded": degraded,
        "reason": reason,
        "context_frames": snapped,
        "context_mode": mode,
        "context_redraw": redraw,
        "keep_tail": keep,
        "sample_frames": int(sample),
        "trim_frames": int(trim),
        "visible_frames": int(visible),
        "duration_frames": int(duration_frames),
        "requested_sample_frames": int(requested),
        "overshoot_frames": int(overshoot),
        "prev_canvas": previous,
        "canvas": current,
        "reference_prev": refer,
    }


def describe_context_plan(plan: dict) -> str:
    """把执行计划写成一中文句子，供运行报告使用。"""
    if not isinstance(plan, dict):
        return ""
    if not plan.get("enabled"):
        return str(plan.get("reason") or "未启用段间引导。")
    mode = "引导+重绘" if plan.get("context_mode") == "continue" else "引导"
    tail = "保留余量" if plan.get("keep_tail") else "裁齐时间轴"
    return "段间引导：{0}，上下文 {1} 帧，采样 {2} 帧，落盘裁掉 {3} 帧（{4}）。".format(
        mode,
        plan.get("context_frames"),
        plan.get("sample_frames"),
        plan.get("trim_frames"),
        tail,
    )


def _as_pixel_tensor(frames: Any):
    """把 IMAGE 输入整理成 [B,H,W,C] 的像素张量。"""
    import torch

    if frames is None:
        return None
    if torch.is_tensor(frames):
        pixels = frames
    else:
        pixels = torch.as_tensor(frames)
    if pixels.ndim == 3:
        pixels = pixels.unsqueeze(0)
    return pixels


def _av_latent_from_video(video, audio_t: int) -> dict:
    """把视频潜空间包成 H3 的 AV 潜空间（音轨补静音）。"""
    import torch

    try:
        import comfy.nested_tensor as comfy_nested

        samples = comfy_nested.NestedTensor((video, torch.zeros(
            [1, 32, 2, int(audio_t)], device=video.device
        )))
    except Exception:
        from comfy_extras.nodes_minimax_h3 import _av_latent

        height = int(video.shape[3]) * 16
        width = int(video.shape[4]) * 16
        samples = _av_latent(width, height, int(video.shape[2]), int(audio_t))["samples"]
    return {"samples": samples}


def canvas_of_latent(latent: dict | None) -> tuple[int, int] | None:
    """取一个 H3 AV 潜空间的画布（宽, 高）。"""
    if not isinstance(latent, dict):
        return None
    try:
        from .h3_motion_context import av_pixel_size

        return av_pixel_size(latent)
    except Exception:
        return None


def build_probe_av_latent(canvas_latent: dict | None, frame_count: int) -> dict:
    """按参考画布 + 本镜总帧数造一个空的 AV 潜空间。

    只用来给 apply_motion_context 提供画布与总帧数（它只读这两个信息），
    不会参与采样。
    """
    import torch

    from .h3_motion_context import pixel_frames_for_latent_t

    size = canvas_of_latent(canvas_latent)
    if size is None:
        raise ValueError("段间引导：拿不到参考画布，无法构造本镜潜空间。")
    width, height = size
    frames = minimax_align_frame_count(int(frame_count))
    steps = 0
    covered = 0
    while covered < frames and steps < 4096:
        covered = pixel_frames_for_latent_t(steps + 1)
        steps += 1
    audio_t = max(1, int(round((frames / FPS) * 40.0)))
    video = torch.zeros([1, 24, int(steps), int(height) // 16, int(width) // 16])
    return _av_latent_from_video(video, audio_t)


def build_context_latent_from_frames(frames: Any, vae, canvas: Any = None) -> dict:
    """尾帧重编码兜底：把上一镜的尾帧经 VAE 编码成上下文潜空间。

    产物没有真实音轨（音轨补静音），并带 NO_AUDIO_MARKER 标记，
    调用方据此关掉音频上下文钉入。
    """
    import torch

    pixels = _as_pixel_tensor(frames)
    if pixels is None:
        raise ValueError("段间引导：尾帧重编码兜底需要尾帧画面。")
    target = _canvas_pair(canvas)
    if target is not None:
        from .h3_motion_context import _resize_frames

        pixels = _resize_frames(pixels, target[0], target[1])
    encoded = vae.encode(pixels)
    if getattr(encoded, "ndim", 0) != 5:
        raise ValueError(
            "段间引导：VAE 编码尾帧返回形状 {0}，期望 [B,C,T,H,W]。".format(
                tuple(getattr(encoded, "shape", ()))
            )
        )
    from .h3_motion_context import pixel_frames_for_latent_t

    covered = pixel_frames_for_latent_t(int(encoded.shape[2]))
    audio_t = max(1, int(round((covered / FPS) * 40.0)))
    latent = _av_latent_from_video(encoded, audio_t)
    latent[NO_AUDIO_MARKER] = True
    return latent


def slice_tail_av_latent(latent: dict, n_frames: int = DEFAULT_CONTEXT_FRAMES) -> dict:
    """从上一镜的 AV 潜空间切出尾部若干帧，作为独立的上下文潜空间。"""
    from .h3_motion_context import copy_av_tail_into_prefix, slice_av_prefix

    n = snap_context_frames(n_frames)
    head = slice_av_prefix(latent, n)
    return copy_av_tail_into_prefix(head, latent, n)


def has_no_audio_marker(latent: Any) -> bool:
    """判断上下文潜空间是不是「尾帧重编码兜底」产物（没有真实音轨）。"""
    return isinstance(latent, dict) and bool(latent.get(NO_AUDIO_MARKER))


def apply_guide_context(
    *,
    positive,
    prev_av_latent: dict | None = None,
    tail_frames: Any = None,
    vae=None,
    current_latent: dict | None = None,
    current_frame_count: int = 0,
    context_frames: int = DEFAULT_CONTEXT_FRAMES,
    pin_audio: bool = True,
    context_audio: dict | None = None,
    audio_vae=None,
) -> tuple[Any, dict]:
    """把上一镜的尾巴钉进本镜正向条件（guide 路径）。

    返回 (新的正向条件, 运行信息)。
    """
    from .h3_motion_context import apply_motion_context

    ctx = snap_context_frames(context_frames)
    latent = current_latent
    if latent is None:
        if not current_frame_count:
            raise ValueError(
                "段间引导需要本镜的音画潜空间（current_latent），"
                "或本镜总帧数（current_frame_count）。"
            )
        if prev_av_latent is None:
            raise ValueError("段间引导需要上一镜的音画潜空间来推断画布。")
        latent = build_probe_av_latent(prev_av_latent, int(current_frame_count))
    pixels = _as_pixel_tensor(tail_frames)
    if prev_av_latent is None and pixels is None:
        raise ValueError("段间引导需要上一镜的音画潜空间或尾帧画面。")
    no_audio = has_no_audio_marker(prev_av_latent)
    new_positive, trim_frames, prev_export_trim = apply_motion_context(
        positive,
        latent,
        vae=vae,
        context_length=ctx,
        context_latent=prev_av_latent,
        context_frames=pixels,
        context_audio=context_audio,
        audio_vae=audio_vae,
        continue_audio=bool(pin_audio) and not no_audio,
    )
    info = {
        "mode": "guide",
        "context_frames": ctx,
        "trim_frames": int(trim_frames),
        "prev_export_trim": int(prev_export_trim),
        "pin_audio": bool(pin_audio) and not no_audio,
        "context_audio_supplied": context_audio is not None,
        "source": "latent" if prev_av_latent is not None else "pixels",
    }
    return new_positive, info


def apply_continue_context(
    *,
    latent: dict,
    prev_av_latent: dict | None = None,
    tail_frames: Any = None,
    vae=None,
    context_frames: int = DEFAULT_CONTEXT_FRAMES,
    context_redraw: float = DEFAULT_CONTEXT_REDRAW,
    context_end_frame: int | None = None,
    pin_audio: bool = True,
    context_audio: dict | None = None,
    audio_vae=None,
) -> tuple[dict, dict]:
    """continue 路径：把上一镜尾巴写进本镜潜空间前缀，并生成前缀重掩膜。

    返回 (带前缀的潜空间, 运行信息)。重掩膜的 MODEL 由 install_continue_remask 补。
    """
    from .h3_latent_continue import apply_latent_continue

    ctx = snap_context_frames(context_frames)
    seam = clamp_context_redraw(context_redraw)
    pixels = _as_pixel_tensor(tail_frames)
    if prev_av_latent is None and pixels is None:
        raise ValueError("段间引导（引导+重绘）需要上一镜的音画潜空间或尾帧画面。")
    no_audio = has_no_audio_marker(prev_av_latent)
    new_latent, trim_frames, prev_export_trim = apply_latent_continue(
        latent,
        prev_av=prev_av_latent,
        prev_tail=pixels,
        vae=vae,
        context_length=ctx,
        context_end_frame=context_end_frame,
        pin_audio=bool(pin_audio) and not no_audio,
        context_audio=context_audio,
        audio_vae=audio_vae,
        seam_min_mask=seam,
    )
    info = {
        "mode": "continue",
        "context_frames": ctx,
        "seam_min_mask": seam,
        "trim_frames": int(trim_frames),
        "prev_export_trim": int(prev_export_trim),
        "pin_audio": bool(pin_audio) and not no_audio,
        "context_audio_supplied": context_audio is not None,
        "source": "latent" if prev_av_latent is not None else "pixels",
    }
    return new_latent, info


def trim_context_prefix(
    images,
    audio,
    trim_frames: int,
    *,
    fps: float = FPS,
    match_tail: bool = True,
):
    """裁掉解码后成片前面的上下文前缀（画面与声音同步裁）。

    画面按帧数裁，声音按同样时长裁，并把声音长度对齐到画面长度，
    保证裁完之后音画仍然同步。
    """
    from .h3_motion_context import trim_context_prefix as _trim_context_prefix

    return _trim_context_prefix(images, audio, trim_frames, fps=fps, match_tail=match_tail)


def install_continue_remask(model, latent: dict, sigmas=None):
    """给克隆 MODEL 装上与噪声表匹配的前缀重掩膜（continue 路径专用）。

    sigmas 传 None 时退化为静态遮罩（接缝按重绘幅度整体放行）。
    """
    from .h3_latent_continue import install_continue_prefix_remask

    if model is None or latent is None:
        return model
    return install_continue_prefix_remask(model, latent, sigmas)


__all__ = [
    "CONTEXT_FRAME_CHOICES",
    "CONTEXT_MODES",
    "CONTEXT_REDRAW_MAX",
    "CONTEXT_REDRAW_MIN",
    "DEFAULT_CONTEXT_FRAMES",
    "DEFAULT_CONTEXT_MODE",
    "DEFAULT_CONTEXT_REDRAW",
    "FPS",
    "H3_FRAME_BASE",
    "H3_FRAME_STRIDE",
    "NO_AUDIO_MARKER",
    "apply_continue_context",
    "apply_guide_context",
    "build_context_latent_from_frames",
    "build_probe_av_latent",
    "canvas_matches",
    "canvas_of_latent",
    "clamp_context_redraw",
    "describe_context_plan",
    "frames_for_duration",
    "has_no_audio_marker",
    "install_continue_remask",
    "minimax_align_frame_count",
    "normalize_context_mode",
    "plan_segment_context",
    "slice_tail_av_latent",
    "snap_context_frames",
    "trim_context_prefix",
]
