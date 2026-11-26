"""段间引导（运动上下文）节点。

把上一镜的尾巴钉进本镜开头，实现「镜间衔接」。实现来自 vendor/minimax_motion_context
（ported from comfyui_minimaxh3_director, Apache-2.0），本文件只做节点外壳。

两个节点：
  H3SD_H3MotionContextGuide  把上一镜音画潜空间 + 本镜条件 → 带上下文的条件
  H3SD_H3MotionContextTail   从上一镜音画潜空间切出尾部若干帧作为上下文潜空间
"""

from __future__ import annotations

import json
from typing import Any

from comfy_api.latest import io

from .brand import BRAND, CATEGORY_ROOT, NODE_PREFIX
from .vendor.minimax_motion_context import segment_continuity_bridge as bridge


CATEGORY = f"{CATEGORY_ROOT}/H3段间引导"


def _display(english: str, chinese: str) -> str:
    """节点显示名：ShotDirector_<英文标识>|<中文名>（与 h3_five_mode_nodes 同款约定）。"""
    return f"{NODE_PREFIX}{english}|{chinese}"


class H3SDH3MotionContextGuide(io.ComfyNode):
    """把上一镜的尾巴作为上下文钉进本镜开头（镜间衔接）。"""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3MotionContextGuide",
            display_name=_display("H3MotionContextGuide", "段间引导（运动上下文）"),
            category=CATEGORY,
            description=(
                "把上一镜的音画潜空间钉进本镜条件，实现镜间衔接。"
                "引导＝硬锁上一镜尾巴（接缝硬）；引导+重绘＝前缀重掩膜重画接缝。"
            ),
            inputs=[
                io.Latent.Input(
                    "prev_av_latent",
                    display_name="上一镜音画潜空间",
                    optional=True,
                    tooltip="上一镜生成器的音画潜空间输出，也可接 H3SD_H3MotionContextTail 的上下文潜空间。",
                ),
                io.Conditioning.Input("positive", display_name="本镜正向条件"),
                io.Conditioning.Input("negative", display_name="本镜负向条件"),
                io.Int.Input(
                    "context_frames",
                    display_name="上下文帧数",
                    default=bridge.DEFAULT_CONTEXT_FRAMES,
                    min=5,
                    max=56,
                    step=17,
                    tooltip="官方支持 5 / 22 / 39 / 56 四档，取值会自动吸附到最近一档。",
                ),
                io.Combo.Input(
                    "context_mode",
                    display_name="引导方式",
                    options=list(bridge.CONTEXT_MODES),
                    default=bridge.DEFAULT_CONTEXT_MODE,
                    tooltip="guide＝引导（硬锁接缝）；continue＝引导+重绘（按重绘幅度重画接缝）。",
                ),
                io.Float.Input(
                    "context_redraw",
                    display_name="接缝重绘幅度",
                    default=bridge.DEFAULT_CONTEXT_REDRAW,
                    min=bridge.CONTEXT_REDRAW_MIN,
                    max=bridge.CONTEXT_REDRAW_MAX,
                    step=0.05,
                    tooltip="只在引导+重绘时生效；0＝硬锁接缝，数值越大重绘越多。",
                ),
                io.Latent.Input(
                    "current_latent",
                    display_name="本镜音画潜空间",
                    optional=True,
                    tooltip="本镜导演器产出的音画潜空间，用于对齐画布与总帧数。",
                ),
                io.Vae.Input(
                    "vae",
                    display_name="画面核心",
                    optional=True,
                    tooltip="尾帧重编码兜底时需要（用尾帧画面作为上下文时）。",
                ),
                io.Image.Input(
                    "tail_frames",
                    display_name="上一镜尾帧（兜底）",
                    optional=True,
                    tooltip="上一镜不在本次运行内时，可从磁盘成片取尾帧作为上下文。",
                ),
                io.Model.Input(
                    "model",
                    display_name="模型",
                    optional=True,
                    tooltip="引导+重绘时用来装前缀重掩膜（返回克隆后的模型）。",
                ),
                io.Int.Input(
                    "current_frame_count",
                    display_name="本镜总帧数",
                    default=0,
                    min=0,
                    max=3600,
                    step=17,
                    tooltip="没接本镜潜空间时用它推算画布与总帧数；0＝未知。",
                ),
            ],
            outputs=[
                io.Conditioning.Output("positive", display_name="本镜正向条件"),
                io.Conditioning.Output("negative", display_name="本镜负向条件"),
                io.Latent.Output("context_latent", display_name="带上下文潜空间"),
                io.Model.Output("context_model", display_name="重掩膜模型"),
            ],
        )

    @classmethod
    def execute(
        cls,
        prev_av_latent=None,
        positive=None,
        negative=None,
        context_frames=bridge.DEFAULT_CONTEXT_FRAMES,
        context_mode=bridge.DEFAULT_CONTEXT_MODE,
        context_redraw=bridge.DEFAULT_CONTEXT_REDRAW,
        current_latent=None,
        vae=None,
        tail_frames=None,
        model=None,
        current_frame_count=0,
    ):
        ctx = bridge.snap_context_frames(context_frames)
        mode = bridge.normalize_context_mode(context_mode)
        redraw = bridge.clamp_context_redraw(context_redraw)
        report: dict[str, Any] = {
            "brand": BRAND,
            "schema": "h3sd-h3/motion-context-v1.0",
            "context_mode": mode,
            "context_frames": ctx,
            "context_redraw": redraw,
            "applied": False,
        }

        if mode == "continue":
            if current_latent is None:
                raise ValueError("段间引导（引导+重绘）需要本镜音画潜空间。")
            new_latent, info = bridge.apply_continue_context(
                latent=current_latent,
                prev_av_latent=prev_av_latent,
                tail_frames=tail_frames,
                vae=vae,
                context_frames=ctx,
                context_redraw=redraw,
            )
            new_model = model
            if model is not None:
                new_model = bridge.install_continue_remask(model, new_latent, None)
            report.update(info)
            report["applied"] = True
            return io.NodeOutput(positive, negative, new_latent, new_model)

        if prev_av_latent is None and tail_frames is None:
            raise ValueError("段间引导需要上一镜的音画潜空间，或上一镜尾帧画面。")
        new_positive, info = bridge.apply_guide_context(
            positive=positive,
            prev_av_latent=prev_av_latent,
            tail_frames=tail_frames,
            vae=vae,
            current_latent=current_latent,
            current_frame_count=int(current_frame_count or 0),
            context_frames=ctx,
        )
        report.update(info)
        report["applied"] = True
        return io.NodeOutput(new_positive, negative, current_latent, model)


