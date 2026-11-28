"""第 41 节：大素材的分片上传（413 的修复路径）。

服务端请求体上限是 ``--max-upload-size``（默认 100MB），整包 POST 一个大视频
会在**进路由之前**就被掐掉，返回 413 —— 上传素材走的就是整包 POST，
所以超过上限的视频一个都传不上去。

这一组钉住四件事：

1. 分片能一片片落到暂存区，字节一字不差；
2. **提交前要核对「传完了没」**：没传完就拒绝，输入目录里不能出现半截视频
   （那问题会被推迟到跑节点时才炸）；
3. 落盘走「移动」而不是「读进内存写」——大视频会把内存吃爆；
4. 暂存与元数据用完即清，不在临时目录里堆垃圾。
"""

from __future__ import annotations

import os
import sys
import time
import types
from pathlib import Path

from h3_shot_director import control_desk_materials as materials
from h3_shot_director import control_desk_upload as uploads


def _temp_file(name: str, data: bytes) -> str:
    """在临时目录里造一个源文件（模拟暂存区里的分片）。"""

    path = Path(uploads.staging_dir()) / name
    path.write_bytes(data)
    return str(path)


def _ensure_aiohttp() -> None:
    """没装 aiohttp 的机器上给一个最小替身（与 test_meta_routes 同款）。"""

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


def _registered_routes() -> dict[str, str]:
    """把路由表登记一遍，拿到「路径 → 方法」。"""

    _ensure_aiohttp()
    from h3_shot_director import http_routes

    recorded: dict[str, str] = {}

    class FakeRoutes:
        def _register(self, method: str, path: str):
            def decorator(func):
                recorded[path] = method
                return func

            return decorator

        def get(self, path: str):
            return self._register("GET", path)

        def post(self, path: str):
            return self._register("POST", path)

    http_routes._register(FakeRoutes())
    return recorded


# --------------------------------------------------------------------------- #
# 1. 分片落到暂存区
# --------------------------------------------------------------------------- #
def test_the_chunks_land_in_the_staging_area_unchanged():
    """一片片传上去，字节一字不差，暂存区还记着文件名与总长度。"""

    token = "m-chunktest-0001"
    payload = b"0123456789" * 100
    uploads.append_chunk(token, 0, len(payload), "a.mp4", payload[:500])
    uploads.append_chunk(token, 500, len(payload), "a.mp4", payload[500:])
    status = uploads.staged_status(token)
    assert status["received"] == len(payload), status
    assert status["total"] == len(payload), status
    assert status["ready"] is True, status
    assert status["name"] == "a.mp4", status
    assert Path(status["path"]).read_bytes() == payload, "暂存区的字节对不上"
    uploads.discard_staged(token)


def test_an_offset_mismatch_is_rejected():
    """偏移对不上必须报错：默默接受就会拼出坏文件。"""

    token = "m-offsettest-001"
    uploads.append_chunk(token, 0, 100, "b.mp4", b"x" * 100)
    try:
        uploads.append_chunk(token, 50, 100, "b.mp4", b"y" * 50)
    except ValueError as error:
        assert "分片对不上" in str(error), str(error)
    else:
        raise AssertionError("偏移对不上时必须报错，不能默默接受")
    uploads.discard_staged(token)


# --------------------------------------------------------------------------- #
# 2. 没传完不许提交
# --------------------------------------------------------------------------- #
def test_an_incomplete_upload_is_not_ready():
    """传了一半就提交 → 不许当成传完了。"""

    token = "m-incomplete-001"
    uploads.append_chunk(token, 0, 1000, "c.mp4", b"z" * 400)
    status = uploads.staged_status(token)
    assert status["ready"] is False, status
    assert status["received"] == 400, status
    assert status["total"] == 1000, status
    uploads.discard_staged(token)


# --------------------------------------------------------------------------- #
# 3. 落盘：移动进项目目录
# --------------------------------------------------------------------------- #
def test_the_staged_file_lands_in_the_project_folder():
    """提交后的文件落在 input/H3ShotDirector/<项目名>/ 下，字节一字不差。"""

    token = "m-landtest-00001"
    project = "分片测试项目"
    payload = b"movie-bytes" * 100
    uploads.append_chunk(token, 0, len(payload), "clip.mp4", payload)
    status = uploads.staged_status(token)
    relative = materials.move_into_input_dir(status["path"], "clip.mp4", project)
    target = Path(materials.input_root()) / relative
    assert target.is_file(), relative
    assert target.read_bytes() == payload, "落盘后的字节对不上"
    assert relative.startswith(f"{materials.project_subdir(project)}/"), relative
    uploads.discard_staged(token)


def test_a_duplicate_name_gets_a_suffix():
    """重名自动加 _1 / _2，不覆盖旧文件。"""

    project = "重名测试项目"
    first = materials.import_bytes_into_input_dir(b"a", "same.mp4", project)
    second = materials.import_bytes_into_input_dir(b"b", "same.mp4", project)
    assert first.endswith("same.mp4"), first
    assert second.endswith("same_1.mp4"), second


def test_path_traversal_in_the_name_is_stripped():
    """文件名带 ../ 也不行：只取文件名主干，仍落在项目目录里。"""

    project = "穿越测试项目"
    source = _temp_file("evil-source.mp4", b"x")
    relative = materials.move_into_input_dir(source, "../../evil.mp4", project)
    target = Path(materials.input_root()) / relative
    assert target.is_file(), relative
    assert target.name == "evil.mp4", relative
    assert target.parent == Path(materials.input_root()) / materials.project_subdir(project)


# --------------------------------------------------------------------------- #
# 4. 暂存清理
# --------------------------------------------------------------------------- #
def test_the_staging_area_is_cleaned_after_commit():
    """提交之后暂存文件与元数据都不许留在临时目录里。"""

    token = "m-cleanup-000001"
    uploads.append_chunk(token, 0, 4, "d.mp4", b"abcd")
    assert Path(uploads.chunk_path(token)).exists(), "暂存文件不在"
    assert Path(uploads.meta_path(token)).exists(), "元数据不在"
    uploads.discard_staged(token)
    assert not Path(uploads.chunk_path(token)).exists(), "暂存文件没清掉"
    assert not Path(uploads.meta_path(token)).exists(), "元数据没清掉"


def test_sweep_stale_removes_old_parts_and_metadata():
    """过期残留要连着元数据一起清掉。"""

    token = "m-stale-0000001"
    uploads.append_chunk(token, 0, 4, "e.mp4", b"abcd")
    part = Path(uploads.chunk_path(token))
    meta = Path(uploads.meta_path(token))
    old = time.time() - 10_000
    os.utime(part, (old, old))
    os.utime(meta, (old, old))
    removed = uploads.sweep_stale(max_age=60)
    assert removed >= 2, removed
    assert not part.exists(), "过期的分片文件没清掉"
    assert not meta.exists(), "过期的元数据没清掉"


# --------------------------------------------------------------------------- #
# 5. 路由确实挂上了
# --------------------------------------------------------------------------- #
def test_the_chunk_routes_are_registered():
    """两个新路由都要挂在 /h3sd/materials/ 下。"""

    routes = _registered_routes()
    assert routes.get("/h3sd/materials/upload-chunk") == "POST", routes
    assert routes.get("/h3sd/materials/upload-commit") == "POST", routes
