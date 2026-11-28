"""``/h3sd/meta`` 与「分发就绪」的路径检查。

分发到别的机器时，目录名、品牌名、枚举值都必须由后端下发，
前端不该自己写死一份；后端这边更不能出现写死的绝对路径——
那台机器上根本没有那些盘和目录。
"""

from __future__ import annotations

import re
import sys
import types
from pathlib import Path

from h3_shot_director import brand
from h3_shot_director import control_desk_state as st
from h3_shot_director import core
from h3_shot_director import h3_official_vocab as vocab

EXT_DIR = Path(__file__).resolve().parent.parent / "custom_nodes" / "h3_shot_director"

#: 本机路径的典型形态：盘符开头的绝对路径。
#:
#: 只认大写盘符、且盘符前不能是字母数字下划线——这样像
#: ``"subject_definitions:\n"`` 里的 ``s:\n`` 这种转义序列不会被误判。
ABSOLUTE_PATH_PATTERN = re.compile(r"(?<![A-Za-z0-9_])[A-Z]:[\\/][^\s\"'`]*")


def _ensure_aiohttp() -> None:
    """没装 aiohttp 的机器上给一个最小替身，只够跑纯逻辑断言。

    ComfyUI 自带的 Python 一定有 aiohttp；这里是让「零依赖测试跑器」
    在普通 Python 上也能跑完这一组（真装了 aiohttp 时一律用真的）。
    """

    try:
        import aiohttp  # noqa: F401
        return
    except ImportError:
        pass

    module = types.ModuleType("aiohttp")
    web = types.ModuleType("aiohttp.web")

    class Response:  # noqa: D401 - 替身
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.args = args
            self.kwargs = kwargs

    class Request:  # noqa: D401 - 替身
        pass

    class HTTPBadRequest(Exception):  # noqa: D401 - 替身
        def __init__(self, *args: object, **kwargs: object) -> None:
            super().__init__(*args)

    def json_response(payload: object, status: int = 200, **kwargs: object) -> Response:
        return Response(payload, status=status, **kwargs)

    web.Response = Response
    web.Request = Request
    web.HTTPBadRequest = HTTPBadRequest
    web.json_response = json_response
    module.web = web
    sys.modules["aiohttp"] = module
    sys.modules["aiohttp.web"] = web


def _meta_payload() -> dict:
    _ensure_aiohttp()
    from h3_shot_director import http_routes

    return http_routes._meta_payload()


def test_meta_reports_the_brand_constants():
    """目录名、品牌名必须直接来自 ``brand``，不能另写一份。"""

    payload = _meta_payload()
    assert payload["schema"] == "h3sd-h3/meta-v1.0"
    assert payload["product_name"] == brand.PRODUCT_NAME
    assert payload["product_name_cn"] == brand.PRODUCT_NAME_CN
    assert payload["product_version"] == st.PRODUCT_VERSION
    assert payload["output_root"] == brand.OUTPUT_ROOT
    assert payload["import_subdir"] == brand.IMPORT_SUBDIR
    assert payload["user_dirname"] == brand.USER_DIRNAME
    assert payload["node_prefix"] == brand.NODE_PREFIX
    assert payload["node_id"] == brand.PUBLIC_NODE_ID


def test_meta_reports_the_enums():
    payload = _meta_payload()
    assert payload["subject_categories"] == vocab.subject_category_option_labels()
    assert [item["value"] for item in payload["subject_categories"]] == list(
        vocab.SUBJECT_CATEGORIES
    )
    assert payload["audio_modes"] == list(st.AUDIO_MODES)
    assert payload["audio_mode_labels"] == dict(st.AUDIO_MODE_LABELS)
    assert payload["continuity_modes"] == list(st.CONTINUITY_MODES)
    assert payload["context_frame_choices"] == list(st.CONTEXT_FRAME_CHOICES)
    assert payload["context_modes"] == list(st.CONTEXT_MODES)


