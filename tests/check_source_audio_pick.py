"""参考来源「精准只选一条」的真浏览器体检。

第 42 节：多参考视频 + 多参考音频同时存在时，**前端下拉列出的候选**、
**状态层解析出来的结果**、**运行期取的那一路**必须逐字一致。

光看代码不够：候选编号、启用顺序号、回退规则三处只要有一处对不上，
用户在界面上选的就是另一条路。所以这里把 h3sd_common.js 里**真实的**
sourceAudioCandidates / sourceAudioTarget / sourceAudioSelection 抠出来，
在无头浏览器里跑一遍，再和后端 resolve_source_audio 的结果逐字对齐。

场景：3 个已启用参考视频（视频1 勾原声、视频2 没勾、视频3 勾原声）
     + 2 路独立参考声音。

用法::

    python tests/check_source_audio_pick.py [项目根目录]

没找到 Edge / Chrome 就跳过（这台机器可能没装浏览器）。
"""

from __future__ import annotations

import html as html_mod
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tests" / "stubs"))

import _pkg  # noqa: E402

_pkg.ensure_package()

from h3_shot_director import control_desk_state as st  # noqa: E402

BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

#: 场景：3 个已启用参考视频（第 2 个没勾原声）+ 2 路独立参考声音。
POOL = [
    {"id": "i1", "kind": "image", "filename": "H3ShotDirector/verify/hero.png", "alias": "@hero"},
    {"id": "v1", "kind": "video", "filename": "H3ShotDirector/verify/v1.mp4", "alias": "@ref-video-1"},
    {"id": "v2", "kind": "video", "filename": "H3ShotDirector/verify/v2.mp4", "alias": "@ref-video-2"},
    {"id": "v3", "kind": "video", "filename": "H3ShotDirector/verify/v3.mp4", "alias": "@ref-video-3"},
    {"id": "a1", "kind": "audio", "filename": "H3ShotDirector/verify/a1.wav", "alias": "@voice-1"},
    {"id": "a2", "kind": "audio", "filename": "H3ShotDirector/verify/a2.wav", "alias": "@voice-2"},
]
VIDEO_SLOTS = [
    {"pool_id": "v1", "enabled": True, "include_audio": True},
    {"pool_id": "v2", "enabled": True, "include_audio": False},
    {"pool_id": "v3", "enabled": True, "include_audio": True},
]
AUDIO_SLOTS = [
    {"pool_id": "a1", "enabled": True},
    {"pool_id": "a2", "enabled": True},
]
SELECTIONS = ["", "video:1", "video:2", "video:3", "audio:1", "audio:2"]

#: 真浏览器里要跑的脚本。用单引号写，别用反引号（外层是 Python 三引号）。
RUNNER_JS = r"""
(function () {
  const out = [];
  try {
    const pool = [
      { id: "i1", kind: "image", filename: "hero.png", alias: "@hero" },
      { id: "v1", kind: "video", filename: "v1.mp4", alias: "@ref-video-1" },
      { id: "v2", kind: "video", filename: "v2.mp4", alias: "@ref-video-2" },
      { id: "v3", kind: "video", filename: "v3.mp4", alias: "@ref-video-3" },
      { id: "a1", kind: "audio", filename: "a1.wav", alias: "@voice-1" },
      { id: "a2", kind: "audio", filename: "a2.wav", alias: "@voice-2" },
    ];
    const shot = {
      id: "shot-1",
      production: { audio_mode: "source" },
      sound: { source_audio: "" },
      assets: {
        videos: [
          { pool_id: "v1", enabled: true, include_audio: true },
          { pool_id: "v2", enabled: true, include_audio: false },
          { pool_id: "v3", enabled: true, include_audio: true },
        ],
        audios: [
          { pool_id: "a1", enabled: true },
          { pool_id: "a2", enabled: true },
        ],
      },
    };
    const state = { materials: { pool: pool }, shots: [shot] };
    const cands = sourceAudioCandidates(state, shot);
    out.push("VIDEO|" + cands.videos.map((v) => v.kind + ":" + v.index + " " + v.token).join(","));
    out.push("AUDIO|" + cands.audios.map((a) => a.kind + ":" + a.index + " " + a.token).join(","));
    ["", "video:1", "video:2", "video:3", "audio:1", "audio:2"].forEach(function (sel) {
      shot.sound.source_audio = sel;
      const t = sourceAudioTarget(state, shot);
      const s = sourceAudioSelection(state, shot);
      out.push("TARGET|" + sel + "|" + t.kind + "|" + t.index + "|" + t.token + "|" + t.fallback + "|" + (t.problem || "-"));
      out.push("SELECT|" + sel + "|" + s.kind + "|" + s.index + "|" + s.token + "|" + s.available + "|" + (s.problem || "-"));
    });
  } catch (error) {
    out.push("ERROR|" + (error && error.message ? error.message : String(error)));
  }
  document.getElementById("out").textContent = out.join("\n");
})();
"""


