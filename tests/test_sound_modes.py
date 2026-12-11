"""声音三模式（生成声音 / 使用原声 / 静音）在状态层、提示词层、建图层的对齐。

这一组守四件事：

1. ``sound.source_audio`` 的值域（``""`` / ``video:N`` / ``audio:N``）与老值迁移；
2. 「使用原声」选中的那一路**必须**是唯一的 ``fully_copy``，且预览与运行期拿到同一份；
3. 静音镜头把参考声音从 ``references`` 里彻底摘掉 —— 提示词与建图都不再出现音频；
4. 界面上被隐藏的字段（声景 / 配乐）在 ``source`` 模式下不再进入提示词。
"""

from __future__ import annotations

import os
from pathlib import Path

from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_prompt as prompt
from h3_shot_director import control_desk_state as st
from h3_shot_director import h3_five_mode_core as kernel
from h3_shot_director.h3_reference_pack import (
    build_reference_pack,
    normalise_source_audio,
    select_source_audio,
)

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")


def _write_input(name: str) -> str:
    relative = f"H3ShotDirector/声音模式测试/{name}"
    target = os.path.join(materials.input_root(), *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"\x00\x01")
    return relative


def _state(
    *,
    audio_mode: str = "generate",
    source_audio: str = "",
    sound: dict | None = None,
    videos: int = 0,
    video_audio: tuple[bool, ...] = (),
    audios: int = 0,
    mode: str = "Ref2VA",
) -> dict:
    """造一个分镜：1 张图 + 任意数量的参考视频/参考声音。"""

    image = _write_input("主角.png")
    pool = [{"id": "i1", "kind": "image", "filename": image, "alias": "@主角"}]
    assets: dict = {"images": [{"pool_id": "i1", "enabled": True}]}
    for index in range(videos):
        filename = _write_input(f"参考{index + 1}.mp4")
        pool.append({"id": f"v{index + 1}", "kind": "video", "filename": filename, "alias": f"@参考视频{index + 1}"})
        assets.setdefault("videos", []).append(
            {
                "pool_id": f"v{index + 1}",
                "enabled": True,
                "include_audio": bool(video_audio[index]) if index < len(video_audio) else False,
            }
        )
    for index in range(audios):
        filename = _write_input(f"声音{index + 1}.wav")
        pool.append({"id": f"a{index + 1}", "kind": "audio", "filename": filename, "alias": f"@声线{index + 1}"})
        assets.setdefault("audios", []).append({"pool_id": f"a{index + 1}", "enabled": True})
    return st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": "声音模式测试"},
            "materials": {"pool": pool},
            "shots": [
                {
                    "id": "shot-1",
                    "mode": mode,
                    "prompt_text": "a person pushes the door open",
                    "production": {"audio_mode": audio_mode},
                    "sound": {"source_audio": source_audio, **(sound or {})},
                    "assets": assets,
                }
            ],
        }
    )


def _config(state: dict) -> dict:
    return st.resolve_control_desk_plan(state)["shots"][0]["config"]


def _build_graph(state: dict):
    from h3_shot_director import control_desk_graph as graph
    from h3_shot_director import control_desk_models as models

    original = models.missing_required_components
    models.missing_required_components = lambda selection, mode: []
    try:
        return graph.build_control_desk_graph(state)
    finally:
        models.missing_required_components = original


def _node_by_suffix(graph: dict, suffix: str) -> dict:
    for node_id, node in graph.items():
        if node_id.endswith(suffix):
            return node
    raise AssertionError(f"展开图里没有 {suffix} 节点")


# --------------------------------------------------------------------------- #
# 1. 值域与选择规则（预览 / 运行期共用的唯一实现）
# --------------------------------------------------------------------------- #
def test_source_audio_value_domain():
    assert normalise_source_audio("") == ""
    assert normalise_source_audio("1") == "audio:1"
    assert normalise_source_audio("video:2") == "video:2"
    assert normalise_source_audio("audio:3") == "audio:3"
    assert normalise_source_audio("audio:9") == ""
    assert normalise_source_audio("bogus") == ""


