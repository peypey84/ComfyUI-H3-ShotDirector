"""Pure rules for the H3SD H3 five-mode Chinese director suite.

The public UI accepts natural Chinese.  This module only organises that input
into MiniMax H3's documented prompt shapes; it does not translate, rewrite via
an API, or require users to learn the field names.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Mapping, Sequence

try:
    from .mention_core import compile_connected_mentions
    from .h3_reference_pack import (
        AUDIO_RETENTION_MARKERS,
        ROLE_AMBIENT,
        ROLE_BACKGROUND,
        ROLE_CHARACTER,
        VISUAL_RETENTION_MARKERS,
        audio_retention_for,
        picture_retention_for,
        video_retention_for,
    )
except ImportError:  # direct pure-module tests
    from mention_core import compile_connected_mentions
    from h3_reference_pack import (  # type: ignore[no-redef]
        AUDIO_RETENTION_MARKERS,
        ROLE_AMBIENT,
        ROLE_BACKGROUND,
        ROLE_CHARACTER,
        VISUAL_RETENTION_MARKERS,
        audio_retention_for,
        picture_retention_for,
        video_retention_for,
    )


BASE_MODES = ("T2VA", "I2VA", "FL2VA", "L2VA")
ALL_MODES = (*BASE_MODES, "Ref2VA")
CHINESE_PROMPT_MODES = ("简单描述（推荐）", "分镜编排", "自由提示词")
BALANCED_INPUT_MODES = (
    "标准导演（推荐）",
    "时间轴分镜",
    "高级直通（原样使用）",
)

# Keep old saved workflows executable while presenting clearer product-facing
# names in newly built workflows.  The labels describe what the program does,
# instead of asking users to understand the difference between two kinds of
# "prompt" text.
_BALANCED_INPUT_MODE_ALIASES = {
    "标准导演（推荐）": "standard",
    "自然描述（推荐）": "standard",
    "时间轴分镜": "timeline",
    "时间分镜": "timeline",
    "高级直通（原样使用）": "passthrough",
    "自由提示词": "passthrough",
}

_AT_MENTION_PATTERN = re.compile(r"@[\w\u4e00-\u9fff.-]+")
_REFERENCE_TOKEN_PATTERN = re.compile(r"<(?:Picture|Video|Audio)\s+\d+>")

#: 官方规范里的六种任务类型（summary 段的前缀枚举）。
#: 多个任务用 ``+`` 连接，同一类型不重复出现。
TASK_TYPES = (
    "keyframe completion",
    "reference generation",
    "video editing",
    "video continuation",
    "audio reuse",
    "audio reference",
)

#: 官方六段结构（顺序固定）。
PROMPT_SECTIONS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)

_CAMERA_MOVEMENT_IR = {
    "固定机位": "locked",
    "缓慢推近": "slow_dolly_in",
    "快速推近": "fast_dolly_in",
    "缓慢拉远": "slow_dolly_out",
    "横向跟拍": "lateral_tracking",
    "环绕运镜": "orbit",
    "摇镜": "pan",
    "俯冲运镜": "dive",
    "升降运镜": "crane",
    "手持跟随": "handheld_follow",
    "一镜到底": "continuous_take",
}
_CAMERA_SPEED_IR = {
    "缓慢": "slow",
    "正常": "normal",
    "快速": "fast",
    "先慢后快": "slow_to_fast",
    "先快后慢": "fast_to_slow",
}
_MOTION_STRENGTH_IR = {
    "轻微": "subtle",
    "自然": "natural",
    "明显": "strong",
    "强烈": "extreme",
}
_SHOT_SIZE_IR = {
    "远景": "extreme_wide",
    "全景": "wide",
    "中景": "medium",
    "半身": "medium_close",
    "近景": "close",
    "特写": "close_up",
    "由远到近": "wide_to_close",
    "由近到远": "close_to_wide",
}


@dataclass(frozen=True)
class ChinesePromptResult:
    prompt: str
    mode: str
    input_mode: str
    structure: str
    shot_count: int
    used_aliases: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def render(self) -> str:
        lines = [
            f"H3模式：{self.mode}",
            f"填写方式：{self.input_mode}",
            f"输出结构：{self.structure}",
            f"镜头数量：{self.shot_count}",
        ]
        if self.used_aliases:
            lines.append("已解析素材：" + "、".join(self.used_aliases))
        if self.warnings:
            lines.extend(f"提醒：{warning}" for warning in self.warnings)
        else:
            lines.append("检查：通过")
        return "\n".join(lines)


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _optional_float(value: Any) -> float | None:
    """把任意值转成 float；无法转换（或缺省）时返回 ``None``。"""

    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


_EDITOR_HEADINGS = (
    "主要镜头内容｜必填",
    "环境声与动作声｜可不填",
    "背景配乐｜可不填",
    "禁止出现的内容｜建议保留",
    "额外导演要求｜可不填",
)


def _strip_editor_heading(value: Any) -> str:
    """Remove the visible Chinese editor heading before compiling H3 text."""

    text = _clean(value)
    for heading in _EDITOR_HEADINGS:
        marker = f"【{heading}】"
        if text.startswith(marker):
            return text[len(marker):].lstrip(" \t\r\n")
    return text


def _format_end_time(duration_seconds: int | float) -> str:
    return f"{float(duration_seconds):.2f}"


def _format_seconds(duration_seconds: int | float) -> str:
    """时长文案：整秒不写小数点（``5`` 而不是 ``5.0``）。"""

    value = float(duration_seconds)
    return str(int(round(value))) if abs(value - round(value)) < 1e-6 else f"{value:g}"


def _format_cut_time(seconds: int | float) -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    minutes, remainder = divmod(milliseconds, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{minutes:02d}:{whole_seconds:02d}.{millis:03d}"


def _compile_aliases(text: str, alias_to_token: Mapping[str, str]) -> tuple[str, tuple[str, ...]]:
    return compile_connected_mentions(
        text,
        alias_to_token,
        token_pattern=_REFERENCE_TOKEN_PATTERN,
        noun="素材",
        unavailable_message="以下@素材没有连接或已经被禁止，亦可能已改名",
    )


def _dialogue_text(value: str) -> str:
    """Normalise one user-authored line without translating or rewriting it."""

    text = str(value or "").strip()
    quote_pairs = (("“", "”"), ("「", "」"), ("『", "』"), ('"', '"'))
    for left, right in quote_pairs:
        if len(text) >= 2 and text.startswith(left) and text.endswith(right):
            text = text[len(left):-len(right)].strip()
            break
    if text and text[-1] not in "。！？!?.":
        text += "." if _detect_dialogue_language(text) == "English" else "。"
    return text


def _detect_dialogue_language(value: str) -> str:
    """Use deterministic script evidence for H3 dialogue language tags."""

    text = str(value or "")
    if re.search(r"[\u3040-\u30ff]", text):
        return "Japanese"
    if re.search(r"[\uac00-\ud7af]", text):
        return "Korean"
    latin = len(re.findall(r"[A-Za-z]", text))
    cjk = len(re.findall(r"[\u3400-\u9fff]", text))
    if latin >= 2 and latin > cjk:
        return "English"
    return "Chinese"


def _compile_narration_shortcuts(text: str) -> str:
    """Compile narration while explicitly preventing visible lip movement.

    官方写法：旁白用固定句式 ``says in an off-screen voiceover``，紧跟台词之后
    必须写明画面里的人物嘴唇保持闭合；台词本身保留原语言。
    """

    pattern = re.compile(r"(?:旁白|画外音|解说)\s*[:：]\s*(?P<line>[^\r\n]+)")

    def replace(match: re.Match[str]) -> str:
        line = _dialogue_text(match.group("line"))
        language = _detect_dialogue_language(line)
        return (
            f"Narration says in an off-screen voiceover: <d>[{language}]{line}</d> "
            "while the visible characters keep their lips closed and do not lip-sync."
        )

    return pattern.sub(replace, str(text or ""))


def _compile_ref_dialogue_shortcuts(
    text: str,
    *,
    alias_to_token: Mapping[str, str],
    picture_to_subject: Mapping[str, str],
) -> tuple[str, dict[str, str], dict[str, int], tuple[str, ...]]:
    """Compile ``@人物 @参考声音N 台词：...`` into H3 speaker syntax.

    ``@`` remains a public H3SD editing convention.  H3 itself receives only
    ``<Subject N>``, ``<Audio N>``, stable ``(Sx)`` IDs and ``<d>`` dialogue.
    The optional audio alias is deliberately resolved here, in the director,
    so an upload card never has to know which character will speak later.
    """

    raw = str(text or "")
    picture_aliases = sorted(
        (
            alias
            for alias, token in alias_to_token.items()
            if str(alias).startswith("@") and str(token).startswith("<Picture ")
        ),
        key=len,
        reverse=True,
    )
    audio_aliases = sorted(
        (
            alias
            for alias, token in alias_to_token.items()
            if str(alias).startswith("@") and str(token).startswith("<Audio ")
        ),
        key=len,
        reverse=True,
    )
    if not picture_aliases:
        return raw, {}, {}, ()

    person_part = "|".join(re.escape(alias) for alias in picture_aliases)
    audio_part = "|".join(re.escape(alias) for alias in audio_aliases)
    if audio_part:
        pattern = re.compile(
            rf"(?P<person>{person_part})\s*(?P<audio>{audio_part})?\s*"
            rf"(?:台词|说)\s*[:：]\s*(?P<line>[^\r\n]+)"
        )
    else:
        pattern = re.compile(
            rf"(?P<person>{person_part})\s*(?:台词|说)\s*[:：]\s*(?P<line>[^\r\n]+)"
        )

    speaker_by_picture: dict[str, int] = {}
    audio_to_picture: dict[str, str] = {}
    picture_to_audio: dict[str, str] = {}
    used_aliases: list[str] = []

    def replace(match: re.Match[str]) -> str:
        person_alias = match.group("person")
        audio_alias = match.groupdict().get("audio") or ""
        line = _dialogue_text(match.group("line"))
        if not line:
            raise ValueError(f"{person_alias}的台词不能为空")

        picture_token = str(alias_to_token[person_alias])
        subject = str(picture_to_subject.get(picture_token) or "")
        if not subject:
            raise ValueError(
                f"{person_alias}没有标为「参考人物」，不能作为说话人；"
                f"请在分镜的「参考人物」里选中它"
            )
        if picture_token not in speaker_by_picture:
            speaker_by_picture[picture_token] = len(speaker_by_picture) + 1
        speaker = speaker_by_picture[picture_token]
        used_aliases.append(person_alias)

        if audio_alias:
            audio_token = str(alias_to_token[audio_alias])
            previous_picture = audio_to_picture.get(audio_token)
            if previous_picture and previous_picture != picture_token:
                raise ValueError(f"{audio_alias}不能同时绑定给两个不同人物")
            previous_audio = picture_to_audio.get(picture_token)
            if previous_audio and previous_audio != audio_token:
                raise ValueError(f"{person_alias}在同一段视频中只能使用一路参考声音")
            audio_to_picture[audio_token] = picture_token
            picture_to_audio[picture_token] = audio_token
            used_aliases.append(audio_alias)
            return (
                f"{subject} (S{speaker}) says in the reference timbre of {audio_token}, "
                f"<d>[{_detect_dialogue_language(line)}]{line}</d>"
            )
        return (
            f"{subject} (S{speaker}) says in a natural voice, "
            f"<d>[{_detect_dialogue_language(line)}]{line}</d>"
        )

    compiled = pattern.sub(replace, raw)
    return compiled, audio_to_picture, speaker_by_picture, tuple(dict.fromkeys(used_aliases))


def _build_shot_body(
    *,
    input_mode: str,
    duration_seconds: int | float,
    simple_description: str,
    shot_1: str,
    shot_2_start: float,
    shot_2: str,
    shot_3_start: float,
    shot_3: str,
    free_prompt: str,
    shots: Sequence[tuple[float, str]] | None = None,
) -> tuple[str, int, tuple[str, ...]]:
    if input_mode not in CHINESE_PROMPT_MODES:
        raise ValueError(f"不支持的填写方式：{input_mode}")

    if input_mode == "自由提示词":
        raw = _clean(free_prompt)
        if not raw:
            raise ValueError("选择自由提示词时，请填写自由提示词")
        return raw, 0, ()

    if input_mode == "简单描述（推荐）":
        description = _clean(simple_description)
        if not description:
            raise ValueError("请填写视频内容")
        return f"[Shot 1] {description}", 1, ()

    duration = float(duration_seconds)
    entries: list[tuple[float, str]] = []
    warnings: list[str] = []
    if shots:
        # 结构化分行提示词：段数不限。
        entries = [(float(start), _clean(text)) for start, text in shots]
    else:
        first = _clean(shot_1)
        second = _clean(shot_2)
        third = _clean(shot_3)
        if not first:
            raise ValueError("分镜编排至少需要填写镜头1")
        entries.append((0.0, first))
        if second:
            entries.append((float(shot_2_start), second))
        if third:
            entries.append((float(shot_3_start), third))

    if not entries or not entries[0][1]:
        raise ValueError("分镜编排至少需要填写镜头1")

    previous = -1.0
    for index, (start, _) in enumerate(entries, start=1):
        if start < 0 or start >= duration:
            raise ValueError(f"镜头{index}开始时间必须位于0到{duration_seconds}秒之间")
        if start <= previous:
            raise ValueError("镜头开始时间必须严格递增")
        previous = start
    if duration_seconds <= 5 and len(entries) >= 3:
        warnings.append("5秒内使用3个镜头，请避免每个镜头同时安排过多动作")

    parts = [f"[Shot 1] {entries[0][1]}"]
    for index, (start, content) in enumerate(entries[1:], start=2):
        # 官方写法：``[Shot 2] At 00:04.000, the shot cuts to …``（时间戳＝新镜头开始时刻）。
        # 官方基础模式指南 §4.2 把普通切镜的短语限定为 camera/shots cuts to、
        # transitions to、changes to、switches to 五种，这里用其中最通用的一种。
        parts.append(f"[Shot {index}] At {_format_cut_time(start)}, the shot cuts to {content}")
    return "\n\n".join(parts), len(entries), tuple(warnings)


def _append_constraints(body: str, constraints: str) -> str:
    """Keep exclusions inside H3's prompt contract, not a fake CFG-negative path.

    官方规范里禁止项就是一段普通英文句子，没有自造标签：``Exclusions: …``
    """

    exclusions = _clean(constraints)
    if not exclusions:
        return body
    return f"{body}\n\nExclusions: {exclusions}."


def _alignment_instruction(
    mode: str,
    duration_seconds: int | float,
    shot_count: int = 1,
) -> str:
    """这一镜的对齐指令行（与内核文案完全一致，全英文）。

    官方基础模式指南 §2.1 规定这几句是**固定句**：I2VA / FL2VA / L2VA 各一句，
    必须是提示词的第一行，后面空一行再接三段正文。``S.SS`` 是有效时长，
    保留两位小数；``N`` 是最后一镜的编号。
    """

    end_time = _format_end_time(duration_seconds)
    final_shot = max(1, int(shot_count or 1))
    if mode == "T2VA":
        return ""
    if mode == "I2VA":
        return (
            "For the target video, at 0.00 seconds into the target video, "
            "<Picture 1> (from [Shot 1]) is fully referenced."
        )
    if mode == "FL2VA":
        return (
            "How the reference pictures align with the target video — <Picture 1> "
            "(from Shot 1) aligns with the 0.00-second mark of the target video; "
            f"<Picture 2> (from [Shot {final_shot}]) aligns with the {end_time}-second "
            "mark of the target video."
        )
    if mode == "L2VA":
        return (
            "How the reference pictures align with the target video — <Picture 1> "
            f"(from [Shot {final_shot}]) aligns with the {end_time}-second mark of "
            "the target video."
        )
    raise ValueError(f"不支持的基础模式：{mode}")


def build_base_chinese_prompt(
    *,
    mode: str,
    input_mode: str,
    duration_seconds: int | float,
    simple_description: str = "",
    shot_1: str = "",
    shot_2_start: float = 2.0,
    shot_2: str = "",
    shot_3_start: float = 4.0,
    shot_3: str = "",
    constraints: str = "",
    overall_soundscape: str = "",
    non_diegetic_music: str = "",
    free_prompt: str = "",
    shots: Sequence[tuple[float, str]] | None = None,
) -> ChinesePromptResult:
    """Build the documented three-field structure for T/I/FL/L2VA.

    Free mode is intentionally passed through unchanged for advanced users.
    """

    if mode not in BASE_MODES:
        raise ValueError(f"基础中文编排不支持：{mode}")
    duration = float(duration_seconds)
    if duration <= 0:
        raise ValueError("视频时长必须大于0秒")

    body, shot_count, warnings = _build_shot_body(
        input_mode=input_mode,
        duration_seconds=duration,
        simple_description=simple_description,
        shot_1=shot_1,
        shot_2_start=shot_2_start,
        shot_2=shot_2,
        shot_3_start=shot_3_start,
        shot_3=shot_3,
        free_prompt=free_prompt,
        shots=shots,
    )
    if input_mode == "自由提示词":
        return ChinesePromptResult(body, mode, input_mode, "原样放行", 0)

    body = _compile_narration_shortcuts(body)
    body = _append_constraints(body, constraints)
    soundscape = (
        _clean(overall_soundscape)
        or "Generate natural and accurate ambient and action sounds that match the visuals; "
        "do not add unspecified dialogue."
    )
    music = _clean(non_diegetic_music) or "N/A"
    instruction = _alignment_instruction(mode, duration, shot_count)
    sections = []
    if instruction:
        sections.append(instruction)
    sections.extend(
        [
            f"integrated_multimodal_description: {body}",
            f"overall_soundscape: {soundscape}",
            f"non_diegetic_music: {music}",
        ]
    )
    return ChinesePromptResult(
        prompt="\n\n".join(sections),
        mode=mode,
        input_mode=input_mode,
        structure="基础三段式",
        shot_count=shot_count,
        warnings=warnings,
    )


_RETENTION_BY_ROLE = {
    "主角身份": ("fully_preserved", "完整保留人物身份、脸部、发型、服装和体型"),
    "配角/对手": ("fully_preserved", "完整保留人物身份、脸部、发型、服装和体型"),
    "场景环境": ("weak_reference", "参考空间、建筑、环境和整体氛围，不锁死单帧构图"),
    "服装造型": ("attribute_transfer", "把服装、发型或妆造特征迁移到对应角色"),
    "关键道具": ("fully_preserved", "保留道具的形状、材质、颜色和识别特征"),
    "表情状态": ("attribute_transfer", "迁移表情、情绪和面部状态，不复制参考人物身份"),
    "画风材质": ("weak_reference", "仅参考画风、材质和视觉质感"),
    "光影色调": ("weak_reference", "仅参考光线方向、色彩关系和明暗氛围"),
    "分镜图/N宫格": ("weak_reference", "参考画格顺序、构图和镜头规划，不在成片中保留宫格边框"),
}


def _preferred_alias(token: str, token_to_alias: Mapping[str, str], role: str) -> str:
    alias = _clean(token_to_alias.get(token, ""))
    return alias.removeprefix("@") if alias else role


def _shot_numbers(body: str) -> list[int]:
    """正文里出现过的 ``[Shot N]`` 编号（保留分析里要写「出现在哪些镜头」）。"""

    found = [int(item) for item in re.findall(r"\[Shot\s+(\d+)\]", str(body or ""))]
    return sorted(set(found)) or [1]


def _shot_appearances(numbers: Sequence[int]) -> str:
    return ", ".join(f"[Shot {number}]" for number in numbers)


def build_task_type_prefix(
    mode: str,
    usage: Mapping[str, Any] | None = None,
    references: Mapping[str, Any] | None = None,
) -> str:
    """summary 段开头的任务类型前缀（官方六种枚举）。

    * 首帧 / 首尾帧 / 尾帧 → ``keyframe completion``
    * 参考素材生成 → ``reference generation``
    * 只参考音色或氛围的音频 → ``+ audio reference``
    * 原样复用视频原声 → ``+ audio reuse``
    * 续镜 / 改片 → ``video continuation`` / ``video editing``

    多个任务用 ``+`` 连接，同一类型不重复出现。
    """

    pack = references if isinstance(references, Mapping) else {}
    audio_roles = pack.get("audio_roles") or {}
    audio_sources = pack.get("audio_sources") or {}
    video_roles = pack.get("video_roles") or {}
    tasks: list[str] = []

    def add(task: str) -> None:
        if task not in tasks:
            tasks.append(task)

    if str(mode) in {"I2VA", "FL2VA", "L2VA"}:
        add("keyframe completion")
    if str(mode) == "Ref2VA":
        add("reference generation")
    for token, source in audio_sources.items():
        if source == "video_soundtrack":
            add("audio reuse")
        elif audio_roles.get(token):
            add("audio reference")
    for token, role in video_roles.items():
        text = str(role or "")
        if "改片" in text or "源片" in text:
            add("video editing")
        elif "续镜" in text:
            add("video continuation")
    return " + ".join(tasks) if tasks else "reference generation"


def build_task_type_note(pack: Mapping[str, Any]) -> str:
    """改片场景必须带的固定句（官方原文）。"""

    video_roles = pack.get("video_roles") or {}
    for token, role in video_roles.items():
        text = str(role or "")
        if "改片" in text or "源片" in text:
            return f"The target video is an edited version of {token}."
    return ""


def _append_tweak(
    sentence: str,
    tweak: Any,
    alias_to_token: Mapping[str, str],
) -> str:
    """把「微调提示词」追加到用途声明句后面。

    官方写法是同一句话里多一个 ``Refine: …`` 从句——它跟在声明句后面，
    模型读起来是「这是什么素材」＋「这个素材要怎么调」，语义不打架。
    """

    text = _clean(tweak)
    if not text:
        return sentence
    compiled, _used = _compile_aliases(text, alias_to_token)
    return f"{sentence} Refine: {compiled}."


def build_usage_declarations(
    pack: Mapping[str, Any],
    subject_by_token: Mapping[str, str] | None = None,
    token_tweaks: Mapping[str, str] | None = None,
) -> list[str]:
    """三选项 → 官方语法的声明句。

    这些句子是「素材用途」在官方六段结构里的落点：写进 ``subject_definitions``，
    保留关系写进 ``retention_analysis``。预览与运行期共用这一份模板。

    ``token_tweaks`` 是「每个素材的微调提示词」，会以 ``Refine: …`` 从句
    追加在该素材的声明句后面。
    """

    subject_by_token = subject_by_token or {}
    token_to_alias = pack.get("token_to_alias") or {}
    picture_roles = pack.get("picture_roles") or {}
    audio_roles = pack.get("audio_roles") or {}
    alias_to_token = pack.get("alias_to_token") or {}
    tweaks = dict(token_tweaks or pack.get("token_tweaks") or {})
    declarations: list[str] = []
    for token, role in picture_roles.items():
        name = _preferred_alias(token, token_to_alias, role)
        if role == ROLE_CHARACTER:
            subject = subject_by_token.get(token) or "the character"
            sentence = (
                f"{subject} is the {name} defined by {token}, used as the on-screen character."
            )
        elif role == ROLE_BACKGROUND:
            sentence = (
                f"{token} is the background reference for this shot; its layout, props, "
                f"palette and lighting direction are authoritative."
            )
        else:
            continue
        declarations.append(_append_tweak(sentence, tweaks.get(token), alias_to_token))
    for token, role in audio_roles.items():
        if role != ROLE_AMBIENT:
            continue
        name = _preferred_alias(token, token_to_alias, role)
        sentence = (
            f"{token} is the ambience reference for this shot; {name} provides mood and texture only."
        )
        declarations.append(_append_tweak(sentence, tweaks.get(token), alias_to_token))
    return declarations


def _supplies_sentences(pack: Mapping[str, Any]) -> list[str]:
    """summary 段里逐条说明「每份素材 supplies 什么」。"""

    token_to_alias = pack.get("token_to_alias") or {}
    picture_roles = pack.get("picture_roles") or {}
    audio_roles = pack.get("audio_roles") or {}
    audio_sources = pack.get("audio_sources") or {}
    video_roles = pack.get("video_roles") or {}
    sentences: list[str] = []
    for token, role in picture_roles.items():
        name = _preferred_alias(token, token_to_alias, role)
        if role == ROLE_CHARACTER:
            sentences.append(f"{token} supplies the identity and appearance of {name}.")
        elif role == ROLE_BACKGROUND:
            sentences.append(f"{token} supplies the environment, layout and composition.")
    for token, role in audio_roles.items():
        source = audio_sources.get(token, "standalone")
        if role == ROLE_AMBIENT:
            sentences.append(f"{token} supplies ambience and texture only.")
        elif source == "video_soundtrack":
            sentences.append(f"{token} supplies the original soundtrack, reused as is.")
        else:
            sentences.append(f"{token} supplies voice timbre only.")
    for token, role in video_roles.items():
        sentences.append(f"{token} supplies the motion and timing for {role}.")
    return sentences


def build_ref_chinese_prompt(
    *,
    reference_pack: Mapping[str, Any],
    input_mode: str,
    duration_seconds: int | float,
    simple_description: str = "",
    shot_1: str = "",
    shot_2_start: float = 2.0,
    shot_2: str = "",
    shot_3_start: float = 4.0,
    shot_3: str = "",
    constraints: str = "",
    overall_soundscape: str = "",
    non_diegetic_music: str = "",
    free_prompt: str = "",
    shots: Sequence[tuple[float, str]] | None = None,
) -> ChinesePromptResult:
    """Build the six-section Chinese Ref2VA structure from connected assets."""

    if reference_pack.get("schema") != "h3sd-h3/full-reference-pack-v1.0":
        raise ValueError("请连接H3SD_H3全参考素材管理节点")
    duration = float(duration_seconds)
    body, shot_count, warnings = _build_shot_body(
        input_mode=input_mode,
        duration_seconds=duration,
        simple_description=simple_description,
        shot_1=shot_1,
        shot_2_start=shot_2_start,
        shot_2=shot_2,
        shot_3_start=shot_3_start,
        shot_3=shot_3,
        free_prompt=free_prompt,
        shots=shots,
    )
    alias_to_token: Mapping[str, str] = reference_pack.get("alias_to_token", {})
    picture_roles: Mapping[str, str] = reference_pack.get("picture_roles", {})
    token_to_alias: Mapping[str, str] = reference_pack.get("token_to_alias", {})
    video_roles: Mapping[str, str] = reference_pack.get("video_roles", {})
    video_retentions: Mapping[str, str] = reference_pack.get("video_retentions", {})
    audio_roles: Mapping[str, str] = reference_pack.get("audio_roles", {})
    audio_retentions: Mapping[str, str] = reference_pack.get("audio_retentions", {})
    audio_sources: Mapping[str, str] = reference_pack.get("audio_sources", {})
    audio_bindings = dict(reference_pack.get("audio_bindings", {}))

    definitions: list[str] = []
    retention: list[str] = []
    subject_index = 1
    picture_to_subject: dict[str, str] = {}
    # 只有「出镜人物」才配一个 ``<Subject N>``：官方规范里 Subject 表示
    # 可复用的可见内容，参考背景只占 ``<Picture N>``。
    for token, role in picture_roles.items():
        if role != ROLE_CHARACTER:
            continue
        subject = f"<Subject {subject_index}>"
        picture_to_subject[token] = subject
        subject_index += 1

    narration_body = _compile_narration_shortcuts(body)
    dialogue_body, director_audio_bindings, speaker_by_picture, dialogue_aliases = (
        _compile_ref_dialogue_shortcuts(
            narration_body,
            alias_to_token=alias_to_token,
            picture_to_subject=picture_to_subject,
        )
    )
    # A relationship authored next to the actual line is more precise than a
    # legacy upload-card binding, so it wins without mutating the source pack.
    audio_bindings.update(director_audio_bindings)
    compiled_body, remaining_aliases = _compile_aliases(dialogue_body, alias_to_token)
    used_aliases = tuple(dict.fromkeys((*dialogue_aliases, *remaining_aliases)))
    if input_mode == "自由提示词":
        return ChinesePromptResult(
            compiled_body,
            "Ref2VA",
            input_mode,
            "原样放行",
            0,
            used_aliases=used_aliases,
        )

    # 官方六段里的主体定义：全部英文，逐条说清每份素材是什么、干什么用。
    definitions.extend(build_usage_declarations(reference_pack, picture_to_subject))
    for token, role in video_roles.items():
        name = _preferred_alias(token, token_to_alias, role)
        definitions.append(f"{token} is the {name}, referenced for {role}.")
    for token, role in audio_roles.items():
        if role == ROLE_AMBIENT:
            # 背景声已经由 ``build_usage_declarations`` 写过了。
            continue
        name = _preferred_alias(token, token_to_alias, role)
        bound_picture = _clean(audio_bindings.get(token, ""))
        bound_subject = picture_to_subject.get(bound_picture, "")
        if bound_subject:
            speaker_index = speaker_by_picture.get(bound_picture)
            if speaker_index is None:
                # Backward compatibility for an older workflow that stored the
                # relationship on the upload card but did not author a line.
                speaker_index = list(picture_to_subject).index(bound_picture) + 1
            definitions.append(
                f"{token} is the {name}, used as the reference timbre and speaking style "
                f"of {bound_subject} (S{speaker_index})."
            )
        else:
            definitions.append(f"{token} is the {name}, referenced as {role}.")

    if not definitions:
        # 一个用途都没标注时，六段结构仍然要完整：这里如实说明本镜没有指定用途，
        # 不替用户编造用途句。
        definitions.append(
            "No subject, background or ambience reference is assigned in this shot."
        )

    # 保留分析：官方两套固定标记（视觉四档、音频四档）。
    appearances = _shot_appearances(_shot_numbers(compiled_body))
    for token, role in picture_roles.items():
        if not role:
            # 没有标注用途的素材：不产生定义句，也不产生保留句。
            continue
        marker, detail = picture_retention_for(role)
        if token in picture_to_subject:
            subject = picture_to_subject[token]
            retention.append(
                f"{subject} (appears in {appearances}): {marker} - {detail}."
            )
        else:
            retention.append(f"{token}: {marker} - {detail}.")
    for token, role in video_roles.items():
        marker, detail = video_retention_for(role)
        stored = str(video_retentions.get(token) or "")
        if stored in VISUAL_RETENTION_MARKERS and stored != marker:
            marker = stored
        retention.append(f"{token}: {marker} - {detail}.")
    for token, role in audio_roles.items():
        source = str(audio_sources.get(token) or "standalone")
        marker, detail = audio_retention_for(role, source)
        stored = str(audio_retentions.get(token) or "")
        if stored in AUDIO_RETENTION_MARKERS and stored != marker:
            marker = stored
        retention.append(f"{token}: {marker} - {detail}.")

    goal = _clean(compiled_body)
    compiled_body = _append_constraints(compiled_body, constraints)
    soundscape = (
        _clean(overall_soundscape)
        or "Generate natural and accurate ambient and action sounds that match the visuals; "
        "do not add unspecified dialogue."
    )
    music = _clean(non_diegetic_music) or "N/A"

    # summary：任务类型前缀（官方枚举）+ 逐条 supplies 说明 + 时长与成片目标句。
    # 这一段完全由内核生成，因此是英文；用户自己写的画面内容留在
    # detailed_description 里，不混进结构段。
    task_types = build_task_type_prefix("Ref2VA", None, reference_pack)
    supplies = _supplies_sentences(reference_pack)
    note = build_task_type_note(reference_pack)
    summary_parts = [f"[{task_types}]"]
    if supplies:
        summary_parts.append(" ".join(supplies))
    summary_parts.append(
        f"Create a {_format_seconds(duration)}-second video as described in "
        f"the detailed description."
    )
    summary = " ".join(summary_parts)
    if note:
        summary = f"{note} {summary}"

    prompt = "\n\n".join(
        [
            "subject_definitions:\n" + "\n".join(definitions),
            "summary:\n" + summary,
            "retention_analysis:\n" + "\n".join(retention),
            "detailed_description:\n" + compiled_body,
            "overall_soundscape:\n" + soundscape,
            "non_diegetic_music:\n" + music,
        ]
    )
    return ChinesePromptResult(
        prompt=prompt,
        mode="Ref2VA",
        input_mode=input_mode,
        structure="全参考六段式",
        shot_count=shot_count,
        used_aliases=used_aliases,
        warnings=warnings,
    )


def validate_required_sections(prompt: str, mode: str) -> tuple[str, ...]:
    """Return missing section names without rewriting advanced-user prompts."""

    text = str(prompt or "")
    required: Sequence[str]
    if mode == "Ref2VA":
        required = (
            "subject_definitions:",
            "summary:",
            "retention_analysis:",
            "detailed_description:",
            "overall_soundscape:",
            "non_diegetic_music:",
        )
    elif mode in BASE_MODES:
        required = (
            "integrated_multimodal_description:",
            "overall_soundscape:",
            "non_diegetic_music:",
        )
    else:
        raise ValueError(f"未知H3模式：{mode}")
    return tuple(section for section in required if section not in text)


def parse_prompt_rows(
    rows: Sequence[Mapping[str, Any]] | None,
    duration_seconds: int | float = 5.0,
) -> list[tuple[float, str]]:
    """把结构化的「分行提示词」解析成内核可用的 ``[(起始秒, 正文)]``。

    这是分行提示词的**结构化入口**：界面把每一行交给内核时走这里，
    不用先把行拼成文本再解析回来——那样会丢掉毫秒精度，
    也会让「3秒后镜头拉开」这种正文被误当成时间码。

    规则与界面上的联动规则一致：

    * 首行起始秒固定 0；
    * 相邻行首尾相接（第 i 行结束秒＝第 i+1 行起始秒）；
    * 末行结束秒＝本镜时长；
    * 起点严格递增。

    这里做的是**归一化**而不是**报错**：填错的时间由状态层
    （``control_desk_state._resolve_prompt_rows``）报错，
    内核只负责把已经合法的时间轴变成正文。
    """

    try:
        duration = max(0.0, float(duration_seconds))
    except (TypeError, ValueError):
        duration = 5.0

    entries: list[tuple[float, str]] = []
    previous_end = 0.0
    for index, item in enumerate(_coerce_prompt_rows(rows)):
        if not isinstance(item, Mapping):
            continue
        text = _clean(item.get("text"))
        start = _optional_float(item.get("start"))
        end = _optional_float(item.get("end"))
        if index == 0:
            start = 0.0
        elif start is None or start < previous_end:
            start = previous_end
        if end is None or end < start:
            end = duration
        end = min(max(end, start), duration)
        entries.append((round(start, 3), text))
        previous_end = end
    return entries


def _parse_balanced_storyboard(
    content: str,
    duration_seconds: int | float,
) -> list[tuple[float, str]]:
    """Parse one compact storyboard box into ``[(起始秒, 正文)]``.

    Accepted examples include ``0秒｜开场`` and ``00:02.500｜切到近景``.
    Lines without explicit timecodes are distributed evenly across the clip.
    段数不限（旧版限制 3 段）。
    """

    lines = [line.strip() for line in str(content or "").splitlines() if line.strip()]
    if not lines:
        raise ValueError("时间轴分镜至少需要填写一个镜头")

    parsed: list[tuple[float | None, str]] = []
    pattern = re.compile(
        r"^\s*(?:(?P<minute>\d{1,2}):(?P<second>\d{2}(?:\.\d+)?)|(?P<plain>\d+(?:\.\d+)?)\s*(?:秒|s))"
        r"(?:\s*[-—–~至到]\s*\d+(?:\.\d+)?\s*(?:秒|s)?)?\s*[|｜:：,，\-—–]?\s*(?P<body>.+)$",
        re.IGNORECASE,
    )
    for line in lines:
        match = pattern.match(line)
        if not match:
            parsed.append((None, line))
            continue
        if match.group("plain") is not None:
            start = float(match.group("plain"))
        else:
            start = int(match.group("minute")) * 60 + float(match.group("second"))
        parsed.append((start, match.group("body").strip()))

    count = len(parsed)
    defaults = [0.0] if count == 1 else [index * float(duration_seconds) / count for index in range(count)]
    starts = [defaults[index] if item[0] is None else float(item[0]) for index, item in enumerate(parsed)]
    if abs(starts[0]) > 1e-6:
        raise ValueError("第一个镜头必须从0秒开始")
    if any(start < 0 or start >= float(duration_seconds) for start in starts):
        raise ValueError(f"镜头时间必须位于0到{duration_seconds}秒之间")
    if any(current <= previous for previous, current in zip(starts, starts[1:])):
        raise ValueError("镜头开始时间必须严格递增")

    return [(round(starts[index], 3), parsed[index][1]) for index in range(count)]


def _coerce_prompt_rows(value: Any) -> list[Mapping[str, Any]]:
    """把「分行提示词」统一成 ``[{start, end, text}]`` 列表。

    节点控件收到的只能是字符串（JSON），预览与运行期都走这里，
    所以「界面看到的行」与「真正送进内核的行」是同一份。
    """

    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            value = json.loads(text)
        except (TypeError, ValueError):
            return []
    if isinstance(value, Mapping):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def build_balanced_chinese_prompt(
    *,
    mode: str,
    input_mode: str,
    duration_seconds: int | float,
    content: str,
    overall_soundscape: str = "",
    non_diegetic_music: str = "",
    constraints: str = "",
    advanced_supplement: str = "",
    reference_pack: Mapping[str, Any] | None = None,
    shot_size: str = "自动/未指定",
    camera_movement: str = "自动/未指定",
    camera_speed: str = "自动/未指定",
    motion_strength: str = "自动/未指定",
    n_grid: str = "不使用N宫格",
    grid_order: str = "从左到右、从上到下",
    prompt_rows: Any = None,
    camera_focus: str = "",
) -> ChinesePromptResult:
    """Balanced public UI for all five modes without translation or an API."""

    if mode not in ALL_MODES:
        raise ValueError(f"不支持的H3模式：{mode}")
    mode_kind = _BALANCED_INPUT_MODE_ALIASES.get(str(input_mode))
    if mode_kind is None:
        raise ValueError(f"不支持的填写方式：{input_mode}")
    main_content = _strip_editor_heading(content)
    rows = _coerce_prompt_rows(prompt_rows)
    if not rows and not main_content:
        raise ValueError("请填写镜头内容")

    common = {
        "duration_seconds": float(duration_seconds),
        "constraints": _strip_editor_heading(constraints),
        "overall_soundscape": _strip_editor_heading(overall_soundscape),
        "non_diegetic_music": _strip_editor_heading(non_diegetic_music),
    }
    supplement = _strip_editor_heading(advanced_supplement)
    director_controls: list[str] = []
    control_ir: list[str] = []
    if str(shot_size) not in ("", "自动/未指定"):
        director_controls.append(f"Shot size: {_SHOT_SIZE_IR.get(str(shot_size), str(shot_size))}")
        control_ir.append(f"shot_size={_SHOT_SIZE_IR.get(str(shot_size), str(shot_size))}")
    if str(camera_movement) not in ("", "自动/未指定"):
        director_controls.append(
            f"Camera movement: {_CAMERA_MOVEMENT_IR.get(str(camera_movement), str(camera_movement))}"
        )
        control_ir.append(
            f"movement={_CAMERA_MOVEMENT_IR.get(str(camera_movement), str(camera_movement))}"
        )
    if str(camera_speed) not in ("", "自动/未指定"):
        director_controls.append(
            f"Camera speed: {_CAMERA_SPEED_IR.get(str(camera_speed), str(camera_speed))}"
        )
        control_ir.append(f"speed={_CAMERA_SPEED_IR.get(str(camera_speed), str(camera_speed))}")
    if str(motion_strength) not in ("", "自动/未指定"):
        director_controls.append(
            f"Subject motion amplitude: {_MOTION_STRENGTH_IR.get(str(motion_strength), str(motion_strength))}"
        )
        control_ir.append(
            f"subject_motion_amplitude={_MOTION_STRENGTH_IR.get(str(motion_strength), str(motion_strength))}"
        )
    if mode == "Ref2VA" and str(n_grid) not in ("", "不使用N宫格"):
        director_controls.append(
            f"N-grid reference: interpret the storyboard as {n_grid} read in the order "
            f"{grid_order}; the final video must keep no grid border, collage or split screen"
        )
    # 运镜焦点：单独一行落在 Director note 里，同时进 camera_control_ir 摘要行。
    focus_text = _clean(camera_focus)
    focus_line = f"Camera focus: {focus_text}" if focus_text else ""
    if focus_text:
        control_ir.append(f"focus={focus_text}")
    if director_controls:
        control_text = "; ".join(director_controls) + "."
        if focus_line:
            control_text += f"\n{focus_line}"
        if control_ir:
            control_text += "\ncamera_control_ir: " + "; ".join(control_ir) + "."
        supplement = f"{supplement}\n{control_text}".strip() if supplement else control_text
    elif focus_line:
        control_text = focus_line
        if control_ir:
            control_text += "\ncamera_control_ir: " + "; ".join(control_ir) + "."
        supplement = f"{supplement}\n{control_text}".strip() if supplement else control_text

    if mode_kind == "passthrough":
        raw = main_content
        if rows:
            # 高级直通：行内容原样透传，不分段、不加时间戳。
            joined = "\n".join(_clean(item.get("text")) for item in rows).strip()
            if joined:
                raw = joined
        kwargs = {**common, "input_mode": "自由提示词", "free_prompt": raw}
    elif rows:
        # 有分行提示词：走分镜编排路径，忽略「创作方式＝自然」的单段假设。
        entries = parse_prompt_rows(rows, float(duration_seconds))
        if not entries:
            raise ValueError("请填写镜头内容")
        if supplement:
            last_index = len(entries) - 1
            entries[last_index] = (
                entries[last_index][0],
                entries[last_index][1] + f"\nDirector note: {supplement}",
            )
        kwargs = {**common, "input_mode": "分镜编排", "shots": entries}
    elif mode_kind == "timeline":
        entries = _parse_balanced_storyboard(main_content, float(duration_seconds))
        if supplement:
            last_index = len(entries) - 1
            entries[last_index] = (
                entries[last_index][0],
                entries[last_index][1] + f"\nDirector note: {supplement}",
            )
        kwargs = {**common, "input_mode": "分镜编排", "shots": entries}
    else:
        description = main_content
        if supplement:
            description += f"\nDirector note: {supplement}"
        kwargs = {**common, "input_mode": "简单描述（推荐）", "simple_description": description}

    if mode == "Ref2VA":
        if reference_pack is None:
            raise ValueError("Ref2VA需要连接H3SD全参考素材包")
        return build_ref_chinese_prompt(reference_pack=reference_pack, **kwargs)
    return build_base_chinese_prompt(mode=mode, **kwargs)
