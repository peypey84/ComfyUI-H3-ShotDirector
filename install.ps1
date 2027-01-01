<#
    H3镜导台 / ShotDirector —— 一键安装脚本（唯一安装入口）

    用法：
        powershell -ExecutionPolicy Bypass -File ".\install.ps1"
        powershell -ExecutionPolicy Bypass -File ".\install.ps1" -ComfyRoot "D:/AI/ComfyUI"
        powershell -ExecutionPolicy Bypass -File ".\install.ps1" -SkipModels
        powershell -ExecutionPolicy Bypass -File ".\install.ps1" -ModelsPath "D:/AI/ComfyUI/models"
        powershell -ExecutionPolicy Bypass -File ".\install.ps1" -DryRun

    它做三件事：
        1. 把 custom_nodes/ 复制到 ComfyUI 的 custom_nodes/（跳过 __pycache__ 与 .pyc）
        2. 把 user/ 复制到 ComfyUI 的 user/（合并覆盖，**不动** ComfyUI 自己的文件）
        3. 把 models/ 复制到 ComfyUI 的 models/（目标已存在且大小相同就跳过，不重拷 62.7 GB）

    怎么找你的 ComfyUI 根目录（按顺序）：
        1. 命令行参数 -ComfyRoot
        2. 环境变量 COMFYUI_ROOT
        3. 从当前目录向上找
        4. 从脚本所在目录向上找
        5. 常见安装位置（用户目录、各盘根、各盘 tools/ 下面）

    自动识别时要求：custom_nodes 存在，且 main.py / comfy / comfy_extras 至少有一个。
    本交付根自己会被排除（它也有 custom_nodes，不能被当成 ComfyUI）。
    找不到就直接报错退出 —— 不会瞎猜一个路径往里装。

    权重（62.7 GB）不随仓库分发：没找到权重源时只告警并列出清单，
    扩展与工作流照常安装，退出码仍是 0。
