"""MiniMax H3 二采执行核心（放大 + 同分辨率精修）。

本模块把参考工作流 ``comfyui_minimaxh3_director``（Apache-2.0，AIMixer）的
三件事以纯函数方式接进镜导台，不依赖 DirectorPlan / Director HTTP / DOMWidget：

1. 24 通道 H3 潜在空间 3D 放大（``LatentResizer3D`` + ``upscale_h3_video_latent``，
   架构与权重归一化常量移植自 ``director/h3_latent_upscale.py``，仅放大 H×W，T 不变）；
2. 放大后条件重写（``resize_positive_spatial``，移植自 ``director/selflift/cond.py``，
   避免 ``patchify row mismatch``），并用已有 ``vendor/minimax_motion_context`` 重钉关键帧；
3. 二采采样：严格按「二采前显存清理 → 加载二采模型/可选 LoRA → SigmaShift(12,3)
   → BasicScheduler(denoise) → KSamplerSelect + RandomNoise + BasicGuider
   → SamplerCustomAdvanced」顺序执行，逐阶段回调供前端进度条显示。

脱机逻辑测试不装 torch：torch/comfy 全部在函数内部按需导入。
"""

from __future__ import annotations

import glob
import inspect
import json
import logging
import math
import os
import re
from typing import Any, Callable, Mapping

log = logging.getLogger("h3_shot_director.second_pass")

LATENT_UPSCALE_FOLDER = "latent_upscale_models"
MISSING_MODEL_LABEL = "(将 3D 权重放入 models/latent_upscale_models)"
H3_LATENT_UPSCALER_HINTS = ("3d", "h3", "minimax", "lms")

# Per-channel mean/std from LBH-123-AI H3 latent-upscaler training
# (Apache-2.0, director/h3_latent_upscale.py:36-51).
LATENTS_MEAN = [
    0.858090341091156, -0.9606591463088989, 1.0661640167236328, -0.5090325474739075,
    -0.2727581858634949, -1.3675414323806763, -0.2553254961967468, -0.26907554268836975,
    -0.5376840829849243, -0.0464097298681736, 0.6657370328903198, 0.19690127670764923,
    -0.5460608005523682, -0.4035342037677765, -0.23683024942874908, 0.25928452610969543,
    -0.30133944749832153, 0.211341992020607, -1.1206848621368408, 0.3581933379173279,
    -0.04225143790245056, 0.2604829967021942, 0.22864092886447906, 0.7056031823158264,
]
LATENTS_STD = [
    1.2223774194717407, 1.2767263650894165, 1.6831774711608887, 1.7549455165863037,
    1.5636216402053832, 2.194143533706665, 0.9653137922286987, 1.0569885969161987,
    0.841948926448822, 0.7729952931404114, 1.8955937623977661, 0.946841835975647,
    0.7996809482574463, 0.44988900423049927, 0.7197399735450743, 0.6936293244361877,
    2.961095094680786, 2.7694199085235596, 3.0496184825897217, 2.1088054180145264,
    3.276226282119751, 3.1627357006073, 2.2816812992095947, 2.6127843856811523,
]

SECOND_PASS_MODES = ("off", "refine", "upscale", "latent_upscale")
_MODE_ALIASES = {
    "": "off",
    "关闭": "off",
    "不二采": "off",
    "精修": "refine",
    "同分辨率精修": "refine",
    "放大并二采": "upscale",
    "放大精修": "upscale",
    "仅放大": "latent_upscale",
    "仅放大不二采": "latent_upscale",
}
_MODEL_CACHE: dict[str, Any] = {}
_NET_CLASSES: dict[str, Any] | None = None


def normalise_second_pass_mode(value: Any, default: str = "off") -> str:
    """把中文下拉档位或英文枚举归一到四档；未知值回默认。"""
    text = str(value or "").strip()
    if not text:
        return default
    if text in SECOND_PASS_MODES:
        return text
    return _MODE_ALIASES.get(text, default)


def resolve_second_pass_mode(shot: dict, globals_block: dict) -> str:
    """逐镜覆盖优先，空/None 表示跟随全局。"""
    production = shot.get("production") or {} if isinstance(shot, dict) else {}
    own = production.get("second_pass_mode")
    if own is None or str(own).strip() == "":
        return normalise_second_pass_mode((globals_block or {}).get("second_pass_mode"))
    return normalise_second_pass_mode(own, "off")


def target_canvas_from_megapixels(
    width: int, height: int, megapixels: float = 2.0
) -> tuple[int, int]:
    """按目标百万像素等比放大，再分别向上对齐 32 网格。

    例：864×480 + 2.0 → scale=sqrt(2*1024²/(864*480))≈2.257
    → ceil(864*2.257/32)*32=1952、ceil(480*2.257/32)*32=1088。
    与 ``control_desk_state.resolve_shot_config`` 的公式严格一致。
    """
    w, h = max(32, int(width or 0)), max(32, int(height or 0))
    mp = max(0.25, float(megapixels or 1.0))
    scale = math.sqrt(mp * 1024 * 1024 / float(w * h))
    return (
        max(32, int(math.ceil(w * scale / 32.0) * 32)),
        max(32, int(math.ceil(h * scale / 32.0) * 32)),
    )


def resolve_second_pass_options(config: dict) -> dict:
    """把 state / effective_second_pass 归一成执行核心可直接使用的一份配置。"""
    raw = config.get("second_pass") or config.get("effective_second_pass")
    if not isinstance(raw, dict):
        # 也接受 effective_second_pass 那种「扁平」字典（字段直接在顶层）。
        raw = config if any(
            key in config for key in ("megapixels", "denoise", "upscale_method", "steps")
        ) else {}
    mode = normalise_second_pass_mode(
        config.get("mode") or config.get("second_pass_mode"), "off"
    )

    def _num(key: str, default: float, low: float, high: float) -> float:
        try:
            value = float(raw.get(key, default))
        except (TypeError, ValueError):
            return float(default)
        return min(high, max(low, value))

    def _int(key: str, default: int, low: int, high: int) -> int:
        return int(_num(key, default, low, high))

    def _bool(key: str, default: bool) -> bool:
        value = raw.get(key, default)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "on", "是", "开")
        return bool(value)

    return {
        "mode": mode,
        "megapixels": _num("megapixels", 2.0, 1.0, 4.0),
        "upscale_method": str(raw.get("upscale_method") or "h3_latent").strip(),
        "latent_upscale_model": str(raw.get("latent_upscale_model") or "").strip(),
        "upscale_model": str(raw.get("upscale_model") or "").strip(),
        "sampler": str(raw.get("sampler") or "euler").strip(),
        "scheduler": str(raw.get("scheduler") or "beta").strip(),
        "steps": _int("steps", 3, 1, 12),
        "denoise": _num("denoise", 0.20, 0.01, 1.0),
        "passes": _int("passes", 1, 1, 4),
        "seed_mode": str(raw.get("seed_mode") or "inherit").strip(),
        "seed": _int("seed", 0, -1, 2147483647),
        "skip_fl2v": _bool("skip_fl2v", True),
        "keep_loaded": _bool("keep_loaded", False),
        "enable_latent_chunking": _bool("enable_latent_chunking", False),
        "enable_tiling": _bool("enable_tiling", False),
        "tile_count": _int("tile_count", 2, 1, 8),
        "tile_overlap": _int("tile_overlap", 128, 0, 512),
        "model": str(raw.get("model") or "").strip(),
        "lora": str(raw.get("lora") or "").strip(),
        "target_width": int(config.get("target_width") or 0),
        "target_height": int(config.get("target_height") or 0),
    }


