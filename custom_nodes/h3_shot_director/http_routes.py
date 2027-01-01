"""总控台的本地 HTTP 接口。

所有路由都挂在 ``/h3sd/`` 前缀下，只服务本机界面：

* ``/h3sd/materials/*``  参考素材的目录浏览、批量导入、分片上传与服务器副本删除；
* ``/h3sd/library/*``    成片库的列表、重建索引与删除；
* ``/h3sd/model-info``   本次运行会用到的模型文件清单（只读）；
* ``/h3sd/prompt-preview`` 某一镜的提示词拼接预览（只读）。

接口只读写本机的 ComfyUI 输入/输出目录，不外传任何素材。
"""

from __future__ import annotations

import base64
import json
from typing import Any

from aiohttp import web

from . import control_desk_director_pack as director_pack
from . import control_desk_library as library
from . import control_desk_materials as materials
from . import control_desk_models as models
from . import control_desk_outputs as outputs
from . import control_desk_prompt as prompt
from . import control_desk_projects as projects
from . import control_desk_upload as uploads
from . import control_desk_state as desk_state
from . import h3_official_vocab as vocab
from .core import (
    LIP_SYNC_PRIORITIES,
    UNSPECIFIED_CHOICE,
    VOICE_EMOTIONS,
    VOICE_STYLES,
)
from .brand import (
    IMPORT_SUBDIR,
    NODE_PREFIX,
    OUTPUT_ROOT,
    PRODUCT_NAME,
    PRODUCT_NAME_CN,
    PUBLIC_NODE_ID,
    RELEASE_VERSION,
    USER_DIRNAME,
)
from .control_desk_state import parse_control_desk_state


ROUTE_PREFIX = "/h3sd"

#: 前端启动时拉一次的「本机环境说明」。
#:
#: 目录名、品牌名、枚举值都从这里走，前端不再自己写死一份——
#: 分发到别的机器、改了品牌名，界面上的文案会自己跟上。
META_SCHEMA = "h3sd-h3/meta-v1.0"

#: 镜头参数下拉的首项「不指定」。官方口径是「不写即省略」，所以它不是官方词表里的值。
_UNSPECIFIED_OPTION = {
    "value": UNSPECIFIED_CHOICE,
    "label": UNSPECIFIED_CHOICE,
    "zh": UNSPECIFIED_CHOICE,
}


def _plain_option(value: str) -> dict[str, str]:
    """项目自己的档位（声线／情绪／口型策略）：值与文案都是同一个中文词。"""

    text = str(value)
    return {"value": text, "label": text, "zh": text}


