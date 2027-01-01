# H3镜导台 / ShotDirector —— 安装说明 v0.91

> 这份仓库 clone 下来就能装：根目录下 `custom_nodes/`、`user/`、`models/` 三个文件夹
> 的内容，原样拷进你的 ComfyUI 根目录就能用；也可以直接跑根目录的 `install.ps1`。
>
> 全篇用「你的 ComfyUI 安装目录」指代 ComfyUI 的根目录
> （就是里面能看到 `custom_nodes`、`models`、`input`、`output`、`user` 的那一层）。

| 项 | 值 |
|---|---|
| **发行版本** | **v0.92** |
| 产品版本（状态格式代数） | 5.0（与发行版本是两条线） |
| 许可 | Apache License 2.0（见 `custom_nodes/h3_shot_director/LICENSE`） |

---

## 一、仓库里有什么

```text
.
├── custom_nodes/
│   └── h3_shot_director/     ← 扩展本体（工作台 + 31 个节点 + 前端）
├── user/
│   └── default/workflows/    ← 6 个工作流 JSON
├── models/                   ← 7 份 H3 权重（62.7 GB）
├── install.ps1               ← 一键安装脚本（唯一安装入口）
├── INSTALL.md                ← 本文
├── FILE_LIST.txt             ← 逐文件相对路径、体积与 SHA256
└── README.md                 ← 功能总览与开发参考
```

> **权重不在仓库里**：7 份权重合计 62.7 GB，GitHub 单文件上限 100 MB，装不进仓库。
> clone 之后用 `-ModelsPath` 指向你本地已有的权重目录即可（见第三节）。

---

## 二、装到哪里

```text
你的 ComfyUI 安装目录/
├── custom_nodes/
│   └── h3_shot_director/        ← 扩展装这里（目录名固定，不能改）
├── models/                      ← 模型文件放这里（见第五节）
├── input/
│   └── H3ShotDirector/          ← 素材库落盘位置
├── output/
│   └── H3ShotDirector/          ← 成片库落盘位置
└── user/
    ├── default/
    │   ├── workflows/            ← 6 个工作流放这里
    │   └── settings.json         ← ComfyUI 自己的文件，别动
    └── H3ShotDirector/           ← 项目快照、索引、账本
```

> `H3ShotDirector` 这个目录名是**固定的**，不随品牌名变。
> 就算你改了品牌名（见第七节），已有的成片、素材和项目快照也还在原处。

---

## 三、怎么装（两种方式，任选其一）

### 方式 A：一键脚本（推荐）

在**本仓库根目录**里打开 PowerShell，执行：

```powershell
powershell -ExecutionPolicy Bypass -File ".\install.ps1"
```

脚本会做三件事：

1. 把 `custom_nodes/h3_shot_director/` 复制到你的 `custom_nodes/` 下（**跳过** `__pycache__` 与 `.pyc`）；
2. 把 `user/` 复制到你的 `user/` 下（合并覆盖，**不动** ComfyUI 自己的文件，比如 `settings.json`）；
3. 把 `models/` 复制到你的 `models/` 下（**目标已存在且大小相同就跳过**，不重拷 62.7 GB）。

**它怎么找你的 ComfyUI 根目录**（按顺序）：

1. 命令行参数 `-ComfyRoot "<路径>"`；
2. 环境变量 `COMFYUI_ROOT`；
3. 从当前目录向上找；
4. 从脚本所在目录向上找；
5. 常见安装位置（用户目录、各盘根目录、各盘 `tools\` 下面）。

自动识别时要求：目录里有 `custom_nodes`，**且**有 `main.py` / `comfy` / `comfy_extras` 之一。
本仓库根目录自己会被排除（它也有 `custom_nodes`，不能被当成 ComfyUI）。
全部找不到就直接报错退出，**不会瞎猜一个路径往里装**。

常用参数：

```powershell
# 显式指定 ComfyUI 路径
powershell -ExecutionPolicy Bypass -File ".\install.ps1" -ComfyRoot "D:/AI/ComfyUI"

# 已经拷好模型了，只补扩展和工作流
powershell -ExecutionPolicy Bypass -File ".\install.ps1" -SkipModels

# 权重在别的目录：从那里拷
powershell -ExecutionPolicy Bypass -File ".\install.ps1" -ModelsPath "D:/AI/ComfyUI/models"