def pass_seed(base_seed: int, seed_mode: str, cfg_seed: int, pass_index: int) -> int:
    """二采噪声种子：继承一采 / 逐遍递增 / 独立指定。"""
    mode = str(seed_mode or "inherit")
    if mode == "independent":
        return int(cfg_seed or 0) + int(pass_index)
    if mode == "offset":
        return int(base_seed or 0) + 1 + int(pass_index)
    return int(base_seed or 0)


def emit_phase(
    on_phase: Callable[[str, Any], None] | None,
    phase: str,
    label: str,
    value: Any = None,
) -> None:
    if on_phase is not None:
        try:
            on_phase(phase, label, value)
        except Exception as exc:  # noqa: BLE001 - 进度回调失败不该中断生成
            log.debug("second pass phase callback failed: %s", exc)


def emit_progress(
    on_progress: Callable[[str, int, int], None] | None,
    phase: str,
    value: int,
    max_value: int,
) -> None:
    if on_progress is not None:
        try:
            on_progress(phase, int(value), int(max_value))
        except Exception as exc:  # noqa: BLE001
            log.debug("second pass progress callback failed: %s", exc)


# --------------------------------------------------------------------------- #
# 3D latent upscaler（移植自 Apache-2.0 director/h3_latent_upscale.py）
# --------------------------------------------------------------------------- #

def _net_classes() -> dict[str, Any]:
    global _NET_CLASSES
    if _NET_CLASSES is not None:
        return _NET_CLASSES
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    def _normalization(channels: int) -> nn.GroupNorm:
        return nn.GroupNorm(32, channels)

    def _zero_module(module: nn.Module) -> nn.Module:
        for param in module.parameters():
            param.detach().zero_()
        return module

    class ResBlockEmb3D(nn.Module):
        def __init__(self, channels, emb_channels, dropout=0, out_channels=None):
            super().__init__()
            self.out_channels = out_channels or channels
            self.in_layers = nn.Sequential(
                _normalization(channels),
                nn.SiLU(),
                nn.Conv3d(channels, self.out_channels, 3, padding=1),
            )
            self.emb_layers = nn.Sequential(
                nn.SiLU(),
                nn.Linear(emb_channels, 2 * self.out_channels),
            )
            self.out_norm = _normalization(self.out_channels)
            self.out_layers = nn.Sequential(
                nn.SiLU(),
                nn.Dropout(p=dropout),
                _zero_module(nn.Conv3d(self.out_channels, self.out_channels, 3, padding=1)),
            )
            self.skip = (
                nn.Conv3d(channels, self.out_channels, 1)
                if self.out_channels != channels
                else nn.Identity()
            )

        def forward(self, x, emb):
            h = self.in_layers(x)
            emb_out = self.emb_layers(emb).type(h.dtype)
            while emb_out.ndim < h.ndim:
                emb_out = emb_out[..., None]
            scale, shift = torch.chunk(emb_out, 2, dim=1)
            h = self.out_norm(h) * (1 + scale) + shift
            h = self.out_layers(h)
            return self.skip(x) + h

    class TemporalConv(nn.Module):
        def __init__(self, channels, kernel_size=5):
            super().__init__()
            padding = kernel_size // 2
            self.norm = _normalization(channels)
            self.dwconv = nn.Conv3d(
                channels,
                channels,
                kernel_size=(kernel_size, 1, 1),
                padding=(padding, 0, 0),
                groups=channels,
            )
            self.pwconv = nn.Conv3d(channels, channels, kernel_size=1)
            nn.init.zeros_(self.pwconv.weight)
            nn.init.zeros_(self.pwconv.bias)

        def forward(self, x):
            h = self.norm(x)
            h = F.silu(h)
            h = self.dwconv(h)
            h = self.pwconv(h)
            return x + h

    class LatentResizer3D(nn.Module):
        def __init__(
            self,
            in_channels=24,
            in_blocks=12,
            out_blocks=12,
            channels=512,
            dropout=0.1,
            temporal_every=2,
            temporal_kernel=5,
        ):
            super().__init__()
            self.conv_in = nn.Conv3d(in_channels, channels, 3, padding=1)
            embed_dim = 64
            self.embed = nn.Sequential(
                nn.Linear(1, embed_dim),
                nn.SiLU(),
                nn.Linear(embed_dim, embed_dim),
            )
            self.in_blocks = nn.ModuleList()
            for b in range(in_blocks):
                self.in_blocks.append(ResBlockEmb3D(channels, embed_dim, dropout))
                if temporal_every > 0 and b % temporal_every == 0:
                    self.in_blocks.append(TemporalConv(channels, temporal_kernel))
            self.out_blocks = nn.ModuleList()
            for b in range(out_blocks):
                self.out_blocks.append(ResBlockEmb3D(channels, embed_dim, dropout))
                if temporal_every > 0 and b % temporal_every == 0:
                    self.out_blocks.append(TemporalConv(channels, temporal_kernel))
            self.norm_out = _normalization(channels)
            self.conv_out = nn.Conv3d(channels, in_channels, 3, padding=1)

        def _temporal_kernel(self) -> int:
            for block in list(self.in_blocks) + list(self.out_blocks):
                if isinstance(block, TemporalConv):
                    return int(block.dwconv.weight.shape[2])
            return 5

        def forward(self, x, scale: float, target_size: tuple[int, int, int],
                    enable_chunking: bool = False):
            if tuple(target_size) == tuple(x.shape[-3:]):
                return x
            b, c, t = x.shape[0], x.shape[1], x.shape[2]
            chunk = 24
            overlap = self._temporal_kernel()
            if not enable_chunking or t <= chunk:
                return self._forward_seg(x, scale, target_size)
            log.info("H3 latent upscaler temporal chunking: T=%d chunk=%d overlap=%d",
                     t, chunk, overlap)
            size = (int(target_size[0]), int(target_size[1]), int(target_size[2]))
            x_padded = F.pad(x, (0, 0, 0, 0, overlap, overlap), mode="replicate")
            out_full = torch.zeros(b, c, t, size[-2], size[-1], device=x.device, dtype=x.dtype)
            weight_full = torch.zeros(1, 1, t, 1, 1, device=x.device, dtype=x.dtype)
            start = 0
            while start < t:
                seg_start = start
                seg_end = min(t, start + chunk)
                out_start = max(0, seg_start - overlap)
                out_end = min(t, seg_end + overlap)
                lo = max(0, out_start - overlap)
                hi = min(t + 2 * overlap, out_end + overlap)
                seg = x_padded[:, :, lo:hi]
                seg_out = self._forward_seg(seg, scale, (hi - lo, size[-2], size[-1]))
                s0 = (out_start + overlap) - lo
                n_valid = out_end - out_start
                valid_out = seg_out[:, :, s0:s0 + n_valid]
                weight = torch.ones(n_valid, device=x.device, dtype=x.dtype)
                if seg_start > out_start:
                    blend_len = seg_start - out_start
                    weight[:blend_len] = (
                        torch.arange(1, blend_len + 1, device=x.device, dtype=x.dtype)
                        / (blend_len + 1)
                    )
                if out_end > seg_end:
                    blend_len = out_end - seg_end
                    weight[-blend_len:] = (
                        torch.arange(blend_len, 0, -1, device=x.device, dtype=x.dtype)
                        / (blend_len + 1)
                    )
                w = weight.view(1, 1, n_valid, 1, 1)
                out_full[:, :, out_start:out_end] += valid_out * w
                weight_full[:, :, out_start:out_end] += w
                start += chunk
            return out_full / weight_full.clamp(min=1e-8)

        def _forward_seg(self, x, scale: float, target_size: tuple[int, int, int]):
            scale_emb = torch.tensor(
                [float(scale) - 1.0], dtype=x.dtype, device=x.device
            ).unsqueeze(0)
            emb = self.embed(scale_emb)
            x = self.conv_in(x)
            for block in self.in_blocks:
                x = block(x, emb.expand(x.shape[0], -1)) if isinstance(block, ResBlockEmb3D) else block(x)
            x = F.interpolate(x, size=target_size, mode="trilinear", align_corners=False)
            for block in self.out_blocks:
                x = block(x, emb.expand(x.shape[0], -1)) if isinstance(block, ResBlockEmb3D) else block(x)
            x = self.norm_out(x)
            x = F.silu(x)
            return self.conv_out(x)

    _NET_CLASSES = {"ResBlockEmb3D": ResBlockEmb3D, "TemporalConv": TemporalConv,
                    "LatentResizer3D": LatentResizer3D}
    return _NET_CLASSES


