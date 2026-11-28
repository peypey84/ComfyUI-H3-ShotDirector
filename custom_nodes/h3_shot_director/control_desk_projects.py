"""项目快照：把工作台当前设置存成「项目文件」，切项目时按它回填。

以前「项目」只是输出目录里的一个文件夹（``output/H3ShotDirector/<项目名>/``），
目录里存着成片，但**设置**（分镜、提示词、素材池、全局参数）只活在节点 widget 里。
换一个项目就等于丢掉上一个项目的全部设置。

现在每个项目多了一份快照：``ComfyUI/user/H3ShotDirector/projects.json``。

* 「保存项目」把当前状态写进去；
* 下拉框切项目时，把目标项目**最后一次保存**的快照读回来；
* 没保存过的项目 = 空白项目（只有一个空镜头）。

另外这里还负责**一次性目录迁移**：产品改名后，本项目在 output / input / user
里的专属目录都换成了 ``H3ShotDirector``，旧目录要原样搬过去（只搬不删）。
"""

from __future__ import annotations

import json
import os
import shutil
import time
from typing import Any

import folder_paths

try:
    from .brand import IMPORT_SUBDIR, OUTPUT_ROOT, USER_DIRNAME
except ImportError:  # direct pure-module tests
    from brand import IMPORT_SUBDIR, OUTPUT_ROOT, USER_DIRNAME  # type: ignore[no-redef]


PROJECTS_SCHEMA = "h3-shot-director/projects-v1.0"

#: 旧目录名 → 新目录名。迁移只做这一层改名，不动目录内部结构。
LEGACY_OUTPUT_ROOT = "H3ShotDesk"
LEGACY_IMPORT_SUBDIR = "h3sd_import"
LEGACY_USER_DIRNAME = "h3sd"


# --------------------------------------------------------------------------- #
# 存储位置
# --------------------------------------------------------------------------- #
def projects_directory() -> str:
    """用户数据目录：ComfyUI/user/H3ShotDirector/。"""

    path = os.path.join(os.path.abspath(folder_paths.get_user_directory()), USER_DIRNAME)
    os.makedirs(path, exist_ok=True)
    return path


def projects_index_path() -> str:
    """项目快照索引：ComfyUI/user/H3ShotDirector/projects.json。"""

    return os.path.join(projects_directory(), "projects.json")


# --------------------------------------------------------------------------- #
# 读写
# --------------------------------------------------------------------------- #
def load_projects() -> dict[str, dict[str, Any]]:
    """读取全部项目快照；文件缺失或损坏时返回空结构（不让界面崩）。"""

    path = projects_index_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict):
        return {}
    projects = payload.get("projects")
    if not isinstance(projects, dict):
        return {}
    return {str(key): value for key, value in projects.items() if isinstance(value, dict)}


def _write_projects(projects: dict[str, dict[str, Any]]) -> str:
    """原子写：先写临时文件再替换，避免写一半断电把索引弄坏。"""

    path = projects_index_path()
    payload = {
        "schema": PROJECTS_SCHEMA,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "projects": projects,
    }
    temp = f"{path}.tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(temp, path)
    return path


def save_project(name: str, state: dict[str, Any]) -> dict[str, Any]:
    """保存项目快照。

    未命名项目存不了（快照按项目名存键，没有名字就没有归属），
    直接抛 :class:`ValueError`，由 HTTP 层转成 400。
    """

    cleaned = str(name or "").strip()
    if not cleaned:
        raise ValueError("项目未命名：请先给项目命名再保存项目。")
    if not isinstance(state, dict):
        raise ValueError("state 必须是对象")

    projects = load_projects()
    projects[cleaned] = {
        "name": cleaned,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "state": state,
    }
    _write_projects(projects)
    return {"ok": True, "name": cleaned, "saved_at": projects[cleaned]["saved_at"]}


def load_project(name: str) -> dict[str, Any] | None:
    """取某个项目最后一次保存的快照；没有就返回 None。"""

    key = str(name or "").strip()
    if not key:
        return None
    record = load_projects().get(key)
    if not record:
        return None
    return {
        "name": str(record.get("name") or key),
        "saved_at": str(record.get("saved_at") or ""),
        "state": record.get("state") if isinstance(record.get("state"), dict) else None,
    }