# 先看看它打算干什么，不真动手
powershell -ExecutionPolicy Bypass -File ".\install.ps1" -DryRun
```

> 脚本**可以重复跑**：已就位的文件按大小比对跳过，几秒钟跑完，不会反复重拷 62.7 GB。

### 方式 B：手动复制（不用脚本）

1. 把 `custom_nodes/h3_shot_director/` 整个复制到 `你的 ComfyUI 安装目录\custom_nodes\`；
2. 把 `user/default/workflows/` 下的 6 个 JSON 复制到 `你的 ComfyUI 安装目录\user\default\workflows\`；
3. 把 `models/` 下的权重按第五节的表放进 `你的 ComfyUI 安装目录\models\` 对应子目录；
4. 重启 ComfyUI。

---

## 四、重启 ComfyUI，确认扩展加载了

重启后打开 ComfyUI：

1. **画布上**：右键搜 `ShotDirector`，应该能看到「ShotDirector|H3镜导台」节点；
2. **工作流列表**：左侧工作流面板里应该能看到下面那 6 个工作流的名字；
3. 画布上放一个 `ShotDirector|H3镜导台` 节点，点它上面的「**打开一体化总控台**」，就进到工作台界面了。

> 入口卡上**只有「打开一体化总控台」一个按钮**，没有「生成」按钮——生成在工作台里点。

如果搜不到节点，看 ComfyUI 的启动日志：扩展目录里的 Python 报错会导致整个扩展不注册。

---

## 五、首次运行自检：模型文件放对了吗

### 5.1 模型要放在哪些目录

扩展**不自带模型**，权重文件要你自己放进 ComfyUI 的 `models` 目录。
工作台会自动实扫这些目录，把候选列到模型面板的下拉里：

| 面板上的下拉 | 放哪个目录 | 内核默认文件名 | 必需？ |
|-------------|-----------|--------------|--------|
| **多参主模型**（Ref2VA） | `models/diffusion_models/` | `minimax_h3_ref2va_pruned_int8_convrot.safetensors` | ✅ 必需 |
| **主模型**（文生/首帧/首尾帧/尾帧） | `models/diffusion_models/` | `minimax_h3_fl2va_pruned_int8_convrot.safetensors` | ✅ 必需 |
| **语言核心** | `models/text_encoders/` | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | ✅ 必需 |
| **视觉核心**（视频 VAE） | `models/vae/` | `minimax_h3_video_vae_fp16.safetensors` | ✅ 必需 |
| **声音核心**（音频 VAE） | `models/vae/` | `minimax_h3_audio_vae_fp32.safetensors` | ✅ 必需 |
| **Turbo 权重（多参 ref2va）** | `models/loras/` | `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | ⬜ 可选 |
| **Turbo 权重（其余四模式 fl2va）** | `models/loras/` | `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` | ⬜ 可选 |
| **潜空间放大权重（二采）** | `models/latent_upscale_models/` | `minimax_h3_latent_upscaler_3d_conv_v1_bf16.safetensors` | ⬜ 可选（二采） |
| **二采 UNET（精修）** | `models/diffusion_models/` | 留空＝自动（可选自定义 UNET） | ⬜ 可选（二采） |
| **二采 LoRA（精修）** | `models/loras/` | 留空＝不挂（可选自定义 LoRA） | ⬜ 可选（二采） |

> **两个主模型可以只放一个吗？** 不行。两个主模型分属不同家族，
> 都在必需清单里：缺哪个，哪个模式的镜头就跑不了。
> Turbo 权重默认**不挂**，缺了不拦——留空就按你设的步数跑。
> 二采三份权重也**不在必需清单里**：默认二采关闭，不装照样跑一采；
> 只有开启 `latent_upscale` / `refine` / `upscale` 二采时才按需放入对应目录。

磁盘占用约 **64 GB**（两个主模型各 19.5 GB、语言核心 14.6 GB、视频 VAE 4.7 GB、两个 Turbo 各 1.8 GB）。

### 5.2 文件名怎么被识别

扫描规则很简单，**认文件名，不认别的**：

- 目录对、扩展名对（`.safetensors` / `.ckpt` / `.pt` / `.pth` / `.bin` / `.gguf` / `.sft`）就进候选；
- 候选列表里会**自动标注**你是怎么认出它的：
  - 「（内核默认）」＝文件名和内核默认权重一模一样；
  - 「（非 H3 组件）」＝文件名对不上 H3 的命名习惯（可能是同目录的别的模型）；
  - 「（8步上限）」/「（4步上限）」＝从 Turbo 权重**文件名**里读出来的步数上限。
