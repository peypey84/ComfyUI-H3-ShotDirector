"""ComfyUI ``comfy_execution.graph_utils`` 的测试桩。

只实现建图器用到的部分：``node()`` 建节点、``Node.out()`` 返回连线标记、
``finalize()`` 导出成 ComfyUI 认的 prompt 结构。

连线标记的形状和真实现保持一致：``[节点ID, 输出序号]``。
"""

from __future__ import annotations

from typing import Any


class Node:
    def __init__(self, node_id: str, class_type: str, inputs: dict[str, Any]) -> None:
        self.id = node_id
        self.class_type = class_type
        self.inputs = inputs

    def out(self, index: int) -> list[Any]:
        return [self.id, index]

    def set_input(self, key: str, value: Any) -> None:
        if value is None:
            self.inputs.pop(key, None)
        else:
            self.inputs[key] = value

    def get_input(self, key: str) -> Any:
        return self.inputs.get(key)

    def serialize(self) -> dict[str, Any]:
        return {"class_type": self.class_type, "inputs": dict(self.inputs)}


class GraphBuilder:
    def __init__(self, prefix: str | None = None) -> None:
        self.prefix = prefix or ""
        self.nodes: dict[str, Node] = {}
        self.id_gen = 1

    def node(self, class_type: str, id: str | None = None, **kwargs: Any) -> Node:
        node_id = id or str(self.id_gen)
        if id is None:
            self.id_gen += 1
        node_id = self.prefix + node_id
        if node_id in self.nodes:
            return self.nodes[node_id]
        node = Node(node_id, class_type, kwargs)
        self.nodes[node_id] = node
        return node

    def lookup_node(self, id: str) -> Node | None:
        return self.nodes.get(self.prefix + id)

    def finalize(self) -> dict[str, Any]:
        return {node_id: node.serialize() for node_id, node in self.nodes.items()}
