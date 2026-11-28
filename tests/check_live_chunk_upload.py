"""实机分片上传的真调用测试。

大视频报 413 的根因：ComfyUI 的请求体上限是 --max-upload-size（默认 100MB），
超限的整包 POST 在**到达路由之前**就被掐掉。前端改成一片一片传之后，
后端必须真的收得下、拼得对、并且在提交前核对「已收字节 == 声明总长度」。

这个脚本直接打正在跑的 ComfyUI，走真实 HTTP：

    T1  4MB 一片传 5MB → 两片收齐 → 提交 → 落盘字节数一致
    T2  重名自动加 _1（不覆盖已有文件）
    T3  只传一半就提交 → 服务端拒绝（400「分片没传完」），输入目录不留半截文件
    T4  分片对不上（offset 跳片）→ 服务端拒绝

用法::

    python tests/check_live_chunk_upload.py [项目根目录]
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8188"
CHUNK = 4 * 1024 * 1024
PROJECT = "分片上传自检"
TEST_NAME = "h3sd_chunk_probe.bin"

#: ComfyUI 的输入目录（实机副本）。
INPUT_DIR = Path("G:/tools/ComfyUI_windows_portable/ComfyUI/input")


def _post(path: str, body: bytes, content_type: str) -> tuple[int, dict]:
    request = urllib.request.Request(
        BASE + path,
        data=body,
        method="POST",
        headers={"Content-Type": content_type},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", "replace")
        try:
            return error.code, json.loads(raw)
        except ValueError:
            return error.code, {"raw": raw}


def _chunk(token: str, offset: int, total: int, name: str, payload: bytes) -> tuple[int, dict]:
    query = f"token={token}&offset={offset}&total={total}&name={name}"
    return _post(f"/h3sd/materials/upload-chunk?{query}", payload, "application/octet-stream")


def _commit(token: str, name: str, project: str) -> tuple[int, dict]:
    body = json.dumps({"token": token, "name": name, "project": project}).encode("utf-8")
    return _post("/h3sd/materials/upload-commit", body, "application/json")


def _subdir(project: str) -> str:
    query = urllib.parse.quote(project)
    request = urllib.request.Request(BASE + "/h3sd/materials/project-subdir?project=" + query)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["subfolder"]


def main(argv) -> int:
    del argv
    failures = []

    def check(cond: bool, name: str, extra: str = "") -> None:
        print(("OK   " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
        if not cond:
            failures.append(name)

    payload = bytes((index * 7 + 13) % 251 for index in range(5 * 1024 * 1024))
    total = len(payload)

    target_dir = INPUT_DIR / _subdir(PROJECT)
    target_dir.mkdir(parents=True, exist_ok=True)

    # 上一次跑剩的先清掉，免得重名去重被干扰。
    for stale in target_dir.glob("h3sd_chunk_probe*"):
        stale.unlink()

    # T1 分两片传完并提交
    token = "m-livecheck-0001"
    status, result = _chunk(token, 0, total, TEST_NAME, payload[:CHUNK])
    check(status == 200 and result.get("ok") is True, "T1a 第一片收下", f"status={status}")
    status, result = _chunk(token, CHUNK, total, TEST_NAME, payload[CHUNK:])
    check(status == 200 and result.get("ok") is True, "T1b 第二片收下", f"status={status}")
    check(result.get("received") == total, "T1c 累计字节等于总长", str(result.get("received")))
    status, result = _commit(token, TEST_NAME, PROJECT)
    check(status == 200 and result.get("ok") is True, "T1d 提交成功", f"status={status} {result.get('error', '')}")

    # 返回的是**含项目子目录的相对路径**（与直传路径一致）。
    filename = str(result.get("filename") or "")
    landed = INPUT_DIR / filename
    check(landed.is_file(), "T1e 文件落进项目目录", str(landed))
    if landed.is_file():
        check(landed.stat().st_size == total, "T1f 落盘字节数一致", f"{landed.stat().st_size} != {total}")

    # T2 重名自动加 _1：先放一个同名文件，再传一次。
    seed = target_dir / TEST_NAME
    seed.write_bytes(b"old")
    token = "m-livecheck-0002"
    _chunk(token, 0, total, TEST_NAME, payload[:CHUNK])
    _chunk(token, CHUNK, total, TEST_NAME, payload[CHUNK:])
    status, result = _commit(token, TEST_NAME, PROJECT)
    renamed = str(result.get("filename") or "")
    check(status == 200 and renamed.endswith("_1.bin"), "T2a 重名自动加 _1", renamed)
    check(seed.read_bytes() == b"old", "T2b 旧文件没被覆盖")

    # T3 只传一半就提交：必须被拒，输入目录不留半截文件
    token = "m-livecheck-0003"
    _chunk(token, 0, total, TEST_NAME, payload[:CHUNK])
    status, result = _commit(token, TEST_NAME, PROJECT)
    check(status == 400, "T3a 没传完提交被拒", f"status={status}")
    check("没传完" in str(result.get("error") or ""), "T3b 报错说明分片没传完", str(result.get("error")))
    leftovers = [item.name for item in target_dir.glob("h3sd_chunk_probe*")]
    check(
        all(item in (TEST_NAME, TEST_NAME.replace(".bin", "_1.bin")) for item in leftovers),
        "T3c 输入目录没有半截文件",
        str(leftovers),
    )

    # T4 分片对不上（offset 跳片）
    token = "m-livecheck-0004"
    _chunk(token, 0, total, TEST_NAME, payload[:CHUNK])
    status, result = _chunk(token, CHUNK * 2, total, TEST_NAME, payload[CHUNK:])
    check(status == 400, "T4a 跳片被拒", f"status={status}")
    check("对不上" in str(result.get("error") or ""), "T4b 报错说明分片对不上", str(result.get("error")))

    for stale in target_dir.glob("h3sd_chunk_probe*"):
        stale.unlink()
    print("     已清理测试文件")

    if failures:
        print("[FAIL] %d 项实机分片上传不对。" % len(failures))
        return 1
    print("[OK] 实机分片上传全链路正常。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
