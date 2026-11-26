"""衔接方式与镜头模式的**双向锁定**。

这一轮把锁定关系做成了双向的：

* 正向：衔接方式 → 锁哪些镜头模式（后端 ``CONTINUITY_MODE_LOCKS``）；
* 反向：镜头模式 → 能用哪些衔接方式（前端 ``allowedContinuityModesForShot``）。

用户在中栏选了镜头模式之后，衔接方式下拉里与它冲突的档位要**置灰**；
反过来，选了衔接方式之后，中栏的模式栏要置灰不兼容的模式。
两边的口径必须一模一样，否则界面和后端会互相打架。

锁定表现在是**相容性表**，不是改写表：镜头模式是用户自己挑的，后端不改写它；
不相容时由 ``continuity_conflicts`` 报冲突、生成前拦下，把决定权交回用户。
"""

from __future__ import annotations

from h3_shot_director import control_desk_director_pack as pack
from h3_shot_director import control_desk_graph as graph
from h3_shot_director import control_desk_state as st


def _reverse_locks() -> dict[str, tuple[str, ...]]:
    """从后端锁定表反推出「镜头模式 → 能用的衔接方式」。"""

    result: dict[str, list[str]] = {}
    for continuity, modes in st.CONTINUITY_MODE_LOCKS.items():
        for mode in modes:
            result.setdefault(mode, []).append(continuity)
    return {key: tuple(value) for key, value in result.items()}


def _plan_error(state):
    """跑一遍生成前计划，返回它抛出的错误（没有抛就说明该拦没拦）。"""

    try:
        st.resolve_control_desk_plan(state)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("这一组状态必须被拦下来，不能进入生成")


# --------------------------------------------------------------------------- #
# 锁定表本身
# --------------------------------------------------------------------------- #
def test_context_mode_locks_the_multi_ref_mode():
    """高级多参续镜与多参续镜**同规则**：只锁多参模式。"""

    assert st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_CONTEXT_MODE] == ("Ref2VA",)
    assert (
        st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_CONTEXT_MODE]
        == st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_MULTI_REF_MODE]
    )


def test_every_shot_mode_accepts_the_independent_continuity():
    """独立分镜对所有镜头模式都成立 → 反向表里每档都有它。"""

    reverse = _reverse_locks()
    for mode in ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"):
        assert st.CONTINUITY_INDEPENDENT_MODE in reverse[mode], f"{mode} 必须能用独立分镜"


def test_only_ref2va_accepts_the_multi_ref_continuities():
    """多参续镜与高级多参续镜只对多参模式成立。"""

    reverse = _reverse_locks()
    for mode in ("T2VA", "I2VA", "FL2VA", "L2VA"):
        assert st.CONTINUITY_MULTI_REF_MODE not in reverse[mode], f"{mode} 不能用多参续镜"
        assert st.CONTINUITY_CONTEXT_MODE not in reverse[mode], f"{mode} 不能用高级多参续镜"
    assert st.CONTINUITY_MULTI_REF_MODE in reverse["Ref2VA"]
    assert st.CONTINUITY_CONTEXT_MODE in reverse["Ref2VA"]


def test_frame_continuities_match_their_own_modes():
    """首帧续镜只对首帧模式、尾帧续镜只对尾帧模式。"""

    reverse = _reverse_locks()
    assert st.CONTINUITY_FIRST_FRAME_MODE in reverse["I2VA"]
    assert st.CONTINUITY_FIRST_FRAME_MODE not in reverse["Ref2VA"]
    assert st.CONTINUITY_LAST_FRAME_MODE in reverse["L2VA"]
    assert st.CONTINUITY_LAST_FRAME_MODE not in reverse["Ref2VA"]


def test_continuity_candidates_match_the_reverse_locks():
    """候选集＝与镜头模式相容、且对该镜真的生效的档位；独立分镜永远在候选里。"""

    globals_block = {"continuity_mode": st.CONTINUITY_INDEPENDENT_MODE}
    reverse = _reverse_locks()
    for mode in ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"):
        candidates = st.continuity_candidates(mode, 2, globals_block)
        assert st.CONTINUITY_INDEPENDENT_MODE in candidates, f"{mode} 必须能退回独立分镜"
        for continuity in reverse[mode]:
            assert continuity in candidates, f"{mode} 与 {continuity} 相容，必须在候选里"


def test_first_shot_candidates_drop_the_continuities_that_need_a_previous_shot():
    """首镜没有上一镜可承接：那四档对它无效，不能进候选。"""

    globals_block = {"continuity_mode": st.CONTINUITY_MULTI_REF_MODE}
    assert st.continuity_candidates("Ref2VA", 1, globals_block) == [st.CONTINUITY_INDEPENDENT_MODE]
    assert st.continuity_candidates("I2VA", 1, globals_block) == [st.CONTINUITY_INDEPENDENT_MODE]


