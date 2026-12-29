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
    from .mention_core import compile_connected_mentions, scan_raw_mentions
    from .h3_official_vocab import (
        CAMERA_MOTION_VERBS,
        DIALOGUE_EMOTION_PHRASES,
        DIALOGUE_VOICE_PHRASES,
        LEGACY_SPEED_WARNINGS,
        SHOT_SIZE_PHRASES,
        check_body_language,
        normalise_amplitude,
        normalise_motion_type,
        normalise_shot_size,
        normalise_speed,
        subject_definition_sentence,
        subject_role_phrase,
    )
    from .h3_official_vocab import VISUAL_RETENTION_DETAILS
    from .h3_reference_pack import (
        AUDIO_RETENTION_DETAILS,
        AUDIO_RETENTION_MARKERS,
        ROLE_AMBIENT,
        ROLE_BACKGROUND,
        ROLE_CHARACTER,
        VISUAL_RETENTION_MARKERS,
        alias_key,
        attach_subjects,
        audio_retention_for,
        picture_retention_for,
        video_retention_for,
    )
except ImportError:  # direct pure-module tests
    from mention_core import compile_connected_mentions, scan_raw_mentions
    from h3_official_vocab import (  # type: ignore[no-redef]
        CAMERA_MOTION_VERBS,
        DIALOGUE_EMOTION_PHRASES,
        DIALOGUE_VOICE_PHRASES,
        LEGACY_SPEED_WARNINGS,
        SHOT_SIZE_PHRASES,
        check_body_language,
        normalise_amplitude,
        normalise_motion_type,
        normalise_shot_size,
        normalise_speed,
        subject_definition_sentence,
        subject_role_phrase,
    )
    from h3_official_vocab import VISUAL_RETENTION_DETAILS  # type: ignore[no-redef]
    from h3_reference_pack import (  # type: ignore[no-redef]
        AUDIO_RETENTION_DETAILS,
        AUDIO_RETENTION_MARKERS,
        ROLE_AMBIENT,
        ROLE_BACKGROUND,
        ROLE_CHARACTER,
        VISUAL_RETENTION_MARKERS,
        alias_key,
        attach_subjects,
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
#: 主体标签也会出现在正文里（``@主体名`` → ``<Subject N>``），编译时要认。
_SUBJECT_TOKEN_PATTERN = re.compile(r"<(?:Picture|Video|Audio|Subject)\s+\d+>")
#: 内联块定界符用的零宽字符（与 ``control_desk_dialogue.BLOCK_ALPHABET`` 一致）。
#: 正文里残留的这些字符是**结构字符**，不能进最终提示词：
#: 官方要求 ``<d>`` 内只有语言标签 + 用户原文。
_BLOCK_MARKER_CHARS = frozenset(("\u200b", "\u2060", "\u200c", "\ufeff"))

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

def _camera_control_text(
    shot_size: Any,
    camera_movement: Any,
    camera_speed: Any,
    motion_strength: Any,
) -> tuple[str, tuple[str, ...]]:
    """把镜头参数（景别/运镜/运镜幅度/镜头速度）拼成官方自然英文句。

    官方句式：``The camera <motion verb> <amplitude> <speed>, framing <shot size>.``
    例如 ``The camera pushes in with small amplitude at slow speed, framing a close-up.``
    幅度与速度都缺省时，只写运镜；连运镜都没有时，退化成 ``The camera frames …``。

    返回 ``(text, warnings)``：text 是写进正文的自然句（可为空串），warnings 是
    「官方无对应档」之类的提示。官方速度只有 slow / fast 两档（normal 省略），
    「先慢后快 / 先快后慢」没有对应档，按接近的速度写入并告警。
    """

    sentences: list[str] = []
    warnings: list[str] = []

    motion_word = normalise_motion_type(camera_movement)
    motion_verb = CAMERA_MOTION_VERBS.get(motion_word, "") if motion_word else ""
    # 幅度（官方 amplitude）：旧「人物动作幅度」的轻微/自然/明显/强烈由词表层迁移。
    amplitude_phrase = normalise_amplitude(motion_strength)
    speed_phrase = normalise_speed(camera_speed)
    shot_key = normalise_shot_size(shot_size)
    shot_phrase = SHOT_SIZE_PHRASES.get(shot_key, "") if shot_key else ""

    # 官方顺序固定为 幅度 在前、速度 在后（与官方示例的 "with small amplitude at slow speed" 一致）。
    modifiers = " ".join(part for part in (amplitude_phrase, speed_phrase) if part)

    if motion_verb:
        clause = f"The camera {motion_verb}"
        if modifiers:
            clause += f" {modifiers}"
        if shot_phrase:
            clause += f", framing {shot_phrase}"
        sentences.append(clause + ".")
    elif modifiers:
        clause = f"The camera moves {modifiers}"
        if shot_phrase:
            clause += f", framing {shot_phrase}"
        sentences.append(clause + ".")
    elif shot_phrase:
        sentences.append(f"The camera frames {shot_phrase}.")

    speed_label = _clean(camera_speed)
    if speed_label in LEGACY_SPEED_WARNINGS:
        warnings.append(
            f"镜头速度「{speed_label}」官方没有对应档，已按接近的速度写入，建议手动微调。"
        )

    return "\n".join(sentences), tuple(warnings)


#: 句子切分：英文句末标点后跟空白、中文句末标点、换行都算断句。
#: 用「点后面必须跟空白」来切，才不会把 ``00:04.500`` 这种时间戳切碎。
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])(?=\s)|[。！？；;]+|[\r\n]+")
#: 表示「这段没有声音」的写法，不算句。
_EMPTY_SOUND_VALUES = {"N/A", "NONE", "NA"}


def count_sentences(value: Any) -> int:
    """数句子数：中文/英文句末标点与换行都断句，``N/A`` / ``none`` 记 0 句。"""

    text = _clean(value)
    if not text or text.upper().strip(".") in _EMPTY_SOUND_VALUES:
        return 0
    parts = [part.strip(" \t.,，、；;。") for part in _SENTENCE_SPLIT.split(text)]
    return len([part for part in parts if part])


def _sound_length_warnings(overall_soundscape: Any, non_diegetic_music: Any) -> tuple[str, ...]:
    """官方句数口径：声景 1–4 句、配乐 1–3 句。超了只提醒，不阻断生成。"""

    warnings: list[str] = []
    for label, limit, value in (
        ("整体声景（overall_soundscape）", 4, overall_soundscape),
        ("非叙事配乐（non_diegetic_music）", 3, non_diegetic_music),
    ):
        count = count_sentences(value)
        if count > limit:
            warnings.append(
                f"{label}写了 {count} 句，官方建议 1–{limit} 句，建议压缩（不影响生成）。"
            )
    return tuple(warnings)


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


#: 内联块的占位符（Unicode 私有区）：与 control_desk_dialogue 的定义一致。
#: 块编译不出来时用它把占位符抹掉 —— 私有区字符绝不能漏给模型。
_MARKER_PATTERN = re.compile("\ue000.*?\ue001")


def _strip_markers(text: str) -> str:
    """把没被替换掉的占位符抹掉。"""

    return _MARKER_PATTERN.sub("", str(text or ""))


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


