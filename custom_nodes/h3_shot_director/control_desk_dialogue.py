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
#: 定界符是**零宽**的：四个零宽字符（ZWSP / WJ / ZWNJ / ZWNBSP）拼出来，
#: 一个像素都不占宽。
#:
#: 为什么不用 «台词:d1» 这种可见写法：可见写法**占宽** —— 块的前后会
#: 留下一段黑空白（用户实测截图）。零宽写法块与正文严丝合缝。
#:
#: 编码：每个定界符 5 个字符 —— 头一个是固定魔数（WJ），后四个是载荷
#: （每个字符 2 bit，大端）。载荷值 0＝闭定界符；1..127＝台词块开定界符
#: （序号＝载荷值）；128..255＝画面文字块开定界符（序号＝载荷值-128）。
#: 块序号藏在定界符里 → 参数绑定稳定（增删别的块不会串位）。
BLOCK_KIND_LABELS: dict[str, str] = {"dialogue": "台词", "visible_text": "文字"}
BLOCK_LABELS: dict[str, str] = {"台词": "dialogue", "文字": "visible_text"}

#: 定界符用的四个零宽字符（每个 2 bit）。
BLOCK_ALPHABET: tuple[str, ...] = ("\u200b", "\u2060", "\u200c", "\ufeff")
#: 定界符的魔数：每个定界符的第一个字符必须是它（正文里的普通字符不会被误认）。
BLOCK_MAGIC = "\u2060"
#: 一个定界符的字符数（魔数 1 + 载荷 4）。
BLOCK_MARKER_LEN = 5
#: 空块的可见占位符：块里还没写内容时，框内显示这个方块 ——
#: 用户一眼看得见「这里有个块」，也能点进去直接打字。
#: 编译时会被剥掉（剥完是空的 → 这个块不产出官方句）。
BLOCK_PLACEHOLDER = "□"

#: 占位符（Unicode 私有区）：块区域在送进内核前先换成占位符，
#: 内核编译出官方句后再就地换回去。私有区字符绝不会混进最终正文。
PLACEHOLDER_START = "\ue000"
PLACEHOLDER_END = "\ue001"

_RE_BLOCK_OPEN = re.compile(r"«(台词|文字):([A-Za-z0-9_]+)»")
_RE_BLOCK_CLOSE = re.compile(r"«/(台词|文字)»")
_RE_OLD_ID = re.compile(r"^[dv]\d+$")
_RE_PLACEHOLDER = re.compile(f"{PLACEHOLDER_START}.*?{PLACEHOLDER_END}")


def _encode_marker(value: int) -> str:
    """把载荷值编成 5 个零宽字符。"""

    number = int(value) & 0xFF
    out = [BLOCK_MAGIC]
    for shift in (6, 4, 2, 0):
        out.append(BLOCK_ALPHABET[(number >> shift) & 0x03])
    return "".join(out)


def _decode_marker(text: str, index: int) -> int | None:
    """读 index 处的定界符载荷；那里不是定界符就返回 None。"""

    if text[index : index + 1] != BLOCK_MAGIC:
        return None
    if index + BLOCK_MARKER_LEN > len(text):
        return None
    value = 0
    for offset in range(1, BLOCK_MARKER_LEN):
        symbol = text[index + offset]
        if symbol not in BLOCK_ALPHABET:
            return None
        value = (value << 2) | BLOCK_ALPHABET.index(symbol)
    return value


def block_index(block_id: str) -> int:
    """块 id 里的序号（d12 → 12）；认不出来就当 1。"""

    digits = "".join(ch for ch in str(block_id or "") if ch.isdigit())
    try:
        number = int(digits)
    except ValueError:
        number = 1
    return max(1, min(127, number))


def block_id_from_index(kind: str, index: int) -> str:
    """序号 → 块 id（跟前端 nextBlockId 同一套命名）。"""

    prefix = "v" if str(kind or "") == "visible_text" else "d"
    return f"{prefix}{int(index)}"


