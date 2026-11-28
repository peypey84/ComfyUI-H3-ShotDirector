"""导演包：导出 → 导入的往返一致性。

本轮新增的字段（分行提示词、运镜焦点、素材微调、段间引导参数、声音模式）
必须**逐字段**跟着包走：导出时写进去，导入时映射回 state，
否则「把项目发给同事」这件事就只传了一半。

「镜头模式 × 衔接方式」的冲突也按同一套口径处理：导出端拦下，
导入端放行并把冲突逐条写进报告，导入**不改写**镜头模式（模式优先）。
"""

from __future__ import annotations

import os

from h3_shot_director import control_desk_director_pack as pack
from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_state as st


def _make_input_file() -> str:
    """在 input 目录里放一张图，返回相对路径。"""

    relative = "H3ShotDirector/短片/主角.png"
    target = os.path.join(materials.input_root(), *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
    return relative


def _state() -> dict:
    relative = _make_input_file()
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "短片"},
        "globals": {
            "prompt_text": "统一画风",
            "audio_mode": "source",
            "duration_seconds": 5,
        },
        "materials": {
            "pool": [
                {
                    "id": "m1",
                    "kind": "image",
                    "filename": relative,
                    "alias": "@主角",
                }
            ]
        },
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "Ref2VA",
                "prompt_rows": [
                    {"start": 0.0, "end": 2.5, "text": "开场全景"},
                    {"start": 2.5, "end": 5.0, "text": "切到近景"},
                ],
                "camera": {
                    "movement_focus": "焦点落在眼睛",
                    "shot_size": "特写",
                    "movement": "Arc Shot",
                    "speed": "at slow speed",
                    "motion_strength": "with small amplitude",
                },
                "subjects": [
                    {
                        "id": "s1",
                        "name": "女主角",
                        "category": "people_animals_objects",
                        "description": "戴墨镜",
                        "pool_ids": ["m1"],
                    }
                ],
                "production": {"audio_mode": "mute"},
                "continuity": {
                    # 首镜没有上一镜可承接：这里用「独立分镜」，
                    # 续镜档放在第二镜上测（见下）。
                    "mode": "独立分镜",
                },
                "assets": {
                    "images": [{"pool_id": "m1", "enabled": True}],
                },
            },
            {
                "id": "shot-2",
                "title": "镜头2",
                # 高级多参续镜只允许多参模式。模式优先语义下系统**不再自动改写**镜头模式，
                # 与档位不相容就是冲突 → 所以这里显式写多参，夹具本身不带冲突。
                # 多参模式必须至少有一个已启用的参考素材（见下面的 assets）。
                "mode": "Ref2VA",
                "prompt_text": "第二镜",
                "continuity": {
                    "mode": "高级多参续镜",
                    "context_frames": 39,
                    "context_mode": "continue",
                    "context_redraw": 0.25,
                    "keep_tail": False,
                },
                # 与第一镜共用同一份素材：导入后素材池里应该**只有一条**。
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
        ],
    }


def _round_trip() -> tuple[dict, dict]:
    state = st.parse_control_desk_state(_state())
    payload, report = pack.export_pack(state, "短片")
    assert report["ok"], report
    merged, import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    return merged, import_report


def test_round_trip_keeps_prompt_rows():
    merged, _report = _round_trip()
    rows = merged["shots"][0]["prompt_rows"]
    assert len(rows) == 2
    assert rows[0]["text"] == "开场全景"
    assert rows[1]["text"] == "切到近景"


def test_round_trip_keeps_camera_focus():
    merged, _report = _round_trip()
    assert merged["shots"][0]["camera"]["movement_focus"] == "焦点落在眼睛"


def test_round_trip_keeps_camera_params():
    """镜头设定五个参数都要跟着导演包往返。"""

    merged, _report = _round_trip()
    camera = merged["shots"][0]["camera"]
    assert camera["shot_size"] == "特写"
    assert camera["movement"] == "Arc Shot"
    assert camera["speed"] == "at slow speed"
    assert camera["motion_strength"] == "with small amplitude"
    assert camera["movement_focus"] == "焦点落在眼睛"


