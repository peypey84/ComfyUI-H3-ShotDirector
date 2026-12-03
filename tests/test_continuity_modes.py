"""衔接方式五档的口径与建图接线。

衔接方式与镜头模式现在是**模式优先**：镜头模式是用户自己挑的，后端一律不改写它；
两者不相容时由 ``continuity_conflicts`` 报冲突，并在生成前拦下来（改哪一项由用户决定）。

    独立分镜      完全硬切；所有镜头模式都可选。
    多参续镜      上一镜尾帧作为额外参考帧；只多参可用。
    首帧续镜      锁定首帧模式；上一镜尾帧＝本镜首帧。
    尾帧续镜      锁定尾帧模式；上一镜尾帧＝本镜尾帧。
    高级多参续镜   段间引导；与「多参续镜」同规则——只多参可用。

「引用上段」开关已经取消：硬切改由「独立分镜」表达。
"""

from __future__ import annotations

from h3_shot_director import control_desk_state as st


def _state(*, shots=None, continuity_mode=None):
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "五档衔接测试"},
        "globals": {
            "duration_seconds": 5,
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
        },
        "shots": shots
        if shots is not None
        else [
            {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
            {"id": "shot-2", "mode": "T2VA", "prompt_text": "第二镜"},
        ],
    }
    if continuity_mode:
        payload["globals"]["continuity_mode"] = continuity_mode
    return st.parse_control_desk_state(payload)


def _two_shots(second_continuity=None, second_mode="T2VA", reference=False, frames=False):
    """两镜；给第二镜挂上衔接方式（可选）、参考素材（可选）与帧素材（可选）。

    第二镜的镜头模式由调用方给：**相容**的组合才谈得上「这一档的 mechanics」；
    不相容的组合留给冲突用例去断言。
    """

    second = {"id": "shot-2", "mode": second_mode, "prompt_text": "第二镜"}
    if second_continuity:
        second["continuity"] = {"mode": second_continuity}
    assets = {}
    if reference:
        assets["images"] = [{"pool_id": "m1", "enabled": True}]
    if frames:
        # 首尾帧模式必须自己绑首帧与尾帧，否则状态解析就报「需要上传并启用首帧与尾帧」。
        assets["first_frame"] = {"pool_id": "m2", "enabled": True}
        assets["last_frame"] = {"pool_id": "m3", "enabled": True}
    if assets:
        second["assets"] = assets
    shots = [{"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"}, second]
    pool = [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
    if frames:
        pool.extend(
            [
                {"id": "m2", "kind": "image", "filename": "b.png", "alias": "首帧"},
                {"id": "m3", "kind": "image", "filename": "c.png", "alias": "尾帧"},
            ]
        )
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "五档衔接测试"},
        "globals": {
            "duration_seconds": 5,
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
        },
        "materials": {"pool": pool},
        "shots": shots,
    }
    return st.parse_control_desk_state(payload)


def _build_graph(state):
    """建图（跳过「模型文件在不在磁盘上」这道真实环境检查）。"""

    from h3_shot_director import control_desk_models as models
    from h3_shot_director import control_desk_graph as graph

    original = models.missing_required_components
    models.missing_required_components = lambda selection, mode: []
    try:
        return graph.build_control_desk_graph(state)
    finally:
        models.missing_required_components = original


def _node_by_suffix(prompt, suffix):
    for node_id, node in prompt.items():
        if node_id.endswith(suffix):
            return node
    raise AssertionError(f"展开图里没有 {suffix} 节点")


def _plan_error(state):
    """跑一遍生成前计划，返回它抛出的错误（没有抛就说明该拦没拦）。"""

    try:
        st.resolve_control_desk_plan(state)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("这一组状态必须被拦下来，不能进入生成")


# --------------------------------------------------------------------------- #
# 五档的声明
# --------------------------------------------------------------------------- #
def test_five_modes_are_declared_in_order():
    """五档的顺序是用户拍板的：独立 → 多参 → 首帧 → 尾帧 → 高级多参。"""

    assert st.CONTINUITY_MODES == (
        "独立分镜",
        "多参续镜",
        "首帧续镜",
        "尾帧续镜",
        "高级多参续镜",
    )


def test_default_global_continuity_mode_is_multi_ref():
    """菜单默认「多参续镜」。"""

    assert st.default_control_desk_state()["globals"]["continuity_mode"] == st.CONTINUITY_MULTI_REF_MODE


