"""镜与镜之间卸载模型、清空显存（顺序屏障 + 兜底）。

**现在的主卸载点在成片生成器里**：每个镜头按「编码 → 采样 → 解码」分阶段
加载、分阶段卸载，语言核心与主模型不会同时挂在显存里（见
``h3_five_mode_nodes._stage_load_*``）。这个节点保留下来负责两件事：

1. **顺序屏障**：下一镜的成片内核接它的输出，保证两镜不会并发加载权重；
2. **兜底卸载**：策略选「每镜都卸载」时，镜间再清一次。

它同时充当顺序屏障：下一镜的成片内核节点把本节点的输出接在
``barrier`` 输入上，于是 ComfyUI 一定先跑完这一镜、清完显存，再加载下一镜。
"""

from __future__ import annotations

import gc
import json
import logging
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


def unload_all_models(stage: str = "") -> dict[str, Any]:
    """卸载 ComfyUI 已加载的全部模型并清空显存，返回一份简报。

    ``stage`` 只用于日志，例如「编码后 / 采样后 / 解码后」。
    单独抽出来是为了能脱机测试（不碰 ComfyUI 运行时也能验证行为）。
    """

    report: dict[str, Any] = {"unloaded": 0, "vram_mb": 0.0}
    try:
        import comfy.model_management as model_management

        # 先数再卸：卸完再数永远是 0，报告会误导成「什么也没卸」。
        loaded = getattr(model_management, "loaded_models", None)
        if callable(loaded):
            try:
                report["unloaded"] = len(loaded())
            except Exception:  # noqa: BLE001 - 旧版本签名不同，数量拿不到就算了
                pass
        model_management.unload_all_models()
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
    # 给控制台留一条我们自己的账：ComfyUI 的 "0 models unloaded." 是它在
    # load_models_gpu 里打的，跟我们这次卸载无关，别让两句话混在一起。
    label = f"{stage}卸载" if stage else "阶段卸载"
    if report.get("unloaded"):
        logging.info(
            "[H3SD] %s：%s 个模型，剩余显存 %.0f MB",
            label,
            report["unloaded"],
            report.get("vram_mb", 0.0),
        )
    else:
        logging.info("[H3SD] %s：没有已加载模型（上一段已清空）", label)
    if report.get("error"):
        logging.warning("[H3SD] %s出错：%s", label, report["error"])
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
                io.Boolean.Input(
                    "unload",
                    display_name="执行卸载",
                    default=True,
                    optional=True,
                    label_on="卸载",
                    label_off="只当屏障",
                    tooltip=(
                        "关掉＝不卸载，只保留顺序屏障，防止两镜并发抢显存。"
                        "成片生成器已按阶段自行卸载，这里主要是镜与镜之间的兜底。"
                    ),
                ),
            ],
            outputs=[io.String.Output(display_name="卸载报告")],
        )

    @classmethod
    def execute(cls, video=None, unload=True):
        started = time.perf_counter()
        if not unload:
            # 顺序屏障模式：不碰已加载模型，只把上一镜和下一镜隔开。
            payload = {
                "brand": BRAND,
                "schema": "shot-director/unload-models-v1.1",
                "status": "仅作顺序屏障（未卸载模型）",
                "seconds": round(time.perf_counter() - started, 3),
                "unloaded": 0,
                "vram_mb": 0.0,
            }
            return io.NodeOutput(json.dumps(payload, ensure_ascii=False, indent=2))
        result = unload_all_models("镜间")
        payload = {
            "brand": BRAND,
            "schema": "shot-director/unload-models-v1.1",
            "status": (
                "已卸载模型并清空显存"
                if result.get("unloaded")
                else "镜间无需卸载（生成器已按阶段清空）"
            ),
            "seconds": round(time.perf_counter() - started, 3),
            **result,
        }
        return io.NodeOutput(json.dumps(payload, ensure_ascii=False, indent=2))


__all__ = ["H3SDUnloadModels", "unload_all_models"]
