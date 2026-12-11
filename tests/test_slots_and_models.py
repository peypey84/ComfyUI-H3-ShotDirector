"""每镜素材开启上限（图片 9 / 视频 3 / 声音 3）与模型默认选择。"""

from __future__ import annotations

from h3_shot_director import control_desk_models as models
from h3_shot_director import control_desk_state as st


def _pool(count: int) -> list[dict]:
    return [
        {
            "id": f"m{index + 1}",
            "kind": "image",
            "filename": f"H3ShotDirector/短片/图{index + 1}.png",
            "alias": f"@图{index + 1}",
        }
        for index in range(count)
    ]


def _state_with_images(enabled: int) -> dict:
    slots = [
        {"pool_id": f"m{index + 1}", "enabled": True} for index in range(enabled)
    ]
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "materials": {"pool": _pool(max(enabled, 1))},
        "shots": [
            {
                "id": "shot-1",
                "mode": "Ref2VA",
                "prompt_text": "开场",
                "assets": {"images": slots},
            }
        ],
    }


def test_nine_images_are_allowed():
    state = st.parse_control_desk_state(_state_with_images(9))
    assert len(state["shots"][0]["assets"]["images"]) == 9


def test_ten_images_raise():
    try:
        st.parse_control_desk_state(_state_with_images(10))
    except ValueError as error:
        assert "9" in str(error)
    else:  # pragma: no cover
        raise AssertionError("超过 9 张参考图必须报错")


def test_video_and_audio_limits():
    for group, limit, count in (("videos", 3, 4), ("audios", 3, 4)):
        pool = [
            {
                "id": f"m{index + 1}",
                "kind": "video" if group == "videos" else "audio",
                "filename": f"H3ShotDirector/短片/素材{index + 1}.bin",
                "alias": f"@素材{index + 1}",
            }
            for index in range(count)
        ]
        payload = {
            "schema": st.CONTROL_DESK_SCHEMA,
            "materials": {"pool": pool},
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "Ref2VA",
                    "prompt_text": "开场",
                    "assets": {group: [{"pool_id": f"m{index + 1}", "enabled": True} for index in range(count)]},
                }
            ],
        }
        try:
            st.parse_control_desk_state(payload)
        except ValueError as error:
            assert str(limit) in str(error)
        else:  # pragma: no cover
            raise AssertionError(f"{group} 超过 {limit} 个必须报错")


def test_required_components_list_covers_five():
    assert set(models.REQUIRED_COMPONENTS) == {
        "main_ref2va",
        "main_fl2va",
        "language",
        "vision",
        "audio",
    }


def test_reference_numbering_follows_enable_order():
    """编号按**开启顺序**紧凑排，不是按槽位下标。

    槽位数组中间留空位时（旧项目、导演包导入、手工改过的状态），
    按下标编号会算出「第一张图是 <Picture 2>」这种编号：
    建图时 picture_1 没接东西，官方节点会判「图片参考必须连续接入」。
    """

    pool = {
        "m1": {"id": "m1", "kind": "image", "filename": "a.png", "alias": "a"},
        "m2": {"id": "m2", "kind": "image", "filename": "b.png", "alias": "b"},
    }
    shot = {
        "assets": {
            "images": [
                {"pool_id": "", "enabled": False},
                {"pool_id": "m1", "enabled": True},
                {"pool_id": "", "enabled": False},
                {"pool_id": "m2", "enabled": True},
            ]
        },
        "usage": {"character": [], "background": []},
        "usage_tweaks": {},
    }
    references = st._collect_references(shot, pool)
    assert [item["slot"] for item in references["images"]] == [1, 2]
    assert [item["pool_id"] for item in references["images"]] == ["m1", "m2"]


def test_lora_is_not_required():
    """Turbo 权重默认不挂，缺了不拦。"""

    assert "lora_ref2va" not in models.REQUIRED_COMPONENTS
    assert "lora_fl2va" not in models.REQUIRED_COMPONENTS


