"""Shared, boundary-safe parser for connected ``@`` material references."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from typing import Mapping, Pattern


_MENTION_CHARACTER = re.compile(r"[\w\u3400-\u9fff.\-]", re.UNICODE)


@dataclass(frozen=True)
class MentionIssue:
    raw: str
    start: int
    end: int
    suggestion: str = ""

    def render(self) -> str:
        location = f"字符{self.start + 1}-{max(self.start + 1, self.end)}"
        if self.suggestion:
            return f"{self.raw}（{location}，可能已改名为{self.suggestion}）"
        return f"{self.raw}（{location}）"


class MentionResolutionError(ValueError):
    """An unresolved mention plus machine-readable source locations."""

    def __init__(self, message: str, issues: tuple[MentionIssue, ...]):
        super().__init__(message)
        self.issues = issues


def _normalise_aliases(
    alias_to_token: Mapping[str, str],
    token_pattern: Pattern[str],
    noun: str,
) -> dict[str, str]:
    normalised: dict[str, str] = {}
    for raw_alias, raw_token in alias_to_token.items():
        alias = str(raw_alias or "").strip()
        token = str(raw_token or "").strip()
        if not alias.startswith("@") or len(alias) < 2:
            raise ValueError(f"{noun}别名必须以@开头：{alias}")
        if not token_pattern.fullmatch(token):
            raise ValueError(f"{noun}别名目标不是有效H3标签：{token}")
        normalised[alias] = token
    return normalised


def _raw_unknown_mention(text: str, start: int) -> tuple[str, int]:
    end = start + 1
    while end < len(text) and _MENTION_CHARACTER.fullmatch(text[end]):
        end += 1
    return text[start:end], end


def scan_raw_mentions(text: str) -> tuple[tuple[int, int, str], ...]:
    """扫描出文本里所有 ``@`` 片段（能不能解析成别名都不管）。

    切词规则与 :func:`compile_connected_mentions` **完全一致**：
    ``@`` 后面连续的「词字符 / 中文 / 点 / 短横」算一个引用片段。
    前端的 @ 块高亮与整块删除用同一套规则（前端 JS 里有一份等价实现，
    测试用同一批样例断言两边边界一致）。
    """

    source = str(text or "")
    blocks: list[tuple[int, int, str]] = []
    cursor = 0
    while cursor < len(source):
        if source[cursor] != "@":
            cursor += 1
            continue
        raw, end = _raw_unknown_mention(source, cursor)
        blocks.append((cursor, end, raw))
        cursor = end
    return tuple(blocks)


def scan_mention_blocks(
    text: str,
    alias_to_token: Mapping[str, str],
) -> tuple[tuple[int, int, str], ...]:
    """扫描出**能解析成已知别名**的 ``@`` 引用块区间 ``[start, end)``。

    匹配规则与编译时一致：每个 ``@`` 处取**最长**匹配的那个别名；
    匹配不上就整段跳过（它会在编译时报错，不算一个块）。
    """

    source = str(text or "")
    aliases = tuple(
        sorted(
            (
                alias
                for alias in alias_to_token
                if str(alias).startswith("@") and len(str(alias)) >= 2
            ),
            key=len,
            reverse=True,
        )
    )
    blocks: list[tuple[int, int, str]] = []
    cursor = 0
    while cursor < len(source):
        if source[cursor] != "@":
            cursor += 1
            continue
        matched = next((alias for alias in aliases if source.startswith(alias, cursor)), "")
        if matched:
            blocks.append((cursor, cursor + len(matched), matched))
            cursor += len(matched)
            continue
        cursor = _raw_unknown_mention(source, cursor)[1]
    return tuple(blocks)


def _best_suggestion(raw: str, aliases: tuple[str, ...]) -> tuple[str, float]:
    best_alias = ""
    best_score = 0.0
    for alias in aliases:
        candidate = raw[: len(alias)]
        score = SequenceMatcher(None, candidate.casefold(), alias.casefold()).ratio()
        if score > best_score:
            best_alias = alias
            best_score = score
    return best_alias, best_score


def compile_connected_mentions(
    text: str,
    alias_to_token: Mapping[str, str],
    *,
    token_pattern: Pattern[str],
    noun: str,
    unavailable_message: str,
) -> tuple[str, tuple[str, ...]]:
    """Compile aliases by scanning each ``@`` and consuming a known alias only."""

    source = str(text or "")
    aliases = _normalise_aliases(alias_to_token, token_pattern, noun)
    ordered = tuple(sorted(aliases, key=len, reverse=True))
    used: list[str] = []
    issues: list[MentionIssue] = []
    output: list[str] = []
    cursor = 0

    while cursor < len(source):
        if source[cursor] != "@":
            output.append(source[cursor])
            cursor += 1
            continue

        matched = next((alias for alias in ordered if source.startswith(alias, cursor)), "")
        if matched:
            output.append(aliases[matched])
            if matched not in used:
                used.append(matched)
            cursor += len(matched)
            continue

        raw, end = _raw_unknown_mention(source, cursor)
        nearest_alias, similarity = _best_suggestion(raw, ordered)
        suggestion = nearest_alias if similarity >= 0.58 else ""
        # Chinese prose has no reliable token boundary.  When aliases exist,
        # underline only the most plausible alias-length prefix instead of
        # incorrectly swallowing the entire following sentence.
        issue_end = min(end, cursor + len(nearest_alias)) if nearest_alias else end
        issue_raw = source[cursor:issue_end]
        issues.append(MentionIssue(issue_raw, cursor, issue_end, suggestion))
        output.append(source[cursor:end])
        cursor = end

    if issues:
        available = "、".join(ordered) or "无"
        details = "、".join(issue.render() for issue in issues)
        raise MentionResolutionError(
            f"{unavailable_message}：{details}。当前可用：{available}",
            tuple(issues),
        )

    return "".join(output), tuple(used)
