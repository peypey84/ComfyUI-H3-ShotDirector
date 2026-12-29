"""参考素材池：服务器端目录浏览、批量导入与服务器副本管理。

总控台的素材池保存在工作流状态里（随工作流一起带走），所以这个模块不保存池，
只负责三件事：

1. 浏览 ComfyUI 输入目录，按类型和关键字列出可用素材；
2. 把选中的文件批量转成素材池条目（沿用状态层同一套编号与别名规则）；
3. 按需删除服务器上的素材副本。
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import json
import subprocess
import time
import wave
from pathlib import Path
from typing import Any, Iterable, Mapping

import folder_paths

try:
    from .brand import IMPORT_SUBDIR
except ImportError:  # direct pure-module tests
    from brand import IMPORT_SUBDIR  # type: ignore[no-redef]

from .control_desk_state import normalise_material_pool
from .h3_reference_pack import alias_key


#: 素材类型 → 扩展名。前端 web/h3sd_common.js 的 MEDIA_EXTENSIONS_BY_KIND 是同一份清单
#: （tests/test_material_upload_picker.py 会逐条比对，两边不许漂移）。
#: 一次上传里图 / 视 / 声能同批选，靠的就是这份清单。
IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".gif",
    ".tif",
    ".tiff",
    ".avif",
    ".svg",
}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".mpeg", ".mpg"}
AUDIO_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".flac",
    ".ogg",
    ".m4a",
    ".aac",
    ".opus",
    ".wma",
}

KIND_EXTENSIONS = {
    "image": IMAGE_EXTENSIONS,
    "video": VIDEO_EXTENSIONS,
    "audio": AUDIO_EXTENSIONS,
}

#: 单次列表返回的最大条目数，避免在素材很多的机器上拖慢界面。
MAX_LISTED_FILES = 2000


def detect_kind(filename: str) -> str:
    """按扩展名判断素材类型。"""

    suffix = Path(str(filename or "")).suffix.lower()
    for kind, extensions in KIND_EXTENSIONS.items():
        if suffix in extensions:
            return kind
    return "image"


def _ffprobe_binary() -> str:
    """找得到 ffprobe 就用它量音视频时长（Windows 常见安装位也兜一下）。"""

    found = os.environ.get("FFPROBE_BIN") or shutil.which("ffprobe")
    if found:
        return found
    # 便携版 ComfyUI 常把 ffmpeg 放在 Python 同级的 ffmpeg/bin 下，不写死盘符。
    for base in (Path(sys.executable).parent, Path(sys.executable).parent.parent):
        for relative in ("ffprobe.exe", "ffmpeg/bin/ffprobe.exe", "ffmpeg/bin/ffprobe"):
            candidate = base / relative
            if candidate.is_file():
                return str(candidate)
    for candidate in (
        "/usr/bin/ffprobe",
        "/usr/local/bin/ffprobe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return ""


def probe_media_duration(path: str | os.PathLike[str]) -> float:
    """量一段音视频的真实时长（秒）；量不到返回 0.0＝未知，不当作「短于 2 秒」。

    素材池以前把 ``duration_seconds`` 写死 0.0，短于 2 秒的参考声音／视频原声
    只能等跑节点时才被 H3 拒掉；这里提前量出来，前端点「开始生成」就能拦下并弹窗。
    """

    file_path = Path(path)
    if not file_path.is_file():
        return 0.0
    if file_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(file_path), "rb") as handle:
                rate = handle.getframerate()
                if rate > 0:
                    return round(handle.getnframes() / float(rate), 3)
        except (OSError, EOFError, wave.Error):
            pass
    ffprobe = _ffprobe_binary()
    if ffprobe:
        try:
            result = subprocess.run(
                [
                    ffprobe, "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "json", str(file_path),
                ],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            if result.returncode == 0:
                data = json.loads(result.stdout or "{}")
                value = float((data.get("format") or {}).get("duration") or 0.0)
                if value > 0:
                    return round(value, 3)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return 0.0


def probe_material_durations(filenames: Iterable[str]) -> dict[str, float]:
    """按素材池里的相对文件名批量量时长，返回 ``{filename: seconds}``。"""

    result: dict[str, float] = {}
    for raw in filenames:
        name = str(raw or "").strip().replace("\\", "/")
        if not name or name in result:
            continue
        try:
            result[name] = probe_media_duration(resolve_input_path(name))
        except (OSError, ValueError, FileNotFoundError):
            result[name] = 0.0
    return result


def input_root() -> str:
    return os.path.abspath(folder_paths.get_input_directory())


#: 外部目录素材复制进输入目录后的存放子目录（来自 brand.py）。
#: 项目名里的非法字符（与状态层同一套规则）。
_INVALID_PROJECT_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def project_material_folder(project: str = "") -> str:
    """项目素材目录名（``H3ShotDirector/`` 下面那一层）。

    清洗规则只有这一份：非法字符换下划线 → 空白压成下划线 → 去掉首尾的 `` . _``。
    前端按「这份素材属于哪个项目」过滤时用的就是这一层目录名，
    两边必须一模一样（tests/test_project_material_scope.py 逐条比对）。
    """

    raw = str(project or "").strip()
    cleaned = _INVALID_PROJECT_CHARS.sub("_", raw)
    cleaned = re.sub(r"\s+", "_", cleaned).strip(". _")
    return cleaned


def project_subdir(project: str = "") -> str:
    """项目素材子目录：``H3ShotDirector/<项目名>``。

    同一个项目里的素材聚在一起，删除、清理、导出导演包时都按项目走。
    旧素材还留在 ``H3ShotDirector/`` 根下，相对路径不变，照旧可用。
    """

    cleaned = project_material_folder(project)
    if not cleaned:
        return IMPORT_SUBDIR
    return f"{IMPORT_SUBDIR}/{cleaned}"


def material_project_folder(filename: str) -> str:
    """素材路径属于哪个项目目录（空串＝不属于任何项目）。

    ``H3ShotDirector/<项目>/xxx`` → ``<项目>``；
    ``H3ShotDirector/xxx``（旧素材，没有项目归属）与输入目录根下的文件 → 空串。
    """

    path = str(filename or "").replace("\\", "/")
    prefix = f"{IMPORT_SUBDIR}/"
    if not path.startswith(prefix):
        return ""
    rest = path[len(prefix) :]
    head, separator, _tail = rest.partition("/")
    if not separator or not head:
        return ""
    return head


def material_belongs_to_project(filename: str, project: str = "") -> bool:
    """这份素材是不是当前项目的。

    口径是**严格**的：只认当前项目文件夹里的那些。别的项目目录里的、专属目录根下的
    旧素材、输入目录根下的文件，都不是本项目的素材（项目文件夹之外的东西不进项目素材库）。

    项目还没起名字时，它的素材目录就是专属目录的根（H3ShotDirector/）：
    根下的文件算本项目的，别的项目子目录里的不算。
    """

    folder = project_material_folder(project)
    root = f"{IMPORT_SUBDIR}/"
    prefix = f"{root}{folder}/" if folder else root
    path = str(filename or "").replace("\\", "/")
    if not path.startswith(prefix):
        return False
    if not folder and "/" in path[len(prefix) :]:
        return False
    return True


def scope_pool_to_project(pool: Any, project: str = "") -> list[dict[str, Any]]:
    """把素材池裁成**当前项目**的那一份（别的项目的素材剔除）。"""

    entries = normalise_material_pool(pool)
    return [
        entry
        for entry in entries
        if material_belongs_to_project(entry.get("filename", ""), project)
    ]


def resolve_browse_root(root: str = "") -> str:
    """解析要浏览的目录：留空＝ComfyUI 输入目录，否则是任意本地目录。"""

    raw = str(root or "").strip().strip('"')
    if not raw:
        return input_root()
    candidate = os.path.abspath(os.path.expanduser(raw.replace("/", os.sep)))
    if not os.path.isdir(candidate):
        raise ValueError(f"目录不存在或不可读：{raw}")
    return candidate


def resolve_browse_path(browse_root: str, relative: str) -> str:
    """把浏览目录下的相对路径解析成绝对路径，并挡住越界访问。"""

    raw = str(relative or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("素材文件名不能为空")
    if raw.startswith("/") or Path(raw).is_absolute():
        raise ValueError(f"素材必须位于所选目录内：{raw}")
    root = os.path.abspath(browse_root)
    candidate = os.path.abspath(os.path.join(root, raw))
    if candidate != root and not candidate.startswith(root + os.sep):
        raise ValueError(f"素材必须位于所选目录内：{raw}")
    if not os.path.isfile(candidate):
        raise FileNotFoundError(f"素材文件不存在：{raw}")
    return candidate


def resolve_input_path(name: str) -> str:
    """把输入目录相对路径解析成绝对路径，并挡住越界访问。"""

    raw = str(name or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("素材文件名不能为空")
    if raw.startswith("/") or Path(raw).is_absolute() or ":" in raw.split("/")[0][1:2]:
        raise ValueError(f"素材必须位于ComfyUI输入目录内：{raw}")
    root = input_root()
    candidate = os.path.abspath(os.path.join(root, raw))
    if candidate != root and not candidate.startswith(root + os.sep):
        raise ValueError(f"素材必须位于ComfyUI输入目录内：{raw}")
    if not os.path.isfile(candidate):
        raise FileNotFoundError(f"素材文件不存在：{raw}")
    return candidate


def unique_name(target_dir: str, base: str) -> str:
    """在目标目录里找一个不重名的文件名：重名就加 _1 / _2。

    三条落盘路径（复制 / 写字节 / 移动）共用这一份规则，命名才一致。
    """

    name = Path(str(base or "素材")).name
    stem = Path(name).stem
    suffix = Path(name).suffix
    candidate = name
    index = 1
    while os.path.exists(os.path.join(target_dir, candidate)):
        candidate = f"{stem}_{index}{suffix}"
        index += 1
    return candidate


def copy_into_input_dir(source_path: str, project: str = "") -> str:
    """把外部素材复制进 ComfyUI 输入目录，返回相对路径。

    H3 的上传节点只认 ComfyUI 输入目录，所以从别的目录导入的素材必须先复制
    一份进来。落盘目录是 ``input/H3ShotDirector/<项目名>/``：同一个项目的素材
    聚在一起，重名文件自动加序号，不会互相覆盖。
    """

    relative_dir = project_subdir(project)
    target_dir = os.path.join(input_root(), *relative_dir.split("/"))
    os.makedirs(target_dir, exist_ok=True)
    candidate = unique_name(target_dir, Path(source_path).name)
    shutil.copy2(source_path, os.path.join(target_dir, candidate))
    return f"{relative_dir}/{candidate}"


def import_bytes_into_input_dir(data: bytes, filename: str, project: str = "") -> str:
    """把一段内存里的媒体写进输入目录，返回相对路径。

    导演包导入用这个：包里的实体直接落进 ``input/H3ShotDirector/<项目名>/``，
    不在别处留临时文件。
    """

    relative_dir = project_subdir(project)
    target_dir = os.path.join(input_root(), *relative_dir.split("/"))
    os.makedirs(target_dir, exist_ok=True)
    candidate = unique_name(target_dir, Path(str(filename or "")).name)
    with open(os.path.join(target_dir, candidate), "wb") as handle:
        handle.write(data)
    return f"{relative_dir}/{candidate}"


def move_into_input_dir(source_path: str, filename: str, project: str = "") -> str:
    """把暂存的文件**移动**进 ComfyUI 输入目录，返回相对路径。

    大文件不能走 :func:`import_bytes_into_input_dir`：那会把整个文件读进内存，
    500MB 的视频就能把内存吃爆。这里是移动（跨盘时 shutil.move 退化成复制 + 删除）。

    只取文件名主干：暂存区传过来的名字不可信，挡路径穿越。
    """

    relative_dir = project_subdir(project)
    target_dir = os.path.join(input_root(), *relative_dir.split("/"))
    os.makedirs(target_dir, exist_ok=True)
    candidate = unique_name(target_dir, filename)
    shutil.move(str(source_path), os.path.join(target_dir, candidate))
    return f"{relative_dir}/{candidate}"


def list_input_files(
    kind: str = "",
    query: str = "",
    subfolder: str = "",
    root: str = "",
) -> dict[str, Any]:
    """列出目录里的可用素材与子目录。

    ``root`` 留空时是 ComfyUI 输入目录；给了绝对路径就可以浏览任意本地目录，
    浏览本身只读，不会修改任何文件。
    """

    base_root = resolve_browse_root(root)
    base = os.path.abspath(os.path.join(base_root, str(subfolder or "").replace("\\", "/")))
    if base != base_root and not base.startswith(base_root + os.sep):
        raise ValueError("只能浏览所选目录内的子目录")

    needle = str(query or "").strip().lower()
    wanted = str(kind or "").strip()
    files: list[dict[str, Any]] = []
    folders: list[str] = []

    if os.path.isdir(base):
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames.sort()
            for dirname in dirnames:
                relative = os.path.relpath(os.path.join(dirpath, dirname), base_root)
                folders.append(relative.replace("\\", "/"))
            for filename in sorted(filenames):
                absolute = os.path.join(dirpath, filename)
                relative = os.path.relpath(absolute, base_root).replace("\\", "/")
                file_kind = detect_kind(filename)
                if wanted and file_kind != wanted:
                    continue
                if needle and needle not in relative.lower():
                    continue
                try:
                    stat = os.stat(absolute)
                except OSError:
                    continue
                files.append(
                    {
                        "filename": relative,
                        "name": filename,
                        "kind": file_kind,
                        "folder": os.path.dirname(relative).replace("\\", "/"),
                        "size": int(stat.st_size),
                        "mtime": float(stat.st_mtime),
                        "modified_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                    }
                )
                if len(files) >= MAX_LISTED_FILES:
                    break
            if len(files) >= MAX_LISTED_FILES:
                break

    files.sort(key=lambda item: item["filename"])
    folders = sorted(set(folders))
    return {
        "root": base_root,
        "is_input_root": base_root == input_root(),
        "subfolder": str(subfolder or "").replace("\\", "/"),
        "folders": folders,
        "files": files,
        "truncated": len(files) >= MAX_LISTED_FILES,
    }


def alias_from_filename(filename: str) -> str:
    """把文件名主干变成 @ 别名（与状态层、运行期同一套规则）。

    规则只有一条：去扩展名 → 空格与标点换成下划线 → 去首尾下划线。
    别名里带空格的话，``@引用`` 永远解析不出来（提示词里 @ 后面遇到空格就断词），
    所以这里必须归一。
    """

    return alias_key(filename, "素材")


def _inside_input_dir(path: str) -> bool:
    """这个文件是不是已经位于 ComfyUI 输入目录里。

    已经在输入目录里的文件**只引用、不复制**——原版就是这么干的：
    用户自己把文件放进输入目录，工作台只按文件名引用，一个字节都不动。
    只有输入目录**之外**的外部文件才需要复制进来：ComfyUI 0.44 的
    ``folder_paths.get_annotated_filepath`` 会挡住越界路径（is_within_directory），
    外部绝对路径压根读不了。
    """

    try:
        base = os.path.abspath(input_root())
        target = os.path.abspath(path)
        return os.path.commonpath([base, target]) == base
    except ValueError:
        # Windows 上不同盘符时 commonpath 会抛 ValueError：按「不在输入目录内」处理。
        return False


def build_pool_entries(
    pool: Any,
    filenames: Iterable[str],
    kind: str = "",
    aliases: Mapping[str, str] | None = None,
    root: str = "",
    project: str = "",
) -> dict[str, Any]:
    """把选中的文件追加成素材池条目。

    ``pool`` 是当前素材池；返回值包含追加后的完整素材池与本次新增的条目。
    ``root`` 是用户浏览的目录：留空＝ComfyUI 输入目录；给了别的目录时，
    文件会被**复制**进输入目录的 ``H3ShotDirector/<项目名>/`` 子目录再入池——H3 的
    上传节点只认输入目录，原地引用外部路径无法被 H3 读到。

    复制与否看**文件本身**在不在输入目录里，不看浏览的根目录：
    浏览 ``input/H3ShotDirector/旧项目/`` 时那些文件已经在输入目录内，
    不该再复制出第二份。
    """

    current = normalise_material_pool(pool)
    existing = {entry["filename"] for entry in current}
    alias_map = {str(key): str(value) for key, value in (aliases or {}).items()}
    browse_root = resolve_browse_root(root)
    input_dir = input_root()
    added: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []

    for raw in filenames:
        name = str(raw or "").strip().replace("\\", "/")
        if not name:
            continue
        try:
            path = resolve_browse_path(browse_root, name)
        except (ValueError, FileNotFoundError) as error:
            # 单个文件出问题不应该中断整批导入。
            failed.append({"filename": name, "error": str(error)})
            continue
        entry_kind = str(kind or "").strip() or detect_kind(path)
        # 用户自己起的别名也要归一：带空格的别名在提示词里根本 @ 不出来。
        alias = alias_key(alias_map.get(name, "")) or alias_from_filename(name)
        if _inside_input_dir(path):
            # 已经在输入目录内：只引用，不复制。
            pool_name = os.path.relpath(path, input_dir).replace("\\", "/")
        else:
            try:
                pool_name = copy_into_input_dir(path, project)
            except OSError as error:
                failed.append({"filename": name, "error": f"复制到输入目录失败：{error}"})
                continue
        if pool_name in existing:
            continue
        current.append(
            {
                "id": "",
                "kind": entry_kind,
                "filename": pool_name,
                "alias": alias,
                "duration_seconds": (
                    probe_media_duration(path)
                    if entry_kind in ("audio", "video") else 0.0
                ),
                "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
        existing.add(pool_name)

    normalised = normalise_material_pool(current)
    known = {entry["filename"] for entry in normalise_material_pool(pool)}
    added = [entry for entry in normalised if entry["filename"] not in known]
    return {"pool": normalised, "added": added, "failed": failed}


def delete_input_files(filenames: Iterable[str], root: str = "") -> dict[str, Any]:
    """删除服务器上的素材副本。

    ``root`` 给的是用户正在浏览的目录：留空＝ComfyUI 输入目录。
    文件本来就不在磁盘上（被人在外面删过、或者已经删过一次）也算删成功——
    磁盘上的结果就是我们要的，不该把素材池条目卡住不让清。
    """

    deleted: list[str] = []
    missing: list[str] = []
    failed: list[dict[str, str]] = []
    browse_root = resolve_browse_root(root)
    for raw in filenames:
        name = str(raw or "").strip().replace("\\", "/")
        if not name:
            continue
        try:
            path = resolve_browse_path(browse_root, name)
        except FileNotFoundError:
            # 文件本来就不在磁盘上：磁盘上的结果已经是我们要的，算删成功。
            missing.append(name)
            continue
        except ValueError as error:
            failed.append({"filename": name, "error": str(error)})
            continue
        if not os.path.exists(path):
            missing.append(name)
            continue
        try:
            os.remove(path)
        except OSError as error:
            failed.append({"filename": name, "error": str(error)})
            continue
        deleted.append(name)
    return {"deleted": deleted, "missing": missing, "failed": failed}


__all__ = [
    "AUDIO_EXTENSIONS",
    "IMAGE_EXTENSIONS",
    "IMPORT_SUBDIR",
    "KIND_EXTENSIONS",
    "VIDEO_EXTENSIONS",
    "alias_from_filename",
    "build_pool_entries",
    "copy_into_input_dir",
    "delete_input_files",
    "detect_kind",
    "import_bytes_into_input_dir",
    "input_root",
    "list_input_files",
    "material_belongs_to_project",
    "material_project_folder",
    "move_into_input_dir",
    "project_material_folder",
    "project_subdir",
    "scope_pool_to_project",
    "resolve_browse_path",
    "resolve_browse_root",
    "resolve_input_path",
    "unique_name",
]
