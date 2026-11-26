"""第 25 节：「镜头模式 × 分镜衔接方式」的模式优先语义与冲突处理。

这一轮把「隐式互锁」改成「模式优先 + 冲突显式报错 + 阻断生成」：

* 镜头模式**不再**被衔接方式自动改写（谁也不替谁做决定）；
* 不相容时逐条指出，并**阻断生成**（前后端各一道）；
* 冲突是**派生状态**：不写进状态 JSON、不进导演包、不做 schema 迁移。

这里钉住四类东西：

1. 后端语义：模式不被改写、冲突被检出、生成被拦下、候选集正确、默认值；
2. 前后端一致性：前端 JS 的锁定表与首镜特判跟后端逐字一致；
3. 上传与替换：左栏与素材库共用一条上传流程，缩略图可点进素材库替换；
4. 导演包链路：导出拦截、导入放行并逐条报告冲突。
"""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path

from h3_shot_director import control_desk_director_pack as pack
from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_state as st

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


def _make_input_file() -> str:
    """在 input 目录里放一张图，返回相对路径（导出要把素材实体写进包里）。"""

    relative = "H3ShotDirector/冲突测试/主角.png"
    target = os.path.join(materials.input_root(), *relative.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
    return relative


def _shot(shot_id: str, mode: str, continuity: str = "", reference: bool = False) -> dict:
    """造一镜；reference=True＝挂一张已启用的参考图（多参模式必须有素材）。"""

    payload: dict = {"id": shot_id, "title": shot_id, "mode": mode, "prompt_text": shot_id}
    if continuity:
        payload["continuity"] = {"mode": continuity}
    if reference:
        payload["assets"] = {"images": [{"pool_id": "m1", "enabled": True}]}
    return payload


def _state(shots, globals_block=None) -> dict:
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "冲突测试"},
        "globals": {
            "duration_seconds": 5,
            "aspect_ratio": "16:9 横屏",
            "resolution": "480p",
            **(globals_block or {}),
        },
        "materials": {
            "pool": [{"id": "m1", "kind": "image", "filename": "a.png", "alias": "主角"}]
        },
        "shots": shots,
    }
    return st.parse_control_desk_state(payload)


# --------------------------------------------------------------------------- #
# 后端语义
# --------------------------------------------------------------------------- #
def test_the_shot_mode_is_never_rewritten():
    """衔接方式不再改写镜头模式：模式优先，改哪一边由用户决定。"""

    state = _state([
        _shot("shot-1", "T2VA"),
        _shot("shot-2", "T2VA", st.CONTINUITY_MULTI_REF_MODE),
    ])
    assert state["shots"][1]["mode"] == "T2VA", "镜头模式不该被衔接方式改写成 Ref2VA"


def test_reference_slots_are_still_closed_outside_ref_mode():
    """非多参模式不用参考素材：参考位仍然会被关掉（这一条没变）。"""

    state = _state([
        _shot("shot-1", "T2VA"),
        _shot("shot-2", "T2VA", st.CONTINUITY_MULTI_REF_MODE, reference=True),
    ])
    assert state["shots"][1]["assets"]["images"][0]["enabled"] is False, "非多参模式的参考位应被关掉"


def test_conflicts_carry_index_mode_root_and_candidates():
    """冲突条目要说清：哪一镜、两个值、根因在哪、可以改成哪几档。"""

    state = _state([
        _shot("shot-1", "T2VA"),
        _shot("shot-2", "T2VA", st.CONTINUITY_MULTI_REF_MODE),
    ])
    conflicts = st.continuity_conflicts(state)
    assert len(conflicts) == 1, f"应当只报一处冲突：{conflicts}"
    item = conflicts[0]
    assert item["index"] == 2
    assert item["mode"] == "T2VA"
    assert item["continuity"] == st.CONTINUITY_MULTI_REF_MODE
    assert item["root"] == "shot", "本镜自己写死了档位，根因就是本镜"
    assert st.CONTINUITY_INDEPENDENT_MODE in item["candidates"], "独立分镜对五个模式都成立，必须在候选里"


def test_global_root_is_reported_when_the_shot_follows_the_global():
    """本镜跟随全局时，根因标成「全局衔接方式」。"""

    state = _state(
        [_shot("shot-1", "T2VA"), _shot("shot-2", "T2VA")],
        globals_block={"continuity_mode": st.CONTINUITY_MULTI_REF_MODE},
    )
    conflicts = st.continuity_conflicts(state)
    assert [item["index"] for item in conflicts] == [2], f"只该报第二镜：{conflicts}"
    assert conflicts[0]["root"] == "global"