def test_context_mode_reports_a_conflict_instead_of_changing_the_mode():
    """选了高级多参续镜但镜头模式不是多参：模式不被改写，报冲突并拦下生成。"""

    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "锁定测试"},
        "globals": {"duration_seconds": 5, "aspect_ratio": "16:9 横屏", "resolution": "480p"},
        "materials": {
            "pool": [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
        },
        "shots": [
            {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
            {
                "id": "shot-2",
                "mode": "T2VA",
                "prompt_text": "第二镜",
                "continuity": {"mode": st.CONTINUITY_CONTEXT_MODE},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
        ],
    }
    state = st.parse_control_desk_state(payload)
    assert state["shots"][1]["mode"] == "T2VA", "镜头模式不会被改写成多参"
    conflicts = st.continuity_conflicts(state)
    assert len(conflicts) == 1, f"只该报第 2 镜这一条：{conflicts}"
    conflict = conflicts[0]
    assert conflict["index"] == 2
    assert conflict["mode"] == "T2VA"
    assert conflict["continuity"] == st.CONTINUITY_CONTEXT_MODE
    assert conflict["allowed"] == ["Ref2VA"]
    assert conflict["root"] == "shot", "本镜自己写死了档位"
    assert st.CONTINUITY_INDEPENDENT_MODE in conflict["candidates"]
    assert "冲突" in _plan_error(state), "生成前要报冲突"


def test_context_mode_runs_the_multi_ref_shot_as_it_is():
    """镜头模式本来就是多参时：高级多参续镜照常生效，模式不动。"""

    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "锁定测试"},
        "globals": {"duration_seconds": 5, "aspect_ratio": "16:9 横屏", "resolution": "480p"},
        "materials": {
            "pool": [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
        },
        "shots": [
            {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
            {
                "id": "shot-2",
                "mode": "Ref2VA",
                "prompt_text": "第二镜",
                "continuity": {"mode": st.CONTINUITY_CONTEXT_MODE},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
        ],
    }
    state = st.parse_control_desk_state(payload)
    assert state["shots"][1]["mode"] == "Ref2VA"
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    assert plan["shots"][1]["continuity_source"] == st.CONTINUITY_SOURCE_CONTEXT


# --------------------------------------------------------------------------- #
# 随机种子：负数＝每次随机，非负＝固定
# --------------------------------------------------------------------------- #
def test_seed_semantics_negative_is_random():
    """种子为负数表示「每次随机」；0 与其它非负数都是固定种子。"""

    assert graph._resolve_seed(0) == 0, "0 是固定种子，不是随机"
    assert graph._resolve_seed(42) == 42
    assert graph._resolve_seed(-1) != graph._resolve_seed(-1), "负数每次都不同"
    assert graph._resolve_seed(-1) >= 0



# --------------------------------------------------------------------------- #
# 导演包：这一轮改过的参数必须逐字段跟着包走
# --------------------------------------------------------------------------- #
def _state() -> dict:
    """带一份参考素材的两镜项目（第二镜走高级多参续镜）。"""

    import os

    from h3_shot_director import control_desk_materials as materials

    relative = "H3ShotDirector/锁定测试/主角.png"
    target = os.path.join(materials.input_root(), *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "锁定测试"},
        "globals": {
            "prompt_text": "统一画风",
            "duration_seconds": 5,
            "seed": -1,
            "continuity_mode": st.CONTINUITY_MULTI_REF_MODE,
        },
        "materials": {
            "pool": [
                {"id": "m1", "kind": "image", "filename": relative, "alias": "主角"},
            ]
        },
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "Ref2VA",
                "prompt_text": "第一镜",
                "continuity": {"mode": st.CONTINUITY_INDEPENDENT_MODE},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
            {
                "id": "shot-2",
                "title": "镜头2",
                "mode": "Ref2VA",
                "prompt_text": "第二镜",
                "production": {"seed": 7, "duration_seconds": 5},
                "continuity": {
                    "mode": st.CONTINUITY_CONTEXT_MODE,
                    "context_frames": 39,
                    "context_mode": "continue",
                    "context_redraw": 0.25,
                    "keep_tail": False,
                },
                # 与第一镜共用同一份素材：导入后素材池里应该只有一条。
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
        ],
    }


def _round_trip() -> dict:
    state = st.parse_control_desk_state(_state())
    payload, report = pack.export_pack(state, "锁定测试")
    assert report["ok"], report
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    return merged


def test_director_pack_carries_the_locked_continuity():
    """导演包要带上镜头模式与衔接方式（含段间引导参数）。"""

    merged = _round_trip()
    second = merged["shots"][1]
    assert second["mode"] == "Ref2VA", "镜头模式要跟着包走"
    assert second["continuity"]["mode"] == st.CONTINUITY_CONTEXT_MODE, "衔接方式要跟着包走"
    assert second["continuity"]["context_frames"] == 39
    assert second["continuity"]["context_mode"] == "continue"
    assert second["continuity"]["keep_tail"] is False


def test_director_pack_keeps_one_pool_entry_for_a_shared_material():
    """同一份素材被两镜引用：导入后素材池里**只有一条**，不能每镜各建一条。"""

    merged = _round_trip()
    pool = merged["materials"]["pool"]
    assert len(pool) == 1, f"同一份素材不该被重复建池：{[item['filename'] for item in pool]}"


def test_director_pack_keeps_the_global_seed_and_continuity():
    """全局种子与全局衔接方式也要跟着包走（覆盖导入时）。"""

    merged = _round_trip()
    assert merged["globals"]["seed"] == -1, "全局种子要跟着包走（-1＝每次随机）"
    assert merged["globals"]["continuity_mode"] == st.CONTINUITY_MULTI_REF_MODE
