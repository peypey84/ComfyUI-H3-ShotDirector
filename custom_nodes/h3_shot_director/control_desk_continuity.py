"""跨次运行的上下镜衔接支持。

「尾帧续镜」需要拿到上一镜的最后一帧。当上一镜和当前镜在同一次运行里时，
建图器直接用上一镜裁切后的成片画面做内存级承接；只有当上一镜不在本次运行
范围内时，才需要回到磁盘上已保存的成片文件里取最后一帧——这正是本模块的职责。
"""

from __future__ import annotations

import os
from typing import Any

import folder_paths
from comfy_api.latest import io


from .brand import BRAND, CATEGORY_ROOT


CATEGORY = CATEGORY_ROOT


def resolve_output_video_path(value: Any) -> str:
    """把界面记录的相对路径解析成输出目录下的绝对路径。"""

    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("成片文件路径为空，无法承接上一镜尾帧")
    if os.path.isabs(raw):
        candidate = os.path.abspath(raw)
        if not os.path.isfile(candidate):
            raise ValueError(f"成片文件不存在：{raw}")
        return candidate
    output_dir = os.path.abspath(folder_paths.get_output_directory())
    candidate = os.path.abspath(os.path.join(output_dir, raw))
    if not candidate.startswith(output_dir + os.sep) and candidate != output_dir:
        raise ValueError("成片文件必须位于ComfyUI输出目录内")
    if not os.path.isfile(candidate):
        raise ValueError(f"成片文件不存在：{raw}")
    return candidate


def decode_last_frame(path: str) -> tuple[Any, float]:
    """解码视频的最后一帧，返回 (numpy RGB 数组, 帧率)。"""

    import av
    import numpy as np

    container = av.open(path)
    try:
        if not container.streams.video:
            raise ValueError("成片文件里没有视频轨")
        stream = container.streams.video[0]
        fps = 24.0
        try:
            if stream.average_rate:
                fps = float(stream.average_rate)
        except (TypeError, ValueError):
            fps = 24.0
        last = None
        for frame in container.decode(stream):
            last = frame
        if last is None:
            raise ValueError("成片文件里没有可解码的画面")
        image = last.to_ndarray(format="rgb24")
    finally:
        container.close()
    return np.asarray(image, dtype=np.uint8), fps


class H3SDOutputVideoLastFrame(io.ComfyNode):
    """Take the last frame of an already saved master video."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_OutputVideoLastFrame",
            display_name="ShotDirector_OutputVideoLastFrame|已保存成片取尾帧",
            category=CATEGORY,
            description=(
                "从ComfyUI输出目录中已保存的成片视频里取出最后一帧，"
                "作为下一镜的承接首帧。只在上一镜不在本次生成范围内时使用。"
            ),
            inputs=[
                io.String.Input(
                    "video_path",
                    display_name="成片文件（输出目录相对路径）",
                    default="",
                    tooltip="总控台记录的上一镜成片文件名，相对ComfyUI输出目录。",
                ),
            ],
            outputs=[
                io.Image.Output(display_name="尾帧"),
                io.Float.Output(display_name="帧率"),
            ],
        )

    @classmethod
    def execute(cls, video_path):
        import torch

        path = resolve_output_video_path(video_path)
        image, fps = decode_last_frame(path)
        tensor = torch.from_numpy(image.astype("float32") / 255.0).unsqueeze(0)
        return io.NodeOutput(tensor, float(fps))


OUTPUT_VIDEO_LAST_FRAME_NODE_CLASSES = [H3SDOutputVideoLastFrame]


__all__ = [
    "OUTPUT_VIDEO_LAST_FRAME_NODE_CLASSES",
    "decode_last_frame",
    "resolve_output_video_path",
]