def test_round_trip_keeps_subjects():
    merged, _report = _round_trip()
    subjects = merged["shots"][0]["subjects"]
    assert len(subjects) == 1
    assert subjects[0]["name"] == "女主角"
    assert subjects[0]["category"] == "people_animals_objects"
    assert subjects[0]["description"] == "戴墨镜"
    # 绑定的素材 id 要指向本机素材池里真实存在的那一份。
    pool_ids = {entry["id"] for entry in merged["materials"]["pool"]}
    assert len(subjects[0]["pool_ids"]) == 1
    assert subjects[0]["pool_ids"][0] in pool_ids


def test_round_trip_keeps_continuity_parameters():
    merged, _report = _round_trip()
    continuity = merged["shots"][1]["continuity"]
    assert continuity["mode"] == "高级多参续镜"
    assert continuity["context_frames"] == 39
    assert continuity["context_mode"] == "continue"
    assert continuity["context_redraw"] == 0.25
    assert continuity["keep_tail"] is False
    # 「引用上段」开关已取消：恒为真，硬切由「独立分镜」表达。
    assert continuity["reference_prev"] is True


def test_round_trip_keeps_shot_audio_mode():
    merged, _report = _round_trip()
    assert merged["shots"][0]["production"]["audio_mode"] == "mute"


def test_round_trip_keeps_global_audio_mode():
    merged, _report = _round_trip()
    assert merged["globals"]["audio_mode"] == "source"


def test_round_trip_keeps_source_audio_selection():
    """「原声轨来自」的新值域（video:N / audio:N）要原样往返。"""

    state = st.parse_control_desk_state(_state())
    state["shots"][0]["sound"]["source_audio"] = "video:2"
    payload, report = pack.export_pack(state, "短片")
    assert report["ok"], report
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["sound"]["source_audio"] == "video:2"


def test_export_keeps_follow_global_as_follow():
    """``audio_mode = null`` 是「跟随全局」：导出写成空串，导入后仍是 null。"""

    import io
    import json
    import zipfile

    state = st.parse_control_desk_state(_state())
    state["shots"][0]["production"]["audio_mode"] = None
    payload, report = pack.export_pack(state, "短片")
    assert report["ok"], report
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        group = json.loads(archive.read("asset_groups/01/group.json").decode("utf-8"))
    assert group["audio_mode"] == ""
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["production"]["audio_mode"] is None


def test_round_trip_keeps_the_material_in_the_pool():
    merged, _report = _round_trip()
    pool = merged["materials"]["pool"]
    assert len(pool) == 1
    # 别名在状态里不带 ``@``（内核用的时候才补），往返后要原样保持。
    assert pool[0]["alias"] == "主角"


def test_exported_group_carries_the_new_fields():
    state = st.parse_control_desk_state(_state())
    payload, _report = pack.export_pack(state, "短片")
    import io
    import json
    import zipfile

    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        group = json.loads(archive.read("asset_groups/01/group.json").decode("utf-8"))
        second = json.loads(archive.read("asset_groups/02/group.json").decode("utf-8"))
    assert len(group["prompt_rows"]) == 2
    assert group["camera"]["movement_focus"] == "焦点落在眼睛"
    assert group["subjects"]
    assert group["subjects"][0]["name"] == "女主角"
    assert group["audio_mode"] == "mute"
    # 续镜档与上下文参数在第二镜上。
    assert second["continuity"]["mode"] == "高级多参续镜"
    assert second["continuity"]["context_frames"] == 39


def _export(state: dict) -> bytes:
    parsed = st.parse_control_desk_state(state)
    payload, report = pack.export_pack(parsed, "短片")
    assert report["ok"], report
    return payload


