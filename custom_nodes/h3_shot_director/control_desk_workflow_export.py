"""H3 分镜工作流导出器。

把「总控台」和「逐模式完整原生工作流」写成 ComfyUI 前端能直接打开的工作流 JSON。

* ``H3_镜导台.json``：一个镜导台节点，承载全部多分镜能力；
* ``H3_<模式>_完整工作流.json``：把该模式内部真正会跑的节点全部摊在画布上，
  方便逐节点检查参数、单独重跑某一步、对比作者原版工作流。

节点结构直接来自运行时的 ``get_v1_info()``，所以工作流里的输入名、
输出名和连接关系永远和真实节点一致，不会因为改了节点定义就过期。
"""

from __future__ import annotations

import json
import os
from typing import Any, Iterable, Mapping

try:
    from .brand import BRAND, OUTPUT_ROOT, PRODUCT_NAME
except ImportError:  # direct pure-module tests
    from brand import BRAND, OUTPUT_ROOT, PRODUCT_NAME  # type: ignore[no-redef]

WORKFLOW_VERSION = 0.4

#: 会出现在画布上的「连接口」类型（不是控件）。
SOCKET_TYPES = {
    "IMAGE",
    "AUDIO",
    "VIDEO",
    "MASK",
    "MODEL",
    "CLIP",
    "VAE",
    "LATENT",
    "CONDITIONING",
    "CONTROL_NET",
    "UPSCALE_MODEL",
    "GLIGEN",
    "SAMPLER",
    "SIGMAS",
    "NOISE",
    "GUIDER",
    "SEED",
}

WORKFLOW_FILES = (
    ("H3_镜导台.json", "control_desk"),
    ("H3_文生音视频_完整工作流.json", "T2VA"),
    ("H3_首帧音视频_完整工作流.json", "I2VA"),
    ("H3_首尾帧音视频_完整工作流.json", "FL2VA"),
    ("H3_尾帧音视频_完整工作流.json", "L2VA"),
    ("H3_多参音视频_完整工作流.json", "Ref2VA"),
)

MODE_LABELS = {
    "T2VA": "文生音视频",
    "I2VA": "首帧音视频",
    "FL2VA": "首尾帧音视频",
    "L2VA": "尾帧音视频",
    "Ref2VA": "多参音视频",
}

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


# --------------------------------------------------------------------------- #
# 节点规格
# --------------------------------------------------------------------------- #
def _node_registry() -> dict[str, Any]:
    """收集本扩展与 ComfyUI 核心里会用到的节点类。"""

    from comfy_extras.nodes_primitive import String as PrimitiveStringNode

    from .control_desk_continuity import H3SDOutputVideoLastFrame
    from .control_desk_nodes import H3SDShotDirector
    from .h3_five_mode_nodes import (
        H3SDH3FL2VABalancedChineseDirector,
        H3SDH3FL2VABalancedGenerator,
        H3SDH3FiveImageReferenceManager,
        H3SDH3FullReferenceManager,
        H3SDH3I2VABalancedChineseDirector,
        H3SDH3I2VABalancedGenerator,
        H3SDH3KeyframeUpload,
        H3SDH3L2VABalancedChineseDirector,
        H3SDH3L2VABalancedGenerator,
        H3SDH3Ref2VABalancedChineseDirector,
        H3SDH3Ref2VABalancedGenerator,
        H3SDH3ReferenceVideoUpload,
        H3SDH3RuntimeCore,
        H3SDH3T2VABalancedChineseDirector,
        H3SDH3T2VABalancedGenerator,
        H3SDH3VideoReferenceManager,
    )
    from .nodes import (
        H3SDH3DurationTrim,
        H3SDH3ProductionProfile,
        H3SDH3QualityMasterExporter,
        H3SDProjectShotCard,
        H3SDReferenceAudioUpload,
        H3SDReferenceImageUpload,
        H3SDThreeReferenceAudioManager,
        H3SDWorkflowGuide,
    )

    classes = [
        H3SDShotDirector,
        H3SDH3ProductionProfile,
        H3SDProjectShotCard,
        H3SDWorkflowGuide,
        H3SDReferenceImageUpload,
        H3SDReferenceAudioUpload,
        H3SDThreeReferenceAudioManager,
        H3SDH3DurationTrim,
        H3SDH3QualityMasterExporter,
        H3SDH3KeyframeUpload,
        H3SDH3FiveImageReferenceManager,
        H3SDH3ReferenceVideoUpload,
        H3SDH3VideoReferenceManager,
        H3SDH3FullReferenceManager,
        H3SDH3T2VABalancedChineseDirector,
        H3SDH3I2VABalancedChineseDirector,
        H3SDH3FL2VABalancedChineseDirector,
        H3SDH3L2VABalancedChineseDirector,
        H3SDH3Ref2VABalancedChineseDirector,
        H3SDH3RuntimeCore,
        H3SDH3T2VABalancedGenerator,
        H3SDH3I2VABalancedGenerator,
        H3SDH3FL2VABalancedGenerator,
        H3SDH3L2VABalancedGenerator,
        H3SDH3Ref2VABalancedGenerator,
        H3SDOutputVideoLastFrame,
        PrimitiveStringNode,
    ]
    registry: dict[str, Any] = {}
    for node_class in classes:
        schema = node_class.define_schema()
        registry[schema.node_id] = node_class
    return registry


