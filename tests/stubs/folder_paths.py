"""测试用的 ``folder_paths`` 桩。

ComfyUI 的 ``folder_paths`` 只有在 ComfyUI 运行时才存在。本项目的
成片库 / 素材库 / 项目层都依赖它取目录，而这些逻辑本身是纯计算的——
所以这里给一个只指向临时目录的最小实现，让它们能被单测覆盖。

桩只提供本项目真正用到的那几个函数；别的模块 import 到不存在的名字
会直接失败（而不是静默走空），这样测试不会因为桩缺功能而给出假绿。
"""

from __future__ import annotations

import os
import tempfile


#: 一次测试运行共用的临时根目录。
TEST_ROOT = os.environ.get("H3SD_TEST_ROOT") or tempfile.mkdtemp(prefix="h3sd_test_")


def get_user_directory() -> str:
    return os.path.join(TEST_ROOT, "user")


def get_output_directory() -> str:
    return os.path.join(TEST_ROOT, "output")


def get_input_directory() -> str:
    return os.path.join(TEST_ROOT, "input")


def get_temp_directory() -> str:
    path = os.path.join(TEST_ROOT, "temp")
    os.makedirs(path, exist_ok=True)
    return path


def get_directory_by_type(type_name: str) -> str:
    return {
        "output": get_output_directory(),
        "input": get_input_directory(),
        "user": get_user_directory(),
    }.get(str(type_name or ""), get_user_directory())


def get_filename_list(folder_name: str) -> list[str]:
    return []


def filter_files_content_types(files: list[str], content_types: list[str]) -> list[str]:
    return list(files or [])


def get_annotated_filepath(name: str, default_dir: str | None = None) -> str:
    return str(name or "")


def exists_annotated_filepath(name: str) -> bool:
    return os.path.isfile(str(name or ""))


def get_save_image_path(prefix: str, output_dir: str, image_width: int, image_height: int) -> tuple[str, str, int]:
    return (str(prefix or ""), "png", 0)
