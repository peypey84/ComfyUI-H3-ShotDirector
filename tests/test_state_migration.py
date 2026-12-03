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
    "materials": {
        "pool": [
            {"id": "a.png", "kind": "image", "filename": "a.png", "alias": "主角"},
        ]
    },
}


def _legacy() -> dict:
    return st.parse_control_desk_state(LEGACY_STATE)


def test_prompt_text_backfills_one_row():
    state = _legacy()
    shot = state["shots"][0]
    assert len(shot["prompt_rows"]) == 1
    assert shot["prompt_rows"][0]["text"] == "旧提示词正文"
    assert shot["prompt_rows"][0]["start"] == 0.0


def test_legacy_usage_becomes_subjects():
    """旧用途桶迁移成主体条目：character → 人/动物/物，名称＝素材别名。"""

    state = _legacy()
    shot = state["shots"][0]
    assert "usage" not in shot
    assert "usage_tweaks" not in shot
    subjects = shot["subjects"]
    assert len(subjects) == 1
    assert subjects[0]["name"] == "主角"
    assert subjects[0]["category"] == "people_animals_objects"
    assert subjects[0]["pool_ids"] == ["a.png"]


def test_ambient_bucket_is_dropped_without_error():
    """旧 ambient 桶（参考背景声）直接丢掉，不报错、不迁移成主体。"""

    state = _legacy()
    subjects = state["shots"][0]["subjects"]
    assert [item["pool_ids"] for item in subjects] == [["a.png"]]


def test_new_fields_take_defaults():
    state = _legacy()
    shot = state["shots"][0]
    assert shot["camera"]["movement_focus"] == ""
    assert isinstance(shot["subjects"], list)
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


def test_legacy_tweaks_become_the_subject_description():
    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "T2VA",
                    "usage_tweaks": {"a.png": "戴墨镜", "": "空的丢掉"},
                    "usage": {"character": ["a.png"]},
                }
            ],
            "materials": {
                "pool": [
                    {"id": "a.png", "kind": "image", "filename": "a.png", "alias": "主角"},
                ]
            },
        }
    )
    subjects = state["shots"][0]["subjects"]
    assert len(subjects) == 1
    assert subjects[0]["description"] == "戴墨镜"


def test_default_state_has_no_legacy_usage_fields():
    state = st.default_control_desk_state()
    shot = state["shots"][0]
    assert "usage" not in shot
    assert "usage_tweaks" not in shot
    assert shot["subjects"] == []


def test_legacy_auto_unload_policy_becomes_unload_every_shot():
    """「自动（模式家族变化时）」已取消：老项目读进来要归到「每镜都卸载」。

    这一档只在下一镜要换权重家族时才卸载，跨镜照样顶显存；
    但老项目不能因为一个档位被删就打不开，所以迁移而不是报错。
    """

    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "globals": {"unload_between_shots": "自动（模式家族变化时）"},
            "shots": [{"id": "shot-1", "title": "镜头1", "mode": "T2VA"}],
        }
    )
    assert state["globals"]["unload_between_shots"] == "每镜都卸载"
    assert "自动（模式家族变化时）" not in st.UNLOAD_BETWEEN_SHOTS
    assert st.UNLOAD_BETWEEN_SHOTS[0] == "每镜都卸载", "默认也必须是每镜卸载"


def test_continuity_prev_output_survives_normalisation():
    """续镜基准要能存住：文件名 + Take 号，路径可空（导演包跨机器只带文件名）。"""

    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "shots": [
                {
                    "id": "shot-1",
                    "title": "镜头1",
                    "mode": "T2VA",
                    "continuity": {
                        "mode": "独立分镜",
                        "prev_output": {
                            "filename": "SH0001_Take2_8.0s_20step_00001_.mp4",
                            "path": "H3ShotDirector/机甲/SH0001_Take2_8.0s_20step_00001_.mp4",
                            "take": 2,
                        },
                    },
                },
                {
                    "id": "shot-2",
                    "title": "镜头2",
                    "mode": "Ref2VA",
                    "continuity": {
                        "mode": "高级多参续镜",
                        # 只有文件名，没有路径：导演包导进来的典型形态。
                        "prev_output": {"filename": "SH0001_Take1_8.0s_4step_00001_.mp4"},
                    },
                },
            ],
        }
    )
    first = state["shots"][0]["continuity"]["prev_output"]
    assert first["take"] == 2
    assert first["path"].endswith("SH0001_Take2_8.0s_20step_00001_.mp4")
    second = state["shots"][1]["continuity"]["prev_output"]
    assert second["filename"] == "SH0001_Take1_8.0s_4step_00001_.mp4"
    assert second["path"] == ""
    assert second["take"] == 0


def test_continuity_prev_output_defaults_to_none():
    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "shots": [{"id": "shot-1", "title": "镜头1", "mode": "T2VA"}],
        }
    )
    assert state["shots"][0]["continuity"]["prev_output"] is None