def test_mode_locks_match_the_specification():
    """每一档锁哪些镜头模式：只有「独立分镜」不锁。"""

    assert st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_INDEPENDENT_MODE] == (
        "T2VA",
        "I2VA",
        "FL2VA",
        "L2VA",
        "Ref2VA",
    )
    assert st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_MULTI_REF_MODE] == ("Ref2VA",)
    assert st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_FIRST_FRAME_MODE] == ("I2VA",)
    assert st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_LAST_FRAME_MODE] == ("L2VA",)
    # 高级多参续镜与多参续镜同规则：段间引导钉的是上一镜的多参结果，只锁多参模式。
    assert st.CONTINUITY_MODE_LOCKS[st.CONTINUITY_CONTEXT_MODE] == ("Ref2VA",)


def test_legacy_four_modes_map_to_the_new_ones():
    """旧四档按语义迁移，不静默改用户的行为。"""

    assert st.LEGACY_CONTINUITY_MODES["纯多参切帧"] == st.CONTINUITY_MULTI_REF_MODE
    assert st.LEGACY_CONTINUITY_MODES["尾帧续镜（关闭多参）"] == st.CONTINUITY_FIRST_FRAME_MODE
    assert st.LEGACY_CONTINUITY_MODES["手动首帧（关闭多参）"] == st.CONTINUITY_FIRST_FRAME_MODE
    assert st.LEGACY_CONTINUITY_MODES["段间引导（运动上下文）"] == st.CONTINUITY_CONTEXT_MODE


def test_legacy_state_is_migrated_on_parse():
    """旧状态里的「段间引导（运动上下文）」读进来就是「高级多参续镜」。"""

    state = _state(
        shots=[
            {
                "id": "shot-1",
                "mode": "T2VA",
                "prompt_text": "第一镜",
                "continuity": {"mode": "段间引导（运动上下文）"},
            }
        ]
    )
    assert state["shots"][0]["continuity"]["mode"] == st.CONTINUITY_CONTEXT_MODE


def test_legacy_global_mode_is_migrated_on_parse():
    state = _state(continuity_mode="纯多参切帧")
    assert state["globals"]["continuity_mode"] == st.CONTINUITY_MULTI_REF_MODE


# --------------------------------------------------------------------------- #
# 逐档口径
# --------------------------------------------------------------------------- #
def test_independent_mode_is_a_hard_cut():
    """独立分镜：完全不承接上一镜，镜头模式也不动。"""

    state = _two_shots(second_continuity=st.CONTINUITY_INDEPENDENT_MODE)
    assert state["shots"][1]["mode"] == "T2VA", "独立分镜不锁镜头模式"
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    second = plan["shots"][1]
    assert second["continuity_source"] == st.CONTINUITY_SOURCE_NONE
    assert second["previous_index"] is None


def test_multi_ref_mode_keeps_the_assets_of_a_ref2va_shot():
    """多参续镜 + 多参模式：参考素材保持开启，上一镜尾帧作为额外参考帧。"""

    state = _two_shots(
        second_continuity=st.CONTINUITY_MULTI_REF_MODE, second_mode="Ref2VA", reference=True
    )
    assert state["shots"][1]["mode"] == "Ref2VA"
    assert state["shots"][1]["assets"]["images"][0]["enabled"] is True
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    assert plan["shots"][1]["continuity_source"] == st.CONTINUITY_SOURCE_PREVIOUS


def test_multi_ref_mode_reports_a_conflict_instead_of_rewriting_the_mode():
    """模式优先：多参续镜与文生模式冲突时，模式不改写，只报冲突并拦下生成。"""

    state = _two_shots(second_continuity=st.CONTINUITY_MULTI_REF_MODE)
    assert state["shots"][1]["mode"] == "T2VA", "镜头模式不会被改写成多参"
    conflicts = st.continuity_conflicts(state)
    assert len(conflicts) == 1, f"只该报第 2 镜这一条：{conflicts}"
    conflict = conflicts[0]
    assert conflict["index"] == 2
    assert conflict["mode"] == "T2VA"
    assert conflict["continuity"] == st.CONTINUITY_MULTI_REF_MODE
    assert conflict["allowed"] == ["Ref2VA"]
    assert conflict["root"] == "shot", "本镜自己写死了档位"
    assert st.CONTINUITY_INDEPENDENT_MODE in conflict["candidates"]
    assert "冲突" in _plan_error(state), "生成前要报冲突"


