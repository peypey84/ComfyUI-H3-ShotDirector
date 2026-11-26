"""分行提示词的时间轴规则。

界面上的联动规则是「首行 0 秒、末行结束＝本镜时长、中间行首尾相接」，
后端必须把同一套规则落到数据上，并且**对填错的时间报错**，
不能悄悄改成合法值——否则用户以为自己填的是 7 秒、实际跑的是 5 秒。
"""

from __future__ import annotations

from h3_shot_director import control_desk_state as st


def _resolve(rows, duration=5.0):
    return st._resolve_prompt_rows(rows, duration)


def test_empty_rows_stay_empty():
    assert _resolve([]) == []


def test_single_row_spans_the_whole_shot():
    rows = _resolve([{"start": 0.0, "end": None, "text": "开场"}])
    assert rows == [{"start": 0.0, "end": 5.0, "text": "开场"}]


def test_last_row_end_equals_duration():
    rows = _resolve(
        [
            {"start": 0.0, "end": 2.5, "text": "第一段"},
            {"start": 2.5, "end": None, "text": "第二段"},
        ]
    )
    assert rows[1]["end"] == 5.0


def test_middle_row_end_is_inherited_from_next_start():
    """第 1 行没填结束秒时，结束秒＝第 2 行起始秒（界面上的联动规则）。"""

    rows = _resolve(
        [
            {"start": 0.0, "end": None, "text": "第一段"},
            {"start": 2.5, "end": None, "text": "第二段"},
        ]
    )
    assert rows[0]["end"] == 2.5
    assert rows[1]["start"] == 2.5
    assert rows[1]["end"] == 5.0


def test_next_start_is_inherited_from_previous_end():
    rows = _resolve(
        [
            {"start": 0.0, "end": 2.5, "text": "第一段"},
            {"start": None, "end": None, "text": "第二段"},
        ]
    )
    assert rows[1]["start"] == 2.5


def test_first_row_start_is_forced_to_zero():
    rows = _resolve([{"start": 1.5, "end": None, "text": "开场"}])
    assert rows[0]["start"] == 0.0


def test_more_than_three_rows_are_allowed():
    """旧内核限制「最多 3 段」，现在行数不限。"""

    rows = _resolve(
        [
            {"start": 0.0, "end": 1.0, "text": "a"},
            {"start": 1.0, "end": 2.0, "text": "b"},
            {"start": 2.0, "end": 3.0, "text": "c"},
            {"start": 3.0, "end": 4.0, "text": "d"},
            {"start": 4.0, "end": None, "text": "e"},
        ]
    )
    assert len(rows) == 5
    assert rows[-1]["end"] == 5.0


def test_out_of_range_start_raises():
    try:
        _resolve([{"start": 0.0, "end": 2.0, "text": "a"}, {"start": 9.0, "end": None, "text": "b"}])
    except ValueError as exc:
        assert "超出" in str(exc)
    else:  # pragma: no cover - 断言失败时给出明确信息
        raise AssertionError("越界的起始秒必须报错")


def test_out_of_range_end_raises():
    try:
        _resolve([{"start": 0.0, "end": 99.0, "text": "a"}, {"start": 99.0, "end": None, "text": "b"}])
    except ValueError as exc:
        assert "超出" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("越界的结束秒必须报错")


def test_discontinuous_rows_raise():
    try:
        _resolve(
            [
                {"start": 0.0, "end": 2.0, "text": "a"},
                {"start": 3.0, "end": None, "text": "b"},
            ]
        )
    except ValueError as exc:
        assert "不连续" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("不连续的相邻行必须报错")


def test_start_before_previous_end_raises():
    try:
        _resolve(
            [
                {"start": 0.0, "end": 3.0, "text": "a"},
                {"start": 1.0, "end": None, "text": "b"},
            ]
        )
    except ValueError as exc:
        assert "首尾相接" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("起点早于上一行结束秒必须报错")


def test_migrated_single_row_resolves_to_full_duration():
    """旧项目打开后，一行提示词要覆盖整镜，不能只剩 0 秒。"""

    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "globals": {"duration_seconds": 8},
            "shots": [{"id": "shot-1", "mode": "T2VA", "prompt_text": "旧提示词"}],
        }
    )
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["prompt_rows"] == [
        {"start": 0.0, "end": 8.0, "text": "旧提示词"}
    ]
