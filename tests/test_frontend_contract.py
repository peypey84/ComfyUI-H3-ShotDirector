"""前端契约检查。

这一轮前端要和后端对齐的东西很多（状态字段、路由、常量来源），
对齐错了的表现很隐蔽：界面能开，但跑起来和后端说的不是一回事。
所以这里做两件事：

1. **契约**：前端脚本里必须出现本轮新增的字段名与路由；
2. **括号平衡**：本机没有 node，做不了 ``node --check``，
   于是用一个跳过字符串/注释的括号扫描器做兜底语法体检。

它**不是**完整的 JS 语法检查（模板字符串里的 ``${}`` 嵌套按整体跳过），
只抓「少写一个括号」这类粗错。
"""

from __future__ import annotations

from pathlib import Path


WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


#: 正则字面量的起始判定：这些字符后面出现的 ``/`` 是正则，不是除号。
_REGEX_PRECEDERS = set("(,=:[!&|?{};+-*%~^")


def _strip_noise(source: str) -> str:
    """去掉注释与字符串字面量，只留下结构性字符。"""

    out: list[str] = []
    index = 0
    length = len(source)
    previous = ""
    while index < length:
        char = source[index]
        nxt = source[index + 1] if index + 1 < length else ""
        if char == "/" and nxt == "/":
            end = source.find("\n", index)
            index = length if end < 0 else end
            continue
        if char == "/" and nxt == "*":
            end = source.find("*/", index + 2)
            index = length if end < 0 else end + 2
            continue
        if char == "/" and (previous in _REGEX_PRECEDERS or previous == ""):
            # 正则字面量：吃掉到下一个未转义的 ``/``。
            index += 1
            in_class = False
            while index < length:
                if source[index] == "\\":
                    index += 2
                    continue
                if source[index] == "[":
                    in_class = True
                elif source[index] == "]":
                    in_class = False
                elif source[index] == "/" and not in_class:
                    index += 1
                    break
                elif source[index] == "\n":
                    break
                index += 1
            continue
        if char in "'\"":
            quote = char
            index += 1
            while index < length:
                if source[index] == "\\":
                    index += 2
                    continue
                if source[index] == quote:
                    index += 1
                    break
                index += 1
            continue
        if char == "`":
            # 模板字符串整体跳过（含 ${} 里的嵌套）。
            index += 1
            while index < length:
                if source[index] == "\\":
                    index += 2
                    continue
                if source[index] == "`":
                    index += 1
                    break
                index += 1
            continue
        if not char.isspace():
            previous = char
        out.append(char)
        index += 1
    return "".join(out)


def _check_balance(name: str) -> None:
    source = _strip_noise(_read(name))
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    for char in source:
        if char in "([{":
            stack.append(char)
        elif char in ")]}":
            if not stack or stack[-1] != pairs[char]:
                raise AssertionError(f"{name}：括号不配对，遇到 {char!r}")
            stack.pop()
    if stack:
        raise AssertionError(f"{name}：有 {len(stack)} 个括号没闭合")


def test_all_frontend_files_exist():
    for name in (
        "h3_shot_director.js",
        "h3sd_common.js",
        "h3sd_usage.js",
        "h3sd_pool.js",
        "h3sd_materials.js",
        "h3sd_library.js",
        "h3sd_pack.js",
    ):
        _read(name)


def test_brackets_are_balanced():
    for name in (
        "h3_shot_director.js",
        "h3sd_common.js",
        "h3sd_usage.js",
        "h3sd_pool.js",
        "h3sd_materials.js",
        "h3sd_library.js",
        "h3sd_pack.js",
    ):
        _check_balance(name)


def test_state_mirror_has_the_new_fields():
    """前端的状态镜像必须与后端逐字段对齐，否则界面与运行期会漂移。"""

    common = _read("h3sd_common.js")
    for field in ("prompt_rows", "movement_focus", "subjects", "audio_mode"):
        assert field in common, f"h3sd_common.js 缺少 {field}"


def test_new_fields_are_wired_end_to_end():
    """每个新字段都要在「状态镜像 → 界面」这条链路上真的被用上。

    断言要落在**用它的那个文件**上：素材微调归两栏面板（``h3sd_usage.js``），
    行提示词与运镜焦点归主界面。笼统地要求「每个字段都出现在主文件里」
    会逼出无意义的搬运。
    """

    common = _read("h3sd_common.js")
    main = _read("h3_shot_director.js")
    usage = _read("h3sd_usage.js")

    # 分行提示词：状态镜像 + 主界面的行表格。
    assert "prompt_rows" in common
    assert "prompt_rows" in main
    # 运镜焦点：状态镜像 + 主界面的运镜两栏。
    assert "movement_focus" in common
    assert "movement_focus" in main
    # 主体清单：状态镜像 + 主体面板。
    assert "subjects" in common
    assert "subjects" in usage
    # 声音三态：状态镜像 + 主界面（全局 + 逐镜）。
    assert "audio_mode" in common
    assert "audio_mode" in main


