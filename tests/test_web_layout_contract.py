"""前端布局契约（§15.1 八条硬规则的静态体检）。

本机没有 node，做不了 ``node --check``，也跑不了浏览器。
所以这里用源码级断言把「去掉说明文字后必须整齐紧凑」里**能被静态检查**的部分钉死：

* 问号图标与标签同基线（label 用 flex 居中，图标固定尺寸）；
* tooltip 是挂在 body 上的 fixed 单例浮层，**不进入文档流**（悬浮时不引起布局跳动，
  也不会被中栏裁掉或盖住）；
* 参数区不再残留 ``.h3sd-note`` 说明段落（不留空档）；
* 段落级长说明搬进了「? 帮助抽屉」；
* 控件等高的关键 CSS 值在位。
"""

from __future__ import annotations

import re
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"

WEB_FILES = (
    "h3_shot_director.js",
    "h3sd_common.js",
    "h3sd_usage.js",
    "h3sd_pool.js",
    "h3sd_materials.js",
    "h3sd_library.js",
    "h3sd_pack.js",
)


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError(f"前端文件不存在：{name}")
    return path.read_text(encoding="utf-8")


def _all_sources() -> str:
    return "\n".join(_read(name) for name in WEB_FILES)


def _js_string_literals(source: str) -> list[str]:
    """取出 JS 源码里的字符串字面量。

    这个项目的 CSS 是写在 JS 字符串里的（``style.textContent = [...]``），
    不先把字面量抽出来，就没法按 CSS 选择器去匹配规则。
    """

    literals: list[str] = []
    index = 0
    length = len(source)
    while index < length:
        char = source[index]
        if char in "\"'`":
            quote = char
            index += 1
            buffer: list[str] = []
            while index < length:
                current = source[index]
                if current == "\\":
                    if index + 1 < length:
                        buffer.append(source[index + 1])
                        index += 2
                        continue
                    index += 1
                    continue
                if current == quote:
                    index += 1
                    break
                buffer.append(current)
                index += 1
            literals.append("".join(buffer))
            continue
        index += 1
    return literals


def _css_rule(source: str, selector: str) -> str:
    """取出一条 CSS 规则的声明。

    选择器常常是逗号分隔的组合选择器（``.h3sd-select,.h3sd-input{...}``），
    所以按「选择器列表里含有目标选择器」来匹配，而不是按整串字面量。
    同一个选择器可能出现在多条规则里（例如一条管边框、一条管高度），
    这里把**所有**命中规则的声明拼起来——等价于浏览器里算出来的最终样式。
    """

    parts: list[str] = []
    for literal in _js_string_literals(source):
        # 先去掉 CSS 注释：正则抓的是「上一条 } 到这条 { 之间」的全部文字，
        # 注释留在中间就会混进选择器，规则就再也匹配不上了。
        cleaned = re.sub(r"/\*.*?\*/", " ", literal, flags=re.S)
        for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", cleaned):
            selectors = [part.strip() for part in match.group(1).split(",")]
            if selector in selectors:
                parts.append(match.group(2))
    if not parts:
        raise AssertionError(f"找不到 CSS 规则：{selector}")
    return "\n".join(parts)


def _compact(text: str) -> str:
    """去掉空格：CSS 里 ``flex:0 0 auto`` 与 ``flex:00auto`` 是同一条。"""

    return re.sub(r"\s+", "", text)


# --------------------------------------------------------------------------- #
# 规则 1 / 2：问号图标与 tooltip
# --------------------------------------------------------------------------- #
def test_hint_icon_component_exists():
    """``hintIcon(text)`` 要产出 ``h3sd-hint`` 图标，且能接受动态文案。"""

    common = _read("h3sd_common.js")
    assert "export function hintIcon" in common, "缺少 hintIcon 组件"
    assert "h3sd-hint" in common, "问号图标要用 h3sd-hint 类"
    # 动态说明（函数形式）：「跟随全局：{当前值}」这类会变的文案。
    assert 'typeof text === "function"' in common, "hintIcon 要支持传函数"


