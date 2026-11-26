"""ShotDirector / H3镜导台（H3 镜导台）4.0 独立扩展。"""

from comfy_api.latest import ComfyExtension, io

from .control_desk_continuity import OUTPUT_VIDEO_LAST_FRAME_NODE_CLASSES
from .control_desk_memory import H3SDUnloadModels
from .control_desk_nodes import UNIFIED_CONTROL_DESK_NODE_CLASSES
from .h3_five_mode_nodes import (
    H3SDH3FiveImageReferenceManager,
    H3SDH3FL2VABalancedChineseDirector,
    H3SDH3FL2VABalancedGenerator,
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
    H3SDH3SourceAudioTrack,
    H3SDH3T2VABalancedChineseDirector,
    H3SDH3T2VABalancedGenerator,
    H3SDH3VideoReferenceManager,
)
from .h3_motion_context_nodes import (
    H3SDH3MotionContextGuide,
    H3SDH3MotionContextTail,
)
from .nodes import (
    H3SDH3DurationTrim,
    H3SDH3ProductionProfile,
    H3SDH3QualityMasterExporter,
    H3SDProjectShotCard,
    H3SDReferenceAudioUpload,
    H3SDReferenceImageUpload,
    H3SDThreeReferenceAudioManager,
    H3SDVisionCoreLoader,
    H3SDWorkflowGuide,
)


WEB_DIRECTORY = "./web"

# These nodes are private implementation details of the one public workbench.
# Their node IDs use the H3SD_ namespace so this extension can coexist with
# other H3SD products without registration collisions.
INTERNAL_NODE_CLASSES = [
    H3SDReferenceImageUpload,
    H3SDReferenceAudioUpload,
    H3SDThreeReferenceAudioManager,
    H3SDH3DurationTrim,
    H3SDH3QualityMasterExporter,
    H3SDH3KeyframeUpload,
    H3SDUnloadModels,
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
    H3SDH3SourceAudioTrack,
    H3SDH3T2VABalancedGenerator,
    H3SDH3I2VABalancedGenerator,
    H3SDH3FL2VABalancedGenerator,
    H3SDH3L2VABalancedGenerator,
    H3SDH3Ref2VABalancedGenerator,
    H3SDH3MotionContextGuide,
    H3SDH3MotionContextTail,
    H3SDWorkflowGuide,
    H3SDH3ProductionProfile,
    H3SDProjectShotCard,
    # 段间引导的兜底路径要用画面核心把尾帧重编码成上下文潜空间。
    # 这个节点以前只有类定义、没进注册清单，一到那条路径就建不出图。
    H3SDVisionCoreLoader,
    *OUTPUT_VIDEO_LAST_FRAME_NODE_CLASSES,
]


class H3SDShotDirectorExtension(ComfyExtension):
    async def on_load(self) -> None:
        # 产品改名后，output / input / user 里的专属目录换成了 H3ShotDirector。
        # 旧目录要原样搬过去（只搬不删、幂等、失败不阻断启动）。
        try:
            from .control_desk_projects import migrate_legacy_paths

            migrate_legacy_paths()
        except Exception as error:  # noqa: BLE001 - 迁移失败不该阻断 ComfyUI 启动
            print(f"[H3SD] 旧目录迁移失败（不影响使用）：{error}")

        from .http_routes import register_http_routes

        register_http_routes()

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return INTERNAL_NODE_CLASSES + UNIFIED_CONTROL_DESK_NODE_CLASSES


async def comfy_entrypoint() -> H3SDShotDirectorExtension:
    return H3SDShotDirectorExtension()


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
