"""续镜基准的取帧优先级：本镜指定 → 上一镜 last_output → 成片账本。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "stubs"))

import _pkg

_pkg.ensure_package()

from h3_shot_director import control_desk_graph as graph  # noqa: E402


def _unavailable(_path):
    raise ValueError("成片文件不存在")


def _run(monkeypatch_existing, state, entry):
    """在「只认这几个路径存在」的沙盘里跑一次解析。"""

    original_resolve = graph.resolve_output_video_path
    original_records = graph._output_record_paths
    graph.resolve_output_video_path = (
        lambda path: path if path in monkeypatch_existing else _unavailable(path)
    )
    graph._output_record_paths = lambda _state, _index: []
    try:
        return graph._resolve_previous_output(state, entry, 1)
    finally:
        graph.resolve_output_video_path = original_resolve
        graph._output_record_paths = original_records


def _state(last_output: dict | None):
    return {
        "project": {"name": "短片"},
        "shots": [
            {"id": "shot-1", "last_output": last_output},
            {"id": "shot-2"},
        ],
    }


def _entry(prev_output: dict | None):
    return {
        "index": 2,
        "config": {"continuity": {"prev_output": prev_output}},
    }


def test_chosen_take_wins_over_last_output():
    """用户选了 Take1，就别用 last_output 里更新的 Take2。"""

    state = _state({"path": "H3ShotDirector/短片/SH0001_Take2.mp4"})
    entry = _entry(
        {
            "filename": "SH0001_Take1.mp4",
            "path": "H3ShotDirector/短片/SH0001_Take1.mp4",
            "take": 1,
        }
    )
    path, source = _run(
        {"H3ShotDirector/短片/SH0001_Take1.mp4", "H3ShotDirector/短片/SH0001_Take2.mp4"},
        state,
        entry,
    )
    assert path.endswith("SH0001_Take1.mp4")
    assert "续镜基准" in source


def test_missing_chosen_take_falls_back_to_last_output():
    """选中的 Take 被删了：退回上一镜最近一次落盘的成片，而不是直接报错。"""

    state = _state({"path": "H3ShotDirector/短片/SH0001_Take2.mp4"})
    entry = _entry(
        {
            "filename": "SH0001_Take1.mp4",
            "path": "H3ShotDirector/短片/SH0001_Take1.mp4",
            "take": 1,
        }
    )
    path, source = _run({"H3ShotDirector/短片/SH0001_Take2.mp4"}, state, entry)
    assert path.endswith("SH0001_Take2.mp4")
    assert "最近一次落盘" in source


def test_all_records_missing_raises_with_actionable_message():
    """记录都在、文件都不在：报错要说清是哪一镜、能怎么办。"""

    state = _state({"path": "H3ShotDirector/短片/SH0001_Take2.mp4"})
    entry = _entry(
        {
            "filename": "SH0001_Take1.mp4",
            "path": "H3ShotDirector/短片/SH0001_Take1.mp4",
            "take": 1,
        }
    )
    try:
        _run(set(), state, entry)
    except ValueError as error:
        message = str(error)
        assert "镜头2" in message and "镜头1" in message
        assert "续镜基准" in message
        assert "独立分镜" in message
    else:  # pragma: no cover - 走到这里说明没抛错
        raise AssertionError("所有记录都失效时必须报错")