def _compile_mentions(
    text: str,
    alias_to_token: Mapping[str, str],
    *,
    noun: str = "主体或素材",
    unavailable_message: str = "以下@名称没有对应的主体或素材",
) -> tuple[str, tuple[str, ...]]:
    """逐镜作用域的 @ 编译：主体名与素材别名共用一张表，主体优先。

    主体名解析成 <Subject N>，素材别名解析成 <Picture N> / <Audio N>；
    两张表合并时主体覆盖同名素材（官方 §2：标签含义跨段一致，主体优先）。
    """

    return compile_connected_mentions(
        text,
        alias_to_token,
        token_pattern=_SUBJECT_TOKEN_PATTERN,
        noun=noun,
        unavailable_message=unavailable_message,
    )


def _compile_global_prompt(
    text: str,
    material_aliases: Mapping[str, str],
    subject_aliases: Mapping[str, str],
) -> tuple[str, tuple[str, ...]]:
    """全局提示词只能 @素材。

    主体是逐镜的：各镜的 <Subject N> 编号不同，全局段没有统一编号可指。
    所以主体名写进全局提示词要在生成前就说清楚，而不是等模型收到一个
    指向别镜的编号。
    """

    source = str(text or "")
    if not source.strip():
        return "", ()
    for alias in sorted(subject_aliases, key=len, reverse=True):
        for _start, _end, raw in scan_raw_mentions(source):
            if raw == alias or raw.startswith(alias):
                raise ValueError(
                    f"全局提示词只能 @素材；『{alias.lstrip('@')}』是主体名，"
                    "请写进分镜提示词里用"
                )
    return compile_connected_mentions(
        source,
        material_aliases,
        token_pattern=_REFERENCE_TOKEN_PATTERN,
        noun="素材",
        unavailable_message="以下@素材没有连接或已经被禁止，亦可能已改名",
    )


def _dialogue_text(value: str) -> str:
    """Normalise one user-authored line without translating or rewriting it."""

    # 零宽的块定界符残渣是结构字符，不能进 ``<d>``（官方要求里面只有
    # 语言标签 + 用户原文）。合法定界符不会走到这里 —— 它已被编译成官方句。
    text = "".join(
        char for char in str(value or "") if char not in _BLOCK_MARKER_CHARS
    ).strip()
    quote_pairs = (("“", "”"), ("「", "」"), ("『", "』"), ('"', '"'))
    for left, right in quote_pairs:
        if len(text) >= 2 and text.startswith(left) and text.endswith(right):
            text = text[len(left):-len(right)].strip()
            break
    # 波浪号 / 项目符号 / 装饰性省略号：官方 ref §6.4 要求去掉。
    text = re.sub(r"[~〜～]+", "", text)
    text = re.sub(r"^[\-•·*]+\s*", "", text)
    text = re.sub(r"…{1,}", ".", text)
    text = re.sub(r"\.{3,}", ".", text)
    # 句末标点统一到官方基础写法：陈述句 . / 问句 ? / 感叹句 !
    if text:
        ending = {"。": ".", "？": "?", "！": "!"}
        last = text[-1]
        if last in ending:
            text = text[:-1] + ending[last]
        elif last not in ".?!":
            text += "."
    # 重复装饰标点：官方要求去掉（?? → ?，…… → .）。
    text = re.sub(r"([.!?])\1+", r"\1", text)
    return text


def speaker_identity_key(subject_name: Any = "", speaker_name: Any = "") -> str:
    """说话人的稳定身份键（跨镜 ``(Sx)`` 的唯一依据）。

    * 绑了主体 → ``subject:<主体名规范化>``；
    * 没绑主体 → ``name:<说话人名称规范化>``。

    规范化走 ``alias_key``（与素材别名同一套规则），所以「女主角」与「女主角 」
    认成同一个人 —— 跨镜的 ID 才稳。

    工作台层（``control_desk_dialogue``）与内核层必须用**同一份**规则，
    否则抽屉里的说话人与内联快捷式会拿到两个不同的编号。
    """

    text = str(subject_name or "").strip()
    if text:
        key = alias_key(text)
        if key:
            return "subject:" + key
    text = str(speaker_name or "").strip()
    key = alias_key(text)
    return ("name:" + key) if key else ""