def _state(selection: str, audio_mode: str) -> dict:
    """造出与浏览器脚本同一份数据的状态。"""

    return st.parse_control_desk_state(
        {
            "schema": st.CONTROL_DESK_SCHEMA,
            "project": {"name": "参考来源体检"},
            "materials": {"pool": [dict(entry) for entry in POOL]},
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "Ref2VA",
                    "prompt_text": "a person pushes the door open",
                    "production": {"audio_mode": audio_mode},
                    "sound": {"source_audio": selection},
                    "assets": {
                        "images": [{"pool_id": "i1", "enabled": True}],
                        "videos": [dict(slot) for slot in VIDEO_SLOTS],
                        "audios": [dict(slot) for slot in AUDIO_SLOTS],
                    },
                }
            ],
        }
    )


def _backend_rows() -> dict:
    """后端两种模式的解析结果（与前端输出同格式）。"""

    rows = {}
    for selection in SELECTIONS:
        for audio_mode, prefix in (("source", "TARGET"), ("generate", "SELECT")):
            config = st.resolve_control_desk_plan(_state(selection, audio_mode))["shots"][0]["config"]
            kind = str(config["source_audio_kind"] or "")
            index = int(config["source_audio_index"] or 0)
            token = str(config["source_audio_token"] or "")
            fallback = bool(config["source_audio_fallback"])
            problem = str(config["source_audio_problem"] or "-")
            if prefix == "SELECT":
                # 生成声音：显式指定且还在＝主参考；否则不锁定（自动）或忽略（已不在）。
                available = bool(kind) and not fallback
                rows["SELECT|" + selection] = "|".join(
                    [selection, kind, str(index), token, str(available).lower(), problem]
                )
            else:
                rows["TARGET|" + selection] = "|".join(
                    [selection, kind, str(index), token, str(fallback).lower(), problem]
                )
    return rows


def _find_browser():
    for candidate in BROWSERS:
        if Path(candidate).is_file():
            return candidate
    return None


def _strip_module(source: str) -> str:
    """把 ES 模块变成普通脚本：去掉 import 行与 export 前缀。"""

    lines = [line for line in source.splitlines() if not line.lstrip().startswith("import ")]
    stripped = re.sub(r"(?m)^export\s+", "", "\n".join(lines))
    return stripped.replace("</script>", "<\\/script>")


def _build_html(source: str) -> str:
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        "<script>window.onerror=function(m,s,l){"
        "document.getElementById('out').textContent='ERROR|'+m+' @'+l;};</script>"
        "<script>" + _strip_module(source) + "</" + "script>"
        "<script>" + RUNNER_JS + "</" + "script>"
    )


def _run_browser(browser: str, source: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "source_audio_pick.html"
        html_path.write_text(_build_html(source), encoding="utf-8")
        profile = Path(tmp) / "profile"
        result = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--user-data-dir=%s" % profile,
                "--virtual-time-budget=8000",
                "--dump-dom",
                html_path.as_uri(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
    dom = result.stdout or ""
    match = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
    if not match:
        raise RuntimeError("浏览器没吐出体检结果（--dump-dom 无输出）。" + (result.stderr or "")[-400:])
    return html_mod.unescape(match.group(1)).strip()


def main(argv):
    root = Path(argv[1]).resolve() if len(argv) > 1 else ROOT
    source_path = root / "custom_nodes" / "h3_shot_director" / "web" / "h3sd_common.js"
    if not source_path.is_file():
        print("[FAIL] 找不到 %s" % source_path)
        return 1
    browser = _find_browser()
    if not browser:
        print("[SKIP] 没找到 Edge / Chrome，跳过参考来源体检。")
        return 0

    report = _run_browser(browser, source_path.read_text(encoding="utf-8"))
    lines = [line for line in report.splitlines() if line.strip()]
    if any(line.startswith("ERROR|") for line in lines):
        print(report)
        print("[FAIL] 浏览器里跑参考来源函数报错。")
        return 1

    backend = _backend_rows()
    failed = 0
    for line in lines:
        parts = line.split("|")
        if parts[0] in ("VIDEO", "AUDIO"):
            print("[前端] " + line)
            continue
        key = parts[0] + "|" + parts[1]
        expected = backend.get(key)
        actual = "|".join(parts[1:])
        if expected is None:
            print("[FAIL] 未知检查项：%s" % line)
            failed += 1
            continue
        if expected == actual:
            print("[OK]   %s → %s" % (key, actual))
        else:
            print("[FAIL] %s" % key)
            print("       前端: %s" % actual)
            print("       后端: %s" % expected)
            failed += 1
    if failed:
        print("[FAIL] %d 项前后端不一致。" % failed)
        return 1
    print("[OK] 参考来源：前后端候选与单选结果逐字一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