def _meta_payload() -> dict[str, Any]:
    """返回前端要用的全部「本机环境常量」。"""

    return {
        "schema": META_SCHEMA,
        "product_name": PRODUCT_NAME,
        "product_name_cn": PRODUCT_NAME_CN,
        "product_version": desk_state.PRODUCT_VERSION,
        # 发行版本（交付目录这一层的版本号）：界面顶栏显示它。
        "release_version": RELEASE_VERSION,
        "output_root": OUTPUT_ROOT,
        "import_subdir": IMPORT_SUBDIR,
        "user_dirname": USER_DIRNAME,
        "node_prefix": NODE_PREFIX,
        # 公开工作台节点的 node_id：画布上右键搜它就能找到入口。
        "node_id": PUBLIC_NODE_ID,
        # **状态 schema**（前端叫 ``UI_SCHEMA``）：前端启动时用它覆盖自己的
        # 兜底常量，写出来的项目状态才能被后端认。
        #
        # 这里必须下发后端**实际接受**的那一个字面量（``CONTROL_DESK_SCHEMA``），
        # 不能另起一个「界面版本」：前端会把它当成状态 schema 存进项目，
        # 与后端对不上就会在解析时被拒（"不支持的总控台状态版本"）。
        "ui_schema": desk_state.CONTROL_DESK_SCHEMA,
        "subject_categories": list(vocab.subject_category_option_labels()),
        # 镜头设定抽屉的四个下拉：值＝官方词，标签＝「中文 · 官方英文」。
        # 词表只存在于 h3_official_vocab.py，前端不写第二份（只留同内容兜底）。
        # 首项固定「自动/未指定」＝不指定（官方口径：不写即省略）。
        "camera_options": {
            "shot_size": [_UNSPECIFIED_OPTION, *vocab.shot_size_option_labels()],
            "motion": [_UNSPECIFIED_OPTION, *vocab.motion_option_labels()],
            "amplitude": [_UNSPECIFIED_OPTION, *vocab.amplitude_option_labels()],
            "speed": [_UNSPECIFIED_OPTION, *vocab.speed_option_labels()],
        },
        # 音频保留四档（「参考声音」抽屉里逐路可改）与跨切镜音频延续四短语。
        "retention_audio": list(vocab.retention_option_labels("audio")),
        # 视觉保留四档（「视觉保留」抽屉里逐路可改）——官方 ref §6.3 允许逐条选。
        "retention_visual": list(vocab.retention_option_labels("visual")),
        "continuity_phrases": list(vocab.continuity_option_labels()),
        # 台词抽屉的词表：官方枚举（语言标签／台词类型）＋ 台词与声音导演节点的档位
        #（声线／情绪／口型策略）。前端不再自己写第二份。
        "dialogue_kinds": list(vocab.dialogue_kind_option_labels()),
        "dialogue_languages": list(vocab.dialogue_language_option_labels()),
        "voice_styles": [_plain_option(value) for value in VOICE_STYLES],
        "voice_emotions": [_plain_option(value) for value in VOICE_EMOTIONS],
        "lip_sync_priorities": [_plain_option(value) for value in LIP_SYNC_PRIORITIES],
        "audio_modes": list(desk_state.AUDIO_MODES),
        "audio_mode_labels": dict(desk_state.AUDIO_MODE_LABELS),
        "continuity_modes": list(desk_state.CONTINUITY_MODES),
        "context_frame_choices": list(desk_state.CONTEXT_FRAME_CHOICES),
        "context_modes": list(desk_state.CONTEXT_MODES),
        "context_mode_labels": {"guide": "引导", "continue": "引导+重绘"},
        "reference_limits": {
            "images": len(desk_state.IMAGE_ROLES),
            "videos": len(desk_state.VIDEO_ROLES),
            "audios": len(desk_state.AUDIO_ROLES),
        },
        "take_pattern": "SH{shot:04d}_Take{take}_{seconds}s_{steps}step",
    }


def _json(payload: Any, status: int = 200) -> web.Response:
    return web.json_response(payload, status=status, dumps=lambda obj: json.dumps(obj, ensure_ascii=False))