def _delivery_phrase(voice: Any, emotion: Any) -> tuple[str, str]:
    """中文档位 → 英文「音色短语核心」与「完整语气短语」。

    官方 base §5.4 要求说话人首次出现时给足识别信息（音高／音色／语速／口音）。
    本项目只落地音色与情绪两项：**口音／语速没有官方的可枚举口径**（官方指南
    与 H3 模型卡都没有方言设定），挂假档位只会误导，所以不拼。

    返回 ``(核心名词短语, 完整语气短语)``：核心用于「没有主体标签」时当身份短语，
    完整短语用于「有主体标签」时当语气描述。
    """

    noun = DIALOGUE_VOICE_PHRASES.get(str(voice or ""), "")
    adj = DIALOGUE_EMOTION_PHRASES.get(str(emotion or ""), "")
    # 冠词统一在这里加一次：情绪形容词要落在冠词之后（a calm clear voice）。
    if noun:
        core = ("a " + " ".join(part for part in (adj, noun) if part)).strip()
    elif adj:
        core = "a " + adj + " tone"
    else:
        core = ""
    text = "in " + core if core else ""
    return core, text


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
        raw_line = str(match.group("line") or "")
        # 内联块已经被编译成官方句（带 <d>）→ 这一行不是快捷句，原样保留。
        # 否则「旁白：<块>」会被再包一层，官方句式就重复了。
        if "<d>" in raw_line or _MARKER_PATTERN.search(raw_line):
            return match.group(0)
        line = _dialogue_text(raw_line)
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
    subject_alias_to_token: Mapping[str, str],
    picture_to_subject: Mapping[str, str],
    subject_name_by_token: Mapping[str, str] | None = None,
    speaker_ids: Any = None,
) -> tuple[str, dict[str, str], dict[str, int], tuple[str, ...]]:
    """Compile ``@人物 @参考声音N 台词：...`` into H3 speaker syntax.

    ``@`` remains a public H3SD editing convention.  H3 itself receives only
    ``<Subject N>``, ``<Audio N>``, stable ``(Sx)`` IDs and ``<d>`` dialogue.
    The optional audio alias is deliberately resolved here, in the director,
    so an upload card never has to know which character will speak later.
    """

    raw = str(text or "")
    subject_aliases = sorted(
        (alias for alias in subject_alias_to_token if str(alias).startswith("@")),
        key=len,
        reverse=True,
    )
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
    # 人物位可以写主体名，也可以写绑定了主体的参考图别名：合并后按长度降序，
    # 最长匹配优先（与 @ 编译同一套规则）。
    person_aliases = sorted(
        {alias for alias in (*subject_aliases, *picture_aliases)},
        key=len,
        reverse=True,
    )
    if not person_aliases:
        return raw, {}, {}, ()

    person_part = "|".join(re.escape(alias) for alias in person_aliases)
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

    speaker_by_subject: dict[str, int] = {}
    # 全片说话人 registry（工作台算好传进来）：官方要求「同一说话人跨镜头保持
    # 同一个 ID」，所以这里**不再逐镜重新编号**。
    external_ids = _coerce_json_value(speaker_ids, {})
    if not isinstance(external_ids, Mapping):
        external_ids = {}
    names_by_token = dict(subject_name_by_token or {})
    local_next = 0
    for value in external_ids.values():
        assigned = str(value or "")
        if assigned.startswith("S") and assigned[1:].isdigit():
            local_next = max(local_next, int(assigned[1:]))

    def resolve_speaker_number(subject: str) -> int:
        """说话人编号：优先用全片 registry，没有才退回本函数内局部编号。"""

        nonlocal local_next
        name = str(names_by_token.get(subject) or "")
        key = speaker_identity_key(name)
        assigned = str(external_ids.get(key) or "")
        if assigned.startswith("S") and assigned[1:].isdigit():
            return int(assigned[1:])
        if subject not in speaker_by_subject:
            local_next += 1
            speaker_by_subject[subject] = local_next
        return speaker_by_subject[subject]

    audio_to_subject: dict[str, str] = {}
    subject_to_audio: dict[str, str] = {}
    used_aliases: list[str] = []

    def resolve_speaker(alias: str) -> str:
        """人物位 → <Subject N>：主体名优先，其次绑定了主体的参考图。"""

        subject = str(subject_alias_to_token.get(alias) or "")
        if subject:
            return subject
        picture_token = str(alias_to_token.get(alias) or "")
        if picture_token.startswith("<Picture "):
            return str(picture_to_subject.get(picture_token) or "")
        return ""

    def replace(match: re.Match[str]) -> str:
        person_alias = match.group("person")
        audio_alias = match.groupdict().get("audio") or ""
        raw_line = str(match.group("line") or "")
        # 内联块已经被编译成官方句（带 <d>）→ 原样保留，别再包一层。
        # 「@人物说：<块>」里的引导语由用户自己写，按口径保留在原位。
        if "<d>" in raw_line or _MARKER_PATTERN.search(raw_line):
            return match.group(0)
        line = _dialogue_text(raw_line)
        if not line:
            raise ValueError(f"{person_alias}的台词不能为空")

        subject = resolve_speaker(person_alias)
        if not subject:
            raise ValueError(
                f"{person_alias}不能作为说话人；"
                "请在本镜的「主体」里命名并选中它"
            )
        speaker = resolve_speaker_number(subject)
        used_aliases.append(person_alias)

        if audio_alias:
            audio_token = str(alias_to_token[audio_alias])
            previous = audio_to_subject.get(audio_token)
            if previous and previous != subject:
                raise ValueError(f"{audio_alias}不能同时绑定给两个不同人物")
            previous_audio = subject_to_audio.get(subject)
            if previous_audio and previous_audio != audio_token:
                raise ValueError(f"{person_alias}在同一段视频中只能使用一路参考声音")
            audio_to_subject[audio_token] = subject
            subject_to_audio[subject] = audio_token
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
    # 外部 registry 里、且本镜有主体的说话人：编号也写进 speaker_by_subject，
    # 这样「参考声音绑定到某个主体」的说明句用的是同一个 (Sx)。
    for key, value in external_ids.items():
        assigned = str(value or "")
        if not (assigned.startswith("S") and assigned[1:].isdigit()):
            continue
        for token, name in names_by_token.items():
            if speaker_identity_key(name) == key:
                speaker_by_subject.setdefault(token, int(assigned[1:]))
                break
    return compiled, audio_to_subject, speaker_by_subject, tuple(dict.fromkeys(used_aliases))



def _build_shot_entries(
    *,
    input_mode: str,
    duration_seconds: int | float,
    simple_description: str,
    shot_1: str,
    shot_2_start: float,
    shot_2: str,
    shot_3_start: float,
    shot_3: str,
    shots: Sequence[tuple[float, str]] | None = None,
    global_text: str = "",
) -> tuple[list[tuple[float, str]], int, tuple[str, ...]]:
    """正文 → 段落条目列表 ``[(起始秒, 正文), …]``。

    **形态是涌现的**：一行＝一条目（``[Shot 1]`` 整段），多行＝多条目
    （``[Shot N] At MM:SS.mmm, the shot cuts to …``）。所以这里既不读「创作方式」，
    也不新增任何形态开关 —— 条目数就是形态。

    「自由提示词」不在这里处理：它整段透传、不分段，由 :func:`_build_shot_body`
    单独走（画布节点的「高级直通」仍保留这个行为）。
    """

    prefix = _clean(global_text)
    if input_mode == "简单描述（推荐）":
        description = _clean(simple_description)
        if not description:
            raise ValueError("请填写视频内容")
        if prefix:
            description = f"{prefix}\n{description}"
        return [(0.0, description)], 1, ()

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

    if prefix and entries:
        entries[0] = (entries[0][0], f"{prefix}\n{entries[0][1]}")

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
    return entries, len(entries), tuple(warnings)


def _render_shot_entries(entries: Sequence[tuple[float, str]]) -> str:
    """段落条目 → 官方正文（``[Shot N]`` 结构）。

    官方写法：``[Shot 2] At 00:04.000, the shot cuts to …``（时间戳＝新镜头开始时刻）。
    官方基础模式指南 §4.2 把普通切镜的短语限定为 camera/shots cuts to、
    transitions to、changes to、switches to 五种，这里用其中最通用的一种。
    """

    if not entries:
        return ""
    parts = [f"[Shot 1] {entries[0][1]}"]
    for index, (start, content) in enumerate(entries[1:], start=2):
        parts.append(f"[Shot {index}] At {_format_cut_time(start)}, the shot cuts to {content}")
    return "\n\n".join(parts)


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
    global_text: str = "",
) -> tuple[str, int, tuple[str, ...]]:
    if input_mode not in CHINESE_PROMPT_MODES:
        raise ValueError(f"不支持的填写方式：{input_mode}")

    # 全局提示词排在第一段之前（与既有拼接口径一致：全局 → 本镜）。
    prefix = _clean(global_text)

    if input_mode == "自由提示词":
        raw = _clean(free_prompt)
        if not raw:
            raise ValueError("选择自由提示词时，请填写自由提示词")
        if prefix:
            raw = f"{prefix}\n{raw}"
        return raw, 0, ()

    entries, shot_count, warnings = _build_shot_entries(
        input_mode=input_mode,
        duration_seconds=duration_seconds,
        simple_description=simple_description,
        shot_1=shot_1,
        shot_2_start=shot_2_start,
        shot_2=shot_2,
        shot_3_start=shot_3_start,
        shot_3=shot_3,
        shots=shots,
        global_text=global_text,
    )
    return _render_shot_entries(entries), shot_count, warnings