def test_shared_selection_rule():
    """显式命中用它；不存在则回退第一个视频原声 → 第一路声音。"""

    videos = [2, 3]          # 带原声的视频序号（1 号视频没勾原声）
    audios = [1, 2]
    assert select_source_audio("video:2", videos, audios)["token_index"] == 1
    assert select_source_audio("video:3", videos, audios)["token_index"] == 2
    assert select_source_audio("audio:1", videos, audios)["token_index"] == 3
    assert select_source_audio("audio:2", videos, audios)["token_index"] == 4
    missing = select_source_audio("audio:3", videos, audios)
    assert missing["fallback"] is True and missing["problem"] == "selected_missing"
    assert missing["kind"] == "video" and missing["token_index"] == 1
    empty = select_source_audio("", [], [])
    assert empty["token_index"] == 0 and empty["problem"] == "none"


def test_token_numbering_matches_the_prompt():
    """``video:N`` → 第几个视频原声；``audio:N`` 接在视频原声后面。"""

    state = _state(audio_mode="source", source_audio="video:2", videos=2, video_audio=(False, True), audios=2)
    config = _config(state)
    assert config["source_audio_kind"] == "video"
    assert config["source_audio_token"] == "<Audio 1>"

    state = _state(audio_mode="source", source_audio="audio:2", videos=2, video_audio=(False, True), audios=2)
    config = _config(state)
    assert config["source_audio_kind"] == "audio"
    # 只有 1 个视频原声，所以第一路声音是 <Audio 2>、第二路是 <Audio 3>。
    assert config["source_audio_token"] == "<Audio 3>"


def test_empty_selection_forces_the_first_audio_to_fully_copy():
    """B2：没显式指定时，运行期会回退第一路声音 —— 提示词也要按整轨复用写。"""

    state = _state(audio_mode="source", source_audio="", audios=1)
    shot = st.resolve_control_desk_plan(state)["shots"][0]
    assert shot["config"]["source_audio_kind"] == "audio"
    assert shot["references"]["audios"][0]["retention"] == "fully_copy"
    pack = build_reference_pack(audios=shot["references"]["audios"])
    assert pack["audio_retentions"]["<Audio 1>"] == "fully_copy"


def test_selected_track_missing_falls_back_with_warning():
    state = _state(audio_mode="source", source_audio="audio:3", audios=1)
    config = _config(state)
    assert config["source_audio_problem"] == "selected_missing"
    assert config["source_audio_fallback"] is True
    assert config["source_audio_token"] == "<Audio 1>"
    preview = prompt.preview_shot_prompt(state, 1)
    text = " ".join(preview["warnings"])
    assert "audio:3" in text and "<Audio 1>" in text


# --------------------------------------------------------------------------- #
# 2. 静音：提示词与建图都不再出现音频
# --------------------------------------------------------------------------- #
def test_mute_drops_audio_from_the_prompt():
    state = _state(
        audio_mode="mute",
        sound={"environment": "Rain", "music": "Drums", "audio_markers": ["reference"]},
        videos=1,
        video_audio=(True,),
        audios=1,
    )
    text = prompt.preview_shot_prompt(state, 1)["prompt"]
    for needle in ("<Audio", "audio reuse", "audio reference", "fully_copy", "Rain", "Drums"):
        assert needle not in text, f"静音镜头不该出现 {needle}"


def test_mute_drops_audio_from_the_graph():
    state = _state(audio_mode="mute", videos=1, video_audio=(True,), audios=1)
    graph, _ = _build_graph(state)
    assert all("ReferenceAudioUpload" not in node["class_type"] for node in graph.values())
    video = _node_by_suffix(graph, "shot1_video_1")
    assert video["inputs"]["include_audio"] is False
    assert _node_by_suffix(graph, "shot1_audio_manager")["inputs"]["enabled"] == "禁止"


def test_mute_with_only_audio_raises_a_clear_error():
    state = _state(audio_mode="mute", audios=1)
    # 只有参考声音的 Ref2VA：静音把它摘掉后就没有任何参考素材了。
    state["shots"][0]["assets"]["images"] = []
    try:
        st.resolve_control_desk_plan(state)
    except ValueError as error:
        message = str(error)
        assert "静音镜头" in message and "参考声音不参与生成" in message
    else:
        raise AssertionError("静音 + 只有参考声音的 Ref2VA 应该明确报错")


