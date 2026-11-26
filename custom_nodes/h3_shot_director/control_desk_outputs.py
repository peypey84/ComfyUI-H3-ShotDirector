"""成片记账：导出节点落盘后登记「镜号 → 成片文件」。

工作台右下的「本镜成片」之前只依赖 ComfyUI 的 ``executed`` 事件，而那条事件：

* 对展开子图的**每个**导出节点各发一次，多镜批量时互相覆盖；
* 只在节点产生了 ``ui`` 输出时才发（ComfyUI ``execution.py``），缓存命中时不发；
* 会让 ComfyUI 1.57 在画布节点下方挂一个输出预览面板，反复重挂就是「缩略图抖动」。

所以这里改成**后端自己记账**：导出节点每落盘一个文件就登记一条，
工作台在 ``execution_success`` 之后按镜号回填，与事件机制彻底解耦。

记录同时保存在内存（最近 ``MEMORY_LIMIT`` 条）和
``ComfyUI/user/H3ShotDirector/outputs.json``（最近 ``FILE_LIMIT`` 条）里，
重启 ComfyUI 后界面依然能看到上一轮的成片记录。
"""

from __future__ import annotations

import datetime
import json
import os
import threading
import time
from typing import Any, Iterable

from .brand import OUTPUT_ROOT
from .control_desk_library import (
    SHOT_PATTERN,
    TAKE_PATTERN,
    library_directory,
    parse_shot_index,
    parse_take,
)


#: 输出前缀里的镜号与 Take 标记的正则定义在 ``control_desk_library``——
#: 成片库索引和成片账本必须用**同一份**解析规则，否则两处会给出不同的镜号。
#: 输出根目录名（工作台自己的输出根，来自 brand.py）。

#: 内存里保留多少条记录。
MEMORY_LIMIT = 200
#: 落盘索引里保留多少条记录。
FILE_LIMIT = 500

INDEX_SCHEMA = "h3-shot-director/outputs-v1.0"

_lock = threading.Lock()
_memory: list[dict[str, Any]] = []
_loaded = False


def index_path() -> str:
    """成片记录索引文件：``ComfyUI/user/H3ShotDirector/outputs.json``。"""

    return os.path.join(library_directory(), "outputs.json")


def _load() -> None:
    """把落盘索引读进内存（只读一次）。"""

    global _loaded
    if _loaded:
        return
    _loaded = True
    path = index_path()
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return
    entries = payload.get("entries") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        return
    for entry in entries:
        if isinstance(entry, dict) and entry.get("filename"):
            _memory.append(dict(entry))
    del _memory[:-MEMORY_LIMIT]


def _save() -> None:
    path = index_path()
    payload = {
        "schema": INDEX_SCHEMA,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "entries": list(_memory[-FILE_LIMIT:]),
    }
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
    except OSError:
        # 记账失败不能影响出片：界面退回用事件机制拿到的信息。
        pass


def parse_project(prefix: str) -> str:
    """从输出前缀里解析项目名（``H3ShotDirector/{项目}/...``）。"""

    text = str(prefix or "").replace("\\", "/").strip("/")
    parts = [item for item in text.split("/") if item]
    if len(parts) >= 3 and parts[0] == OUTPUT_ROOT:
        return parts[1]
    return ""


def record_output(
    *,
    prefix: str,
    filename: str,
    subfolder: str = "",
    media_type: str = "output",
    prompt_id: str = "",
    take: int = 0,
    stage: str = "",
) -> dict[str, Any]:
    """登记一条成片记录，返回这条记录。

    ``take`` 由导出节点传入：建图时算好的 Take 可能因为并发撞号
    在落盘前被临时改掉，这里记的是**真实落盘**的那一次。

    ``stage`` 记的是这条记录对应的链路阶段（落盘时是「落盘」），
    供工作台显示真实阶段名。
    """

    name = os.path.basename(str(filename or "").replace("\\", "/"))
    if not name:
        return {}
    relative = "/".join(part for part in (str(subfolder or "").replace("\\", "/").strip("/"), name) if part)
    resolved_take = int(take or 0) or parse_take(prefix) or parse_take(name)
    record = {
        "shot_index": parse_shot_index(prefix),
        "take": resolved_take,
        "is_regenerate": resolved_take >= 2,
        "project": parse_project(prefix),
        "filename": name,
        "subfolder": str(subfolder or "").replace("\\", "/").strip("/"),
        "type": str(media_type or "output"),
        "prefix": str(prefix or ""),
        "path": relative,
        "prompt_id": str(prompt_id or ""),
        "stage": str(stage or ""),
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": time.time(),
    }
    with _lock:
        _load()
        _memory.append(record)
        del _memory[:-MEMORY_LIMIT]
        _save()
    return record


