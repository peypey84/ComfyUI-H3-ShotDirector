"""第 41 节：上传素材的窗口（多选 + 图/视/声同批 + 大文件分片）。

这一组钉住三件事：

1. **选择器**：一次能选多个文件，图 / 视 / 声能同批选 ——
   accept 必须是**扩展名清单**（MEDIA_ACCEPT）而不是 MIME 通配：
   MIME 通配会被浏览器拆成三个筛选条目、默认只显示第一种，
   于是「一次选不了图片、视频、声音」；
2. **类型判定**：按扩展名分图 / 视 / 声；不是这三类的文件直接跳过并报出文件名，
   不当图片处理；
3. **分片上传**：大文件走「分片 + 提交」两个新端点，直传撞上 413 也自动改走分片，
   并且弹窗提示；错误文案不再出现「上传失败：上传失败：」双份前缀。

前后端的扩展名清单必须一致：文件选择窗口按前端清单过滤，
素材类型按后端清单判定，两边漂移就会出现「选了却传不上去」。
"""

from __future__ import annotations

import re
from pathlib import Path

from h3_shot_director import control_desk_materials as materials

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


def _frontend_extensions() -> dict[str, set[str]]:
    """把前端的媒体扩展名清单解析出来。"""

    source = _read("h3sd_common.js")
    marker = "export const MEDIA_EXTENSIONS_BY_KIND = {"
    if marker not in source:
        raise AssertionError("前端没有媒体扩展名清单")
    block = source.split(marker, 1)[1].split("\n};", 1)[0]
    result: dict[str, set[str]] = {}
    for kind, body in re.findall(r"(\w+):\s*\[([^\]]*)\]", block):
        result[kind] = set(re.findall(r'"([^"]+)"', body))
    return result


# --------------------------------------------------------------------------- #
# 1. 选择器：多选 + 三类同批
# --------------------------------------------------------------------------- #
def test_the_picker_accepts_many_files_at_once():
    """左栏与素材库面板的「上传素材」都能多选，且用的是同一份扩展名清单。"""

    main = _read("h3_shot_director.js")
    pool = _read("h3sd_pool.js")
    # 左栏永远多选；素材库面板多选，但「替换某个槽位」时只收一个。
    assert "input.multiple = true;" in main, "左栏的上传窗口不能多选"
    assert "input.multiple = !target;" in pool, "素材库面板的上传窗口不能多选"
    for name, source in (("左栏", main), ("素材库面板", pool)):
        assert "MEDIA_ACCEPT" in source, f"{name}的上传窗口没用共享的扩展名清单"


def test_the_picker_does_not_use_mime_wildcards():
    """MIME 通配会被浏览器拆成三个筛选条目 —— 不能再用。"""

    main = _read("h3_shot_director.js")
    pool = _read("h3sd_pool.js")
    for name, source in (("左栏", main), ("素材库面板", pool)):
        assert '"image/*,video/*,audio/*"' not in source, f"{name}还在用 MIME 通配"
    # 左栏的批量上传不能再按页签锁类型：
    # 行内的「上传」是替换某一个槽位，限本类型是应该的，不在检查范围内。
    batch = main.split("async function uploadReferenceMaterials()", 1)[1]
    batch = batch.split("\n  }", 1)[0]
    assert 'kind === "image" ? "image/*"' not in batch, "左栏的批量上传还在按页签锁类型"


def test_the_frontend_and_backend_share_the_same_extension_list():
    """前端选择窗口按这份清单过滤，后端按同一份判定类型 —— 不许漂移。"""

    frontend = _frontend_extensions()
    backend = {
        "image": set(materials.IMAGE_EXTENSIONS),
        "video": set(materials.VIDEO_EXTENSIONS),
        "audio": set(materials.AUDIO_EXTENSIONS),
    }
    assert frontend == backend, f"前后端扩展名清单不一致：前端 {frontend} / 后端 {backend}"


