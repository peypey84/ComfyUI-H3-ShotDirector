"""总控台的提示词拼接与预览。

这个模块是纯计算：不建图、不访问文件系统、不加载任何权重。
建图（``control_desk_graph``）与界面预览（``/h3sd/prompt-preview``）都从这里
取同一份「导演台输入」，所以界面上看到的拼接结果与真正跑起来的一致。

拼接顺序固定为：

    全局提示词 → 本镜提示词 → 导演补充（景别/运镜/速度/动作幅度）
    → 禁止项 → 环境声 → 配乐

其中「全局提示词 → 本镜提示词」在状态层就合并成 ``content``；其余几段由
内核的导演台在收到输入后自行组织成最终提示词。
"""

from __future__ import annotations

import json
import re
from typing import Any, Mapping

from .control_desk_dialogue import dialogue_context, enrich_dialogue, speaker_table
from .control_desk_state import AUDIO_MODE_SOURCE, AUDIO_SOURCE_MODES, resolve_control_desk_plan
from .h3_five_mode_core import build_balanced_chinese_prompt
from .h3_reference_pack import build_reference_pack


#: 分镜的「创作方式」→ 导演台的「创作方式」。**工作台不再消费这一张表**
#: （下拉已删除），保留它只为老工作流与导演包往返不报错。
INPUT_STYLE_TO_MODE = {
    "natural": "标准导演（推荐）",
    "timeline": "时间轴分镜",
    "passthrough": "高级直通（原样使用）",
}

#: 工作台的创作方式：**只保留时间轴模式**。
#:
#: 三档不是官方参数（官方只有一种沿时间轴展开的正文结构）；在工作台里
#: 「自然描述」与「时间轴分镜」产出**逐字节相同**，只有「高级直通」真正起作用 ——
#: 而它会静默丢掉段名、指令段、全局提示词、禁止项、声景与配乐。
#: 「形态」由分行提示词的**行数**涌现：一行＝单段描述，多行＝切镜结构。
WORKBENCH_INPUT_MODE = "时间轴分镜"


#: 预览里逐段展示的字段顺序。
SECTION_ORDER = (
    ("global_prompt", "全局提示词"),
    ("shot_prompt", "分镜提示词"),
    ("shot_rows", "分镜时间轴"),
    ("content", "合并后镜头内容"),
    ("director_controls", "分镜选项（景别/运镜/速度/动作幅度）"),
    ("constraints", "禁止项"),
    ("soundscape", "环境声"),
    ("music", "配乐"),
)


