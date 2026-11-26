"""旧状态 → 新 schema 的迁移行为。

覆盖本轮升级里「不能破坏旧项目」的几条硬约束：

* 旧 ``prompt_text`` 回填成一行 ``prompt_rows``；
* 旧 ``usage.ambient``（参考背景声）被清空，**不报错**；
* 新增字段全部取默认值；
* 声音三选项的优先级：逐镜覆盖 > 旧静音布尔 > 全局。
"""

from __future__ import annotations

from h3_shot_director import control_desk_state as st


LEGACY_STATE = {
    "schema": st.CONTROL_DESK_SCHEMA,
    "project": {"name": "旧项目"},
    "globals": {
        "duration_seconds": 6,
        "prompt_text": "全局设定",
        "mute": False,
    },
    "shots": [
        {
            "id": "shot-1",
            "title": "镜头1",
            "mode": "T2VA",
            "prompt_text": "旧提示词正文",
            "usage": {"character": ["a.png"], "ambient": ["b.mp3"]},
        }
    ],
    "materials": {"pool": []},
}


def _legacy() -> dict:
    return st.parse_control_desk_state(LEGACY_STATE)


def test_prompt_text_backfills_one_row():
    state = _legacy()
    shot = state["shots"][0]
    assert len(shot["prompt_rows"]) == 1
    assert shot["prompt_rows"][0]["text"] == "旧提示词正文"
    assert shot["prompt_rows"][0]["start"] == 0.0


def test_ambient_bucket_is_dropped_without_error():
    state = _legacy()
    usage = state["shots"][0]["usage"]
    assert "ambient" not in usage
    assert usage["character"] == ["a.png"]
    assert usage["background"] == []


def test_new_fields_take_defaults():
    state = _legacy()
    shot = state["shots"][0]
    assert shot["camera"]["movement_focus"] == ""
    assert shot["usage_tweaks"] == {}
    assert shot["production"]["audio_mode"] is None
    # 衔接方式与段间引导参数：逐镜默认**跟随全局**（None），
    # 具体默认值放在全局那一份上。
    assert shot["continuity"]["mode"] is None
    assert shot["continuity"]["context_frames"] is None
    assert shot["continuity"]["context_mode"] is None
    assert shot["continuity"]["context_redraw"] is None
    assert shot["continuity"]["keep_tail"] is None
    # 「引用上段」开关已取消：这个字段恒为真（硬切改由「独立分镜」表达）。
    assert shot["continuity"]["reference_prev"] is True
    # 全局那一份才有具体值。
    # 全局生成模式默认多参（Ref2VA）：与逐镜默认模式一致。
    assert state["globals"]["mode"] == "Ref2VA"
    assert state["globals"]["continuity_mode"] == st.CONTINUITY_MULTI_REF_MODE
    assert state["globals"]["context_frames"] == st.DEFAULT_CONTEXT_FRAMES
    assert state["globals"]["context_mode"] == st.DEFAULT_CONTEXT_MODE
    assert state["globals"]["context_redraw"] == st.DEFAULT_CONTEXT_REDRAW
    # 「保完整」默认关闭：上一镜尾帧不再默认整段保留。
    assert state["globals"]["keep_tail"] is False
    assert state["globals"]["reference_prev"] is True
    # 解析出来的逐镜配置用的是全局的值。
    config = st.resolve_shot_config(state, shot)
    # 首镜没有上一镜可承接：继承自全局的续镜档在这里退回「独立分镜」。
    assert config["continuity_mode"] == st.CONTINUITY_INDEPENDENT_MODE
    assert config["context_frames"] == st.DEFAULT_CONTEXT_FRAMES
    assert config["context_mode"] == st.DEFAULT_CONTEXT_MODE


def test_product_version_bumped():
    assert st.PRODUCT_VERSION == "5.0"


def test_audio_mode_falls_back_to_global():
    state = _legacy()
    state["globals"]["audio_mode"] = st.AUDIO_MODE_SOURCE
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_SOURCE
    assert config["mute"] is False


def test_audio_mode_shot_override_wins():
    state = _legacy()
    state["globals"]["audio_mode"] = st.AUDIO_MODE_GENERATE
    state["shots"][0]["production"]["audio_mode"] = st.AUDIO_MODE_MUTE
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_MUTE
    assert config["mute"] is True


def test_legacy_mute_boolean_still_works():
    state = _legacy()
    state["globals"]["mute"] = True
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_MUTE
    assert config["mute"] is True


def test_legacy_mute_false_unmutes_a_muted_shot():
    """旧状态里「这一镜单独有声」＝``production.mute = False``。

    全局是静音时，这一镜回到生成声音，而不是继续静音。
    """

    state = _legacy()
    state["globals"]["mute"] = True
    state["shots"][0]["production"]["mute"] = False
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_GENERATE
    assert config["mute"] is False


def test_shot_audio_override_beats_legacy_mute_boolean():
    state = _legacy()
    state["shots"][0]["production"]["mute"] = True
    state["shots"][0]["production"]["audio_mode"] = st.AUDIO_MODE_SOURCE
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["audio_mode"] == st.AUDIO_MODE_SOURCE
    assert config["mute"] is False


def test_usage_tweaks_are_kept_per_pool_id():
    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "T2VA",
                    "usage_tweaks": {"a.png": "戴墨镜", "": "空的丢掉"},
                }
            ],
        }
    )
    assert state["shots"][0]["usage_tweaks"] == {"a.png": "戴墨镜"}


def test_default_state_has_no_ambient_bucket():
    state = st.default_control_desk_state()
    assert set(state["shots"][0]["usage"]) == {"character", "background"}
