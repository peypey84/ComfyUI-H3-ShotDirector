"""「声音与配乐」抽屉：官方口径（声景 1–4 句 / 配乐 1–3 句 / 音频保留四档）。

这一组守三件事：

1. 状态层：``sound`` 的两个新键（``source_audio`` / ``audio_markers``）值域正确、
   老状态的 ``enabled`` 被丢弃、缺键补默认；
2. 提示词层：逐路保留标记能覆盖自动推导、视频原声恒 ``fully_copy``、
   「使用原声」真正落成 ``fully_copy`` + ``audio reuse``，而**取不到原声时不许撒谎**；
3. 界面层：抽屉里确实是四段（本镜声音 / 整体声景 / 非叙事配乐 / 参考声音），
   句数徽标与音频保留下拉都接上了。
"""

from __future__ import annotations

import os
from pathlib import Path

from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_prompt as prompt
from h3_shot_director import control_desk_state as st
from h3_shot_director import h3_five_mode_core as kernel
from h3_shot_director.h3_reference_pack import build_reference_pack

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")


def _write_input(name: str) -> str:
    """在 input 目录里放一个小文件，返回相对路径（素材池要能解析到真文件）。"""

    relative = f"H3ShotDirector/声音测试/{name}"
    target = os.path.join(materials.input_root(), *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"\x00\x01")
    return relative


def _state(sound: dict, production: dict | None = None, *, with_audio: bool = True, with_video: bool = False) -> dict:
    image = _write_input("主角.png")
    pool = [{"id": "i1", "kind": "image", "filename": image, "alias": "@主角"}]
    assets: dict = {"images": [{"pool_id": "i1", "enabled": True}]}
    if with_audio:
        audio = _write_input("声线.wav")
        pool.append({"id": "a1", "kind": "audio", "filename": audio, "alias": "@声线A"})
        assets["audios"] = [{"pool_id": "a1", "enabled": True}]
    if with_video:
        video = _write_input("参考.mp4")
        pool.append({"id": "v1", "kind": "video", "filename": video, "alias": "@参考视频"})
        assets["videos"] = [{"pool_id": "v1", "enabled": True, "include_audio": True}]
    return st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": "声音测试"},
            "materials": {"pool": pool},
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "Ref2VA",
                    "prompt_text": "开场",
                    "production": production or {},
                    "sound": sound,
                    "assets": assets,
                }
            ],
        }
    )


# --------------------------------------------------------------------------- #
# 1. 状态层
# --------------------------------------------------------------------------- #
def test_sound_normalisation_keeps_new_keys_and_drops_legacy_enabled():
    sound = st.normalise_sound_block(
        {
            "enabled": True,
            "environment": "雨声",
            "music": "鼓点",
            "source_audio": "2",
            "audio_markers": ["reference", "bogus", "weak_reference"],
        }
    )
    assert sound == {
        "environment": "雨声",
        "music": "鼓点",
        "source_audio": "audio:2",
        "audio_markers": ["reference", "", "weak_reference"],
    }
    assert "enabled" not in sound


def test_source_audio_value_domain_and_legacy_migration():
    """``""`` / ``video:N`` / ``audio:N``；老值 ``"1"/"2"/"3"`` 迁移成 ``audio:N``。"""

    cases = {
        "": "",
        "1": "audio:1",
        "3": "audio:3",
        "video:2": "video:2",
        "audio:2": "audio:2",
        "audio:9": "",
        "video:0": "",
        "bogus": "",
    }
    for raw, expected in cases.items():
        sound = st.normalise_sound_block({"source_audio": raw})
        assert sound["source_audio"] == expected, raw


def test_old_state_without_new_keys_gets_defaults():
    state = st.parse_control_desk_state({"shots": [{"id": "shot-1", "sound": {"environment": "雨"}}]})
    sound = state["shots"][0]["sound"]
    assert sound["environment"] == "雨"
    assert sound["source_audio"] == ""
    assert sound["audio_markers"] == ["", "", ""]


def test_source_audio_availability_mirrors_the_runtime_rule():
    assert st.source_audio_available(_state({})["shots"][0]) is True          # 有启用的参考声音
    assert st.source_audio_available(_state({}, with_audio=False)["shots"][0]) is False
    assert (
        st.source_audio_available(_state({}, with_audio=False, with_video=True)["shots"][0]) is True
    )  # 参考视频勾了原声


# --------------------------------------------------------------------------- #
# 2. 提示词层
# --------------------------------------------------------------------------- #
def test_generate_mode_converges_reuse_markers_into_reference():
    """生成声音：用户选的复用档必须被降级 —— 运行期做不到，提示词不许撒谎。

    成片音轨由模型生成（不复制原信号），所以 ``fully_copy`` / ``partially_copy``
    在这一档是假的：第 42 节起一律收敛成 ``reference``。
    """

    state = _state({"audio_markers": ["partially_copy"]})
    plan = st.resolve_control_desk_plan(state)
    pack = build_reference_pack(audios=plan["shots"][0]["references"]["audios"])
    assert pack["audio_retentions"]["<Audio 1>"] == "reference"

    result = kernel.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="开场",
        reference_pack=pack,
    )
    assert "<Audio 1>: reference - use the timbre as a condition only" in result.prompt
    assert "partially_copy" not in result.prompt
    assert "audio reuse" not in result.prompt