def test_reference_slots_are_dropped_in_non_ref2va_modes():
    """不是多参模式就关掉参考位：素材还在，也不会被送进 H3。"""

    state = _two_shots(
        second_continuity=st.CONTINUITY_FIRST_FRAME_MODE, second_mode="I2VA", reference=True
    )
    assert state["shots"][1]["mode"] == "I2VA", "相容的模式不会被改写"
    assert state["shots"][1]["assets"]["images"][0]["enabled"] is False

    # 模式与档位不相容时同样关掉参考位：关素材不等于替用户改模式。
    state = _two_shots(second_continuity=st.CONTINUITY_MULTI_REF_MODE, reference=True)
    assert state["shots"][1]["mode"] == "T2VA"
    assert state["shots"][1]["assets"]["images"][0]["enabled"] is False


def test_reference_slots_come_back_after_switching_back_to_multi_ref():
    """切走再切回来，用户勾好的参考素材要自己回来。

    以前是直接置 False 且不记账：切一次模式，勾选就永久丢了，
    用户只能一个个重新勾，还不知道是系统干的。
    """

    state = _two_shots(
        second_continuity=st.CONTINUITY_FIRST_FRAME_MODE, second_mode="I2VA", reference=True
    )
    assert state["shots"][1]["assets"]["images"][0]["enabled"] is False
    assert state["shots"][1]["assets"]["auto_disabled"] == ["m1"]

    # 把这一镜切回多参：自动关掉的那一位要恢复。
    state["shots"][1]["mode"] = "Ref2VA"
    state["shots"][1]["continuity"]["mode"] = st.CONTINUITY_MULTI_REF_MODE
    restored = st.parse_control_desk_state(state)
    assert restored["shots"][1]["assets"]["images"][0]["enabled"] is True
    assert restored["shots"][1]["assets"]["auto_disabled"] == []


def test_first_frame_mode_runs_the_first_frame_shot_without_manual_binding():
    """首帧续镜 + 首帧模式：首帧由上一镜注入，不要求用户手动绑。"""

    state = _two_shots(second_continuity=st.CONTINUITY_FIRST_FRAME_MODE, second_mode="I2VA")
    assert state["shots"][1]["mode"] == "I2VA"
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    assert plan["shots"][1]["continuity_source"] == st.CONTINUITY_SOURCE_PREVIOUS


def test_last_frame_mode_runs_the_last_frame_shot_without_manual_binding():
    """尾帧续镜 + 尾帧模式：尾帧由上一镜注入，不要求用户手动绑。"""

    state = _two_shots(second_continuity=st.CONTINUITY_LAST_FRAME_MODE, second_mode="L2VA")
    assert state["shots"][1]["mode"] == "L2VA"
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    assert plan["shots"][1]["continuity_source"] == st.CONTINUITY_SOURCE_PREVIOUS_LAST


def test_context_mode_injects_the_motion_context():
    """高级多参续镜（段间引导）+ 多参模式：走上下文那一路。"""

    # 高级档只多参可用，而多参模式必须至少有一个已启用的参考素材 → 这里挂一张。
    state = _two_shots(
        second_continuity=st.CONTINUITY_CONTEXT_MODE, second_mode="Ref2VA", reference=True
    )
    assert st.continuity_conflicts(state) == []
    plan = st.resolve_control_desk_plan(state)
    assert plan["shots"][1]["continuity_source"] == st.CONTINUITY_SOURCE_CONTEXT


def test_context_mode_reports_a_conflict_with_the_fl2va_mode():
    """高级多参续镜不适用首尾帧模式：不再悄悄切走，而是报冲突并拦下生成。"""

    state = _two_shots(
        second_continuity=st.CONTINUITY_CONTEXT_MODE,
        second_mode="FL2VA",
        reference=True,
        frames=True,
    )
    assert state["shots"][1]["mode"] == "FL2VA", "首尾帧模式在高级多参续镜下不会被改写"
    conflicts = st.continuity_conflicts(state)
    assert len(conflicts) == 1, f"只该报第 2 镜这一条：{conflicts}"
    conflict = conflicts[0]
    assert conflict["index"] == 2
    assert conflict["mode"] == "FL2VA"
    assert conflict["continuity"] == st.CONTINUITY_CONTEXT_MODE
    assert conflict["root"] == "shot"
    assert st.CONTINUITY_INDEPENDENT_MODE in conflict["candidates"]
    assert "冲突" in _plan_error(state), "生成前要报冲突"