def test_hint_icon_does_not_take_a_row():
    """图标不占行、不撑布局：固定尺寸 + 不伸缩。"""

    common = _read("h3sd_common.js")
    rule = _compact(_css_rule(common, ".h3sd-hint"))
    assert "flex:00auto" in rule, "问号图标不能被拉伸"
    assert "width:13px" in rule, "问号图标要固定宽度"
    assert "height:13px" in rule, "问号图标要固定高度"
    assert "border-radius:50%" in rule, "问号图标要画成圆形"


def test_hint_tooltip_is_fixed_single_instance():
    """tooltip 必须是挂在 body 上的 fixed 单例。

    旧方案：浮层绝对定位挂在问号底下，右栏问号往左一展开就伸到中栏底下，
    还被中栏的框体盖住（用户反馈）。现在浮层独立挂在 body 上、用 fixed 定位，
    由 JS 摆位并夹在视口内，因此盖得住所有面板。
    """

    common = _read("h3sd_common.js")
    rule = _compact(_css_rule(common, ".h3sd-hint-pop"))
    assert "position:fixed" in rule, "tooltip 必须 fixed 定位，不能挂在问号底下"
    assert "z-index:" in rule, "tooltip 要压在上层"
    assert "max-width:" in rule and "320px" in rule, "tooltip 要限宽并可换行"
    assert "white-space:pre-line" in rule, "tooltip 要按换行渲染（参考与本工作台两行）"
    # 浮层挂在 body 上，不挂在问号里：往左展开时不会被中栏裁掉或盖住。
    assert "document.body.appendChild(hintPop)" in common, "提示浮层要挂在 body 上"
    assert "function placeHintPop" in common, "提示浮层要由 JS 摆位并夹在视口内"
    assert "placeHintPop(anchor, pop)" in common, "摆位函数要按问号锚点定位"
    # 旧的「相对问号右对齐」方案作废：它正是把提示伸到中栏底下的原因。
    assert ".h3sd-inspector .h3sd-hint-pop" not in common, "右栏右对齐规则要作废（会伸进中栏）"
    assert ":hover>.h3sd-hint-pop" not in common, "显示/隐藏改由 JS 控制，不再靠 CSS hover"


def test_reference_hints_are_stacked():
    """参数提示优先用参考工作流的描述；与本工作台有合并的叠加成两行。"""

    common = _read("h3sd_common.js")
    main = _read("h3_shot_director.js")
    assert "export function hintText" in common, "缺少 hintText 组件"
    assert "参考工作流：" in common and "本工作台：" in common, "叠加格式要标出两段来源"
    assert "const REF_HINTS" in main, "缺少参考工作流文案表"
    for key in (
        "aspectRatio",
        "audioMode",
        "refImageSize",
        "shotDuration",
        "continuityMode",
        "continuityRedraw",
        "continuityKeepTail",
        "segmentContinuity",
        "startSlot",
        "endSlot",
        "commonPrompt",
        "shotPrompt",
    ):
        assert key in main, f"参考文案缺 {key}"
    # 关键参数必须真的用上参考文案（不是只把表摆在那儿）。
    for key in ("REF_HINTS.audioMode", "REF_HINTS.refImageSize", "REF_HINTS.aspectRatio"):
        assert key in main, f"{key} 没有接到界面上"


def test_hint_text_must_be_wrapped_in_hint_icon():
    """``hintText`` 返回的是**字符串**，必须包进 ``hintIcon`` 才能插进 DOM。

    直接 ``appendChild(hintText(...))`` 会抛
    ``parameter 1 is not of type 'Node'``：工作台中栏整个渲染不出来，
    而语法检查、导入检查、未定义名扫描全都发现不了——只有真浏览器点得出来。
    """

    for name in WEB_FILES:
        source = _read(name)
        assert not re.search(r"appendChild\(\s*hintText", source), (
            f"{name}：hintText 返回字符串，不能直接 appendChild 进 DOM"
        )
        assert not re.search(r"\.append\(\s*hintText", source), (
            f"{name}：hintText 返回字符串，不能直接 append 进 DOM"
        )