def test_source_mode_promotes_the_selected_track_to_fully_copy():
    """使用原声：被选作音轨的那一路恒 fully_copy，用户标的复用档被覆盖。"""

    state = _state({"audio_markers": ["partially_copy"]}, {"audio_mode": "source"})
    plan = st.resolve_control_desk_plan(state)
    pack = build_reference_pack(audios=plan["shots"][0]["references"]["audios"])
    assert pack["audio_retentions"]["<Audio 1>"] == "fully_copy"


def test_video_soundtrack_stays_fully_copy_even_if_a_marker_says_otherwise():
    pack = build_reference_pack(
        videos=[
            {
                "slot": 1,
                "alias": "@参考视频",
                "filename": "v.mp4",
                "role": "动作与节奏",
                "include_audio": True,
                "retention": "reference",
            }
        ],
        audios=[{"slot": 1, "alias": "@声音A", "filename": "a.mp3", "role": "主角声线"}],
    )
    assert pack["audio_retentions"]["<Audio 1>"] == "fully_copy"
    assert pack["audio_retentions"]["<Audio 2>"] == "reference"


def test_source_mode_turns_the_chosen_track_into_fully_copy_and_audio_reuse():
    state = _state({"source_audio": "1"}, {"audio_mode": "source"})
    plan = st.resolve_control_desk_plan(state)
    assert plan["shots"][0]["config"]["source_audio_missing"] is False
    pack = build_reference_pack(audios=plan["shots"][0]["references"]["audios"])
    assert pack["audio_retentions"]["<Audio 1>"] == "fully_copy"

    result = kernel.build_balanced_chinese_prompt(
        mode="Ref2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="开场",
        reference_pack=pack,
    )
    assert "audio reuse" in result.prompt
    assert "<Audio 1>: fully_copy - reuse the original signal as the final soundtrack." in result.prompt


def test_source_mode_without_any_reference_audio_does_not_lie():
    """选了原声但没素材：提示词不许写 audio reuse，并给出回退提醒。"""

    state = _state({}, {"audio_mode": "source"}, with_audio=False)
    preview = prompt.preview_shot_prompt(state, 1)
    assert "audio reuse" not in preview["prompt"]
    assert "fully_copy" not in preview["prompt"]
    assert any("回退" in warning for warning in preview["warnings"])


def test_sound_sentence_limits_are_warned_but_never_blocking():
    over = kernel.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        overall_soundscape="One. Two. Three. Four. Five.",
        non_diegetic_music="A. B. C. D.",
    )
    assert len(over.prompt) > 0
    joined = " ".join(over.warnings)
    assert "整体声景" in joined and "1–4" in joined
    assert "非叙事配乐" in joined and "1–3" in joined

    fine = kernel.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        overall_soundscape="Rain on the tin roof.",
        non_diegetic_music="N/A",
    )
    assert not any("官方建议" in warning for warning in fine.warnings)


def test_sentence_counter_ignores_na_and_timestamps():
    assert kernel.count_sentences("N/A") == 0
    assert kernel.count_sentences("") == 0
    assert kernel.count_sentences("雨声。车流。") == 2
    assert kernel.count_sentences("Rain. Distant traffic.") == 2
    # 时间戳里的点不算句号。
    assert kernel.count_sentences("At 00:04.500 the latch clicks.") == 1


# --------------------------------------------------------------------------- #
# 3. 界面层
# --------------------------------------------------------------------------- #
def test_sound_drawer_has_the_official_sections():
    """声音抽屉＝三段官方内容 ＋ 一行只读的本镜声音提示。

    「本镜声音」的**菜单**下线了：设置统一在「全局声音模式」与右栏
    「分镜参数 → 声音模式」（不勾＝跟随全局），抽屉里只留一行只读提示。
    """

    drawer = MAIN_JS.split('const soundDrawer = el("details"', 1)[1].split(
        "soundDrawer.append(soundGrid)", 1
    )[0]
    for label in ("整体声景", "非叙事配乐", "参考声音"):
        assert f'"{label}"' in drawer, f"声音抽屉缺少 {label}"
    # 本镜声音：菜单下线，只留只读提示（当前档位 ＋ 去哪儿改）。
    assert 'field("本镜声音"' not in MAIN_JS, "抽屉里还有「本镜声音」下拉"
    assert "modeSelect" not in MAIN_JS, "抽屉里还有声音模式下拉"
    assert "modeNote" in MAIN_JS, "抽屉里没有本镜声音的只读提示"
    assert "本镜声音：" in MAIN_JS
    # 旧的裸文本框标签必须下线。
    assert 'field("环境声与动作声"' not in MAIN_JS
    assert 'field("背景配乐"' not in MAIN_JS