def list_saved_projects() -> list[dict[str, Any]]:
    """列出已保存的项目。"""

    result: list[dict[str, Any]] = []
    for name, record in load_projects().items():
        state = record.get("state") if isinstance(record.get("state"), dict) else {}
        shots = state.get("shots")
        result.append(
            {
                "name": name,
                "saved": True,
                "saved_at": str(record.get("saved_at") or ""),
                "shots": len(shots) if isinstance(shots, list) else 0,
            }
        )
    result.sort(key=lambda item: item.get("saved_at") or "", reverse=True)
    return result


# --------------------------------------------------------------------------- #
# 项目目录
# --------------------------------------------------------------------------- #
def project_output_dir(name: str) -> str:
    """项目的成片目录：``output/H3ShotDirector/<项目名>/``。"""

    from .control_desk_library import sanitize_project_name

    cleaned = sanitize_project_name(name)
    if not cleaned:
        raise ValueError("项目名为空：无法定位项目目录。")
    return os.path.join(
        os.path.abspath(folder_paths.get_output_directory()), OUTPUT_ROOT, cleaned
    )


def project_input_dir(name: str) -> str:
    """项目的素材目录：``input/H3ShotDirector/<项目名>/``。"""

    from .control_desk_library import sanitize_project_name

    cleaned = sanitize_project_name(name)
    if not cleaned:
        raise ValueError("项目名为空：无法定位项目目录。")
    return os.path.join(
        os.path.abspath(folder_paths.get_input_directory()), IMPORT_SUBDIR, cleaned
    )


def ensure_project_dirs(name: str) -> dict[str, str]:
    """新建项目时**实时**创建 output 与 input 两个目录。

    以前目录是「出片时才建」，用户新建项目后素材上传、成片落盘
    都是碰运气。现在建项目就把两个目录立起来，路径是确定的。
    """

    output_dir = project_output_dir(name)
    input_dir = project_input_dir(name)
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(input_dir, exist_ok=True)
    return {"output_dir": output_dir, "input_dir": input_dir}


def rename_project_dirs(old_name: str, new_name: str) -> dict[str, Any]:
    """项目改名时同步搬移 output / input 两个目录。"""

    old_output = project_output_dir(old_name)
    old_input = project_input_dir(old_name)
    new_output = project_output_dir(new_name)
    new_input = project_input_dir(new_name)
    moved: list[str] = []
    if os.path.isdir(old_output) and old_output != new_output:
        os.makedirs(os.path.dirname(new_output), exist_ok=True)
        if not os.path.exists(new_output):
            shutil.move(old_output, new_output)
            moved.append(new_output)
    if os.path.isdir(old_input) and old_input != new_input:
        os.makedirs(os.path.dirname(new_input), exist_ok=True)
        if not os.path.exists(new_input):
            shutil.move(old_input, new_input)
            moved.append(new_input)
    return {"ok": True, "moved": moved}


# --------------------------------------------------------------------------- #
# 删除项目
# --------------------------------------------------------------------------- #
def _project_asset_prefix(name: str) -> str:
    """该项目素材在输入目录里的相对路径前缀（``H3ShotDirector/<项目名>/``）。"""

    from .control_desk_library import sanitize_project_name

    cleaned = sanitize_project_name(name)
    return f"{IMPORT_SUBDIR}/{cleaned}/" if cleaned else ""


