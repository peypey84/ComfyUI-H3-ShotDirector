"""衔接方式的两级覆盖（全局 + 逐镜）与首镜兜底。

这一轮把衔接方式与段间引导参数升格成「全局 + 逐镜」两级：逐镜不勾＝跟随全局。
后端要守住三条：

* 逐镜没设置时取全局的；逐镜设置了就以逐镜为准；
* 段间引导的五个参数同样两级化（逐镜优先，其次全局）；
* **第一个镜头没有上一镜可承接**：全局的续镜档在这里静默失效，
  退回「独立分镜」，不能把整条任务卡死；
  逐镜自己写死的仍然报错——那是用户明确选的，要让他自己改。

镜头模式是**模式优先**的：衔接方式不会把它改写成锁定值。首镜写死的续镜档
若与本镜的模式不相容，报的是「冲突」；相容时才轮到「第一个镜头」那道错。
"""

from __future__ import annotations

from h3_shot_director import control_desk_state as st


def _state(*, global_mode=None, global_context=None, shots=None, reference=False, second_mode="T2VA"):
    default_shots = [
        {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
        {"id": "shot-2", "mode": second_mode, "prompt_text": "第二镜"},
    ]
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "衔接覆盖测试"},
        "globals": {
            "duration_seconds": 5,
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
        },
        "shots": shots if shots is not None else default_shots,
    }
    if reference:
        # 多参模式必须至少有一个已启用的参考素材（高级档锁多参模式）。
        payload["materials"] = {
            "pool": [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
        }
        payload["shots"][1]["assets"] = {"images": [{"pool_id": "m1", "enabled": True}]}
    if global_mode:
        payload["globals"]["continuity_mode"] = global_mode
    if global_context:
        payload["globals"].update(global_context)
    return st.parse_control_desk_state(payload)


def _plan_error(state):
    """跑一遍生成前计划，返回它抛出的错误（没有抛就说明该拦没拦）。"""

    try:
        st.resolve_control_desk_plan(state)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("这一组状态必须被拦下来，不能进入生成")


# --------------------------------------------------------------------------- #
# 逐镜优先，其次全局
# --------------------------------------------------------------------------- #
def test_shot_follows_global_continuity_mode():
    """逐镜没写（None＝跟随全局）时取全局的衔接方式。"""

    state = _state(global_mode=st.CONTINUITY_CONTEXT_MODE)
    shot = state["shots"][1]
    assert shot["continuity"]["mode"] is None, "逐镜默认必须是「跟随全局」"
    assert st.resolve_continuity_mode(shot, state["globals"]) == st.CONTINUITY_CONTEXT_MODE


def test_shot_override_wins_over_global():
    """逐镜自己写了就以逐镜为准。"""

    shots = [
        {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
        {
            "id": "shot-2",
            "mode": "T2VA",
            "prompt_text": "第二镜",
            "continuity": {"mode": st.CONTINUITY_INDEPENDENT_MODE},
        },
    ]
    state = _state(global_mode=st.CONTINUITY_CONTEXT_MODE, shots=shots)
    assert st.resolve_continuity_mode(state["shots"][1], state["globals"]) == st.CONTINUITY_INDEPENDENT_MODE


def test_global_context_settings_are_used_when_shot_is_empty():
    """逐镜没设段间引导参数时，用全局的那一份。"""

    state = _state(
        global_mode=st.CONTINUITY_INDEPENDENT_MODE,
        global_context={
            "context_frames": 39,
            "context_mode": "continue",
            "context_redraw": 0.3,
            "keep_tail": False,
        },
    )
    config = st.resolve_shot_config(state, state["shots"][1])
    assert config["context_frames"] == 39
    assert config["context_mode"] == "continue"
    assert config["context_redraw"] == 0.3
    assert config["keep_tail"] is False
    # 「引用上段」开关已取消：这一项恒为真，硬切改由「独立分镜」表达。
    assert config["reference_prev"] is True


def test_shot_context_settings_override_global():
    """逐镜设了段间引导参数就以逐镜为准。"""

    shots = [
        {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
        {
            "id": "shot-2",
            "mode": "T2VA",
            "prompt_text": "第二镜",
            "continuity": {
                "context_frames": 5,
                "context_mode": "guide",
                "context_redraw": 0.05,
                "keep_tail": True,
            },
        },
    ]
    state = _state(
        global_mode=st.CONTINUITY_INDEPENDENT_MODE,
        global_context={"context_frames": 39, "keep_tail": False},
        shots=shots,
    )
    config = st.resolve_shot_config(state, state["shots"][1])
    assert config["context_frames"] == 5
    assert config["keep_tail"] is True
    assert config["reference_prev"] is True


# --------------------------------------------------------------------------- #
# 首镜：没有上一镜可承接
# --------------------------------------------------------------------------- #
def test_first_shot_inherits_segment_context_without_error():
    """首镜继承全局的「段间引导」时静默失效，不注入上下文，也不报错。"""

    # 第 2 镜用多参模式：高级多参续镜只多参可用，且多参要有参考素材。
    state = _state(global_mode=st.CONTINUITY_CONTEXT_MODE, reference=True, second_mode="Ref2VA")
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    first, second = plan["shots"][0], plan["shots"][1]
    assert first["continuity_source"] == st.CONTINUITY_SOURCE_NONE
    assert first["previous_index"] is None
    # 第 2 镜照常承接上一镜。
    assert second["continuity_source"] == st.CONTINUITY_SOURCE_CONTEXT
    assert second["previous_index"] == 1


def test_first_shot_inherits_tail_continuity_without_error():
    """首镜继承全局的「首帧续镜」时也要静默失效，且不改变本镜自己的模式。"""

    # 第 2 镜用首帧模式：首帧续镜只首帧可用。
    state = _state(global_mode=st.CONTINUITY_FIRST_FRAME_MODE, second_mode="I2VA")
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    first = plan["shots"][0]
    assert first["continuity_source"] == st.CONTINUITY_SOURCE_NONE
    assert first["previous_index"] is None
    # 首镜保持自己的模式：不被切成「首帧」路线，也不用手动绑首帧。
    assert first["mode"] == "T2VA"


def test_first_shot_explicit_segment_context_with_an_incompatible_mode_is_a_conflict():
    """首镜自己选了「段间引导」且模式不相容时：先报冲突。"""

    shots = [
        {
            "id": "shot-1",
            "mode": "T2VA",
            "prompt_text": "第一镜",
            "continuity": {"mode": st.CONTINUITY_CONTEXT_MODE},
        },
        {
            "id": "shot-2",
            "mode": "T2VA",
            "prompt_text": "第二镜",
            "continuity": {"mode": st.CONTINUITY_INDEPENDENT_MODE},
        },
    ]
    state = _state(shots=shots)
    conflicts = st.continuity_conflicts(state)
    assert [item["index"] for item in conflicts] == [1], f"只该报首镜这一条：{conflicts}"
    assert conflicts[0]["root"] == "shot"
    assert "冲突" in _plan_error(state), "不相容时先报冲突"


def test_first_shot_explicit_segment_context_with_a_matching_mode_is_reported():
    """模式与「段间引导」相容时，才轮到「第一个镜头没有上一镜」那道错。"""

    shots = [
        {
            "id": "shot-1",
            "mode": "Ref2VA",
            "prompt_text": "第一镜",
            "continuity": {"mode": st.CONTINUITY_CONTEXT_MODE},
        },
        {
            "id": "shot-2",
            "mode": "T2VA",
            "prompt_text": "第二镜",
            "continuity": {"mode": st.CONTINUITY_INDEPENDENT_MODE},
        },
    ]
    state = _state(shots=shots)
    assert st.continuity_conflicts(state) == []
    message = _plan_error(state)
    assert "第一个镜头" in message, f"报错要说清是首镜的问题：{message}"


def test_first_shot_explicit_tail_continuity_with_an_incompatible_mode_is_a_conflict():
    """首镜自己选了「尾帧续镜」且模式不相容时：先报冲突。"""

    shots = [
        {
            "id": "shot-1",
            "mode": "T2VA",
            "prompt_text": "第一镜",
            "continuity": {"mode": st.CONTINUITY_LAST_FRAME_MODE},
        },
        {
            "id": "shot-2",
            "mode": "T2VA",
            "prompt_text": "第二镜",
            "continuity": {"mode": st.CONTINUITY_INDEPENDENT_MODE},
        },
    ]
    state = _state(shots=shots)
    conflicts = st.continuity_conflicts(state)
    assert [item["index"] for item in conflicts] == [1], f"只该报首镜这一条：{conflicts}"
    assert conflicts[0]["root"] == "shot"
    assert "冲突" in _plan_error(state), "不相容时先报冲突"


def test_first_shot_explicit_tail_continuity_with_a_matching_mode_is_reported():
    """模式与「尾帧续镜」相容时，才轮到「第一个镜头没有上一镜」那道错。"""

    shots = [
        {
            "id": "shot-1",
            "mode": "L2VA",
            "prompt_text": "第一镜",
            "continuity": {"mode": st.CONTINUITY_LAST_FRAME_MODE},
        },
        {
            "id": "shot-2",
            "mode": "L2VA",
            "prompt_text": "第二镜",
            "continuity": {"mode": st.CONTINUITY_LAST_FRAME_MODE},
        },
    ]
    state = _state(shots=shots)
    assert st.continuity_conflicts(state) == []
    message = _plan_error(state)
    assert "第一个镜头" in message, f"报错要说清是首镜的问题：{message}"
