# -*- coding: utf-8 -*-
"""实机验证：台词里的「方言／口音」假开关已经拆干净。

2026-11-29 官方核实结论：官方提示词指南与 MiniMax H3 官方模型卡里都没有
「方言／dialect」这个设定，所以项目里那个方言档位下拉是**假开关** —— 已删除。

装机的后端与线上前端必须做到：

* 老项目里还带着 ``accent``（当年存下来的方言档位）的台词块，编译出来的提示词里
  **一个 accent 都不剩**；
* 台词原文一字不改，还在正文里；
* 台词块的参数表里不再有 ``accent`` 键；
* 线上 JS 里没有「口音」下拉、没有 ``accentOptions``。

这个脚本只读不写：不建图、不排队、不改任何项目文件。
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _path in (str(HERE / "stubs"), str(HERE)):
    if _path not in sys.path:
        sys.path.insert(0, _path)
import _pkg  # noqa: E402

_pkg.ensure_package()

from h3_shot_director import control_desk_dialogue as dlg  # noqa: E402
from h3_shot_director import control_desk_state as st  # noqa: E402

BASE = "http://127.0.0.1:8188"
LINE = "今年跟我回家过年吗?"
JS_URL = BASE + "/extensions/h3_shot_director/h3sd_common.js"
DESK_JS_URL = BASE + "/extensions/h3_shot_director/h3_shot_director.js"


def _state():
    """一份带台词块、且台词块里还留着老 accent 值的状态。"""
    state = st.default_control_desk_state()
    shot = state["shots"][0]
    shot["id"] = "shot-1"
    shot["title"] = "镜头1"
    shot["mode"] = "T2VA"
    shot["continuity"]["mode"] = "独立分镜"
    shot["production"]["duration_seconds"] = 5.0
    shot["subjects"] = [
        {
            "id": "s1",
            "name": "女主角",
            "category": "people_animals_objects",
            "description": "long dark hair",
            "pool_ids": [],
        }
    ]
    text = (
        "女主角笑着问："
        + dlg.block_marker("dialogue", "d1")
        + LINE
        + dlg.block_end_marker()
    )
    shot["prompt_rows"] = [{"start": 0.0, "end": 5.0, "text": text}]
    shot["prompt_text"] = text
    shot["inline_blocks"] = [
        {
            "id": "d1",
            "kind": "dialogue",
            "speaker": "女主角",
            "speaker_name": "",
            "kind_line": "dialogue",
            "language": "Auto",
            "voice": "青年女声",
            "emotion": "喜悦",
            # 老项目里存下来的方言档位：必须被忽略，不能进正文。
            "accent": "四川话",
            "timbre_audio": "",
            "lip_sync": "自然同步（推荐）",
            "continuity": "",
            "start": 0.0,
            "end": 2.5,
            "context": "",
        }
    ]
    return state


def _post(url, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def _get_text(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def _fail(message):
    print(f"[FAIL] {message}")
    raise SystemExit(1)


def main() -> int:
    result = _post(BASE + "/h3sd/prompt-preview", {"state": _state(), "shot_id": 1})
    if not result.get("ok"):
        _fail(f"预览接口报错：{result.get('error')}")
    blob = json.dumps(result, ensure_ascii=False)
    if "accent" in blob.lower():
        _fail("提示词里还有 accent")
    print("[OK] 提示词里没有 accent（老项目里的方言值已被忽略）")
    if LINE not in blob:
        _fail("台词原文不在提示词里")
    print(f"[OK] 台词原文照常在提示词里：{LINE}")

    blocks = result.get("inline_blocks") or result.get("block_params") or []
    for item in blocks:
        if "accent" in item:
            _fail("台词块参数里还有 accent 键")
    print("[OK] 台词块参数表里没有 accent 键")

    common_js = _get_text(JS_URL)
    desk_js = _get_text(DESK_JS_URL)
    for needle in ("accentOptions", "language_accents"):
        if needle in common_js:
            _fail(f"线上 h3sd_common.js 里还有 {needle}")
    if '"口音"' in desk_js or "accent:" in desk_js:
        _fail("线上 h3_shot_director.js 里还有「口音」下拉")
    print("[OK] 线上前端没有口音下拉、没有口音档位表")
    print("[OK] 实机验证通过：方言假开关已拆干净。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