def test_missing_component_is_reported():
    """选了但文件不在磁盘上 → 报缺。"""

    missing = models.missing_required_components(
        {
            "main_ref2va": "根本不存在的模型.safetensors",
            "main_fl2va": "根本不存在的模型.safetensors",
            "language": "根本不存在的模型.safetensors",
            "vision": "根本不存在的模型.safetensors",
            "audio": "根本不存在的模型.safetensors",
        },
        "Ref2VA",
    )
    keys = {item["key"] for item in missing}
    assert keys == set(models.REQUIRED_COMPONENTS)
    assert all(item["reason"] == "文件不在磁盘上" for item in missing)


def test_component_defaults_are_filled_when_nothing_chosen():
    """没选的按内核默认权重补上——内核本来就是这么兜底的。"""

    missing = models.missing_required_components({}, "Ref2VA")
    for item in missing:
        assert item["filename"], f"{item['key']} 应该落到内核默认权重上"


def test_the_turbo_weights_are_split_by_family():
    """Turbo 权重按家族分流：多参只认 ref2v，其余四模式只认 fl2v。

    两个家族的权重都躺在 models/loras 里：判定一放宽，多参的下拉里就会排出
    fl2va 那份 —— 选中后按家族分流，多参镜会报「不支持本镜的多参模式」。
    """

    import tempfile
    from pathlib import Path

    fl2va_file = "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"
    ref2va_file = "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        loras = root / "loras"
        loras.mkdir(parents=True)
        (loras / fl2va_file).write_bytes(b"\x00")
        (loras / ref2va_file).write_bytes(b"\x00")
        original = models._model_root
        models._model_root = lambda: root
        try:
            folders = models.scan_model_folders()
        finally:
            models._model_root = original
    scanned = folders["folders"]
    ref = {item["name"]: item for item in scanned["lora_ref2va"]["candidates"]}
    fl2 = {item["name"]: item for item in scanned["lora_fl2va"]["candidates"]}
    assert ref[ref2va_file]["compatible"] is True, "多参下拉里没有 ref2va 那份"
    assert ref[fl2va_file]["compatible"] is False, "多参下拉里混进了 fl2va 那份"
    assert fl2[fl2va_file]["compatible"] is True, "fl2va 下拉里没有 fl2va 那份"
    assert fl2[ref2va_file]["compatible"] is False, "fl2va 下拉里混进了 ref2va 那份"
    assert ref[ref2va_file]["step_cap"] == 4, "ref2va Turbo 的步数上限认错了"
    assert fl2[fl2va_file]["step_cap"] == 8, "fl2va Turbo 的步数上限认错了"
    assert ref[fl2va_file]["family"] == "fl2va", "文件名里的家族认错了"


def test_four_steps_is_selectable_but_still_clamped_by_lora_cap():
    """4 步进了枚举，但「按权重上限静默下压」的行为必须保留。"""

    import re
    from pathlib import Path

    assert 4 in st.STEPS, "4 步不在步数枚举里：4 步 Turbo 权重没法直接选 4"
    assert tuple(sorted(st.STEPS)) == st.STEPS, "步数枚举没有按从小到大排"
    # 前后端枚举必须同一份：后端加了 4、前端没加，界面照旧选不到。
    source = (
        Path(__file__).resolve().parent.parent
        / "custom_nodes"
        / "h3_shot_director"
        / "web"
        / "h3sd_common.js"
    ).read_text(encoding="utf-8")
    match = re.search(r"export const STEPS = \[([^\]]+)\]", source)
    assert match, "前端 h3sd_common.js 里找不到 STEPS"
    front = [int(item) for item in match.group(1).split(",") if item.strip()]
    assert tuple(front) == tuple(st.STEPS), f"前后端步数枚举不一致：{front} != {st.STEPS}"

    # 下压：挂了 4 步权重，选 12 也按 4 跑；不挂权重时原样返回。
    four = "minimax_h3_ref2v_turbo_fusion_4step_v1.0_pruned_comfyui.safetensors"
    assert st.effective_steps_for(12, four) == 4, "4 步权重的静默下压被改掉了"
    assert st.effective_steps_for(4, four) == 4
    assert st.effective_steps_for(12, "") == 12, "不挂权重时不该改步数"