# --------------------------------------------------------------------------- #
# 首镜：没有上一镜可承接
# --------------------------------------------------------------------------- #
def test_first_shot_inherits_continuity_and_degrades_to_independent():
    """首镜继承全局的续镜档时静默失效：不承接，也不锁镜头模式。"""

    state = _state(
        continuity_mode=st.CONTINUITY_LAST_FRAME_MODE,
        shots=[
            {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
            {"id": "shot-2", "mode": "L2VA", "prompt_text": "第二镜"},
        ],
    )
    plan = st.resolve_control_desk_plan(state)
    first = plan["shots"][0]
    assert first["continuity_source"] == st.CONTINUITY_SOURCE_NONE
    assert first["previous_index"] is None
    assert first["mode"] == "T2VA", "首镜不被锁到尾帧模式"


def test_first_shot_explicit_continuity_with_an_incompatible_mode_is_a_conflict():
    """首镜写死的续镜档与自己的模式不相容时：先报冲突（不是「第一个镜头」）。"""

    state = _state(
        shots=[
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
    )
    conflicts = st.continuity_conflicts(state)
    assert [item["index"] for item in conflicts] == [1], f"只该报首镜这一条：{conflicts}"
    assert conflicts[0]["root"] == "shot"
    assert "冲突" in _plan_error(state), "不相容时先报冲突"


def test_first_shot_explicit_continuity_with_a_matching_mode_is_reported():
    """模式与档位相容时，才轮到「第一个镜头没有上一镜」那道错。"""

    state = _state(
        shots=[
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
    )
    assert st.continuity_conflicts(state) == []
    message = _plan_error(state)
    assert "第一个镜头" in message, f"报错要说清是首镜的问题：{message}"


# --------------------------------------------------------------------------- #
# 「引用上段」开关已经取消
# --------------------------------------------------------------------------- #
def test_reference_prev_is_always_true():
    """硬切改由「独立分镜」表达：这个字段恒为真。"""

    state = _state(continuity_mode=st.CONTINUITY_CONTEXT_MODE)
    config = st.resolve_shot_config(state, state["shots"][1])
    assert config["reference_prev"] is True


# --------------------------------------------------------------------------- #
# 建图层接线
# --------------------------------------------------------------------------- #
def test_graph_wires_previous_tail_into_the_last_frame_port():
    """尾帧续镜：上一镜的尾帧接到本镜的尾帧口（L2VA 唯一的帧口）。"""

    state = _two_shots(second_continuity=st.CONTINUITY_LAST_FRAME_MODE, second_mode="L2VA")
    prompt, _ = _build_graph(state)
    generator = _node_by_suffix(prompt, "shot2_generator")
    tail = _node_by_suffix(prompt, "shot2_prev_tail")
    assert generator["inputs"]["last_frame"][0].endswith("shot2_prev_tail")
    assert generator["class_type"].endswith("L2VABalancedGenerator")
    assert tail["class_type"] == "ImageFromBatch"


def test_graph_wires_previous_tail_into_the_first_frame_port():
    """首帧续镜：上一镜的尾帧接到本镜的首帧口。"""

    state = _two_shots(second_continuity=st.CONTINUITY_FIRST_FRAME_MODE, second_mode="I2VA")
    prompt, _ = _build_graph(state)
    generator = _node_by_suffix(prompt, "shot2_generator")
    assert generator["inputs"]["first_frame"][0].endswith("shot2_prev_tail")
    assert generator["class_type"].endswith("I2VABalancedGenerator")


def test_graph_keeps_the_user_frame_when_the_mode_is_independent():
    """独立分镜：不接上一镜的尾帧。"""

    state = _two_shots(second_continuity=st.CONTINUITY_INDEPENDENT_MODE)
    prompt, _ = _build_graph(state)
    generator = _node_by_suffix(prompt, "shot2_generator")
    assert "first_frame" not in generator["inputs"]
    assert "last_frame" not in generator["inputs"]
    assert "continuity_frame" not in generator["inputs"]
    assert "context_latent" not in generator["inputs"]
