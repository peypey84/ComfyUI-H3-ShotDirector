"""成片库与成片账本：Take 解析、索引字段与排序。

这一轮成片命名加了 Take（``SH0001_Take2_5s_12step``），
成片库要能认出「第几次生成」，并按**镜号 → Take** 排，
而不是再按修改时间倒序（那样第 2 镜会排到第 1 镜前面）。
"""

from __future__ import annotations

import os

from h3_shot_director import control_desk_library as library
from h3_shot_director import control_desk_outputs as outputs


def _write(relative: str, content: bytes = b"x") -> str:
    root = library.output_root()
    target = os.path.join(root, *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(content)
    return target


def _clear() -> None:
    import shutil

    root = library.output_root()
    if os.path.isdir(root):
        shutil.rmtree(root)
    os.makedirs(root, exist_ok=True)
    index = library.library_index_path()
    if os.path.isfile(index):
        os.remove(index)


def test_parse_take_reads_the_take_number():
    assert outputs.parse_take("H3ShotDirector/项目/SH0001_Take3_5s_12step") == 3
    assert outputs.parse_take("H3ShotDirector/项目/SH0001_5s_12step") == 0


def test_parse_shot_index_still_works():
    assert outputs.parse_shot_index("H3ShotDirector/项目/SH0007_Take1_5s_12step") == 7
    assert outputs.parse_shot_index("E001_S001_SH0003_Take2_5s_12step") == 3


def test_scan_adds_shot_index_take_and_is_regenerate():
    _clear()
    _write("H3ShotDirector/短片/SH0001_Take1_5s_12step.mp4")
    _write("H3ShotDirector/短片/SH0001_Take2_5s_12step.mp4")
    entries = {
        entry["filename"]: entry for entry in library.scan_output_files()
    }
    first = entries["SH0001_Take1_5s_12step.mp4"]
    second = entries["SH0001_Take2_5s_12step.mp4"]
    assert first["shot_index"] == 1
    assert first["take"] == 1
    assert first["is_regenerate"] is False
    assert second["take"] == 2
    assert second["is_regenerate"] is True
    assert first["project"] == "短片"


def test_entries_are_sorted_by_shot_then_take():
    _clear()
    _write("H3ShotDirector/短片/SH0002_Take1_5s_12step.mp4")
    _write("H3ShotDirector/短片/SH0001_Take2_5s_12step.mp4")
    _write("H3ShotDirector/短片/SH0001_Take1_5s_12step.mp4")
    library.rebuild_index()
    names = [entry["filename"] for entry in library.list_entries()]
    assert names == [
        "SH0001_Take1_5s_12step.mp4",
        "SH0001_Take2_5s_12step.mp4",
        "SH0002_Take1_5s_12step.mp4",
    ]


def test_record_output_carries_take_and_regenerate_flag():
    record = outputs.record_output(
        prefix="H3ShotDirector/短片/SH0004_Take2_5s_12step",
        filename="SH0004_Take2_5s_12step.mp4",
        subfolder="H3ShotDirector/短片",
    )
    assert record["shot_index"] == 4
    assert record["take"] == 2
    assert record["is_regenerate"] is True
    assert record["project"] == "短片"


def test_record_output_accepts_an_explicit_take():
    """落盘前撞号把 Take 顶上去时，账本要记真实的那一次。"""

    record = outputs.record_output(
        prefix="H3ShotDirector/短片/SH0004_Take1_5s_12step",
        filename="SH0004_Take1_5s_12step.mp4",
        subfolder="H3ShotDirector/短片",
        take=3,
    )
    assert record["take"] == 3
    assert record["is_regenerate"] is True