def _apply_body_items(
    entries: Sequence[tuple[float, str]],
    items: Sequence[Mapping[str, Any]],
) -> list[tuple[float, str]]:
    """把台词句、可见文字句**落进对应段落**。

    两条路：

    * **内联块**（带 ``marker``）：**就地替换** —— 段落里的占位符换成这句官方句，
      用户自己写的引导语原样留在原位（这是第 48 节确认的口径）；
    * **旧抽屉数据**（没有 ``marker``）：按时间**追加**到段落末尾（既有行为，老项目不变）。
    """

    result = [(float(start), str(text)) for start, text in entries]
    if not result:
        return result
    for item in items:
        text = str(item.get("text") or "").strip()
        marker = str(item.get("marker") or "")
        if marker:
            for index, (entry_start, entry_text) in enumerate(result):
                if marker in entry_text:
                    result[index] = (entry_start, entry_text.replace(marker, text, 1))
                    break
            continue
        if not text:
            continue
        try:
            moment = float(item.get("start"))
        except (TypeError, ValueError):
            moment = 0.0
        target = 0
        for index, (entry_start, _) in enumerate(result):
            if entry_start <= moment:
                target = index
            else:
                break
        entry_start, entry_text = result[target]
        result[target] = (entry_start, f"{entry_text}\n{text}" if entry_text else text)
    # 块编译不出来时占位符会留在正文里：抹掉，绝不把私有区字符漏给模型。
    return [(start, _strip_markers(text)) for start, text in result]


def _coerce_json_value(value: Any, fallback: Any) -> Any:
    """节点输入是 JSON 字符串；这里解回结构，解不动就回默认值。"""

    if isinstance(value, (Mapping, list, tuple)):
        return value
    text = str(value or "").strip()
    if not text:
        return fallback
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError):
        return fallback
    if isinstance(fallback, dict) and isinstance(parsed, dict):
        return parsed
    if isinstance(fallback, list) and isinstance(parsed, list):
        return parsed
    return fallback


def _segment_index(moment: float, starts: Sequence[float]) -> int:
    """某个时刻落在第几段（起始时间不大于它的最后一段）。"""

    index = 0
    for position, value in enumerate(starts):
        if value <= moment:
            index = position
        else:
            break
    return index


def _speaker_identity(
    speaker: Mapping[str, Any],
    tokens: Mapping[str, str],
) -> tuple[str, str]:
    """（身份短语, 语气短语）。

    官方 base §5.4：身份短语、ID、动作、语气写在 d 标签**外面**。
    """

    subject_name = str(speaker.get("subject") or "").strip()
    name = str(speaker.get("name") or "").strip()
    core, delivery = _delivery_phrase(
        speaker.get("voice"), speaker.get("emotion")
    )
    token = str(tokens.get(subject_name) or "")
    if token:
        # 多参模式：官方要求「被引用的主体发声时，视觉参考标签与说话人 ID 都要保留」。
        return token, delivery
    if subject_name:
        # 基础模式没有参考包就没有 <Subject N>：用主体名当身份短语。
        return subject_name, delivery
    if name:
        return f"The {name}", delivery
    if core:
        return core[:1].upper() + core[1:], ""
    return "An unidentified speaker", ""


def _timbre_voice_phrase(voice: Any, emotion: Any) -> str:
    """音色短语（**不带冠词**）：``calm clear youthful female voice``。

    官方 ref §7 的音色写法是 ``using the clear youthful voice timbre referenced
    from <Audio 1>`` —— 冠词由句式自带，所以这里不能带 ``a``。
    """

    noun = DIALOGUE_VOICE_PHRASES.get(str(voice or ""), "")
    adj = DIALOGUE_EMOTION_PHRASES.get(str(emotion or ""), "")
    return " ".join(part for part in (adj, noun) if part)


def _speech_sentence(
    *,
    identity: str,
    speaker_id: str,
    delivery: str,
    kind: str,
    language: str,
    text: str,
    timbre: str = "",
) -> str:
    """一句话的官方写法。

    * 对白 → ``… says: <d>[语言] 原文</d>``
    * 旁白 → ``… says in an off-screen voiceover: <d>…</d>`` ＋ 嘴唇保持闭合的说明
      （官方固定句式）
    * 歌词 → ``… sings: <d>…</d>``

    ``timbre`` 是音色来源那一路参考音频的 ``<Audio N>``。官方 ref §2.4／§4.2／§5.4
    要在 definitions、retention、正文三处同时出现它；definitions 与 retention 由参考包
    写（见 h3_reference_pack），这里负责正文这一处。
    """

    head = f"{identity} ({speaker_id})"
    if kind == "narration":
        return (
            f"{head} says in an off-screen voiceover: <d>[{language}] {text}</d> "
            "while all on-screen characters" + chr(39) + " lips remain completely closed."
        )
    if kind == "lyric":
        # 同一人后续再唱时，delivery 是 in the same voice / in the same … referenced
        # from <Audio N>：直接拼在 sings 前面会变成 “in the same voice sings”。
        # 歌词这里改成 “sings in the same voice”（语序正确，官方例句也是 sings 在前）。
        if delivery.startswith("in the same") or delivery.startswith("in the reference timbre"):
            return f"{head} sings {delivery}: <d>[{language}] {text}</d>"
        return f"{head} {delivery} sings: <d>[{language}] {text}</d>".replace("  ", " ")
    if timbre and not delivery:
        # 没有人工描述的音色时，用项目现有的简写（与 @人物 @参考声音N 快捷式一致）。
        return (
            f"{head} says in the reference timbre of {timbre}, "
            f"<d>[{language}] {text}</d>"
        )
    return f"{head} {delivery} says: <d>[{language}] {text}</d>".replace("  ", " ")