def ensure_latent_upscale_folder() -> str | None:
    try:
        import folder_paths

        if LATENT_UPSCALE_FOLDER not in folder_paths.folder_names_and_paths:
            folder_paths.add_model_folder_path(
                LATENT_UPSCALE_FOLDER,
                os.path.join(folder_paths.models_dir, LATENT_UPSCALE_FOLDER),
            )
        paths = folder_paths.get_folder_paths(LATENT_UPSCALE_FOLDER)
        return paths[0] if paths else None
    except Exception:  # noqa: BLE001
        return None


def list_h3_latent_upscale_models() -> list[str]:
    """给前端/模型扫描用的 3D latent 放大权重列表。"""
    root = ensure_latent_upscale_folder()
    names: list[str] = []
    if root:
        try:
            os.makedirs(root, exist_ok=True)
        except OSError:
            pass
        for ext in ("*.safetensors", "*.pth"):
            names.extend(os.path.basename(p) for p in glob.glob(os.path.join(root, ext)))
        try:
            import folder_paths

            names.extend(folder_paths.get_filename_list(LATENT_UPSCALE_FOLDER) or [])
        except Exception:  # noqa: BLE001
            pass
    out = sorted({n for n in names if n and not n.startswith("(")})
    preferred = [n for n in out if any(h in n.lower() for h in H3_LATENT_UPSCALER_HINTS)]
    return (
        sorted(preferred or out, key=lambda n: (0 if "3d" in n.lower() else 1, n.lower()))
        or [MISSING_MODEL_LABEL]
    )


def _norm_tensors(device, dtype):
    import torch

    mean = torch.tensor(LATENTS_MEAN, dtype=dtype, device=device).view(1, -1, 1, 1, 1)
    std = torch.tensor(LATENTS_STD, dtype=dtype, device=device).view(1, -1, 1, 1, 1)
    return mean, std


def _load_raw_sd(path: str) -> dict:
    import torch

    if path.endswith(".safetensors"):
        from safetensors.torch import load_file

        sd = load_file(path, device="cpu")
    else:
        sd = torch.load(path, map_location="cpu", weights_only=False)
        if isinstance(sd, dict) and "model" in sd:
            sd = sd["model"]
    out = {}
    for key, value in sd.items():
        if getattr(value, "dtype", None) == torch.float8_e4m3fn:
            value = value.to(torch.float16)
        out[key] = value
    return out


def _extract_upscaler_sd(sd: dict) -> dict:
    if any(k.startswith("upscaler.") for k in sd):
        return {k[len("upscaler."):]: v for k, v in sd.items() if k.startswith("upscaler.")}
    return sd


def _detect_arch(sd: dict) -> dict:
    cfg = {
        "in_channels": 24, "in_blocks": 12, "out_blocks": 12, "channels": 512,
        "dropout": 0.1, "temporal_every": 2, "temporal_kernel": 5,
    }
    if "conv_in.weight" in sd:
        cfg["in_channels"] = int(sd["conv_in.weight"].shape[1])
        cfg["channels"] = int(sd["conv_in.weight"].shape[0])
    in_ids, out_ids = set(), set()
    for key in sd:
        m = re.match(r"in_blocks\.(\d+)\.in_layers\.", key)
        if m:
            in_ids.add(int(m.group(1)))
        m = re.match(r"out_blocks\.(\d+)\.in_layers\.", key)
        if m:
            out_ids.add(int(m.group(1)))
    if in_ids:
        cfg["in_blocks"] = len(in_ids)
    if out_ids:
        cfg["out_blocks"] = len(out_ids)
    if any("dwconv.weight" in k for k in sd):
        for key, value in sd.items():
            if key.endswith("dwconv.weight"):
                cfg["temporal_kernel"] = int(value.shape[2])
                break
    else:
        cfg["temporal_every"] = 0
    return cfg


def _resolve_model_path(name: str) -> str:
    ensure_latent_upscale_folder()
    import folder_paths

    path = folder_paths.get_full_path(LATENT_UPSCALE_FOLDER, name)
    if path:
        return path
    root = ensure_latent_upscale_folder()
    if root:
        candidate = os.path.join(root, name)
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError(
        f"H3 latent upscaler weights not found: {name}. "
        f"Put the 3D safetensors in ComfyUI/models/{LATENT_UPSCALE_FOLDER}/"
    )


