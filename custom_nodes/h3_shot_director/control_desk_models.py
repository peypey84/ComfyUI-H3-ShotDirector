"""总控台的模型信息查询。

这个模块只读，不加载任何权重。它把"这一趟到底会用哪个模型文件"
如实报给界面，让用户能手动确认、必要时手动切换生成路线。

报告内容来自内核的真实常量（``core.py`` / ``nodes.py``），
再结合磁盘上文件是否真实存在，避免界面显示与实际加载不一致。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

from .core import (
    H3_FL2VA_INT8_MODEL,
    H3_INT8_MODEL,
    H3_INT8_MODEL_ALIASES,
)


#: 语言核心 / 视觉核心 / 声音核心。这些名字与 ``nodes.py`` 里的加载器常量一致。
LANGUAGE_CORE = "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
VISION_CORE = "minimax_h3_video_vae_fp16.safetensors"
AUDIO_CORE = "minimax_h3_audio_vae_fp32.safetensors"

#: 两条 Turbo 路线各自的 LoRA。
TURBO_LORAS = {
    "fl2va_turbo_8": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
    "ref2va_turbo_4": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
}

#: 界面上显示的生成路线清单（与内核 ``_INFERENCE_PROFILES`` 对齐）。
MODEL_ROUTES = [
    {
        "id": "standard",
        "label": "标准 H3（INT8 ConvRot）",
        "modes": ["T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"],
        "steps": None,
        "lora": "",
    },
    {
        "id": "fl2va_turbo_8",
        "label": "FL2VA 8步 Turbo",
        "modes": ["T2VA", "I2VA", "FL2VA", "L2VA"],
        "steps": 8,
        "lora": TURBO_LORAS["fl2va_turbo_8"],
    },
    {
        "id": "ref2va_turbo_4",
        "label": "Ref2VA 4步 Turbo",
        "modes": ["Ref2VA"],
        "steps": 4,
        "lora": TURBO_LORAS["ref2va_turbo_4"],
    },
]

MODE_LABELS = {
    "T2VA": "文生",
    "I2VA": "首帧",
    "FL2VA": "首尾帧",
    "L2VA": "尾帧",
    "Ref2VA": "多参",
}

#: 四个可手动点名的模型组件：角色 → ComfyUI 模型目录。
#: 主模型按家族分成两个（多参 / 其余四模式），再加三个共用核心，
#: Turbo 加速权重也按家族分成两个（ref2va / fl2va）。
MODEL_COMPONENTS = {
    "main_ref2va": "diffusion_models",
    "main_fl2va": "diffusion_models",
    "language": "text_encoders",
    "vision": "vae",
    "audio": "vae",
    "lora_ref2va": "loras",
    "lora_fl2va": "loras",
    # 二采可选组件：潜空间放大权重 / 二采 UNET / 二采 LoRA。
    "latent_upscale": "latent_upscale_models",
    "refine_model": "diffusion_models",
    "refine_lora": "loras",
}

#: 组件的中文名（界面上直接用）。
COMPONENT_LABELS = {
    "main_ref2va": "多参主模型（Ref2VA）",
    "main_fl2va": "主模型（文生/首帧/首尾帧/尾帧）",
    "language": "语言核心",
    "vision": "视觉核心（视频VAE）",
    "audio": "声音核心（音频VAE）",
    "lora_ref2va": "Turbo 加速权重（多参 ref2va）",
    "lora_fl2va": "Turbo 加速权重（文生/首帧/首尾帧/尾帧 fl2va）",
    "latent_upscale": "潜空间放大权重（二采）",
    "refine_model": "二采 UNET（精修）",
    "refine_lora": "二采 LoRA（精修）",
}

#: 每个组件的内核默认权重（与内核写死的默认一致）。
#: ``main`` 有两个家族：多参用 INT8 ConvRot，其余四模式用 FL2VA INT8。
COMPONENT_DEFAULTS = {
    "main_ref2va": H3_INT8_MODEL,
    "main_fl2va": H3_FL2VA_INT8_MODEL,
    "language": LANGUAGE_CORE,
    "vision": VISION_CORE,
    "audio": AUDIO_CORE,
    "lora_ref2va": "",
    "lora_fl2va": "",
    "latent_upscale": "minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors",
    "refine_model": "",
    "refine_lora": "",
}

#: 标注「内核默认」用的清单：直接由上面的默认常量派生，不是手写的一份名单。
COMPONENT_RECOMMENDED = {
    component: ((default,) if default else ())
    for component, default in COMPONENT_DEFAULTS.items()
}

#: Turbo 权重按**家族**判定兼容：多参只认 ref2v 家族；其余四模式认 fl2va 家族，
#: 以及「看不出家族」的通用 Turbo 权重（老规矩：这类归 fl2va 桶）。
#:
#: 为什么不能只看「minimax_h3」：两个家族的 Turbo 权重都躺在 models/loras 里，
#: 用宽松关键字会让**多参的下拉里排出 fl2va 那份**——选中后按家族分流，
#: 多参镜就会报「所选 Turbo 权重不支持本镜的多参模式」。
LORA_FAMILY_BY_COMPONENT = {
    "lora_ref2va": ("ref2va",),
    "lora_fl2va": ("fl2va", ""),
}

#: 判定「是不是 H3 组件」的文件名关键字。
COMPONENT_COMPATIBILITY = {
    "main_ref2va": ("minimax_h3_ref2va",),
    "main_fl2va": ("minimax_h3_fl2va",),
    "language": ("minimax_h3", "qwen3vl"),
    "vision": ("minimax_h3_video_vae",),
    "audio": ("minimax_h3_audio_vae",),
    "lora_ref2va": ("minimax_h3", "ref2v"),
    "lora_fl2va": ("minimax_h3", "fl2v"),
    "latent_upscale": ("minimax_h3_latent_upscaler", "latent_upscale", "3d_conv"),
    "refine_model": ("minimax_h3",),
    "refine_lora": ("minimax_h3",),
}

#: Turbo 权重文件名里的步数上限，例如 ``..._turbo_4step_...`` → 4。
TURBO_STEP_PATTERN = re.compile(r"(\d+)\s*step", re.IGNORECASE)

#: 扫目录时只认这些后缀。
MODEL_EXTENSIONS = (".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".sft")


def _model_root() -> Path:
    """返回 models 根目录。"""

    try:
        import folder_paths

        return Path(folder_paths.models_dir)
    except Exception:  # pragma: no cover - 非 ComfyUI 环境下的兜底
        return Path("models")


def _model_directory() -> Path:
    """返回 diffusion_models 目录（与 ComfyUI 的模型存放规则一致）。"""

    base = _model_root()
    for candidate in (base / "diffusion_models", base / "unet", base):
        if candidate.is_dir():
            return candidate
    return base / "diffusion_models"


def _lora_directory() -> Path:
    return _model_root() / "loras"


def _folder_bases(folder_name: str) -> list[Path]:
    """返回 ComfyUI 认为的某个模型目录位置（可能有多处）。"""

    bases: list[Path] = []
    try:
        import folder_paths

        bases.extend(Path(str(item)) for item in folder_paths.get_folder_paths(folder_name))
    except Exception:  # pragma: no cover - 非 ComfyUI 环境下的兜底
        pass
    local = _model_root() / folder_name
    if local.is_dir() and local not in bases:
        bases.append(local)
    return bases


def _folder_candidates(folder_name: str) -> list[dict[str, Any]]:
    """列出某个 ComfyUI 模型目录下的全部权重文件。"""

    relatives: list[str] = []
    try:
        import folder_paths

        relatives = [str(item) for item in folder_paths.get_filename_list(folder_name)]
    except Exception:  # pragma: no cover - 非 ComfyUI 环境下的兜底
        relatives = []

    if not relatives:
        for base in _folder_bases(folder_name):
            if not base.is_dir():
                continue
            for candidate in sorted(base.rglob("*")):
                if candidate.is_file() and candidate.suffix.lower() in MODEL_EXTENSIONS:
                    relatives.append(str(candidate.relative_to(base)))
            if relatives:
                break

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for relative in relatives:
        filename = Path(relative).name
        if filename in seen:
            continue
        seen.add(filename)

        full_path = ""
        size_bytes = 0
        try:
            import folder_paths

            resolved = folder_paths.get_full_path(folder_name, relative)
        except Exception:
            resolved = None
        if resolved:
            full_path = str(resolved)
        if not full_path:
            for base in _folder_bases(folder_name):
                candidate = base / relative
                if candidate.is_file():
                    full_path = str(candidate)
                    break
        if full_path:
            try:
                size_bytes = Path(full_path).stat().st_size
            except OSError:
                size_bytes = 0
        results.append(
            {
                "name": filename,
                "path": full_path,
                "size_gb": round(size_bytes / (1024**3), 2),
            }
        )
    return results


def _candidate_label(name: str, recommended: bool, compatible: bool) -> str:
    """给下拉项拼上人类可读的标注。

    标注是**自动识别**出来的，不是手工写在界面上的：
    「内核默认」＝文件名与内核默认常量一致；「非 H3 组件」＝文件名不匹配 H3 关键字。
    """

    if recommended:
        return f"{name}（内核默认）"
    if not compatible:
        return f"{name}（非 H3 组件）"
    return name


def turbo_step_cap(name: str) -> int:
    """Turbo 权重文件名的步数上限；不是 Turbo 权重时返回 0。"""

    match = TURBO_STEP_PATTERN.search(str(name or ""))
    return int(match.group(1)) if match else 0


def turbo_family(name: str) -> str:
    """Turbo 权重所属的模式家族：``ref2va`` / ``fl2va`` / 空。"""

    lowered = str(name or "").lower()
    if "ref2v" in lowered:
        return "ref2va"
    if "fl2v" in lowered:
        return "fl2va"
    return ""


def scan_model_folders() -> dict[str, Any]:
    """实扫 diffusion_models / text_encoders / vae / loras / latent_upscale_models，
    返回全部可点名组件（含二采可选组件）的候选。

    这是只读操作：只看文件名与大小，不加载任何权重。
    """

    folders: dict[str, Any] = {}
    for component, folder_name in MODEL_COMPONENTS.items():
        recommended_names = COMPONENT_RECOMMENDED.get(component) or ()
        keywords = COMPONENT_COMPATIBILITY.get(component) or ()
        default_name = COMPONENT_DEFAULTS.get(component) or ""

        items: list[dict[str, Any]] = []
        for candidate in _folder_candidates(folder_name):
            name = candidate["name"]
            lowered = name.lower()
            recommended = bool(default_name) and name == default_name
            is_lora = component.startswith("lora")
            family = turbo_family(name) if is_lora else ""
            if is_lora:
                # Turbo 权重按**家族**认：别家族的权重列出来也用不了，不能混进同一个下拉。
                compatible = family in LORA_FAMILY_BY_COMPONENT.get(component, ())
            else:
                compatible = any(keyword.lower() in lowered for keyword in keywords)
            cap = turbo_step_cap(name) if is_lora else 0
            if cap:
                label = f"{name}（{cap}步上限）" if compatible else f"{name}（{cap}步上限 · 非本家族）"
            else:
                label = _candidate_label(name, recommended, compatible)
            items.append(
                {
                    **candidate,
                    "recommended": recommended,
                    "compatible": compatible,
                    "label": label,
                    "step_cap": cap,
                    "family": family,
                }
            )
        items.sort(
            key=lambda item: (
                not item["recommended"],
                not item["compatible"],
                item["name"].lower(),
            )
        )
        folders[component] = {
            "component": component,
            "label": COMPONENT_LABELS.get(component, component),
            "folder": folder_name,
            "default": default_name,
            "recommended": list(recommended_names),
            "candidates": items,
        }

    return {
        "schema": "h3sd-h3/model-folders-v1.0",
        "folders": folders,
        "components": list(MODEL_COMPONENTS),
    }


def _describe(filename: str, directory: Path) -> dict[str, Any]:
    """描述一个模型文件：是否存在、多大、在哪里。

    ComfyUI 把权重分散在 diffusion_models / text_encoders / vae / loras 等目录，
    所以这里既看指定目录，也在 models 根下按文件名兜底找一层。
    """

    direct = directory / filename
    exists = direct.is_file()
    size_bytes = 0
    if exists:
        try:
            size_bytes = direct.stat().st_size
        except OSError:
            size_bytes = 0
    if not exists:
        root = _model_root()
        for child in root.rglob(filename) if root.is_dir() else []:
            try:
                size_bytes = child.stat().st_size
            except OSError:
                size_bytes = 0
            direct = child
            exists = True
            break
    return {
        "filename": filename,
        "exists": exists,
        "size_gb": round(size_bytes / (1024**3), 2),
        "path": str(direct) if exists else "",
    }


def _aliases_present(directory: Path, aliases: tuple[str, ...]) -> list[str]:
    return [name for name in aliases if (directory / name).is_file()]


#: 必需组件：主模型两个家族 ＋ 语言/视觉/声音核心。
#: Turbo 权重默认不挂，**不在**必需清单里（缺了不拦）。
REQUIRED_COMPONENTS = ("main_ref2va", "main_fl2va", "language", "vision", "audio")


def missing_required_components(
    selection: Mapping[str, Any] | None,
    mode: str = "Ref2VA",
) -> list[dict[str, Any]]:
    """必需组件里哪些**没选**、或者选了但文件不在磁盘上。

    没选的按内核默认权重补上——内核本来就是这么兜底的，
    所以这里查的是「这一趟真正会加载的那一份在不在磁盘上」。
    Turbo 权重默认不挂，缺了**不拦**。

    界面会在模型面板上标红并拦停提交；这里给后端建图前再兜一层，
    防的是「绕过界面直接调接口」。
    """

    chosen = dict(selection or {})
    missing: list[dict[str, Any]] = []
    for key in REQUIRED_COMPONENTS:
        label = COMPONENT_LABELS.get(key, key)
        filename = str(chosen.get(key) or "").strip() or str(
            COMPONENT_DEFAULTS.get(key) or ""
        )
        if not filename:
            missing.append({"key": key, "label": label, "filename": "", "reason": "未选择"})
            continue
        folder = MODEL_COMPONENTS.get(key, "")
        bases = _folder_bases(folder)
        directory = bases[0] if bases else _model_directory()
        if _describe(filename, directory).get("exists"):
            continue
        missing.append(
            {"key": key, "label": label, "filename": filename, "reason": "文件不在磁盘上"}
        )
    return missing


def describe_models(
    route: str = "standard",
    mode: str = "Ref2VA",
    selection: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """返回当前生成路线会用到的全部模型文件清单。

    ``selection`` 是用户在模型面板里手动点名的文件（主模型按家族分开、
    语言/视觉/声音核心、以及 Turbo 加速权重）。传进来之后，这里报出来的
    就是**运行时真正会加载的那一份**，用户可以逐条核对。
    """

    route_id = str(route or "standard")
    route_entry = next((item for item in MODEL_ROUTES if item["id"] == route_id), None)
    if route_entry is None:
        route_entry = MODEL_ROUTES[0]
        route_id = route_entry["id"]

    chosen = {str(key): str(value or "").strip() for key, value in (selection or {}).items()}
    model_dir = _model_directory()
    lora_dir = _lora_directory()
    family = "ref2va" if str(mode) == "Ref2VA" else "fl2va"
    main_default = H3_INT8_MODEL if family == "ref2va" else H3_FL2VA_INT8_MODEL
    main_key = "main_ref2va" if family == "ref2va" else "main_fl2va"
    main_model = chosen.get(main_key) or main_default
    language = chosen.get("language") or LANGUAGE_CORE
    vision = chosen.get("vision") or VISION_CORE
    audio = chosen.get("audio") or AUDIO_CORE
    # Turbo 权重按家族分开：镜头只会拿到自己家族的那一个。
    lora_key = "lora_ref2va" if family == "ref2va" else "lora_fl2va"
    lora = chosen.get(lora_key) or ""
    # 另一个家族的权重也要报出来：用户可能想同时挂两套。
    other_lora_key = "lora_fl2va" if family == "ref2va" else "lora_ref2va"
    other_lora = chosen.get(other_lora_key) or ""
    # 二采可选组件：只有用户显式点名时才写进 files，避免没装可选权重就拦停一采自检。
    latent_upscale = chosen.get("latent_upscale") or ""
    refine_model = chosen.get("refine_model") or ""
    refine_lora = chosen.get("refine_lora") or ""

    files: list[dict[str, Any]] = [
        {
            "role": "生成主模型",
            "family": family,
            "source": "用户选择" if chosen.get(main_key) else "内核默认",
            **_describe(main_model, model_dir),
        },
        {"role": "语言核心", "source": "用户选择" if chosen.get("language") else "内核默认", **_describe(language, model_dir)},
        {"role": "视觉核心（视频VAE）", "source": "用户选择" if chosen.get("vision") else "内核默认", **_describe(vision, model_dir)},
        {"role": "声音核心（音频VAE）", "source": "用户选择" if chosen.get("audio") else "内核默认", **_describe(audio, model_dir)},
    ]
    if lora:
        files.append(
            {
                "role": "Turbo 加速权重",
                "source": "用户选择",
                "step_cap": turbo_step_cap(lora),
                "family": turbo_family(lora),
                **_describe(lora, lora_dir),
            }
        )
    if other_lora:
        files.append(
            {
                "role": "Turbo 加速权重（另一家族，本镜不挂）",
                "source": "用户选择",
                "step_cap": turbo_step_cap(other_lora),
                "family": turbo_family(other_lora),
                **_describe(other_lora, lora_dir),
            }
        )
    if latent_upscale:
        latent_bases = _folder_bases("latent_upscale_models")
        latent_dir = latent_bases[0] if latent_bases else _model_root() / "latent_upscale_models"
        files.append(
            {
                "role": "潜空间放大权重（二采）",
                "source": "用户选择",
                **_describe(latent_upscale, latent_dir),
            }
        )
    if refine_model:
        files.append(
            {
                "role": "二采 UNET（精修）",
                "source": "用户选择",
                **_describe(refine_model, model_dir),
            }
        )
    if refine_lora:
        files.append(
            {
                "role": "二采 LoRA（精修）",
                "source": "用户选择",
                **_describe(refine_lora, lora_dir),
            }
        )

    missing = [item["filename"] for item in files if not item["exists"]]
    fp8_aliases = _aliases_present(
        model_dir,
        ("minimax_h3_ref2va_pruned_fp8_scaled.safetensors",),
    )

    return {
        "schema": "h3sd-h3/model-info-v1.0",
        "route": route_id,
        "route_label": route_entry["label"],
        "route_modes": route_entry["modes"],
        "route_steps": route_entry["steps"],
        "mode": str(mode),
        "mode_label": MODE_LABELS.get(str(mode), str(mode)),
        "model_family": family,
        "model_directory": str(model_dir),
        "lora_directory": str(lora_dir),
        "selection": chosen,
        "second_pass_models": {
            "latent_upscale": latent_upscale,
            "refine_model": refine_model,
            "refine_lora": refine_lora,
        },
        "turbo_lora": lora,
        "turbo_lora_key": lora_key,
        "turbo_step_cap": turbo_step_cap(lora),
        "files": files,
        "missing": missing,
        "fp8_available": fp8_aliases,
        "int8_aliases": list(H3_INT8_MODEL_ALIASES),
        "folders": scan_model_folders()["folders"],
        "note": (
            "内核固定使用 INT8 ConvRot，不会自动换成 FP8；"
            "显存不够时只会触发卸载策略与告警。"
        ),
    }


def model_routes() -> list[dict[str, Any]]:
    """返回界面上可手动选择的生成路线清单。"""

    return [
        {
            **item,
            "mode_labels": [MODE_LABELS.get(mode, mode) for mode in item["modes"]],
        }
        for item in MODEL_ROUTES
    ]


__all__ = [
    "AUDIO_CORE",
    "COMPONENT_COMPATIBILITY",
    "COMPONENT_DEFAULTS",
    "COMPONENT_LABELS",
    "COMPONENT_RECOMMENDED",
    "LANGUAGE_CORE",
    "MODEL_COMPONENTS",
    "MODEL_ROUTES",
    "MODE_LABELS",
    "TURBO_LORAS",
    "VISION_CORE",
    "describe_models",
    "model_routes",
    "scan_model_folders",
]
