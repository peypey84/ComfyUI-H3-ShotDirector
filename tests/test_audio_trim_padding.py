"""音画同步裁切：声音比目标画面短时要**补静音**，不能把整轮批量生成打断。

实机那一轮（2026-11-27）：项目「0.91测试」两镜批量生成，第 1 镜正常落盘，
第 2 镜在 §H3SDH3DurationTrim§ 抛
§ValueError: 声音长度短于目标画面，无法同步裁切§，
整轮中断，第 2 镜连成片都没落盘（前端表现：本镜进度条停在 85%、总进度被清零）。

这一镜是按用户设定的目标时长出片的（节点自己的口径：
「以24fps把画面和声音同步裁切到**不短于**用户目标的最小整帧时长」），
所以画面长度不能动；声音短的那一截**补静音**即可，
和同一个函数里「无音轨 → 静音成片」是同一套降级口径。

§nodes.py§ 依赖 ComfyUI 运行时（import 不了），所以这里**把那段函数的源码抽出来
直接执行**：测的就是线上跑的那份代码，不是抄一份逻辑。

用法::

    python tests/test_audio_trim_padding.py
"""

from __future__ import annotations

import math
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
NODES_PY = EXT_DIR / "nodes.py"
FUNC_NAME = "_trim_h3_audio_video_duration"


def _source() -> str:
    return NODES_PY.read_text(encoding="utf-8")


def _extract_function(source: str, name: str) -> str:
    """从源码里抽出某个函数的完整定义。

    按缩进块取：def 之后所有**缩进比 def 深**的行都属于这个函数，
    遇到第一个缩进不比 def 深的非空行就结束。
    （不要按花括号配对取：函数体里的 f-string 带花括号，会被截断。）
    """

    start = source.index("def " + name + "(")
    lines = source[start:].split("\n")
    head = lines[0]
    base = len(head) - len(head.lstrip())
    last = 0
    for index in range(1, len(lines)):
        line = lines[index]
        if not line.strip():
            continue
        if len(line) - len(line.lstrip()) <= base:
            break
        last = index
    return "\n".join(lines[: last + 1])


def _load():
    """把那段函数加载出来；没有 torch 就返回 (None, None)。"""

    try:
        import torch
    except ImportError:
        return None, None
    namespace = {"math": math, "torch": torch}
    code = _extract_function(_source(), FUNC_NAME)
    exec(compile(code, "nodes.py::" + FUNC_NAME, "exec"), namespace)
    return namespace[FUNC_NAME], torch


def test_short_audio_must_not_abort_the_round():
    """静态防线：那句会把整轮打断的 raise 必须消失。"""

    source = _source()
    assert 'raise ValueError("声音长度短于目标画面，无法同步裁切")' not in source, (
        "声音比目标画面短不该抛异常——它会把整轮批量生成打断（实机就是这么断的）"
    )
    assert "padded_samples" in source, "补静音的量要写进报告，别让补出来的静音没账可查"


def test_short_audio_is_padded_with_silence():
    """声音短于目标画面：补静音到目标长度，这一镜照常出片。"""

    trim, torch = _load()
    if trim is None:
        print("[SKIP] 本机没有 torch，跳过音画裁切行为测试。")
        return
    frames = 72  # 3 秒 @ 24fps
    images = torch.zeros((frames, 8, 8, 3))
    sample_rate = 44100
    audio = {"waveform": torch.zeros((1, 1, 4410)), "sample_rate": sample_rate}  # 只有 0.1 秒

    trimmed_images, trimmed_audio, payload = trim(
        images, audio, 3.0, minimum=2.0, maximum=15.0, label="镜头目标时长"
    )

    assert trimmed_audio is not None, "声音短也必须给出一条音轨"
    keep_samples = 3 * sample_rate
    assert int(trimmed_audio["waveform"].shape[-1]) == keep_samples, (
        "补静音后音轨长度要等于目标时长对应的采样数"
    )
    assert int(trimmed_images.shape[0]) == frames, "画面长度不能因为声音短就变"
    assert payload["padded_samples"] == keep_samples - 4410, payload
    assert payload["audio_source_samples"] == 4410, payload
    # 补出来的那一截必须是静音（全 0）。
    tail = trimmed_audio["waveform"][..., 4410:]
    assert float(tail.abs().max()) == 0.0, "补的那截必须是静音"


def test_long_audio_is_trimmed_and_not_padded():
    """声音比目标画面长：照旧裁切，补静音量为 0。"""

    trim, torch = _load()
    if trim is None:
        print("[SKIP] 本机没有 torch，跳过音画裁切行为测试。")
        return
    frames = 72
    images = torch.zeros((frames, 8, 8, 3))
    sample_rate = 44100
    audio = {"waveform": torch.ones((1, 1, 200000)), "sample_rate": sample_rate}

    _, trimmed_audio, payload = trim(
        images, audio, 3.0, minimum=2.0, maximum=15.0, label="镜头目标时长"
    )

    assert int(trimmed_audio["waveform"].shape[-1]) == 3 * sample_rate, payload
    assert payload["padded_samples"] == 0, payload
    assert payload["audio_source_samples"] == 200000, payload


def test_no_audio_still_passes_through_as_muted():
    """没有音轨的老口径不能被改坏：画面照裁，声音置静音。"""

    trim, torch = _load()
    if trim is None:
        print("[SKIP] 本机没有 torch，跳过音画裁切行为测试。")
        return
    images = torch.zeros((72, 8, 8, 3))

    trimmed_images, trimmed_audio, payload = trim(
        images, None, 3.0, minimum=2.0, maximum=15.0, label="镜头目标时长"
    )

    assert trimmed_audio is None, payload
    assert payload.get("muted") is True, payload
    assert int(trimmed_images.shape[0]) == 72, payload


if __name__ == "__main__":
    trim, torch = _load()
    if trim is None:
        print("[SKIP] 本机没有 torch，跑不了行为测试。")
    else:
        images = torch.zeros((72, 8, 8, 3))
        audio = {"waveform": torch.zeros((1, 1, 4410)), "sample_rate": 44100}
        print(trim(images, audio, 3.0, minimum=2.0, maximum=15.0, label="镜头目标时长")[2])