- Turbo 权重的步数上限是从文件名里的 `Nstep` 读出来的，不用在界面里另外填。

所以：把权重放对目录、**文件名保持原样**，下拉里就能选到。
想用别的文件名也可以，选中后照样能加载，只是没有「内核默认」的标注。

### 5.3 缺模型时会发生什么

**必需组件缺了，界面会红色警告，并且不让开始生成。** 具体表现：

- 模型面板顶部挂一条**红色横幅**；
- 对应的下拉**标红**；
- 点「开始生成」时会被**拦下来**，弹窗里点「**去模型面板**」就能跳到模型面板补齐；
- 面板底部还有一份「这一趟真正会加载的文件」清单，缺哪个写着「文件缺失」，在磁盘上的写着实际体积。

> 后端还有一层同样的兜底：即使绕过界面直接调接口，建图之前也会再查一次，
> 报「模型组件还没就绪，无法开始生成」。

### 5.4 怎么打开模型面板

模型面板在**工作台右栏**，标题是「**模型与运行档位**」，是常驻的（不是折叠抽屉）。
自检拦停时的弹窗里点「**去模型面板**」按钮，会自动把面板滚到眼前；
面板底部「这一趟会加载的文件」清单下面就是确切的文件名与体积。

### 5.5 模型下拉现在是「默认填好」的

- 下拉里**没有「自动」这一项**了；从没手动选过的话，面板会**自动填入目录里第一个匹配项**（内核默认的优先）；
- **你自己选过的不会被覆盖**——刷新页面、换项目都不会把你选的那份冲掉；
- Turbo 权重默认**不挂**，要加速再自己去选。

---

## 六、工作流怎么打开

