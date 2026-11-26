"""零依赖测试跑器。

ComfyUI 自带的嵌入式 Python 里没有 pytest，而这套测试是纯逻辑测试，
不需要任何第三方库。这里提供一个不依赖 pytest 的最小跑器，
让 ``python tests/run_tests.py`` 在任何装了 Python 3.9+ 的机器上都能跑。

装了 pytest 的机器上，``pytest tests/`` 同样可以跑——测试文件里
只有普通的 ``test_*`` 函数和 ``assert``，两种方式都认。
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXT_DIR = HERE.parent / "custom_nodes" / "h3_shot_director"
STUB_DIR = HERE / "stubs"

def _load(path: Path):
    spec = importlib.util.spec_from_file_location(f"h3sd_tests_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    for path in (str(STUB_DIR), str(HERE)):
        if path not in sys.path:
            sys.path.insert(0, path)
    import _pkg

    _pkg.ensure_package()

    passed = 0
    failures: list[tuple[str, str]] = []

    for path in sorted(HERE.glob("test_*.py")):
        try:
            module = _load(path)
        except Exception:  # noqa: BLE001 - 导入失败要报到最后一屏
            failures.append((path.name, traceback.format_exc()))
            continue
        for name in sorted(vars(module)):
            if not name.startswith("test_"):
                continue
            func = getattr(module, name)
            if not callable(func):
                continue
            try:
                func()
            except Exception:  # noqa: BLE001
                failures.append((f"{path.name}::{name}", traceback.format_exc()))
            else:
                passed += 1

    for name, detail in failures:
        print(f"\n[FAIL] {name}\n{detail}")
    print(f"\n通过 {passed} 项，失败 {len(failures)} 项。")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