def test_first_shot_following_the_global_degrades_without_conflict():
    """首镜跟随全局续镜档时静默降级为独立分镜：不报冲突。"""

    state = _state(
        [_shot("shot-1", "T2VA"), _shot("shot-2", "T2VA")],
        globals_block={"continuity_mode": st.CONTINUITY_MULTI_REF_MODE},
    )
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["continuity_mode"] == st.CONTINUITY_INDEPENDENT_MODE, "首镜跟随全局续镜档要降级"
    assert 1 not in [item["index"] for item in st.continuity_conflicts(state)], "首镜降级后不该报冲突"


def test_first_shot_with_an_explicit_tier_is_not_degraded():
    """首镜自己写死档位时不降级：那是用户明确选的。"""

    state = _state([
        _shot("shot-1", "Ref2VA", st.CONTINUITY_MULTI_REF_MODE, reference=True),
        _shot("shot-2", "T2VA"),
    ])
    config = st.resolve_shot_config(state, state["shots"][0])
    assert config["continuity_mode"] == st.CONTINUITY_MULTI_REF_MODE, "首镜显式写死的档位不该被降级"


def test_the_plan_is_blocked_when_the_modes_conflict():
    """生成前必须拦下：消息里要写清镜头号与两个冲突值。"""

    state = _state([
        _shot("shot-1", "T2VA"),
        _shot("shot-2", "T2VA", st.CONTINUITY_MULTI_REF_MODE),
    ])
    try:
        st.resolve_control_desk_plan(state)
    except ValueError as exc:
        message = str(exc)
        assert "镜头2" in message, f"报错要说清是哪一镜：{message}"
        assert "冲突" in message, f"报错要说清是冲突：{message}"
        assert "T2VA" in message and st.CONTINUITY_MULTI_REF_MODE in message, f"两个值都要写出来：{message}"
        return
    raise AssertionError("有冲突时必须拦下生成")


def test_candidates_follow_the_lock_table():
    """候选集 = 与该镜镜头模式相容、且对该镜真的生效的档位。"""

    assert st.continuity_candidates("I2VA", 2, {}) == [
        st.CONTINUITY_FIRST_FRAME_MODE,
        st.CONTINUITY_INDEPENDENT_MODE,
    ], "首帧模式只能配首帧续镜或独立分镜"
    assert st.continuity_candidates("Ref2VA", 2, {}) == [
        st.CONTINUITY_MULTI_REF_MODE,
        st.CONTINUITY_CONTEXT_MODE,
        st.CONTINUITY_INDEPENDENT_MODE,
    ], "多参模式能配多参续镜、高级多参续镜或独立分镜"
    assert st.continuity_candidates("Ref2VA", 1, {}) == [
        st.CONTINUITY_INDEPENDENT_MODE,
    ], "首镜没有上一镜可承接，续镜档都不成立"


def test_keep_tail_defaults_to_off():
    """「保完整」默认关闭：缺省兜底值从 True 改成 False。"""

    defaults = st.default_control_desk_state()
    assert defaults["globals"]["keep_tail"] is False, "保完整的全局默认应是关闭"
    state = _state([_shot("shot-1", "T2VA")])
    assert state["shots"][0]["continuity"]["keep_tail"] is None, "逐镜缺省仍是「跟随全局」"


def test_the_global_mode_defaults_to_ref2va():
    """全局生成模式默认多参（与作者原版一致）。"""

    assert st.default_control_desk_state()["globals"]["mode"] == "Ref2VA"


# --------------------------------------------------------------------------- #
# 前后端一致性
# --------------------------------------------------------------------------- #
def test_frontend_lock_table_matches_the_backend():
    """前端 JS 的锁定表必须与后端逐字一致（两边各有一份，最容易漂移）。"""

    source = _read("h3sd_common.js")
    block = source.split("export const CONTINUITY_MODE_LOCKS = {", 1)[1].split("};", 1)[0]
    table: dict[str, list[str]] = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        key, _, rest = line.partition(":")
        values = re.findall(r'"([^"]+)"', rest)
        table[key.strip()] = values
    assert table, "没解析出前端的锁定表"
    assert set(table) == set(st.CONTINUITY_MODE_LOCKS), (
        f"锁定表的档位不一致：{set(table)} vs {set(st.CONTINUITY_MODE_LOCKS)}"
    )
    for name, allowed in st.CONTINUITY_MODE_LOCKS.items():
        assert table[name] == list(allowed), f"{name} 的锁定模式不一致：{table[name]} vs {list(allowed)}"


