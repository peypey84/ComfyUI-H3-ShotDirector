"""pytest 共享配置：把扩展当成可 import 的包，并把 ``folder_paths`` 桩挂上。

测试是「纯逻辑」测试：不启动 ComfyUI、不碰模型、不写用户目录，
只 import 扩展里的 Python 模块直接调函数。
"""

from __future__ import annotations

import sys
from pathlib import Path

#: ``folder_paths`` 桩目录（ComfyUI 不在时也能测成片库/项目层）。
STUB_DIR = Path(__file__).resolve().parent / "stubs"


def _ensure_path() -> None:
    path = str(STUB_DIR)
    if path not in sys.path:
        sys.path.insert(0, path)


_ensure_path()

# 把扩展立成可 import 的包（不执行 __init__.py）。
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _pkg  # noqa: E402

_pkg.ensure_package()