def _rewrite_manifest(payload: bytes, mutate) -> bytes:
    """把包里的 pack.json 改一改再打包（用来造"缺字段"的包）。"""
    import io
    import json
    import zipfile

    source = io.BytesIO(payload)
    target = io.BytesIO()
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "pack.json":
                data = json.dumps(mutate(json.loads(data.decode("utf-8"))), ensure_ascii=False).encode("utf-8")
            dst.writestr(info.filename, data)
    return target.getvalue()


def _rewrite_group(payload: bytes, index: int, mutate) -> bytes:
    """把包里的第 index 镜的 group.json 改一改再打包（用来造"带冲突"的包）。"""
    import io
    import json
    import zipfile

    target_name = f"asset_groups/{index:02d}/group.json"
    source = io.BytesIO(payload)
    target = io.BytesIO()
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == target_name:
                data = json.dumps(mutate(json.loads(data.decode("utf-8"))), ensure_ascii=False).encode("utf-8")
            dst.writestr(info.filename, data)
    return target.getvalue()


def test_global_continuity_mode_travels_with_the_pack():
    """全局衔接方式必须随包落位。

    以前它不落位 →「跟随全局」的镜头到了接收端会落到接收方自己的全局档，
    镜头模式随即被静默改写，而且不报任何错（验收记录 §24.7）。
    """
    state = _state()
    state["globals"]["continuity_mode"] = "多参续镜"
    payload = _export(state)
    merged, _report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["globals"]["continuity_mode"] == "多参续镜"


def test_global_context_parameters_travel_with_the_pack():
    """全局段间引导参数也必须随包落位。"""
    state = _state()
    state["globals"]["context_frames"] = 39
    state["globals"]["context_mode"] = "continue"
    state["globals"]["context_redraw"] = 0.25
    state["globals"]["keep_tail"] = False
    payload = _export(state)
    merged, _report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["globals"]["context_frames"] == 39
    assert merged["globals"]["context_mode"] == "continue"
    assert abs(float(merged["globals"]["context_redraw"]) - 0.25) < 1e-6
    assert merged["globals"]["keep_tail"] is False


def test_global_duration_travels_with_the_pack():
    """全局时长也必须随包落位（以前会丢）。"""
    state = _state()
    state["globals"]["duration_seconds"] = 8
    payload = _export(state)
    merged, _report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["globals"]["duration_seconds"] == 8


def test_global_prompt_survives_overwrite_globals():
    """包里只有 shared_params 的全局提示词时，勾「覆盖全局」不能把它清空。

    全局提示词走独立通道（shared_params），落位在 globals_patch 里；
    后面那次 update 以前会拿 pack.json 的 prompt_text 直接覆盖成空串。
    """
    payload = _export(_state())

    def drop_prompt(manifest: dict) -> dict:
        (manifest.get("globals") or {}).pop("prompt_text", None)
        return manifest

    patched = _rewrite_manifest(payload, drop_prompt)
    merged, _report = pack.import_pack(patched, state=None, overwrite_globals=True)
    assert merged["globals"]["prompt_text"] == "统一画风"


def test_globals_without_overwrite_keep_the_local_values():
    """不勾「覆盖全局」时，全局参数保持本机原样。"""
    state = _state()
    state["globals"]["continuity_mode"] = "多参续镜"
    payload = _export(state)
    merged, report = pack.import_pack(payload, state=None, overwrite_globals=False)
    assert report["globals_kept"] is True
    # 默认全局衔接方式就是「多参续镜」，所以这里看不出差别——
    # 用一个不同的档位再验一次。
    state["globals"]["continuity_mode"] = "独立分镜"
    payload = _export(state)
    merged, _report = pack.import_pack(payload, state=None, overwrite_globals=False)
    assert merged["globals"]["continuity_mode"] == "多参续镜"


# --------------------------------------------------------------------------- #
# 冲突：导出端拦下，导入端放行并逐条报出来
# --------------------------------------------------------------------------- #
def _conflicting_state() -> dict:
    """造一个带冲突的项目：第二镜是文生，却选了「高级多参续镜」。"""

    state = _state()
    state["shots"][1]["mode"] = "T2VA"
    return state