def test_frontend_first_shot_rule_matches_the_backend():
    """首镜跟随全局时静默降级：前端必须与后端同一条规则、同一个档位集合。"""

    source = _read("h3sd_common.js")
    assert "Number(index) === 1 && CONTINUITY_NEEDS_PREVIOUS.includes(global)" in source, (
        "前端的首镜降级规则与后端不一致"
    )
    expected = {
        "MULTI_REF_CONTINUITY_MODE": st.CONTINUITY_MULTI_REF_MODE,
        "FIRST_FRAME_CONTINUITY_MODE": st.CONTINUITY_FIRST_FRAME_MODE,
        "LAST_FRAME_CONTINUITY_MODE": st.CONTINUITY_LAST_FRAME_MODE,
        "SEGMENT_CONTEXT_MODE": st.CONTINUITY_CONTEXT_MODE,
    }
    block = source.split("export const CONTINUITY_NEEDS_PREVIOUS = [", 1)[1].split("];", 1)[0]
    names = set(re.findall(r"[A-Z_]{3,}", block))
    assert names == set(expected), f"需要上一镜的档位集合不一致：{names}"
    for name, value in expected.items():
        assert f'{name} = "{value}"' in source, f"{name} 的档位名与后端不一致"


# --------------------------------------------------------------------------- #
# 上传与替换
# --------------------------------------------------------------------------- #
def test_uploads_share_one_flow():
    """左栏与素材库共用同一条上传流程：重名去重 → 复制进项目文件夹 → 写素材池。"""

    common = _read("h3sd_common.js")
    pool = _read("h3sd_pool.js")
    main = _read("h3_shot_director.js")
    assert "export async function uploadIntoPool" in common, "缺少共用上传流程"
    assert "export function uniqueFileName" in common, "文件名去重应上移到公共层"
    assert "function uniqueFileName" not in pool, "素材库不该再留一份重名去重"
    assert "uploadIntoPool(file" in pool, "素材库上传没有走共用流程"
    assert "uploadIntoPool(file" in main, "左栏上传没有走共用流程"
    assert "uploadAsset(file" not in main, "左栏还在直接上传：会覆盖项目文件夹里的同名文件"


def test_the_thumbnail_opens_the_pool_with_a_target():
    """点缩略图进素材库换素材：参考素材行与关键帧行都要能定位到槽位。"""

    main = _read("h3_shot_director.js")
    pool = _read("h3sd_pool.js")
    assert ".h3sd-material-thumb.pick{cursor:pointer" in main, "缩略图不可点：没有手型光标"
    assert "openPoolForSlot({ kind: group, index })" in main, "参考素材行的缩略图没有定位到槽位"
    assert "openPoolForSlot({ keyframe: which })" in main, "关键帧缩略图（含空槽位）没有定位到槽位"
    assert "target = null" in pool, "素材库没有 target（替换）模式"
    assert "用于此槽位" in pool, "素材库条目没有「用于此槽位」按钮"
    assert "本次操作将替换" in pool, "替换模式没有说明要替换哪个槽位"


def test_the_reference_panel_has_an_upload_button():
    """参考素材区的「上传素材」：上传后占用该类型下一个空闲槽位。

    第 26 节把它改名为「上传素材」并搬到标题行里「素材库」的后面，
    行为不变：上传后仍然占用该类型下一个空闲槽位。
    """

    main = _read("h3_shot_director.js")
    assert "uploadReferenceMaterial" in main, "参考素材区上传没有接上"
    assert "enableMaterialSlot(current, entry)" in main, "上传后没有占用下一个空闲槽位"


