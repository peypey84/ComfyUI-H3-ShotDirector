"""声音三选项：状态解析、逐镜覆盖、提示词里的 N/A。"""

from __future__ import annotations

from h3_shot_director import control_desk_prompt as prompt
from h3_shot_director import control_desk_state as st


def _state(**globals_extra) -> dict:
    return st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "globals": globals_extra,
            "shots": [{"id": "shot-1", "mode": "T2VA", "prompt_text": "开场"}],
        }
    )


def test_default_is_generate():
    state = _state()
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_GENERATE
    assert config["mute"] is False


def test_global_source():
    state = _state(audio_mode=st.AUDIO_MODE_SOURCE)
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_SOURCE


def test_global_mute():
    state = _state(audio_mode=st.AUDIO_MODE_MUTE)
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_MUTE
    assert config["mute"] is True


def test_shot_override_wins_over_global():
    state = _state(audio_mode=st.AUDIO_MODE_GENERATE)
    state["shots"][0]["production"]["audio_mode"] = st.AUDIO_MODE_SOURCE
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_SOURCE


def test_shot_following_global_is_none():
    state = _state(audio_mode=st.AUDIO_MODE_MUTE)
    state["shots"][0]["production"]["audio_mode"] = None
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_MUTE


def test_mute_writes_na_for_soundscape_and_music():
    state = _state(audio_mode=st.AUDIO_MODE_MUTE)
    state["shots"][0]["sound"] = {"environment": "雨声", "music": "鼓点"}
    config = st.resolve_shot_config(state, state["shots"][0])
    entry = {"index": 1, "input_style": "natural"}
    inputs = prompt.build_director_inputs(entry, config)
    assert inputs["overall_soundscape"] == "N/A"
    assert inputs["non_diegetic_music"] == "N/A"


def test_source_does_not_read_the_hidden_sound_fields():
    """``source`` 下不读用户填的声景/配乐。

    成片音轨被整条替换，这两个框在界面上也不显示；提示词的两段改由系统按
    ``<Audio N>`` 写复制关系句（见 test_sound_modes）。这里只钉住「不读旧输入」。
    """

    state = _state(audio_mode=st.AUDIO_MODE_SOURCE)
    state["shots"][0]["sound"] = {"environment": "雨声", "music": "鼓点"}
    config = st.resolve_shot_config(state, state["shots"][0])
    inputs = prompt.build_director_inputs({"index": 1, "input_style": "natural"}, config)
    assert inputs["overall_soundscape"] == ""
    assert inputs["non_diegetic_music"] == ""


def test_audio_mode_labels_cover_every_state():
    assert set(st.AUDIO_MODE_LABELS) == set(st.AUDIO_MODES)
    assert len(st.AUDIO_MODES) == 4


def test_lipsync_is_a_source_like_mode():
    """「对口型」与「使用原声」共用取轨规则，但不是同一档。"""

    assert st.AUDIO_MODE_LIPSYNC in st.AUDIO_SOURCE_MODES
    assert st.AUDIO_MODE_SOURCE in st.AUDIO_SOURCE_MODES
    assert st.AUDIO_MODE_GENERATE not in st.AUDIO_SOURCE_MODES
    assert st.AUDIO_MODE_MUTE not in st.AUDIO_SOURCE_MODES
    state = _state(audio_mode=st.AUDIO_MODE_LIPSYNC)
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_LIPSYNC
    assert config["mute"] is False


def test_lipsync_does_not_read_the_hidden_sound_fields():
    state = _state(audio_mode=st.AUDIO_MODE_LIPSYNC)
    state["shots"][0]["sound"] = {"environment": "雨声", "music": "鼓点"}
    config = st.resolve_shot_config(state, state["shots"][0])
    inputs = prompt.build_director_inputs({"index": 1, "input_style": "natural"}, config)
    assert inputs["overall_soundscape"] == ""
    assert inputs["non_diegetic_music"] == ""


def test_lipsync_without_source_audio_is_flagged_missing():
    state = _state(audio_mode=st.AUDIO_MODE_LIPSYNC)
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["source_audio_missing"] is True


# --------------------------------------------------------------------------- #
# 建图层接线
# --------------------------------------------------------------------------- #
def _build_graph(state):
    """建图（跳过「模型文件在不在磁盘上」这道真实环境检查）。"""

    from h3_shot_director import control_desk_graph as graph
    from h3_shot_director import control_desk_models as models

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


def _ref2va_state(**globals_extra) -> dict:
    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": "原声测试"},
            "globals": {
                "duration_seconds": 5,
                "aspect_ratio": "16:9 横屏",
                "resolution": "480p",
                **globals_extra,
            },
            "materials": {
                "pool": [
                    {"id": "m1", "kind": "video", "filename": "参考视频.mp4", "alias": "参考视频"},
                    {"id": "m2", "kind": "audio", "filename": "环境音.wav", "alias": "环境音"},
                ]
            },
            "shots": [{"id": "shot-1", "mode": "Ref2VA", "prompt_text": "开场"}],
        }
    )
    shot = state["shots"][0]
    shot["assets"]["videos"][0] = {
        "pool_id": "m1",
        "enabled": True,
        "include_audio": True,
    }
    return state


def test_runtime_core_receives_the_audio_mode():
    state = _state(audio_mode=st.AUDIO_MODE_SOURCE)
    state["project"] = {"name": "原声测试"}
    state["globals"]["aspect_ratio"] = "16:9 横屏"
    state["globals"]["resolution"] = "480p"
    state["globals"]["duration_seconds"] = 5
    prompt, _ = _build_graph(state)
    runtime = _node_by_suffix(prompt, "shot1_runtime")
    assert runtime["inputs"]["audio_mode"] == st.AUDIO_MODE_SOURCE


def test_runtime_core_gets_the_reference_pack_for_source_audio():
    """原声要从参考素材包里挑（参考视频原声 → 独立参考音频），所以内核必须拿到这个包。"""

    state = _ref2va_state(audio_mode=st.AUDIO_MODE_SOURCE)
    prompt, _ = _build_graph(state)
    runtime = _node_by_suffix(prompt, "shot1_runtime")
    manager = _node_by_suffix(prompt, "shot1_full_reference_manager")
    assert runtime["inputs"]["reference_pack"][0].endswith("shot1_full_reference_manager")
    assert runtime["inputs"]["reference_pack"][1] == 0
    assert manager["class_type"] == "H3SD_H3FullReferenceManager"