def block_marker(kind: str, block_id: str) -> str:
    """块的开定界符文本（前端插入时用同一份规则拼）。"""

    base = 128 if str(kind or "") == "visible_text" else 0
    return _encode_marker(base + block_index(block_id))


def block_end_marker(kind: str = "") -> str:
    """块的闭定界符文本（闭定界符不区分种类）。"""

    return _encode_marker(0)


def migrate_inline_markers(text: str) -> str:
    """把旧式可见定界符换成零宽定界符，并给空块补上可见占位符。

    旧写法 «台词:d1» 占宽（框内留黑空白），新写法一个像素都不占。
    id 不是 dN/vN 的块**原样保留**：它的参数按原 id 绑定，换编号会串位。
    空块补上占位符：空块也要看得见、点得到（否则用户找不到块）。
    """

    source = str(text or "")
    blocks = scan_inline_blocks(source)
    if not blocks:
        return source
    pieces: list[str] = []
    cursor = 0
    for block in blocks:
        pieces.append(source[cursor : block["start"]])
        cursor = int(block["end"])
        start = int(block["start"])
        content_start = int(block["content_start"])
        content_end = int(block["content_end"])
        content = source[content_start:content_end]
        block_id = str(block.get("id") or "")
        old_format = source[start : start + 1] == "«"
        if old_format and not _RE_OLD_ID.match(block_id):
            # id 不是 dN/vN：原样保留（它的参数按原 id 绑定，换编号会串位）。
            pieces.append(source[start:content_start])
            pieces.append(content or BLOCK_PLACEHOLDER)
            pieces.append(source[content_end:int(block["end"])])
            continue
        kind = str(block.get("kind") or "dialogue")
        if old_format:
            pieces.append(block_marker(kind, block_id))
            pieces.append(content or BLOCK_PLACEHOLDER)
            pieces.append(block_end_marker(kind))
        else:
            pieces.append(source[start:content_start])
            pieces.append(content or BLOCK_PLACEHOLDER)
            pieces.append(source[content_end:int(block["end"])])
    pieces.append(source[cursor:])
    return "".join(pieces)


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

    规则与前端 web/h3sd_common.js 的 scanInlineBlocks **完全一致**：

    * 零宽定界符（新写法）：开定界符载荷 1..127＝台词块、128..255＝画面文字块，
      载荷 0＝闭定界符（闭定界符不区分种类）；
    * 旧式可见定界符 «台词:d1» / «文字:v1» 也认（老项目零改动）；
    * 定界符不成对 → 这段**退回纯文本**（不当作块），不报错。

    返回 [{kind, id, start, end, content_start, content_end, content}]：
    start/end 是整块（含定界符），content_* 是内容（不含定界符）。
    """

    source = str(text or "")
    blocks: list[dict[str, Any]] = []
    cursor = 0
    while cursor < len(source):
        value = _decode_marker(source, cursor)
        if value is not None:
            if value == 0:
                # 孤立的闭定界符：跳过（后面还有块）。
                cursor += BLOCK_MARKER_LEN
                continue
            # 开定界符：往后找下一个闭定界符（载荷 0）。
            close_at = -1
            scan = cursor + BLOCK_MARKER_LEN
            while scan < len(source):
                found = _decode_marker(source, scan)
                if found is None:
                    scan += 1
                    continue
                if found == 0:
                    close_at = scan
                    break
                # 另一个开定界符：不是本块的闭定界符，继续往后找。
                scan += BLOCK_MARKER_LEN
            if close_at < 0:
                # 不成对：退回纯文本。
                cursor += BLOCK_MARKER_LEN
                continue
            kind = "visible_text" if value >= 128 else "dialogue"
            index = value - 128 if value >= 128 else value
            content_start = cursor + BLOCK_MARKER_LEN
            blocks.append(
                {
                    "kind": kind,
                    "id": block_id_from_index(kind, index),
                    "start": cursor,
                    "end": close_at + BLOCK_MARKER_LEN,
                    "content_start": content_start,
                    "content_end": close_at,
                    "content": source[content_start:close_at],
                }
            )
            cursor = close_at + BLOCK_MARKER_LEN
            continue
        opened = _RE_BLOCK_OPEN.match(source, cursor)
        if opened:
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
            continue
        cursor += 1
    return blocks


def _block_params(blocks_params: Any, block_id: str) -> dict[str, Any]:
    """按 id 取块参数；找不到就用空参数（绝不报错卡住生成）。"""

    for item in blocks_params if isinstance(blocks_params, (list, tuple)) else ():
        if not isinstance(item, Mapping):
            continue
        if str(item.get("id") or "") == str(block_id or ""):
            return dict(item)
    return {}


#: 定界符用的零宽字符集合（与前端 ``h3sd_common.js`` 的 INLINE_BLOCK_ALPHABET 一致）。
_BLOCK_MARKER_CHARS = frozenset(BLOCK_ALPHABET)


def _drop_marker_chars(text: str) -> str:
    """把一段文本里的零宽定界符字符全删掉。"""

    return "".join(char for char in str(text or "") if char not in _BLOCK_MARKER_CHARS)


def strip_stray_block_markers(text: str) -> tuple[str, int]:
    """剥掉正文里**不成对**的块定界符残渣，返回 (清理后的正文, 删掉的字符数)。

    定界符是零宽的，用户看不见 —— 于是编辑正文时很容易留下残渣：从别处
    粘回来的半截定界符、被拆散的开／闭定界符、落在块内容里的嵌套定界符。
    这些字符会一路走进最终提示词，甚至钻进 ``<d>`` 里（官方要求 ``<d>`` 内
    只有语言标签 + 用户原文）。

    规则：**合法配对的定界符原样保留**（正文结构不能动），其余零宽字符一律剥掉。
    合法输入因此逐字节不变，只有脏输入才会被清理。
    """

    source = str(text or "")
    blocks = scan_inline_blocks(source)
    if not blocks:
        cleaned = _drop_marker_chars(source)
        return cleaned, len(source) - len(cleaned)
    pieces: list[str] = []
    removed = 0
    cursor = 0
    for block in blocks:
        head = source[cursor : int(block["start"])]
        clean_head = _drop_marker_chars(head)
        removed += len(head) - len(clean_head)
        pieces.append(clean_head)
        # 块：开定界符原样保留，**内容**里的零宽字符剥掉（内容必须是用户原文）。
        content = source[int(block["content_start"]) : int(block["content_end"])]
        clean_content = _drop_marker_chars(content)
        removed += len(content) - len(clean_content)
        pieces.append(source[int(block["start"]) : int(block["content_start"])])
        pieces.append(clean_content)
        pieces.append(source[int(block["content_end"]) : int(block["end"])])
        cursor = int(block["end"])
    tail = source[cursor:]
    clean_tail = _drop_marker_chars(tail)
    removed += len(tail) - len(clean_tail)
    pieces.append(clean_tail)
    return "".join(pieces), removed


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
        # 正文里的残渣定界符必须先剥掉：它们是零宽的、用户看不见，
        # 却会一路走进最终提示词（甚至钻进 <d> 里）。
        text, _stray = strip_stray_block_markers(text)
        if _stray:
            warnings.append(
                "这一行的正文里有失效的块定界符（复制粘贴或改字留下的残渣），已自动清理"
            )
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
            # 空块里的可见占位符要剥掉（剥完是空的 → 这个块不产出官方句）。
            content = str(block.get("content") or "").replace(BLOCK_PLACEHOLDER, "").strip()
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
    "BLOCK_ALPHABET",
    "BLOCK_KIND_LABELS",
    "BLOCK_MAGIC",
    "BLOCK_MARKER_LEN",
    "BLOCK_PLACEHOLDER",
    "block_end_marker",
    "block_id_from_index",
    "block_index",
    "block_marker",
    "compile_inline_blocks",
    "dialogue_context",
    "enrich_dialogue",
    "resolve_speaker_registry",
    "speaker_context_for_shot",
    "speaker_identity_key",
    "merge_dialogue_blocks",
    "migrate_inline_markers",
    "placeholder_for",
    "scan_inline_blocks",
    "speaker_label",
    "speaker_table",
    "strip_placeholders",
]