def delete_project_preview(name: str) -> dict[str, Any]:
    """返回「删除这个项目会删掉什么」清单——**不真的删**。

    确认弹窗要靠它把不可逆的后果一条条摊给用户看。
    """

    from .control_desk_library import library_index_path, load_index, sanitize_project_name

    raw = str(name or "").strip()
    if not raw:
        raise ValueError("项目名为空：没有要删除的项目。")
    cleaned = sanitize_project_name(raw)
    if not cleaned:
        raise ValueError("项目名不合法：没有要删除的项目。")

    items: list[dict[str, Any]] = []
    warnings: list[str] = []

    output_dir = project_output_dir(raw)
    if os.path.isdir(output_dir):
        files = sum(len(names) for _root, _dirs, names in os.walk(output_dir))
        items.append({"label": "成片目录", "path": output_dir, "count": files})
    input_dir = project_input_dir(raw)
    if os.path.isdir(input_dir):
        files = sum(len(names) for _root, _dirs, names in os.walk(input_dir))
        items.append({"label": "素材目录", "path": input_dir, "count": files})

    projects = load_projects()
    if raw in projects:
        items.append({"label": "项目快照", "path": projects_index_path(), "count": 1})
    elif cleaned in projects:
        items.append({"label": "项目快照", "path": projects_index_path(), "count": 1})
    else:
        warnings.append("这个项目没有保存过快照。")

    index = load_index()
    films = [
        entry for entry in index.get("entries") or []
        if str(entry.get("project") or "") in {raw, cleaned}
    ]
    if films:
        items.append({"label": "成片库索引", "path": library_index_path(), "count": len(films)})

    prefix = _project_asset_prefix(raw)
    referenced = 0
    for other_name, record in projects.items():
        if other_name in {raw, cleaned}:
            continue
        state = record.get("state") if isinstance(record.get("state"), dict) else {}
        pool = ((state.get("materials") or {}).get("pool")) or []
        if any(
            str(item.get("filename") or "").replace("\\", "/").startswith(prefix)
            for item in pool
            if isinstance(item, dict)
        ):
            referenced += 1
    if referenced:
        items.append({"label": "其它项目里的素材引用", "path": projects_index_path(), "count": referenced})
        warnings.append(
            f"另有 {referenced} 个项目的快照引用了这个项目的素材，删除后这些引用会被清空。"
        )

    return {
        "name": raw,
        "dir_name": cleaned,
        "exists": bool(items),
        "items": items,
        "warnings": warnings,
        "irreversible": True,
    }


def delete_project(name: str) -> dict[str, Any]:
    """删除项目：快照 + 成片目录 + 素材目录 + 成片库索引 + 成片账本 + 引用。

    **不可逆**：任一步失败就直接报错，已经删掉的部分不回滚
    （回滚一份已经删掉的用户数据比留着半删状态更危险）。
    """

    from .control_desk_library import (
        forget_project_entries,
        load_index,
        sanitize_project_name,
        save_index,
    )

    raw = str(name or "").strip()
    if not raw:
        raise ValueError("项目名为空：没有要删除的项目。")
    cleaned = sanitize_project_name(raw)
    if not cleaned:
        raise ValueError("项目名不合法：没有要删除的项目。")

    removed: dict[str, Any] = {
        "snapshot": False,
        "output_dir": False,
        "input_dir": False,
        "library_entries": 0,
        "ledger_entries": 0,
        "cleared_references": 0,
    }

    # 1) 项目快照
    projects = load_projects()
    for key in (raw, cleaned):
        if key in projects:
            projects.pop(key, None)
            _write_projects(projects)
            removed["snapshot"] = True
            break

    # 2) 成片目录
    output_dir = project_output_dir(raw)
    if os.path.isdir(output_dir):
        shutil.rmtree(output_dir)
        removed["output_dir"] = True

    # 3) 素材目录
    input_dir = project_input_dir(raw)
    if os.path.isdir(input_dir):
        shutil.rmtree(input_dir)
        removed["input_dir"] = True

    # 4) 成片库索引
    removed["library_entries"] = forget_project_entries(raw)
    if not removed["library_entries"]:
        removed["library_entries"] = forget_project_entries(cleaned)

    # 5) 成片账本
    try:
        from .control_desk_outputs import forget_project

        removed["ledger_entries"] = forget_project(raw) or forget_project(cleaned)
    except Exception:  # noqa: BLE001 - 账本清理失败不该让删除整体失败
        removed["ledger_entries"] = 0

    # 6) 其它项目快照里指向本项目素材的引用
    prefix = _project_asset_prefix(raw)
    projects = load_projects()
    changed = False
    for key, record in projects.items():
        if key in {raw, cleaned}:
            continue
        state = record.get("state") if isinstance(record.get("state"), dict) else None
        if not isinstance(state, dict):
            continue
        pool = ((state.get("materials") or {}).get("pool")) or []
        kept = [
            item
            for item in pool
            if not (
                isinstance(item, dict)
                and str(item.get("filename") or "").replace("\\", "/").startswith(prefix)
            )
        ]
        if len(kept) != len(pool):
            materials_block = state.get("materials")
            dropped_ids = {
                str(item.get("id") or "")
                for item in pool
                if isinstance(item, dict)
                and str(item.get("filename") or "").replace("\\", "/").startswith(prefix)
            }
            if isinstance(materials_block, dict):
                materials_block["pool"] = kept
            # 镜头里的素材位也要一起清。
            # 只清池条目是不够的：素材位还指着已经删掉的 id，
            # 这个项目的快照就再也打不开（解析时直接报「引用了不存在的素材」）。
            for shot in state.get("shots") or []:
                if not isinstance(shot, dict):
                    continue
                assets = shot.get("assets")
                if not isinstance(assets, dict):
                    assets = {}
                for group in ("images", "videos", "audios"):
                    for slot in assets.get(group) or []:
                        if not isinstance(slot, dict):
                            continue
                        if str(slot.get("pool_id") or "") in dropped_ids:
                            slot["pool_id"] = ""
                            slot["enabled"] = False
                for frame_key in ("first_frame", "last_frame"):
                    slot = assets.get(frame_key)
                    if not isinstance(slot, dict):
                        continue
                    if str(slot.get("pool_id") or "") in dropped_ids:
                        slot["pool_id"] = ""
                        slot["enabled"] = False
                usage = shot.get("usage")
                if isinstance(usage, dict):
                    for bucket in ("character", "background"):
                        usage[bucket] = [
                            item
                            for item in (usage.get(bucket) or [])
                            if str(item) not in dropped_ids
                        ]
                tweaks = shot.get("usage_tweaks")
                if isinstance(tweaks, dict):
                    for pool_id in dropped_ids:
                        tweaks.pop(pool_id, None)
                # 主体条目：绑定的素材没了，绑定关系也要摘掉（否则主体指向不存在的图）。
                subjects = shot.get("subjects")
                if isinstance(subjects, list):
                    for subject in subjects:
                        if not isinstance(subject, dict):
                            continue
                        subject["pool_ids"] = [
                            item
                            for item in (subject.get("pool_ids") or [])
                            if str(item) not in dropped_ids
                        ]
            removed["cleared_references"] += len(pool) - len(kept)
            changed = True
    if changed:
        _write_projects(projects)

    return {"ok": True, "name": raw, "removed": removed}


