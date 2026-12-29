"""任意一镜音频短于 2 秒 → 点「开始生成」弹窗并阻止生成。

老素材池的 ``duration_seconds`` 写死 0.0，运行时节点才报「参考音频 2–15 秒」，
用户要等半天才知道哪镜出问题。现在素材导入会量真实时长、开始生成前会现量一遍，
前端弹窗硬拦，建图器再做一道后端兜底。
"""

from __future__ import annotations

import tempfile
import wave
from pathlib import Path

from h3_shot_director import control_desk_graph as graph
from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_state as st

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"
EXT_DIR = WEB_DIR.parent


def _wav(path: Path, seconds: float) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(1000)
        handle.writeframes(b"\x00\x00" * int(1000 * seconds))


def test_probe_media_duration_measures_real_wav():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        short = root / "short.wav"
        long = root / "long.wav"
        _wav(short, 1.0)
        _wav(long, 3.25)
        assert materials.probe_media_duration(short) == 1.0
        assert materials.probe_media_duration(long) == 3.25
        assert materials.probe_media_duration(root / "missing.wav") == 0.0

        original = materials.input_root
        materials.input_root = lambda: str(root)
        try:
            assert materials.probe_material_durations(
                ["short.wav", "long.wav", "missing.wav"]
            ) == {"short.wav": 1.0, "long.wav": 3.25, "missing.wav": 0.0}
        finally:
            materials.input_root = original


def _state_with_audio(filename: str) -> dict:
    state = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": "短音频测试"},
            "globals": {"continuity_mode": st.CONTINUITY_INDEPENDENT_MODE},
            "shots": [{"id": "shot-1", "prompt_text": "开场", "mode": "T2VA"}],
        }
    )
    state["materials"] = {
        "pool": [{"id": "mat-1", "filename": filename, "kind": "audio", "alias": "@短音频"}],
        "selected": [],
    }
    state["shots"][0]["assets"] = {
        "images": [],
        "videos": [],
        "audios": [{"pool_id": "mat-1", "enabled": True, "include_audio": True}],
    }
    return state


def test_graph_check_blocks_short_audio_and_allows_long():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        _wav(root / "short.wav", 1.0)
        _wav(root / "long.wav", 3.0)
        original = materials.input_root
        materials.input_root = lambda: str(root)
        try:
            short_state = _state_with_audio("short.wav")
            plan = st.resolve_control_desk_plan(short_state)
            try:
                graph._check_short_reference_audio(short_state, plan)
                raise AssertionError("短于 2 秒的音频没有被拦下")
            except ValueError as error:
                assert "1.00秒" in str(error)
                assert "short.wav" in str(error)

            long_state = _state_with_audio("long.wav")
            graph._check_short_reference_audio(
                long_state, st.resolve_control_desk_plan(long_state)
            )
        finally:
            materials.input_root = original


def test_frontend_blocks_before_generation_and_route_exists():
    main = (WEB_DIR / "h3_shot_director.js").read_text(encoding="utf-8")
    assert "MIN_REFERENCE_SECONDS" in main
    assert "shortAudioProblems(plan)" in main
    assert '"有镜头音频不足 2 秒"' in main
    # 弹窗拦截必须发生在真正提交队列之前。
    assert main.index('"有镜头音频不足 2 秒"') < main.index("app.queuePrompt()")
    assert "/h3sd/materials/durations" in main
    assert 'f"{ROUTE_PREFIX}/materials/durations"' in (
        EXT_DIR / "http_routes.py"
    ).read_text(encoding="utf-8")