def load_h3_latent_upscaler(name: str, device, dtype):
    """CPU 常驻缓存 3D 放大网络，用完立刻移回 CPU，避免与 H3 DiT 抢显存。"""
    cache_key = f"{name}::{dtype}"
    cached = _MODEL_CACHE.get(cache_key)
    if cached is not None:
        return cached.to(device=device, dtype=dtype)
    path = _resolve_model_path(name)
    sd = _extract_upscaler_sd(_load_raw_sd(path))
    if "resizer.conv_in.weight" in sd and "conv_in.weight" not in sd:
        raise ValueError(
            f"{name} looks like the 2D checkpoint. Use 3D weights "
            "(minimax_h3_latent_upscaler_3d_*.safetensors)."
        )
    cfg = _detect_arch(sd)
    model = _net_classes()["LatentResizer3D"](**cfg)
    model.load_state_dict(sd, strict=True)
    model = model.to(device="cpu", dtype=dtype).eval()
    _MODEL_CACHE[cache_key] = model
    log.info("H3 latent upscaler loaded: %s (C=%d)", name, cfg["in_channels"])
    return model.to(device=device, dtype=dtype)


def _upscaler_accepts_chunking(model) -> bool:
    if hasattr(model, "_forward_seg"):
        return True
    try:
        params = inspect.signature(model.forward).parameters
    except (TypeError, ValueError):
        return False
    return "enable_chunking" in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )


def _forward_upscaler(model, x, *, scale: float, target_size: tuple[int, int, int],
                      enable_chunking: bool):
    kwargs = {"scale": scale, "target_size": target_size}
    if _upscaler_accepts_chunking(model):
        kwargs["enable_chunking"] = bool(enable_chunking)
    elif enable_chunking:
        log.warning("H3 latent upscaler %s has no enable_chunking; full forward.",
                    type(model).__name__)
    return model(x, **kwargs)


def _as_bcthw(samples):
    if samples.ndim == 5:
        return samples, "none"
    if samples.ndim == 4:
        return samples.unsqueeze(0), "batch"
    raise ValueError(f"H3 latent upscale expected 4D/5D video latent, got {tuple(samples.shape)}")


