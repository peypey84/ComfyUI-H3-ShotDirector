# -*- coding: utf-8 -*-
"""仓库根加载垫片（shim）。

本交付仓库的根即安装包根；当整仓被克隆进
ComfyUI/custom_nodes/h3_shot_director/ 时，ComfyUI 的目录插件加载器
（nodes.py load_custom_node）加载的是本文件。真正的插件包位于
custom_nodes/h3_shot_director/ 下，因此本文件只做转发，并把
WEB_DIRECTORY 指向嵌套的 web 目录。

插件本体为 V3 扩展 API：comfy_entrypoint() 返回扩展实例，
无 NODE_CLASS_MAPPINGS（仅当内层提供时才转发）。
"""
import importlib.util as _ilu
import os as _os
import sys as _sys

_here = _os.path.dirname(_os.path.abspath(__file__))
_inner_dir = _os.path.join(_here, "custom_nodes", "h3_shot_director")

_inner_name = "h3sd_inner_package"
_spec = _ilu.spec_from_file_location(
    _inner_name,
    _os.path.join(_inner_dir, "__init__.py"),
    submodule_search_locations=[_inner_dir],
)
_inner = _ilu.module_from_spec(_spec)
# 内层包要先登记进 sys.modules，否则其相对导入找不到父包。
_sys.modules[_inner_name] = _inner
_spec.loader.exec_module(_inner)

comfy_entrypoint = _inner.comfy_entrypoint

_node_mappings = getattr(_inner, "NODE_CLASS_MAPPINGS", None)
if _node_mappings:
    NODE_CLASS_MAPPINGS = _node_mappings
    NODE_DISPLAY_NAME_MAPPINGS = getattr(_inner, "NODE_DISPLAY_NAME_MAPPINGS", {})

WEB_DIRECTORY = "./custom_nodes/h3_shot_director/web"

__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]