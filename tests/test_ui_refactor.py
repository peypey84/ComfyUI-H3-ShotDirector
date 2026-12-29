"""界面改造契约（用户这一轮提的 5 条）。

本机没有浏览器，界面只能做**源码级**静态体检。这里把「用户看得见的地方」
钉成契约，改坏了会有测试拦着：

* 主体参考素材：固定两行（参考人物 / 参考背景），点输入框下拉点选、可复选，
  微调提示词框跟在行内；
* 全局参数默认展开、最终提示词默认收起；
* 衔接方式与声音模式都在右栏「分镜参数」里，段间引导的设置项紧跟其后；
* 右栏所有框体等宽等距；
* 提示词框的默认高度＝旁边下拉框的高度（34px）。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_web_layout_contract import _compact, _css_rule, _read  # noqa: E402


# --------------------------------------------------------------------------- #
# 1. 主体参考素材：固定两行 + 下拉可复选 + 微调框在行内
# --------------------------------------------------------------------------- #
def test_subject_panel_is_a_list_of_rows():
    """主体面板是**逐条添加**的清单：可增可删，不再是固定两行。"""

    usage = _read("h3sd_usage.js")
    assert "＋ 添加主体" in usage, "面板要能逐条添加主体"
    assert "subjects" in usage, "主体清单存在 shot.subjects 上"
    assert "rows.push(" in usage, "添加主体要往清单里追加一行"
    assert "rows.splice(" in usage, "删除主体要把这一行摘掉"
    # 旧的「固定两行 / 三选一用途」必须下线。
    assert "const BUCKETS =" not in usage, "固定两行的行定义要下线"
    assert "USAGE_ROLE_OPTIONS" not in usage, "主体参考素材不再用三选一用途下拉"


def test_subject_row_has_name_type_and_description():
    """一行三部分：名称（可编辑）＋ 类型（官方四类下拉）＋ 描述。"""

    usage = _read("h3sd_usage.js")
    assert "subject.name = nameInput.value" in usage, "名称必须可编辑并写回主体"
    assert "subject.category = value" in usage, "类型必须写回主体"
    assert "subject.description = value" in usage, "描述必须写回主体"
    assert "subjectCategoryOptions()" in usage, "类型下拉取官方四类（不硬编码第二份）"
    assert "effectiveSubjects" in usage, "有效主体的判定要有一份实现"
    assert "h3sd-subject-index" in usage, "行内要显示有效编号"


def test_subject_picker_opens_a_multi_select_dropdown():
    """点输入框展开下拉清单，可多选：不是原生单选下拉。"""

    usage = _read("h3sd_usage.js")
    assert "h3sd-picker-field" in usage, "参考图要用一个可点击的输入框"
    assert "h3sd-picker-menu" in usage, "点输入框要展开下拉清单"
    assert "h3sd-picker-item" in usage, "下拉清单里要能逐项点选"
    assert "togglePicture" in usage, "点选要能反复切换（可复选）"
    assert "subject.pool_ids" in usage, "参考图要写回这个主体的绑定列表"


def test_subject_panel_columns_are_fixed():
    """同组多行控件列宽固定：名称 / 类型 / 描述 / 删除。"""

    main = _read("h3_shot_director.js")
    match = re.search(r"\.h3sd-subject-row\{([^}]*)\}", main)
    assert match, "主体行要有固定的列宽"
    body = match.group(1).replace(" ", "")
    assert "grid-template-columns:104px148pxminmax(0,1fr)auto" in body


def test_mention_menu_puts_subjects_first():
    """@ 候选：主体在前、素材在后。"""

    common = _read("h3sd_common.js")
    assert "export function subjectMentions" in common, "主体候选要有一份实现"
    match = re.search(r"export function shotMentions\([^)]*\)\s*\{([^}]*)", common, re.S)
    assert match, "逐镜提及表要有一份实现"
    assert "subjectMentions(state, shot)" in match.group(1), "主体候选必须排在素材前面"


def test_mention_blocks_can_be_deleted_whole():
    """@ 引用整块删除：块区间计算 + 退格/删除拦截 + 双击整块选中。"""

    common = _read("h3sd_common.js")
    assert "export function mentionBlocks" in common, "要有块区间计算"
    assert "deleteMentionBlock" in common, "退格/删除要拦下来整块删"
    assert 'addEventListener("dblclick"' in common, "双击要能整块选中"
    assert "mentionBlocks(input.value, mentions())" in common, "块边界要用同一张别名表"


def test_usage_selection_turns_the_material_on():
    """选中的素材必须**开启**：绑着不开的话，提示词里根本不会出现它。"""

    usage = _read("h3sd_usage.js")
    assert "enableMaterialSlot" in usage, "选中素材要绑定并开启素材位"
    assert "releaseMaterialSlot" in usage, "取消选择要把素材从本镜摘掉"


# --------------------------------------------------------------------------- #
# 2. 默认展开 / 默认收起
# --------------------------------------------------------------------------- #
def test_global_params_open_by_default():
    """全局参数默认展开。"""

    main = _read("h3_shot_director.js")
    assert re.search(r"globalDrawer\.open\s*=\s*true", main), "全局参数必须默认展开"


def test_shot_settings_drawer_open_by_default():
    """镜头设定抽屉默认展开（新建分镜直接看到 5 个镜头参数）。"""

    main = _read("h3_shot_director.js")
    assert "lensDrawer" in main, "镜头设定抽屉不能删"
    assert re.search(r"lensDrawer\.open\s*=\s*true", main), "镜头设定抽屉必须默认展开"


def test_final_prompt_drawer_collapsed_by_default():
    """最终提示词默认不展开。"""

    main = _read("h3_shot_director.js")
    assert "previewDrawer" in main, "最终提示词抽屉不能删"
    assert not re.search(r"previewDrawer\.open\s*=\s*true", main), "最终提示词必须默认收起"


# --------------------------------------------------------------------------- #
# 3. 分镜参数 / 全局参数：归位与对齐
# --------------------------------------------------------------------------- #
def test_continuity_and_audio_live_in_shot_params():
    """衔接方式与声音模式都在右栏「分镜参数」里（现在是「可覆盖」参数行）。"""

    main = _read("h3_shot_director.js")
    shot_block = main.split('const shotDrawer = el("details"', 1)
    assert len(shot_block) == 2, "右栏要有分镜参数抽屉"
    shot = shot_block[1].split("const globalDrawer", 1)[0]
    assert 'overrideRow("衔接方式"' in shot, "衔接方式要放进分镜参数"
    assert 'overrideRow("声音模式"' in shot, "声音模式要放进分镜参数"
    # 旧的散装位置必须下线：右栏顶上单独一个衔接方式、编辑区里的声音下拉。
    assert 'param("衔接方式"' not in main, "右栏顶上不该再单挂一个衔接方式"
    assert "shotAudioControl" not in main, "编辑区不该再有声音下拉"


def test_continuity_change_redraws_the_inspector():
    """改衔接方式必须重画右栏：否则段间引导的设置项不会冒出来。"""

    main = _read("h3_shot_director.js")
    index = main.find("function overrideRow")
    assert index >= 0, "要能找到「可覆盖参数行」的实现"
    block = main[index : index + 2400]
    assert "renderInspector()" in block, "改参数必须重画右栏"
    assert 'overrideRow("衔接方式"' in main, "衔接方式要走这条统一的路"


def test_segment_context_settings_are_inside_shot_params():
    """段间引导的设置项要出现在分镜参数里（而不是右栏最底下的另一个抽屉）。"""

    main = _read("h3_shot_director.js")
    assert "function segmentContextBlock" in main, "段间引导要有独立的设置块"
    assert "segmentContextBlock({ overridable: true })" in main, "分镜参数里要挂上这个设置块"
    assert "segmentContextBlock({ overridable: false })" in main, "全局参数里也要挂上这个设置块"
    for label in ("上下文帧数", "引导方式", "重绘幅度", "保完整"):
        assert label in main, f"段间引导缺少设置项：{label}"
    # 「引用上段」开关已取消：硬切改由「独立分镜」那一档表达。
    assert 'toggleRow("引用上段"' not in main, "「引用上段」开关必须下线"
    # 旧的独立抽屉必须下线。
    assert 'el("summary", "", "段间引导（运动上下文）")' not in main, "段间引导不该再是单独的抽屉"


def test_global_continuity_mode_is_normalised():
    """旧状态里的四档文案读进来要迁移成新五档，否则全局下拉会变成空白。"""

    common = _read("h3sd_common.js")
    assert "export function normaliseContinuityMode" in common, "缺少衔接方式归一化函数"
    assert "base.globals.continuity_mode = normaliseContinuityMode" in common, (
        "全局衔接方式必须走归一化，否则旧状态下拉选不中任何一项"
    )
    # 逐镜那一项也要走归一化。
    assert "value.mode = normaliseContinuityMode(value.mode)" in common, (
        "逐镜衔接方式必须走归一化"
    )


def test_inspector_boxes_are_uniform():
    """右栏所有框体：宽度一致、间距一致。"""

    main = _read("h3_shot_director.js")
    body = _compact(_css_rule(main, ".h3sd-inspector-body"))
    assert "display:grid" in body, "右栏要用 grid 排版"
    assert "gap:12px" in body, "右栏框体间距要统一"
    children = _compact(_css_rule(main, ".h3sd-inspector-body>*"))
    assert "margin:0" in children, "右栏子框体的外边距要归零（交给 gap）"


# --------------------------------------------------------------------------- #
# 6. 两个参数框：一对孪生面板
# --------------------------------------------------------------------------- #
#: 分镜参数与全局参数一一对应的九项：数量、顺序、控件都要一样。
TWIN_PAIRS = (
    ("衔接方式", "全局衔接方式"),
    ("声音模式", "全局声音模式"),
    ("视频时长（秒）", "全局视频时长（秒）"),
    ("质量步数", "全局质量步数"),
    ("画面比例", "全局画面比例"),
    ("分辨率", "全局分辨率"),
    ("随机种子", "全局随机种子"),
    ("生成策略", "全局生成策略"),
    ("参考素材策略", "全局参考素材策略"),
)


def _shot_block(main: str) -> str:
    parts = main.split('const shotDrawer = el("details"', 1)
    assert len(parts) == 2, "右栏要有分镜参数抽屉"
    return parts[1].split("const globalDrawer", 1)[0]


def _global_block(main: str) -> str:
    parts = main.split("const globalDrawer", 1)
    assert len(parts) == 2, "右栏要有全局参数抽屉"
    return parts[1]


def test_two_param_boxes_have_the_same_items():
    """两个框的设置项数量与位置必须完全一样（用户这一轮的反馈）。"""

    main = _read("h3_shot_director.js")
    shot = _shot_block(main)
    glob = _global_block(main)
    shot_positions = []
    global_positions = []
    for shot_label, global_label in TWIN_PAIRS:
        assert f'"{shot_label}"' in shot, f"分镜参数缺少设置项：{shot_label}"
        assert f'"{global_label}"' in glob, f"全局参数缺少设置项：{global_label}"
        shot_positions.append(shot.index(f'"{shot_label}"'))
        global_positions.append(glob.index(f'"{global_label}"'))
    assert shot_positions == sorted(shot_positions), "分镜参数的九项顺序不能乱"
    assert global_positions == sorted(global_positions), "全局参数的九项顺序不能乱"


def test_both_param_boxes_end_with_a_full_width_item():
    """两个框的最后一项都占满整行：收尾也要一样。"""

    main = _read("h3_shot_director.js")
    assert 'shotGrid.lastElementChild?.classList.add("h3sd-span-all")' in main
    assert 'globalGrid.lastElementChild?.classList.add("h3sd-span-all")' in main
    # 「全局生成模式」与「分镜参数 → 生成模式」必须同宽：第一行各占一列，
    # 不能让全局独占整行而逐镜只占半行（菜单大小不一致）。
    assert "globalGrid.firstElementChild?.classList.add" not in main
    shot_first = main.split('overrideRow("生成模式"', 1)[1].split("const continuityRow", 1)[0]
    global_first = main.split('field("全局生成模式"', 1)[1].split("conflictField(", 1)[0]
    assert "select(" in global_first and "modeOptions()," in global_first
    assert "select(modeOptions()," in shot_first


def test_follow_checkbox_sits_on_the_label_row():
    """「跟随全局」勾选框在标题行里：标题 + 问号 + 勾选框。"""

    main = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    assert "function overrideRow" in main, "要有「可覆盖参数行」"
    block = main.split("function overrideRow", 1)[1][:2400]
    assert 'el("input", "h3sd-follow")' in block, "勾选框要跟在标题后面"
    assert "labelExtra: follow" in block, "勾选框要挂到标签节点上"
    assert "function labelNode(label, hint, extra)" in common, "标签节点要能带附加件"
    assert "node.appendChild(extra)" in common, "标签节点要把勾选框放进同一行"


def test_follow_checkbox_and_full_row_styles():
    """勾选框与整行占位的样式：控件不撑布局，末项占满整行。"""

    main = _read("h3_shot_director.js")
    follow = _compact(_css_rule(main, ".h3sd-follow"))
    assert "width:12px" in follow, "勾选框要小，不能撑标题行"
    assert "flex:00auto" in follow, "勾选框不能被拉伸"
    span = _compact(_css_rule(main, ".h3sd-span-all"))
    assert "grid-column:1/-1" in span, "末项要占满整行"
    block = _compact(_css_rule(main, ".h3sd-context-block"))
    assert "padding:9px0" in block, "段间引导块左右不留内边距，才能与上面九项对齐"


def test_global_panel_has_its_own_continuity_mode():
    """全局框要有自己的「全局衔接方式」，逐镜不勾时才用这一档。"""

    main = _read("h3_shot_director.js")
    glob = _global_block(main)
    # 这一栏现在裹在 conflictField 里：冲突时只把控件边框变红，
    # 标签字体与背景都不动 → 断言不能再钉死 field("全局衔接方式")。
    assert '"全局衔接方式"' in glob, "全局参数要有全局衔接方式"
    assert (
        'conflictField("全局衔接方式"' in glob
        or 'field("全局衔接方式"' in glob
    ), "全局衔接方式要用 conflictField 包装（冲突时只把边框变红）"
    assert "state.globals.continuity_mode" in glob, "全局衔接方式要读写全局状态"
    common = _read("h3sd_common.js")
    assert "export function effectiveContinuityMode" in common, "要能算出本镜实际生效的衔接方式"
    assert "export function effectiveContextSettings" in common, "要能算出本镜实际生效的段间引导参数"


# --------------------------------------------------------------------------- #
# 7. 入口卡尺寸锁定（用户反馈：点一下深蓝框体就变大小）
# --------------------------------------------------------------------------- #
def test_entry_card_size_is_pinned():
    """入口卡必须写死像素宽高，不能用百分比跟着 DOM widget 盒子走。

    盒子宽度按节点尺寸算，卡片再用百分比撑盒子 → 两者互相依赖成反馈环，
    点一下量到收缩值（实测 500px → 243px）就再也回不去。
    """

    main = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    assert "export const ENTRY_WIDGET_MARGIN" in common, "要有 widget 留白常量"
    rule = _compact(_css_rule(main, ".h3sd-entry"))
    assert "width:100%" not in rule, "入口卡不能用百分比宽度（会跟盒子形成反馈环）"
    assert "height:286px" in rule, "入口卡高度要固定"
    assert "root.style.width" in main, "入口卡宽度要写死成像素"
    assert "root.style.height" in main, "入口卡高度要写死成像素"
    assert "lockCardSize" in main, "要有把卡片尺寸重新写死的函数"


def test_entry_node_size_is_locked():
    """节点本身也不许被拖角改大小；算出来永远是锁定值。"""

    main = _read("h3_shot_director.js")
    assert "node.resizable = false" in main, "节点不许拖角改大小"
    assert "node.computeSize = (out)" in main, "节点尺寸的计算结果要锁死"
    assert "const locked = [ENTRY_SIZE[0], ENTRY_SIZE[1]];" in main, "锁定值必须是 ENTRY_SIZE"


# --------------------------------------------------------------------------- #
# 4. 提示词框：样式统一 + 默认高度对齐
# --------------------------------------------------------------------------- #
def test_prompt_boxes_use_the_parameter_metrics():
    """全局提示词、分镜提示词、运镜焦点、微调提示词：同一套尺寸与行距。"""

    main = _read("h3_shot_director.js")
    prompt = _compact(_css_rule(main, ".h3sd-prompt"))
    assert "min-height:34px" in prompt, "提示词框默认高度＝34px（与下拉框一样）"
    assert "font:13px/1.45" in prompt, "提示词框的行距要与参数框一致"
    assert "padding:6px10px" in prompt, "提示词框的内边距要与参数框一致"
    highlight = _compact(_css_rule(main, ".h3sd-highlight"))
    assert "font:13px/1.45" in highlight, "高亮镜像层的字号行距必须与文本框一致"
    assert "padding:6px10px" in highlight, "高亮镜像层的内边距必须与文本框一致"


def test_prompt_box_starts_with_one_row():
    """文本框初始行数＝1：textarea 默认 2 行会比旁边的下拉框高一截。

    但**内容里有多行**时要按行数给足：切换分镜会重建框（新框还没进 DOM，
    量不到内容高度），只给一行的话多行内容切回来就看不见了。
    """

    common = _read("h3sd_common.js")
    assert "input.rows = Math.max(1, Number(rows) || 1" in common, "提示词框要默认一行"
    assert "contentRows" in common, "多行内容要按行数给足初始高度"
    assert "rows = 1," in common, "promptBox 的 rows 默认值是 1"


def test_movement_focus_and_shot_prompt_share_the_same_height():
    """运镜焦点框与分镜提示词框的默认高度都＝左边控件的 34px。"""

    main = _read("h3_shot_director.js")
    row = _compact(_css_rule(main, ".h3sd-prompt-row .h3sd-prompt"))
    assert "min-height:34px" in row, "分镜提示词框默认高度＝左边时间轴框的高度"
    # 运镜焦点用的是同一个 promptBox（默认 min-height 34px），不用单独写死。
    assert 'field("运镜焦点"' in main, "运镜焦点框还在"
    assert "movement_focus" in main, "运镜焦点仍然写进状态"


# --------------------------------------------------------------------------- #
# 5. 工具本身
# --------------------------------------------------------------------------- #
def test_js_syntax_checker_exists():
    """前端有真语法体检工具（没有 node 也能查出编译不过的文件）。"""

    path = Path(__file__).resolve().parent / "check_js_syntax.py"
    assert path.is_file(), "缺少 check_js_syntax.py"
    source = path.read_text(encoding="utf-8")
    assert "new Function(code)" in source, "语法体检要用真解析，不能只数括号"
    assert "--dump-dom" in source, "语法体检要借无头浏览器跑"
