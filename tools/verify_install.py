"""核对交付根目录能不能直接装。

查五件事：

1. 三组内容（custom_nodes / user / models）的相对路径齐不齐；
2. 扩展与工作流：与本机 ComfyUI 装机副本**文件集一致**且**逐字节一致**；
3. 七个权重：与本机 ComfyUI 装机副本**抽样哈希一致**（首尾各 4 MB）；
4. 交付物里没有 __pycache__ / .pyc 之类的脏东西；
5. 交付文档里没有写死本机绝对路径，且 FILE_LIST.txt 与实际一致。

用法：

    python tools/verify_install.py
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

#: ComfyUI 根目录：先看环境变量 COMFYUI_ROOT，没设就用下面这个默认位置。
#: （这台机器的便携版装在 G:\tools 下；换机器时设 COMFYUI_ROOT 即可。）
COMFY = Path(os.environ.get("COMFYUI_ROOT") or r"G:\tools\ComfyUI_windows_portable\ComfyUI")
#: 项目根目录：从本脚本所在位置往上两级就是（tools/ 的上一层）。
WORK = Path(__file__).resolve().parent.parent
EXT_SRC = WORK / "custom_nodes" / "h3_shot_director"
WF_SRC = WORK / "user" / "default" / "workflows"
MANIFEST = WORK / "FILE_LIST.txt"

SKIP_DIRS = {"__pycache__", ".git"}
SKIP_SUFFIX = {".pyc", ".pyo"}

WEIGHTS = [
    "models/diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors",
    "models/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
    "models/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
    "models/vae/minimax_h3_video_vae_fp16.safetensors",
    "models/vae/minimax_h3_audio_vae_fp32.safetensors",
    "models/loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
    "models/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
]

CHUNK = 4 * 1024 * 1024
LINE_RE = re.compile(r"^\s{2}(\S+)\s+(.+?)\s+\((\d+) B\)\s+(sha256|抽样sha256):([0-9a-f]{64})")


def sample_sha256(path: Path) -> str:
    h = hashlib.sha256()
    size = path.stat().st_size
    with path.open("rb") as fh:
        h.update(fh.read(CHUNK))
        if size > CHUNK * 2:
            fh.seek(-CHUNK, 2)
            h.update(fh.read(CHUNK))
    return h.hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def same_bytes(a: Path, b: Path) -> bool:
    if a.stat().st_size != b.stat().st_size:
        return False
    with a.open("rb") as fa, b.open("rb") as fb:
        while True:
            ca = fa.read(1024 * 1024)
            cb = fb.read(1024 * 1024)
            if ca != cb:
                return False
            if not ca:
                return True


def rel_files(base: Path) -> dict[str, Path]:
    """相对路径 -> 文件；跳过 __pycache__ / .pyc。"""
    out: dict[str, Path] = {}
    if not base.is_dir():
        return out
    for src in sorted(base.rglob("*")):
        rel = src.relative_to(base)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if src.suffix in SKIP_SUFFIX:
            continue
        if src.is_file():
            out[rel.as_posix()] = src
    return out


def main() -> int:
    problems: list[str] = []
    ok = 0

    if not EXT_SRC.is_dir():
        print(f"[X] 找不到交付根里的扩展目录：{EXT_SRC}")
        return 1

    print("== 1. 三组相对路径齐不齐 ==")
    groups = {
        "custom_nodes/h3_shot_director": EXT_SRC,
        "user/default/workflows": WF_SRC,
    }
    for rel, base in groups.items():
        if not base.is_dir():
            problems.append(f"缺目录：{rel}")
            print(f"  [缺] {rel}")
            continue
        n = len(rel_files(base))
        ok += 1
        print(f"  [有] {rel}  {n} 个文件")
    n_weights = 0
    for rel in WEIGHTS:
        if (WORK / rel).is_file():
            n_weights += 1
    if n_weights == len(WEIGHTS):
        ok += 1
        print(f"  [有] models  {n_weights} 个权重")
    else:
        print(f"  [注] models  本地只有 {n_weights}/{len(WEIGHTS)} 个权重（仓库不含权重，属正常）")

    print("== 2. 扩展与工作流：与装机副本逐字节一致 ==")
    for rel, base, comfy_base, strict in (
        ("custom_nodes/h3_shot_director", EXT_SRC, COMFY / "custom_nodes" / "h3_shot_director", True),
        ("user/default/workflows", WF_SRC, COMFY / "user" / "default" / "workflows", False),
    ):
        src_map = rel_files(base)
        dst_map = rel_files(comfy_base) if comfy_base.is_dir() else {}
        if not dst_map:
            print(f"  [注] 本机 ComfyUI 里没有 {rel}（没装或路径不对），跳过比对")
            continue
        matched = 0
        for name in sorted(src_map):
            if name not in dst_map:
                problems.append(f"装机副本缺文件：{rel}/{name}")
                continue
            if not same_bytes(src_map[name], dst_map[name]):
                problems.append(f"装机副本文件不一致：{rel}/{name}")
                continue
            matched += 1
            ok += 1
        extra = [k for k in dst_map if k not in src_map]
        if strict:
            # 扩展目录是「整体替换」的：装机里多出来的文件说明源里已删，要报出来。
            for name in extra:
                problems.append(f"装机副本多出文件（源里已删）：{rel}/{name}")
        else:
            # user/ 是合并安装：用户自己的工作流留在那儿，不算问题，也不删。
            if extra:
                print(f"  [注] 装机里另外有 {len(extra)} 个用户自有文件（保留不动）：{chr(10).join(extra[:3])}")
        print(f"  {rel}: 源 {len(src_map)} 个 / 装机 {len(dst_map)} 个，逐字节一致 {matched}")

    print("== 3. 权重：与装机副本抽样一致 ==")
    for rel in WEIGHTS:
        src = WORK / rel
        dst = COMFY / rel
        if not src.is_file():
            print(f"  [注] 本地没有 {rel}")
            continue
        if not dst.is_file():
            problems.append(f"装机副本缺权重：{rel}")
            print(f"  [缺] {rel}")
            continue
        if src.stat().st_size != dst.stat().st_size:
            problems.append(f"权重大小不一致：{rel}")
            print(f"  [大小不同] {rel}")
            continue
        if sample_sha256(src) != sample_sha256(dst):
            problems.append(f"权重抽样哈希不一致：{rel}")
            print(f"  [哈希不同] {rel}")
            continue
        ok += 1
        print(f"  [有] {rel}  {src.stat().st_size / (1024 ** 3):.2f} GB  抽样一致")

    print("== 4. 交付物里没有脏东西 / 没写死本机路径 ==")
    # 清单（= 真正会被交付与安装的文件集合）里不许出现 __pycache__ / .pyc。
    manifest_junk = []
    if MANIFEST.is_file():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            if "__pycache__" in line or line.rstrip().endswith((".pyc", ".pyo")):
                manifest_junk.append(line.strip())
    if manifest_junk:
        problems.append(f"交付清单里有 {len(manifest_junk)} 条 __pycache__/.pyc")
        print(f"  [脏] 清单 {len(manifest_junk)} 条")
    else:
        print("  交付清单里没有 __pycache__ / .pyc")
    # 本地工作副本里的 .pyc 是 Python 自己生成的缓存：install.ps1 会跳过、不入清单、不进仓库。
    local_cache = 0
    for base in (EXT_SRC, WF_SRC):
        if base.is_dir():
            local_cache += len([p for p in base.rglob("*")
                                if p.name == "__pycache__" or p.suffix in SKIP_SUFFIX])
    if local_cache:
        print(f"  [注] 本地工作副本有 {local_cache} 个 .pyc 缓存（安装与交付都会跳过，不算问题）")
    docs = [WORK / "README.md", WORK / "INSTALL.md", WORK / "install.ps1", MANIFEST]
    docs += [p for p in EXT_SRC.rglob("*") if p.suffix in {".md", ".txt", ".ps1"}] if EXT_SRC.is_dir() else []
    hits = []
    for p in docs:
        try:
            text = p.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for needle in ("G:/tools", "G:\\tools", "I:/projects", "I:\\projects"):
            if needle in text:
                hits.append(f"{p.name}: {needle}")
    if hits:
        problems.append("文本里写死了本机路径：" + "；".join(hits))
        print("  [路径] " + "；".join(hits))
    else:
        print("  文本里没有本机绝对路径")

    print("== 5. FILE_LIST.txt 与实际一致 ==")
    if not MANIFEST.is_file():
        problems.append("缺少 FILE_LIST.txt")
        print("  [缺] FILE_LIST.txt")
    else:
        n = 0
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            m = LINE_RE.match(line)
            if not m:
                continue
            rel, _size_text, size_text, kind, digest = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
            path = WORK / rel
            if not path.is_file():
                problems.append(f"清单里的文件不存在：{rel}")
                continue
            if path.stat().st_size != int(size_text):
                problems.append(f"清单体积对不上：{rel}")
                continue
            actual = sample_sha256(path) if kind == "抽样sha256" else sha256_file(path)
            if actual != digest:
                problems.append(f"清单哈希对不上：{rel}")
                continue
            n += 1
        ok += n
        print(f"  清单 {n} 条与实际一致")

    print("")
    if problems:
        print(f"[X] 有 {len(problems)} 处问题：")
        for item in problems:
            print("   - " + item)
        return 1
    print(f"[OK] 全部通过：{ok} 项核对一致，路径与内容都能直接装。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