# --------------------------------------------------------------------------- #
# 3. 使用原声：两段由系统写复制关系句
# --------------------------------------------------------------------------- #
def test_source_writes_copy_relationship_with_the_real_token():
    state = _state(
        audio_mode="source",
        source_audio="video:1",
        sound={"environment": "Rain", "music": "Drums"},
        videos=1,
        video_audio=(True,),
    )
    text = prompt.preview_shot_prompt(state, 1)["prompt"]
    assert "The complete soundtrack of <Audio 1> is reused as the final audio track" in text
    assert "No separate audience-only score is added" in text
    # 被隐藏的两个输入框不能出现在提示词里。
    assert "Rain" not in text and "Drums" not in text


def test_source_keeps_only_one_fully_copy():
    """选了独立声音当音轨时，视频原声降为 reference，不能两路都声明整轨复用。"""

    state = _state(audio_mode="source", source_audio="audio:1", videos=1, video_audio=(True,), audios=1)
    shot = st.resolve_control_desk_plan(state)["shots"][0]
    videos = shot["references"]["videos"]
    audios = shot["references"]["audios"]
    assert videos[0]["audio_retention"] == "reference"
    assert audios[0]["retention"] == "fully_copy"
    pack = build_reference_pack(videos=videos, audios=audios)
    assert pack["audio_retentions"]["<Audio 1>"] == "reference"
    assert pack["audio_retentions"]["<Audio 2>"] == "fully_copy"


def test_base_mode_source_degrades_to_defaults():
    state = _state(audio_mode="source", sound={"environment": "Rain", "music": "Drums"}, mode="T2VA")
    config = _config(state)
    assert config["source_audio_problem"] == "base_mode"
    inputs = prompt.build_director_inputs({"index": 1, "mode": "T2VA", "input_style": "natural"}, config)
    assert inputs["overall_soundscape"] == ""
    assert inputs["non_diegetic_music"] == ""
    warnings = " ".join(prompt.preview_shot_prompt(state, 1)["warnings"])
    assert "基础模式" in warnings


# --------------------------------------------------------------------------- #
# 4. 运行期接线
# --------------------------------------------------------------------------- #
def test_runtime_gets_the_selection_and_the_retention():
    state = _state(audio_mode="source", source_audio="audio:1", videos=1, video_audio=(True,), audios=1)
    graph, _ = _build_graph(state)
    runtime = _node_by_suffix(graph, "shot1_runtime")
    assert runtime["inputs"]["source_audio_select"] == "audio:1"
    upload = _node_by_suffix(graph, "shot1_audio_1")
    assert upload["class_type"].endswith("ReferenceAudioUpload")
    assert upload["inputs"]["retention"] == "fully_copy"


def test_lipsync_wires_through_the_same_source_audio_path():
    """「对口型」与「使用原声」共用取轨与保留关系，只是 audio_mode 值不同。"""

    state = _state(audio_mode="lipsync", source_audio="audio:1", videos=1, video_audio=(True,), audios=1)
    graph, _ = _build_graph(state)
    runtime = _node_by_suffix(graph, "shot1_runtime")
    assert runtime["inputs"]["audio_mode"] == "lipsync"
    assert runtime["inputs"]["source_audio_select"] == "audio:1"
    shot = st.resolve_control_desk_plan(state)["shots"][0]
    assert shot["references"]["audios"][0]["retention"] == "fully_copy"


def test_runtime_module_uses_the_shared_rule():
    """运行期不能自己再写一套选择逻辑（它依赖 ComfyUI/torch，测试里导入不了）。"""

    source = (EXT_DIR / "h3_five_mode_nodes.py").read_text(encoding="utf-8")
    assert "select_source_audio(requested, video_positions, audio_positions)" in source
    assert "source_audio_select" in source