def _compile_speech_items(
    *,
    dialogue: Any = None,
    visible_text: Any = None,
    subject_token_by_name: Mapping[str, str] | None = None,
    speaker_ids: Any = None,
    duration_seconds: float = 0.0,
    segment_starts: Sequence[float] = (),
    alias_to_token: Mapping[str, str] | None = None,
    audio_retentions: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """把台词与画面可见文字编译成**按时间落段**的句子。

    官方口径：

* 台词写在 d 标签里（**只有**语言标签 + 用户原文），身份短语、ID、语气写在外面；
* 画面可见文字用英文双引号包住，原样保留、不翻译；
* 跨切镜的台词：两段连接点都用 scenetrans，并写明声音跨切镜延续；
* 被视频结尾截断：句末写 cutoff。

    返回 ``[{"start": 秒, "text": 句子}, …]``，交给 _apply_body_items 落段。
    """

    block = _coerce_json_value(dialogue, {})
    if not isinstance(block, Mapping):
        block = {}
    texts = _coerce_json_value(visible_text, [])
    if not isinstance(texts, (list, tuple)):
        texts = []
    tokens = dict(subject_token_by_name or {})
    # 别名表：台词块选的「音色来源」就是一路参考音频的别名 → <Audio N>。
    audio_tokens = dict(alias_to_token or {})
    # 全片编号表：说话人块里没带编号时，用身份键在这里查。
    registry = _coerce_json_value(speaker_ids, {})
    if not isinstance(registry, Mapping):
        registry = {}
    starts = [float(item) for item in segment_starts] or [0.0]
    default_language = str(block.get("language") or "Auto").strip() or "Auto"
    continuity = str(block.get("continuity") or "").strip()
    if not continuity:
        continuity = "continues seamlessly across the cut"

    speakers = block.get("speakers")
    events: list[dict[str, Any]] = []
    for order, speaker in enumerate(speakers if isinstance(speakers, (list, tuple)) else ()):
        if not isinstance(speaker, Mapping):
            continue
        speaker_id = str(speaker.get("speaker_id") or "").strip()
        if not speaker_id:
            # 没带编号就按身份键查全片编号表（工作台层已经算好）。
            key = speaker_identity_key(
                speaker.get("subject"), speaker.get("name")
            )
            speaker_id = str(registry.get(key) or "").strip()
        if not speaker_id:
            continue
        lines = speaker.get("lines")
        for line_order, line in enumerate(lines if isinstance(lines, (list, tuple)) else ()):
            if not isinstance(line, Mapping):
                continue
            raw = str(line.get("text") or "").strip()
            if not raw:
                continue
            try:
                start = float(line.get("start"))
            except (TypeError, ValueError):
                start = 0.0
            try:
                end = float(line.get("end"))
            except (TypeError, ValueError):
                end = start
            subject_token = str(
                tokens.get(str(speaker.get("subject") or "").strip()) or ""
            )
            events.append(
                {
                    "speaker": speaker,
                    "speaker_id": speaker_id,
                    "raw": raw,
                    "start": start,
                    "end": end,
                    "kind": str(line.get("kind") or "dialogue"),
                    # 内联块：占位符（就地替换用）、逐块语言与延续短语、音色来源。
                    "marker": str(line.get("marker") or ""),
                    "language": str(line.get("language") or ""),
                    "continuity": str(line.get("continuity") or ""),
                    "timbre_audio": str(line.get("timbre_audio") or ""),
                    "subject_token": subject_token,
                    "order": (order, line_order),
                }
            )

    items: list[dict[str, Any]] = []
    # 本次编译里已经说过话的说话人：官方只要求**首次**给足识别信息，
    # 后续出现可以简写成 "in the same voice"。
    seen_speakers: set[str] = set()
    groups: dict[tuple[int, float], list[dict[str, Any]]] = {}
    for event in events:
        # 分组键带占位符：内联块**各占一组** —— 同一时刻里的两个块不能挤成一句
        # （否则只有一个占位符被替换，另一个块的台词就丢了）。
        # 旧抽屉数据没有占位符，分组方式与以前完全一样。
        key = (
            _segment_index(event["start"], starts),
            round(event["start"], 3),
            str(event.get("marker") or ""),
        )
        groups.setdefault(key, []).append(event)

    for key in sorted(groups):
        group = groups[key]
        segment = key[0]
        distinct: list[str] = []
        for event in group:
            if event["speaker_id"] not in distinct:
                distinct.append(event["speaker_id"])
        parts: list[dict[str, Any]] = []
        for event in group:
            speaker = event["speaker"]
            identity, base_delivery = _speaker_identity(speaker, tokens)
            # 音色来源：官方 ref §2.4／§4.2／§5.4 —— 正文要点明「用这路参考音频的音色」。
            timbre = ""
            alias = str(event.get("timbre_audio") or "")
            if alias:
                token = str(audio_tokens.get(alias) or audio_tokens.get("@" + alias) or "")
                # E5：同一路音频不能既整轨复刻又当音色来源
                # （官方 §4.2：一个标签只能有一个保留标记）。
                # 整轨复刻优先 —— 那一路已经是成片音轨了，音色引用作废。
                if token.startswith("<Audio ") and str(
                    (audio_retentions or {}).get(token) or ""
                ) != "fully_copy":
                    timbre = token
            # 首次出现给足识别信息；本镜里已经说过话就简写成 "in the same voice"。
            repeat = event["speaker_id"] in seen_speakers or not bool(speaker.get("first", True))
            delivery = base_delivery
            voice_phrase = _timbre_voice_phrase(speaker.get("voice"), speaker.get("emotion"))
            if timbre:
                # 音色来源＝某路参考音频：官方 ref §7 的写法是
                # 「using the <声线> timbre referenced from <Audio N>」。
                # 没有人工声线时退回项目简写「in the reference timbre of <Audio N>」。
                if voice_phrase:
                    delivery = (
                        f"in the same {voice_phrase} referenced from {timbre}"
                        if repeat
                        else f"using the {voice_phrase} timbre referenced from {timbre}"
                    )
                else:
                    delivery = f"in the reference timbre of {timbre}"
            elif repeat:
                delivery = "in the same voice"
            seen_speakers.add(str(event["speaker_id"]))
            text = _dialogue_text(event["raw"])
            # 逐块语言优先（内联块自带）；没有就用镜头级默认，Auto 才去猜。
            language = str(event.get("language") or default_language) or default_language
            if language == "Auto":
                language = _detect_dialogue_language(text)
            parts.append(
                {
                    "identity": identity,
                    "delivery": delivery,
                    "speaker_id": event["speaker_id"],
                    "kind": event["kind"],
                    "language": language,
                    "text": text,
                    "start": event["start"],
                    "end": event["end"],
                    "marker": event.get("marker") or "",
                    "timbre": timbre,
                    "subject_token": event.get("subject_token") or "",
                    "continuity": event.get("continuity") or "",
                }
            )
        if len(distinct) > 1:
            # 同一时刻多人发声：官方用复合编号 (S1,S2)。
            identities = " and ".join(str(part["identity"]) for part in parts)
            ids = ",".join(distinct)
            language = str(parts[0]["language"])
            merged = " ".join(str(part["text"]) for part in parts)
            sentence = f"{identities} ({ids}) say together: <d>[{language}] {merged}</d>"
        else:
            part = parts[0]
            sentence = _speech_sentence(
                identity=str(part["identity"]),
                speaker_id=str(part["speaker_id"]),
                delivery=str(part["delivery"]),
                kind=str(part["kind"]),
                language=str(part["language"]),
                text=str(part["text"]),
                timbre=str(part.get("timbre") or ""),
            )
        # 跨切镜：起点段尾写 scenetrans，后续段首写 scenetrans + 延续短语。
        line_end = max(float(part["end"]) for part in parts)
        marked = bool(str(parts[0].get("marker") or ""))
        # 内联块的结束时刻按「不含端点」算：默认的行尾＝下一行的起点，
        # 那不算跨切镜（否则每句内联台词后面都会莫名多一句延续说明）。
        probe = line_end - 1e-6 if marked else line_end
        last_segment = _segment_index(probe, starts)
        cross_cut = last_segment > segment
        if cross_cut:
            sentence = f"{sentence} <scenetrans>"
        items.append(
            {
                "start": float(key[1]),
                "text": sentence,
                # 内联块：占位符 → 官方句**就地**替换（引导语留在原位）。
                "marker": str(parts[0].get("marker") or ""),
                "timbre_token": str(parts[0].get("timbre") or ""),
                "subject_token": str(parts[0].get("subject_token") or ""),
            }
        )
        if cross_cut:
            # 延续短语：内联块自带优先，没有就用镜头级默认。
            phrase = str(parts[0].get("continuity") or continuity) or continuity
            for follow in range(segment + 1, last_segment + 1):
                items.append(
                    {
                        "start": starts[follow],
                        "text": f"<scenetrans> The voice {phrase}.",
                    }
                )
        # 被本镜结尾截断：句末写 cutoff（官方 §5.4）。
        # 内联块按「真的越过片尾」算：默认时间＝整行，不算被截断。
        if float(duration_seconds) > 0:
            cutoff = (
                line_end > float(duration_seconds) + 1e-9
                if marked
                else line_end >= float(duration_seconds) - 1e-9
            )
            if cutoff:
                items[-1]["text"] = str(items[-1]["text"]) + " <cutoff>"

    for entry in texts:
        if not isinstance(entry, Mapping):
            continue
        raw = str(entry.get("text") or "").strip()
        if not raw:
            continue
        context = str(entry.get("context") or "").strip()
        try:
            start = float(entry.get("start"))
        except (TypeError, ValueError):
            start = 0.0
        sentence = f'{context} reading "{raw}"' if context else f'The visible text reads "{raw}"'
        # 内联块：画面文字块同样**就地**替换（引导语「信纸上写着：」留在原位）。
        items.append({"start": start, "text": sentence, "marker": str(entry.get("marker") or "")})

    items.sort(key=lambda item: float(item.get("start") or 0.0))
    return items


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
    global_prompt_text: str = "",
    dialogue: Any = None,
    visible_text: Any = None,
    speaker_ids: Any = None,
) -> ChinesePromptResult:
    """Build the documented three-field structure for T/I/FL/L2VA.

    Free mode is intentionally passed through unchanged for advanced users.
    """

    if mode not in BASE_MODES:
        raise ValueError(f"基础中文编排不支持：{mode}")
    duration = float(duration_seconds)
    if duration <= 0:
        raise ValueError("视频时长必须大于0秒")

    if input_mode == "自由提示词":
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
            global_text=global_prompt_text,
        )
        return ChinesePromptResult(body, mode, input_mode, "原样放行", 0)

    # 条目化：台词与画面可见文字要按时间落到对应段落，所以先拿条目再渲染。
    entries, shot_count, warnings = _build_shot_entries(
        input_mode=input_mode,
        duration_seconds=duration,
        simple_description=simple_description,
        shot_1=shot_1,
        shot_2_start=shot_2_start,
        shot_2=shot_2,
        shot_3_start=shot_3_start,
        shot_3=shot_3,
        shots=shots,
        global_text=global_prompt_text,
    )
    # 台词与画面可见文字：基础模式与多参模式共用这一层（官方 §5.4／§5.5）。
    # 基础模式没有参考包，就没有 <Subject N>：说话人身份用主体名（用户自己起的）。
    items = _compile_speech_items(
        dialogue=dialogue,
        visible_text=visible_text,
        subject_token_by_name={},
        speaker_ids=speaker_ids,
        duration_seconds=duration,
        segment_starts=[start for start, _ in entries],
    )
    body = _render_shot_entries(_apply_body_items(entries, items))
    body = _compile_narration_shortcuts(body)
    body = _append_constraints(body, constraints)
    # 留空＝这一段输出 N/A：界面两个文本框口径统一，用户不写就不写。
    # 官方原文是「只有用户明确要求全片完全静音时才写 N/A」；本项目改成
    # 「用户不写＝这一段不描述」——段不留空，也不替用户猜「这一镜要有环境声」。
    soundscape = _clean(overall_soundscape) or "N/A"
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
    audio_retentions = pack.get("audio_retentions") or {}
    video_roles = pack.get("video_roles") or {}
    tasks: list[str] = []

    def add(task: str) -> None:
        if task not in tasks:
            tasks.append(task)

    if str(mode) in {"I2VA", "FL2VA", "L2VA"}:
        add("keyframe completion")
    if str(mode) == "Ref2VA":
        add("reference generation")
    for token in audio_sources:
        # 只有**真的会被整轨复用**的那一路才算 audio reuse。
        # 判据是保留标记，不是素材来源：视频原声被降成 reference 时（选了别的路当音轨，
        # 或生成声音模式下）它并不进成片，写「audio reuse」就是撒谎（第 40 节原则）。
        # 生成声音模式下没有任何一路是 fully_copy（状态层已收敛成 reference），
        # 这里自然不会出现「audio reuse」。
        if audio_retentions.get(token) == "fully_copy":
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


