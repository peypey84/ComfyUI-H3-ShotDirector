"""二采（放大 / 同分辨率精修）纯逻辑测试：不依赖 torch / ComfyUI。"""

from __future__ import annotations

import json

from h3_shot_director import control_desk_state as st
from h3_shot_director import second_pass as sp


# --------------------------------------------------------------------------- #
# 档位 / 参数归一
# --------------------------------------------------------------------------- #
def test_modes_normalise_from_english_and_chinese():
    assert sp.normalise_second_pass_mode("off") == "off"
    assert sp.normalise_second_pass_mode("refine") == "refine"
    assert sp.normalise_second_pass_mode("放大并二采") == "upscale"
    assert sp.normalise_second_pass_mode("仅放大不二采") == "latent_upscale"
    assert sp.normalise_second_pass_mode("垃圾值") == "off"


def test_resolve_options_accepts_flat_and_nested_shapes():
    flat = sp.resolve_second_pass_options({
        "mode": "upscale", "megapixels": 2.0, "steps": 99, "passes": 9,
        "denoise": 0.999, "tile_count": 99, "skip_fl2v": True,
        "target_width": 1952, "target_height": 1088, "shot_index": 3,
    })
    assert flat["mode"] == "upscale"
    assert flat["megapixels"] == 2.0
    assert flat["steps"] == 12  # 上限收紧为 12
    assert flat["passes"] == 4
    assert flat["denoise"] == 0.999
    assert flat["tile_count"] == 8
    assert flat["skip_fl2v"] is True
    assert (flat["target_width"], flat["target_height"]) == (1952, 1088)

    nested = sp.resolve_second_pass_options({
        "mode": "refine", "second_pass": {"denoise": 0.3, "steps": 5, "megapixels": 0.1},
    })
    assert nested["denoise"] == 0.3
    assert nested["steps"] == 5
    assert nested["megapixels"] == 1.0  # 下限 1.0
    assert nested["upscale_method"] == "h3_latent"


def test_target_canvas_matches_state_effective_config():
    w, h = st.resolve_h3_dimensions("16:9 横屏", "480p")
    target = sp.target_canvas_from_megapixels(w, h, 2.0)
    assert target[0] % 32 == 0 and target[1] % 32 == 0
    assert target[0] > w and target[1] > h


def test_pass_seed_modes():
    assert sp.pass_seed(100, "inherit", 7, 0) == 100
    assert sp.pass_seed(100, "offset", 7, 0) == 101
    assert sp.pass_seed(100, "offset", 7, 2) == 103
    assert sp.pass_seed(100, "independent", 7, 0) == 7
    assert sp.pass_seed(100, "independent", 7, 2) == 9


# --------------------------------------------------------------------------- #
# 配置解析 & 入口（永不抛异常、失败保留一采）
# --------------------------------------------------------------------------- #
def test_parse_payload_rejects_bad_json_and_accepts_dict():
    assert sp.parse_second_pass_payload("")[0] == {}
    assert sp.parse_second_pass_payload("   ")[0] == {}
    data, err = sp.parse_second_pass_payload("{not json")
    assert data == {} and "JSON" in err
    data, err = sp.parse_second_pass_payload("[1,2]")
    assert data == {} and "对象" in err
    assert sp.parse_second_pass_payload('{"mode":"upscale"}') == ({"mode": "upscale"}, "")
    assert sp.parse_second_pass_payload({"mode": "refine"}) == ({"mode": "refine"}, "")


def _fake_run(calls):
    def fake(latent, positive, **kwargs):
        calls.append(kwargs)
        return {"out": True}, {
            "mode": kwargs["cfg"]["mode"], "status": "ok", "notes": [], "passes": 1,
            "steps": 3, "seed": kwargs["base_seed"], "error": "",
        }
    return fake


def test_shot_second_pass_skips_fl2va_by_default_and_runs_for_ref2va(monkeypatch=None):
    original = sp.run_second_pass
    calls = []
    sp.run_second_pass = _fake_run(calls)
    try:
        payload = json.dumps({"mode": "upscale", "skip_fl2v": True, "megapixels": 2.0})
        # 非多参（FL2VA 家族）默认跳过二采
        film, report = sp.run_shot_second_pass(
            runtime={}, mode="T2VA", conditioning=None, first_pass_film="FP",
            seed=42, width=864, height=480, context_state={}, second_pass=payload,
        )
        assert film == "FP" and report["status"] == "skipped_fl2va"
        assert calls == []
        # 多参镜头正常执行
        film2, report2 = sp.run_shot_second_pass(
            runtime={}, mode="Ref2VA", conditioning=None, first_pass_film="FP",
            seed=42, width=864, height=480, context_state={}, second_pass=payload,
        )
        assert film2 == {"out": True}
        assert report2["status"] == "ok" and report2["mode"] == "upscale"
        assert len(calls) == 1
        assert calls[0]["base_seed"] == 42
        assert calls[0]["cfg"]["keep_loaded"] is False
    finally:
        sp.run_second_pass = original


def test_shot_second_pass_off_or_empty_never_calls_core():
    original = sp.run_second_pass
    calls = []
    sp.run_second_pass = _fake_run(calls)
    try:
        for raw in ("", "{}", '{"mode":"off"}', "{bad json"):
            film, report = sp.run_shot_second_pass(
                runtime={}, mode="Ref2VA", conditioning=None, first_pass_film="FP",
                seed=1, width=864, height=480, context_state={}, second_pass=raw,
            )
            assert film == "FP"
            assert report["mode"] == "off"
        assert calls == []
    finally:
        sp.run_second_pass = original