# --------------------------------------------------------------------------- #
# 与输出目录里的项目合并
# --------------------------------------------------------------------------- #
def merged_project_list() -> list[dict[str, Any]]:
    """项目下拉框的完整列表：已保存的项目 ∪ 输出目录里已有成片的目录。

    两边都要：只列已保存的会让「有片子但没存过设置」的项目消失；
    只列输出目录的则看不到刚保存、还没出片的项目。
    """

    from .control_desk_library import list_projects

    merged: dict[str, dict[str, Any]] = {}
    for item in list_projects():
        merged[str(item.get("name") or "")] = {
            "name": str(item.get("name") or ""),
            "films": int(item.get("films") or 0),
            "saved": False,
            "saved_at": "",
            "modified_at": str(item.get("modified_at") or ""),
            "shots": 0,
        }
    for item in list_saved_projects():
        name = str(item.get("name") or "")
        if not name:
            continue
        existing = merged.get(name)
        if existing:
            existing["saved"] = True
            existing["saved_at"] = item.get("saved_at") or ""
            existing["shots"] = int(item.get("shots") or 0)
        else:
            merged[name] = {
                "name": name,
                "films": 0,
                "saved": True,
                "saved_at": item.get("saved_at") or "",
                "modified_at": "",
                "shots": int(item.get("shots") or 0),
            }
    result = list(merged.values())
    result.sort(
        key=lambda item: (item.get("saved_at") or item.get("modified_at") or ""),
        reverse=True,
    )
    return result


# --------------------------------------------------------------------------- #
# 旧目录迁移
# --------------------------------------------------------------------------- #
def _move_legacy_dir(source: str, target: str) -> bool:
    """把旧目录的内容搬到新目录。

    * 目标不存在 → 整个目录搬走；
    * 目标已存在 → **逐个文件**搬过去，**同名文件保留目标那份**
      （不覆盖、不删除用户数据），搬完把已经空掉的旧目录清掉。

    任何异常都吞掉——迁移失败不该阻断 ComfyUI 启动。
    """

    try:
        if not os.path.isdir(source):
            return False
        if not os.path.exists(target):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(source, target)
            return True

        moved = False
        for root, _dirs, files in os.walk(source):
            for name in files:
                old_path = os.path.join(root, name)
                new_path = os.path.join(target, os.path.relpath(old_path, source))
                if os.path.exists(new_path):
                    # 同名：目标那份留下，旧目录里这份也不删（只搬不删）。
                    continue
                os.makedirs(os.path.dirname(new_path), exist_ok=True)
                shutil.move(old_path, new_path)
                moved = True
        # 只清空掉的目录，不删任何还有内容的目录。
        for root, dirs, files in os.walk(source, topdown=False):
            if not dirs and not files:
                os.rmdir(root)
        return moved
    except OSError:
        return False