def test_footer_progress_bars_share_fixed_columns():
    """底栏两条进度条必须用**固定列宽**，否则两条条一长一短。

    之前标签列是 ``minmax(88px,auto)``（跟着内容走）：上面一行文案短、下面一行长，
    两行的进度条起点和长度就错开了（用户反馈：上下两个进度条长度不一）。
    """

    main = _read("h3_shot_director.js")
    rule = _compact(_css_rule(main, ".h3sd-progress-stack .h3sd-progress"))
    assert "minmax(88px,auto)" not in rule, "标签列不能按内容自适应（两条条会不等长）"
    assert "128px" in rule, "标签列要固定宽度"
    assert "42px" in rule, "百分比列要固定宽度"
    assert "h3sd-progress-pct" in main, "百分比要单独占一格（上下两条才能对齐）"


def test_shot_progress_bar_always_shows_percentage():
    """分镜（本镜）进度条必须显示百分比。

    之前用 ``hidePercent`` 把百分比藏了，而标签里的百分比又只在采样阶段才有，
    于是加载权重、条件构建这些阶段**一个数字都看不到**（用户反馈：百分比不见了）。
    """

    main = _read("h3_shot_director.js")
    # 只查代码形态，注释里提到这个词不算。
    assert "hidePercent: true" not in main, "hidePercent 已作废：进度条必须显示百分比"
    assert "options.hidePercent" not in main, "hidePercent 已作废：进度条必须显示百分比"
    assert "h3sd-progress-pct" in main, "进度条要有独立的百分比元素"


def test_continuity_options_are_never_greyd_out():
    """衔接方式下拉**永远不置灰**：模式优先，冲突由提示行指出，改哪一边由用户决定。

    旧行为：与本镜镜头模式冲突的档位被置灰，换模式时还会自动把档位改掉。
    新行为：五个模式永远可点、五档永远可选；系统不替用户做决定。
    """

    common = _read("h3sd_common.js")
    main = _read("h3_shot_director.js")
    assert "export function allowedContinuityModesForShot" in common, "缺少反向映射"
    assert "高级多参续镜: [\"Ref2VA\"]" in common, "高级多参续镜必须与多参续镜同规则（锁多参模式）"
    # 置灰与自动纠正都必须彻底消失
    assert "!allowedContinuityModesForShot(current.mode).includes(value)" not in main, "逐镜下拉不该再置灰"
    assert "!globalContinuityAllowed(value)" not in main, "全局下拉不该再置灰"
    assert "allowedContinuityModesForShot(code)" not in main, "换模式不该再自动纠正衔接方式"
    assert "allowedContinuityModesForShot" not in main, "主文件不该再依赖反向映射做置灰"
    assert "modeButton.disabled" not in main, "模式栏不该再置灰"


def test_the_conflict_notice_only_changes_the_border():
    """冲突提示行**只把边框改成红色**：字体颜色与背景颜色保持现状不变。"""

    main = _read("h3_shot_director.js")
    rule = _compact(_css_rule(main, ".h3sd-notice.h3sd-conflict-notice"))
    assert "border-color:var(--h3sd-danger)" in rule, "冲突提示行没有把边框改成红色"
    assert "background" not in rule, "冲突提示行不该改背景色"
    assert not re.search(r"(?<![-\w])color\s*:", rule), "冲突提示行不该改字体颜色"


def test_the_field_error_only_changes_the_control_border():
    """出错的设置框：只改控件边框，标签与背景不动。"""

    main = _read("h3_shot_director.js")
    rule = _compact(_css_rule(main, ".h3sd-field-error .h3sd-select"))
    assert "border-color:var(--h3sd-danger)" in rule, "出错的设置框没有红边框"
    assert "background" not in rule, "出错的设置框不该改背景"


