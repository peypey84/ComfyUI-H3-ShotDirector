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

from .control_desk_state import resolve_control_desk_plan
from .h3_five_mode_core import build_balanced_chinese_prompt
from .h3_reference_pack import build_reference_pack


#: 分镜的「创作方式」→ 导演台的「创作方式」。
INPUT_STYLE_TO_MODE = {
    "natural": "标准导演（推荐）",
    "timeline": "时间轴分镜",
    "passthrough": "高级直通（原样使用）",
}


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

    inputs: dict[str, Any] = {
        "duration_seconds": float(config["duration_seconds"]),
        "input_mode": INPUT_STYLE_TO_MODE.get(
            str(entry.get("input_style") or "natural"), "标准导演（推荐）"
        ),
        "content": str(config.get("prompt_text") or ""),
        "overall_soundscape": "N/A" if muted else str(sound.get("environment") or ""),
        "non_diegetic_music": "N/A" if muted else str(sound.get("music") or ""),
        "constraints": str(config.get("negative") or ""),
        "advanced_supplement": str(config.get("advanced_supplement") or ""),
        "shot_size": str(camera.get("shot_size") or "自动/未指定"),
        "camera_movement": str(camera.get("movement") or "自动/未指定"),
        "camera_speed": str(camera.get("speed") or "自动/未指定"),
        "motion_strength": str(camera.get("motion_strength") or "自动/未指定"),
        "camera_focus": str(camera.get("movement_focus") or ""),
        "prompt_rows": json.dumps(list(config.get("prompt_rows") or []), ensure_ascii=False),
    }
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


def _h3_compile(text: str, alias_to_token: Mapping[str, str]) -> tuple[str, list[str]]:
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
    director_inputs = build_director_inputs(entry, config)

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
    alias_to_token = pack.get("alias_to_token") or {}
    h3_sections: list[dict[str, Any]] = []
    merge_warnings: list[str] = []
    for key, label in SECTION_ORDER:
        raw = values[key]
        compiled, issues = _h3_compile(raw, alias_to_token)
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

    prompt, warnings = _kernel_prompt(mode, director_inputs, entry)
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
    "build_director_inputs",
    "preview_shot_prompt",
]
