"""镜头设定的下拉菜单必须真的对齐 MiniMax H3 官方词表。

这一组测试存在的理由：官方词表层 ``h3_official_vocab.py`` 早就写好了，
但前端曾经一直用硬编码的旧中文数组（缓慢推近 / 环绕运镜 / 先慢后快 / 轻微…），
结果「提示词是官方的，菜单还是自创的」——用户看着菜单以为没改。

所以这里守三件事：

1. 下发给前端的词表 ≡ 官方词表层（不多不少、顺序一致、文案是「中文 · 官方英文」）；
2. 前端自己的兜底快照 ≡ 同一份词表（允许兜底，但不许另写一套）；
3. 老项目 / 老导演包里的旧中文档位能被迁移，不会在解析时炸掉。
"""

from __future__ import annotations

import re
from pathlib import Path

from h3_shot_director import control_desk_state as st
from h3_shot_director import core
from h3_shot_director import h3_five_mode_core as kernel
from h3_shot_director import h3_official_vocab as vocab

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
COMMON_JS = (EXT_DIR / "web" / "h3sd_common.js").read_text(encoding="utf-8")
MAIN_JS = (EXT_DIR / "web" / "h3_shot_director.js").read_text(encoding="utf-8")

#: 官方词表里这几组的全量期望值（首项固定「自动/未指定」）。
EXPECTED = {
    "shot_size": (core.UNSPECIFIED_CHOICE, *vocab.SHOT_SIZE_PHRASES),
    "motion": (core.UNSPECIFIED_CHOICE, *vocab.CAMERA_MOTION_TYPES),
    "amplitude": (core.UNSPECIFIED_CHOICE, *vocab.CAMERA_AMPLITUDES),
    "speed": (core.UNSPECIFIED_CHOICE, *vocab.CAMERA_SPEEDS),
}

#: 前端里绝不该再出现的旧自创档位。
LEGACY_VALUES = (
    "缓慢推近",
    "快速推近",
    "缓慢拉远",
    "横向跟拍",
    "环绕运镜",
    "俯冲运镜",
    "升降运镜",
    "手持跟随",
    "一镜到底",
    "先慢后快",
    "先快后慢",
)


def _frontend_options() -> dict[str, list[tuple[str, str]]]:
    """从 ``h3sd_common.js`` 的兜底快照里抠出四组「值 / 文案」。"""

    block = COMMON_JS.split("camera_options: {", 1)[1].split("\n  },", 1)[0]
    result: dict[str, list[tuple[str, str]]] = {}
    for key in EXPECTED:
        segment = block.split(f"{key}: [", 1)[1].split("],", 1)[0]
        result[key] = re.findall(r'\{ value: "([^"]*)", label: "([^"]*)" \}', segment)
    return result


def test_frontend_fallback_matches_the_official_vocabulary():
    """前端兜底快照必须与官方词表逐条一致（值、顺序、文案都不能漂）。"""

    options = _frontend_options()
    for key, values in EXPECTED.items():
        assert [value for value, _label in options[key]] == list(values), key


def test_frontend_labels_are_chinese_then_official_english():
    """菜单文案统一「中文 · 官方英文」：中文在前，官方写法在后。"""

    options = _frontend_options()
    assert options["motion"][3] == ("Push In", "推近（机身前进） · Push In")
    assert options["amplitude"][1] == ("with small amplitude", "小幅度 · with small amplitude")
    assert options["speed"][1] == ("at slow speed", "慢速 · at slow speed")
    assert options["shot_size"][6] == ("特写", "特写 · a close-up")


def test_frontend_has_no_legacy_self_made_values():
    """旧自创档位不能残留在前端（除了专门列举它们的那条注释）。"""

    for name in ("h3sd_common.js", "h3_shot_director.js"):
        text = (EXT_DIR / "web" / name).read_text(encoding="utf-8")
        for legacy in LEGACY_VALUES:
            assert legacy not in text, f"{name} 里还留着旧档位「{legacy}」"