async def _read_json(request: web.Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except (ValueError, TypeError) as error:
        raise web.HTTPBadRequest(text="请求体不是有效JSON") from error
    if not isinstance(payload, dict):
        raise web.HTTPBadRequest(text="请求体必须是JSON对象")
    return payload


def _register(routes: Any) -> None:
    """把总控台的路由挂到 aiohttp 路由表上。"""

    @routes.get(f"{ROUTE_PREFIX}/meta")
    async def read_meta(request: web.Request):
        """本机环境常量：目录名、品牌名、枚举值。

        前端启动时拉一次，就不用把目录名、枚举值各自写死一份。
        """

        return _json({"ok": True, **_meta_payload()})

    @routes.get(f"{ROUTE_PREFIX}/materials/files")
    async def list_material_files(request: web.Request):
        try:
            payload = materials.list_input_files(
                kind=request.query.get("kind", ""),
                query=request.query.get("query", ""),
                subfolder=request.query.get("subfolder", ""),
                root=request.query.get("root", ""),
            )
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({"ok": True, **payload})

    @routes.get(f"{ROUTE_PREFIX}/materials/project-subdir")
    async def material_project_subdir(request: web.Request):
        # 项目素材子目录名（H3ShotDirector/<项目名>）只有后端这一份规则，
        # 前端不要再复刻清洗正则，否则两套规则迟早漂移。
        subfolder = materials.project_subdir(request.query.get("project", ""))
        return _json({"ok": True, "subfolder": subfolder})

    @routes.post(f"{ROUTE_PREFIX}/materials/import")
    async def import_materials(request: web.Request):
        payload = await _read_json(request)
        files = payload.get("files") or []
        if not isinstance(files, list):
            return _json({"ok": False, "error": "files 必须是数组"}, status=400)
        try:
            result = materials.build_pool_entries(
                payload.get("pool") or [],
                files,
                kind=str(payload.get("kind") or ""),
                aliases=payload.get("aliases") if isinstance(payload.get("aliases"), dict) else None,
                root=str(payload.get("root") or ""),
                project=str(payload.get("project") or ""),
            )
        except (ValueError, FileNotFoundError) as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        status = 200 if not result.get("failed") else 207
        return _json({"ok": not result.get("failed"), **result}, status=status)

    @routes.post(f"{ROUTE_PREFIX}/materials/delete")
    async def delete_materials(request: web.Request):
        payload = await _read_json(request)
        files = payload.get("files") or []
        if not isinstance(files, list):
            return _json({"ok": False, "error": "files 必须是数组"}, status=400)
        result = materials.delete_input_files(files, root=str(payload.get("root") or ""))
        status = 200 if not result["failed"] else 207
        return _json({"ok": not result["failed"], **result}, status=status)

    @routes.post(f"{ROUTE_PREFIX}/materials/durations")
    async def probe_material_durations(request: web.Request):
        """量输入目录里音视频素材的真实时长（秒）。

        素材池里的 ``duration_seconds`` 老条目都是 0.0（未知），点「开始生成」前
        前端把本镜用到的音频／视频原声文件名送过来现量一次，好把 < 2 秒的拦下来。
        """

        payload = await _read_json(request)
        files = payload.get("files") or []
        if not isinstance(files, list):
            return _json({"ok": False, "error": "files 必须是数组"}, status=400)
        return _json({"ok": True, "durations": materials.probe_material_durations(files)})

    @routes.post(f"{ROUTE_PREFIX}/materials/upload-chunk")
    async def upload_material_chunk(request: web.Request):
        """分片上传素材。

        服务端的请求体上限是 ``--max-upload-size``（默认 100MB），整包 POST
        会在到达路由之前就被掐掉，返回 413 —— 大视频一个都传不上去。
        所以大文件改走这里：一片一片传到本机临时目录，全部到齐后前端拿 token
        去调提交接口。
        """

        try:
            offset = int(request.query.get("offset", "0") or 0)
            total = int(request.query.get("total", "0") or 0)
        except ValueError:
            return _json({"ok": False, "error": "offset 与 total 必须是数字"}, status=400)
        name = request.query.get("name", "")
        data = await request.read()
        try:
            uploads.sweep_stale()
            result = uploads.append_chunk(
                request.query.get("token", ""),
                offset,
                total,
                name,
                data,
            )
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({"ok": True, **result})

    @routes.post(f"{ROUTE_PREFIX}/materials/upload-commit")
    async def commit_material_upload(request: web.Request):
        """把分片传完的暂存文件搬进输入目录。

        先核对「已收字节 == 声明的总长度」：对不上就拒绝 —— 输入目录里
        不能出现半截视频（那问题会被推迟到跑节点时才炸）。
        """

        payload = await _read_json(request)
        token = str(payload.get("token") or payload.get("upload_token") or "")
        name = str(payload.get("name") or "")
        project = str(payload.get("project") or "")
        try:
            status = uploads.staged_status(token)
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        if not status["total"]:
            return _json(
                {"ok": False, "error": "这次上传的信息已经不在了，请重新上传"},
                status=400,
            )
        if not status["ready"]:
            return _json(
                {
                    "ok": False,
                    "error": (
                        f"分片没传完（已收 {status['received']} / {status['total']} 字节），请重试"
                    ),
                },
                status=400,
            )
        try:
            filename = materials.move_into_input_dir(
                status["path"],
                name or status["name"],
                project,
            )
        except (OSError, ValueError) as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        uploads.discard_staged(token)
        return _json({"ok": True, "filename": filename, "kind": materials.detect_kind(filename)})

    @routes.post(f"{ROUTE_PREFIX}/director-pack/export")
    async def export_director_pack(request: web.Request):
        """导出导演包：成品导演稿 + 参考文件实体，打成一个 ZIP。"""

        payload = await _read_json(request)
        state = payload.get("state")
        if not isinstance(state, dict):
            return _json({"ok": False, "error": "state 必须是对象"}, status=400)
        try:
            normalised = parse_control_desk_state(state)
            data, report = director_pack.export_pack(
                normalised,
                str(payload.get("project") or (normalised.get("project") or {}).get("name") or ""),
            )
        except (ValueError, KeyError) as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        filename = f"{report.get('project') or '导演包'}.h3sdpack.zip"
        missing = report.get("missing") or []
        return web.Response(
            body=data,
            content_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-H3SD-Missing": "; ".join(str(item) for item in missing)[:900],
                "X-H3SD-Material-Count": str(report.get("materials", 0)),
                "X-H3SD-Shot-Count": str(report.get("shots", 0)),
            },
        )

    @routes.post(f"{ROUTE_PREFIX}/director-pack/upload")
    async def upload_director_pack_chunk(request: web.Request):
        """分片上传导演包。

        服务端的请求体上限是 ``--max-upload-size``（默认 100MB），整包 POST
        会被掐成 413。大包改走这里：一片一片传到本机临时目录，
        全部到齐后前端拿 token 去调导入接口。
        """

        try:
            offset = int(request.query.get("offset", "0") or 0)
            total = int(request.query.get("total", "0") or 0)
        except ValueError:
            return _json({"ok": False, "error": "offset 与 total 必须是数字"}, status=400)
        name = request.query.get("name", "")
        data = await request.read()
        try:
            uploads.sweep_stale()
            result = uploads.append_chunk(
                request.query.get("token", ""),
                offset,
                total,
                name,
                data,
            )
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({"ok": True, **result})

    @routes.post(f"{ROUTE_PREFIX}/director-pack/import")
    async def import_director_pack(request: web.Request):
        """导入导演包：ZIP 字节流、分片上传的暂存包、或者一份 JSON 导演稿。"""

        content_type = str(request.headers.get("Content-Type") or "")
        payload: Any = None
        state: Any = None
        overwrite_globals = False
        upload_token = ""
        if "application/json" in content_type:
            body = await _read_json(request)
            upload_token = str(body.get("upload_token") or "")
            payload = body.get("pack")
            state = body.get("state")
            overwrite_globals = bool(body.get("overwrite_globals"))
            # 小包走 JSON 时用 base64 带二进制：JSON 里塞不了裸字节，
            # 而带上 state 才能让「并入当前项目」的语义真正生效。
            encoded = str(body.get("pack_base64") or "")
            if payload is None and encoded:
                try:
                    payload = base64.b64decode(encoded)
                except (ValueError, TypeError):
                    payload = None
            if payload is None and isinstance(body.get("timeline"), dict):
                payload = body["timeline"]
            if payload is None and upload_token:
                try:
                    payload = uploads.read_staged(upload_token)
                except (FileNotFoundError, ValueError) as error:
                    return _json(
                        {"ok": False, "error": f"上传的导演包已经不在了，请重新导入：{error}"},
                        status=400,
                    )
        else:
            payload = await request.read()
        try:
            normalised = parse_control_desk_state(state) if isinstance(state, dict) else None
            merged, report = director_pack.import_pack(
                payload,
                normalised,
                overwrite_globals=overwrite_globals,
            )
        except (ValueError, KeyError) as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        if upload_token:
            # 导入完就把暂存文件清掉，临时目录不留垃圾。
            uploads.discard_staged(upload_token)
        return _json({"ok": True, "state": merged, "report": report})

    @routes.get(f"{ROUTE_PREFIX}/model-info")
    async def read_model_info(request: web.Request):
        # 把用户在模型面板里手动点名的文件带上来，
        # 返回的清单就是「这一趟真正会加载的那一份」。
        selection = {
            key: request.query.get(key, "")
            for key in (
                "main_ref2va",
                "main_fl2va",
                "language",
                "vision",
                "audio",
                "lora_ref2va",
                "lora_fl2va",
                "latent_upscale",
                "refine_model",
                "refine_lora",
            )
        }
        payload = models.describe_models(
            route=request.query.get("route", "standard"),
            mode=request.query.get("mode", "Ref2VA"),
            selection=selection,
        )
        return _json({"ok": True, **payload, "routes": models.model_routes()})

    @routes.post(f"{ROUTE_PREFIX}/prompt-preview")
    async def preview_prompt(request: web.Request):
        """返回某一镜的提示词拼接结果（只读，不建图、不排队）。"""

        payload = await _read_json(request)
        state = payload.get("state")
        if not isinstance(state, dict):
            return _json({"ok": False, "error": "state 必须是对象"}, status=400)
        try:
            # 与真正生成走同一套状态解析，预览结果才和实际运行一致。
            normalised = parse_control_desk_state(state)
            result = prompt.preview_shot_prompt(normalised, payload.get("shot_id"))
        except (ValueError, KeyError) as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({"ok": True, **result})

    @routes.get(f"{ROUTE_PREFIX}/library/entries")
    async def list_library_entries(request: web.Request):
        entries = library.list_entries(
            query=request.query.get("query", ""),
            kind=request.query.get("kind", ""),
            project=request.query.get("project", ""),
        )
        return _json(
            {
                "ok": True,
                "entries": entries,
                "counts": library.summarise_entries(entries),
                "output_root": library.output_root(),
            }
        )

    @routes.get(f"{ROUTE_PREFIX}/projects")
    async def list_projects(request: web.Request):
        """项目列表：已保存的项目 ∪ 输出目录里已有成片的目录。"""

        return _json({"ok": True, "projects": projects.merged_project_list()})

    @routes.post(f"{ROUTE_PREFIX}/projects/save")
    async def save_project(request: web.Request):
        """保存当前项目设置（工作台状态快照）。"""

        payload = await _read_json(request)
        try:
            result = projects.save_project(
                str(payload.get("name") or ""),
                payload.get("state") if isinstance(payload.get("state"), dict) else {},
            )
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({**result, "projects": projects.merged_project_list()})

    @routes.get(f"{ROUTE_PREFIX}/projects/load")
    async def load_project(request: web.Request):
        """读取某个项目最后一次保存的快照。"""

        name = str(request.query.get("name") or "").strip()
        if not name:
            return _json({"ok": False, "error": "缺少项目名"}, status=400)
        record = projects.load_project(name)
        return _json(
            {
                "ok": True,
                "name": name,
                "saved_at": (record or {}).get("saved_at", ""),
                "state": (record or {}).get("state"),
            }
        )

    @routes.post(f"{ROUTE_PREFIX}/projects/create")
    async def create_project(request: web.Request):
        payload = await _read_json(request)
        try:
            name = library.ensure_project(str(payload.get("name") or ""))
            # 新建项目就**实时**把 output 与 input 两个目录立起来：
            # 素材上传、成片落盘的路径从此是确定的，不靠「出片时才建」。
            projects.ensure_project_dirs(name)
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({"ok": True, "name": name, "projects": projects.merged_project_list()})

    @routes.get(f"{ROUTE_PREFIX}/projects/delete-preview")
    async def delete_project_preview(request: web.Request):
        """删除项目前的「待删清单」（不真的删），给确认弹窗展示。"""

        name = str(request.query.get("name") or "").strip()
        try:
            result = projects.delete_project_preview(name)
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({"ok": True, **result})

    @routes.post(f"{ROUTE_PREFIX}/projects/delete")
    async def delete_project(request: web.Request):
        """删除项目（不可逆：快照 + 成片目录 + 素材目录 + 索引 + 账本 + 引用）。"""

        payload = await _read_json(request)
        name = str(payload.get("name") or "").strip()
        if not name:
            return _json({"ok": False, "error": "缺少项目名"}, status=400)
        try:
            result = projects.delete_project(name)
        except (ValueError, OSError) as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({**result, "projects": projects.merged_project_list()})

    @routes.get(f"{ROUTE_PREFIX}/outputs/recent")
    async def read_recent_outputs(request: web.Request):
        """最近落盘的成片记录（工作台按镜号回填「本镜成片」）。"""

        records = outputs.recent_outputs(
            since=request.query.get("since", ""),
            project=request.query.get("project", ""),
        )
        return _json({"ok": True, "records": records})

    @routes.post(f"{ROUTE_PREFIX}/library/rebuild")
    async def rebuild_library(request: web.Request):
        try:
            result = library.rebuild_index()
        except ValueError as error:
            return _json({"ok": False, "error": str(error)}, status=400)
        return _json({**result, "counts": library.summarise_entries(result.get("entries") or [])})

    @routes.post(f"{ROUTE_PREFIX}/library/delete")
    async def delete_library_entry(request: web.Request):
        payload = await _read_json(request)
        entry_id = str(payload.get("id") or "").strip()
        if not entry_id:
            return _json({"ok": False, "error": "缺少成片记录 id"}, status=400)
        result = library.delete_entry(entry_id, remove_file=bool(payload.get("remove_file", True)))
        return _json(result, status=200 if result.get("ok") else 400)

    @routes.post(f"{ROUTE_PREFIX}/library/delete-batch")
    async def delete_library_entries(request: web.Request):
        payload = await _read_json(request)
        raw_ids = payload.get("ids")
        ids = [str(item) for item in raw_ids] if isinstance(raw_ids, list) else []
        if not ids:
            return _json({"ok": False, "error": "没有选中要删除的成片"}, status=400)
        result = library.delete_entries(ids, remove_file=bool(payload.get("remove_file", True)))
        return _json(result, status=200 if result.get("ok") else 207)


def register_http_routes() -> bool:
    """在扩展加载时注册路由。返回是否注册成功。"""

    try:
        from server import PromptServer
    except ImportError:
        return False
    instance = getattr(PromptServer, "instance", None)
    if instance is None:
        return False
    routes = instance.routes
    if getattr(routes, "_h3sd_registered", False):
        return True
    _register(routes)
    try:
        routes._h3sd_registered = True
    except AttributeError:
        pass
    return True


__all__ = ["ROUTE_PREFIX", "register_http_routes"]