def build_subject_declarations(
    subject_records: Sequence[Mapping[str, Any]],
) -> list[str]:
    """官方 §2.1 的主体定义句：每条有效主体一行。

    句式（官方原文示例）：
    ``<Subject 1> is the coffee-shop environment in <Picture 1>, featuring an
    exposed brick wall, …``
    """

    lines: list[str] = []
    for record in subject_records or ():
        try:
            index = int(record.get("index") or 0)
        except (TypeError, ValueError):
            index = 0
        if index <= 0:
            continue
        lines.append(
            subject_definition_sentence(
                index=index,
                category=record.get("category"),
                name=record.get("name"),
                description=record.get("description"),
                picture_tokens=list(record.get("picture_tokens") or []),
            )
        )
    return lines


def _subject_supplies_sentences(
    subject_records: Sequence[Mapping[str, Any]],
) -> list[str]:
    """summary 段里逐条说明「每个主体 supplies 什么」。"""

    lines: list[str] = []
    for record in subject_records or ():
        token = str(record.get("token") or "").strip()
        if not token:
            continue
        lines.append(
            f"{token} supplies {subject_role_phrase(record.get('category'))} for this shot."
        )
    return lines


def _subject_appearances(body: str, token: str) -> list[int]:
    """正文里这个主体出现在哪几个镜头（按 ``[Shot N]`` 段落切）。"""

    text = str(body or "")
    if not token or token not in text:
        return []
    parts = re.split(r"\[Shot\s+(\d+)\]", text)
    numbers: list[int] = []
    for offset in range(1, len(parts) - 1, 2):
        try:
            number = int(parts[offset])
        except (TypeError, ValueError):
            continue
        if token in parts[offset + 1] and number not in numbers:
            numbers.append(number)
    return numbers


