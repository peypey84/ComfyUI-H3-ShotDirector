"""导演包技能文件与 AI 操作手册必须写清对口型的 <Audio 1> 提示词参数。"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".minimax" / "skills" / "h3sd-director-pack"
DOCS = ROOT / "custom_nodes" / "h3_shot_director" / "docs"


def test_skill_files_cover_lipsync_audio_tag():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    content = (SKILL / "references" / "content-rules.md").read_text(encoding="utf-8")
    constraints = (SKILL / "references" / "constraints.md").read_text(encoding="utf-8")
    manual = (DOCS / "导演包制作_AI执行清单.md").read_text(encoding="utf-8")

    for text in (skill, content, constraints, manual):
        assert "<Audio 1>" in text
        assert "对口型" in text
        assert "lipsync" in text
    # 三个前提条件与 @别名 → <Audio 1> 的编译口径要写全。
    for text in (skill, content, constraints, manual):
        assert "Ref2VA" in text
        assert "高级多参续镜" in text
        assert "@参考声音1" in text
    assert "2–15 秒" in content


def test_ai_manual_lives_in_docs():
    assert (DOCS / "导演包制作_AI执行清单.md").is_file()
    assert (DOCS / "导演包制作规范_完整版.md").is_file()
