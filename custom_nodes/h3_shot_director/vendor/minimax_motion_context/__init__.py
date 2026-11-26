"""MiniMax H3 运动上下文（段间引导）vendor 包。

ported from comfyui_minimaxh3_director (Apache-2.0)。

包内文件：
  h3_context_patches.py      原样移植：官方 conditioning 的上下文载荷补丁
  h3_motion_context.py       原样移植：guide 路径（上下文帧选择、尾帧编码、音频上下文）
  h3_latent_continue.py      原样移植：continue 路径（前缀重掩膜 + 接缝重绘）
  segment_continuity_bridge.py 本项目适配层：把 plan/segment 结构换成逐镜结构

导入本包不会触发任何 ComfyUI 运行时依赖；comfy.ldm.minimax.model 等依赖
在真正需要时才惰性导入（补丁也只在第一次用到段间引导时才安装）。
"""

from __future__ import annotations

import importlib
from typing import Any

_SUBMODULES = (
    "h3_context_patches",
    "h3_latent_continue",
    "h3_motion_context",
    "segment_continuity_bridge",
)

__all__ = list(_SUBMODULES)


def __getattr__(name: str) -> Any:
    """惰性导入子模块：import 本包不会拉起 torch / comfy 的重量级依赖。"""
    if name in _SUBMODULES:
        return importlib.import_module("." + name, __name__)
    raise AttributeError("module " + __name__ + " has no attribute " + name)


def __dir__() -> list[str]:
    return sorted(set(list(globals().keys()) + list(_SUBMODULES)))
