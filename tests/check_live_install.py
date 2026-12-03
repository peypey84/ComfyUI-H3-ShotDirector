"""实机核验：已安装副本是不是和工作副本一致、线上服务是不是新版本。

三件事：

1. **逐字节比对**：已安装目录与工作副本必须完全一致（不然改了没生效）；
2. **接口实调**：`/h3sd/meta` 的枚举、`/object_info` 的节点、21 条路由一个都不能 404；
3. **线上静态资源**：浏览器真正拿到的那份 JS 里必须有本轮的新东西。

本机没有浏览器自动化环境，所以第 3 步是「线上文件里有没有关键字符串」，
不是真的点一遍界面。
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8188"
WORKSPACE = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"
INSTALLED = Path("G:/tools/ComfyUI_windows_portable/ComfyUI/custom_nodes/h3_shot_director")

#: 已安装副本里要逐字节比对的文件后缀。
CHECKED_SUFFIXES = (".py", ".js", ".json", ".md", ".ps1")

#: 线上 JS 里必须出现的关键字符串（本轮的新东西）。
REQUIRED_JS_STRINGS = {
    "h3_shot_director.js": (
        "h3sd-follow",
        "h3sd-span-all",
        "segmentContextBlock({ overridable: true })",
        "segmentContextBlock({ overridable: false })",
        "全局衔接方式",
        "全局参考素材策略",
        "function overrideRow",
        "effectiveContinuityMode(state, current)",
        # 五档衔接方式
        "高级多参续镜设置",
        "allowedModesForContinuity",
        "独立分镜",
        "高级多参续镜",

        # 本轮：分镜进度条按镜推进（第一镜出片后跳 100%、下一镜归零、总进度逐镜推进）
        "function isExporterNodeId",
        "stageFromNodes(nodes, nextShotIndex)",
        "if (item.exported) markShotCompleted(node, Number(index));",
        "stagePercent: switched ? 0 : Math.max(runtime.stagePercent, shotPercent)",

        # 第 41 节：上传素材多选混选 + 分片上传 + 抽屉状态按分镜记
        "uploadReferenceMaterials",
        "MEDIA_ACCEPT",
        "bindDrawer(",
        "resetDrawerStates",

        # 第 42 节：生成声音模式也有「参考声音来源」下拉 + 主参考锁定 + 复用两档置灰
        'field("参考声音来源"',
        "生成声音用不到",
        "reference 🔒 本镜主参考",

        # 第 44 节：两段声音紧凑排列 + 官方口径进提示 + 留空＝N/A
        "h3sd-source-audio",
        "soundGrid.append(modeNote, sourceAudioBox, environmentField, musicField, audioMarksField)",
        "官方原文：1–4 个英文句子",
        "官方原文：1–3 个英文句子",
        "留空＝输出 N/A",

        # 本轮：素材按项目隔离 + 台词／画面文字块的秒数跟着时间轴走
        "projectScopedPool(state)",
        "syncInlineBlockTimes(current, previousRows, nextRows)",
        "modeNote",
    ),
    "h3sd_pool.js": (
        # 本轮：素材库严格只显示本项目文件夹里的素材 ＋ 刷新按钮（同步文件夹里的新素材）
        "projectScopedPool(state)",
        "isMaterialOfProject(",
        'button("h3sd-btn", "刷新"',
        "/h3sd/materials/files",
        "刷新完成",
    ),
    "h3sd_common.js": (
        "export function effectiveContinuityMode",
        "export function effectiveContextSettings",
        "continuity_mode: MULTI_REF_CONTINUITY_MODE",
        "export const CONTINUITY_MODE_LOCKS",
        "export function allowedModesForContinuity",
        "export function normaliseContinuityMode",
        "独立分镜",
        "高级多参续镜",

        # 第 41 节：扩展名清单 / 分片上传 / 进度弹窗 / 抽屉状态
        "MEDIA_EXTENSIONS_BY_KIND",
        "uploadAssetInChunks",
        "openProgressDialog",
        "bindDrawer",
        "resetDrawerStates",
        "DIRECT_POST_LIMIT",

        # 第 42 节：显式选择（不回退）＋生成声音模式的主参考告警
        "export function sourceAudioSelection",

        # 本轮：素材项目归属规则 ＋ 块秒数同步
        "export function projectScopedPool",
        "export function isMaterialOfProject",
        "export function syncInlineBlockTimes",
        "export function inlineBlockRowTimes",
        'if (mode === "generate")',
    ),
}

#: 必须注册到画布上的节点（节选）。
REQUIRED_NODES = (
    "ShotDirector",
    "H3SD_H3MotionContextGuide",
    "H3SD_VisionCoreLoader",
)

#: 全部 23 条路由：GET 过去不是 404 就算在（POST 路由会回 405，同样证明存在）。
ROUTES = (
    "/h3sd/meta",
    "/h3sd/materials/files",
    "/h3sd/materials/project-subdir",
    "/h3sd/materials/import",
    "/h3sd/materials/delete",
    "/h3sd/materials/upload-chunk",
    "/h3sd/materials/upload-commit",
    "/h3sd/director-pack/export",
    "/h3sd/director-pack/upload",
    "/h3sd/director-pack/import",
    "/h3sd/model-info",
    "/h3sd/prompt-preview",
    "/h3sd/library/entries",
    "/h3sd/projects",
    "/h3sd/projects/save",
    "/h3sd/projects/load",
    "/h3sd/projects/create",
    "/h3sd/projects/delete-preview",
    "/h3sd/projects/delete",
    "/h3sd/outputs/recent",
    "/h3sd/library/rebuild",
    "/h3sd/library/delete",
    "/h3sd/library/delete-batch",
)


def _get(path: str, timeout: float = 30.0):
    request = urllib.request.Request(BASE + path, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def _options(path: str, timeout: float = 30.0):
    """用 OPTIONS 探路由是否存在：没有副作用，路径不存在才是 404。"""

    request = urllib.request.Request(BASE + path, method="OPTIONS")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def _digest(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def check_files_are_identical() -> int:
    """已安装副本与工作副本必须逐字节一致。"""

    if not INSTALLED.is_dir():
        raise AssertionError(f"已安装目录不存在：{INSTALLED}")
    checked = 0
    mismatched = []
    for source in sorted(WORKSPACE.rglob("*")):
        if not source.is_file():
            continue
        if source.suffix.lower() not in CHECKED_SUFFIXES:
            continue
        relative = source.relative_to(WORKSPACE)
        target = INSTALLED / relative
        if not target.is_file():
            mismatched.append(f"缺失：{relative}")
            continue
        checked += 1
        if _digest(source) != _digest(target):
            mismatched.append(f"内容不同：{relative}")
    if mismatched:
        raise AssertionError("已安装副本与工作副本不一致：" + " | ".join(mismatched))
    return checked


def check_meta() -> dict:
    """``/h3sd/meta`` 要给出五档衔接方式与上下文参数档位。"""

    status, body = _get("/h3sd/meta")
    assert status == 200, f"/h3sd/meta 返回 {status}"
    payload = json.loads(body.decode("utf-8"))
    assert payload.get("ok") is True, "/h3sd/meta 没有 ok"
    modes = payload.get("continuity_modes") or []
    assert len(modes) == 5, f"衔接方式应当是五档，实际 {modes}"
    assert "高级多参续镜" in modes, f"缺少高级多参续镜：{modes}"
    assert "独立分镜" in modes and "多参续镜" in modes, f"衔接方式不齐：{modes}"
    assert payload.get("context_frame_choices") == [5, 22, 39, 56], "上下文帧数档位不对"
    assert payload.get("context_modes") == ["guide", "continue"], "引导方式档位不对"
    return payload


def check_object_info() -> list:
    """画布上要能搜到本扩展的节点。"""

    status, body = _get("/object_info")
    assert status == 200, f"/object_info 返回 {status}"
    nodes = json.loads(body.decode("utf-8"))
    found = [name for name in nodes if name.startswith("H3SD") or "ShotDirector" in name]
    for required in REQUIRED_NODES:
        assert any(required in name for name in found), f"节点没注册：{required}"
    return sorted(found)


def check_routes() -> list:
    """21 条路由一条都不能 404。

    GET 对 POST 路由会回 404（方法不匹配），所以用 OPTIONS 探路径是否存在：
    路径不存在才 404，存在则回 200/405。没有副作用。
    """

    bad = []
    for path in ROUTES:
        status, _ = _options(path)
        if status == 404:
            bad.append(f"{path} -> 404")
    if bad:
        raise AssertionError("路由缺失：" + " | ".join(bad))
    # 顺带确认一个 GET 路由真的能通（不只是路径在）。
    status, body = _get("/h3sd/meta")
    assert status == 200, f"/h3sd/meta 返回 {status}"
    return list(ROUTES)


def check_online_js() -> int:
    """浏览器真正拿到的那份 JS 必须含本轮的新东西。"""

    checked = 0
    for name, needles in REQUIRED_JS_STRINGS.items():
        status, body = _get(f"/extensions/h3_shot_director/{name}")
        assert status == 200, f"线上 {name} 返回 {status}"
        text = body.decode("utf-8")
        for needle in needles:
            assert needle in text, f"线上 {name} 里少了：{needle}"
        checked += len(needles)
    # 「引用上段」开关已经取消：线上 JS 里不该再有这个开关。
    status, body = _get("/extensions/h3_shot_director/h3_shot_director.js")
    assert status == 200, f"线上 h3_shot_director.js 返回 {status}"
    online = body.decode("utf-8")
    assert 'toggleRow("引用上段"' not in online, "「引用上段」开关必须下线"
    # 两段声音不再有「写 N/A」快捷：留空就等于 N/A。
    assert '"写 N/A"' not in online, "「写 N/A」按钮必须下线（留空＝N/A）"
    return checked


def main() -> int:
    files = check_files_are_identical()
    meta = check_meta()
    nodes = check_object_info()
    routes = check_routes()
    needles = check_online_js()
    print(f"[OK] 已安装副本与工作副本逐字节一致：{files} 个文件")
    print(f"[OK] /h3sd/meta：衔接方式 {meta['continuity_modes']}")
    print(f"[OK] /object_info：本扩展节点 {len(nodes)} 个")
    print(f"[OK] 路由 {len(routes)} 条，无 404")
    print(f"[OK] 线上 JS 关键字符串 {needles} 处全部命中")
    return 0


if __name__ == "__main__":
    sys.exit(main())

