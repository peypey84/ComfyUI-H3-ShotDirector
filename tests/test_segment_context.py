"""高级多参续镜（段间引导）的计划口径与建图接线。

段间引导是**镜间**衔接：上一镜的音画潜空间钉进下一镜的头部。
这块最容易出错的是三个口径，都在这里钉死：

1. **帧数不是一回事**：采样帧数（对齐网格后的总数）、可见帧数
   （成片该有的时长）、裁切帧数（落盘前要掉的尾帧）三者不同，
   混用就会出现「画面只有136帧，无法裁切到目标137帧」这种报错；
2. **「保完整」**决定成片比时间轴长多少（开＝留 12 帧余量，
   关＝裁齐时间轴）；
3. **画布不一致**必须自动降级成「不注入引导」，而不是硬跑出花屏。

这一档是「模式优先」语义下的相容组合：**高级多参续镜只多参可用**，
所以下面用段间引导的夹具里第二镜都是多参模式；模式不被后端改写。
"""

from __future__ import annotations

import math

from h3_shot_director import control_desk_state as st
from h3_shot_director.vendor.minimax_motion_context import (
    segment_continuity_bridge as bridge,
)


def _plan(**overrides):
    defaults = {
        "context_frames": 22,
        "context_mode": "guide",
        "context_redraw": 0.10,
        "keep_tail": True,
        "reference_prev": True,
        "duration_seconds": 5.0,
        "prev_canvas": (1280, 720),
        "canvas": (1280, 720),
    }
    defaults.update(overrides)
    return bridge.plan_segment_context(**defaults)


def _export_frames(plan) -> int:
    """按官方 ``continuity_export_len`` 的口径算出成片帧数。"""

    sample = int(plan["sample_frames"])
    context = int(plan["context_frames"])
    if not plan.get("enabled"):
        return int(plan["visible_frames"])
    if plan.get("keep_tail"):
        return sample - context
    return int(plan["visible_frames"])


# --------------------------------------------------------------------------- #
# 帧数口径
# --------------------------------------------------------------------------- #
def test_context_frames_snap_to_official_choices():
    """官方只有 5 / 22 / 39 / 56 四档，别的值吸到最近一档。"""

    assert bridge.snap_context_frames(5) == 5
    assert bridge.snap_context_frames(22) == 22
    assert bridge.snap_context_frames(39) == 39
    assert bridge.snap_context_frames(56) == 56
    assert bridge.snap_context_frames(30) == 22
    assert bridge.snap_context_frames(100) == 56


def test_five_second_shot_frame_budget():
    """5 秒 + 22 帧上下文：采样 158，可见 124，多出 12 帧余量。"""

    plan = _plan()
    assert plan["visible_frames"] == 124
    assert plan["requested_sample_frames"] == 146
    assert plan["sample_frames"] == 158
    assert plan["overshoot_frames"] == 12
    assert plan["context_frames"] == 22


def test_keep_tail_on_keeps_the_grid_remainder():
    """「保完整」开着：成片比时间轴长出那 12 帧余量。"""

    plan = _plan(keep_tail=True)
    assert plan["trim_frames"] == 0
    assert _export_frames(plan) == 136


def test_keep_tail_off_crops_to_the_timeline():
    """「保完整」关掉：裁齐到网格对齐后的可见帧数。"""

    plan = _plan(keep_tail=False)
    assert plan["trim_frames"] == 12
    assert _export_frames(plan) == 124


def test_context_mode_accepts_both_words():
    assert bridge.normalize_context_mode("引导") == "guide"
    assert bridge.normalize_context_mode("guide") == "guide"
    assert bridge.normalize_context_mode("引导+重绘") == "continue"
    assert bridge.normalize_context_mode("continue") == "continue"


def test_redraw_is_clamped_into_range():
    assert bridge.clamp_context_redraw(-1) == 0.0
    assert bridge.clamp_context_redraw(0.5) == 0.5
    assert bridge.clamp_context_redraw(9) == 0.95


# --------------------------------------------------------------------------- #
# 降级
# --------------------------------------------------------------------------- #
def test_canvas_mismatch_degrades_to_no_guide():
    plan = _plan(prev_canvas=(1280, 720), canvas=(720, 1280))
    assert plan["enabled"] is False
    assert plan["degraded"] is True
    assert "画布不一致" in plan["reason"]


def test_first_shot_has_no_context():
    plan = _plan(prev_canvas=None)
    assert plan["enabled"] is False
    assert plan["degraded"] is False
    assert "首镜" in plan["reason"]


