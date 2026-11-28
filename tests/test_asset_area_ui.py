"""第 26 节：左栏素材区（参考图 / 参考视频 / 参考声音 / 关键帧）的 UI 统一。

这一轮只动左栏素材区，不碰状态结构：

* 「上传参考图片」改名为「上传素材」，并从工具条搬到标题行里「素材库」的后面；
* 参考图槽位与关键帧槽位统一成同一套动作 ——
  点缩略图替换、上传素材 / 更换素材、移除素材；
* 参考素材列表按槽位排序：本镜占着的槽位在前，素材库里没用上的在后。

这里钉住的东西：

1. 位置与文案：按钮在「素材库」后面，旧文案不残留；
2. 三个动作：两类槽位行都有，且都接到真正的槽位上；
3. 排序：已占用的槽位在前；
4. 上传：左栏与素材库共用一条流程。

第 41 节把「上传素材」从「单类型 + 单文件」升级成「三类同批 + 多选」：
accept 用扩展名清单（MEDIA_ACCEPT）而不是 MIME 通配 —— MIME 通配会被浏览器
拆成三个筛选条目、默认只显示第一种，于是「一次选不了图片、视频、声音」。
"""

from __future__ import annotations

from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


def _read_flat(name: str) -> str:
    """把换行统一成 LF：断言跨行片段时不用管源文件是 CRLF 还是 LF。"""

    return _read(name).replace("\r\n", "\n")


def test_the_upload_button_sits_right_after_the_pool_button():
    """「上传素材」紧跟在「素材库」后面，文案不再是「上传参考图片」。"""

    main = _read("h3_shot_director.js")
    assert '"上传素材", () =>' in main, "左栏没有「上传素材」按钮"
    assert "上传参考" not in main, "还留着旧的「上传参考图片」文案"
    assert (
        "assetsTitleRow.append(assetsTitle, materialsButton, assetUploadButton)" in main
    ), "「上传素材」没有排在「素材库」后面"
    assert ".h3sd-asset-toolbar" not in main, "旧工具条还在（上传按钮已经搬走了）"


def test_the_upload_button_takes_any_media_kind():
    """「上传素材」不再由页签限定类型：一次可选多个，图 / 视 / 声同批选。"""

    main = _read("h3_shot_director.js")
    assert "uploadReferenceMaterials();" in main, "上传按钮没有走多文件批量入口"
    assert (
        "uploadReferenceMaterial(mediaKindFor(assetTab))" not in main
    ), "上传按钮还在按页签限定类型（选不了三类）"
    assert 'assetTab === "keyframes"' in main, "关键帧页签没有单独处理"
    # 关键帧页签不挂这个按钮：那两行自己带「上传素材」，指哪一行更清楚。
    assert "assetUploadButton.remove()" in main, "关键帧页签没有把标题行的上传按钮摘掉"
    # 一次能选多个；三类同批 → accept 必须是扩展名清单。
    assert "input.multiple = true;" in main, "上传窗口不能多选"
    assert "input.accept = MEDIA_ACCEPT;" in main, "上传窗口没有用共享的扩展名清单"


def test_the_reference_rows_have_the_same_three_actions():
    """参考图槽位与关键帧槽位统一：点缩略图替换、上传、更换素材、移除素材。

    「上传」＝把本机文件放进这个槽位；「更换素材」＝到素材库里挑一份放进这个槽位。
    """

    main = _read_flat("h3_shot_director.js")
    # 参考素材行
    assert 'el("div", "h3sd-material-thumb pick")' in main, "参考素材行的缩略图不可点"
    assert (
        "const upload = button(\"h3sd-upload\", \"上传\", () => {" in main
    ), "参考素材行没有「上传」"
    assert (
        "const change = button(\"h3sd-upload\", \"更换素材\", () => {" in main
    ), "参考素材行没有「更换素材」"
    assert (
        "openPoolForSlot({ kind: group, index });" in main
    ), "参考素材行的「更换素材」没有定位到槽位"
    assert '"移除素材"' in main, "参考素材行没有移除素材"
    assert (
        "uploadIntoSlot(current, entry, group, bound ? index : -1)" in main
    ), "参考素材行的上传没有接到槽位上"
    assert "releaseMaterialSlot(current, entry.id)" in main, "移除素材没有释放槽位"
    # 关键帧行
    assert "openPoolForSlot({ keyframe: which })" in main, "关键帧缩略图没有定位到槽位"
    assert (
        "const upload = button(\"h3sd-upload\", \"上传\", async () => {" in main
    ), "关键帧行没有「上传」"
    assert (
        "const change = button(\"h3sd-upload\", \"更换素材\", () => {" in main
    ), "关键帧行没有「更换素材」"
    assert (
        "openPoolForSlot({ keyframe: which });" in main
    ), "关键帧行的「更换素材」没有定位到关键帧"


def test_the_reference_list_is_ordered_by_slot():
    """本镜占着的槽位排在前面，素材库里没用上的排在后面。"""

    main = _read("h3_shot_director.js")
    assert "const boundRows = [];" in main, "参考素材列表没有按槽位收集"
    assert "materialRow(current, item.entry, item.index)" in main, "槽位行没有把槽位下标传进去"
    assert "materialRow(current, entry, -1)" in main, "未使用的素材行没有标成未进本镜"
    assert "h3sd-asset-subhead" in main, "未使用素材区没有小标题"

def test_the_turbo_dropdown_only_offers_its_own_family():
    """Turbo 权重按家族分流：多参下拉只给 ref2v，其余四模式只给 fl2v。"""

    main = _read_flat("h3_shot_director.js")
    assert (
        "if (isLora && !candidate.compatible) continue;" in main
    ), "Turbo 下拉没有按家族过滤（多参下拉里会排出 fl2va 那份）"
    assert "不属于本家族，不会生效" in main, "选到别家族的 Turbo 权重时没有说清它不生效"


def test_the_right_column_keeps_its_scroll_position():
    """改完设置不要被弹回右栏顶端：重画前后把滚动位置记住并还原。"""

    main = _read_flat("h3_shot_director.js")
    assert "const keepScroll = inspector.scrollTop;" in main, "重画前没有记住右栏滚动位置"
    assert "inspector.scrollTop = keepScroll;" in main, "重画后没有还原右栏滚动位置"


def test_both_rows_use_the_same_upload_flow():
    """左栏与素材库共用一条上传流程：重名去重 → 复制进项目文件夹 → 写素材池。"""

    main = _read("h3_shot_director.js")
    assert (
        "async function uploadFileToPool(file, kind" in main
    ), "没有共用的上传入口"
    assert "uploadIntoPool(file" in main, "共用上传入口没有走 uploadIntoPool"
    assert "uploadFileToPool(item.file, item.kind" in main, "参考素材上传没有走共用入口"
    assert 'uploadFileToPool(file, "image")' in main, "关键帧上传没有走共用入口"
