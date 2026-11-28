"""台词与画面文字：**跨镜说话人 ID** 的分配与逐镜上下文。

官方口径（base §5.4／§5.5、ref §6.1／§6.4）：

* 说话人 ID 是 ``(S1)``、``(S2)``……，**按目标视频里真实发声事件的顺序分配一次**，
  之后每次发声复用同一个 ID。官方原话：*The ID comes from the target video's
  global speaker order and is **not independently assigned or renumbered***。
  → 界面**不提供** S1／S2 选择，编号是算出来的，只读显示。
* 同一说话人跨镜头必须保持同一个 ID：所以编号要**全片一次分配、全片复用**，
  不能逐镜重新编号（逐镜重编号会让「同一个人在第 1 镜和第 5 镜」变成两个人）。

本模块只做**计划层**的事：身份归一、编号分配、每镜的「谁已经说过话」。
句子的官方写法由内核（``h3_five_mode_core``）负责——那里才知道 ``<Subject N>``。
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

try:
    from .h3_five_mode_core import speaker_identity_key as _core_identity_key
    from .h3_reference_pack import alias_key
except ImportError:  # direct pure-module tests
    from h3_five_mode_core import speaker_identity_key as _core_identity_key  # type: ignore[no-redef]
    from h3_reference_pack import alias_key  # type: ignore[no-redef]


def speaker_identity_key(speaker: Mapping[str, Any]) -> str:
    """说话人的稳定身份键。

    * 绑了主体 → ``subject:<主体名规范化>``（官方编号 ``<Subject N>`` 的依据）；
    * 没绑主体 → ``name:<说话人名称规范化>``（按名称生成稳定声线）。

    规范化走 ``alias_key``（与素材别名同一套规则），所以「女主角」与「女主角 」
    认成同一个人，跨镜的 ID 才稳。
    """

    subject = str(speaker.get("subject") or "").strip()
    name = str(speaker.get("name") or "").strip()
    return _core_identity_key(subject, name)


def speaker_label(speaker: Mapping[str, Any]) -> str:
    """说话人的显示名（预览里的编号表用）。"""

    subject = str(speaker.get("subject") or "").strip()
    if subject:
        return subject
    return str(speaker.get("name") or "").strip()


def _dialogue_block(entry: Mapping[str, Any]) -> Mapping[str, Any]:
    raw = entry.get("dialogue")
    return raw if isinstance(raw, Mapping) else {}


def _speaking_events(entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """这一镜里所有「真的发声」的事件，按时间排序。

    遍历顺序＝镜头 index 升序 → 每镜台词行按 start 升序 → 同刻按抽屉顺序，
    这就是官方说的「目标视频里真实发声事件的顺序」。
    """

    block = _dialogue_block(entry)
    events: list[dict[str, Any]] = []
    speakers = block.get("speakers")
    for order, speaker in enumerate(speakers if isinstance(speakers, (list, tuple)) else ()):
        if not isinstance(speaker, Mapping):
            continue
        identity = speaker_identity_key(speaker)
        if not identity:
            continue
        lines = speaker.get("lines")
        for line_order, line in enumerate(lines if isinstance(lines, (list, tuple)) else ()):
            if not isinstance(line, Mapping):
                continue
            if not str(line.get("text") or "").strip():
                continue
            events.append(
                {
                    "identity": identity,
                    "speaker": speaker,
                    "line": line,
                    "order": (order, line_order),
                }
            )
    events.sort(key=lambda item: _event_time(item))
    return events


def _event_time(event: Mapping[str, Any]) -> tuple[float, tuple[int, int]]:
    line = event.get("line") or {}
    try:
        start = float(line.get("start"))
    except (TypeError, ValueError):
        start = 0.0
    order = event.get("order") or (0, 0)
    return (start, tuple(order))


def resolve_speaker_registry(plan: Mapping[str, Any]) -> dict[str, str]:
    """按真实发声顺序分配 ``(Sx)``：**一次分配、全片复用**。

    返回 ``{身份键: "S1"}``。同一个主体名在第 1 镜与第 5 镜发声 → 两处都是 ``(S1)``。
    """

    registry: dict[str, str] = {}
    for entry in _plan_entries(plan):
        for event in _speaking_events(entry):
            identity = str(event.get("identity") or "")
            if not identity or identity in registry:
                continue
            registry[identity] = f"S{len(registry) + 1}"
    return registry


def _plan_entries(plan: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    shots = plan.get("shots") if isinstance(plan, Mapping) else None
    entries = list(shots) if isinstance(shots, (list, tuple)) else []
    return sorted(
        (item for item in entries if isinstance(item, Mapping)),
        key=lambda item: int(item.get("index") or 0),
    )


def speaker_context_for_shot(
    plan: Mapping[str, Any],
    shot_index: int,
    registry: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """某一镜要用的说话人上下文。

    * ``ids``：身份键 → ``S1``（全片同一份编号）。
    * ``spoken_before``：这个说话人**在本镜之前**是否已经发过声 —— 决定要不要
      给足识别信息（官方只要求首次出现给足）。
    """

    ids = dict(registry) if registry is not None else resolve_speaker_registry(plan)
    spoken_before: set[str] = set()
    for entry in _plan_entries(plan):
        if int(entry.get("index") or 0) >= int(shot_index):
            break
        for event in _speaking_events(entry):
            identity = str(event.get("identity") or "")
            if identity:
                spoken_before.add(identity)
    return {
        "ids": ids,
        "spoken_before": sorted(spoken_before),
    }


def speaker_table(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """只读的说话人编号表（界面「最终提示词」预览里显示，不可编辑）。

    官方要求「同一说话人跨镜头保持同一个 ID」，这张表就是给用户核对这件事的。
    """

    registry = resolve_speaker_registry(plan)
    rows: list[dict[str, Any]] = []
    for entry in _plan_entries(plan):
        index = int(entry.get("index") or 0)
        for event in _speaking_events(entry):
            identity = str(event.get("identity") or "")
            speaker_id = registry.get(identity, "")
            if not speaker_id:
                continue
            line = event.get("line") or {}
            try:
                start = float(line.get("start"))
            except (TypeError, ValueError):
                start = 0.0
            existing = next((row for row in rows if row.get("id") == speaker_id), None)
            if existing is None:
                rows.append(
                    {
                        "id": speaker_id,
                        "label": speaker_label(event.get("speaker") or {}),
                        "subject": str((event.get("speaker") or {}).get("subject") or ""),
                        "first_shot": index,
                        "first_start": start,
                        "shot_ids": [index],
                    }
                )
            elif index not in existing.get("shot_ids") or []:
                existing.setdefault("shot_ids", []).append(index)
    rows.sort(key=lambda row: int(str(row.get("id") or "S0")[1:] or 0))
    return rows


def dialogue_context(plan: Mapping[str, Any], shot_index: int) -> dict[str, Any]:
    """某一镜的台词上下文。

    * ``speaker_ids``：全片编号表 ``{身份键: "S1"}``（一次分配、全片复用）；
    * ``spoken_before``：在本镜**之前**已经发过声的说话人（官方只要求首次给足
      识别信息，后续出现可以简写成 ``in the same voice``）。
    """

    registry = resolve_speaker_registry(plan)
    spoken_before: set[str] = set()
    for entry in _plan_entries(plan):
        if int(entry.get("index") or 0) >= int(shot_index):
            break
        for event in _speaking_events(entry):
            identity = str(event.get("identity") or "")
            if identity:
                spoken_before.add(identity)
    return {
        "speaker_ids": registry,
        "spoken_before": sorted(spoken_before),
    }


def enrich_dialogue(
    block: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """给台词块补上系统分配的 ``speaker_id`` 与首次出现标记。

    官方明文禁止用户自行编号，所以编号是这里算出来的；界面只读显示。
    """

    ids = dict(context.get("speaker_ids") or {})
    spoken = set(context.get("spoken_before") or ())
    speakers: list[dict[str, Any]] = []
    raw_speakers = block.get("speakers")
    for speaker in raw_speakers if isinstance(raw_speakers, (list, tuple)) else ():
        if not isinstance(speaker, Mapping):
            continue
        identity = speaker_identity_key(speaker)
        speaker_id = str(ids.get(identity) or "")
        if not speaker_id:
            continue
        lines: list[dict[str, Any]] = []
        raw_lines = speaker.get("lines")
        for line in raw_lines if isinstance(raw_lines, (list, tuple)) else ():
            if not isinstance(line, Mapping):
                continue
            lines.append(
                {
                    "start": line.get("start"),
                    "end": line.get("end"),
                    "text": str(line.get("text") or ""),
                    "kind": str(line.get("kind") or "dialogue"),
                    # 内联块专属：占位符（就地替换）、逐块语言与延续短语、音色来源。
                    "marker": str(line.get("marker") or ""),
                    "language": str(line.get("language") or ""),
                    "continuity": str(line.get("continuity") or ""),
                    "lip_sync": str(line.get("lip_sync") or ""),
                    "timbre_audio": str(line.get("timbre_audio") or ""),
                }
            )
        speakers.append(
            {
                "speaker_id": speaker_id,
                "name": str(speaker.get("name") or ""),
                "subject": str(speaker.get("subject") or ""),
                "voice": str(speaker.get("voice") or ""),
                "emotion": str(speaker.get("emotion") or ""),
                "accent": str(speaker.get("accent") or ""),
                # 首次出现＝本镜之前没有发过声：官方要求这时给足识别信息。
                "first": identity not in spoken,
                "lines": lines,
            }
        )
    return {
        "enabled": bool(block.get("enabled")),
        "language": str(block.get("language") or "Auto"),
        "lip_sync": str(block.get("lip_sync") or ""),
        "continuity": str(block.get("continuity") or ""),
        "speakers": speakers,
    }


# --------------------------------------------------------------------------- #
# 内联块：提示词正文里的台词块与画面文字块
# --------------------------------------------------------------------------- #

#: 内联块的定界符。**用户看不见**：镜像层把定界符渲染成透明（但占宽），
#: 于是框内只看到「你终于来了。」这样一块带底色的正文。
#:
#: 文本形态：«台词:d1»你终于来了。«/台词» / «文字:v1»营业中«/文字»。
#: 块 id 藏在定界符里 → 参数绑定稳定（增删别的块不会串位）。
BLOCK_KIND_LABELS: dict[str, str] = {"dialogue": "台词", "visible_text": "文字"}
BLOCK_LABELS: dict[str, str] = {"台词": "dialogue", "文字": "visible_text"}

#: 占位符（Unicode 私有区）：块区域在送进内核前先换成占位符，
#: 内核编译出官方句后再就地换回去。私有区字符绝不会混进最终正文。
PLACEHOLDER_START = "\ue000"
PLACEHOLDER_END = "\ue001"

_RE_BLOCK_OPEN = re.compile(r"«(台词|文字):([A-Za-z0-9_]+)»")
_RE_BLOCK_CLOSE = re.compile(r"«/(台词|文字)»")
_RE_PLACEHOLDER = re.compile(f"{PLACEHOLDER_START}.*?{PLACEHOLDER_END}")


def block_marker(kind: str, block_id: str) -> str:
    """块的开定界符文本（前端插入时用同一份规则拼）。"""

    label = BLOCK_KIND_LABELS.get(str(kind or ""), "台词")
    return f"«{label}:{block_id}»"


def block_end_marker(kind: str) -> str:
    """块的闭定界符文本。"""

    label = BLOCK_KIND_LABELS.get(str(kind or ""), "台词")
    return f"«/{label}»"


def placeholder_for(index: int) -> str:
    """第 index 个块在正文里的占位符。

    序号**补零**：内核按占位符排序（同一时刻的块也要按正文顺序排），
    补零后字符串排序与数字排序一致（不补零会出现 10 排在 9 前面）。
    """

    return f"{PLACEHOLDER_START}{int(index):04d}{PLACEHOLDER_END}"


def strip_placeholders(text: str) -> str:
    """把没被替换掉的占位符抹掉（块编译不出来时也不能漏给模型）。"""

    return _RE_PLACEHOLDER.sub("", str(text or ""))


def scan_inline_blocks(text: str) -> list[dict[str, Any]]:
    """扫描正文里的内联块区间。

    规则与前端 web/h3sd_common.js 的 inlineBlocks **完全一致**：

    * 开定界符 «台词:d1» / «文字:v1»；
    * 闭定界符必须是**同一种** «/台词» / «/文字»；
    * 定界符不成对 → 这段**退回纯文本**（不当作块），不报错。

    返回 [{kind, id, start, end, content_start, content_end, content}]：
    start/end 是整块（含定界符），content_* 是内容（不含定界符）。
    """

    source = str(text or "")
    blocks: list[dict[str, Any]] = []
    cursor = 0
    while cursor < len(source):
        opened = _RE_BLOCK_OPEN.search(source, cursor)
        if not opened:
            break
        label = opened.group(1)
        # 闭定界符必须同种：找第一个 «/<label>»。
        close = None
        for candidate in _RE_BLOCK_CLOSE.finditer(source, opened.end()):
            if candidate.group(1) == label:
                close = candidate
                break
        if close is None:
            # 不成对：跳过这个开定界符，继续找后面的块。
            cursor = opened.end()
            continue
        blocks.append(
            {
                "kind": BLOCK_LABELS.get(label, "dialogue"),
                "id": opened.group(2),
                "start": opened.start(),
                "end": close.end(),
                "content_start": opened.end(),
                "content_end": close.start(),
                "content": source[opened.end() : close.start()],
            }
        )
        cursor = close.end()
    return blocks


def _block_params(blocks_params: Any, block_id: str) -> dict[str, Any]:
    """按 id 取块参数；找不到就用空参数（绝不报错卡住生成）。"""

    for item in blocks_params if isinstance(blocks_params, (list, tuple)) else ():
        if not isinstance(item, Mapping):
            continue
        if str(item.get("id") or "") == str(block_id or ""):
            return dict(item)
    return {}


def _block_seconds(params: Mapping[str, Any], key: str, fallback: float) -> float:
    try:
        return float(params.get(key))
    except (TypeError, ValueError):
        return float(fallback)


def compile_inline_blocks(
    rows: Any,
    blocks_params: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]], list[str]]:
    """把正文里的内联块编译成台词／可见文字条目。

    返回 (rows, dialogue, visible_text, warnings)：

    * rows：行列表，块区域被换成占位符（内核编译完再就地换回官方句）；
    * dialogue：与旧抽屉**同构**的台词块（每行多带 marker）；
    * visible_text：画面文字条目（每条多带 marker）。
    """

    warnings: list[str] = []
    out_rows: list[dict[str, Any]] = []
    speakers: list[dict[str, Any]] = []
    visible: list[dict[str, Any]] = []
    marker_index = 0

    for row in rows if isinstance(rows, (list, tuple)) else ():
        if not isinstance(row, Mapping):
            continue
        text = str(row.get("text") or "")
        try:
            row_start = float(row.get("start"))
        except (TypeError, ValueError):
            row_start = 0.0
        try:
            row_end = float(row.get("end"))
        except (TypeError, ValueError):
            row_end = row_start
        blocks = scan_inline_blocks(text)
        if not blocks:
            out_rows.append({"start": row_start, "end": row_end, "text": text})
            continue

        pieces: list[str] = []
        cursor = 0
        for block in blocks:
            pieces.append(text[cursor : block["start"]])
            cursor = block["end"]
            params = _block_params(blocks_params, str(block.get("id") or ""))
            marker = placeholder_for(marker_index)
            marker_index += 1
            content = str(block.get("content") or "").strip()
            kind = str(block.get("kind") or "dialogue")
            if not content:
                # 空块：占位符留着，内核会替换成空串（并给一条非阻断告警）。
                warnings.append("有一个台词块是空的，已经跳过")
                pieces.append(marker)
                continue
            if kind == "visible_text":
                visible.append(
                    {
                        "start": _block_seconds(params, "start", row_start),
                        "end": _block_seconds(params, "end", row_end),
                        "text": content,
                        "context": str(params.get("context") or "").strip(),
                        "marker": marker,
                    }
                )
            else:
                speakers.append(
                    {
                        "name": str(params.get("speaker_name") or "").strip(),
                        "subject": str(params.get("speaker") or "").strip(),
                        "voice": str(params.get("voice") or "").strip(),
                        "emotion": str(params.get("emotion") or "").strip(),
                        "accent": str(params.get("accent") or "").strip(),
                        "lines": [
                            {
                                "start": _block_seconds(params, "start", row_start),
                                "end": _block_seconds(params, "end", row_end),
                                "text": content,
                                "kind": str(params.get("kind_line") or "dialogue"),
                                "language": str(params.get("language") or "Auto"),
                                "continuity": str(params.get("continuity") or ""),
                                "lip_sync": str(params.get("lip_sync") or ""),
                                "timbre_audio": str(params.get("timbre_audio") or ""),
                                "marker": marker,
                            }
                        ],
                    }
                )
            pieces.append(marker)
        pieces.append(text[cursor:])
        out_rows.append(
            {"start": row_start, "end": row_end, "text": "".join(pieces)}
        )

    dialogue = {
        "enabled": bool(speakers),
        "language": "Auto",
        "lip_sync": "",
        "continuity": "",
        "speakers": speakers,
    }
    return out_rows, dialogue, visible, warnings


def merge_dialogue_blocks(
    legacy: Any,
    inline: Mapping[str, Any],
) -> dict[str, Any]:
    """旧抽屉数据与内联块合并成一份台词块。

    * 旧数据（shot.dialogue）继续按原样编译（老项目零改动）；
    * 内联块的说话人排在后面 —— 官方按「真实发声顺序」编号，内联块是新的写法。
    """

    block = dict(legacy) if isinstance(legacy, Mapping) else {}
    raw_speakers = block.get("speakers")
    speakers = (
        [item for item in raw_speakers if isinstance(item, Mapping)]
        if isinstance(raw_speakers, (list, tuple))
        else []
    )
    merged = dict(block)
    merged["speakers"] = list(speakers) + list(inline.get("speakers") or [])
    return merged

__all__ = [
    "BLOCK_KIND_LABELS",
    "block_end_marker",
    "block_marker",
    "compile_inline_blocks",
    "dialogue_context",
    "enrich_dialogue",
    "resolve_speaker_registry",
    "speaker_context_for_shot",
    "speaker_identity_key",
    "merge_dialogue_blocks",
    "placeholder_for",
    "scan_inline_blocks",
    "speaker_label",
    "speaker_table",
    "strip_placeholders",
]