def _subject_ordinal(
    token: str,
    subject_records: Sequence[Mapping[str, Any]],
) -> int:
    """主体在清单里的序号（1 起）——说话人编号的回退值。"""

    for record in subject_records or ():
        if str(record.get("token") or "") != token:
            continue
        try:
            return max(1, int(record.get("index") or 0))
        except (TypeError, ValueError):
            return 1
    return 1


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
    bound_pictures = pack.get("picture_subject") or {}
    for token, role in picture_roles.items():
        if token in bound_pictures:
            # 已绑给主体的图由主体定义句声明（官方 §2.2：不另起 <Picture N> 行）。
            continue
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
    # 复制一份：内联块的音色来源会把那一路的保留标记改成 reference，
    # 不能回头改到参考包本体上（同一个包会被别的镜复用）。
    audio_retentions = dict(pack.get("audio_retentions") or {})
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
        marker = str(audio_retentions.get(token) or "")
        # 被选为整轨复用的那一路（「使用原声」指定 / 视频原声）：说明句写「完整音轨」，
        # 不能还写「只借音色」——那与 retention_analysis 里的 fully_copy 自相矛盾。
        if marker == "fully_copy":
            sentences.append(f"{token} supplies the complete soundtrack, reused as is.")
        elif source == "video_soundtrack":
            sentences.append(
                f"{token} supplies the original soundtrack as a reference only."
                if marker == "reference"
                else f"{token} supplies the original soundtrack, reused as is."
            )
        elif role == ROLE_AMBIENT:
            sentences.append(f"{token} supplies ambience and texture only.")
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
    subjects: Any = None,
    global_prompt_text: str = "",
    dialogue: Any = None,
    visible_text: Any = None,
    speaker_ids: Any = None,
) -> ChinesePromptResult:
    """Build the six-section Chinese Ref2VA structure from connected assets."""

    if reference_pack.get("schema") != "h3sd-h3/full-reference-pack-v1.0":
        raise ValueError("请连接H3SD_H3全参考素材管理节点")
    duration = float(duration_seconds)
    # 主体表挂进参考包：编号、别名、保留标记一次算清，界面与内核共用同一份。
    pack = attach_subjects(reference_pack, _coerce_subjects(subjects))
    material_aliases: Mapping[str, str] = pack.get("alias_to_token", {})
    subject_aliases: Mapping[str, str] = pack.get("subject_alias_to_token", {})
    # 逐镜作用域：主体名与素材别名同一张表，主体优先。
    merged_aliases: dict[str, str] = {**material_aliases, **subject_aliases}
    # 全局作用域：只认素材别名——主体是逐镜编号的，全局段没有统一编号可指。
    global_compiled, global_aliases = _compile_global_prompt(
        global_prompt_text, material_aliases, subject_aliases
    )
    if input_mode == "自由提示词":
        entries: list[tuple[float, str]] | None = None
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
            global_text=global_compiled,
        )
        # 自由提示词整段透传：占位符（内联块）在这条路上不会被编译，
        # 私有区字符绝不能漏给模型 —— 直接抹掉。
        body = _strip_markers(body)
    else:
        # 条目化：台词与画面可见文字要按时间落到对应段落，所以先拿条目再渲染。
        entries, shot_count, warnings = _build_shot_entries(
            input_mode=input_mode,
            duration_seconds=duration,
            simple_description=simple_description,
            shot_1=shot_1,
            shot_2_start=shot_2_start,
            shot_2=shot_2,
            shot_3_start=shot_3_start,
            shot_3=shot_3,
            shots=shots,
            global_text=global_compiled,
        )
        body = _render_shot_entries(entries)
    alias_to_token = merged_aliases
    picture_roles: Mapping[str, str] = pack.get("picture_roles", {})
    picture_retentions: Mapping[str, str] = pack.get("picture_retentions", {})
    picture_retention_explicit = set(pack.get("picture_retention_explicit") or ())
    token_to_alias: Mapping[str, str] = pack.get("token_to_alias", {})
    video_roles: Mapping[str, str] = pack.get("video_roles", {})
    video_retentions: Mapping[str, str] = pack.get("video_retentions", {})
    audio_roles: Mapping[str, str] = pack.get("audio_roles", {})
    # 复制一份：内联块的音色来源会把那一路的保留标记改成 reference，
    # 不能回头改到参考包本体上（同一个包会被别的镜复用）。
    audio_retentions: Mapping[str, str] = dict(pack.get("audio_retentions") or {})
    audio_sources: Mapping[str, str] = pack.get("audio_sources", {})
    audio_bindings = dict(pack.get("audio_bindings", {}))

    definitions: list[str] = []
    retention: list[str] = []
    subject_records: list[Mapping[str, Any]] = list(pack.get("subjects") or [])
    # 主体 → <Subject N>：官方主体清单里的编号一次算清——定义句、保留句、
    # 摘要句、@ 解析与说话人共用这一份。
    picture_to_subject: dict[str, str] = dict(pack.get("picture_subject") or {})
    subject_index = len(subject_records)
    # 旧工作流没有主体清单：只有「出镜人物」才配一个 <Subject N>。
    for token, role in picture_roles.items():
        if role != ROLE_CHARACTER or token in picture_to_subject:
            continue
        subject_index += 1
        picture_to_subject[token] = f"<Subject {subject_index}>"

    # 主体名 ↔ <Subject N>：说话人写身份短语与跨镜编号都要用。
    subject_name_by_token = {
        str(record.get("token") or ""): str(record.get("name") or "")
        for record in subject_records
    }
    # 台词与画面可见文字：与基础模式共用同一层（官方 §5.4／§5.5）。
    items: list[dict[str, Any]] = []
    if entries is not None:
        items = _compile_speech_items(
            dialogue=dialogue,
            visible_text=visible_text,
            subject_token_by_name={
                name: token for token, name in subject_name_by_token.items() if name
            },
            speaker_ids=speaker_ids,
            duration_seconds=duration,
            segment_starts=[start for start, _ in entries],
            # 别名表：台词块选的「音色来源」要变成正文里的 <Audio N>。
            alias_to_token=alias_to_token,
            # 保留标记：整轨复刻的那一路不能同时当音色来源（E5 互斥）。
            audio_retentions=audio_retentions,
        )
        if items:
            entries = _apply_body_items(entries, items)
            body = _render_shot_entries(entries)

    narration_body = _compile_narration_shortcuts(body)
    dialogue_body, director_audio_bindings, speaker_by_subject, dialogue_aliases = (
        _compile_ref_dialogue_shortcuts(
            narration_body,
            alias_to_token=alias_to_token,
            subject_alias_to_token=subject_aliases,
            picture_to_subject=picture_to_subject,
            subject_name_by_token=subject_name_by_token,
            speaker_ids=speaker_ids,
        )
    )
    # 内联块的音色来源：<Audio N> → <Subject N>。官方 §2.4 的 definitions 句
    # （「<Audio 1> is the voice-timbre reference for <Subject 3> (S1)」）靠它。
    for item in items:
        timbre_token = str(item.get("timbre_token") or "")
        subject_token = str(item.get("subject_token") or "")
        if not (timbre_token and subject_token):
            continue
        director_audio_bindings[timbre_token] = subject_token
        # 音色来源的保留标记固定 reference（官方 §4.2：只借音色，不复制录音）。
        audio_retentions[timbre_token] = "reference"
    # A relationship authored next to the actual line is more precise than a
    # legacy upload-card binding, so it wins without mutating the source pack.
    audio_bindings.update(director_audio_bindings)
    compiled_body, remaining_aliases = _compile_mentions(dialogue_body, merged_aliases)
    used_aliases = tuple(
        dict.fromkeys((*global_aliases, *dialogue_aliases, *remaining_aliases))
    )
    if input_mode == "自由提示词":
        return ChinesePromptResult(
            compiled_body,
            "Ref2VA",
            input_mode,
            "原样放行",
            0,
            used_aliases=used_aliases,
        )

    # 官方六段里的主体定义：全部英文，逐条说清每个主体是什么、干什么用。
    definitions.extend(build_subject_declarations(subject_records))
    definitions.extend(build_usage_declarations(pack, picture_to_subject))
    for token, role in video_roles.items():
        name = _preferred_alias(token, token_to_alias, role)
        definitions.append(f"{token} is the {name}, referenced for {role}.")
    for token, role in audio_roles.items():
        # 被选为整轨复用的那一路（「使用原声」指定 / 视频原声）：定义句要写「参考音轨」，
        # 不能还写「只借音色」——那与 retention_analysis 里的 fully_copy 自相矛盾。
        marker = str(audio_retentions.get(token) or "")
        if marker == "fully_copy":
            name = _preferred_alias(token, token_to_alias, role)
            definitions.append(
                f"{token} is the {name}, reused as the final audio track of this shot."
            )
            continue
        if str(audio_sources.get(token) or "") == "video_soundtrack" and marker == "reference":
            # 视频原声被降级：本镜的最终音轨取了别的路，它只作氛围/画面参考。
            definitions.append(
                f"{token} is the original soundtrack of the reference video, "
                "referenced for atmosphere only."
            )
            continue
        if role == ROLE_AMBIENT:
            # 背景声已经由 ``build_usage_declarations`` 写过了。
            continue
        name = _preferred_alias(token, token_to_alias, role)
        bound_picture = _clean(audio_bindings.get(token, ""))
        if bound_picture.startswith("<Subject "):
            # 内联块的音色绑定：绑的就是主体编号，不必再从图片编号推。
            bound_subject = bound_picture
        else:
            bound_subject = picture_to_subject.get(bound_picture, "")
        if bound_subject:
            speaker_index = speaker_by_subject.get(bound_subject)
            if speaker_index is None:
                # Backward compatibility for an older workflow that stored the
                # relationship on the upload card but did not author a line.
                speaker_index = _subject_ordinal(bound_subject, subject_records)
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
    bound_pictures = pack.get("picture_subject") or {}
    for record in subject_records:
        token = str(record.get("token") or "").strip()
        if not token:
            continue
        marker = str(record.get("retention") or "partially_preserved")
        # 说明句必须跟着标记走：用户在「视觉保留」里改了档位，解释不能还写着旧档
        # （提示词不许撒谎）。
        detail = VISUAL_RETENTION_DETAILS.get(
            marker, str(record.get("retention_detail") or "")
        )
        numbers = _subject_appearances(compiled_body, token)
        shown = _shot_appearances(numbers) if numbers else appearances
        retention.append(f"{token} (appears in {shown}): {marker} - {detail}.")
    for token, role in picture_roles.items():
        explicit = token in picture_retention_explicit
        if not role and not explicit:
            # 没有标注用途、用户也没选档位：不产生定义句，也不产生保留句。
            # （用户选过档位 → 要写保留行：官方 §6.5 的例句里 <Picture N> 就有保留行。）
            continue
        if token in bound_pictures:
            # 已绑给主体的图由主体保留句覆盖（官方 §2.2）。
            continue
        marker, detail = picture_retention_for(role)
        stored = str(picture_retentions.get(token) or "")
        if stored in VISUAL_RETENTION_MARKERS and stored != marker:
            marker = stored
        detail = VISUAL_RETENTION_DETAILS.get(marker, detail)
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
        # 同音频侧：标记改了，说明句要跟着走。
        detail = VISUAL_RETENTION_DETAILS.get(marker, detail)
        retention.append(f"{token}: {marker} - {detail}.")
    for token, role in audio_roles.items():
        source = str(audio_sources.get(token) or "standalone")
        marker, detail = audio_retention_for(role, source)
        stored = str(audio_retentions.get(token) or "")
        if stored in AUDIO_RETENTION_MARKERS and stored != marker:
            # 用户在「参考声音」里改过保留标记：说明句要跟着标记走，不能还写着旧档的解释。
            marker = stored
            detail = AUDIO_RETENTION_DETAILS.get(marker, detail)
        retention.append(f"{token}: {marker} - {detail}.")

    goal = _clean(compiled_body)
    compiled_body = _append_constraints(compiled_body, constraints)
    # 留空＝这一段输出 N/A：界面两个文本框口径统一，用户不写就不写。
    # 官方原文是「只有用户明确要求全片完全静音时才写 N/A」；本项目改成
    # 「用户不写＝这一段不描述」——段不留空，也不替用户猜「这一镜要有环境声」。
    soundscape = _clean(overall_soundscape) or "N/A"
    music = _clean(non_diegetic_music) or "N/A"

    # summary：任务类型前缀（官方枚举）+ 逐条 supplies 说明 + 时长与成片目标句。
    # 这一段完全由内核生成，因此是英文；用户自己写的画面内容留在
    # detailed_description 里，不混进结构段。
    task_types = build_task_type_prefix("Ref2VA", None, reference_pack)
    supplies = _subject_supplies_sentences(subject_records)
    supplies.extend(_supplies_sentences(pack))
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