def test_blank_sound_sections_write_na():
    """留空＝N/A：两段声音都没写时，提示词里两段都是 N/A（不留空段）。"""

    result = kernel.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        overall_soundscape="",
        non_diegetic_music="",
    )
    assert "overall_soundscape:" in result.prompt
    assert "non_diegetic_music:" in result.prompt
    assert "Generate natural and accurate ambient" not in result.prompt
    body = result.prompt.split("overall_soundscape:")[-1]
    assert body.strip().startswith("N/A")


def test_sound_drawer_uses_the_official_helpers():
    assert "countSentences(" in MAIN_JS
    assert "audioMarkerOptions(" in MAIN_JS
    assert "audioSourceConflicts(" in MAIN_JS
    assert "sourceAudioCandidates(" in MAIN_JS
    assert "sourceAudioTarget(" in MAIN_JS
    # 抽屉里没有声音模式菜单了：逐镜设置只剩右栏「分镜参数 → 声音模式」。
    assert 'overrideRow("声音模式"' in MAIN_JS
    # 句数徽标要在；「写 N/A」快捷已下线（留空＝N/A）。
    assert "h3sd-sentcount" in MAIN_JS
    assert '"写 N/A"' not in MAIN_JS


def test_sound_drawer_hides_sections_per_audio_mode():
    """静音只留声音模式；使用原声隐藏声景/配乐；生成声音四段齐全（含参考来源下拉）。"""

    assert "静音镜头不出音轨，整体声景与非叙事配乐会写成 N/A" in MAIN_JS
    assert "soundGrid.append(modeNote, sourceAudioBox, audioMarksField)" in MAIN_JS
    assert "soundGrid.append(modeNote, sourceAudioBox, environmentField, musicField, audioMarksField)" in MAIN_JS
    # 抽屉里没有声音模式下拉了，更不会出现「跟随全局」这一项。
    assert '[["", "跟随全局"], ...AUDIO_MODE_OPTIONS]' not in MAIN_JS


def test_sound_helpers_live_in_the_common_module():
    for name in ("export function audioMarkerOptions", "export function countSentences",
                 "export function audioSourceAvailable", "export function audioSourceConflicts",
                 "export function sourceAudioCandidates", "export function sourceAudioTarget",
                 "export function normaliseSourceAudio"):
        assert name in COMMON_JS, f"h3sd_common.js 缺少 {name}"
    # 官方音频保留四档必须在场，且与后端同值。
    for marker in ("fully_copy", "partially_copy", "reference", "weak_reference"):
        assert f'"{marker}"' in COMMON_JS


def test_common_module_no_longer_keeps_the_dead_sound_enabled_flag():
    assert "enabled: true, environment" not in COMMON_JS
    assert 'sound: { environment: "", music: "", source_audio: "", audio_markers: ["", "", ""] }' in COMMON_JS


def test_asset_changes_repaint_the_sound_drawer():
    """上传/勾选参考声音后，抽屉里的 <Audio N> 必须当场出现。

    抽屉是 renderEditor 时一次性搭好的静态快照，而左栏素材一改只走 renderAssets()。
    没有这条回调，用户传完声音、展开抽屉看到的还是「本镜还没有参考声音」。
    """
    dense = MAIN_JS.replace("\r\n", "\n")
    assert "let soundAudioRefresh = null;" in dense

    start = dense.index("function renderAssets() {")
    end = dense.index('const editor = el("section", "h3sd-editor");', start)
    assert "soundAudioRefresh?.();" in dense[start:end], "renderAssets 没有回调抽屉重绘"

    # renderAssets 有三处提前 return（无当前镜 / 关键帧页签 / 素材库为空），
    # 两个抽屉的刷新必须放在这些 return 之前，否则左栏改了素材却看不到变化。
    body = dense[start:end]
    first_refresh = min(
        body.index("soundAudioRefresh?.();"),
        body.index("visualMarksRefresh?.();"),
    )
    first_return = body.index("return;")
    assert first_refresh < first_return, "中栏两个抽屉的刷新被提前 return 跳过了"

    # D 段必须可重绘，不能只在建抽屉时跑一次循环。
    assert "const renderAudioMarks = () => {" in dense
    assert "audioMarkRows.replaceChildren();" in dense
    # A 段的原声轨下拉/黄条同理（选原声后再挂素材，下拉要出现、黄条要消失）。
    assert "const renderSourceAudioPart = () => {" in dense
    assert "sourceAudioBox.replaceChildren();" in dense
    # 两块一起挂出去，并立即跑一次做首次渲染。
    assert "soundAudioRefresh = () => {" in dense
    assert "soundAudioRefresh();" in dense
    # display:contents 才能重绘又不把两列布局挤成一块。
    assert ".h3sd-audio-source{display:contents}" in dense