def test_meta_reports_the_official_camera_options():
    """镜头设定抽屉的四个下拉必须由官方词表下发，首项是「自动/未指定」。

    这一条是「菜单有没有真的对齐官方」的守门人：只要有人把前端改回硬编码，
    或者往 meta 里塞了自创档位，这里就会红。
    """

    payload = _meta_payload()
    options = payload["camera_options"]
    assert options["shot_size"][0]["value"] == core.UNSPECIFIED_CHOICE
    assert [item["value"] for item in options["shot_size"][1:]] == list(vocab.SHOT_SIZE_PHRASES)
    assert [item["value"] for item in options["motion"][1:]] == list(vocab.CAMERA_MOTION_TYPES)
    assert [item["value"] for item in options["amplitude"][1:]] == list(vocab.CAMERA_AMPLITUDES)
    assert [item["value"] for item in options["speed"][1:]] == list(vocab.CAMERA_SPEEDS)
    # 标签统一是「中文 · 官方英文」：中文在前，官方的英文写法在后，一眼能核对。
    assert options["motion"][1]["label"] == "变焦推近（机身不动） · Zoom In"
    assert options["amplitude"][1]["label"] == "小幅度 · with small amplitude"
    assert options["speed"][1]["label"] == "慢速 · at slow speed"


def test_meta_reports_the_reference_limits():
    payload = _meta_payload()
    assert payload["reference_limits"] == {"images": 9, "videos": 3, "audios": 3}

def test_meta_reports_the_take_pattern():
    payload = _meta_payload()
    assert payload["take_pattern"] == "SH{shot:04d}_Take{take}_{seconds}s_{steps}step"


def test_meta_ui_schema_is_the_schema_the_backend_accepts():
    """``ui_schema`` 必须就是后端**实际接受**的状态 schema。

    前端启动时会用它覆盖自己的 ``UI_SCHEMA``，并把它写进项目状态。
    值一旦对不上，前端存出来的项目在后端解析时会被直接拒掉
    （「不支持的总控台状态版本」），整个工作台就废了。
    """

    payload = _meta_payload()
    assert payload["ui_schema"] == st.CONTROL_DESK_SCHEMA
    # 后端自己也必须认这个字面量。
    state = st.parse_control_desk_state(
        {"schema": payload["ui_schema"], "shots": [{"id": "s1", "mode": "T2VA"}]}
    )
    assert state["schema"] == st.CONTROL_DESK_SCHEMA


def test_meta_ui_schema_has_the_same_prefix_as_the_fallback():
    """前端只在「同前缀」时才会覆盖自己的兜底 schema。"""

    payload = _meta_payload()
    fallback = "h3-shot-director/control-desk-v2.0"
    assert payload["ui_schema"].startswith(fallback.rsplit("/", 1)[0] + "/")


def test_no_absolute_paths_in_the_backend():
    """后端源码里不能出现本机绝对路径。"""

    offenders: list[str] = []
    for path in sorted(EXT_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8-sig")
        for number, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            for match in ABSOLUTE_PATH_PATTERN.finditer(line):
                text = match.group(0)
                # 至少要有一个像样的路径段，别把 "C:\" 这种算进去。
                if len(text) < 6:
                    continue
                offenders.append(f"{path.name}:{number} {text}")
    assert not offenders, "源码里出现了写死的绝对路径：\n" + "\n".join(offenders)


def test_no_other_project_paths_in_the_backend():
    """也不能引用别的项目目录（那是别人的成果，不该出现在本项目里）。"""

    offenders: list[str] = []
    for path in sorted(EXT_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8-sig")
        for number, line in enumerate(text.splitlines(), start=1):
            if "一体化工作台" in line:
                offenders.append(f"{path.name}:{number} {line.strip()}")
    assert not offenders, "源码里引用了别的项目：\n" + "\n".join(offenders)


def test_no_absolute_paths_in_the_frontend():
    """前端脚本同样不能写死本机路径。"""

    web_dir = EXT_DIR / "web"
    offenders: list[str] = []
    for path in sorted(web_dir.rglob("*.js")):
        text = path.read_text(encoding="utf-8-sig")
        for number, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith(("//", "*")):
                continue
            for match in ABSOLUTE_PATH_PATTERN.finditer(line):
                text_match = match.group(0)
                if len(text_match) < 6:
                    continue
                offenders.append(f"{path.name}:{number} {text_match}")
    assert not offenders, "前端里出现了写死的绝对路径：\n" + "\n".join(offenders)


def test_no_other_project_paths_in_the_frontend():
    offenders: list[str] = []
    for path in sorted((EXT_DIR / "web").rglob("*.js")):
        text = path.read_text(encoding="utf-8-sig")
        for number, line in enumerate(text.splitlines(), start=1):
            if "一体化工作台" in line:
                offenders.append(f"{path.name}:{number} {line.strip()}")
    assert not offenders, "前端里引用了别的项目：\n" + "\n".join(offenders)
