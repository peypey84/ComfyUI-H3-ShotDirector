"""建图引用的节点类型必须都已经注册。

这是个真出过的坑：段间引导的兜底路径要建 ``H3SD_VisionCoreLoader``，
但那个节点只有类定义、没进 ``__init__.py`` 的注册清单——
平时跑不到那条路径，一到「单镜重生成 + 段间引导」就整条任务建不出图。

本机没有 ComfyUI 运行时，不能真的 import ``__init__.py`` 去数注册表，
所以这里用静态方式核对：建图器里 ``graph.node("类型", ...)`` 引用的每一个
类型，都必须能在扩展里找到对应的 ``node_id`` 定义。
"""

from __future__ import annotations

import re
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"

#: 建图器里写死的节点类型。
GRAPH_NODE_TYPES = re.compile(r'graph\.node\(\s*"([A-Za-z0-9_]+)"')

#: 节点 schema 里的 node_id 定义。
NODE_ID_PATTERN = re.compile(r'node_id\s*=\s*"([A-Za-z0-9_]+)"')

#: 生成器/导演台节点把 node_id 写成类属性再传给 schema。
CLASS_NODE_ID_PATTERN = re.compile(r'^\s*NODE_ID\s*=\s*"([A-Za-z0-9_]+)"', re.M)

#: 有些节点把 node_id 作为位置参数传给 schema（``_balanced_generator_schema("H3SD_…")``），
#: 抓不到 ``node_id=``。凡是以 ``H3SD_`` 开头的字面量都算本扩展的节点标识。
ANY_H3SD_LITERAL = re.compile(r'"(H3SD_[A-Za-z0-9_]+)"')

#: ComfyUI 自带的节点（不是本扩展的，不用注册）。
COMFYUI_BUILTIN_NODES = {"ImageFromBatch"}


def _defined_node_ids() -> set[str]:
    found: set[str] = set()
    for path in sorted(EXT_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8-sig")
        found.update(NODE_ID_PATTERN.findall(text))
        found.update(CLASS_NODE_ID_PATTERN.findall(text))
        found.update(ANY_H3SD_LITERAL.findall(text))
    return found


def _referenced_node_types() -> set[str]:
    text = (EXT_DIR / "control_desk_graph.py").read_text(encoding="utf-8-sig")
    found = set(GRAPH_NODE_TYPES.findall(text))
    # 模式字典里的**值**也是建图时真会建的节点（键是模式名，不是节点类型）。
    for match in re.finditer(r'MODE_(?:DIRECTORS|GENERATORS)\s*=\s*\{(.*?)\}', text, re.S):
        for line in match.group(1).splitlines():
            if ":" not in line:
                continue
            found.update(re.findall(r'"([A-Za-z0-9_]+)"', line.split(":", 1)[1]))
    return found


def test_every_referenced_node_type_is_defined():
    defined = _defined_node_ids()
    referenced = _referenced_node_types() - COMFYUI_BUILTIN_NODES
    missing = sorted(referenced - defined)
    assert not missing, (
        "建图器引用了没有注册的节点类型：" + ", ".join(missing)
        + "。补进 __init__.py 的 INTERNAL_NODE_CLASSES，否则那条路径会建不出图。"
    )


def test_the_registered_list_contains_the_segment_context_nodes():
    """注册清单里必须有段间引导的两个节点与画面核心加载器。"""

    init = (EXT_DIR / "__init__.py").read_text(encoding="utf-8-sig")
    for name in (
        "H3SDH3MotionContextGuide",
        "H3SDH3MotionContextTail",
        "H3SDVisionCoreLoader",
    ):
        assert name in init, f"__init__.py 里没有注册 {name}"


def test_the_chain_reports_carry_the_stage():
    """链路阶段要出现在各节点的运行报告里。

    计划里的阶段：排队 → 加载方案 → 条件构建 → 采样 → 解码 → 落盘/裁切。
    后端至少要能在报告里说清「这个节点干的是哪一段」，前端才有第二个信号源
    （它主要靠 ComfyUI 的节点事件反推阶段）。

    2026-12-11：成片内核不再一次性加载权重，改成只出「分阶段加载方案」；
    生成器把编码、采样、解码串完，报告阶段落在「已出片」。
    """

    nodes = (EXT_DIR / "nodes.py").read_text(encoding="utf-8-sig")
    five = (EXT_DIR / "h3_five_mode_nodes.py").read_text(encoding="utf-8-sig")

    assert '"stage": "加载方案"' in five, "成片内核报告里要带 stage"
    assert '"stage": "已出片"' in five, "生成器报告里要带 stage"
    assert '"stage": "裁切"' in nodes, "裁切报告里要带 stage"
    # 导出节点没有报告输出，阶段走成片账本回传。
    assert 'stage="落盘"' in nodes, "落盘阶段要记进成片账本"
