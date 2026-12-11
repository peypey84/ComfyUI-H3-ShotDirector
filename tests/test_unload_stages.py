"""镜与镜之间的顺序屏障：卸不卸载都要有节点，且按策略传 unload。"""

from __future__ import annotations

from h3_shot_director import control_desk_state as st


def _state(unload_policy: str) -> dict:
    return st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": "顺序屏障测试"},
            "globals": {
                "duration_seconds": 5,
                "aspect_ratio": "16:9 横屏",
                "resolution": "480p",
                "continuity_mode": st.CONTINUITY_INDEPENDENT_MODE,
                "unload_between_shots": unload_policy,
            },
            "shots": [
                {"id": "shot-1", "mode": "T2VA", "prompt_text": "第一镜"},
                {"id": "shot-2", "mode": "T2VA", "prompt_text": "第二镜"},
            ],
        }
    )


def _build(state):
    from h3_shot_director import control_desk_graph as graph
    from h3_shot_director import control_desk_models as models

    original = models.missing_required_components
    models.missing_required_components = lambda selection, mode: []
    try:
        return graph.build_control_desk_graph(state)
    finally:
        models.missing_required_components = original


def _unload_nodes(prompt):
    return {
        node_id: node
        for node_id, node in prompt.items()
        if str(node.get("class_type") or "") == "H3SD_UnloadModels"
    }


def test_every_gap_has_a_barrier_even_when_unload_is_off():
    prompt, _outputs = _build(_state("不卸载"))
    nodes = _unload_nodes(prompt)
    assert "shot1_unload" in nodes, "不卸载也要留下镜间节点，否则两镜会并发抢显存"
    assert nodes["shot1_unload"]["inputs"]["unload"] is False


def test_unload_policy_turns_the_barrier_into_a_real_unload():
    prompt, _outputs = _build(_state("每镜都卸载"))
    nodes = _unload_nodes(prompt)
    assert "shot1_unload" in nodes
    assert nodes["shot1_unload"]["inputs"]["unload"] is True


def test_last_shot_has_no_barrier():
    prompt, _outputs = _build(_state("每镜都卸载"))
    nodes = _unload_nodes(prompt)
    assert "shot2_unload" not in nodes