class H3SDH3MotionContextTail(io.ComfyNode):
    """从上一镜的音画潜空间取尾部若干帧，作为本镜的上下文潜空间。"""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_H3MotionContextTail",
            display_name=_display("H3MotionContextTail", "上一镜尾帧上下文"),
            category=CATEGORY,
            description=(
                "从上一镜的音画潜空间切出尾部若干帧作为上下文潜空间；"
                "上一镜不在本次运行内时，可用尾帧经画面核心重编码兜底（无音轨）。"
            ),
            inputs=[
                io.Latent.Input(
                    "prev_av_latent",
                    display_name="上一镜音画潜空间",
                    optional=True,
                    tooltip="上一镜生成器的音画潜空间输出。",
                ),
                io.Int.Input(
                    "context_frames",
                    display_name="上下文帧数",
                    default=bridge.DEFAULT_CONTEXT_FRAMES,
                    min=5,
                    max=56,
                    step=17,
                    tooltip="官方支持 5 / 22 / 39 / 56 四档，取值会自动吸附到最近一档。",
                ),
                io.Vae.Input(
                    "vae",
                    display_name="画面核心",
                    optional=True,
                    tooltip="尾帧重编码兜底时需要。",
                ),
                io.Image.Input(
                    "tail_frames",
                    display_name="上一镜尾帧（兜底）",
                    optional=True,
                    tooltip="上一镜不在本次运行内时，可从磁盘成片取尾帧。",
                ),
            ],
            outputs=[
                io.Latent.Output("context_latent", display_name="上下文潜空间"),
                io.String.Output("context_report", display_name="上下文报告"),
            ],
        )

    @classmethod
    def execute(
        cls,
        prev_av_latent=None,
        context_frames=bridge.DEFAULT_CONTEXT_FRAMES,
        vae=None,
        tail_frames=None,
    ):
        ctx = bridge.snap_context_frames(context_frames)
        info: dict[str, Any] = {
            "brand": BRAND,
            "schema": "h3sd-h3/motion-context-tail-v1.0",
            "context_frames": ctx,
        }
        if prev_av_latent is not None:
            latent = bridge.slice_tail_av_latent(prev_av_latent, ctx)
            info["source"] = "latent"
            info["has_audio"] = True
        elif tail_frames is not None:
            if vae is None:
                raise ValueError("尾帧重编码兜底需要画面核心（vae）。")
            latent = bridge.build_context_latent_from_frames(tail_frames, vae)
            info["source"] = "pixels"
            info["has_audio"] = False
        else:
            raise ValueError("需要上一镜的音画潜空间，或上一镜尾帧画面。")
        return io.NodeOutput(latent, json.dumps(info, ensure_ascii=False, indent=2))


__all__ = [
    "H3SDH3MotionContextGuide",
    "H3SDH3MotionContextTail",
]