_REGISTRY: dict[str, Any] | None = None
_SPEC_CACHE: dict[str, dict[str, Any]] = {}


def _registry() -> dict[str, Any]:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = _node_registry()
    return _REGISTRY


def node_spec(node_type: str) -> dict[str, Any]:
    """把节点类解析成「输入/输出/控件」三段结构。"""

    if node_type in _SPEC_CACHE:
        return _SPEC_CACHE[node_type]
    node_class = _registry()[node_type]
    info = node_class.define_schema().get_v1_info(node_class)

    inputs: list[dict[str, Any]] = []
    widgets: list[dict[str, Any]] = []
    for section in ("required", "optional"):
        block = info.input.get(section) or {}
        for name, (input_type, options) in block.items():
            options = options or {}
            # 控件类型只有 INT/FLOAT/STRING/BOOLEAN/COMBO；其余大写类型都是连接口。
            is_socket = bool(options.get("forceInput")) or (
                str(input_type).isupper()
                and str(input_type) not in {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"}
            )
            if options.get("socketless"):
                is_socket = False
            entry = {
                "name": name,
                "type": str(input_type),
                "socket": is_socket,
                "optional": section == "optional",
                "default": options.get("default"),
                "options": options,
            }
            inputs.append(entry)
            if not is_socket:
                widgets.append(entry)

    outputs = []
    for index, output_type in enumerate(info.output or []):
        names = info.output_name or []
        name = names[index] if index < len(names) else str(output_type)
        outputs.append({"name": name or str(output_type), "type": str(output_type)})

    spec = {
        "node_id": node_type,
        "display_name": info.display_name,
        "category": info.category,
        "inputs": inputs,
        "widgets": widgets,
        "outputs": outputs,
        "output_node": bool(getattr(info, "output_node", False)),
    }
    _SPEC_CACHE[node_type] = spec
    return spec


# --------------------------------------------------------------------------- #
# 工作流构建器
# --------------------------------------------------------------------------- #
class WorkflowBuilder:
    """按 ComfyUI 前端的工作流格式拼装画布。"""

    def __init__(self) -> None:
        self.nodes: list[dict[str, Any]] = []
        self.links: list[list[Any]] = []
        self.groups: list[dict[str, Any]] = []
        self._by_id: dict[int, dict[str, Any]] = {}
        self._last_node_id = 0
        self._last_link_id = 0
        self._order = 0

    # -- 节点 ------------------------------------------------------------- #
    def add_node(
        self,
        node_type: str,
        pos: tuple[int, int],
        size: tuple[int, int] = (320, 220),
        widgets: Mapping[str, Any] | None = None,
        title: str | None = None,
        color: str | None = None,
        bgcolor: str | None = None,
        properties: Mapping[str, Any] | None = None,
    ) -> int:
        spec = node_spec(node_type)
        self._last_node_id += 1
        node_id = self._last_node_id
        self._order += 1

        inputs: list[dict[str, Any]] = []
        widget_values: list[Any] = []
        for entry in spec["inputs"]:
            if entry["socket"]:
                inputs.append({"name": entry["name"], "type": entry["type"], "link": None})
                continue
            value = entry["default"]
            if entry["type"] == "COMBO" and value is None:
                options = entry["options"].get("options") or []
                value = options[0] if options else ""
            if entry["type"] == "INT" and value is None:
                value = 0
            if entry["type"] == "FLOAT" and value is None:
                value = 0.0
            if entry["type"] == "BOOLEAN" and value is None:
                value = False
            if entry["type"] == "STRING" and value is None:
                value = ""
            if entry["options"].get("control_after_generate"):
                widget_values.append([value, "fixed"])
            else:
                widget_values.append(value)

        for name, value in (widgets or {}).items():
            index = next(
                (
                    position
                    for position, entry in enumerate(spec["widgets"])
                    if entry["name"] == name
                ),
                None,
            )
            if index is None:
                continue
            if isinstance(widget_values[index], list):
                widget_values[index] = [value, widget_values[index][1]]
            else:
                widget_values[index] = value

        outputs = [
            {"name": entry["name"], "type": entry["type"], "links": []}
            for entry in spec["outputs"]
        ]
        node: dict[str, Any] = {
            "id": node_id,
            "type": node_type,
            "pos": [int(pos[0]), int(pos[1])],
            "size": [int(size[0]), int(size[1])],
            "flags": {},
            "order": self._order,
            "mode": 0,
            "inputs": inputs,
            "outputs": outputs,
            "properties": {"Node name for S&R": node_type, **dict(properties or {})},
            "widgets_values": widget_values,
        }
        if title:
            node["title"] = title
        if color:
            node["color"] = color
        if bgcolor:
            node["bgcolor"] = bgcolor
        self.nodes.append(node)
        self._by_id[node_id] = node
        return node_id

    # -- 连线 ------------------------------------------------------------- #
    def input_index(self, node_id: int, name: str) -> int:
        node = self._by_id[node_id]
        for index, entry in enumerate(node["inputs"]):
            if entry["name"] == name:
                return index
        raise KeyError(f"节点 {node_id} 没有输入口 {name}")

    def connect(self, origin_id: int, origin_slot: int, target_id: int, target_name: str) -> int:
        target_index = self.input_index(target_id, target_name)
        origin = self._by_id[origin_id]
        target = self._by_id[target_id]
        link_type = origin["outputs"][origin_slot]["type"]
        self._last_link_id += 1
        link_id = self._last_link_id
        self.links.append(
            [link_id, origin_id, origin_slot, target_id, target_index, link_type]
        )
        target["inputs"][target_index]["link"] = link_id
        # 前端保存工作流时，输入口的 type 记录的是「这条连线的类型」，
        # 不是节点自己声明的类型（作者原版工作流也是这个写法）。
        target["inputs"][target_index]["type"] = link_type
        origin["outputs"][origin_slot]["links"].append(link_id)
        return link_id

    # -- 分组 ------------------------------------------------------------- #
    def add_group(self, title: str, bounding: tuple[int, int, int, int], color: str = "#3f5a6b") -> None:
        self.groups.append(
            {
                "id": len(self.groups) + 1,
                "title": title,
                "bounding": [int(value) for value in bounding],
                "color": color,
                "font_size": 24,
                "flags": {},
            }
        )

    # -- 导出 ------------------------------------------------------------- #
    def to_dict(self) -> dict[str, Any]:
        return {
            "last_node_id": self._last_node_id,
            "last_link_id": self._last_link_id,
            "nodes": self.nodes,
            "links": self.links,
            "groups": self.groups,
            "config": {},
            "extra": {"ds": {"scale": 0.7, "offset": [40, 40]}},
            "version": WORKFLOW_VERSION,
        }


# --------------------------------------------------------------------------- #
# 工作流生成
# --------------------------------------------------------------------------- #
def build_control_desk_workflow() -> dict[str, Any]:
    """生成「H3_镜导台」——一个节点承载全部多分镜能力。"""

    from .control_desk_state import default_control_desk_state

    builder = WorkflowBuilder()
    state = json.dumps(
        default_control_desk_state(), ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    builder.add_node(
        # 节点类型是内部标识（node_id）：公开节点已从 H3ShotDesk 改名为
        # H3-ShotDirector；旧画布仍由 control_desk_nodes 里的 legacy 别名节点兜底。
        "H3-ShotDirector",
        pos=(80, 80),
        size=(560, 340),
        widgets={"ui_state": state},
        title=f"{PRODUCT_NAME}｜{BRAND}",
        color="#2f5d75",
        bgcolor="#1d3d4c",
    )
    builder.add_group("H3 镜导台｜多分镜、逐镜参数、上下镜衔接、批量素材与成片库", (0, 0, 720, 480), "#2f5d75")
    return builder.to_dict()


def _add_guide(builder: WorkflowBuilder, pos: tuple[int, int], text: str) -> int:
    return builder.add_node(
        "H3SD_WorkflowGuide",
        pos=pos,
        size=(460, 180),
        widgets={"text": text},
        title="使用说明",
        color="#4a5f6d",
        bgcolor="#26333d",
    )


def build_mode_workflow(mode: str) -> dict[str, Any]:
    """生成某个模式的完整原生工作流。"""

    if mode not in MODE_GENERATORS:
        raise ValueError(f"不支持的模式：{mode}")
    builder = WorkflowBuilder()
    label = MODE_LABELS[mode]

    _add_guide(
        builder,
        (40, 40),
        f"H3 {label} 完整工作流\n\n"
        "这是总控台内部真正会跑的节点，逐个摊在画布上，方便逐节点检查与重跑。\n"
        "① 生产档位给出宽、高、帧数与步数；② 项目镜头卡给出输出前缀；\n"
        "③ 导演台把中文整理成 H3 导演稿；④ 成片内核加载模型；"
        "⑤ 一键成片负责条件生成与采样；⑥ 时长裁切对齐目标秒数；⑦ 母版保存 MP4。",
    )

    profile = builder.add_node(
        "H3SD_H3ProductionProfile",
        pos=(40, 260),
        size=(340, 260),
        widgets={
            "gpu": "自动检测GPU",
            "duration": "5秒",
            "steps_choice": "12步",
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
            "ref_image_size": "match",
        },
        title="① H3生产档位",
        color="#3c5a72",
        bgcolor="#22323f",
    )
    shot_card = builder.add_node(
        "H3SD_ProjectShotCard",
        pos=(40, 560),
        size=(340, 240),
        widgets={
            "project": f"H3_{label}",
            "episode": 1,
            "scene": 1,
            "shot": 1,
            "take": 1,
        },
        title="② 项目镜头卡",
        color="#3c5a72",
        bgcolor="#22323f",
    )
    builder.connect(profile, 4, shot_card, "duration_seconds")
    builder.connect(profile, 3, shot_card, "steps")

    director_x = 520
    director_y = 260
    director_widgets: dict[str, Any] = {
        "input_mode": "标准导演（推荐）",
        "content": "在这里用中文描述这个镜头的画面、动作、运镜、声音和结尾画面。",
        "overall_soundscape": "",
        "non_diegetic_music": "",
        # 禁止项：留空。工作台不再预填，导出的模板也不该替用户写约束。
        "constraints": "",
        "advanced_supplement": "",
        "shot_size": "自动/未指定",
        "camera_movement": "自动/未指定",
        "camera_speed": "自动/未指定",
        "motion_strength": "自动/未指定",
    }

    reference_pack = None
    if mode == "Ref2VA":
        image_upload = builder.add_node(
            "H3SD_ReferenceImageUpload",
            pos=(520, 60),
            size=(300, 160),
            widgets={"image": "example.png", "alias": "", "enabled": True},
            title="参考图上传（主角身份）",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        image_manager = builder.add_node(
            "H3SD_H3FiveImageReferenceManager",
            pos=(860, 60),
            size=(320, 320),
            title="H3九图参考管理",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        builder.connect(image_upload, 0, image_manager, "picture_1")

        video_upload = builder.add_node(
            "H3SD_H3ReferenceVideoUpload",
            pos=(520, 260),
            size=(300, 180),
            widgets={
                "video": "未选择视频",
                "enabled": False,
                "include_audio": False,
                "role": "动作与节奏",
            },
            title="参考视频上传（可选）",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        video_manager = builder.add_node(
            "H3SD_H3VideoReferenceManager",
            pos=(860, 420),
            size=(320, 220),
            title="H3三路参考视频管理",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        builder.connect(video_upload, 0, video_manager, "video_1")

        audio_upload = builder.add_node(
            "H3SD_ReferenceAudioUpload",
            pos=(520, 480),
            size=(300, 160),
            widgets={"audio": "未选择音频", "bound_subject_alias": ""},
            title="参考声音上传（可选）",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        audio_manager = builder.add_node(
            "H3SD_ThreeReferenceAudioManager",
            pos=(860, 680),
            size=(320, 220),
            widgets={"enabled": "禁止"},
            title="H3三路参考声音管理",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        builder.connect(audio_upload, 0, audio_manager, "audio_1")

        full_manager = builder.add_node(
            "H3SD_H3FullReferenceManager",
            pos=(1220, 60),
            size=(320, 200),
            title="H3全参考素材管理",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        builder.connect(image_manager, 0, full_manager, "image_pack")
        builder.connect(video_manager, 0, full_manager, "video_pack")
        builder.connect(audio_manager, 0, full_manager, "audio_pack")
        reference_pack = full_manager
        director_widgets["n_grid"] = "不使用N宫格"
        director_widgets["grid_order"] = "从左到右、从上到下"
        director_x = 1220
        director_y = 320

    director = builder.add_node(
        MODE_DIRECTORS[mode],
        pos=(director_x, director_y),
        size=(520, 520),
        widgets=director_widgets,
        title=f"{label}中文导演台｜{BRAND}",
        color="#294f69",
        bgcolor="#203747",
    )
    builder.connect(profile, 4, director, "duration_seconds")
    if reference_pack is not None:
        builder.connect(reference_pack, 0, director, "reference_pack")

    runtime = builder.add_node(
        "H3SD_H3RuntimeCore",
        pos=(1800, 260),
        size=(340, 220),
        widgets={
            "mode": PUBLIC_MODE_LABELS[mode],
            "acceleration": "自动（推荐）",
            "inference_profile": "standard",
            "main_model": "",
            "language_core": "",
            "vision_core": "",
            "audio_core": "",
        },
        title=f"④ H3成片内核｜{BRAND}",
        color="#35745b",
        bgcolor="#1f3b31",
    )
    builder.connect(profile, 7, runtime, "gpu_profile")

    plan = builder.add_node(
        "PrimitiveString",
        pos=(1800, 520),
        size=(260, 90),
        widgets={"value": "simple"},
        title="生成计划（simple / beta / normal）",
        color="#4a5f6d",
        bgcolor="#26333d",
    )

    generator_x = 2200
    generator_y = 260
    generator_widgets: dict[str, Any] = {"seed": 42}
    if mode == "Ref2VA":
        generator_widgets["reference_size"] = "match"

    generator = builder.add_node(
        MODE_GENERATORS[mode],
        pos=(generator_x, generator_y),
        size=(440, 420),
        widgets=generator_widgets,
        title=f"{label}一键成片｜{BRAND}",
        color="#8a5a32",
        bgcolor="#4a3220",
    )
    builder.connect(runtime, 0, generator, "runtime")
    builder.connect(director, 0, generator, "prompt")
    builder.connect(profile, 0, generator, "width")
    builder.connect(profile, 1, generator, "height")
    builder.connect(profile, 2, generator, "length")
    builder.connect(profile, 3, generator, "steps")
    builder.connect(plan, 0, generator, "generation_plan")
    builder.connect(shot_card, 1, generator, "filename_prefix")
    if reference_pack is not None:
        builder.connect(reference_pack, 0, generator, "reference_pack")
        builder.connect(profile, 5, generator, "reference_size")

    frame_nodes: list[tuple[int, int, str]] = []
    if mode in {"I2VA", "FL2VA"}:
        frame_nodes.append((0, 0, "first_frame"))
    if mode in {"L2VA", "FL2VA"}:
        frame_nodes.append((1, 0, "last_frame"))
    for slot, (offset_y, _slot, socket) in enumerate(frame_nodes):
        upload = builder.add_node(
            "H3SD_H3KeyframeUpload",
            pos=(2200 + slot * 480, 740),
            size=(300, 140),
            widgets={"image": "example.png"},
            title="关键帧上传（首帧）" if socket == "first_frame" else "关键帧上传（尾帧）",
            color="#4d6d91",
            bgcolor="#22323f",
        )
        builder.connect(upload, 0, generator, socket)

    trim = builder.add_node(
        "H3SD_H3DurationTrim",
        pos=(2700, 260),
        size=(340, 220),
        title="⑥ H3自由时长音画裁切",
        color="#8a5a32",
        bgcolor="#4a3220",
    )
    builder.connect(generator, 1, trim, "images")
    builder.connect(generator, 2, trim, "audio")
    builder.connect(profile, 4, trim, "target_seconds")
    builder.connect(generator, 3, trim, "generation_report")

    exporter = builder.add_node(
        "H3SD_H3QualityMasterExporter",
        pos=(3100, 260),
        size=(340, 200),
        widgets={"filename_prefix": f"{OUTPUT_ROOT}/{label}/成片"},
        title="⑦ 高质量音画母版",
        color="#8a5a32",
        bgcolor="#4a3220",
    )
    builder.connect(trim, 0, exporter, "images")
    builder.connect(trim, 1, exporter, "audio")

    builder.add_group("① 生产档位与项目镜头卡", (0, 220, 420, 620), "#3c5a72")
    if mode == "Ref2VA":
        builder.add_group("② 模式素材｜图片、视频与声音参考", (480, 20, 1100, 900), "#4d6d91")
    builder.add_group("③ 中文导演台", (director_x - 20, director_y - 40, 560, 600), "#294f69")
    builder.add_group("④ 成片内核", (1760, 220, 420, 300), "#35745b")
    builder.add_group("⑤ 一键成片", (generator_x - 20, generator_y - 40, 500, 660), "#8a5a32")
    builder.add_group("⑥ 裁切与母版保存", (2660, 220, 820, 300), "#8a5a32")
    return builder.to_dict()


def build_all_workflows() -> dict[str, dict[str, Any]]:
    """生成全部交付工作流。"""

    workflows: dict[str, dict[str, Any]] = {}
    for filename, kind in WORKFLOW_FILES:
        workflows[filename] = (
            build_control_desk_workflow() if kind == "control_desk" else build_mode_workflow(kind)
        )
    return workflows


def write_workflows(target_directory: str) -> list[str]:
    """把工作流写到目录，返回写入的文件路径。"""

    os.makedirs(target_directory, exist_ok=True)
    written: list[str] = []
    for filename, payload in build_all_workflows().items():
        path = os.path.join(target_directory, filename)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        written.append(path)
    return written


def main(argv: Iterable[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="导出 H3 分镜工作台的工作流 JSON")
    parser.add_argument(
        "--output",
        default=os.path.join("workflows"),
        help="输出目录（默认：当前目录下的 workflows）",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    written = write_workflows(args.output)
    for path in written:
        print(path)
    return 0


__all__ = [
    "MODE_GENERATORS",
    "MODE_LABELS",
    "MODE_DIRECTORS",
    "WORKFLOW_FILES",
    "WorkflowBuilder",
    "build_all_workflows",
    "build_control_desk_workflow",
    "build_mode_workflow",
    "node_spec",
    "write_workflows",
]


if __name__ == "__main__":
    raise SystemExit(main())