def test_frontend_calls_the_new_routes():
    """新路由都要被调用。

    ``/h3sd/meta`` 的路由串与请求封装放在公共层，启动时的调用在主文件——
    两处都要在，才算数。
    """

    common = _read("h3sd_common.js")
    main = _read("h3_shot_director.js")
    pool = _read("h3sd_pool.js")

    assert "/h3sd/meta" in common, "公共层要提供拉 /h3sd/meta 的封装"
    assert "loadProductMeta" in main, "主界面启动时要拉一次 /h3sd/meta"
    assert "/h3sd/projects/delete" in main, "前端要有删除项目的调用"
    assert "/h3sd/projects/delete-preview" in main, "前端要先拉待删清单"
    assert "/h3sd/meta" in pool, "素材库面板的目录名要从 /h3sd/meta 取"


def _strip_comments(source: str) -> str:
    """只去掉注释，保留字符串字面量。

    用来判断「代码里还有没有 ambient」：注释里解释「这一档已下线」是正常的，
    但字符串里的 ``"ambient"``（比如默认值）就是真问题。
    """

    out: list[str] = []
    index = 0
    length = len(source)
    while index < length:
        char = source[index]
        nxt = source[index + 1] if index + 1 < length else ""
        if char == "/" and nxt == "/":
            end = source.find("\n", index)
            index = length if end < 0 else end
            continue
        if char == "/" and nxt == "*":
            end = source.find("*/", index + 2)
            index = length if end < 0 else end + 2
            continue
        if char in "'\"":
            quote = char
            out.append(char)
            index += 1
            while index < length:
                out.append(source[index])
                if source[index] == "\\":
                    if index + 1 < length:
                        out.append(source[index + 1])
                        index += 2
                        continue
                elif source[index] == quote:
                    index += 1
                    break
                index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def test_ambient_bucket_is_gone():
    """「参考背景声」桶已下线，前端不应再生成它。

    注释里可以说明「这一档已下线」，但代码与字符串里不能再出现 ambient。
    """

    for name in ("h3sd_common.js", "h3sd_usage.js"):
        source = _strip_comments(_read(name))
        assert "ambient" not in source, f"{name} 里还有 ambient 桶"


def test_pool_panel_uses_the_meta_output_root():
    """素材库面板的目录名要从 /h3sd/meta 取，不能自己写死一份。"""

    pool = _read("h3sd_pool.js")
    assert "/h3sd/meta" in pool or "PROJECT_OWNED_PREFIX" in pool
def test_subject_panel_add_and_remove_touch_the_dom():
    """主体清单的增删行必须自己动 DOM。

    面板是**一次性构建**的：编辑器不会整体重画（重画会把刚展开的下拉
    清单关掉，多选就点不下去了），所以「＋添加主体」「删除主体」都要
    自己把行插进去 / 摘掉——只往数组里 push / splice 的话界面不会有任何
    变化，用户看到的就是「按钮点了没反应」。
    """

    usage = _read("h3sd_usage.js")
    assert "list.appendChild(node.wrap)" in usage, "添加主体没有把新行插进面板"
    assert "node.wrap.remove()" in usage, "删除主体没有把这一行从面板摘掉"
    # 增删之后都要重算编号：只有有效主体（有描述或绑定图）才占 <Subject N>。
    assert usage.count("refreshNumbers()") >= 4, "增删行之后没有重算编号"


def test_subject_mentions_carry_a_thumbnail():
    """@ 菜单里主体也要有缩略图：取它绑定的第一张参考图。"""

    common = _read("h3sd_common.js")
    assert 'filename: bound[0]?.filename ?? ""' in common, "主体候选没有取绑定的第一张图当缩略图"
    block = common.split('if (entry.kind === "subject") {')[1].split("} else if")[0]
    assert "viewUrl(entry.filename)" in block, "主体在 @ 菜单里没有渲染缩略图"
    assert 'media.append(el("span", "", "主"))' in block, "没绑图的主体应该退回占位「主」"


def test_mention_fragment_only_takes_the_last_at():
    """@ 片段只认**最后一个** @：选完一个引用再接着敲 @ 时，菜单要还能弹。

    选完主体后光标紧贴别名末尾（"@heroine"），用户再敲一个 @ 就是
    "@heroine@"——整段会一起匹配上，查询词变成 "heroine@"，匹配不到任何
    候选，菜单再也不弹。
    """

    common = _read("h3sd_common.js")
    assert 'whole.lastIndexOf("@")' in common, "mention 片段没有只取最后一个 @ 之后的查询词"