def test_shot_cards_carry_a_source_badge_and_a_conflict_border():
    """镜头轨卡片：来源徽标（全局/自定）+ 自定浅黄边框 + 冲突红框。"""

    main = _read("h3_shot_director.js")
    own = _compact(_css_rule(main, ".h3sd-shotcard.own"))
    assert "border-color:#c8a44a" in own, "自定分镜的浅黄边框不在"
    conflict = _compact(_css_rule(main, ".h3sd-shotcard.conflict"))
    assert "border-color:var(--h3sd-danger)" in conflict, "冲突镜头的红边框不在"
    badge = _compact(_css_rule(main, ".h3sd-shotcard-badge"))
    assert "position:absolute" in badge, "徽标要绝对定位，不占版面"
    assert 'globalShot ? "全局" : "自定"' in main, "镜头轨徽标没有区分全局分镜与自定分镜"
    # 边框优先级：冲突红 > 选中青 > 自定浅黄 > 默认深色（靠书写顺序生效）。
    assert main.index(".h3sd-shotcard.conflict{border-color") > main.index(".h3sd-shotcard.own{border-color"), "冲突红框必须写在浅黄之后"
    assert main.index(".h3sd-shotcard.conflict{border-color") > main.index(".h3sd-shotcard.active{border-color"), "冲突红框必须写在选中青之后"


def test_the_conflict_guidance_is_read_only():
    """冲突指引**只读**：不给批量改写按钮，改哪一边由用户决定。"""

    main = _read("h3_shot_director.js")
    start = main.index('el("div", "h3sd-notice info h3sd-conflict-notice")')
    end = main.index("editor.append(notice);", start)
    block = main[start:end]
    assert "button(" not in block, "冲突指引里不该有改写按钮"
    assert "可以改成" in block, "冲突指引没有给出可以改成哪几档"
    assert "continuityEffect(" in block, "冲突指引没有说明各档位的后果"


def test_the_conflict_notice_only_shows_the_current_shot():
    """中栏的冲突提示**只显示本镜的**：别的镜头有冲突不在中栏刷屏。

    别的镜头有冲突时，那一镜的卡片会标红、生成按钮会被拦停，
    中栏只负责把「本镜」这一个问题说清楚。
    """

    main = _read("h3_shot_director.js")
    start = main.index('el("div", "h3sd-notice info h3sd-conflict-notice")')
    head = main.rindex("const conflicts = continuityConflicts(state)", 0, start)
    line = main[head : main.index(chr(10), head)].strip()
    assert ".filter((item) => item.index === activeIndex)" in line, (
        "中栏冲突提示必须只显示本镜的冲突"
    )


def test_the_camera_focus_box_hides_its_scrollbar():
    """运镜焦点的框只有一行高：占位文案换行会顶出一条竖滚动条，必须藏掉。

    那条滚动条纯属观感问题（框本身没坏），但用户一眼就看见了。
    """

    main = _read("h3_shot_director.js")
    assert "h3sd-prompt-nobar" in main, "运镜焦点没有用无滚动条的样式"
    rule = _compact(_css_rule(main, ".h3sd-prompt-nobar .h3sd-prompt"))
    assert "scrollbar-width:none" in rule, "运镜焦点的滚动条没有藏掉"
    assert "h3sd-prompt-nobar" in main, "运镜焦点没有挂上无滚动条的类"


def test_the_generate_button_is_blocked_while_conflicts_remain():
    """有冲突时不能开始生成：按钮置灰 + 点击时再拦一道（前端），后端还有一道。"""

    main = _read("h3_shot_director.js")
    assert 'runButton.disabled = current.phase === "stopping" || blocking.length > 0;' in main, "生成按钮没有在冲突时置灰"
    assert "const blocking = continuityConflicts(state).filter((item) =>" in main, "生成按钮没有算冲突"
    assert "有冲突还没改" in main, "点击生成时没有再拦一道"

    # 禁用状态必须在**状态一变就重算**：
    # 只在运行态同步（syncRuntime）里算一次的话，用户改完衔接方式，
    # 按钮看上去还是可点的——那等于没拦（真浏览器实测才发现）。
    # renderEditor 的签名以后可能带参数（48.18 加了 options.resetScroll），
    # 所以这里只匹配函数头，不写死括号。
    start = main.index("function renderEditor(")
    end = main.index("function renderInspector() {", start)
    assert "lockRunButtonOnConflict();" in main[start:end], "改完状态没有重算冲突禁用状态"