def _coerce_subjects(value: Any) -> list[Mapping[str, Any]]:
    """主体清单：接受 JSON 字符串（节点输入）或已经解析好的列表。"""

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            return []
        value = parsed
    if isinstance(value, Mapping):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, Mapping)]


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
    subjects: Any = None,
    global_prompt_text: str = "",
    dialogue: Any = None,
    visible_text: Any = None,
    speaker_ids: Any = None,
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
    camera_text, camera_warnings = _camera_control_text(
        shot_size, camera_movement, camera_speed, motion_strength
    )
    # 运镜焦点：官方无此参数，按自由文本原样写进正文（@ 别名照常编译）。
    focus_text = _clean(camera_focus)
    director_notes: list[str] = []
    if camera_text:
        director_notes.append(camera_text)
    if focus_text:
        director_notes.append(focus_text)
    if mode == "Ref2VA" and str(n_grid) not in ("", "不使用N宫格"):
        director_notes.append(
            f"N-grid reference: interpret the storyboard as {n_grid} read in the order "
            f"{grid_order}; the final video must keep no grid border, collage or split screen."
        )
    if director_notes:
        control_text = "\n".join(director_notes)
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

    # 台词与画面可见文字：基础模式与多参模式共用这一层（官方 §5.4／§5.5）。
    kwargs["dialogue"] = dialogue
    kwargs["visible_text"] = visible_text
    kwargs["speaker_ids"] = speaker_ids
    if mode == "Ref2VA":
        if reference_pack is None:
            raise ValueError("Ref2VA需要连接H3SD全参考素材包")
        kwargs["subjects"] = subjects
        kwargs["global_prompt_text"] = global_prompt_text
        result = build_ref_chinese_prompt(reference_pack=reference_pack, **kwargs)
    else:
        kwargs["global_prompt_text"] = global_prompt_text
        result = build_base_chinese_prompt(mode=mode, **kwargs)
    # 官方要求六段正文全英文：有中文就提醒，但不阻断生成。
    warnings = list(result.warnings)
    warnings.extend(camera_warnings)
    warnings.extend(check_body_language(result.prompt, mode))
    warnings.extend(_sound_length_warnings(overall_soundscape, non_diegetic_music))
    return ChinesePromptResult(
        prompt=result.prompt,
        mode=result.mode,
        input_mode=result.input_mode,
        structure=result.structure,
        shot_count=result.shot_count,
        used_aliases=result.used_aliases,
        warnings=warnings,
    )