# --------------------------------------------------------------------------- #
# 2. 类型判定：不支持的类型要报出来，不当图片
# --------------------------------------------------------------------------- #
def test_the_file_kind_is_decided_by_the_extension():
    """按扩展名分图 / 视 / 声；认不出来就返回空串（不是图片）。"""

    common = _read("h3sd_common.js")
    assert "export function mediaKindOfFile(file)" in common, "没有按扩展名判定类型的助手"
    block = common.split("export function mediaKindOfFile(file)", 1)[1].split("\n}", 1)[0]
    assert 'return "";' in block, "认不出来的文件应该返回空串（不支持）"
    assert "MEDIA_EXTENSIONS_BY_KIND" in block, "判定没有走共享的扩展名清单"
    # 老的 detectMediaKind 对未知扩展名兜底成 image：保留原样，但别拿它当判定依据。
    assert "export function detectMediaKind" in common, "detectMediaKind 不能删"


def test_unsupported_files_are_reported_not_uploaded():
    """不是图 / 视 / 声的文件：跳过并点名报出来，不进素材池。"""

    main = _read("h3_shot_director.js")
    pool = _read("h3sd_pool.js")
    for name, source in (("左栏", main), ("素材库面板", pool)):
        assert "mediaKindOfFile(file)" in source, f"{name}没有按扩展名判定类型"
        assert "skipped.push" in source, f"{name}没有把不支持的文件挑出来"
        assert "不支持的文件类型" in source, f"{name}没有告诉用户哪些文件不支持"


def test_a_mixed_batch_binds_each_file_by_its_own_kind():
    """混批上传：每个文件按**自己的类型**占本镜的下一个空闲参考位。"""

    main = _read("h3_shot_director.js")
    assert "enableMaterialSlot(current, entry)" in main, "上传后没有占用下一个空闲槽位"
    assert "assetGroupForKind(item.kind)" in main, "没有按文件自己的类型定位槽位"
    assert "slotLabel(" in main, "没有把占到的槽位告诉用户"


# --------------------------------------------------------------------------- #
# 3. 大文件：分片 + 弹窗
# --------------------------------------------------------------------------- #
def test_big_files_go_through_the_chunk_endpoints():
    """大文件走「分片 + 提交」；直传撞上 413 也自动改走分片。"""

    common = _read("h3sd_common.js")
    assert "/h3sd/materials/upload-chunk" in common, "没有分片端点"
    assert "/h3sd/materials/upload-commit" in common, "没有提交端点"
    assert "DIRECT_POST_LIMIT" in common, "没有直传阈值"
    assert "CHUNK_SIZE" in common, "没有分片大小"
    assert "error?.status === 413" in common, "直传撞上 413 没有自动改走分片"
    assert "uploadAssetInChunks" in common, "没有分片上传的实现"


def test_the_chunk_upload_opens_a_progress_popup():
    """触发分片要弹窗：说清为什么改分片、传到哪了。"""

    common = _read("h3sd_common.js")
    main = _read("h3_shot_director.js")
    pool = _read("h3sd_pool.js")
    pack = _read("h3sd_pack.js")
    assert "export function openProgressDialog" in common, "没有共用的进度弹窗"
    assert "文件较大，正在分片上传" in main, "左栏分片没有弹窗提示"
    assert "文件较大，正在分片上传" in pool, "素材库面板分片没有弹窗提示"
    # 同类控件不许各写一份：导演包导入也用共用件。
    assert "openProgressDialog" in pack, "导演包的进度弹窗没有改用共用件"


def test_the_upload_error_has_no_duplicated_prefix():
    """「上传失败：上传失败：413」这种双份前缀不许再出现。"""

    common = _read("h3sd_common.js")
    # 旧写法：抛错时自己加一遍「上传失败：」，调用方又加一遍 → 双份前缀。
    assert (
        "throw new Error(`上传失败：" not in common
    ), "上传错误又加了一遍前缀"
    assert "413：文件超过服务端单次上传上限" in common, "413 没有说清是什么问题"
