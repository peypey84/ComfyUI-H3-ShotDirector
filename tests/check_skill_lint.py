#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SKILL.md 校验器（lint-skill.js 的 Python 等价实现）。

本机没有 node，跑不了官方 `node scripts/lint-skill.js`，
所以这里逐条复刻同一套规则：

    用法: python tests/check_skill_lint.py <skill 目录>
    退出码: 0 = 通过，1 = 有错误

规则与 `skill-creator/scripts/lint-skill.js` 一一对应：
frontmatter 解析、name kebab-case 且与目录同名、description 触发短语、
禁用 frontmatter 字段、正文 ≤500 行、README 式反模式、禁用文件、
references/*.md 链接可解析。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN_FILES = ("README.md", "CHANGELOG.md", "INSTALLATION.md", "INSTALLATION_GUIDE.md", "QUICK_REFERENCE.md")
FORBIDDEN_FRONTMATTER_KEYS = ("allowed-tools", "license", "model")
MAX_BODY_LINES = 500
REDUNDANT_WHEN_TO_USE_HEADINGS = (
    "## When to use",
    "## When to use this skill",
    "## When this skill should be used",
)
README_SMELLS = (
    "## How it works",
    "## Usage",
    "### Command line",
    "### As a Python module",
    "### As a Node module",
    "## API",
)
SHELL_INDICATORS = (
    re.compile(r"python3\b"),
    re.compile(r"bash\s+scripts/"),
    re.compile(r"brew\s+install"),
    re.compile(r"/tmp/"),
    re.compile(r"```(?:bash|sh)\b"),
)
TRIGGER_HINT = re.compile(r"\b(when|trigger|use this|load this)\b", re.IGNORECASE)
QUOTE_CHARS = ('"', "'", "\u2018", "\u2019", "\u201c", "\u201d")
KEY_LINE = re.compile(r"^([a-zA-Z_-]+)\s*:\s*(.*)$")


def parse_frontmatter(content: str) -> tuple[dict[str, str], int]:
    """极简 frontmatter 解析：只处理 --- 围起来的顶层 key: value。"""

    lines = content.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, 0
    end = -1
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end == -1:
        return {}, 0

    front: dict[str, str] = {}
    current_key = ""
    current_value: list[str] = []
    in_block = False

    for line in lines[1:end]:
        if in_block:
            if KEY_LINE.match(line):
                front[current_key] = "\n".join(current_value).strip()
                in_block = False
                current_key = ""
                current_value = []
            else:
                current_value.append(re.sub(r"^\s{0,4}", "", line))
                continue
        match = KEY_LINE.match(line)
        if match:
            key = match.group(1)
            value = match.group(2)
            if value in ("|", ">", "|-", ">-"):
                current_key = key
                current_value = []
                in_block = True
            else:
                front[key] = value.strip()
    if in_block and current_key:
        front[current_key] = "\n".join(current_value).strip()
    return front, end + 1


def lint(skill_dir: Path):
    lines_out: list[str] = []
    state = {"errors": 0, "warnings": 0}

    def fail(message: str) -> None:
        state["errors"] += 1
        lines_out.append(f"[FAIL] {message}")

    def warn(message: str) -> None:
        state["warnings"] += 1
        lines_out.append(f"[WARN] {message}")

    def ok(message: str) -> None:
        lines_out.append(f"[OK]   {message}")

    skill_md = skill_dir / "SKILL.md"
    lines_out.append(f"Linting skill at: {skill_dir}")
    lines_out.append("")
    if not skill_md.is_file():
        fail(f"SKILL.md not found at {skill_md}")
        return False, lines_out
    ok("SKILL.md exists")

    content = skill_md.read_text(encoding="utf-8")
    front, body_start = parse_frontmatter(content)
    if not front:
        fail("frontmatter (--- ... ---) missing or unclosed")
        return False, lines_out
    ok("frontmatter parsed")

    name = front.get("name", "")
    if not name:
        fail("frontmatter.name is missing")
    elif not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        fail(
            f'frontmatter.name "{name}" is not kebab-case '
            "(lowercase letters/digits/hyphens, start with letter)"
        )
    elif name != skill_dir.name:
        fail(f'frontmatter.name "{name}" does not match directory name "{skill_dir.name}"')
    else:
        ok(f'name "{name}" is valid kebab-case and matches directory')

    desc = front.get("description", "")
    if not desc:
        fail("frontmatter.description is missing")
    else:
        has_hint = bool(TRIGGER_HINT.search(desc)) or any(char in desc for char in QUOTE_CHARS)
        if not has_hint:
            fail(
                "frontmatter.description must contain at least one trigger phrase: "
                'a quoted phrase, "when", "trigger", "use this", or "load this"'
            )
        else:
            ok("description contains trigger hint")
        if len(desc) < 30:
            warn(f"description is very short ({len(desc)} chars); make sure it covers what + when + near misses")

    for key in FORBIDDEN_FRONTMATTER_KEYS:
        if key in front:
            fail(f'frontmatter contains forbidden key "{key}" (Mavis does not recognize this; remove it)')
    if all(key not in front for key in FORBIDDEN_FRONTMATTER_KEYS):
        ok("no forbidden frontmatter keys")

    total_lines = len(content.split("\n"))
    body_lines = total_lines - body_start
    if body_lines > MAX_BODY_LINES:
        fail(f"SKILL.md body is {body_lines} lines (> {MAX_BODY_LINES}); split into references/<topic>.md")
    else:
        ok(f"body is {body_lines} lines (limit {MAX_BODY_LINES})")

    body = "\n".join(content.split("\n")[body_start:])
    if any(heading in body for heading in REDUNDANT_WHEN_TO_USE_HEADINGS):
        warn(
            'body contains a "When to use" heading; prefer putting trigger/boundary rules '
            "in frontmatter.description to avoid duplication"
        )
    smells = [heading for heading in README_SMELLS if heading in body]
    if smells:
        warn(
            f"body contains README-style section(s): {', '.join(smells)}; "
            "keep SKILL.md focused on execution rules unless these sections are truly necessary"
        )

    has_shell = any(pattern.search(body) for pattern in SHELL_INDICATORS)
    mentions_windows = bool(re.search(r"windows|win32", content, re.IGNORECASE))
    if has_shell and not mentions_windows:
        warn(
            "body contains shell/bash commands but does not mention Windows/win32; "
            'consider adding a "## Windows (win32) platform notes" section for cross-platform support'
        )

    entries = set(item.name for item in skill_dir.iterdir())
    for entry in sorted(entries):
        if entry in FORBIDDEN_FILES:
            fail(f'forbidden file "{entry}" in skill directory (skill is for LLM, not human docs); remove it')
    if all(item not in entries for item in FORBIDDEN_FILES):
        ok("no forbidden files in skill directory")

    refs = sorted(set(re.findall(r"references/([a-zA-Z0-9_-]+\.md)", content)))
    for ref in refs:
        if not (skill_dir / "references" / ref).is_file():
            fail(f'SKILL.md references "references/{ref}" but file does not exist')
    if refs and all((skill_dir / "references" / ref).is_file() for ref in refs):
        ok(f"all {len(refs)} references/*.md links resolve")

    lines_out.append("")
    lines_out.append(f"warnings: {state['warnings']}")
    if state["errors"]:
        lines_out.append("✗ Lint failed")
        return False, lines_out
    lines_out.append("✓ All checks passed")
    return True, lines_out


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python tests/check_skill_lint.py <skill-directory>", file=sys.stderr)
        return 2
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    passed, lines = lint(Path(argv[1]).resolve())
    for line in lines:
        print(line)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