def test_menu_reads_options_from_the_vocabulary_not_from_hardcoded_arrays():
    """菜单的四个下拉必须走 cameraOptions 系列函数，不能再用旧常量数组。"""

    for banned in ("select(SHOTS", "select(MOVEMENTS", "select(SPEEDS", "select(MOTIONS"):
        assert banned not in MAIN_JS, f"菜单仍在用硬编码数组：{banned}"
    for used in ("shotSizeOptions()", "motionOptions()", "amplitudeOptions()", "speedOptions()"):
        assert used in MAIN_JS, f"菜单缺少官方词表入口：{used}"
    # 「人物动作幅度」是官方没有的维度，已改名成官方的「运镜幅度」。
    assert 'field("人物动作幅度"' not in MAIN_JS
    assert 'field("运镜幅度"' in MAIN_JS


def test_state_migrates_legacy_camera_values():
    """老项目里的中文旧档位 → 官方词，不抛错、不静默清空。"""

    camera = st._normalise_camera(
        {
            "shot_size": "特写",
            "movement": "缓慢推近",
            "speed": "正常",
            "motion_strength": "轻微",
        }
    )
    assert camera["shot_size"] == "特写"
    assert camera["movement"] == "Push In"
    # 「正常」按官方口径＝省略。
    assert camera["speed"] == core.UNSPECIFIED_CHOICE
    assert camera["motion_strength"] == "with small amplitude"


def test_state_keeps_the_implied_speed_of_legacy_choices():
    """「环绕运镜 + 缓慢」：运镜换官方词，用户选的速度照样生效。"""

    camera = st._normalise_camera({"movement": "环绕运镜", "speed": "缓慢"})
    assert camera["movement"] == "Arc Shot"
    assert camera["speed"] == "at slow speed"


def test_state_drops_the_unknown_value_instead_of_raising():
    """认不出的值回落「自动/未指定」——解析老项目不该炸。"""

    camera = st._normalise_camera({"movement": "随便写的", "speed": "更快"})
    assert camera["movement"] == core.UNSPECIFIED_CHOICE
    assert camera["speed"] == core.UNSPECIFIED_CHOICE


def test_amplitude_choices_are_the_official_ones():
    """运镜幅度的取值就是官方 amplitude，旧的四档不再进选项。"""

    assert core.MOTION_STRENGTH_CHOICES is core.CAMERA_AMPLITUDE_CHOICES
    assert list(core.CAMERA_AMPLITUDE_CHOICES) == [
        core.UNSPECIFIED_CHOICE,
        "with small amplitude",
        "with large amplitude",
    ]
    for legacy in ("轻微", "自然", "明显", "强烈"):
        assert legacy not in core.MOTION_STRENGTH_CHOICES


def test_prompt_puts_amplitude_before_speed_in_the_official_order():
    """官方句式：The camera <运镜> with small amplitude at slow speed, framing <景别>."""

    prompt = kernel.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        shot_size="特写",
        camera_movement="Push In",
        camera_speed="at slow speed",
        motion_strength="with small amplitude",
    ).prompt
    assert (
        "The camera pushes in with small amplitude at slow speed, framing a close-up." in prompt
    )
    assert "camera_control_ir:" not in prompt
    assert "Subject motion amplitude:" not in prompt


def test_prompt_accepts_legacy_values_from_old_workflows():
    """老工作流喂进来的中文档位仍能出官方句（节点 I/O 向后兼容）。"""

    prompt = kernel.build_balanced_chinese_prompt(
        mode="T2VA",
        input_mode="标准导演（推荐）",
        duration_seconds=5.0,
        content="人物推门进来",
        shot_size="特写",
        camera_movement="环绕运镜",
        camera_speed="缓慢",
        motion_strength="轻微",
    ).prompt
    assert (
        "The camera arcs around the subject with small amplitude at slow speed, framing a close-up."
        in prompt
    )
