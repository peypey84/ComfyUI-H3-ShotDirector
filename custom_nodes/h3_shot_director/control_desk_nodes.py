"""H3 镜导台的唯一公开节点。

本模块只负责三件事：把界面保存的状态解析成 v2、把 v2 翻译成展开图、
把展开图的输出交回界面。真正的状态模型在 ``control_desk_state``，
真正的建图逻辑在 ``control_desk_graph``。
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from comfy_api.latest import io

from .brand import BRAND, CATEGORY_ROOT, NODE_PREFIX, PUBLIC_NODE_ID
from .control_desk_graph import build_control_desk_graph, summarize_control_desk_plan
from .control_desk_state import (
    BRAND,
    CONTROL_DESK_SCHEMA,
    PRODUCT_VERSION,
    default_control_desk_state,
    parse_control_desk_state,
)


CATEGORY = CATEGORY_ROOT


def _display(english: str, chinese: str) -> str:
    """节点显示名：``ShotDirector_<英文标识>|<中文名>``。

    英文标识取节点 id 去掉 ``H3SD_`` 前缀后的部分，
    这样画布上、节点菜单里都能一眼看出是哪个节点。
    """

    return f"{NODE_PREFIX}{english}|{chinese}"


DEFAULT_CONTROL_DESK_STATE_JSON = json.dumps(
    default_control_desk_state(), ensure_ascii=False, separators=(",", ":"), sort_keys=True
)


class H3SDShotDirector(io.ComfyNode):
    """The one public node for the independent ShotDirector / H3镜导台 workbench."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=PUBLIC_NODE_ID,
            # 公开节点就是产品本身：显示名直接用「英文名|中文名」。
            display_name="ShotDirector|H3镜导台",
            category=CATEGORY,
            description=(
                "独立的 H3镜导台（ShotDirector）：多分镜编排、逐镜参数与素材、上下镜衔接、"
                "单镜重生成、成片库与批量素材导入都在这一个节点里完成。"
            ),
            search_aliases=[
                "ShotDirector",
                "H3镜导台",
                "H3SD总控台",
                "分镜工作台",
                "H3工作台",
                "H3-ShotDirector",
                "H3ShotDesk",
            ],
            inputs=[
                io.String.Input(
                    "ui_state",
                    display_name="总控台状态（由界面保存）",
                    multiline=True,
                    default=DEFAULT_CONTROL_DESK_STATE_JSON,
                    advanced=True,
                    socketless=True,
                    tooltip=(
                        "只保存参数、相对输入文件名和相对输出记录，"
                        "不保存媒体内容、密钥或绝对路径。"
                    ),
                )
            ],
            outputs=[
                io.Video.Output(id="video", display_name="最终视频"),
                io.Image.Output(id="images", display_name="成片画面"),
                io.Audio.Output(id="audio", display_name="成片声音"),
                io.String.Output(id="report", display_name="本镜生成报告"),
                io.String.Output(id="plan", display_name="逐镜计划摘要"),
            ],
            is_output_node=True,
            not_idempotent=True,
            enable_expand=True,
        )

    @classmethod
    def execute(cls, ui_state: str = DEFAULT_CONTROL_DESK_STATE_JSON):
        state = parse_control_desk_state(ui_state)
        graph, outputs = build_control_desk_graph(state)
        plan = summarize_control_desk_plan(state)
        return io.NodeOutput(
            outputs[0],
            outputs[1],
            outputs[2],
            outputs[3],
            json.dumps(plan, ensure_ascii=False, indent=2),
            expand=graph,
        )


class LegacyH3ShotDeskNode(H3SDShotDirector):
    """旧 node_id 的兼容别名：让改名前保存的画布与工作流仍可打开。

    公开节点从 ``H3ShotDesk`` 改名为 ``H3-ShotDirector`` 之后，
    旧工作流 JSON 的 ``type`` 字段里写的还是 ``H3ShotDesk``。
    ComfyUI 按 ``schema.node_id`` 建注册表（``nodes.py`` 的
    ``NODE_CLASS_MAPPINGS[schema.node_id] = node_cls``），
    所以同一个实现换一个新 node_id 再注册一次即可让旧工作流继续认节点。

    这里只改 node_id 与显示名，输入输出与执行逻辑完全继承公开节点。
    """

    @classmethod
    def define_schema(cls):
        schema = super().define_schema()
        schema.node_id = "H3ShotDesk"
        schema.display_name = "ShotDirector|H3镜导台（旧版别名）"
        return schema


UNIFIED_CONTROL_DESK_NODE_CLASSES = [H3SDShotDirector, LegacyH3ShotDeskNode]


__all__ = [
    "CONTROL_DESK_SCHEMA",
    "DEFAULT_CONTROL_DESK_STATE_JSON",
    "H3SDShotDirector",
    "LegacyH3ShotDeskNode",
    "PRODUCT_VERSION",
    "UNIFIED_CONTROL_DESK_NODE_CLASSES",
    "default_control_desk_state",
    "parse_control_desk_state",
]