def _json_has_entries(path: str) -> bool:
    """索引文件里是不是有内容（用来判断能不能用旧的那份补位）。"""

    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    for key in ("items", "entries", "outputs", "projects"):
        value = payload.get(key)
        if isinstance(value, (list, dict)) and value:
            return True
    return False


def _rewrite_json_paths(path: str, replacements: list[tuple[str, str]]) -> bool:
    """把 JSON 里出现的旧路径前缀换成新的（成片索引、账本、项目快照）。"""

    if not os.path.isfile(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return False
    original = text
    for old, new in replacements:
        text = text.replace(old, new)
    if text == original:
        return False
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        return False
    return True


def migrate_legacy_paths() -> dict[str, Any]:
    """把旧目录结构搬到新目录结构下（只搬不删，幂等）。

    * ``output/H3ShotDesk/`` → ``output/H3ShotDirector/``
    * ``input/h3sd_import/`` → ``input/H3ShotDirector/``
    * ``user/h3sd/`` → ``user/H3ShotDirector/``
    * 索引/账本/项目快照里的路径前缀同步改写
    """

    report: dict[str, Any] = {"moved": [], "rewritten": [], "errors": []}
    output_root = os.path.abspath(folder_paths.get_output_directory())
    input_root = os.path.abspath(folder_paths.get_input_directory())
    user_root = os.path.abspath(folder_paths.get_user_directory())

    moves = [
        (os.path.join(output_root, LEGACY_OUTPUT_ROOT), os.path.join(output_root, OUTPUT_ROOT)),
        (os.path.join(input_root, LEGACY_IMPORT_SUBDIR), os.path.join(input_root, IMPORT_SUBDIR)),
        (os.path.join(user_root, LEGACY_USER_DIRNAME), os.path.join(user_root, USER_DIRNAME)),
    ]
    for source, target in moves:
        try:
            if _move_legacy_dir(source, target):
                report["moved"].append({"from": source, "to": target})
        except Exception as error:  # noqa: BLE001 - 迁移失败不阻断启动
            report["errors"].append(f"{source}: {error}")

    # 旧用户目录里可能还留着索引文件（目标目录已存在时的兜底）：
    # 目标没有就直接搬过去；目标是**空的**就拿旧的那份补位（用户的老成片库不能凭空消失）。
    # 这一步必须在「路径前缀改写」**之前**，否则搬过来的旧索引里还带着老路径前缀。
    legacy_user = os.path.join(user_root, LEGACY_USER_DIRNAME)
    if os.path.isdir(legacy_user):
        for name in ("library.json", "outputs.json", "projects.json"):
            source = os.path.join(legacy_user, name)
            target = os.path.join(
                os.path.abspath(folder_paths.get_user_directory()), USER_DIRNAME, name
            )
            if not os.path.isfile(source):
                continue
            if os.path.isfile(target) and _json_has_entries(target):
                continue
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(source, target)
                report["rewritten"].append(target)
            except OSError as error:
                report["errors"].append(f"{source}: {error}")

    # 路径前缀改写：成片索引 / 成片账本 / 项目快照里的素材引用。
    replacements = [
        (f"{LEGACY_OUTPUT_ROOT}/", f"{OUTPUT_ROOT}/"),
        (f"{LEGACY_IMPORT_SUBDIR}/", f"{IMPORT_SUBDIR}/"),
    ]
    for path in (
        os.path.join(os.path.abspath(folder_paths.get_user_directory()), USER_DIRNAME, "library.json"),
        os.path.join(os.path.abspath(folder_paths.get_user_directory()), USER_DIRNAME, "outputs.json"),
        os.path.join(os.path.abspath(folder_paths.get_user_directory()), USER_DIRNAME, "projects.json"),
    ):
        try:
            if _rewrite_json_paths(path, replacements):
                report["rewritten"].append(path)
        except Exception as error:  # noqa: BLE001
            report["errors"].append(f"{path}: {error}")

    return report


__all__ = [
    "PROJECTS_SCHEMA",
    "delete_project",
    "delete_project_preview",
    "ensure_project_dirs",
    "list_saved_projects",
    "load_project",
    "load_projects",
    "merged_project_list",
    "migrate_legacy_paths",
    "project_input_dir",
    "project_output_dir",
    "projects_directory",
    "projects_index_path",
    "rename_project_dirs",
    "save_project",
]