# --------------------------------------------------------------------------- #
# 导演包链路
# --------------------------------------------------------------------------- #
def test_export_is_blocked_on_conflict():
    """往外送的包要在送出前拦下：冲突的包流出去，对方导入后才发现问题。"""

    state = _state([
        _shot("shot-1", "T2VA"),
        _shot("shot-2", "T2VA", st.CONTINUITY_MULTI_REF_MODE),
    ])
    try:
        pack.export_pack(state, "冲突项目")
    except ValueError as exc:
        message = str(exc)
        assert "导出已拦下" in message, f"报错要说清是导出被拦：{message}"
        assert "镜头2" in message, f"报错要逐条列出冲突镜头：{message}"
        assert "根因" in message, f"报错要说清根因：{message}"
        return
    raise AssertionError("有冲突时必须拒绝导出")


def _repack_with_mode(payload: bytes, group_name: str, mode: str) -> bytes:
    """把包里的某一镜的 mode 改成别的值（用来造一个冲突包）。"""

    source = io.BytesIO(payload)
    target = io.BytesIO()
    with zipfile.ZipFile(source) as reader, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as writer:
        for item in reader.infolist():
            data = reader.read(item.filename)
            if item.filename.endswith(group_name):
                payload_json = json.loads(data.decode("utf-8"))
                payload_json["mode"] = mode
                data = json.dumps(payload_json, ensure_ascii=False).encode("utf-8")
            writer.writestr(item, data)
    return target.getvalue()


def _conflict_pack() -> bytes:
    """造一个含冲突的导演包：先导一个相容的包，再把第二镜的 mode 改成 T2VA。"""

    relative = _make_input_file()
    payload = {
        "schema": st.CONTROL_DESK_SCHEMA,
        "project": {"name": "冲突包"},
        "globals": {"duration_seconds": 5},
        "materials": {
            "pool": [{"id": "m1", "kind": "image", "filename": relative, "alias": "@主角"}]
        },
        "shots": [
            {
                "id": "shot-1",
                "title": "镜头1",
                "mode": "Ref2VA",
                "prompt_text": "第一镜",
                "continuity": {"mode": "独立分镜"},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
            {
                "id": "shot-2",
                "title": "镜头2",
                "mode": "Ref2VA",
                "prompt_text": "第二镜",
                "continuity": {"mode": "多参续镜"},
                "assets": {"images": [{"pool_id": "m1", "enabled": True}]},
            },
        ],
    }
    state = st.parse_control_desk_state(payload)
    data, _report = pack.export_pack(state, "冲突包")
    return _repack_with_mode(data, "asset_groups/02/group.json", "T2VA")


def test_import_reports_conflicts_without_blocking():
    """往里收的包放行：导入照常完成，冲突逐条写进报告。"""

    payload = _conflict_pack()
    merged, report = pack.import_pack(payload, state=None, overwrite_globals=True)
    conflicts = report.get("conflicts") or []
    assert conflicts, "导入报告里没有冲突条目"
    item = conflicts[0]
    assert item["index"] == 2
    assert item["mode"] == "T2VA"
    assert item["continuity"] == st.CONTINUITY_MULTI_REF_MODE
    assert item["root"] == "shot"
    assert st.CONTINUITY_INDEPENDENT_MODE in item["candidates"]


def test_import_does_not_rewrite_the_mode():
    """导入端不再静默改写 mode：冲突留给用户改。"""

    payload = _conflict_pack()
    merged, _report = pack.import_pack(payload, state=None, overwrite_globals=True)
    assert merged["shots"][1]["mode"] == "T2VA", "导入端不该把 mode 静默改成 Ref2VA"


def test_the_frontend_shows_a_conflict_window_on_import():
    """导入后弹冲突处理窗口：可以逐条选、可以批量套用、也可以放行。"""

    source = _read("h3sd_pack.js")
    assert "openConflictResolver" in source, "导入后没有冲突处理窗口"
    assert "放行，稍后手动改" in source, "冲突窗口没有「放行」出口"
    assert "所有冲突镜头改为独立分镜" in source, "冲突窗口没有批量出口①"
    assert "全局衔接方式改为" in source, "冲突窗口没有批量出口②"
    assert "continuityEffect(candidate)" in source, "候选按钮上没有写后果"
    assert "openConflictResolver({ state, conflicts, onChange: onChanged })" in source, (
        "导入流程没有调用冲突处理窗口"
    )


def test_the_frontend_blocks_the_export_before_sending():
    """导出按钮也要先拦一道：别让冲突的包流出去。"""

    source = _read("h3_shot_director.js")
    assert "导出被拦下了" in source, "导出前没有冲突拦截"
    assert "const conflicts = continuityConflicts(state);" in source, "导出前没有算冲突"

