"""项目层：新建项目实时建目录、删除项目的清单与执行。

删除项目是不可逆动作，所以「删什么」必须先算清楚给用户看，
「怎么删」要覆盖到位：快照、成片目录、素材目录、成片库索引、成片账本，
以及**其它项目快照里指向本项目素材的引用**。
"""

from __future__ import annotations

import json
import os

from h3_shot_director import control_desk_library as library
from h3_shot_director import control_desk_projects as projects


def _reset() -> None:
    import shutil

    for path in (projects.project_output_dir("短片"), projects.project_input_dir("短片")):
        if os.path.isdir(path):
            shutil.rmtree(path)
    index = projects.projects_index_path()
    if os.path.isfile(index):
        os.remove(index)


def test_ensure_project_dirs_creates_output_and_input():
    _reset()
    created = projects.ensure_project_dirs("短片")
    assert os.path.isdir(created["output_dir"])
    assert os.path.isdir(created["input_dir"])
    assert created["output_dir"].endswith(os.path.join("H3ShotDirector", "短片"))
    assert created["input_dir"].endswith(os.path.join("H3ShotDirector", "短片"))


def test_project_dir_name_collapses_whitespace():
    """目录名规则与真正建目录的那份一致，否则「删项目」会找不到目录。"""

    created = projects.ensure_project_dirs("我的 短片")
    assert os.path.basename(created["output_dir"]) == "我的_短片"


def test_delete_preview_lists_what_will_be_removed():
    _reset()
    projects.ensure_project_dirs("短片")
    with open(os.path.join(projects.project_output_dir("短片"), "SH0001_Take1_5s_12step.mp4"), "wb") as handle:
        handle.write(b"x")
    projects.save_project("短片", {"shots": []})
    preview = projects.delete_project_preview("短片")
    labels = [item["label"] for item in preview["items"]]
    assert "成片目录" in labels
    assert "素材目录" in labels
    assert "项目快照" in labels
    assert preview["irreversible"] is True


def test_delete_preview_rejects_empty_name():
    try:
        projects.delete_project_preview("  ")
    except ValueError:
        return
    raise AssertionError("空项目名必须报错")


def test_delete_project_removes_dirs_and_snapshot():
    _reset()
    projects.ensure_project_dirs("短片")
    with open(os.path.join(projects.project_output_dir("短片"), "SH0001_Take1_5s_12step.mp4"), "wb") as handle:
        handle.write(b"x")
    projects.save_project("短片", {"shots": []})
    result = projects.delete_project("短片")
    assert result["ok"] is True
    assert result["removed"]["snapshot"] is True
    assert result["removed"]["output_dir"] is True
    assert result["removed"]["input_dir"] is True
    assert not os.path.isdir(projects.project_output_dir("短片"))
    assert not os.path.isdir(projects.project_input_dir("短片"))
    assert "短片" not in projects.load_projects()


def test_delete_project_clears_other_projects_references():
    """别的项目引用了本项目的素材：引用要清掉，别的项目的文件不动。"""

    _reset()
    projects.ensure_project_dirs("短片")
    projects.ensure_project_dirs("长片")
    projects.save_project(
        "长片",
        {
            "shots": [],
            "materials": {
                "pool": [
                    {"id": "m1", "filename": "H3ShotDirector/短片/主角.png"},
                    {"id": "m2", "filename": "H3ShotDirector/长片/配角.png"},
                ]
            },
        },
    )
    projects.delete_project("短片")
    pool = projects.load_projects()["长片"]["state"]["materials"]["pool"]
    filenames = [entry["filename"] for entry in pool]
    assert "H3ShotDirector/短片/主角.png" not in filenames
    assert "H3ShotDirector/长片/配角.png" in filenames


def test_delete_project_drops_library_entries_of_that_project():
    _reset()
    projects.ensure_project_dirs("短片")
    target = os.path.join(
        library.output_root(), "H3ShotDirector", "短片", "SH0001_Take1_5s_12step.mp4"
    )
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(b"x")
    library.rebuild_index()
    assert any(entry["project"] == "短片" for entry in library.list_entries())
    projects.delete_project("短片")
    assert not any(entry["project"] == "短片" for entry in library.list_entries())


def test_delete_project_leaves_other_projects_openable():
    """删掉的项目被别的项目引用时，别的项目**仍然要打得开**。

    素材条目被删了，镜头里的素材位还指着它的话，解析直接报
    「引用了不存在的素材」——等于删一个项目毁掉另一个项目。
    """

    from h3_shot_director import control_desk_state as st

    _reset()
    projects.ensure_project_dirs("短片")
    projects.ensure_project_dirs("长片")
    projects.save_project(
        "长片",
        {
            "shots": [
                {
                    "id": "shot-1",
                    "mode": "Ref2VA",
                    "assets": {
                        "images": [
                            {"pool_id": "m1", "enabled": True},
                            {"pool_id": "m2", "enabled": True},
                        ]
                    },
                    "subjects": [
                        {
                            "id": "s1",
                            "name": "主角",
                            "category": "people_animals_objects",
                            "description": "保持侧脸",
                            "pool_ids": ["m1"],
                        }
                    ],
                }
            ],
            "materials": {
                "pool": [
                    {"id": "m1", "filename": "H3ShotDirector/短片/主角.png"},
                    {"id": "m2", "filename": "H3ShotDirector/长片/配角.png"},
                ]
            },
        },
    )
    projects.delete_project("短片")

    state = projects.load_projects()["长片"]["state"]
    # 别的项目的快照必须还能解析。
    parsed = st.parse_control_desk_state(state)
    shot = parsed["shots"][0]
    slots = shot["assets"]["images"]
    assert slots[0]["enabled"] is False and slots[0]["pool_id"] == ""
    assert slots[1]["enabled"] is True and slots[1]["pool_id"] == "m2"
    # 主体条目里也不能再留着已删素材的 id。
    assert shot["subjects"][0]["pool_ids"] == []