def _forward_continuation_split(model, x, *, scale: float, target_hw: tuple[int, int],
                                split: int, enable_chunking: bool):
    """Lift prefix/suffix apart so the 3D net does not smear the continuation seam."""
    import torch
    import torch.nn.functional as F

    dst_h, dst_w = int(target_hw[0]), int(target_hw[1])
    fn = getattr(model, "_temporal_kernel", None)
    halo = max(2, int(fn()) // 2 if callable(fn) else 5 // 2)
    split = int(split)
    prefix = x[:, :, :split]
    suffix = x[:, :, split:]
    prefix_len, suffix_len = int(prefix.shape[2]), int(suffix.shape[2])
    padded_prefix = F.pad(prefix, (0, 0, 0, 0, halo, halo), mode="replicate")
    lifted_prefix = _forward_upscaler(
        model, padded_prefix, scale=scale,
        target_size=(prefix_len + 2 * halo, dst_h, dst_w),
        enable_chunking=bool(enable_chunking),
    )[:, :, halo:halo + prefix_len]
    left = x[:, :, max(0, split - halo):split]
    if int(left.shape[2]) < halo:
        left = F.pad(left, (0, 0, 0, 0, halo - int(left.shape[2]), 0), mode="replicate")
    right = suffix[:, :, -1:].expand(-1, -1, halo, -1, -1)
    padded_suffix = torch.cat((left, suffix, right), dim=2)
    lifted_suffix = _forward_upscaler(
        model, padded_suffix, scale=scale,
        target_size=(suffix_len + 2 * halo, dst_h, dst_w),
        enable_chunking=bool(enable_chunking),
    )[:, :, halo:halo + suffix_len]
    return torch.cat((lifted_prefix, lifted_suffix), dim=2)


def upscale_h3_video_latent(
    video_latent: dict,
    *,
    target_width: int,
    target_height: int,
    source_width: int,
    source_height: int,
    model_name: str = "",
    model=None,
    enable_latent_chunking: bool = False,
    temporal_split: int = 0,
) -> dict:
    """Spatially upscale MiniMax H3 24-ch video latent to a pixel canvas (×16 VAE)."""
    import torch

    if model is None and (not model_name or str(model_name).startswith("(")):
        raise ValueError(
            "未选择 H3 latent 放大模型。请把 3D 权重放入 "
            f"ComfyUI/models/{LATENT_UPSCALE_FOLDER}/ 或在二采设置里选 latent_upscale_model。"
        )
    samples = video_latent.get("samples") if isinstance(video_latent, dict) else video_latent
    if not torch.is_tensor(samples):
        raise ValueError("H3 latent upscale needs a video latent tensor.")
    work, squeezed = _as_bcthw(samples)
    lat_h, lat_w = int(work.shape[-2]), int(work.shape[-1])
    src_h, src_w = max(1, int(source_height or 0)), max(1, int(source_width or 0))
    dst_h = max(1, int(round(int(target_height) / (src_h / float(lat_h)))))
    dst_w = max(1, int(round(int(target_width) / (src_w / float(lat_w)))))
    t_size = int(work.shape[2])
    if dst_h == lat_h and dst_w == lat_w:
        return video_latent if isinstance(video_latent, dict) else {"samples": samples}
    scale = max(float(int(target_width)) / src_w, float(int(target_height)) / src_h)
    if scale < 0.999:
        raise ValueError(
            f"H3 latent upscale is enlarge-only (got {src_w}×{src_h} → "
            f"{int(target_width)}×{int(target_height)})."
        )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    # Official 3D node defaults to fp32; bf16 GroupNorm can collapse to NaN.
    dtype = torch.float32
    if model is not None:
        net = model.model if hasattr(model, "model") and not hasattr(model, "conv_in") else model
        model = net.to(device=device, dtype=dtype).eval()
    else:
        model = load_h3_latent_upscaler(model_name, device, dtype)
    orig_dtype = work.dtype
    mean, std = _norm_tensors(device, dtype)
    x = (work.to(device=device, dtype=dtype) - mean) / std
    split = int(temporal_split or 0)
    try:
        with torch.no_grad():
            if 0 < split < t_size:
                out = _forward_continuation_split(
                    model, x, scale=scale, target_hw=(dst_h, dst_w),
                    split=split, enable_chunking=bool(enable_latent_chunking),
                )
            else:
                out = _forward_upscaler(
                    model, x, scale=scale, target_size=(t_size, dst_h, dst_w),
                    enable_chunking=bool(enable_latent_chunking),
                )
        out = (out * std + mean).to(device="cpu", dtype=orig_dtype).contiguous()
    finally:
        # Keep the 3D net off the GPU so MiniMaxH3 does not re-stage ~20GB.
        model.to("cpu")
        del x
        if device.type == "cuda":
            torch.cuda.empty_cache()
    if squeezed == "batch" and out.shape[0] == 1:
        out = out.squeeze(0)
    packed = dict(video_latent) if isinstance(video_latent, dict) else {}
    packed["samples"] = out
    packed.pop("noise_mask", None)
    log.info("H3 latent upscale: %s %d×%d → %d×%d (latent %dx%d → %dx%d, scale=%.2f)",
             model_name, src_w, src_h, int(target_width), int(target_height),
             lat_w, lat_h, dst_w, dst_h, scale)
    return packed


# --------------------------------------------------------------------------- #
# 条件重写（移植自 Apache-2.0 director/selflift/cond.py）
# --------------------------------------------------------------------------- #

def interpolate_video_5d(video, dst_h: int, dst_w: int, mode: str = "bilinear"):
    import torch
    import torch.nn.functional as F

    squeezed = False
    work = video
    if work.ndim == 4:
        work = work.unsqueeze(0)
        squeezed = True
    if work.ndim != 5:
        return video
    b, c, t, h, w = work.shape
    if int(h) == int(dst_h) and int(w) == int(dst_w):
        return video
    align = False if mode == "bilinear" else None
    kwargs = {"mode": mode, "align_corners": align} if mode == "bilinear" else {"mode": mode}
    flat = work.permute(0, 2, 1, 3, 4).reshape(b * t, c, h, w)
    out = F.interpolate(flat.float(), size=(int(dst_h), int(dst_w)), **kwargs)
    out = out.to(dtype=work.dtype).reshape(b, t, c, int(dst_h), int(dst_w)).permute(0, 2, 1, 3, 4)
    return out.squeeze(0).contiguous() if squeezed else out.contiguous()


def _spatial_match(tensor, src_h: int, src_w: int) -> bool:
    import torch

    return (
        torch.is_tensor(tensor)
        and tensor.ndim >= 4
        and int(tensor.shape[-2]) == int(src_h)
        and int(tensor.shape[-1]) == int(src_w)
    )


def _resize_maybe(tensor, src_h: int, src_w: int, dst_h: int, dst_w: int, mode: str):
    return interpolate_video_5d(tensor, dst_h, dst_w, mode) if _spatial_match(
        tensor, src_h, src_w
    ) else tensor


def _rebuild_layout(payload: dict, latent_t: int, tile_h: int, tile_w: int, audio_t: int):
    import copy as _copy
    from comfy.ldm.minimax.model import PackedLayout

    old = payload.get("layout")
    text_len = 0
    signature = getattr(old, "signature", None) if old is not None else None
    if signature:
        text_len = int(signature[0])
    elif old is not None and getattr(old, "segments", None):
        start, stop, kind = old.segments[0]
        if kind == "text":
            text_len = int(stop - start)
    kwargs: dict[str, Any] = {"keyframes": payload.get("keyframes"),
                              "refs": payload.get("refs")}
    try:
        params = inspect.signature(PackedLayout.__init__).parameters
        if "frame_count" in params or any(
            p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
        ):
            kwargs["frame_count"] = payload.get("frame_count")
    except (TypeError, ValueError):
        pass
    even_h, even_w = (int(tile_h) + 1) // 2 * 2, (int(tile_w) + 1) // 2 * 2
    args = (text_len, int(latent_t), even_h, even_w, int(audio_t))
    try:
        return _copy.deepcopy(PackedLayout(*args, **kwargs))
    except TypeError:
        kwargs.pop("frame_count", None)
        return _copy.deepcopy(PackedLayout(*args, **kwargs))


def _resize_payload(payload: dict, src_h: int, src_w: int, dst_h: int, dst_w: int,
                    mode: str) -> dict:
    import torch

    new_payload = dict(payload)
    keyframes = []
    for item in list(payload.get("keyframes") or []):
        copied = dict(item)
        lat = item.get("latent")
        if torch.is_tensor(lat):
            copied["latent"] = _resize_maybe(lat, src_h, src_w, dst_h, dst_w, mode)
        keyframes.append(copied)
    if keyframes:
        new_payload["keyframes"] = keyframes
    cond_video = payload.get("cond_video_latents")
    if cond_video:
        new_payload["cond_video_latents"] = [
            _resize_maybe(item, src_h, src_w, dst_h, dst_w, mode) for item in cond_video
        ]
    layout = payload.get("layout")
    latent_t = int(getattr(layout, "latent_t", 0) or 0)
    audio_t = int(getattr(layout, "audio_t", 0) or 0)
    sig = getattr(layout, "signature", None) if layout is not None else None
    if latent_t <= 0 and sig and len(sig) >= 5:
        latent_t, audio_t = int(sig[1]), (int(sig[4]) if audio_t <= 0 else audio_t)
    if latent_t <= 0:
        for kf in keyframes:
            lat = kf.get("latent")
            if torch.is_tensor(lat) and lat.ndim >= 3:
                latent_t = int(lat.shape[-3])
                break
    new_payload["layout"] = _rebuild_layout(new_payload, max(1, latent_t), dst_h, dst_w, audio_t)
    return new_payload


def _resize_shapes(shapes, src_h: int, src_w: int, dst_h: int, dst_w: int):
    if not shapes:
        return shapes
    out = []
    for shape in shapes:
        try:
            dims = list(shape)
        except TypeError:
            out.append(shape)
            continue
        if len(dims) >= 5 and int(dims[-2]) == int(src_h) and int(dims[-1]) == int(src_w):
            dims[-2], dims[-1] = int(dst_h), int(dst_w)
            out.append(tuple(dims))
        else:
            out.append(shape)
    return type(shapes)(out) if not isinstance(shapes, list) else out


def _resize_model_cond(cond, src_h: int, src_w: int, dst_h: int, dst_w: int, mode: str):
    import copy as _copy
    import torch

    payload = getattr(cond, "cond", None)
    if isinstance(payload, dict) and (
        payload.get("keyframes") is not None
        or payload.get("layout") is not None
        or payload.get("cond_video_latents") is not None
    ):
        cloned = _copy.copy(cond)
        cloned.cond = _resize_payload(payload, src_h, src_w, dst_h, dst_w, mode)
        return cloned
    if torch.is_tensor(payload) and _spatial_match(payload, src_h, src_w):
        cloned = _copy.copy(cond)
        cloned.cond = interpolate_video_5d(payload, dst_h, dst_w, mode)
        return cloned
    if isinstance(payload, (list, tuple)) and payload:
        first = payload[0]
        if isinstance(first, (list, tuple)) and len(first) >= 5:
            cloned = _copy.copy(cond)
            cloned.cond = _resize_shapes(payload, src_h, src_w, dst_h, dst_w)
            return cloned
    return cond


def resize_positive_spatial(positive, src_h: int, src_w: int, dst_h: int, dst_w: int,
                            mode: str = "bilinear"):
    """Clone cond and rewrite MiniMax payload / keyframes to ``dst`` latent H×W."""
    if int(src_h) == int(dst_h) and int(src_w) == int(dst_w):
        return positive
    cloned = []
    for item in positive or []:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            cloned.append(item)
            continue
        tensor, meta = item[0], item[1]
        if not isinstance(meta, dict):
            cloned.append(list(item) if isinstance(item, tuple) else item)
            continue
        new_meta = dict(meta)
        mconds = meta.get("model_conds")
        if isinstance(mconds, dict):
            new_mconds = dict(mconds)
            for key, cond in mconds.items():
                new_mconds[key] = _resize_model_cond(cond, src_h, src_w, dst_h, dst_w, mode)
            new_meta["model_conds"] = new_mconds
        kfs = meta.get("minimax_keyframes")
        if isinstance(kfs, list) and kfs:
            resized = []
            for kf in kfs:
                if not isinstance(kf, dict):
                    resized.append(kf)
                    continue
                copied = dict(kf)
                lat = kf.get("latent")
                if _spatial_match(lat, src_h, src_w):
                    copied["latent"] = interpolate_video_5d(lat, dst_h, dst_w, mode)
                resized.append(copied)
            new_meta["minimax_keyframes"] = resized
        cloned.append([tensor, new_meta])
    return cloned


# --------------------------------------------------------------------------- #
# 放大像素路径（lanczos / nvidia_rtx_vsr / 外部 upscale_model）
# --------------------------------------------------------------------------- #

def _split_av(latent: dict):
    from .vendor.minimax_motion_context.h3_motion_context import _streams_from_latent

    streams = list(_streams_from_latent(latent))
    return streams[0], streams[1] if len(streams) > 1 else None


def _join_av(video, audio, template: dict) -> dict:
    from .vendor.minimax_motion_context.h3_motion_context import _repack_av_streams

    streams = [video] + ([audio] if audio is not None else [])
    out = dict(template)
    out.pop("noise_mask", None)
    out["samples"] = _repack_av_streams(streams, template)
    return out


def _upscale_via_pixels(
    latent: dict, vae, *, target_width: int, target_height: int,
    method: str, upscale_model_name: str,
) -> dict:
    """解码 → 放大像素 → 重编码，保留音轨 latent。"""
    import torch
    import comfy.utils
    from nodes import VAEDecode, VAEEncode

    _video_lat, audio_lat = _split_av(latent)
    decoded = VAEDecode().decode(vae, latent)[0]
    frames = getattr(decoded, "moving_images", decoded)
    if torch.is_tensor(frames) and frames.ndim == 5:
        frames = frames[0]
    width, height = int(target_width), int(target_height)
    rgb = frames[..., :3]
    upscaled = None
    if method == "nvidia_rtx_vsr":
        try:
            import nvvfx

            quality = getattr(getattr(nvvfx, "effects", None), "QualityLevel", None)
            level = getattr(quality, "ULTRA", None) if quality is not None else None
            ctx = nvvfx.VideoSuperRes(level) if level is not None else nvvfx.VideoSuperRes()
            sr = ctx.__enter__()
            try:
                sr.output_width = max(8, round(width / 8) * 8)
                sr.output_height = max(8, round(height / 8) * 8)
                if hasattr(sr, "load"):
                    sr.load()
                frames_chw = rgb.movedim(-1, 1).contiguous()
                if frames_chw.device.type != "cuda":
                    frames_chw = frames_chw.cuda()
                out_frames = []
                for i in range(int(frames_chw.shape[0])):
                    dlpack_out = sr.run(frames_chw[i]).image
                    out_frames.append(torch.from_dlpack(dlpack_out).clone())
                upscaled = torch.stack(out_frames, dim=0).movedim(1, -1)
            finally:
                try:
                    ctx.__exit__(None, None, None)
                except Exception:
                    pass
        except ImportError as exc:
            raise ValueError(
                "nvidia_rtx_vsr 需要 nvidia-vfx（nvvfx）与兼容 NVIDIA GPU。"
            ) from exc
    if upscaled is None:
        upscaled = comfy.utils.common_upscale(
            rgb.movedim(-1, 1).float(), width, height, "lanczos", "disabled"
        ).movedim(1, -1).to(dtype=frames.dtype)
    if (int(upscaled.shape[1]), int(upscaled.shape[2])) != (height, width):
        upscaled = torch.nn.functional.interpolate(
            upscaled.movedim(-1, 1).float(),
            size=(height, width),
            mode="bicubic",
            align_corners=False,
        ).movedim(1, -1).to(dtype=frames.dtype)
    encoded = VAEEncode().encode(vae, upscaled)
    encoded_tensor = encoded[0] if isinstance(encoded, tuple) else encoded
    if isinstance(encoded_tensor, dict):
        encoded_tensor = encoded_tensor["samples"]
    return _join_av(encoded_tensor, audio_lat, latent)


# --------------------------------------------------------------------------- #
# 二采主入口
# --------------------------------------------------------------------------- #

def prepare_upscaled_conditioning(
    latent: dict,
    positive,
    *,
    source_width: int,
    source_height: int,
    cfg: dict,
    vae=None,
    pin_frames: int = 0,
    context_latent: dict | None = None,
    task_key: str = "",
    context_mode: str = "",
) -> tuple[dict, list[str]]:
    """按模式放大潜在空间并重写条件；返回 ``(latent, notes)``。"""
    mode = cfg["mode"]
    from .vendor.minimax_motion_context.h3_motion_context import (
        apply_motion_context,
        slice_av_prefix,
    )

    notes: list[str] = []
    if mode not in ("upscale", "latent_upscale"):
        return latent, notes

    target_width = int(cfg["target_width"] or 0)
    target_height = int(cfg["target_height"] or 0)
    if target_width <= 0 or target_height <= 0:
        target_width, target_height = target_canvas_from_megapixels(
            source_width, source_height, cfg["megapixels"]
        )

    method = cfg["upscale_method"]
    video_before, _audio_before = _split_av(latent)
    if video_before.ndim == 4:
        video_before = video_before.unsqueeze(0)
    before_h = int(video_before.shape[-2])
    before_w = int(video_before.shape[-1])
    if method == "h3_latent":
        name = cfg["latent_upscale_model"]
        if not name or name.startswith("("):
            candidates = list_h3_latent_upscale_models()
            name = "" if candidates == [MISSING_MODEL_LABEL] else candidates[0]
        video_after = upscale_h3_video_latent(
            {"samples": video_before},
            target_width=target_width,
            target_height=target_height,
            source_width=source_width,
            source_height=source_height,
            model_name=name,
            enable_latent_chunking=bool(cfg["enable_latent_chunking"]),
        )
        if isinstance(video_after, dict):
            video_after = video_after["samples"]
        latent = _join_av(video_after, _audio_before, latent)
        notes.append(f"h3_latent {name or 'auto'}")
    else:
        if vae is None:
            raise ValueError(f"{method} 放大需要 VAE 解码/编码。")
        latent = _upscale_via_pixels(
            latent, vae,
            target_width=target_width,
            target_height=target_height,
            method=method,
            upscale_model_name=cfg["upscale_model"],
        )
        notes.append(method)

    video_after, _audio_after = _split_av(latent)
    if video_after.ndim == 4:
        video_after = video_after.unsqueeze(0)
    after_h = int(video_after.shape[-2])
    after_w = int(video_after.shape[-1])
    positive = resize_positive_spatial(positive, before_h, before_w, after_h, after_w)
    notes.append(f"{target_width}×{target_height}")

    # 引导（guide）模式：关键帧钉在旧画布上，放大后必须重钉到新画布，
    # 否则会触发 patchify row mismatch 或接缝发虚。continue 模式没有
    # 引导关键帧（前缀直接写在潜空间里），不能重复注入。
    n = int(pin_frames or 0)
    if n > 0 and context_mode != "continue":
        try:
            pin_source = slice_av_prefix(latent, n)
            if _same_canvas(context_latent, latent):
                pin_source = context_latent
            positive, pinned, _ = apply_motion_context(
                positive, latent, vae=vae, context_length=n,
                context_latent=pin_source,
                context_frames=None,
                continue_audio=False,
                keep_existing_keyframes=True,
            )
            if pinned:
                notes.append(f"re-pin {pinned}f")
        except Exception as exc:  # noqa: BLE001
            log.warning("H3 upscale re-pin failed (%s); continuing with resized cond.", exc)
    return latent, notes


def _same_canvas(a: dict | None, b: dict | None) -> bool:
    try:
        if not isinstance(a, dict) or not isinstance(b, dict):
            return False
        sa, sb = a.get("samples"), b.get("samples")
        return (
            sa is not None and sb is not None
            and tuple(sa.shape[-2:]) == tuple(sb.shape[-2:])
        )
    except Exception:  # noqa: BLE001
        return False


def _unpack(output):
    """ComfyUI io.NodeOutput / tuple / 单值统一取第一个元素。"""
    if isinstance(output, tuple):
        return output[0]
    value = getattr(output, "value", None)
    if isinstance(value, (list, tuple)) and value:
        return value[0]
    if value is not None:
        return value
    if isinstance(output, (list,)) and output:
        return output[0]
    return output


def run_second_pass(
    latent: dict,
    positive,
    *,
    cfg: dict,
    vae,
    base_runtime,
    negative=None,
    base_seed: int = 0,
    shot_index: int = 0,
    prompt_id: str = "",
    node_id: str = "",
    source_width: int = 0,
    source_height: int = 0,
    pin_frames: int = 0,
    context_latent: dict | None = None,
    task_key: str = "",
    context_mode: str = "",
    on_phase: Callable[[str, str, Any], None] | None = None,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> tuple[dict, dict[str, Any]]:
    """执行一次二采。严格保证「放大与条件重写 → 卸载清理 → 加载模型 → 采样」。

    失败时返回一采原始 latent，不抛异常中断整条工作流；报告里写明失败原因。
    """
    from .control_desk_memory import cleanup_segment_vram
    from .h3_five_mode_nodes import _stage_load_main, _stage_load_vision

    mode = cfg["mode"]
    report: dict[str, Any] = {
        "mode": mode, "status": "skipped", "notes": [], "passes": 0,
        "steps": 0, "seed": int(base_seed or 0), "error": "",
    }
    if mode == "off":
        emit_phase(on_phase, "done", "二采已关闭")
        return latent, report

    work = latent
    try:
        # 像素放大（lanczos / nvidia_rtx_vsr）需要 VAE 解码与重编码；
        # h3_latent 走纯潜空间路径，不需要 VAE。
        vae_for_sp = vae
        if (
            mode in ("upscale", "latent_upscale")
            and cfg["upscale_method"] != "h3_latent"
            and vae_for_sp is None
        ):
            vae_for_sp, _vae_seconds = _stage_load_vision(base_runtime)

        # 1) 放大与条件重写（此时一采模型还挂着，但 3D 放大网络用完即回 CPU）
        upscaling = mode in ("upscale", "latent_upscale")
        if upscaling:
            emit_phase(on_phase, "upscale", "正在放大潜在空间", 0)
        work, notes = prepare_upscaled_conditioning(
            work, positive,
            source_width=source_width,
            source_height=source_height,
            cfg=cfg,
            vae=vae_for_sp,
            pin_frames=pin_frames,
            context_latent=context_latent,
            task_key=task_key,
            context_mode=context_mode,
        )
        report["notes"] = notes
        if upscaling:
            emit_phase(on_phase, "upscale", "放大完成", 1)

        if mode == "latent_upscale":
            report["status"] = "latent_upscale"
            emit_phase(on_phase, "done", "仅放大完成")
            return work, report

        # 2) 二采前显存清理：死槽驱逐 + 卸载一采 DiT/prefetch 队列 + soft_empty_cache
        cleanup_segment_vram("二采前", unload_models=not bool(cfg["keep_loaded"]))

        # 3) 加载二采模型/可选 LoRA（卸掉一采 Turbo LoRA，除非显式指定二采 LoRA）。
        #    _stage_load_main 已无条件挂 MiniMaxH3SigmaShift(12,3) 与 SageAttention，
        #    与一采完全同一套引擎，不重复应用。
        base_spec = dict((base_runtime or {}).get("spec") or {})
        refined_spec = dict(base_spec)
        refined_spec["main_model"] = cfg["model"] or base_spec.get("main_model", "")
        refined_spec["resolved_lora"] = cfg["lora"]
        refined_runtime = dict(base_runtime or {}, spec=refined_spec)
        model, _load_info, _timings = _stage_load_main(refined_runtime)

        from comfy_extras.nodes_custom_sampler import (
            BasicGuider, BasicScheduler, KSamplerSelect, RandomNoise, SamplerCustomAdvanced,
        )

        sigmas = _unpack(
            BasicScheduler.execute(model, cfg["scheduler"], int(cfg["steps"]), float(cfg["denoise"]))
        )
        sampler = _unpack(KSamplerSelect.execute(cfg["sampler"]))
        guider = _unpack(BasicGuider.execute(model, positive))

        total_steps = int(cfg["steps"]) * int(cfg["passes"])
        done_steps = 0
        emit_phase(on_phase, "refine", "正在二采精修", 0)
        emit_progress(on_progress, "refine", 0, total_steps)
        for pass_index in range(int(cfg["passes"])):
            seed = pass_seed(base_seed, cfg["seed_mode"], cfg["seed"], pass_index)
            noise = _unpack(RandomNoise.execute(seed))
            report["seed"] = seed
            wrapped_guider = _wrap_guider_progress(
                guider, on_progress, "refine", done_steps, total_steps
            )
            work = _unpack(
                SamplerCustomAdvanced.execute(noise, wrapped_guider, sampler, sigmas, work)
            )
            done_steps += int(cfg["steps"])
            emit_progress(on_progress, "refine", done_steps, total_steps)

        report["status"] = "ok"
        report["passes"] = int(cfg["passes"])
        report["steps"] = total_steps
        emit_phase(on_phase, "done", "二采完成")
        return work, report
    except Exception as exc:  # noqa: BLE001 - 二采失败退回一采，不让整轮崩掉
        log.warning("H3 二采失败（保留一采结果）：%s", exc)
        report["status"] = "failed"
        report["error"] = str(exc)
        emit_phase(on_phase, "done", "二采失败，保留一采")
        return latent, report


def _wrap_guider_progress(guider, on_progress, phase: str, offset: int, total: int):
    """给 BasicGuider.sample 注入 step callback，不修改 ComfyUI 全局采样器。"""
    if on_progress is None:
        return guider
    original = guider.sample

    def sample(noise, latent_image, sampler, sigmas, **kwargs):
        inner = kwargs.get("callback")

        def callback(step, x0, x, total_steps):
            emit_progress(on_progress, phase, offset + int(step) + 1, total)
            if inner is not None:
                inner(step, x0, x, total_steps)

        kwargs["callback"] = callback
        return original(noise, latent_image, sampler, sigmas, **kwargs)

    guider.sample = sample
    return guider


# --------------------------------------------------------------------------- #
# 生成器侧的纯逻辑（不依赖 torch/ComfyUI，可脱机单测）
# --------------------------------------------------------------------------- #

def parse_second_pass_payload(raw: Any) -> tuple[dict[str, Any], str]:
    """解析图节点传入的二采 JSON；空配置返回 ({}, "")，非法 JSON 返回错误说明。"""
    if isinstance(raw, Mapping):
        return dict(raw), ""
    text = str(raw or "").strip()
    if not text:
        return {}, ""
    try:
        data = json.loads(text)
    except Exception as exc:  # noqa: BLE001
        return {}, "二采配置不是合法 JSON：{0}".format(exc)
    if not isinstance(data, dict):
        return {}, "二采配置必须是 JSON 对象"
    return data, ""


def emit_h3sd_event(event: str, payload: Mapping[str, Any]) -> None:
    """向浏览器广播二采进度事件；脱离 ComfyUI 环境（单测）时静默跳过。"""
    try:
        from comfy_execution.utils import get_executing_context
        from server import PromptServer

        instance = getattr(PromptServer, "instance", None)
        if instance is None:
            return
        ctx = get_executing_context()
        detail = {
            "prompt_id": str(getattr(ctx, "prompt_id", "") or ""),
            "node_id": str(getattr(ctx, "node_id", "") or ""),
        }
        detail.update(payload)
        instance.send_sync(event, detail)
    except Exception as exc:  # noqa: BLE001 - 进度事件失败不能影响生成
        log.debug("H3SD 事件广播失败（%s）：%s", event, exc)


def continuity_output_latent(first_pass_film: Any, final_film: Any, second_pass_ran: bool) -> Any:
    """选择交给下一镜的音画潜空间。

    二采把画布放大后，下一镜的一采仍按基础画布跑；此时必须交还一采潜空间，
    否则下一镜画布对不上，段间引导会被整段跳过。同分辨率精修或未二采则交最终潜空间。
    """
    if (
        second_pass_ran
        and isinstance(first_pass_film, dict)
        and isinstance(final_film, dict)
    ):
        if not _same_canvas(first_pass_film, final_film):
            return first_pass_film
    return final_film


def run_shot_second_pass(
    *,
    runtime: Mapping[str, Any],
    mode: str,
    conditioning: Any,
    first_pass_film: Any,
    seed: int,
    width: int,
    height: int,
    context_state: Mapping[str, Any],
    second_pass: Any,
) -> tuple[Any, dict[str, Any]]:
    """一采之后的二采入口：解析配置、按 skip_fl2v 过滤并驱动进度事件。

    永不抛异常：任何失败都保留一采结果，原因写进 second_pass 报告。
    """
    payload, parse_error = parse_second_pass_payload(second_pass)
    report: dict[str, Any] = {
        "mode": "off", "status": "skipped", "notes": [], "passes": 0,
        "steps": 0, "seed": int(seed), "error": parse_error, "keep_loaded": False,
    }
    if parse_error or not payload:
        return first_pass_film, report
    try:
        cfg = resolve_second_pass_options({
            "mode": payload.get("mode", payload.get("second_pass_mode")),
            "second_pass": payload,
        })
        report["mode"] = cfg["mode"]
        if cfg["mode"] == "off":
            return first_pass_film, report
        if cfg["skip_fl2v"] and mode != "Ref2VA":
            report["status"] = "skipped_fl2va"
            report["notes"].append("skip_fl2v：非多参镜头跳过了二采")
            return first_pass_film, report
        shot_index = int(payload.get("shot_index") or 0)
        context_mode = str(context_state.get("context_mode") or "none")
        pin_frames = 0
        if context_mode != "continue" and bool(context_state.get("context_applied")):
            pin_frames = int(context_state.get("context_trim_frames") or 0)
        if context_mode == "continue" and bool(context_state.get("context_applied")):
            report["notes"].append("continue 模式：前缀保留在潜空间里，二采低去噪可能轻微改动接缝")

        def on_phase(phase: str, label: str, value: Any = None) -> None:
            if phase in ("upscale", "refine", "done"):
                emit_h3sd_event("h3sd_second_pass_stage", {
                    "shot_index": shot_index, "phase": phase, "label": str(label or ""),
                })

        def on_progress(phase: str, value: int, max_value: int) -> None:
            emit_h3sd_event("h3sd_second_pass_progress", {
                "shot_index": shot_index, "phase": str(phase or "refine"),
                "label": "正在二采精修", "value": int(value), "max": int(max_value),
            })

        film, sp_report = run_second_pass(
            first_pass_film,
            conditioning,
            cfg=cfg,
            vae=None,
            base_runtime=runtime,
            base_seed=int(seed),
            shot_index=shot_index,
            source_width=int(width),
            source_height=int(height),
            pin_frames=pin_frames,
            context_mode=context_mode,
            on_phase=on_phase,
            on_progress=on_progress,
        )
        if report["notes"]:
            sp_report["notes"] = list(report["notes"]) + list(sp_report.get("notes") or [])
        sp_report["keep_loaded"] = bool(cfg["keep_loaded"])
        return film, sp_report
    except Exception as exc:  # noqa: BLE001 - 二采失败保留一采
        log.warning("H3SD 二采入口异常，保留一采结果：%s", exc)
        report["status"] = "failed"
        report["error"] = str(exc)
        return first_pass_film, report


__all__ = [
    "SECOND_PASS_MODES", "LATENT_UPSCALE_FOLDER", "MISSING_MODEL_LABEL",
    "LATENTS_MEAN", "LATENTS_STD",
    "normalise_second_pass_mode", "resolve_second_pass_mode",
    "target_canvas_from_megapixels", "resolve_second_pass_options",
    "pass_seed", "list_h3_latent_upscale_models", "load_h3_latent_upscaler",
    "upscale_h3_video_latent", "interpolate_video_5d", "resize_positive_spatial",
    "prepare_upscaled_conditioning", "run_second_pass",
    "parse_second_pass_payload", "emit_h3sd_event", "continuity_output_latent",
    "run_shot_second_pass",
]
