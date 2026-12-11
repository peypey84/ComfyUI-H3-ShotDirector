"""导演包：导出 → 导入的往返一致性。

本轮新增的字段（分行提示词、运镜焦点、素材微调、段间引导参数、声音模式、
台词与画面可见文字、视觉保留四档）必须**逐字段**跟着包走：导出时写进去，
导入时映射回 state，否则「把项目发给同事」这件事就只传了一半。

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


# --------------------------------------------------------------------------- #
# 台词、画面可见文字、视觉保留
# --------------------------------------------------------------------------- #
def _dialogue_state() -> dict:
    """一镜带台词、画面可见文字、视觉保留覆盖（跨机往返的夹具）。"""

    relative = _make_input_file()
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "短片"},
        "globals": {"prompt_text": "统一画风", "duration_seconds": 5},
        "materials": {
            "pool": [
                {"id": "m1", "kind": "image", "filename": relative, "alias": "@主角"},
            ]
        },
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "Ref2VA",
                "prompt_rows": [{"start": 0.0, "end": 5.0, "text": "开场"}],
                "subjects": [
                    {
                        "id": "s1",
                        "name": "女主角",
                        "category": "people_animals_objects",
                        "description": "戴墨镜",
                        "pool_ids": ["m1"],
                        "retention": "fully_preserved",
                    }
                ],
                "dialogue": {
                    "enabled": True,
                    "language": "Chinese",
                    "lip_sync": "自然同步（推荐）",
                    "continuity": "continues seamlessly across the cut",
                    "speakers": [
                        {
                            "name": "女主角",
                            "subject": "女主角",
                            "voice": "自动匹配角色",
                            "emotion": "自然",
                            "accent": "",
                            "lines": [
                                {"start": 0.0, "end": 2.5, "text": "你终于来了。", "kind": "dialogue"},
                                {"start": 2.5, "end": 4.0, "text": "外面下雨了。", "kind": "narration"},
                            ],
                        }
                    ],
                },
                "visible_text": [
                    {
                        "start": 0.0,
                        "end": 5.0,
                        "text": "营业中",
                        "context": "A red neon sign above the doorway",
                    }
                ],
                "visual_markers": {"m1": "fully_preserved"},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
                "continuity": {"mode": "独立分镜"},
            }
        ],
    }


def test_round_trip_keeps_the_dialogue():
    """台词块逐字段跟着包走：类型、时间、绑的主体都不能丢。"""

    state = st.parse_control_desk_state(_dialogue_state())
    payload, report = pack.export_pack(state, "短片")
    assert report["ok"], report
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["dialogue"] == state["shots"][0]["dialogue"]


def test_round_trip_keeps_the_visible_text():
    """画面可见文字逐字段跟着包走（原文不翻译、英文描述一起带走）。"""

    state = st.parse_control_desk_state(_dialogue_state())
    payload, _report = pack.export_pack(state, "短片")
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["visible_text"] == state["shots"][0]["visible_text"]


def test_round_trip_keeps_the_visual_markers():
    """视觉保留四档按素材池 id 存：往返后键仍是本机素材池 id。"""

    state = st.parse_control_desk_state(_dialogue_state())
    payload, _report = pack.export_pack(state, "短片")
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["visual_markers"] == {"m1": "fully_preserved"}


def test_round_trip_keeps_the_subject_retention():
    """主体自带的视觉保留四档也要跟着包走。"""

    state = st.parse_control_desk_state(_dialogue_state())
    payload, _report = pack.export_pack(state, "短片")
    merged, _import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["subjects"][0]["retention"] == "fully_preserved"


def test_exported_group_carries_the_dialogue_fields():
    """包里的 group.json 必须带上这几个字段（说话人绑的是主体名，不是编号）。"""

    import io
    import json
    import zipfile

    state = st.parse_control_desk_state(_dialogue_state())
    payload, _report = pack.export_pack(state, "短片")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        group = json.loads(archive.read("asset_groups/01/group.json").decode("utf-8"))
    assert group["dialogue"]["speakers"][0]["subject"] == "女主角"
    assert group["dialogue"]["speakers"][0]["lines"][0] == {
        "start": 0.0,
        "end": 2.5,
        "text": "你终于来了。",
        "kind": "dialogue",
    }
    assert group["visible_text"][0]["text"] == "营业中"
    assert group["visual_markers"] == {"m1": "fully_preserved"}
    assert group["subjects"][0]["retention"] == "fully_preserved"


def test_import_keeps_the_dialogue_when_the_subject_is_unknown():
    """跨机：主体名在目标机认不到 → 导入不报错，台词仍在，主体降级、名称保留。"""

    payload = _export(_dialogue_state())

    def rename_subject(group: dict) -> dict:
        # 目标机上的主体换了名字：包里说话人绑的还是旧名字。
        group["subjects"][0]["name"] = "女主角乙"
        return group

    payload = _rewrite_group(payload, 1, rename_subject)
    merged, import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    speaker = merged["shots"][0]["dialogue"]["speakers"][0]
    assert speaker["subject"] == ""
    assert speaker["name"] == "女主角"
    assert [line["text"] for line in speaker["lines"]] == ["你终于来了。", "外面下雨了。"]
    # 认不到主体只是降级，不阻断导入：报告里记一条。
    assert any("找不到同名主体" in text for text in import_report["skipped"]), import_report["skipped"]


def test_import_rejects_a_dialogue_line_out_of_the_shot():
    """台词时间越界＝用户填错了：直接报错，不能悄悄改成合法值。"""

    payload = _export(_dialogue_state())

    def stretch(group: dict) -> dict:
        group["dialogue"]["speakers"][0]["lines"][0]["end"] = 8.0
        return group

    payload = _rewrite_group(payload, 1, stretch)
    try:
        pack.import_pack(payload, state=None, overwrite_globals=True)
    except ValueError as exc:
        assert "超出本镜时长" in str(exc), exc
        return
    raise AssertionError("台词时间越界必须报错，不能悄悄改成合法值")


def test_old_pack_without_the_dialogue_imports_cleanly():
    """老包没有这三个字段：零迁移、不报错。"""

    payload = _export(_dialogue_state())

    def strip(group: dict) -> dict:
        for key in ("dialogue", "visible_text", "visual_markers"):
            group.pop(key, None)
        return group

    payload = _rewrite_group(payload, 1, strip)
    merged, import_report = pack.import_pack(payload, state=None, overwrite_globals=True)
    shot = merged["shots"][0]
    assert shot["dialogue"]["enabled"] is False
    assert shot["dialogue"]["speakers"] == []
    assert shot["visible_text"] == []
    assert shot["visual_markers"] == {}
    assert import_report["ok"] is True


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


# --------------------------------------------------------------------------- #
# 本轮补齐的往返项：宫格、额外导演要求、逐镜生成参数、首尾帧实体、判重、时间轴
# --------------------------------------------------------------------------- #
def _rich_state() -> dict:
    """一镜首帧 + 9 宫格 + 额外导演要求 + 逐镜 20 步 / 固定种子 / 720p。"""

    relative = _make_input_file()
    return {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "短片"},
        "globals": {"duration_seconds": 5, "resolution": "480p", "steps": 12},
        "materials": {
            "pool": [
                {"id": "m1", "kind": "image", "filename": relative, "alias": "首帧图"},
            ]
        },
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "I2VA",
                "prompt_text": "推门走进来",
                "director_draft": "推门走进来，停在门口",
                "continuity": {"mode": "独立分镜"},
                "camera": {
                    "n_grid": "9宫格",
                    "grid_order": "自定义顺序（写入自由提示词）",
                },
                "advanced_supplement": "片尾字幕用宋体",
                "production": {
                    "steps": 20,
                    "seed": 20261202,
                    "resolution": "720p",
                    "aspect_ratio": "9:16 竖屏",
                    "scheduler": "稳定对照",
                    "reference_quality": "max",
                },
                "assets": {"first_frame": {"pool_id": "m1", "enabled": True}},
            }
        ],
    }


def test_round_trip_keeps_the_grid_settings():
    """N 宫格与宫格顺序属于「镜头设定」，往返必须一致。"""

    merged, _report = pack.import_pack(
        _export(_rich_state()), state=None, overwrite_globals=True
    )
    camera = merged["shots"][0]["camera"]
    assert camera["n_grid"] == "9宫格"
    assert camera["grid_order"] == "自定义顺序（写入自由提示词）"


def test_round_trip_keeps_the_advanced_supplement():
    merged, _report = pack.import_pack(
        _export(_rich_state()), state=None, overwrite_globals=True
    )
    assert merged["shots"][0]["advanced_supplement"] == "片尾字幕用宋体"


def test_round_trip_keeps_the_per_shot_production_overrides():
    """逐镜覆盖的生成参数：步数 / 种子 / 分辨率 / 画幅 / 策略全要跟着走。"""

    merged, _report = pack.import_pack(
        _export(_rich_state()), state=None, overwrite_globals=True
    )
    production = merged["shots"][0]["production"]
    assert production["steps"] == 20
    assert production["seed"] == 20261202
    assert production["resolution"] == "720p"
    assert production["aspect_ratio"] == "9:16 竖屏"
    assert production["scheduler"] == "稳定对照"
    assert production["reference_quality"] == "max"


def test_round_trip_keeps_the_first_frame_entity():
    """首帧图片实体要真的进包：只有文件名的包导进来生成前会被拦下。"""

    import io
    import zipfile

    payload = _export(_rich_state())
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = set(archive.namelist())
    assert "asset_groups/01/FirstFrame.png" in names

    merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    slot = merged["shots"][0]["assets"]["first_frame"]
    assert slot["enabled"] is True
    assert slot["pool_id"], "首帧要绑到本机素材池上"
    assert report["missing"] == []


def test_invalid_production_values_are_skipped_not_fatal():
    """某一项生成参数写歪只丢这一项，不能让整包导入失败。"""

    payload = _rewrite_group(
        _export(_rich_state()),
        1,
        lambda group: {**group, "production": {**group["production"], "scheduler": "不存在的策略"}},
    )
    merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"], "整包不该因为一项参数写歪就导不进来"
    production = merged["shots"][0]["production"]
    assert production["scheduler"] is None, "非法值要丢掉，回落跟随全局"
    assert production["steps"] == 20, "别的项不受牵连"
    assert any("scheduler" in item for item in report["skipped"]), report["skipped"]


def test_import_keeps_local_globals_unless_asked_to_overwrite():
    """不勾「覆盖全局」时，分辨率等全局参数保持本机原样。"""

    base = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "globals": {"resolution": "1080p", "steps": 8},
            "shots": [{"id": "shot-1", "title": "本机镜头", "mode": "T2VA"}],
        }
    )
    _merged, report = pack.import_pack(
        _export(_rich_state()), state=base, overwrite_globals=False
    )
    assert report["globals_kept"] is True


def test_overwrite_globals_lands_the_pack_values():
    base = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "globals": {"resolution": "1080p", "steps": 8},
            "shots": [{"id": "shot-1", "title": "本机镜头", "mode": "T2VA"}],
        }
    )
    merged, report = pack.import_pack(
        _export(_rich_state()), state=base, overwrite_globals=True
    )
    assert report["globals_kept"] is False
    assert merged["globals"]["resolution"] == "480p"


def test_reimport_updates_instead_of_appending():
    """同一个包导入两次：第二次按更新处理，不追加重复镜头。"""

    payload = _export(_rich_state())
    base = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "shots": [
                {
                    "id": "shot-1",
                    "title": "我自己的镜头",
                    "mode": "T2VA",
                    "prompt_text": "我自己写的",
                    "director_draft": "我自己写的",
                }
            ],
        }
    )
    first, first_report = pack.import_pack(payload, state=base, overwrite_globals=False)
    assert first_report["added_shots"] == 1
    assert len(first["shots"]) == 2

    again, again_report = pack.import_pack(payload, state=first, overwrite_globals=False)
    assert len(again["shots"]) == 2, "同一个包再导一次不该多出一个镜头"
    assert again_report["added_shots"] == 0
    assert again_report["updated_shots"] == 1


def test_own_timeline_only_pack_keeps_the_project_name():
    """只有 timeline.json 的自产包：走自己的清单分支，项目名不能丢。

    以前这种包会被当成第三方 v5 时间轴：项目名变成「第三方时间轴」，
    每镜提示词与素材全空，报告却写「导入成功」。
    """

    import io
    import json
    import zipfile

    timeline = {
        "schema": pack.TIMELINE_SCHEMA,
        "project": {"name": "短片"},
        "shots": [
            {
                "index": 1,
                "id": "shot-1",
                "title": "镜头1",
                "mode": "T2VA",
                "duration_seconds": 5,
                "start": 0,
                "length": 120,
            }
        ],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("timeline.json", json.dumps(timeline, ensure_ascii=False))

    merged, report = pack.import_pack(buffer.getvalue(), state=None, overwrite_globals=False)
    assert report["project"] == "短片"
    assert report["format"] == pack.TIMELINE_SCHEMA
    assert len(merged["shots"]) == 1, "清单里的镜头要建出来"
    assert merged["shots"][0]["mode"] == "T2VA"
    assert any("只有镜头清单" in item for item in report["dropped_sections"]), report["dropped_sections"]


def test_inline_block_end_before_start_is_clamped():
    """内联块时间只是参考：end < start 夹平即可，不拦导入。"""

    payload = _rewrite_group(
        _export(_state()),
        1,
        lambda group: {
            **group,
            "inline_blocks": [
                {
                    "id": "d1",
                    "kind": "dialogue",
                    "speaker": "女主角",
                    "kind_line": "dialogue",
                    "language": "Chinese",
                    "start": 3.0,
                    "end": 1.0,
                    "text": "",
                }
            ],
        },
    )
    merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    block = merged["shots"][0]["inline_blocks"][0]
    assert block["end"] >= block["start"], "结束时间不能早于开始时间"
    assert any("结束时间早于开始时间" in item for item in report["skipped"]), report["skipped"]


# --------------------------------------------------------------------------- #
# 续镜基准：本镜承接上一镜的哪一个 Take
# --------------------------------------------------------------------------- #
def test_export_carries_prev_output_as_filename_and_take_only():
    """续镜基准只带文件名与 Take 号，**不带本机路径**。

    路径跨机器必然失效（接收方的 output 目录结构不同），带过去只会让
    导入端以为找到了、实际指向一个不存在的文件。
    """

    import io
    import json
    import zipfile

    state = _state()
    state["shots"][0]["continuity"] = {
        "mode": "独立分镜",
        "prev_output": {
            "filename": "SH0001_Take2_8.0s_20step_00001_.mp4",
            "path": "H3ShotDirector/短片/SH0001_Take2_8.0s_20step_00001_.mp4",
            "take": 2,
        },
    }
    payload = _export(state)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        group = json.loads(archive.read("asset_groups/01/group.json").decode("utf-8"))
    assert group["continuity"]["prev_output"] == {
        "filename": "SH0001_Take2_8.0s_20step_00001_.mp4",
        "take": 2,
    }, group["continuity"].get("prev_output")


def test_import_clears_prev_output_when_the_take_is_missing_locally():
    """包里指定的 Take 在本机认不回：清空并记 skipped，退回「自动（最新）」。

    不能让用户以为「我选了 Take2」，实际接的却是别的片子。
    """

    payload = _rewrite_group(
        _export(_state()),
        1,
        lambda group: {
            **group,
            "continuity": {
                **group.get("continuity", {}),
                "prev_output": {"filename": "SH9999_Take9_不存在.mp4", "take": 9},
            },
        },
    )
    merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][0]["continuity"]["prev_output"] is None
    assert any("续镜基准" in item for item in report["skipped"]), report["skipped"]


def _import_into_named_project(name: str) -> tuple[dict, dict]:
    """把「短片」的包导入到一个**已经命名成别的名字**的项目里。"""

    state = st.parse_control_desk_state(_state())
    payload, export_report = pack.export_pack(state, "短片")
    assert export_report["ok"], export_report
    base = st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": name},
            "shots": [{"id": "shot-1", "title": "我的镜头", "prompt_text": "我自己写的"}],
        }
    )
    merged, import_report = pack.import_pack(payload, state=base, overwrite_globals=True)
    return merged, import_report


def test_import_copies_materials_into_the_current_project():
    """素材库按项目隔离：包里的素材必须复制进**当前项目**文件夹。

    以前按包里的项目名落盘：文件写进了 input，却挂在另一个项目名下，
    工作台的素材库里一条都看不到（看起来就像"没有复制到项目文件夹"）。
    """

    merged, report = _import_into_named_project("我的新片")
    assert merged["project"]["name"] == "我的新片", "导入不该改掉当前项目名"
    assert report["material_project"] == "我的新片"
    assert report["material_project_adopted"] is False
    assert "我的新片" in report["material_note"], "报告里没说清素材落到哪个项目"
    filenames = [str(entry["filename"]) for entry in merged["materials"]["pool"]]
    assert filenames, "导入后素材池是空的"
    for relative in filenames:
        assert relative.startswith("H3ShotDirector/我的新片/"), f"素材没落进当前项目：{relative}"
        target = os.path.join(materials.input_root(), *relative.split("/"))
        assert os.path.isfile(target), f"素材实体没写进磁盘：{target}"


def test_import_into_unnamed_project_adopts_the_pack_name():
    """空壳状态下导入：项目名跟包走，状态 / 目录 / 素材库指向同一个文件夹。"""

    state = st.parse_control_desk_state(_state())
    payload, export_report = pack.export_pack(state, "短片")
    assert export_report["ok"], export_report
    merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["project"]["name"] == "短片", "空壳项目导入后应该采用包里的项目名"
    assert report["material_project_adopted"] is True
    assert "短片" in report["material_note"], "采用了包名却没在报告里说明"
    for entry in merged["materials"]["pool"]:
        assert str(entry["filename"]).startswith("H3ShotDirector/短片/")