def test_sorted_audio_items_handles_pack_keys_ending_in_digits():
    """参考包里的原声 key 是 ref_video_audio_1 这种，排序不能因为没有捕获组而崩。

    运行期模块依赖 ComfyUI/torch，测试里整体导入不了；这里用 AST 把目标函数
    从源码里抽出来真实执行。这样代码回退成 ``match.group(1)`` 时测试会抛 IndexError，
    比文本断言可靠。
    """

    import ast
    import re
    from typing import Any, Mapping

    source = (EXT_DIR / "h3_five_mode_nodes.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    fn = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_sorted_audio_items"
    )
    module = ast.Module(
        body=[
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            ast.Import(names=[ast.alias(name="re")]),
            fn,
        ],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)

    def load(body: list[ast.stmt]):
        built = ast.Module(body=body, type_ignores=[])
        ast.fix_missing_locations(built)
        namespace: dict = {"Mapping": Mapping, "Any": Any, "re": re}
        exec(compile(built, "<sorted_audio_items>", "exec"), namespace)
        return namespace["_sorted_audio_items"]

    sorter = load(module.body)

    # 数字结尾的 key 按数字排（10 排在 2 后面，不是字符串序），且不丢值。
    assert sorter(
        {"ref_video_audio_2": "b", "ref_video_audio_10": "j", "ref_video_audio_1": "a"}
    ) == [
        ("ref_video_audio_1", "a"),
        ("ref_video_audio_2", "b"),
        ("ref_video_audio_10", "j"),
    ]
    # 无数字结尾和空输入也不能崩。
    assert sorter({"ref_audios": "x"}) == [("ref_audios", "x")]
    assert sorter(None) == []

    # 反证：把 group(0) 换回旧写法 group(1) 必须真的抛错，
    # 否则这条测试只是走过场，挡不住回退。
    broken = ast.parse(ast.unparse(fn).replace("group(0)", "group(1)")).body[0]
    assert isinstance(broken, ast.FunctionDef)
    try:
        load([module.body[0], module.body[1], broken])({"ref_video_audio_1": "a"})
    except IndexError as error:
        assert "no such group" in str(error)
    else:
        raise AssertionError("测试无效：改回 group(1) 后竟然没有报错")


# --------------------------------------------------------------------------- #
# 6. 第 42 节：两种模式共用「参考来源」，一个成片只能有一路音轨
# --------------------------------------------------------------------------- #
def test_generate_mode_resolves_the_main_reference():
    """生成声音：同一批字段变成「本镜主参考」；自动＝不锁定主参考。"""

    state = _state(audio_mode="generate", source_audio="audio:2", audios=2)
    config = _config(state)
    assert config["source_audio_kind"] == "audio"
    assert config["source_audio_index"] == 2
    assert config["source_audio_token"] == "<Audio 2>"
    assert config["source_audio_problem"] == ""

    auto = _config(_state(audio_mode="generate", source_audio="", audios=2))
    assert auto["source_audio_kind"] == ""
    assert auto["source_audio_index"] == 0
    assert auto["source_audio_token"] == ""


def test_generate_mode_missing_main_reference_is_ignored():
    """生成声音：指定的那一路已经不在 → 告警并忽略，不回退到视频原声。"""

    state = _state(audio_mode="generate", source_audio="audio:3", audios=2)
    config = _config(state)
    assert config["source_audio_kind"] == ""
    assert config["source_audio_token"] == ""
    assert config["source_audio_problem"] == "selected_missing"


def test_generate_mode_main_reference_is_only_a_condition_reference():
    """主参考只是主导音色来源，不是成片音轨 → 保留档是 reference。"""

    state = _state(audio_mode="generate", source_audio="audio:1", audios=1)
    shot = st.resolve_control_desk_plan(state)["shots"][0]
    pack = build_reference_pack(audios=shot["references"]["audios"])
    assert pack["audio_retentions"]["<Audio 1>"] == "reference"


def test_generate_mode_never_claims_audio_reuse():
    """生成声音：成片音轨是模型生成的 → 任何一路都不许声明复用。"""

    state = _state(
        audio_mode="generate",
        source_audio="audio:2",
        sound={"audio_markers": ["", "fully_copy"]},
        videos=2,
        video_audio=(True, True),
        audios=2,
    )
    shot = st.resolve_control_desk_plan(state)["shots"][0]
    pack = build_reference_pack(
        videos=shot["references"]["videos"],
        audios=shot["references"]["audios"],
    )
    assert set(pack["audio_retentions"].values()) == {"reference"}
    prefix = kernel.build_task_type_prefix("Ref2VA", None, pack)
    assert "audio reuse" not in prefix
    assert "audio reference" in prefix


def test_source_mode_demotes_every_other_standalone_track():
    """使用原声：目标那一路 fully_copy，其余路（含用户手选的 fully_copy）一律降级。"""

    state = _state(
        audio_mode="source",
        source_audio="audio:1",
        sound={"audio_markers": ["", "fully_copy"]},
        audios=2,
    )
    shot = st.resolve_control_desk_plan(state)["shots"][0]
    pack = build_reference_pack(audios=shot["references"]["audios"])
    assert pack["audio_retentions"]["<Audio 1>"] == "fully_copy"
    assert pack["audio_retentions"]["<Audio 2>"] == "reference"
    fully = [token for token, value in pack["audio_retentions"].items() if value == "fully_copy"]
    assert fully == ["<Audio 1>"]