def test_hard_cut_skips_context():
    plan = _plan(reference_prev=False)
    assert plan["enabled"] is False
    assert "硬切" in plan["reason"]


def test_degraded_keeps_the_context_frame_budget():
    """画布不一致时仍保留上下文帧数（只是不注入引导）。"""

    plan = _plan(prev_canvas=(1280, 720), canvas=(720, 1280))
    assert plan["sample_frames"] == 158


# --------------------------------------------------------------------------- #
# 建图层接线
# --------------------------------------------------------------------------- #
def _state(*, continuity_mode=None, keep_tail=True, aspect_ratio=None, second_mode="T2VA"):
    shots = [
        {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
        {"id": "shot-2", "mode": second_mode, "prompt_text": "第二镜"},
    ]
    if continuity_mode:
        shots[1]["continuity"] = {
            "mode": continuity_mode,
            "context_frames": 22,
            "context_mode": "guide",
            "context_redraw": 0.10,
            "keep_tail": keep_tail,
            "reference_prev": True,
        }
        shots[1]["assets"] = {"images": [{"pool_id": "m1", "enabled": True}]}
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "段间引导测试"},
        "globals": {
            "duration_seconds": 5,
            "aspect_ratio": aspect_ratio or "16:9 横屏",
            "resolution": "480p",
            # 默认「独立分镜」：不锁镜头模式，这一组用例只测段间引导自己的接线。
            "continuity_mode": st.CONTINUITY_INDEPENDENT_MODE,
        },
        # 高级档锁多参模式，而多参模式必须至少有一个已启用的参考素材。
        "materials": {
            "pool": [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
        },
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


def test_graph_without_context_keeps_existing_behavior():
    """没开段间引导时，生成器不接上下文、采样帧数与裁切目标都不变。"""

    state = _state()
    prompt, _ = _build_graph(state)
    generator = _node_by_suffix(prompt, "shot2_generator")
    assert "context_latent" not in generator["inputs"]
    # 5 秒的网格合法帧数是 124。
    assert generator["inputs"]["length"] == 124
    trim = _node_by_suffix(prompt, "shot2_duration_trim")
    assert trim["inputs"]["target_seconds"] == 5.0


def test_graph_wires_previous_av_latent_into_next_generator():
    """上一镜的音画潜空间（生成器第 5 个输出）接到下一镜的上下文入参。"""

    # 高级多参续镜只多参可用：第二镜必须是多参模式，否则会被判为冲突。
    state = _state(continuity_mode="高级多参续镜", second_mode="Ref2VA")
    assert st.continuity_conflicts(state) == []
    prompt, _ = _build_graph(state)
    generator = _node_by_suffix(prompt, "shot2_generator")
    previous = _node_by_suffix(prompt, "shot1_generator")
    context = generator["inputs"]["context_latent"]
    assert context[0].endswith("shot1_generator")
    assert context[1] == 4  # 生成器的第 5 个输出＝音画潜空间
    assert previous["class_type"].endswith("BalancedGenerator")
    assert generator["inputs"]["length"] == 158
    assert generator["inputs"]["context_frames"] == 22
    assert generator["inputs"]["context_mode"] == "guide"


def test_graph_trim_target_follows_keep_tail():
    """裁切目标秒数要精确落在想要的帧数上，不能因为浮点误差多要一帧。"""

    state = _state(continuity_mode="高级多参续镜", keep_tail=True, second_mode="Ref2VA")
    prompt, _ = _build_graph(state)
    trim = _node_by_suffix(prompt, "shot2_duration_trim")
    target = float(trim["inputs"]["target_seconds"])
    assert math.ceil(target * 24) == 136

    state = _state(continuity_mode="高级多参续镜", keep_tail=False, second_mode="Ref2VA")
    prompt, _ = _build_graph(state)
    trim = _node_by_suffix(prompt, "shot2_duration_trim")
    target = float(trim["inputs"]["target_seconds"])
    assert math.ceil(target * 24) == 124


def test_graph_does_not_inject_context_when_canvas_differs():
    """画布不一致时：保留采样帧数，但不接上下文（自动降级）。"""

    state = _state(continuity_mode="高级多参续镜", second_mode="Ref2VA")
    state["shots"][0]["production"] = {
        **state["shots"][0].get("production", {}),
        "aspect_ratio": "9:16 竖屏",
    }
    prompt, _ = _build_graph(state)
    generator = _node_by_suffix(prompt, "shot2_generator")
    assert "context_latent" not in generator["inputs"]
    assert generator["inputs"]["length"] == 158