def _export_conflicting_pack() -> bytes:
    """导出一个**相容**的包，再把第二镜的镜头模式改成文生。

    冲突必须写在包里：导入端拿到的才是真正「带冲突的导演包」。
    """

    return _rewrite_group(_export(_state()), 2, lambda group: {**group, "mode": "T2VA"})


def test_export_is_blocked_when_the_project_has_a_conflict():
    """导出前先拦冲突：冲突的包流出去，接收端才发现问题，双方返工。"""

    parsed = st.parse_control_desk_state(_conflicting_state())
    try:
        pack.export_pack(parsed, "短片")
    except ValueError as exc:
        message = str(exc)
        assert "导出已拦下" in message, f"报错要说清是导出被拦下：{message}"
        assert "镜头2" in message, f"报错要点名冲突的镜头：{message}"
        assert "T2VA" in message, f"报错要带上镜头模式：{message}"
        assert "高级多参续镜" in message, f"报错要带上生效衔接方式：{message}"
        return
    raise AssertionError("项目里有冲突时导出必须被拦下")


def test_import_allows_a_conflicting_pack_and_reports_it():
    """导入**不拦**冲突，但必须把冲突逐条写进报告。"""

    merged, report = pack.import_pack(
        _export_conflicting_pack(), state=None, overwrite_globals=True
    )
    conflicts = report["conflicts"]
    assert conflicts, "导入放行冲突时必须把冲突逐条写进报告"
    first = conflicts[0]
    assert first["index"] == 2, f"冲突要报对镜头号：{first}"
    assert first["mode"] == "T2VA", f"冲突要报对镜头模式：{first}"
    assert first["continuity"] == "高级多参续镜", f"冲突要报对生效衔接方式：{first}"
    assert first["root"] == "shot", f"冲突要报对根因（本镜自己写的档）：{first}"
    assert "独立分镜" in first["candidates"], f"独立分镜永远是可选项：{first}"
    assert merged["shots"][1]["mode"] == "T2VA", "导入不许静默改写镜头模式"


def test_import_does_not_silently_rewrite_the_mode():
    """模式优先：导入只把冲突报出来，不替用户改镜头模式。

    旧行为会把 ``mode`` 改成衔接方式锁定的值（多参），
    用户选了文生却被悄悄改掉，还没有任何提示。
    """

    merged, report = pack.import_pack(
        _export_conflicting_pack(), state=None, overwrite_globals=True
    )
    assert merged["shots"][1]["mode"] == "T2VA", "导入不许把镜头模式改写成衔接方式锁定的值"
    assert report["conflicts"], "不静默改写就要把冲突报出来"


def test_import_reports_a_conflict_whose_root_is_the_global_continuity_mode():
    """跟随全局的镜头撞上全局档：根因是 global，不是本镜。"""

    payload = {
        "project": {"name": "轻量稿"},
        "groups": [
            {
                "id": "g01",
                "title": "镜头1",
                "mode": "Ref2VA",
                "prompt": {"detailed_description": "第一镜"},
            },
            {
                "id": "g02",
                "title": "镜头2",
                "mode": "T2VA",
                "prompt": {"detailed_description": "第二镜"},
            },
        ],
    }
    _merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    conflicts = report["conflicts"]
    assert conflicts, "跟随全局的镜头撞档也要报出来"
    first = conflicts[0]
    assert first["index"] == 2, f"冲突要报对镜头号：{first}"
    assert first["mode"] == "T2VA", f"冲突要报对镜头模式：{first}"
    assert first["continuity"] == "多参续镜", f"冲突要报对生效衔接方式：{first}"
    assert first["root"] == "global", f"冲突要报对根因（跟随全局）：{first}"
    assert "独立分镜" in first["candidates"], f"独立分镜永远是可选项：{first}"
