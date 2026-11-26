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
    for field in ("prompt_rows", "movement_focus", "usage_tweaks", "audio_mode"):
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
    # 素材微调：状态镜像 + 两栏面板。
    assert "usage_tweaks" in common
    assert "usage_tweaks" in usage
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
