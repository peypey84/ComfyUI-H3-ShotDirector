"""大文件导演包的分片上传暂存。

ComfyUI 服务端的请求体上限是 ``--max-upload-size``（默认 100MB）。整包 POST
一个 100MB 以上的导演包，服务端会在到达路由之前就把连接掐掉，返回 413。

所以大包改走分片：一片一片传到本机临时目录，传完只把一个 token 交给导入接口，
导入接口再把暂存文件读出来解包。这样不受服务端体积上限约束，多大的包都能导。

暂存文件只放临时目录，导入完立刻删；另外每次上传顺手清一遍过期残留，
免得临时目录里堆一堆没人认领的半截包。
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

from folder_paths import get_temp_directory

try:
    from .brand import IMPORT_SUBDIR as STAGING_DIRNAME
except ImportError:  # direct pure-module tests
    from brand import IMPORT_SUBDIR as STAGING_DIRNAME  # type: ignore[no-redef]

# token 只允许安全字符：它要拼进文件名，不能带路径分隔符。
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
# 暂存文件的保质期：超过这个时间还没人来导入，就当是废弃的半截包清掉。
STALE_SECONDS = 6 * 3600


def staging_dir() -> Path:
    """分片包的暂存目录（ComfyUI 临时目录下的 H3ShotDirector/）。"""

    path = Path(get_temp_directory()) / STAGING_DIRNAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def new_token() -> str:
    """给一次上传生成一个标识。"""

    return secrets.token_hex(12)


def check_token(token: str) -> str:
    """校验上传标识，顺手挡住路径穿越。"""

    clean = str(token or "").strip()
    if not TOKEN_PATTERN.match(clean):
        raise ValueError("上传标识不合法")
    return clean


def chunk_path(token: str) -> Path:
    """某个上传标识对应的暂存文件。"""

    return staging_dir() / f"{check_token(token)}.part"


def meta_path(token: str) -> Path:
    """某个上传标识的元数据文件（记着文件名与总长度）。"""
    return staging_dir() / f"{check_token(token)}.json"


def write_meta(token: str, name: str, total: int) -> None:
    """记下这次上传的文件名与总长度。

    提交时要核对「已收字节 == 总长度」：没有它就分不清「传完了」和
    「传到一半断了」—— 半截视频进了输入目录，问题会被推迟到跑节点时才炸。
    """
    payload = json.dumps(
        {"name": str(name or ""), "total": int(total or 0)},
        ensure_ascii=False,
    )
    meta_path(token).write_text(payload, encoding="utf-8")


def staged_status(token: str) -> dict[str, Any]:
    """这次暂存上传的状态：已收字节、声明的总长度、够不够提交。

    提交前必须核对：没传完就提交，输入目录里就会出现半截视频，
    问题会被推迟到跑节点时才炸。
    """

    clean = check_token(token)
    meta = read_meta(clean)
    path = chunk_path(clean)
    received = path.stat().st_size if path.exists() else 0
    total = int(meta.get("total") or 0)
    return {
        "name": str(meta.get("name") or ""),
        "received": received,
        "total": total,
        "ready": bool(total) and received >= total,
        "path": str(path),
    }


def read_meta(token: str) -> dict[str, Any]:
    """读出这次上传的元数据；没有（或坏了）就返回空字典。"""
    try:
        raw = meta_path(token).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def append_chunk(
    token: str,
    offset: int,
    total: int,
    name: str,
    data: bytes,
) -> dict[str, Any]:
    """追加一片，返回当前累计字节数。

    ``offset`` 是这一片在整包里的起始位置：必须正好等于服务器已经收到的字节数，
    否则说明中间掉了一片，直接报错让人重传，而不是默默拼出一个坏包。
    """

    clean = check_token(token)
    start = max(0, int(offset or 0))
    size = max(0, int(total or 0))
    payload = bytes(data or b"")
    path = chunk_path(clean)
    current = path.stat().st_size if path.exists() else 0
    if start == 0:
        mode = "wb"
    elif current != start:
        raise ValueError(
            f"分片对不上：服务器已经收到 {current} 字节，这一片却从第 {start} 字节开始"
        )
    else:
        mode = "ab"
    with open(path, mode) as handle:
        handle.write(payload)
    received = current + len(payload)
    # 文件名与总长度一并记下：提交阶段要靠它核对「传完了没」。
    write_meta(clean, name, size)
    return {
        "token": clean,
        "name": str(name or ""),
        "received": received,
        "total": size,
        "done": bool(size) and received >= size,
    }


def read_staged(token: str) -> bytes:
    """把暂存好的整包读出来。"""

    path = chunk_path(token)
    if not path.exists():
        raise FileNotFoundError("上传的导演包已经不在临时目录里了")
    return path.read_bytes()


def discard_staged(token: str) -> bool:
    """导入完就把暂存文件删掉；文件不在也不算错。"""

    try:
        path = chunk_path(token)
    except ValueError:
        return False
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass
    try:
        meta_path(token).unlink()
    except (FileNotFoundError, OSError, ValueError):
        pass
    return True


def sweep_stale(max_age: int = STALE_SECONDS) -> int:
    """清掉过期没被认领的半截包，返回清掉的数量。"""

    limit = time.time() - max(0, int(max_age))
    removed = 0
    # 分片文件与它的元数据一起清：只清一半会在临时目录里堆垃圾。
    for pattern in ("*.part", "*.json"):
        try:
            entries = list(staging_dir().glob(pattern))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.stat().st_mtime > limit:
                    continue
                entry.unlink()
                removed += 1
            except OSError:
                continue
    return removed
