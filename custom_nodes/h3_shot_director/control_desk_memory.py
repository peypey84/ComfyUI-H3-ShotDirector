"""一镜结束后卸载模型、清空显存。

**为什么需要它**：批量生成时所有分镜在同一个 ComfyUI 任务里跑，
每镜的「成片内核」节点会把自己的权重加载到显存。
ComfyUI 自己的显存管理只在「装不下的时候」才卸载旧模型
（``comfy/model_management.py`` 的 ``free_memory``），
所以上一镜的 FL2VA 权重可能还挂在显存里，下一镜的 REF2VA 权重又进来了——
两份大权重同时驻留，12GB 显存的机器就会 OOM。

这个节点把顺序钉死：

```
镜头N 成片导出 ──▶ 卸载模型并清显存 ──▶ 镜头N+1 成片内核（加载下一镜的权重）
```

它同时充当**顺序屏障**：下一镜的成片内核节点把本节点的输出接在
``barrier`` 输入上，于是 ComfyUI 一定先跑完这一镜、清完显存，再加载下一镜。
"""

from __future__ import annotations

import gc
import json
import time
from typing import Any

from comfy_api.latest import io

try:
    from .brand import BRAND, CATEGORY_ROOT, NODE_PREFIX
except ImportError:  # direct pure-module tests
    from brand import BRAND, CATEGORY_ROOT, NODE_PREFIX  # type: ignore[no-redef]


def _display(english: str, chinese: str) -> str:
    """节点显示名：``ShotDirector_<英文标识>|<中文名>``。"""

    return f"{NODE_PREFIX}{english}|{chinese}"


def unload_all_models() -> dict[str, Any]:
    """卸载 ComfyUI 已加载的全部模型并清空显存，返回一份简报。

    单独抽出来是为了能脱机测试（不碰 ComfyUI 运行时也能验证行为）。
    """

    report: dict[str, Any] = {"unloaded": 0, "vram_mb": 0.0}
    try:
        import comfy.model_management as model_management

        model_management.unload_all_models()
        report["unloaded"] = len(getattr(model_management, "loaded_models", lambda **_: [])())
    except Exception as error:  # noqa: BLE001 - 卸载失败不该让整轮生成崩掉
        report["error"] = str(error)
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            report["vram_mb"] = round(torch.cuda.memory_allocated() / (1024**2), 2)
    except Exception as error:  # noqa: BLE001
        report.setdefault("error", str(error))
    return report


class H3SDUnloadModels(io.ComfyNode):
    """Free the models and VRAM between shots."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="H3SD_UnloadModels",
            display_name=_display("UnloadModels", "卸载模型并清显存"),
            category=CATEGORY_ROOT,
            description=(
                "一镜结束后卸载已加载的模型并清空显存，"
                "避免下一镜（尤其不同模式家族）同时挂载两份权重导致显存不足。"
                "它同时是顺序屏障：下一镜的成片内核会等它跑完再加载模型。"
            ),
            inputs=[
                io.Video.Input(
                    "video",
                    display_name="上一镜成片（顺序屏障）",
                    optional=True,
                    tooltip="接上一镜的成片输出：接上之后本节点一定在那一镜之后执行。",
                ),
            ],
            outputs=[io.String.Output(display_name="卸载报告")],
        )

    @classmethod
    def execute(cls, video=None):
        started = time.perf_counter()
        result = unload_all_models()
        payload = {
            "brand": BRAND,
            "schema": "shot-director/unload-models-v1.0",
            "status": "已卸载模型并清空显存",
            "seconds": round(time.perf_counter() - started, 3),
            **result,
        }
        return io.NodeOutput(json.dumps(payload, ensure_ascii=False, indent=2))


__all__ = ["H3SDUnloadModels", "unload_all_models"]