def build_director_inputs(
    entry: Mapping[str, Any],
    config: Mapping[str, Any],
    context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """返回这一镜的导演台输入。

    建图与预览共用这一个函数，避免「界面看到的」与「真正送进内核的」不一致。

    ``prompt_rows`` 用 JSON 字符串传：ComfyUI 的控件值只能是字符串，
    预览与运行期再各自解回同一份行列表。
    """

    camera = config.get("camera") or {}
    sound = config.get("sound") or {}
    # 静音镜头：环境声与配乐一律写 N/A，别让模型还带着声音意图却不出音轨。
    muted = bool(config.get("mute"))
    audio_mode = str(config.get("audio_mode") or "")
    source_token = str(config.get("source_audio_token") or "")
    # 声音模式对这两段的语义完全不同（界面也按同一张表显隐）：
    #
    # * 生成声音：两段就是用户填的内容；
    # * 使用原声 / 对口型：成片音轨被整条替换，用户填的「雨声/鼓点」写了也没用 ——
    #   官方 ref 指南 §6 要求在这两段陈述与参考音频的复制关系，所以由系统按
    #   实际选中的 <Audio N> 写复制关系句，**不读**那两个被隐藏的输入框；
    # * 静音：两段都是 N/A。
    if muted:
        soundscape = "N/A"
        music = "N/A"
    elif audio_mode in AUDIO_SOURCE_MODES and str(entry.get("mode") or "Ref2VA") == "Ref2VA" and source_token:
        soundscape = (
            f"The complete soundtrack of {source_token} is reused as the final audio track, "
            "including its ambience and physical action sounds."
        )
        music = (
            f"No separate audience-only score is added; any music already present in "
            f"{source_token} is reused as is."
        )
    elif audio_mode in AUDIO_SOURCE_MODES:
        # 基础模式没有参考音频 / 本镜取不到原声：运行期会回退成生成声音，
        # 这里交空串给内核默认句，绝不把被隐藏的 environment / music 写进去。
        soundscape = ""
        music = ""
    else:
        soundscape = str(sound.get("environment") or "")
        music = str(sound.get("music") or "")

    inputs: dict[str, Any] = {
        "duration_seconds": float(config["duration_seconds"]),
        # 一律走时间轴模式：工作台不再暴露「创作方式」，形态由行数涌现。
        "input_mode": WORKBENCH_INPUT_MODE,
        "content": str(entry.get("prompt_text") or ""),
        "overall_soundscape": soundscape,
        "non_diegetic_music": music,
        "constraints": str(config.get("negative") or ""),
        "advanced_supplement": str(config.get("advanced_supplement") or ""),
        "shot_size": str(camera.get("shot_size") or "自动/未指定"),
        "camera_movement": str(camera.get("movement") or "自动/未指定"),
        "camera_speed": str(camera.get("speed") or "自动/未指定"),
        "motion_strength": str(camera.get("motion_strength") or "自动/未指定"),
        "camera_focus": str(camera.get("movement_focus") or ""),
        # 分行提示词：取**状态层编译过的**那份（内联块区域已换成占位符）。
        # 不能用 config 里的原始行 —— 那样内核拿到的还是带定界符的原文，
        # 占位符不在，块就没法就地替换成官方句。
        "prompt_rows": json.dumps(
            list(entry.get("prompt_rows") or config.get("prompt_rows") or []),
            ensure_ascii=False,
        ),
        "subjects": json.dumps(list(entry.get("subjects") or []), ensure_ascii=False),
        # 全局提示词单独传：内核用**素材**别名表编译它（全局段不能 @主体）。
        "global_prompt_text": str(config.get("global_prompt_text") or ""),
        # 台词与画面可见文字（官方 §5.4／§5.5）：说话人编号由系统分配（全片一次）。
        "dialogue": json.dumps(
            enrich_dialogue(entry.get("dialogue") or {}, context or {}),
            ensure_ascii=False,
        ),
        "visible_text": json.dumps(
            list(entry.get("visible_text") or []), ensure_ascii=False
        ),
        "speaker_ids": json.dumps(
            dict((context or {}).get("speaker_ids") or {}), ensure_ascii=False
        ),
    }
    if str(entry.get("mode") or "Ref2VA") != "Ref2VA":
        # 主体只属于多参模式：基础模式的节点没有这个输入口。
        inputs.pop("subjects", None)
    return inputs


def _director_control_text(config: Mapping[str, Any]) -> str:
    """把分镜选项拼成一段人类可读的说明。"""

    camera = config.get("camera") or {}
    parts: list[str] = []
    for key, label in (
        ("shot_size", "景别"),
        ("movement", "运镜"),
        ("movement_focus", "运镜焦点"),
        ("speed", "镜头速度"),
        ("motion_strength", "人物动作幅度"),
        ("n_grid", "N宫格"),
        ("grid_order", "宫格读取顺序"),
    ):
        value = str(camera.get(key) or "").strip()
        if not value or value in {"自动/未指定", "不使用N宫格"}:
            continue
        parts.append(f"{label}：{value}")
    return "；".join(parts)


def _preview_reference_pack(entry: Mapping[str, Any]) -> dict[str, Any]:
    """按**运行期同一套规则**为预览拼一份参考素材包。

    这里调用的是 ``h3_reference_pack.build_reference_pack``——与三个参考素材
    管理节点完全相同的纯函数：别名规范化、槽位默认别名、音频别名、视频原声、
    素材计数全部一致。预览与运行期因此是「同一份构造」，不是两份手工对齐的
    近似实现。

    预览只读元数据（别名、文件名、用途、是否带原声），不读媒体本体：
    仍然「不建图、不排队、不加载权重」。
    """

    references = entry.get("references") or {}
    return build_reference_pack(
        images=list(references.get("images") or []),
        videos=list(references.get("videos") or []),
        audios=list(references.get("audios") or []),
        subjects=list(entry.get("subjects") or []),
    )


def _kernel_prompt(
    mode: str,
    director_inputs: Mapping[str, Any],
    entry: Mapping[str, Any],
) -> tuple[str, list[str]]:
    """用真实内核函数生成最终提示词，返回 (提示词, 提醒)。"""

    kwargs = dict(director_inputs)
    if mode == "Ref2VA":
        kwargs["n_grid"] = str((entry.get("config") or {}).get("camera", {}).get("n_grid") or "不使用N宫格")
        kwargs["grid_order"] = str(
            (entry.get("config") or {}).get("camera", {}).get("grid_order") or "从左到右、从上到下"
        )
        kwargs["reference_pack"] = _preview_reference_pack(entry)
    try:
        result = build_balanced_chinese_prompt(mode=mode, **kwargs)
    except (TypeError, ValueError) as error:
        return "", [str(error)]
    return result.prompt, list(result.warnings)


def _matched_subject(raw: str, subject_aliases: Mapping[str, str]) -> str:
    """这段 @ 引用命中的是不是某个主体名（全局作用域专用）。"""

    for alias in sorted(subject_aliases, key=len, reverse=True):
        if raw == alias or raw.startswith(alias):
            return alias.lstrip("@")
    return ""


def _h3_compile(
    text: str,
    alias_to_token: Mapping[str, str],
    *,
    scope: str = "shot",
    subject_aliases: Mapping[str, str] | None = None,
) -> tuple[str, list[str]]:
    """把用户原文里的 ``@素材`` 换成 H3 官方标签（``<Picture 1>`` 等）。

    与内核 ``_compile_aliases`` 用**同一张别名表、同一套替换规则**，
    所以预览里看到的写法就是真正送进 H3 的写法。
    唯一的区别：内核遇到没接上的 ``@素材`` 会直接报错，
    这里只提醒一句，不打断预览。
    """

    source = str(text or "")
    if not source:
        return "", []
    aliases = {
        str(key): str(value)
        for key, value in (alias_to_token or {}).items()
        if str(key).startswith("@") and str(value)
    }
    if not aliases:
        return source, []
    ordered = sorted(aliases, key=len, reverse=True)
    output: list[str] = []
    warnings: list[str] = []
    cursor = 0
    breakers = " \t\r\n，。；;：:！？!?,、"
    while cursor < len(source):
        if source[cursor] != "@":
            output.append(source[cursor])
            cursor += 1
            continue
        matched = next((alias for alias in ordered if source.startswith(alias, cursor)), "")
        if matched:
            output.append(aliases[matched])
            cursor += len(matched)
            continue
        end = cursor + 1
        while end < len(source) and source[end] not in breakers:
            end += 1
        raw = source[cursor:end]
        output.append(raw)
        subject_name = _matched_subject(raw, subject_aliases or {})
        if scope == "global" and subject_name:
            warnings.append(
                f"全局提示词只能 @素材；『{subject_name}』是主体名，请写进分镜提示词里用"
            )
        else:
            warnings.append(f"提示词里的 {raw} 没有对应的参考素材，H3 不会收到它")
        cursor = end
    return "".join(output), warnings


def _rows_preview_text(rows: Any) -> str:
    """把分行提示词渲染成预览用的时间轴文本。

    一行一段：``0.00–2.50｜正文``。正文里的 ``@别名`` 会在下一步
    被编译成 ``<Picture N>``，所以这里原样保留。
    """

    lines: list[str] = []
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        try:
            start = float(row.get("start") or 0.0)
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(row.get("end") or 0.0)
        except (TypeError, ValueError):
            end = start
        lines.append(f"{start:.2f}–{end:.2f}｜{str(row.get('text') or '')}")
    return "\n".join(lines)


def _alignment_line(mode: str, duration_seconds: float, shot_count: int = 1) -> str:
    """这一镜的对齐指令行（与内核文案完全一致）。"""

    try:
        from .h3_five_mode_core import _alignment_instruction

        return str(
            _alignment_instruction(str(mode), float(duration_seconds), int(shot_count or 1)) or ""
        )
    except Exception:
        return ""


def preview_shot_prompt(state: Mapping[str, Any], shot_id: Any) -> dict[str, Any]:
    """返回某一镜的提示词拼接预览。

    只读：只根据状态计算，不建图、不排队、不加载权重。
    """

    plan = resolve_control_desk_plan(state)
    wanted = int(shot_id or 0)
    entry = next((item for item in plan["shots"] if int(item["index"]) == wanted), None)
    if entry is None:
        raise ValueError(f"找不到镜头{wanted}")

    config = entry.get("config") or {}
    mode = str(entry.get("mode") or "Ref2VA")
    # 说话人编号：全片一次分配（官方要求同一说话人跨镜头保持同一个 ID）。
    context = dialogue_context(plan, wanted)
    director_inputs = build_director_inputs(entry, config, context)

    global_text = str(config.get("global_prompt_text") or "")
    shot_text = str(entry.get("prompt_text") or "")
    content = str(director_inputs.get("content") or "")
    sound = config.get("sound") or {}
    rows = list(config.get("prompt_rows") or [])

    values = {
        "global_prompt": global_text,
        "shot_prompt": shot_text,
        "shot_rows": _rows_preview_text(rows),
        "content": content,
        "director_controls": _director_control_text(config),
        "constraints": str(director_inputs.get("constraints") or ""),
        "soundscape": str(director_inputs.get("overall_soundscape") or ""),
        "music": str(director_inputs.get("non_diegetic_music") or ""),
    }
    sections = [
        {"key": key, "label": label, "text": values[key], "filled": bool(values[key].strip())}
        for key, label in SECTION_ORDER
    ]

    # H3 语法版：把 @别名 换成 <Picture N> 之类的官方标签（同一张别名表、同一套规则）。
    pack = _preview_reference_pack(entry)
    material_aliases = pack.get("alias_to_token") or {}
    subject_aliases = pack.get("subject_alias_to_token") or {}
    # 逐镜作用域：主体 + 素材（主体优先）；全局作用域：只有素材。
    merged_aliases = {**material_aliases, **subject_aliases}
    h3_sections: list[dict[str, Any]] = []
    merge_warnings: list[str] = []
    for key, label in SECTION_ORDER:
        raw = values[key]
        if key == "global_prompt":
            compiled, issues = _h3_compile(raw, material_aliases, scope="global", subject_aliases=subject_aliases)
        else:
            compiled, issues = _h3_compile(raw, merged_aliases)
        merge_warnings.extend(issues)
        h3_sections.append(
            {
                "key": key,
                "label": label,
                "text": compiled,
                "raw": raw,
                "filled": bool(raw.strip()),
            }
        )

    # 关键帧在首帧类模式里就是 <Picture 1> / <Picture 2>。
    token_map: list[dict[str, Any]] = list(pack.get("token_map") or [])
    if mode in {"I2VA", "FL2VA", "L2VA"}:
        for slot, token, label in (
            ("first_frame", "<Picture 1>", "首帧"),
            ("last_frame", "<Picture 2>", "尾帧"),
        ):
            frame = entry.get(slot) or {}
            filename = str(frame.get("filename") or "") if isinstance(frame, Mapping) else ""
            if not filename:
                continue
            token_map.append({"token": token, "kind": "关键帧", "alias": label, "filename": filename, "role": label})
    for record in pack.get("subjects") or []:
        token_map.append({
            "token": str(record.get("token") or ""),
            "kind": "主体",
            "alias": str(record.get("name") or record.get("alias") or ""),
            "filename": "",
            "role": str(record.get("category") or ""),
            "slot": int(record.get("index") or 0),
        })

    prompt, warnings = _kernel_prompt(mode, director_inputs, entry)
    problem = str(config.get("source_audio_problem") or "")
    if problem == "base_mode":
        warnings.append(
            "「使用原声 / 对口型」只在多参模式有效：基础模式没有参考素材，运行期会回退成"
            "「生成声音」，提示词按生成声音的默认声景/N/A 输出。"
        )
    elif problem == "none":
        warnings.append(
            "本镜选了「使用原声 / 对口型」，但没有任何可用的参考音频（参考视频没勾「同时参考原声」，"
            "也没有启用的参考声音）；生成时会回退成「生成声音」，提示词按生成声音的默认写法输出"
            "（不读已隐藏的声景/配乐）。"
        )
    elif problem == "selected_missing":
        requested = str(config.get("source_audio_requested") or "")
        token = str(config.get("source_audio_token") or "")
        if str(config.get("audio_mode") or "") in AUDIO_SOURCE_MODES:
            warnings.append(
                f"指定的原声轨「{requested}」不可用（对应素材未启用或不存在），"
                f"运行期会改用 {token}；提示词已按 {token} 书写。"
            )
        else:
            # 生成声音：没有「原声轨」可回退，选中的那一路不存在就当没选。
            warnings.append(
                f"指定的主参考「{requested}」不可用（对应素材未启用或不存在），已忽略；"
                "本镜不锁定主参考，各路参考声音按素材角色参与。"
            )
    # 老项目的一次性告警：原来是「原样直通」，现已按官方结构输出（原文仍在）。
    if str(entry.get("input_style") or "") == "passthrough":
        warnings.append(
            "这一镜原来是「原样直通（高级）」，现已按官方三段／六段结构输出；"
            "提示词原文一直保留在分行提示词里，没有丢失。"
        )
    # 对齐指令行里要写「最后一镜的编号」，从正文里的 [Shot N] 取。
    shot_numbers = [int(item) for item in re.findall(r"\[Shot (\d+)\]", prompt or "")]
    shot_count = max(shot_numbers) if shot_numbers else 1

    return {
        "schema": "h3sd-h3/prompt-preview-v1.0",
        "shot_id": int(entry["index"]),
        "title": entry.get("title"),
        "mode": mode,
        "input_mode": director_inputs.get("input_mode"),
        "sections": sections,
        "h3_sections": h3_sections,
        "token_map": token_map,
        # 只读的说话人编号表（官方要求 ID 跨镜稳定，界面给用户核对用，不可编辑）。
        "speaker_table": speaker_table(plan),
        "alignment": _alignment_line(mode, float(config.get("duration_seconds") or 0), shot_count),
        "prompt": prompt,
        "warnings": list(warnings) + merge_warnings,
        "reference_counts": {
            "images": len((entry.get("references") or {}).get("images") or []),
            "videos": len((entry.get("references") or {}).get("videos") or []),
            "audios": len((entry.get("references") or {}).get("audios") or []),
        },
    }


__all__ = [
    "INPUT_STYLE_TO_MODE",
    "SECTION_ORDER",
    "WORKBENCH_INPUT_MODE",
    "build_director_inputs",
    "preview_shot_prompt",
]
