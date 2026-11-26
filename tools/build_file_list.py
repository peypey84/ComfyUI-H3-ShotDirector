"""生成交付清单 FILE_LIST.txt（项目根目录）。

交付根**就是项目根本身**：custom_nodes/ + user/ + models/ 三组内容，
清单里的路径都是**相对 ComfyUI 根目录**的路径 —— 把这三组拷进 ComfyUI 根目录即可用。

用法：

    python tools/build_file_list.py              # 生成清单（权重用抽样哈希，快）
    python tools/build_file_list.py --full-hash  # 权重也算完整 SHA256（20 GB 一个，很慢）
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

#: 项目根目录：从本脚本所在位置往上两级就是（tools/ 的上一层）。
#: 不写死绝对路径，换台机器 clone 下来照样能跑。
WORK = Path(__file__).resolve().parent.parent
EXT_SRC = WORK / "custom_nodes" / "h3_shot_director"
WF_SRC = WORK / "user" / "default" / "workflows"
MODELS_SRC = WORK / "models"
OUT = WORK / "FILE_LIST.txt"

SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode"}
SKIP_SUFFIX = {".pyc", ".pyo"}

#: (相对 ComfyUI 根目录的路径, 是什么, 是否必需)
WEIGHTS = [
    ("models/diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors",
     "多参主模型 Ref2VA", True),
    ("models/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
     "主模型 文生/首帧/首尾帧/尾帧", True),
    ("models/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
     "语言核心（文字编码）", True),
    ("models/vae/minimax_h3_video_vae_fp16.safetensors",
     "视觉核心（视频 VAE）", True),
    ("models/vae/minimax_h3_audio_vae_fp32.safetensors",
     "声音核心（音频 VAE）", True),
    ("models/loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
     "Turbo 4 步（多参加速）", False),
    ("models/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
     "Turbo 8 步（其余四模式加速）", False),
]

CHUNK = 4 * 1024 * 1024


def read_release_version() -> str:
    """从扩展的 brand.py 里读发行版本号。

    版本号的**唯一来源**是 brand.py 里的 RELEASE_VERSION；
    打包脚本不自己写一份，免得两处漂移。读不到就退回 "0.0"。
    """
    try:
        text = (EXT_SRC / "brand.py").read_text(encoding="utf-8")
    except OSError:
        return "0.0"
    found = re.search(r'^RELEASE_VERSION\s*=\s*"([^"]+)"', text, re.M)
    return found.group(1) if found else "0.0"


RELEASE_VERSION = read_release_version()


def human(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size} B"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def sample_sha256(path: Path) -> str:
    """首尾各 4 MB 的哈希：大文件只抽样，但足以发现拷贝损坏。"""
    h = hashlib.sha256()
    size = path.stat().st_size
    with path.open("rb") as fh:
        h.update(fh.read(CHUNK))
        if size > CHUNK * 2:
            fh.seek(-CHUNK, 2)
            h.update(fh.read(CHUNK))
    return h.hexdigest()


def list_files(base: Path) -> list[Path]:
    """列出目录下的真实文件：跳过 __pycache__ / .pyc / .pyo。"""
    if not base.is_dir():
        return []
    out = []
    for src in sorted(base.rglob("*")):
        rel = src.relative_to(base)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if src.suffix in SKIP_SUFFIX:
            continue
        if src.is_file():
            out.append(src)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--full-hash", action="store_true",
                        help="权重也算完整 SHA256（20 GB 一个，很慢）")
    args = parser.parse_args()

    if not EXT_SRC.is_dir():
        print(f"[!] 找不到扩展目录：{EXT_SRC}")
        return 1

    lines: list[str] = []
    lines.append(f"H3镜导台 / ShotDirector · 交付清单 v{RELEASE_VERSION}")
    lines.append("")
    lines.append(f"发行版本：v{RELEASE_VERSION}（产品版本 5.0 管的是状态格式代数，与此无关）")
    lines.append("")
    lines.append("每一行的路径都是**相对 ComfyUI 根目录**的路径：")
    lines.append("把本目录下的 custom_nodes / user / models 三组内容原样拷进 ComfyUI 根目录，路径就落对了。")
    lines.append("格式：<相对路径>  <体积> (<字节> B)  sha256:<哈希>")
    lines.append("")
    lines.append("> 权重合计 62.7 GB，**不随仓库分发**（GitHub 单文件上限 100 MB）；")
    lines.append("> 权重那几行给的是首尾各 4 MB 的抽样哈希（标「抽样sha256」），用于核对拷贝是否损坏。")
    lines.append("")

    ext_files = list_files(EXT_SRC)
    ext_bytes = sum(f.stat().st_size for f in ext_files)
    lines.append("== 扩展（custom_nodes/h3_shot_director/）==")
    for src in ext_files:
        rel = src.relative_to(EXT_SRC).as_posix()
        size = src.stat().st_size
        digest = sha256_file(src)
        lines.append(f"  custom_nodes/h3_shot_director/{rel}  {human(size)} ({size} B)  sha256:{digest}")
    lines.append("")
    print(f"[OK] 扩展：{len(ext_files)} 个文件 / {human(ext_bytes)}")

    wf_files = list(WF_SRC.glob("*.json")) if WF_SRC.is_dir() else []
    wf_bytes = sum(f.stat().st_size for f in wf_files)
    lines.append("== 工作流（user/default/workflows/）==")
    for src in sorted(wf_files):
        size = src.stat().st_size
        digest = sha256_file(src)
        lines.append(f"  user/default/workflows/{src.name}  {human(size)} ({size} B)  sha256:{digest}")
    lines.append("")
    print(f"[OK] 工作流：{len(wf_files)} 个文件 / {human(wf_bytes)}")

    lines.append("== 模型 / 核心 / LoRA（models/）==")
    total_weight = 0
    for rel, role, required in WEIGHTS:
        src = WORK / rel
        if not src.is_file():
            print(f"[!] 本地没有这个权重：{rel}")
            lines.append(f"  {rel}  [本地缺失]  [{'必需' if required else '可选'}] {role}")
            continue
        size = src.stat().st_size
        total_weight += size
        digest = sha256_file(src) if args.full_hash else sample_sha256(src)
        tag = "sha256" if args.full_hash else "抽样sha256"
        flag = "必需" if required else "可选"
        lines.append(f"  {rel}  {human(size)} ({size} B)  {tag}:{digest}  [{flag}] {role}")
    print(f"[OK] 权重合计：{human(total_weight)}")
    lines.append("")
    lines.append(f"合计体积：{human(total_weight + ext_bytes + wf_bytes)}")
    lines.append("")
    lines.append("必需 = 缺了对应模式跑不了；可选 = Turbo 加速权重，不装也能跑（按自己设的步数走）。")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] 清单：{OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