def test_prompt_box_regrows_after_it_enters_the_dom():
    """提示词框进 DOM 后要按内容撑高：切换分镜会重建框。

    建框的时候它还没进 DOM，量不到 scrollHeight，高度会停在一行；
    多行内容切回来就看不见了。所以建框时先按内容行数给足 rows，
    进 DOM 后再按实际内容校准一次。
    """

    common = _read("h3sd_common.js")
    assert "const contentRows" in common, "建框时没有按内容行数给足高度"
    assert "if (width && width !== lastWidth) {" in common, "进 DOM 后没有按宽度变化重新撑高"

def test_sound_sections_are_compact_and_blank_means_na():
    """两段声音：默认一行、留空＝N/A、「写 N/A」按钮下线；抽屉按两列排。"""

    main = _read("h3_shot_director.js")
    # 「写 N/A」快捷下线：留空就等于 N/A。
    assert '"写 N/A"' not in main
    # 文本框默认一行（要写长了可以自己往下拖）。
    assert "rows: 1" in main
    assert ".h3sd-sound-box .h3sd-smalltext{min-height:0}" in main
    # 空的时候徽标直接显示 N/A，不显示没意义的「0/N 句」。
    assert 'badge.textContent = raw ? `${count}/${limit} 句` : "N/A";' in main
    # 排列：本镜声音提示独占一行，参考来源与两段声音同一行，逐路保留档独占一行。
    assert "soundGrid.append(modeNote, sourceAudioBox, environmentField, musicField, audioMarksField)" in main
    assert "soundGrid.append(modeNote, sourceAudioBox, audioMarksField)" in main
    # 官方口径进问号提示。
    assert "官方原文：1–4 个英文句子" in main
    assert "官方原文：1–3 个英文句子" in main
    assert "留空＝输出 N/A" in main

def test_generate_mode_shares_the_same_source_audio_picker():
    """生成声音模式也要挂「参考声音来源」下拉（与使用原声同一个控件、同一份候选）。"""

    main = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    # 两种模式各有一个标签，但用的是同一段下拉代码与同一份候选。
    assert 'field("原声轨来自"' in main
    assert 'field("参考声音来源"' in main
    assert "soundGrid.append(modeNote, sourceAudioBox, environmentField, musicField, audioMarksField)" in main
    # 显式选择（不回退）是共用件里的独立一份：生成声音的「主参考」用它。
    assert "export function sourceAudioSelection" in common
    assert "sourceAudioSelection" in main
    # 生成声音模式下复用两档置灰不可选。
    assert "生成声音用不到" in main
    # 生成声音模式也要告警（主参考那一路不可用）。
    assert 'if (mode === "generate")' in common


def test_director_pack_import_sends_the_overwrite_globals_flag():
    """导入导演包必须把「覆盖全局」的勾选结果发给后端。

    后端一直在读 ``overwrite_globals``，前端以前从来没发过 → 恒为 false，
    全局参数（分辨率/步数/种子/调度器/段间引导）永远不随包走。
    """

    pack_js = _read("h3sd_pack.js")
    common = _read("h3sd_common.js")

    assert "overwrite_globals" in pack_js, "导入请求体里必须带 overwrite_globals"
    assert "overwriteGlobals" in pack_js, "导入函数要接住勾选结果"
    # 确认框要能提供勾选框，且不传 checkbox 时仍返回布尔值（老调用点不受影响）。
    assert "checkbox" in common, "confirmDialog 要支持可选的勾选框"


def test_pack_js_reads_the_report_fields_the_backend_returns():
    """导入报告里展示的字段必须和后端返回的键名一一对上。"""

    pack_js = _read("h3sd_pack.js")
    for field in (
        "added_shots",
        "added_materials",
        "globals_kept",
        "global_prompt",
        "missing",
        "dropped_sections",
        "skipped",
    ):
        assert field in pack_js, f"导入报告没展示 {field}"


def test_shot_editor_offers_a_take_selector_under_the_mode_bar():
    """中栏模式栏下面要有「续镜基准」：菜单名 + 下拉 + 刷新。

    下拉只列**上一镜的 TAKE 成片**（磁盘扫描结果，不是账本——账本会留着
    已删掉的 Take），默认选中最新那一条；选最新＝不写死，跟着最新走。
    """

    js = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    assert "续镜基准" in js
    # 建在中栏编辑器里，且紧跟在模式栏之后（不在右栏分镜参数里）。
    assert "buildPrevTakeBar" in js
    assert "editor.append(prevTakeBar)" in js
    assert "buildPrevTakeRow" not in js, "右栏那一份已经搬到中栏"
    assert "continuityRow.after(prevTakeRow)" not in js
    # 候选来自成片库索引 + 「刷新」重扫。
    assert "previousShotTakes" in js
    assert "/h3sd/library/entries" in js
    assert "/h3sd/library/rebuild" in js
    assert "prev_output" in js
    # 没有「自动」伪选项：下拉里只有真实 Take，默认选最新的那条。
    assert "上一镜还没有成片" in js
    # 状态归一化要认得这个字段（导演包跨机器只带文件名）。
    assert "mergePrevOutput" in common
    assert "prev_output: null" in common
