"""素材的项目归属：素材库严格只显示**当前项目文件夹**里的素材。

这一轮钉住五件事：

1. 项目素材目录名的清洗规则只有一份（Python 的 project_material_folder，
   前端有一份镜像 projectMaterialFolderOf，两边必须逐字一致 ——
   漂移的后果是「上传落在 A 目录、界面按 B 目录过滤」，素材会凭空消失）；
2. 归属判定是**严格**的：只认当前项目文件夹里的那些。别的项目目录里的、
   专属目录根下的旧素材、输入目录根下的文件，都不是本项目的素材；
3. 界面各处都用这一份：左栏素材列表、@ 候选、素材库列表与计数、别名解析；
4. 素材库面板里有「刷新」：重新扫描项目文件夹，把手动加进去的文件补进素材库；
5. 成片库索引重建是成片库面板的事，不放在素材库里。
"""

from __future__ import annotations

from pathlib import Path

from h3_shot_director import control_desk_materials as materials

WEB_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director" / "web"


def _read(name: str) -> str:
    path = WEB_DIR / name
    if not path.is_file():
        raise AssertionError("前端文件不存在：%s" % name)
    return path.read_text(encoding="utf-8")


def test_project_folder_uses_one_cleaning_rule():
    """目录名规则：非法字符换下划线、空白压成下划线、去掉首尾的 . 与空格与下划线。"""

    assert materials.project_material_folder("我的项目") == "我的项目"
    assert materials.project_material_folder("实机验收 镜导台") == "实机验收_镜导台"
    assert materials.project_material_folder("a/b") == "a_b"
    assert materials.project_material_folder("a:b*c?d") == "a_b_c_d"
    assert materials.project_material_folder("  项目  ") == "项目"
    assert materials.project_material_folder(".项目.") == "项目"
    assert materials.project_material_folder("") == ""
    # 子目录与目录名是同一套规则（前端按这一层目录名判归属）。
    assert materials.project_subdir("我的项目") == "H3ShotDirector/我的项目"
    assert materials.project_subdir("") == "H3ShotDirector"


def test_material_owner_folder():
    """素材路径属于哪个项目目录（专属目录根下的旧素材没有归属）。"""

    assert materials.material_project_folder("H3ShotDirector/甲/图.png") == "甲"
    assert materials.material_project_folder("H3ShotDirector/甲/子目录/图.png") == "甲"
    assert materials.material_project_folder("H3ShotDirector/图.png") == ""
    assert materials.material_project_folder("图.png") == ""
    assert materials.material_project_folder("别的目录/图.png") == ""


def test_membership_is_strict():
    """只认当前项目文件夹里的：别的项目、根下的旧素材、输入目录根下的，都不算。"""

    assert materials.material_belongs_to_project("H3ShotDirector/甲/图.png", "甲") is True
    assert materials.material_belongs_to_project("H3ShotDirector/甲/子目录/图.png", "甲") is True
    assert materials.material_belongs_to_project("H3ShotDirector/乙/图.png", "甲") is False
    # 严格口径：专属目录根下的旧素材、输入目录根下的文件，都不是本项目的。
    assert materials.material_belongs_to_project("H3ShotDirector/图.png", "甲") is False
    assert materials.material_belongs_to_project("图.png", "甲") is False
    # 项目还没起名字：素材目录就是专属目录的根，根下的文件算，别人的子目录不算。
    assert materials.material_belongs_to_project("H3ShotDirector/图.png", "") is True
    assert materials.material_belongs_to_project("H3ShotDirector/乙/图.png", "") is False
    assert materials.material_belongs_to_project("图.png", "") is False


def test_scope_pool_to_project_keeps_only_this_project():
    pool = [
        {"kind": "image", "filename": "H3ShotDirector/甲/a.png", "alias": "a"},
        {"kind": "image", "filename": "H3ShotDirector/乙/b.png", "alias": "b"},
        {"kind": "video", "filename": "H3ShotDirector/甲/c.mp4", "alias": "c"},
        {"kind": "image", "filename": "H3ShotDirector/d.png", "alias": "d"},
        {"kind": "image", "filename": "e.png", "alias": "e"},
    ]
    kept = [item["filename"] for item in materials.scope_pool_to_project(pool, "甲")]
    assert kept == [
        "H3ShotDirector/甲/a.png",
        "H3ShotDirector/甲/c.mp4",
    ]


def test_frontend_scopes_the_pool_in_every_place():
    """左栏、@ 候选、素材库列表与计数、别名解析：全都只认当前项目。"""

    main = _read("h3_shot_director.js")
    common = _read("h3sd_common.js")
    pool = _read("h3sd_pool.js")

    # 规则在公共模块里，前端与后端同一套。
    assert "export function projectScopedPool" in common
    assert "export function isMaterialOfProject" in common
    assert "export function materialProjectFolder" in common
    assert "export function projectMaterialFolderOf" in common

    # @ 候选只给当前项目的素材（全局提示词与逐镜提示词各一处）。
    assert "const globalMentions = () => projectScopedPool(state).map" in main
    assert "...projectScopedPool(state)," in main
    # 全局提示词里的 @素材 只对当前项目的素材生效。
    assert "for (const entry of projectScopedPool(state)) {" in main
    # 左栏素材列表同样只列当前项目的。
    assert "const rest = projectScopedPool(state).filter(" in main
    # 素材库面板：列表与页签计数都按当前项目算。
    assert "const pool = projectScopedPool(state);" in pool
    # 别名解析限定当前项目：手动 @ 别的项目的素材不生效。
    assert "const pool = projectScopedPool(state);" in common


def test_pool_panel_has_a_refresh_button():
    """素材库面板里能刷新项目文件夹：手动加进去的素材补进素材库。"""

    pool = _read("h3sd_pool.js")
    assert 'button("h3sd-btn", "刷新"' in pool
    assert "/h3sd/materials/files" in pool
    assert "/h3sd/materials/import" in pool
    assert "刷新完成" in pool
    # 刷新只认本项目文件夹里的文件。
    assert "isMaterialOfProject(" in pool
    # 成片库索引重建是成片库面板的事，不放在素材库里。
    assert "重建成片库索引" not in pool
    assert "/h3sd/library/rebuild" not in pool