def test_shot_second_pass_exception_keeps_first_pass():
    original = sp.run_second_pass

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    sp.run_second_pass = boom
    try:
        film, report = sp.run_shot_second_pass(
            runtime={}, mode="Ref2VA", conditioning=None, first_pass_film="FP",
            seed=1, width=864, height=480, context_state={},
            second_pass='{"mode":"upscale"}',
        )
        assert film == "FP"
        assert report["status"] == "failed"
        assert "boom" in report["error"]
    finally:
        sp.run_second_pass = original


def test_shot_second_pass_passes_guide_pin_frames_but_not_continue():
    original = sp.run_second_pass
    calls = []
    sp.run_second_pass = _fake_run(calls)
    try:
        payload = '{"mode":"upscale"}'
        sp.run_shot_second_pass(
            runtime={}, mode="Ref2VA", conditioning=None, first_pass_film="FP",
            seed=1, width=864, height=480,
            context_state={"context_mode": "guide", "context_applied": True, "context_trim_frames": 22},
            second_pass=payload,
        )
        assert calls[-1]["pin_frames"] == 22
        assert calls[-1]["context_mode"] == "guide"
        _, report = sp.run_shot_second_pass(
            runtime={}, mode="Ref2VA", conditioning=None, first_pass_film="FP",
            seed=1, width=864, height=480,
            context_state={"context_mode": "continue", "context_applied": True, "context_trim_frames": 22},
            second_pass=payload,
        )
        assert calls[-1]["pin_frames"] == 0
        assert calls[-1]["context_mode"] == "continue"
        assert any("continue" in note for note in report["notes"])
    finally:
        sp.run_second_pass = original


class _Samples:
    def __init__(self, shape):
        self.shape = shape


def test_continuity_latent_falls_back_to_first_pass_when_canvas_changed():
    first = {"samples": _Samples((1, 24, 1, 30, 54))}
    final_same = {"samples": _Samples((1, 24, 1, 30, 54))}
    final_big = {"samples": _Samples((1, 24, 1, 68, 122))}
    assert sp.continuity_output_latent(first, final_big, True) is first
    assert sp.continuity_output_latent(first, final_same, True) is final_same
    assert sp.continuity_output_latent(first, final_big, False) is final_big


# --------------------------------------------------------------------------- #
# 建图接线：把 effective_second_pass 序列化进生成器 second_pass 入参
# --------------------------------------------------------------------------- #
def _build_prompt(globals_extra, shots_extra):
    from h3_shot_director import control_desk_models as models
    from h3_shot_director import control_desk_graph as graph

    shots = [
        {
            "id": "shot-1", "mode": "Ref2VA", "prompt_text": "第一镜",
            "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
        }
    ]
    for extra in shots_extra:
        shots.append({
            "id": f"shot-{len(shots) + 1}", "mode": "Ref2VA", "prompt_text": "多参数镜",
            "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            **extra,
        })
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "二采建图测试"},
        "globals": {
            "duration_seconds": 5,
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
            "continuity_mode": st.CONTINUITY_INDEPENDENT_MODE,
            **globals_extra,
        },
        "materials": {
            "pool": [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
        },
        "shots": shots,
    }
    state = st.parse_control_desk_state(payload)
    original = models.missing_required_components
    models.missing_required_components = lambda selection, mode: []
    try:
        prompt, _ = graph.build_control_desk_graph(state)
    finally:
        models.missing_required_components = original
    return prompt


def _generator_inputs(prompt, index):
    for node_id, node in prompt.items():
        if node_id.endswith(f"shot{index}_generator"):
            return node["inputs"]
    raise AssertionError(f"展开图里没有 shot{index}_generator")


def test_graph_writes_effective_second_pass_with_shot_overrides():
    w, h = st.resolve_h3_dimensions("16:9 横屏", "480p")
    expected_w, expected_h = sp.target_canvas_from_megapixels(w, h, 2.0)
    prompt = _build_prompt(
        {"second_pass_mode": "upscale", "second_pass": {"megapixels": 2.0, "steps": 3, "denoise": 0.2}},
        [
            {"production": {"second_pass_mode": "refine"}},
            {"production": {"second_pass_mode": "off"}},
        ],
    )
    first = json.loads(_generator_inputs(prompt, 1)["second_pass"])
    second = json.loads(_generator_inputs(prompt, 2)["second_pass"])
    third = json.loads(_generator_inputs(prompt, 3)["second_pass"])
    assert first["mode"] == "upscale"
    assert (first["target_width"], first["target_height"]) == (expected_w, expected_h)
    assert first["shot_index"] == 1 and first["megapixels"] == 2.0
    assert second["mode"] == "refine" and second["shot_index"] == 2
    assert third["mode"] == "off" and third["shot_index"] == 3


def test_graph_default_second_pass_is_off():
    prompt = _build_prompt({}, [])
    data = json.loads(_generator_inputs(prompt, 1)["second_pass"])
    assert data["mode"] == "off"
    assert data["skip_fl2v"] is True
    assert data["keep_loaded"] is False


if __name__ == "__main__":
    import sys

    for name, func in sorted(vars().items()):
        if name.startswith("test_") and callable(func):
            func()
    print("second_pass tests ok")
    sys.exit(0)