#>
[CmdletBinding()]
param(
    [string]$ComfyRoot = "",
    [string]$ModelsPath = "",
    [switch]$SkipModels,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

#: 交付根 = 本脚本所在目录（custom_nodes / user / models 三组的源）
$packRoot = $PSScriptRoot

#: 需要安装的 7 份权重：相对 ComfyUI 根目录的路径 + 说明 + 是否必需
$weights = @(
    @{ rel = "models/diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors"; note = "多参主模型 Ref2VA"; required = $true },
    @{ rel = "models/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors"; note = "主模型 文生/首帧/首尾帧/尾帧"; required = $true },
    @{ rel = "models/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"; note = "语言核心（文字编码）"; required = $true },
    @{ rel = "models/vae/minimax_h3_video_vae_fp16.safetensors"; note = "视觉核心（视频 VAE）"; required = $true },
    @{ rel = "models/vae/minimax_h3_audio_vae_fp32.safetensors"; note = "声音核心（音频 VAE）"; required = $true },
    @{ rel = "models/loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors"; note = "Turbo 4 步（多参加速）"; required = $false },
    @{ rel = "models/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"; note = "Turbo 8 步（其余四模式加速）"; required = $false }
)

#: 二采可选权重（只做说明，不参与上面 $weights 的拷贝与计数，缺了不拦）：
#: 开启二采时自行放进 ComfyUI 对应目录即可，安装行为与旧版完全一致。
$secondPassOptionalWeights = @(
    @{ rel = "models/latent_upscale_models/minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors"; note = "二采潜空间放大默认权重（latent_upscale）" },
    @{ rel = "models/diffusion_models/二采_UNET_权重.safetensors"; note = "二采精修 UNET（refine_model，示例文件名）" },
    @{ rel = "models/loras/二采_LoRA_权重.safetensors"; note = "二采精修 LoRA（refine_lora，示例文件名）" }
)

#: 6 个工作流（落地自检用）
$workflowNames = @(
    "H3_镜导台.json",
    "H3_文生音视频_完整工作流.json",
    "H3_首帧音视频_完整工作流.json",
    "H3_首尾帧音视频_完整工作流.json",
    "H3_尾帧音视频_完整工作流.json",
    "H3_多参音视频_完整工作流.json"
)

function Write-Step { param([string]$Text) Write-Host ("==> " + $Text) -ForegroundColor Cyan }
function Write-Note { param([string]$Text) Write-Host ("    " + $Text) }
function Write-Warn { param([string]$Text) Write-Host ("[!] " + $Text) -ForegroundColor Yellow }
function Write-Err { param([string]$Text) Write-Host ("[X] " + $Text) -ForegroundColor Red }

# 看着像 ComfyUI 安装目录吗？要同时有 custom_nodes\ 和（main.py / comfy / comfy_extras 之一）。
function Test-ComfyRoot {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    try {
        if (-not (Test-Path -LiteralPath $Path -PathType Container)) { return $false }
        if (-not (Test-Path -LiteralPath (Join-Path $Path "custom_nodes") -PathType Container)) { return $false }
        foreach ($mark in @("main.py", "comfy", "comfy_extras")) {
            if (Test-Path -LiteralPath (Join-Path $Path $mark)) { return $true }
        }
    } catch {
        return $false
    }
    return $false
}

function Normalize-Path {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return "" }
    try {
        return (Resolve-Path -LiteralPath $Path).Path.TrimEnd('\').ToLowerInvariant()
    } catch {
        return $Path.TrimEnd('\').ToLowerInvariant()
    }
}

# 这个候选是不是本交付根自己？交付根也有 custom_nodes，绝不能被当成 ComfyUI。
function Test-PackRoot {
    param([string]$Path)
    $a = Normalize-Path $Path
    $b = Normalize-Path $packRoot
    if ($a -eq "" -or $b -eq "") { return $false }
    return ($a -eq $b)
}

function Find-Upward {
    param([string]$Start)
    $dir = $Start
    while ($dir) {
        if ((Test-ComfyRoot $dir) -and -not (Test-PackRoot $dir)) { return $dir }
        $parent = Split-Path -Parent $dir
        if ([string]::IsNullOrEmpty($parent) -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return ""
}

function Resolve-ComfyRoot {
    param([string]$Explicit)

    # 1) 显式指定：用户说了算，只要目录存在就用
    if ($Explicit) {
        if (-not (Test-Path -LiteralPath $Explicit -PathType Container)) {
            Write-Err ("指定的目录不存在：" + $Explicit)
            return ""
        }
        return (Resolve-Path -LiteralPath $Explicit).Path
    }

    # 2) 环境变量
    if ($env:COMFYUI_ROOT -and (Test-ComfyRoot $env:COMFYUI_ROOT) -and -not (Test-PackRoot $env:COMFYUI_ROOT)) {
        return (Resolve-Path -LiteralPath $env:COMFYUI_ROOT).Path
    }

    # 3) 从当前目录向上找
    $found = Find-Upward (Get-Location).Path
    if ($found) { return $found }

    # 4) 从脚本所在目录向上找（整个交付包被解压进 ComfyUI 里时）
    $found = Find-Upward $packRoot
    if ($found) { return $found }

    # 5) 常见安装位置
    $candidates = New-Object System.Collections.ArrayList
    if ($env:USERPROFILE) {
        [void]$candidates.Add((Join-Path $env:USERPROFILE "ComfyUI"))
        [void]$candidates.Add((Join-Path $env:USERPROFILE "ComfyUI_windows_portable\ComfyUI"))
    }
    try {
        foreach ($drive in [System.IO.DriveInfo]::GetDrives()) {
            if (-not $drive.IsReady) { continue }
            $r = $drive.RootDirectory.FullName
            [void]$candidates.Add((Join-Path $r "ComfyUI"))
            [void]$candidates.Add((Join-Path $r "ComfyUI_windows_portable\ComfyUI"))
            [void]$candidates.Add((Join-Path $r "AI\ComfyUI"))
            [void]$candidates.Add((Join-Path $r "tools\ComfyUI"))
            [void]$candidates.Add((Join-Path $r "tools\ComfyUI_windows_portable\ComfyUI"))
        }
    } catch {
        # 取不到磁盘信息就当这一路没有候选。
    }
    foreach ($c in $candidates) {
        try {
            if ((Test-ComfyRoot $c) -and -not (Test-PackRoot $c)) {
                return (Resolve-Path -LiteralPath $c).Path
            }
        } catch {
            # 候选不存在就跳过，不该让整个脚本退出。
        }
    }
    return ""
}

# 复制目录树：跳过 __pycache__ 与 .pyc/.pyo，不删目标里的任何多余文件。
function Copy-Tree {
    param([string]$Src, [string]$Dst)
    if (-not (Test-Path -LiteralPath $Src)) { return 0 }
    if (-not (Test-Path -LiteralPath $Dst)) {
        New-Item -ItemType Directory -Path $Dst -Force | Out-Null
    }
    $n = 0
    foreach ($item in (Get-ChildItem -LiteralPath $Src -Force)) {
        if ($item.PSIsContainer) {
            if ($item.Name -eq "__pycache__") { continue }
            $n += Copy-Tree -Src $item.FullName -Dst (Join-Path $Dst $item.Name)
        } else {
            if ($item.Extension -eq ".pyc" -or $item.Extension -eq ".pyo") { continue }
            Copy-Item -LiteralPath $item.FullName -Destination (Join-Path $Dst $item.Name) -Force
            $n++
        }
    }
    return $n
}

# 大文件只抽样：首尾各 4 MB。够发现拷贝损坏，又不用把 20 GB 读一遍。
function Get-SampleHash {
    param([string]$Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $fs = [System.IO.File]::OpenRead($Path)
    try {
        $buf = New-Object byte[] 4194304
        $read = $fs.Read($buf, 0, $buf.Length)
        [void]$sha.TransformBlock($buf, 0, $read, $buf, 0)
        if ($fs.Length -gt (2 * $buf.Length)) {
            [void]$fs.Seek(-$buf.Length, [System.IO.SeekOrigin]::End)
            $read = $fs.Read($buf, 0, $buf.Length)
            [void]$sha.TransformBlock($buf, 0, $read, $buf, 0)
        }
        [void]$sha.TransformFinalBlock((New-Object byte[] 0), 0, 0)
        return ([BitConverter]::ToString($sha.Hash)).Replace("-", "")
    } finally {
        $fs.Close()
        $sha.Dispose()
    }
}

# ---------------------------------------------------------------------------

$extSrc = Join-Path $packRoot "custom_nodes\h3_shot_director"
if (-not (Test-Path -LiteralPath (Join-Path $extSrc "__init__.py"))) {
    Write-Err ("交付根不对：找不到 " + (Join-Path $extSrc "__init__.py"))
    Write-Err "install.ps1 必须放在交付根目录（与 custom_nodes 同级）。"
    exit 1
}

Write-Host ""
Write-Host "H3镜导台 / ShotDirector —— 安装" -ForegroundColor Cyan
Write-Host ("交付根：" + $packRoot)
Write-Host ""

$root = Resolve-ComfyRoot $ComfyRoot
if (-not $root) {
    Write-Err "没找到你的 ComfyUI 根目录。"
    Write-Host '    请显式指定：-ComfyRoot "D:/AI/ComfyUI"' -ForegroundColor Yellow
    exit 1
}
Write-Host ("[OK] ComfyUI 根目录：" + $root)

# ---- 1. custom_nodes -------------------------------------------------------
$cnSrc = Join-Path $packRoot "custom_nodes"
if (Test-Path -LiteralPath $cnSrc) {
    foreach ($d in (Get-ChildItem -LiteralPath $cnSrc -Directory -Force)) {
        $dst = Join-Path (Join-Path $root "custom_nodes") $d.Name
        if ($DryRun) {
            Write-Host ("[试运行] " + $d.FullName + "  ->  " + $dst)
            continue
        }
        $n = Copy-Tree -Src $d.FullName -Dst $dst
        Write-Host ("[OK] custom_nodes/" + $d.Name + "  " + $n + " 个文件")
    }
}

# ---- 2. user ---------------------------------------------------------------
$userSrc = Join-Path $packRoot "user"
if (Test-Path -LiteralPath $userSrc) {
    $userDst = Join-Path $root "user"
    if ($DryRun) {
        Write-Host ("[试运行] " + $userSrc + "  ->  " + $userDst)
    } else {
        $n = Copy-Tree -Src $userSrc -Dst $userDst
        Write-Host ("[OK] user/  " + $n + " 个文件")
    }
}

# ---- 3. models -------------------------------------------------------------
if ($SkipModels) {
    Write-Note "已指定 -SkipModels：跳过权重安装。"
} else {
    # 权重源探测：-ModelsPath 优先，其次交付根自带的 models/。
    # 两个都没有、或目录里一个权重都没有 —— 一律**跳过权重**，不报错、不中断。
    $mSrc = ""
    if ($ModelsPath) {
        $cand = $ModelsPath
        try {
            if (Test-Path -LiteralPath (Join-Path $cand "models") -PathType Container) {
                $cand = Join-Path $cand "models"
            }
            if (Test-Path -LiteralPath $cand -PathType Container) {
                $mSrc = (Resolve-Path -LiteralPath $cand).Path
            }
        } catch {
            $mSrc = ""
        }
        if (-not $mSrc) {
            Write-Note ("-ModelsPath 指定的目录不存在，已忽略：" + $ModelsPath)
        }
    }
    if (-not $mSrc) {
        $cand = Join-Path $packRoot "models"
        if (Test-Path -LiteralPath $cand -PathType Container) {
            $mSrc = (Resolve-Path -LiteralPath $cand).Path
        }
    }
    if ($mSrc) {
        $have = 0
        foreach ($w in $weights) {
            $relInModels = $w.rel.Replace("/", "\").Substring("models\".Length)
            if (Test-Path -LiteralPath (Join-Path $mSrc $relInModels) -PathType Leaf) { $have++ }
        }
        if ($have -eq 0) {
            Write-Note ("权重源目录里没有这 7 份权重，按「没有模型」处理：" + $mSrc)
            $mSrc = ""
        }
    }

    if (-not $mSrc) {
        Write-Note "没有模型 —— 跳过权重安装（这不是错误，扩展与工作流照常装）。"
        Write-Host '    需要模型时：把权重放进 ComfyUI 的 models/ 下，或用 -ModelsPath "<权重所在目录>" 指定来源。'
        Write-Host "    这次要装的 7 份权重："
        foreach ($w in $weights) {
            $flag = "必需"
            if (-not $w.required) { $flag = "可选" }
            Write-Host ("      " + $w.rel + "   [" + $flag + "] " + $w.note)
        }
        Write-Host "    二采可选权重（不装不影响一采）："
        foreach ($w in $secondPassOptionalWeights) {
            Write-Host ("      " + $w.rel + "   [可选] " + $w.note)
        }
    } else {
        Write-Host ("权重来源：" + $mSrc)
        foreach ($w in $weights) {
            # $rel 相对 ComfyUI 根（models\...），$relInModels 相对权重源根（...）
            $rel = $w.rel.Replace("/", "\")
            $relInModels = $rel.Substring("models\".Length)
            $s = Join-Path $mSrc $relInModels
            $d = Join-Path $root $rel
            if (-not (Test-Path -LiteralPath $s -PathType Leaf)) {
                Write-Warn ("源里没有这个权重：" + $w.rel)
                continue
            }
            $ss = (Get-Item -LiteralPath $s).Length
            if (Test-Path -LiteralPath $d -PathType Leaf) {
                $ds = (Get-Item -LiteralPath $d).Length
                if ($ds -eq $ss) {
                    Write-Host ("[已就位] " + $w.rel + "  " + [math]::Round($ss / 1GB, 2) + " GB")
                    continue
                }
            }
            if ($DryRun) {
                Write-Host ("[试运行] " + $s + "  ->  " + $d)
                continue
            }
            New-Item -ItemType Directory -Path (Split-Path -Parent $d) -Force | Out-Null
            Copy-Item -LiteralPath $s -Destination $d -Force
            Write-Host ("[OK] " + $w.rel + "  " + [math]::Round($ss / 1GB, 2) + " GB")
        }
    }
}

# ---- 落地自检 --------------------------------------------------------------
Write-Host ""
Write-Host "==== 落地情况 ====" -ForegroundColor Cyan

$initSrc = Join-Path $extSrc "__init__.py"
$initDst = Join-Path $root "custom_nodes\h3_shot_director\__init__.py"
if (Test-Path -LiteralPath $initDst -PathType Leaf) {
    Write-Host "  [有] 扩展 custom_nodes/h3_shot_director/__init__.py"
    if (-not $DryRun) {
        try {
            if ((Get-SampleHash $initSrc) -eq (Get-SampleHash $initDst)) {
                Write-Host "  [校验] 扩展抽样哈希一致"
            } else {
                Write-Warn "扩展抽样哈希不一致，请重跑脚本"
            }
        } catch {
            Write-Warn "抽样校验没跑成（不影响安装结果）"
        }
    }
} else {
    Write-Host "  [缺] 扩展 custom_nodes/h3_shot_director/__init__.py" -ForegroundColor Yellow
}

$wfDir = Join-Path $root "user\default\workflows"
$wfOk = 0
$wfMiss = @()
foreach ($w in $workflowNames) {
    if (Test-Path -LiteralPath (Join-Path $wfDir $w) -PathType Leaf) { $wfOk++ } else { $wfMiss += $w }
}
Write-Host ("  [有] 工作流 " + $wfOk + " / " + $workflowNames.Count + " 个（user/default/workflows）")
foreach ($m in $wfMiss) {
    Write-Host ("  [缺] " + $m) -ForegroundColor Yellow
}

foreach ($w in $weights) {
    $rel = $w.rel.Replace("/", "\")
    $d = Join-Path $root $rel
    if (Test-Path -LiteralPath $d -PathType Leaf) {
        $sz = (Get-Item -LiteralPath $d).Length
        Write-Host ("  [有] " + $w.rel + "  " + [math]::Round($sz / 1GB, 2) + " GB")
    } else {
        $flag = "必需"
        if (-not $w.required) { $flag = "可选" }
        Write-Host ("  [未装] " + $w.rel + "  [" + $flag + "]  （需要模型时自行放入 models/）")
    }
}
Write-Host "  [可选] 二采权重（开启二采时按需放入，缺了不影响一采）："
foreach ($w in $secondPassOptionalWeights) {
    Write-Host ("    " + $w.rel + "  " + $w.note)
}

Write-Host ""
Write-Host "最后一步：重启 ComfyUI（扩展才会注册），并强刷浏览器（Ctrl+F5）。" -ForegroundColor Cyan
Write-Host "重启后画布右键搜 ShotDirector -> 「ShotDirector|H3镜导台」。"