def test_multi_video_multi_audio_picks_exactly_one_track():
    """3 个视频（其中 2 个勾原声）+ 2 路参考声音：六种选择各自命中唯一一路。"""

    expected = {
        "": ("video", 1, "<Audio 1>", False),
        "video:1": ("video", 1, "<Audio 1>", False),
        # 视频2 没勾原声 → 不在候选里，回退到视频1 并告警。
        "video:2": ("video", 1, "<Audio 1>", True),
        "video:3": ("video", 3, "<Audio 2>", False),
        "audio:1": ("audio", 1, "<Audio 3>", False),
        "audio:2": ("audio", 2, "<Audio 4>", False),
    }
    for selection, (kind, index, token, fallback) in expected.items():
        state = _state(
            audio_mode="source",
            source_audio=selection,
            videos=3,
            video_audio=(True, False, True),
            audios=2,
        )
        config = _config(state)
        assert config["source_audio_kind"] == kind, selection
        assert config["source_audio_index"] == index, selection
        assert config["source_audio_token"] == token, selection
        assert config["source_audio_fallback"] is fallback, selection


def test_graph_wires_reference_videos_by_the_enabled_order():
    """建图按启用顺序号接线：没勾原声的视频照样占号（编号不能跳）。"""

    state = _state(audio_mode="source", videos=3, video_audio=(True, False, True), audios=1)
    graph, _ = _build_graph(state)
    assert _node_by_suffix(graph, "shot1_video_1")["inputs"]["include_audio"] is True
    assert _node_by_suffix(graph, "shot1_video_2")["inputs"]["include_audio"] is False
    assert _node_by_suffix(graph, "shot1_video_3")["inputs"]["include_audio"] is True
    manager = _node_by_suffix(graph, "shot1_video_manager")
    for slot in (1, 2, 3):
        assert f"video_{slot}" in manager["inputs"]


# --------------------------------------------------------------------------- #
# 5. 界面契约：模式决定显隐，「值等于全局」即跟随
# --------------------------------------------------------------------------- #
def test_drawer_sections_follow_the_audio_mode():
    assert "soundGrid.append(modeNote, sourceAudioBox, audioMarksField)" in MAIN_JS
    assert "soundGrid.append(modeNote, sourceAudioBox, environmentField, musicField, audioMarksField)" in MAIN_JS
    assert "静音镜头不出音轨，整体声景与非叙事配乐会写成 N/A" in MAIN_JS
    assert "if (muted) return;" in MAIN_JS  # D 段静音早退


def test_drawer_has_no_follow_global_option():
    assert '[["", "跟随全局"], ...AUDIO_MODE_OPTIONS]' not in MAIN_JS
    # 抽屉里的声音模式菜单已经下线：设置只剩右栏「分镜参数 → 声音模式」。
    assert "modeSelect" not in MAIN_JS
    assert 'overrideRow("声音模式"' in MAIN_JS
    # 底层 null 仍表示跟随：与全局同值归一成 null（全局改了本镜跟着变）。
    assert "own && own === base.globals.audio_mode ? null : own" in COMMON_JS


def test_global_change_still_propagates_to_following_shots():
    """底层 null 仍表示跟随：全局改了，没自定义的镜头跟着变，自定义的不动。"""

    state = _state(audio_mode="mute", audios=1)
    state["globals"]["audio_mode"] = st.AUDIO_MODE_MUTE
    state["shots"].append(
        {
            **state["shots"][0],
            "id": "shot-2",
            "production": {"audio_mode": st.AUDIO_MODE_MUTE},
        }
    )
    # 第 1 镜跟随全局（null），第 2 镜自定义成静音。
    state["shots"][0]["production"]["audio_mode"] = None
    assert st.resolve_shot_config(state, state["shots"][0])["audio_mode"] == st.AUDIO_MODE_MUTE
    state["globals"]["audio_mode"] = st.AUDIO_MODE_GENERATE
    assert st.resolve_shot_config(state, state["shots"][0])["audio_mode"] == st.AUDIO_MODE_GENERATE
    assert st.resolve_shot_config(state, state["shots"][1])["audio_mode"] == st.AUDIO_MODE_MUTE