6 个工作流 JSON 安装后落在 `user\default\workflows\`：

| 文件 | 作用 |
|------|------|
| `H3_镜导台.json` | 工作台入口，一个 `ShotDirector\|H3镜导台` 节点 |
| `H3_文生音视频_完整工作流.json` | T2VA 文生音视频的完整原生节点链 |
| `H3_首帧音视频_完整工作流.json` | I2VA 首帧音视频 |
| `H3_首尾帧音视频_完整工作流.json` | FL2VA 首尾帧音视频 |
| `H3_尾帧音视频_完整工作流.json` | L2VA 尾帧音视频 |
| `H3_多参音视频_完整工作流.json` | Ref2VA 多参考素材音视频 |

打开方式：

1. ComfyUI 左侧的**工作流面板**（文件夹图标）里能看到它们，点名字就载入；
2. 或者直接把 JSON 拖到画布上。

第一次用建议先开 `H3_镜导台.json`：它只有一个 `ShotDirector|H3镜导台` 节点，
点节点上的「打开一体化总控台」进工作台。
其余 5 个是「完整工作流」，把总控台内部真正会跑的节点摊在画布上，方便逐节点调试。

---

## 七、素材库与成片库落在哪

| 内容 | 落盘位置 |
|------|---------|
| **素材库**（上传/导入的素材） | `input/H3ShotDirector/<项目名>/` |
| **成片库**（生成结果） | `output/H3ShotDirector/<项目名>/` |
| 项目快照、索引、账本 | `user/H3ShotDirector/` |

几点要知道的：

- **素材库只显示当前项目文件夹里的素材**。上传即复制进项目文件夹，所以换项目看到的素材不一样，这是对的；
- 成片文件名形如 `SH0001_Take1_5s_12step.mp4`：`SH0001` 是镜号，`Take1` 是第几次生成（同镜再生成会变成 `Take2`，标「重生成」），后面是秒数和步数；
- 删除项目会连带清掉这个项目的快照、成片目录、素材目录、索引和账本，**需要二次确认**，弹窗里会先列清楚要删什么。

---

## 八、前置要求

| 项 | 要求 |
|---|---|
| ComfyUI | **0.44.0 或更新**（要带原生 MiniMax H3 节点：`comfy_extras/nodes_minimax_h3.py`；老版本装上会注册失败，节点搜不到） |
| 显存 | 建议 **64 GB** 放这 7 份权重（两个主模型各 19.5 GB） |
| 显卡 | 12 GB 显存也能跑，但要走 Turbo 权重加速（见 9.4） |
| Python | 用 ComfyUI 自带的嵌入式 Python 即可，不用另外装 |
| 其它插件 | **不需要**。工作流里的节点全部来自本扩展与 ComfyUI 核心 |

---

## 九、常见问题

### 9.1 已经装过旧版，怎么升级到 v0.91？

**直接重跑根目录的 `install.ps1` 就行**（可以加 `-SkipModels` 跳过权重）——
脚本是覆盖式复制，重跑一次就把扩展文件更新到 v0.91 了，不需要额外的升级包。

### 9.2 改了扩展目录名行不行？

**不行。** 目录名必须叫 `h3_shot_director`，节点 id 前缀、HTTP 路由、前端脚本名
都和它绑定，改了会打断已有工作流。

### 9.3 能把品牌名改成我自己的吗？

能，但只影响**显示层**（节点显示名、界面标题），不影响磁盘目录名。
设两个环境变量再重启 ComfyUI 即可：

```powershell
$env:H3SD_PRODUCT_NAME = "MyStudio"        # 英文名，默认 ShotDirector
$env:H3SD_PRODUCT_NAME_CN = "我的工作台"   # 中文名，默认 H3镜导台
```

> `output/H3ShotDirector`、`input/H3ShotDirector`、`user/H3ShotDirector`
> 这三个目录名**不可覆盖**——改了已有用户的成片和素材就「找不到」了。

### 9.4 ComfyUI 重启后扩展没出现

1. 看启动日志有没有 Python 报错；
2. 确认目录名是 `custom_nodes\h3_shot_director`（拼写、大小写、层级）；
3. 确认 `__init__.py` 在扩展目录里；
4. 装完**必须重启 ComfyUI**，热重载不认新增扩展。

### 9.5 模型扫描不到 / 下拉是空的

1. 确认放在 `models\` 下面正确的子目录里（见 5.1 的表）；
2. 确认文件扩展名在扫描白名单里（`.safetensors` 最稳）；
3. **模型目录是启动时扫的**：新增/改名模型后要重启 ComfyUI 才认；
4. 确认 ComfyUI 自己的 `models` 目录就是你看的那一个——有些安装包会在启动参数里 `--base-directory` 指到别处。

### 9.6 显存不够 / 生成很慢

- 主模型是 **19.53GB 的 INT8 ConvRot**，12GB 显存的机器上标准路线（12/20 步）会极慢甚至 OOM；
- **出路是 Turbo 权重**：在模型面板里选 4 步（多参）或 8 步（其余四模式）的 Turbo LoRA，
  步数会自动按上限跑（参数 12 步、权重上限 4 步 → 按 4 步跑，不报错）；
- 面板里还有「**每镜结束卸载模型**」开关，默认「自动」——只在下一镜要换权重家族时才卸载并清显存。
  遇到 OOM 就改成「每镜都卸载」；
- 还可以降分辨率与时长：分辨率 6 档（`360p`/`480p`/`512p`/`720p`/`768p`/`1080p`），时长和步数全局与逐镜都能改。

### 9.7 生成报「模型组件还没就绪」

这是后端的兜底检查：必需组件（两个主模型 + 三个核心）有一个在磁盘上找不到。
回 5.3 看红字横幅，逐个补齐即可。

### 9.8 权重从哪儿来？

- 本仓库不含权重（62.7 GB 超过 GitHub 单文件 100 MB 上限）；
- 把权重放到任意一个 `models/` 目录（子目录结构照第五节的表），再用
  `install.ps1 -ModelsPath "<那个目录>"` 拷进 ComfyUI；
- 或者直接手动复制到 ComfyUI 的 `models/` 对应子目录。

---

## 十、下一步

1. 装好扩展，重启 ComfyUI；
2. 按第五节把模型文件放好；
3. 打开 `H3_镜导台.json`，点「打开一体化总控台」；
4. 新建一个项目 → 加分镜 → 填提示词 → 点「开始生成」。

想改品牌名见 9.3；想了解每个功能的细节，看 `custom_nodes/h3_shot_director/README.md`。

---

## 十一、许可

本扩展按 **Apache License 2.0** 发布，完整文本见 `custom_nodes/h3_shot_director/LICENSE`。
扩展内 `vendor/` 目录下的第三方模块同样适用 Apache-2.0。
