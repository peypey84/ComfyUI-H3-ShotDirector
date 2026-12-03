"""素材项目归属规则：前端镜像与后端必须逐字一致（真浏览器跑一遍 JS）。

前端的 projectMaterialFolderOf / materialProjectFolder / isMaterialOfProject
是后端 project_material_folder / material_project_folder /
material_belongs_to_project 的镜像。两边漂移的后果是
「上传落在 A 目录、界面按 B 目录过滤」—— 素材会凭空消失。

所以这里把前端那三个函数抽出来，在无头 Edge 里跑一批样本，
再和后端的返回值逐条比对。

用法::

    python tests/check_project_material_scope.py [项目根目录]

没找到 Edge / Chrome 就跳过（这台机器可能没装浏览器）。
"""

from __future__ import annotations

import html as html_mod
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "stubs"))

import _pkg  # noqa: E402

_pkg.ensure_package()
from h3_shot_director import control_desk_materials as materials  # noqa: E402

BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

#: 前端里要抽出来跑的函数。
FUNCTIONS = (
    "projectMaterialFolderOf",
    "materialProjectFolder",
    "isMaterialOfProject",
)

#: 样本：项目名 × 素材路径。
PROJECTS = ("我的项目", "实机验收 镜导台", "a/b", "a:b*c?d", "  项目  ", ".项目.", "")
FILES = (
    "H3ShotDirector/我的项目/图.png",
    "H3ShotDirector/实机验收_镜导台/图.png",
    "H3ShotDirector/别的项目/图.png",
    "H3ShotDirector/图.png",
    "图.png",
    "别的目录/图.png",
)


def _extract_function(source: str, name: str) -> str:
    """从 JS 源码里抽出 export function <name>(...) {...} 整段。"""

    marker = "export function %s(" % name
    start = source.find(marker)
    if start < 0:
        raise AssertionError("前端里找不到函数：%s" % name)
    depth = 0
    opened = False
    for index in range(start, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
            opened = True
        elif char == "}":
            depth -= 1
            if opened and depth == 0:
                return source[start : index + 1].replace("export ", "", 1)
    raise AssertionError("函数 %s 的花括号没配平" % name)


def _find_browser():
    for candidate in BROWSERS:
        if Path(candidate).is_file():
            return candidate
    return None


def _build_html(code: str, payload: dict) -> str:
    safe = code.replace("</script", "<" + chr(92) + "/script")
    data = json.dumps(payload, ensure_ascii=False)
    runner = (
        "const payload = " + data + ";\n"
        "const out = [];\n"
        "payload.projects.forEach(function (project) {\n"
        "  out.push(String(projectMaterialFolderOf(project)));\n"
        "});\n"
        "payload.files.forEach(function (file) {\n"
        "  out.push(String(materialProjectFolder(file)));\n"
        "});\n"
        "payload.projects.forEach(function (project) {\n"
        "  payload.files.forEach(function (file) {\n"
        "    out.push(isMaterialOfProject({ filename: file }, project) ? '1' : '0');\n"
        "  });\n"
        "});\n"
        'document.getElementById("out").textContent = out.join("\\n");\n'
    )
    return (
        '<!doctype html><meta charset="utf-8"><body><pre id="out"></pre>'
        + "<script>" + safe + "</script>"
        + "<script>" + runner + "</script>"
    )


def _expected():
    """后端算出来的同一批结果（顺序与前端一致）。"""

    values = []
    for project in PROJECTS:
        values.append(materials.project_material_folder(project))
    for filename in FILES:
        values.append(materials.material_project_folder(filename))
    for project in PROJECTS:
        for filename in FILES:
            values.append("1" if materials.material_belongs_to_project(filename, project) else "0")
    return values


def main(argv) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    common = (root / "custom_nodes" / "h3_shot_director" / "web" / "h3sd_common.js").read_text(
        encoding="utf-8"
    )
    code = "\n".join(_extract_function(common, name) for name in FUNCTIONS)
    code = (
        "const PRODUCT_META = { import_subdir: 'H3ShotDirector' };\n"
        "const PROJECT_DIRNAME = 'H3ShotDirector';\n" + code
    )

    browser = _find_browser()
    if not browser:
        print("[SKIP] 没找到 Edge / Chrome，跳过前后端规则比对。")
        return 0

    payload = {"projects": list(PROJECTS), "files": list(FILES)}
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "scope_check.html"
        html_path.write_text(_build_html(code, payload), encoding="utf-8")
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
        print("[FAIL] 浏览器没吐出结果（--dump-dom 无输出）。")
        print((result.stderr or "")[-800:])
        return 1

    actual = html_mod.unescape(match.group(1)).strip().splitlines()
    expected = _expected()
    if actual != expected:
        print("[FAIL] 前端镜像与后端规则不一致：")
        for index, (left, right) in enumerate(zip(actual, expected)):
            if left != right:
                print("  第 %d 条：前端=%r 后端=%r" % (index + 1, left, right))
        if len(actual) != len(expected):
            print("  条数不同：前端 %d 条，后端 %d 条" % (len(actual), len(expected)))
        return 1

    print("[OK] %d 条样本前后端一致（项目目录名 / 归属目录 / 归属判定）。" % len(expected))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