def recent_outputs(since: str = "", project: str = "") -> list[dict[str, Any]]:
    """返回最近的成片记录。

    ``since`` 支持 ``YYYY-MM-DD HH:MM:SS`` 或 ISO 字符串；为空时返回全部。
    ``project`` 为空时不过滤。
    """

    with _lock:
        _load()
        entries = [dict(item) for item in _memory]
    if since:
        floor = _parse_since(since)
        if floor is not None:
            entries = [item for item in entries if float(item.get("timestamp") or 0) >= floor]
    if project:
        wanted = str(project).strip()
        entries = [item for item in entries if str(item.get("project") or "") == wanted]
    entries.sort(key=lambda item: float(item.get("timestamp") or 0), reverse=True)
    return entries


def _parse_since(value: str) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    if text.replace(".", "", 1).isdigit():
        try:
            return float(text)
        except ValueError:
            return None
    # ISO 字符串（前端 toISOString() 出来的是 UTC，带 Z）：
    # strptime 不吃这种格式，不单独处理的话 since 过滤会整个失效，
    # 于是每一轮都把历史成片全拉回来，旧记录会把新记录盖掉。
    iso = f"{text[:-1]}+00:00" if text.endswith("Z") else text
    try:
        return datetime.datetime.fromisoformat(iso).timestamp()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return time.mktime(time.strptime(text[: len(fmt) + 6], fmt))
        except ValueError:
            continue
    return None


def forget_outputs(paths: Iterable[str]) -> int:
    """从成片记账里移除这些成片，返回移除条数。

    成片库里把文件删掉之后，账本也要跟着清：账本留着已删的成片，
    工作台的「本镜成片」就会指向一个已经不存在的文件。
    """

    wanted = {_output_key(item) for item in paths if str(item or "").strip()}
    if not wanted:
        return 0
    global _memory
    with _lock:
        _load()
        before = len(_memory)
        _memory = [item for item in _memory if _output_key(item) not in wanted]
        removed = before - len(_memory)
        if removed:
            _save()
    return removed


def forget_project(project: str) -> int:
    """移除某个项目的全部成片记录，返回移除条数。

    删除项目时用：成片目录都删了，账本里还挂着这些记录的话，
    工作台的「本镜成片」会指向已经不存在的文件。
    """

    scope = str(project or "").strip()
    if not scope:
        return 0
    global _memory
    with _lock:
        _load()
        before = len(_memory)
        _memory = [
            item for item in _memory if str(item.get("project") or "") != scope
        ]
        removed = before - len(_memory)
        if removed:
            _save()
    return removed


def _output_key(item: Any) -> str:
    """成片记录的唯一定位串（``子目录/文件名``）。"""

    if isinstance(item, dict):
        subfolder = str(item.get("subfolder") or "")
        filename = str(item.get("filename") or "")
    else:
        subfolder = ""
        filename = str(item or "")
    subfolder = subfolder.replace("\\", "/").strip("/")
    filename = filename.replace("\\", "/").strip("/")
    return f"{subfolder}/{filename}" if subfolder else filename


def output_view_url(filename: str, subfolder: str = "") -> str:
    """成片的播放地址（前端直接用）。"""

    from urllib.parse import quote

    name = os.path.basename(str(filename or "").replace("\\", "/"))
    if not name:
        return ""
    folder = str(subfolder or "").replace("\\", "/").strip("/")
    url = f"/view?filename={quote(name)}&type=output"
    if folder:
        url += f"&subfolder={quote(folder)}"
    return url


__all__ = [
    "INDEX_SCHEMA",
    "MEMORY_LIMIT",
    "OUTPUT_ROOT",
    "FILE_LIMIT",
    "forget_outputs",
    "forget_project",
    "index_path",
    "output_view_url",
    "parse_project",
    "parse_shot_index",
    "parse_take",
    "recent_outputs",
    "record_output",
]
