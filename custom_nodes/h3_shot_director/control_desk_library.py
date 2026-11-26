"""成片库：扫描输出目录、维护索引、预览与删除。

成片库不生成合并片。用户确认过「成片库没有拼接选项」，所以本模块只做三件事：

1. 扫描 ComfyUI 输出目录里已经存在的成片，并识别出作者体系遗留的 ``FULL_FILM``；
2. 把扫描结果写进 ``ComfyUI/user/H3ShotDirector/library.json``，供界面快速检索；
3. 支持「重建索引」与「删除」——删除会同时移除索引条目和磁盘文件。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Iterable

import folder_paths


try:
    from .brand import BRAND, OUTPUT_ROOT, USER_DIRNAME
except ImportError:  # direct pure-module tests
    from brand import BRAND, OUTPUT_ROOT, USER_DIRNAME  # type: ignore[no-redef]

#: 作者体系中代表「合并成片」的文件名标记，只识别不生成。
FULL_FILM_MARKER = "FULL_FILM"
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
#: 项目目录名里不允许出现的字符。
_INVALID_PROJECT_CHARS = re.compile(r'[\\/:*?"<>|]+')

LIBRARY_SCHEMA = "h3-shot-director/library-v1.0"

#: 输出文件名里的镜号标记，例如 ``SH0003_Take2_5.0s_4step``。
SHOT_PATTERN = re.compile(r"(?:^|/)SH(\d+)(?:_|$)", re.IGNORECASE)
#: 输出文件名里的 Take 序号标记，例如 ``SH0003_Take2_5.0s_4step``。
#: 同一镜多次生成时靠它区分第几次（Take≥2 即「重生成」）。
TAKE_PATTERN = re.compile(r"_Take(\d+)(?:_|$)", re.IGNORECASE)


def parse_shot_index(value: str) -> int:
    """从路径或输出前缀里解析镜号；解析不出来返回 0。

    成片命名规则是 ``SH{镜号:04d}_Take{N}_{秒}s_{步数}step``。
    """

    text = str(value or "").replace("\\", "/")
    match = SHOT_PATTERN.search(text)
    if match:
        return int(match.group(1))
    # 兼容旧命名 ``E001_S001_SH0003_...``（前缀里可能没有斜杠）。
    legacy = re.search(r"(?:^|_)SH(\d+)(?:_|$)", text, re.IGNORECASE)
    return int(legacy.group(1)) if legacy else 0


def parse_take(value: str) -> int:
    """从路径或输出前缀里解析 Take 序号；解析不出来返回 0。

    第一个 Take 是 1；返回 0 表示「不是按 Take 规则命名的」
    （老工作流或手工命名的成片）。
    """

    text = str(value or "").replace("\\", "/")
    match = TAKE_PATTERN.search(text)
    return int(match.group(1)) if match else 0


def sanitize_project_name(name: str) -> str:
    """项目名清洗：去掉路径分隔符等非法字符。

    这是**唯一**一份清洗规则（项目目录名、项目快照键都用它），
    避免两套正则漂移。

    规则必须与 ``core._sanitize_component``（真正建输出目录的那份）
    完全一致：非法字符换下划线、**空白压成下划线**、去掉首尾的 ``. _``。
    少一步空白压缩，就会出现「目录建在 ``我的_项目``、
    删除时去找 ``我的 项目``」这种删不掉的项目。
    """

    cleaned = _INVALID_PROJECT_CHARS.sub("_", str(name or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip(". _")
    return cleaned


def library_directory() -> str:
    """用户数据目录：ComfyUI/user/H3ShotDirector/。"""

    path = os.path.join(os.path.abspath(folder_paths.get_user_directory()), USER_DIRNAME)
    os.makedirs(path, exist_ok=True)
    return path


def library_index_path() -> str:
    return os.path.join(library_directory(), "library.json")


def output_root() -> str:
    return os.path.abspath(folder_paths.get_output_directory())


def _entry_id(relative_path: str, mtime: float) -> str:
    digest = hashlib.sha1(f"{relative_path}|{mtime}".encode("utf-8"))
    return digest.hexdigest()[:16]


def classify(relative_path: str) -> str:
    """区分「单镜成片」「合并成片」和其他文件。"""

    stem = Path(relative_path).stem
    if FULL_FILM_MARKER in stem.upper():
        return "full_film"
    if Path(relative_path).suffix.lower() in VIDEO_EXTENSIONS:
        return "shot"
    return "other"


def _preview_url(relative_path: str) -> str:
    parts = relative_path.replace("\\", "/").split("/")
    filename = parts[-1]
    subfolder = "/".join(parts[:-1])
    return f"/view?filename={filename}&subfolder={subfolder}&type=output"


def scan_output_files(root: str = "") -> list[dict[str, Any]]:
    """扫描输出目录，返回所有可识别的成片条目。

    ``root`` 默认只扫工作台自己的输出根 ``H3ShotDirector/``：
    整个 OUTPUT 里还有别的插件的产物，混进来只会让成片库变得杂乱、扫描也更慢。
    """

    base = os.path.abspath(os.path.join(output_root(), str(root or OUTPUT_ROOT).replace("\\", "/")))
    if base != output_root() and not base.startswith(output_root() + os.sep):
        raise ValueError("只能扫描ComfyUI输出目录内的子目录")

    entries: list[dict[str, Any]] = []
    if not os.path.isdir(base):
        return entries
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames.sort()
        for filename in sorted(filenames):
            absolute = os.path.join(dirpath, filename)
            relative = os.path.relpath(absolute, output_root()).replace("\\", "/")
            kind = classify(relative)
            if kind == "other":
                continue
            try:
                stat = os.stat(absolute)
            except OSError:
                continue
            project = ""
            if relative.startswith(OUTPUT_ROOT + "/"):
                parts = relative.split("/")
                project = parts[1] if len(parts) > 2 else ""
            filename = Path(relative).name
            shot_index = parse_shot_index(relative)
            take = parse_take(filename)
            entries.append(
                {
                    "id": _entry_id(relative, stat.st_mtime),
                    "filename": filename,
                    "relative_path": relative,
                    "subfolder": os.path.dirname(relative).replace("\\", "/"),
                    "kind": kind,
                    "project": project,
                    "shot_index": shot_index,
                    "take": take,
                    "is_regenerate": take >= 2,
                    "size": int(stat.st_size),
                    "mtime": float(stat.st_mtime),
                    "modified_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                    "preview_url": _preview_url(relative),
                }
            )
    entries.sort(key=_entry_order_key)
    return entries


def _entry_order_key(item: dict[str, Any]) -> tuple[int, int, int, float]:
    """成片库排序：**镜号升序 → 同镜 Take 升序**。

    没有镜号的文件（合并成片、手工命名的成片）排在后面，
    组内仍按修改时间倒序——和原来的行为一致。
    """

    shot = int(item.get("shot_index") or 0)
    take = int(item.get("take") or 0)
    mtime = float(item.get("mtime") or 0.0)
    if shot > 0:
        return (0, shot, take, -mtime)
    return (1, 0, 0, -mtime)


def load_index() -> dict[str, Any]:
    """读取索引文件；文件损坏时返回空索引而不是让界面崩掉。"""

    path = library_index_path()
    if not os.path.isfile(path):
        return {"schema": LIBRARY_SCHEMA, "entries": [], "updated_at": ""}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {"schema": LIBRARY_SCHEMA, "entries": [], "updated_at": ""}
    if not isinstance(data, dict):
        return {"schema": LIBRARY_SCHEMA, "entries": [], "updated_at": ""}
    entries = data.get("entries")
    return {
        "schema": LIBRARY_SCHEMA,
        "entries": entries if isinstance(entries, list) else [],
        "updated_at": str(data.get("updated_at") or ""),
    }


def save_index(index: dict[str, Any]) -> str:
    path = library_index_path()
    payload = {
        "schema": LIBRARY_SCHEMA,
        "brand": BRAND,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "entries": list(index.get("entries") or []),
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return path


def rebuild_index() -> dict[str, Any]:
    """重新扫描输出目录并覆盖索引。"""

    entries = scan_output_files()
    index = {"schema": LIBRARY_SCHEMA, "entries": entries}
    save_index(index)
    return {"ok": True, "count": len(entries), "entries": entries}


def refresh_index() -> dict[str, Any]:
    """把磁盘上新增的文件补进索引（不删除已失效条目）。"""

    index = load_index()
    known = {entry.get("relative_path") for entry in index["entries"]}
    added = []
    for entry in scan_output_files():
        if entry["relative_path"] in known:
            continue
        index["entries"].append(entry)
        added.append(entry)
    if added:
        save_index(index)
    return {"ok": True, "added": len(added), "entries": index["entries"]}


def list_entries(query: str = "", kind: str = "", project: str = "") -> list[dict[str, Any]]:
    """列出成片库条目；索引为空时先扫一次磁盘。

    ``project`` 不为空时只返回该项目的成片（``output/H3ShotDirector/<项目>/``）。
    """

    index = load_index()
    if not index["entries"]:
        index = {"schema": LIBRARY_SCHEMA, "entries": scan_output_files()}
        save_index(index)
    needle = str(query or "").strip().lower()
    wanted = str(kind or "").strip()
    scope = str(project or "").strip()
    result: list[dict[str, Any]] = []
    for entry in index["entries"]:
        if wanted and entry.get("kind") != wanted:
            continue
        if scope and str(entry.get("project") or "") != scope:
            continue
        if needle:
            haystack = f"{entry.get('filename', '')} {entry.get('project', '')} {entry.get('relative_path', '')}"
            if needle not in haystack.lower():
                continue
        absolute = os.path.join(output_root(), entry.get("relative_path", ""))
        entry = dict(entry)
        entry["exists"] = os.path.isfile(absolute)
        result.append(entry)
    result.sort(key=_entry_order_key)
    return result


def resolve_entry_path(relative_path: str) -> str:
    """把索引里的相对路径解析成绝对路径，并挡住越界删除。"""

    raw = str(relative_path or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("成片记录缺少文件路径")
    root = output_root()
    candidate = os.path.abspath(os.path.join(root, raw))
    if candidate != root and not candidate.startswith(root + os.sep):
        raise ValueError("只能删除ComfyUI输出目录内的文件")
    return candidate


def delete_entry(entry_id: str, remove_file: bool = True) -> dict[str, Any]:
    """删除成片库条目。

    磁盘文件删除失败时保留索引条目，避免出现「界面看不到、文件还在」的错位。
    """

    index = load_index()
    entries = list(index.get("entries") or [])
    target = None
    for entry in entries:
        if str(entry.get("id")) == str(entry_id):
            target = entry
            break
    if target is None:
        return {"ok": False, "error": "成片库中没有这条记录", "removed_entry": False, "removed_file": False}

    removed_file = False
    file_error = ""
    if remove_file:
        try:
            path = resolve_entry_path(target.get("relative_path", ""))
        except ValueError as error:
            return {"ok": False, "error": str(error), "removed_entry": False, "removed_file": False}
        if os.path.isfile(path):
            try:
                os.remove(path)
                removed_file = True
            except OSError as error:
                file_error = str(error)

    if file_error:
        # 文件没删掉，就不动索引，保留可追溯性。
        return {
            "ok": False,
            "error": f"磁盘文件删除失败，已保留索引条目：{file_error}",
            "removed_entry": False,
            "removed_file": False,
        }

    index["entries"] = [entry for entry in entries if str(entry.get("id")) != str(entry_id)]
    save_index(index)
    # 账本也要跟着清：成片库删掉的片子，不能还挂在工作台的「本镜成片」上。
    try:
        from .control_desk_outputs import forget_outputs

        forget_outputs([str(target.get("relative_path") or "")])
    except Exception:  # noqa: BLE001 - 账本清理失败不影响删除结果
        pass
    return {
        "ok": True,
        "removed_entry": True,
        "removed_file": removed_file,
        "file_error": "",
        "remaining": len(index["entries"]),
    }


def delete_entries(ids: Iterable[str], remove_file: bool = True) -> dict[str, Any]:
    """批量删除成片。

    逐条复用 :func:`delete_entry`：成功的一条照删，失败的一条如实报错，
    索引与磁盘始终保持一致（不会出现「界面看不到、文件还在」）。
    """

    wanted = [str(item).strip() for item in ids if str(item or "").strip()]
    if not wanted:
        return {"ok": False, "error": "没有选中要删除的成片", "removed": 0, "failed": [], "remaining": 0}
    removed = 0
    failed: list[dict[str, Any]] = []
    for entry_id in wanted:
        result = delete_entry(entry_id, remove_file=remove_file)
        if result.get("ok"):
            removed += 1
        else:
            failed.append({"id": entry_id, "error": str(result.get("error") or "删除失败")})
    remaining = len(load_index().get("entries") or [])
    return {
        "ok": not failed,
        "removed": removed,
        "failed": failed,
        "remaining": remaining,
    }


def forget_project_entries(project: str) -> int:
    """把某个项目的成片从索引里摘掉，返回移除条数。

    删除项目时用：目录都删了，索引里还挂着这些条目的话，
    成片库会显示一堆「文件不存在」的幽灵条目。
    """

    scope = str(project or "").strip()
    if not scope:
        return 0
    index = load_index()
    entries = list(index.get("entries") or [])
    kept = [
        entry for entry in entries if str(entry.get("project") or "") != scope
    ]
    removed = len(entries) - len(kept)
    if removed:
        index["entries"] = kept
        save_index(index)
    return removed


def list_projects() -> list[dict[str, Any]]:
    """列出输出目录里已有的项目（``output/H3ShotDirector/<项目>/``）。"""

    base = os.path.join(output_root(), OUTPUT_ROOT)
    projects: list[dict[str, Any]] = []
    if not os.path.isdir(base):
        return projects
    for name in sorted(os.listdir(base)):
        folder = os.path.join(base, name)
        if not os.path.isdir(folder):
            continue
        films = 0
        latest = 0.0
        for dirpath, _dirnames, filenames in os.walk(folder):
            for filename in filenames:
                if Path(filename).suffix.lower() not in VIDEO_EXTENSIONS:
                    continue
                films += 1
                try:
                    latest = max(latest, os.stat(os.path.join(dirpath, filename)).st_mtime)
                except OSError:
                    continue
        projects.append(
            {
                "name": name,
                "films": films,
                "modified_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(latest)) if latest else "",
            }
        )
    projects.sort(key=lambda item: item.get("modified_at") or "", reverse=True)
    return projects


def ensure_project(name: str) -> str:
    """新建（或确保存在）一个项目目录，返回清理后的项目名。"""

    cleaned = sanitize_project_name(name)
    if not cleaned:
        raise ValueError("项目名不能为空")
    os.makedirs(os.path.join(output_root(), OUTPUT_ROOT, cleaned), exist_ok=True)
    return cleaned


def summarise_entries(entries: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {"shot": 0, "full_film": 0}
    for entry in entries:
        kind = str(entry.get("kind") or "")
        if kind in counts:
            counts[kind] += 1
    counts["total"] = sum(counts.values())
    return counts


__all__ = [
    "BRAND",
    "FULL_FILM_MARKER",
    "LIBRARY_SCHEMA",
    "OUTPUT_ROOT",
    "classify",
    "delete_entries",
    "delete_entry",
    "ensure_project",
    "library_directory",
    "library_index_path",
    "list_entries",
    "list_projects",
    "load_index",
    "rebuild_index",
    "refresh_index",
    "resolve_entry_path",
    "save_index",
    "scan_output_files",
    "summarise_entries",
]
