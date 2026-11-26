"""把扩展当成一个**不执行 ``__init__.py``** 的包来 import。

扩展的 ``__init__.py`` 要 ComfyUI 运行时（注册节点、挂路由），
单测里 import 不了。但 ``control_desk_library`` 这些模块用的是相对导入
（``from .brand import ...``），必须有一个真正的包上下文。

所以这里手工立一个「包壳」：``__path__`` 指向扩展目录，但**不执行**
``__init__.py``。这样 ``from h3_shot_director import control_desk_library``
能用，相对导入也能解析。
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path


EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
PACKAGE_NAME = "h3_shot_director"


def ensure_package() -> object:
    """确保 ``h3_shot_director`` 包壳在 ``sys.modules`` 里，返回它。"""

    existing = sys.modules.get(PACKAGE_NAME)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(
        PACKAGE_NAME,
        EXT_DIR / "__init__.py",
        submodule_search_locations=[str(EXT_DIR)],
    )
    if spec is None:  # pragma: no cover - 目录结构变了才会走到
        raise RuntimeError(f"找不到扩展目录：{EXT_DIR}")
    module = importlib.util.module_from_spec(spec)
    # 关键：**不调用** spec.loader.exec_module(module)——
    # __init__.py 需要 ComfyUI 运行时，这里只要一个包壳。
    sys.modules[PACKAGE_NAME] = module
    return module


def import_module(name: str):
    """import 扩展里的一个模块（相对导入可用）。"""

    ensure_package()
    return importlib.import_module(f"{PACKAGE_NAME}.{name}")
