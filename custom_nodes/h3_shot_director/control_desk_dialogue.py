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


__all__ = [
    "dialogue_context",
    "enrich_dialogue",
    "resolve_speaker_registry",
    "speaker_context_for_shot",
    "speaker_identity_key",
    "speaker_label",
    "speaker_table",
]