def test_select_supports_disabled_options():
    """``select`` 要能把选项置灰：被限制的档位看得见，但选不了。"""

    common = _read("h3sd_common.js")
    assert "entry.disabled = true" in common, "select 必须支持把选项置灰"


def test_mode_gated_options_are_greyd_out():
    """只在多参模式下生效的选项，别的模式要置灰。"""

    main = _read("h3_shot_director.js")
    assert 'current.mode !== "Ref2VA"' in main, "宫格与参考素材策略没有按模式置灰"


def test_hint_icon_stops_pointer_propagation():
    """图标自己吃掉 pointerdown：否则在 ComfyUI 画布上一点就变成拖拽节点。"""

    common = _read("h3sd_common.js")
    assert "pointerdown" in common and "stopPropagation" in common, (
        "问号图标要阻止 pointerdown 冒泡"
    )


def test_labels_are_flex_so_the_icon_shares_the_baseline():
    """label 改 flex 居中：图标与标签文字同一基线。"""

    main = _read("h3_shot_director.js")
    for selector in (".h3sd-field label", ".h3sd-param label"):
        rule = _compact(_css_rule(main, selector))
        assert "display:flex" in rule, f"{selector} 要用 flex 排布"
        assert "align-items:center" in rule, f"{selector} 要让图标与文字同基线"


# --------------------------------------------------------------------------- #
# 规则 3：不留空档
# --------------------------------------------------------------------------- #
def test_note_paragraphs_are_gone():
    """参数区的说明段落整体移除：``.h3sd-note`` 不该再被用。"""

    source = _all_sources()
    assert "h3sd-note" not in source, "还有 .h3sd-note 说明段落，会留下空档"


# --------------------------------------------------------------------------- #
# 规则 4：控件等高
# --------------------------------------------------------------------------- #
def test_controls_have_equal_height():
    common = _read("h3sd_common.js")
    main = _read("h3_shot_director.js")
    for selector in (".h3sd-select", ".h3sd-input"):
        # 样式表写在主文件里，但控件类名也可能出现在公共层（甚至注释里）。
        # 两边都找一遍：命中哪边算哪边，别靠「字符串出现在哪个文件」来猜。
        parts = []
        for source in (common, main):
            try:
                parts.append(_css_rule(source, selector))
            except AssertionError:
                continue
        if not parts:
            raise AssertionError(f"找不到控件样式：{selector}")
        rule = _compact("\n".join(parts))
        assert "height:34px" in rule, f"{selector} 要与其它控件等高"
    assert "min-height:64px" in _compact(common + main), "多行框要保持最小高度"


# --------------------------------------------------------------------------- #
# 规则 5：段落级长说明搬进帮助抽屉
# --------------------------------------------------------------------------- #
def test_help_drawer_exists_with_the_five_groups():
    """工作台右上角「?」帮助抽屉，按五个分组收录段落级长说明。"""

    main = _read("h3_shot_director.js")
    assert "h3sd-help" in main, "缺少帮助抽屉"
    for group in ("模型", "主体参考素材", "声音", "段间引导", "素材库"):
        assert group in main, f"帮助抽屉缺少分组：{group}"


# --------------------------------------------------------------------------- #
# 规则 8：断点
# --------------------------------------------------------------------------- #
def test_responsive_breakpoints_are_present():
    """1050px 两列 / 760px 单列的断点不能被改掉。"""

    main = _read("h3_shot_director.js")
    assert "1050px" in main, "缺少 1050px 断点"
    assert "760px" in main, "缺少 760px 断点"


# --------------------------------------------------------------------------- #
# 分镜进度条：逐镜推进
# --------------------------------------------------------------------------- #
def test_shot_progress_is_isolated_per_shot():
    """本镜进度必须**按镜隔离**，总进度必须**逐镜推进**。

    ComfyUI 的 progress_state 只过滤 pending 的节点，**跑完的节点会一直留在表里**
    （comfy_execution/progress.py 的 _send_progress_state）。
    以前阶段判定扫的是整张表：第一镜的 exporter 一跑完，
    后面每一镜都被判成「正在落盘 95%」——进度条卡在高位、也不归零重来，
    总进度还要等整轮跑完才一次性跳满。
    """

    main = _read("h3_shot_director.js")
    # 阶段判定必须按镜号过滤，不能再对整张表做并集判定。
    assert "function stageFromNodes(nodes, shotIndex = 0)" in main, "阶段判定必须按镜号过滤"
    assert "stageFromNodes(nodes, nextShotIndex)" in main, "阶段判定必须传当前镜号"
    assert "stageFromNodes(detail.nodes)" not in main, "阶段判定不能对整张节点表做并集判定"
    # 这一镜的导出节点跑完＝这一镜完成＝本镜进度条跳 100%。
    assert 'if (String(item?.state || "") === "finished") return "done";' in main, (
        "导出节点跑完必须判成 done（本镜进度条要跳 100%）"
    )
    # 总进度逐镜推进：导出节点跑完就记一次完成。
    assert "if (item.exported) markShotCompleted(node, Number(index));" in main, (
        "总进度必须按导出节点逐镜推进"
    )
    # 换镜必须归零重来，不能把上一镜的 95%/100% 带过来。
    assert "stagePercent: switched ? 0 : Math.max(runtime.stagePercent, shotPercent)" in main, (
        "换镜必须把本镜进度归零"
    )


# --------------------------------------------------------------------------- #
# 分镜进度条：一轮中途报错时的表达
# --------------------------------------------------------------------------- #
def test_a_failed_round_keeps_the_finished_progress():
    """一轮中途报错/被中断：**不能把已完成镜的进度清零**。

    实机那一轮：第 1 镜正常落盘，第 2 镜的 duration_trim 抛错
    （「声音长度短于目标画面，无法同步裁切」），整轮中断。
    以前 §execution_error§ 一把把 percent 清零，于是底栏同时显示
    「全部 2 镜 · 1/2」和「0%」——自相矛盾，看着像从头没跑过。
    """

    main = _read("h3_shot_director.js")
    assert 'phase: "failed",\n        label: "生成失败，请查看错误报告",' in main, (
        "失败态要写明是生成失败"
    )
    assert 'phase: "stopped",\n        label: "生成已停止",' in main, (
        "中断态要写明是已停止"
    )
    # 失败/中断后的总进度＝已完成镜数占比，不是 0。
    assert main.count("percent: completedPercent(runtime)") >= 4, (
        "失败/中断/手动停止都必须保留已完成镜的进度，不能清零"
    )
    assert 'phase: "failed", label: "生成失败，请查看错误报告", percent: 0' not in main, (
        "失败时不能再把总进度清零"
    )
    assert 'phase: "stopped", label: "生成已停止", percent: 0' not in main, (
        "中断时不能再把总进度清零"
    )


def test_the_footer_bars_say_what_actually_happened():
    """底栏本镜那一条要**如实说**是成了、炸了还是停了，不能一律写「待命」。"""

    main = _read("h3_shot_director.js")
    assert 'const idleText = current.phase === "done" ? "生成完成"' in main, (
        "跑完要写「生成完成」"
    )
    assert 'current.phase === "failed" ? "生成失败"' in main, "报错要写「生成失败」"
    assert 'current.phase === "stopped" ? "已停止"' in main, "中断要写「已停止」"
    # 失败态用红色（样式表里已有 .h3sd-progress.failed）。
    assert ".h3sd-progress.failed .h3sd-progress-track i" in main, "失败态的红色样式没了"
    assert 'failed ? " failed" : ""' in main, "底栏进度条没有接失败态样式"

