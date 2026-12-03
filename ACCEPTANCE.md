# ShotDirector / H3镜导台 · 验收记录

> 本文档记录**实际执行过的**验收动作、观察到的结果，以及**明确未验证**的项。

> 每条结论都对应可复现的命令或界面操作；没有实测过的内容一律标注「未验证」。

---

## 一、验收环境

| 项目 | 实测值 |
|------|--------|
| 目标环境 | 你的 ComfyUI 安装目录（Windows 便携版） |
| ComfyUI | 0.44.0（`/system_stats` 实测） |
| 前端 | comfyui-frontend-package 1.57.6 |
| Python | 3.13.14（embedded） |
| PyTorch | 2.14.1+cu130 |
| 显卡 | NVIDIA GeForce RTX 4070 SUPER |
| 显存 | 12878086144 B ≈ **12.0 GB**（`/system_stats` 实测 `vram_total`） |
| 内存 | 34193698816 B ≈ 31.8 GB |
| 服务地址 | `http://127.0.0.1:8188` |
| 扩展安装目录 | `<ComfyUI 安装目录>\custom_nodes\h3_shot_director\` |
| 用户数据目录 | `<ComfyUI 安装目录>\user\H3ShotDirector\`（旧目录 `user\h3sd\` 已迁移，见第十之二节） |
| 输出目录 | `<ComfyUI 安装目录>\output\H3ShotDirector\`（旧目录 `output\H3ShotDesk\` 已迁移） |

环境限制说明：主模型为 **19.53 GB 的 INT8 ConvRot**，在 12 GB 显存上需要分块加载，

标准路线（12/20 步）极慢且大概率 OOM。

> **本轮更新：这一限制被 `ref2va_turbo_4` 路线打破了。**

> 多参 Turbo 路线（4 步 + Turbo LoRA）已在同一台 12 GB 机器上**实测出片成功**，

> 详见下文「真实出片验证」。

---

## 二、交付物清单

### 2.1 扩展源码（16 个 Python 模块 + 5 个前端脚本）

已安装至 `<ComfyUI 安装目录>\custom_nodes\h3_shot_director\`：

```

__init__.py                      control_desk_state.py       core.py

control_desk_continuity.py       control_desk_workflow_export.py   h3_five_mode_core.py

control_desk_graph.py            http_routes.py              h3_five_mode_nodes.py

control_desk_library.py          mention_core.py             nodes.py

control_desk_materials.py        control_desk_nodes.py

control_desk_models.py           ← 模型目录实扫与实际加载文件报告

control_desk_prompt.py           ← 新增：提示词合并与导演稿构造

web/h3_shot_desk.js              web/h3sd_common.js

web/h3sd_library.js              web/h3sd_materials.js

web/h3sd_pool.js                 ← 素材库面板

```

同步工具输出：`同步完成：16 个 Python 模块，5 个前端脚本。`

源码目录与安装目录逐文件 MD5 比对一致（仅 `__pycache__` 有差异，属正常）。

### 2.2 工作流（6 个 JSON）

仓库内 `user\default\workflows\` 与 `<ComfyUI 安装目录>\user\default\workflows\`

两处同名文件内容一致：

| 文件 | 作用 | 校验 |
|------|------|------|
| `H3_分镜总控台.json` | 唯一公开节点 `H3ShotDesk` | ✅ |
| `H3_文生音视频_完整工作流.json` | T2VA 原生节点链 | ✅ |
| `H3_首帧音视频_完整工作流.json` | I2VA 原生节点链 | ✅ |
| `H3_首尾帧音视频_完整工作流.json` | FL2VA 原生节点链 | ✅ |
| `H3_尾帧音视频_完整工作流.json` | L2VA 原生节点链 | ✅ |
| `H3_多参音视频_完整工作流.json` | Ref2VA 原生节点链 | ✅ |

`tools/validate_workflows.py` → 6/6 全部 `[ OK ]`。

### 2.3 工具与测试

| 文件 | 用途 |
|------|------|
| `tools/sync_to_comfyui.ps1` | 源码 → 0.44 同步（自动备份，支持 `-Rollback`） |
| `tools/smoke_import.py` | 导入冒烟：节点是否注册 |
| `tools/live_check.py` | 实机接口校验：素材 / 成片库 / 展开图执行路径 |
| `tools/export_workflows.py` | 从运行时节点定义重新生成工作流 JSON |
| `tools/validate_workflows.py` | 工作流自洽性校验 |
| `tests/test_control_desk.py` | Python 单元测试（25 项） |
| `tests/test_web_kinds.mjs` | 前端素材类型映射与编号命名测试（8 项） |
| `tests/test_web_imports.mjs` | 前端 import/export 一致性测试（176 项检查） |
| `tests/test_web_ui_contract.mjs` | **新增**：界面契约测试（89 项检查） |
| `scripts/api.js` | Node 侧 ComfyUI API 桩（**不安装到 ComfyUI**） |
| `验收截图/成片库.png` | 成片库面板实拍 |
| `验收截图/批量导入参考素材.png` | 批量导入参考素材面板实拍 |
| `验收截图/左侧素材位_编号命名与缩略图.png` | 左侧素材位编号命名与缩略图实拍 |
| `验收截图/素材库_已上传素材.png` | 素材库（已上传素材）面板实拍 |
| `验收截图/欢迎卡_对齐原工作流_无生成按钮.png` | **新增**：入口欢迎卡实拍（无「生成」按钮） |
| `验收截图/模型与运行档位面板.png` | **新增**：常驻模型面板实拍 |
| `验收截图/模型面板_Turbo路线与固定步数说明.png` | **新增**：Turbo 路线与固定步数说明 |
| `验收截图/多参模式素材区_无用途标签与缺素材提示.png` | **新增**：素材位无用途标签 + 缺素材横幅 |
| `验收截图/生成中进度_真实H3采样96%.png` | **新增**：真实生成中的进度与状态 |
| `验收截图/成片首帧_与参考素材一致.png` | **新增**：成片画面与参考素材一致性 |

---

## 三、六项能力的验收结论

全部在浏览器里对着 0.44 实际点过。

| # | 能力 | 验收动作 | 观察结果 | 结论 |
|---|------|---------|---------|------|
| 1 | 分镜添加 / 单镜重生成 / 上下镜衔接 | 镜头轨「添加分镜」；逐镜勾选「参与本次生成」 | 从 1 镜 → 2 镜；「共 2 镜｜本次生成 1 镜」 | ✅ 通过 |
| 2 | 逐镜参数、素材与提示词 | 展开「本镜覆盖」抽屉 | 时长/步数/比例/分辨率/种子各自独立，不勾选＝跟随全局 | ✅ 通过 |
| 3 | 成片库与预览 | 打开成片库面板 | 92 条单镜成片、分类 tab、在线预览、重建索引、删除入口 | ✅ 通过 |
| 4 | 批量导入参考素材 | 点左栏「图片库 N」计数位 | 450 个文件、166 个子目录、缩略图正常；导入后计数变「图片库 1」 | ✅ 通过 |
| 5 | `@文件名` 自动启用素材开关 | 提示词输入 `@car_interior_white` | 自动绑定到「主角身份」素材位，开关 `aria-pressed="true"` | ✅ 通过 |
| 6 | 分镜前移 / 后移 | 镜头卡 `◀` / `▶` | 交换后编号变为「01 镜头2 / 02 镜头1」 | ✅ 通过 |

### 3.1 衔接方式三种选项（逐条核对文案）

| 衔接方式 | 面板文案 | 与作者原词一致 |
|---------|---------|--------------|
| 多参切帧 | `纯多参切帧` | ✅ |
| 尾帧续镜 | `尾帧续镜（关闭多参）` | ✅ |
| 手动首帧 | `手动首帧（关闭多参）` | ✅ |

### 3.2 素材类型 ↔ 素材分组的单复数约定

- 素材类型（单数）：`image` / `video` / `audio`

- 素材分组（复数）：`images` / `videos` / `audios`

- 转换函数：`h3sd_common.js` 的 `assetGroupForKind()` / `mediaKindFor()`

- 已被 `tests/test_web_kinds.mjs` 6 项测试锁定。

### 3.3 界面实拍

以下截图取自本次验收的实机运行（ComfyUI 0.44 + 本扩展），

保存在 `验收截图/` 目录：

| 截图 | 内容 |
|------|------|
| `验收截图/成片库.png` | 成片库面板：92 条单镜成片缩略图、分类下拉、搜索框、「重建索引」、每条成片的「在浏览器打开 / 删除」，页脚注明「成片库不提供拼接；删除会同时移除索引记录和磁盘文件」。 |
| `验收截图/批量导入参考素材.png` | 批量导入参考素材面板：左侧目录树（输入目录根 / 166 个子目录）、右侧文件缩略图网格、类型下拉、「刷新目录」，页脚显示「目录共 450 个文件」。 |
| `验收截图/左侧素材位_编号命名与缩略图.png` | 左侧素材区：编号命名（图片1 / 图片2 / 图片3 …）、已绑定素材显示真实缩略图、素材下拉框。（此图为**用途标签移除前**的存档） |
| `验收截图/素材库_已上传素材.png` | 素材库面板：已上传的素材卡片（带缩略图）、「填入位置」下拉（图片1…图片9 / 视频1…视频3 / 声音1…声音3 / 首帧 / 尾帧）、「填入 / 移除」按钮、「上传新文件」。 |
| `验收截图/欢迎卡_对齐原工作流_无生成按钮.png` | **本轮新增**：节点入口卡——品牌 + 镜号 + 状态灯、5 段模式条、提示词摘要与「启用素材 0」、参数摘要 + 「打开一体化总控台」+ 紧凑进度条。**画面中不存在「生成」按钮。** |
| `验收截图/模型与运行档位面板.png` | **本轮新增**：常驻「模型与运行档位」面板（生成路线 / 运行档位 / 加速策略 / 低显存预设 / 实际模型文件清单）。 |
| `验收截图/模型面板_Turbo路线与固定步数说明.png` | **本轮新增**：选中 `H3 Ref2VA 4步 Turbo` 后的模型面板，含「Turbo 路线固定 4 步采样，本镜覆盖与全局步数在本次生成中不生效」与 Turbo LoRA 条目。 |
| `验收截图/多参模式素材区_无用途标签与缺素材提示.png` | **本轮新增**：多参模式下素材位**无用途标签**；顶部横幅「多参模式：还没有绑定参考素材，请至少绑定一张参考图、参考视频或参考声音。」 |
| `验收截图/生成中进度_真实H3采样96%.png` | **本轮新增**：真实生成中的底栏——「H3 正在生成画面 96%」+ 进度条 + 按钮「生成中 96%」。 |
| `验收截图/成片首帧_与参考素材一致.png` | **本轮新增**：真实成片的首帧——汽车内饰（方向盘、仪表台、出风口、档杆），与参考图 `car_interior_white.jpeg` 一致。 |

### 3.4 素材位编号与「素材库 = 已上传素材」的实测

| 动作 | 观察结果 |
|------|---------|
| 切到「参考图」页签 | 列出 **图片1 … 图片9**；图片1/图片2 显示 `car_interior_white.jpeg` 的真实缩略图，开关 `aria-pressed="true"`（用途小标签本轮已移除，见「三之二」） |
| 切到「参考视频」页签 | 列出 **视频1 / 视频2 / 视频3**，各带「同时参考原声」勾选框 |
| 切到「参考声音」页签 | 列出 **声音1 / 声音2 / 声音3** |
| 切到「关键帧」页签 | 列出 **首帧 / 尾帧**，下方保留衔接方式说明 |
| 打开顶栏「素材库」 | 显示**已上传的素材**（缩略图 + 文件名 + `@别名`），而不是目录浏览界面 |
| 点素材卡「填入」 | 页脚提示「已填入「图片2」：car_interior_white.jpeg」，左侧 图片2 立即出现缩略图并自动启用 |
| 「填入位置」下拉 | 共 17 项：图片1…图片9、视频1…视频3、声音1…声音3、首帧、尾帧 |
| 往「声音1」填图片 | 面板内弹窗拦截：「「声音1」只能放声音，而这个素材是图片。」 |
| 点左栏「图片库 1」计数位 | 打开的仍是**批量导入**目录浏览界面（与顶栏素材库分工不同） |

**编号与角色是两回事**：编号是界面展示名（对齐原工作流的 `@参考图1 / 参考视频1 / @参考声音1`）；

「用途」标签对应的是提示词语义（`【已连接参考图】<Picture 1>：主角身份`），

由素材位顺序自动分配，后端逻辑未改动，

只是**不再以「用途」小标签显示在界面上**（本轮按反馈移除）。

---

## 三之二、本轮 5 项反馈的修复与验收

用户实测后提出的 5 条反馈，全部落地并逐条在 0.44 上实测通过。

另外附带发现并修掉了 1 处「Turbo 步数在界面上显示不一致」的问题。

### 修 1｜欢迎界面（入口卡）布局规整、可调整、无「生成」按钮、UI 对齐原工作流

| 项 | 结论 |
|----|------|
| 根因 | 入口卡是我们自绘的简版：结构与作者原版不一致，尺寸写死 `[560,340]`，标题栏挤压内容 |
| 修复 | `createEntry()` 按原版重写为 **头（品牌 + 镜号 + LED 状态）→ 5 段模式条 → 主体（模式名+提示词摘要 / 启用素材计数）→ 脚（参数摘要 + 「打开一体化总控台」+ 紧凑进度条）**；`ENTRY_SIZE` 改 `[520,330]`、新增 `ENTRY_HEIGHT=286`；DOM widget 的 `computeSize` 用 `[ENTRY_SIZE[0]-24, ENTRY_HEIGHT]`；**删除「生成」按钮**（入口卡只保留「打开」） |
| 补漏 | 原版有 `pointerdown` 阻止画布抢指针，我们缺 → 画布抢走指针导致按钮点不动；已补 `root.addEventListener("pointerdown", e => e.stopPropagation())` |
| 实测 | 入口卡文本实测：`H3分镜工作台 / 第 01 镜｜共 1 镜 / 待命 / 多参 / 尚未填写镜头内容 / 启用素材 0 / 16:9 · 480p · 5s · 12步 / 打开一体化总控台 / 待命 0%`——**无「生成」按钮**；模式条 5 段、最后一段（多参）高亮 |
| 截图 | `验收截图/欢迎卡_对齐原工作流_无生成按钮.png` |

### 修 2｜生成出来的视频和参考素材完全无关

| 项 | 结论 |
|----|------|
| 根因 | **默认镜头模式是 T2VA（文生）**，而参考链只在 Ref2VA（多参）下才建 → 绑定的图片根本没进图；原版也有这个陷阱，但原版默认就是多参 |
| 修复（后端） | 默认镜头模式 → **Ref2VA**（与作者原版一致）；`_validate_shot` 新增硬规则「非多参却启用参考素材 → 报错」；`resolve_control_desk_plan` 新增「多参但无任何启用参考素材 → 报错」（只在**本次要生成的镜头**上校验，不阻塞整个节点） |
| 修复（前端） | 模式切换自动联动素材页签（I2VA/FL2VA/L2VA→关键帧，其余→参考图）；绑定/上传/启用参考素材时 `ensureReferenceMode()` 自动把该镜切到多参；素材区常驻 `.h3sd-notice` 横幅；`preflight()` 生成前三类问题各给一步修复 |
| **实测（端到端）** | 批量导入 `car_interior_white.jpeg` → 绑到「图片1」并启用 → 提示词写「参考 @car_interior_white 的汽车内饰…」→ 点「开始生成」→ **真实出片**。成片首帧是**汽车内饰（方向盘、仪表台、出风口、档杆）**，与参考图一致 → 参考素材**确实进了生成链路** |
| 截图 | `验收截图/多参模式素材区_无用途标签与缺素材提示.png`、`验收截图/成片首帧_与参考素材一致.png` |

### 修 3｜没有手动修改模型的地方

| 项 | 结论 |
|----|------|
| 根因 | 模型选择被藏在「全局参数」折叠抽屉里，且内核只认固定 INT8 ConvRot 权重，用户看不到也切不了 |
| 修复（内核） | 新增第三条路线 `ref2va_turbo_4`（LoRA `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors`，4 步 + euler + simple + SigmaShift），与 `fl2va_turbo_8` 对称；`_INFERENCE_PROFILES` 表驱动；4 步渲染策略放行；`core.py` 步数白名单加 4 |
| 修复（界面） | 右栏新增**常驻**「模型与运行档位」面板：生成路线（模型）下拉、运行档位（显卡）下拉、加速策略、低显存预设、路线与镜头模式冲突提示、**实际模型文件清单** |
| 修复（接口） | 新增 `GET /h3sd/model-info?route=&mode=`（`control_desk_models.py`）→ 实扫 `models/` 报告主模型 / 语言核心 / 视觉VAE / 声音VAE / Turbo LoRA 及大小 |
| **实测** | 切到 `ref2va_turbo_4` 后模型清单**即时**追加 `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors 1.82 GB`；**真实生成时服务端采样条显示 `0/4 → 4/4`**，输出文件名含 `4step` → 路线真的生效，不只是下拉框换个字 |
| 截图 | `验收截图/模型与运行档位面板.png`、`验收截图/模型面板_Turbo路线与固定步数说明.png` |

### 修 4｜进度条卡在 2%、状态卡在「排队中」，但工作流实际在跑

| 项 | 结论 |
|----|------|
| 根因 | `installRuntimeTracking()` 的事件订阅有误：`accepts()` 用 `detail.prompt_id !== runtime.promptId` 把**所有**事件挡掉；`progress` 的 value/max 被错读成 `detail.value.progress`（实际是数字）；只认 `progress` 事件，不认 `execution_start / executing / execution_success` |
| 修复 | 按原版重写：订阅 `execution_start / progress / progress_state / executing / execution_success / execution_error / execution_interrupted`；`accepts()` 正确匹配 prompt_id；`progress` 按数字读 value/max 并换算 0–92%，完成 100%；抽出统一的 `renderRuntime(container, runtime, compact)`，底栏与入口卡共用 |
| **实测（真实生成全轨迹）** | 排队 → `正在保存成片 96%` → `H3 正在生成画面 96%` → `生成完成 100%`；同时 ComfyUI 自己的标题栏显示 `[0%][2 节点正在运行]`。**全程没有再出现「2% + 排队中」的僵死状态**（注：其中的「正在保存成片」是误读事件造成的假状态，已在「修 7」中查清并移除） |
| 补充实测 | 失败路径也正确：一次失败运行后状态变为 `生成失败，请查看错误报告 / 0% / 再次生成`，而不是继续停在「排队中」 |
| 截图 | `验收截图/生成中进度_真实H3采样96%.png` |

### 修 7｜「再次生成」后先显示「保存中」——那一瞬间工作流到底在干什么（用户追问）

| 项 | 结论 |
|----|------|
| 用户现象 | 生成完成 → 右下按钮变「再次生成」→ 点「再次生成」→ 按钮先变「保存中…」→ 之后才变「生成中 + 进度」 |
| **直接回答** | 显示「保存中」的那一瞬间，**工作流并没有在保存任何东西**。它对应的是「本轮的第一个节点刚开始执行」。旧的界面把「节点开始执行」错译成了「正在保存成片」，所以文案与真实阶段对不上 |
| 取证 1｜服务端源码 | ComfyUI 0.44：`execution.py:505` 在节点**开始执行**时发 `executing {node: <id>}`；`main.py:399` 在 `e.execute(...)` **返回之后**才发 `executing {node: None}`；`execution.py:830` 发 `execution_success`（带 prompt_id） |
| 取证 2｜前端派发形状 | 前端包 `assets/api-BIAoi0I5.js`：`case 'executing': dispatchCustomEvent('executing', t.data.display_node || t.data.node)` —— **`executing` 的 detail 是节点 id，不是消息体**；其它事件（`execution_start` / `progress` / `progress_state` / `execution_success` …）的 detail 才是消息体 |
| 取证 3｜WS 实测 | 用 `tools/ws_probe.ps1` 抓一轮完整生命周期（WS 的 clientId 与 `POST /prompt` 的 client_id 一致）：`execution_start → executing{节点} → progress_state → execution_success → status → executing{node:null}`。`executing{node:null}` 出现在**最后**，含义是「整轮已跑完」，与「保存」无关 |
| 根因 1 | 旧代码 `if (detail.node == null) → phase=finishing /「正在保存成片」`。detail 是节点 id（数字）→ `detail.node` 恒为 `undefined` → `undefined == null` 恒成立 → **每执行一个节点都跳一次「保存中」** |
| 根因 2 | 旧 `accepts()` 在 `runtime.promptId` 为空时放行任意 prompt 的事件，而「点再次生成」正好会把 promptId 清空 → 别的 prompt 的收尾信号会串进来 |
| 修复 1 | 删掉「保存中 / 正在保存成片」这个假状态，状态机收敛为 `待命 → 正在提交… → 排队中 → 生成中 N% → 生成完成 100%`（`finishing` 阶段整体删除，按钮文案同步改掉） |
| 修复 2 | 严格按 prompt_id 归属：新增 `installPromptIdProbe()`，包一层 `api.queuePrompt`，从 `/prompt` 响应里直接拿到**我们这一轮**的 prompt_id 并认领；此后只接受同 prompt_id 的 `execution_start / progress / progress_state / execution_success / execution_error / execution_interrupted` |
| 修复 3 | 没有 prompt_id 的 `executing` 信号（节点 id / 整轮结束）**不再推进状态**；只有在本轮已被确认（收到过带本轮 prompt_id 的事件）时，「整轮结束」才允许兜底收口，避免别轮的收尾把本轮误判成「生成完成」 |
| **实测 1｜正常一轮** | 真实 H3 生成：`生成中 2% → 生成中 81% → 生成中 92% → 生成完成 100% / 再次生成`。**全程没有任何「保存中」** |
| **实测 2｜故意串扰** | 用浏览器的 client_id 先排一个 30 秒轻量 prompt，再点「开始生成」：界面显示 `排队中 2%`；30 秒后**别轮**收尾（`executing{node:null}` 打到浏览器）→ 界面**仍是「排队中」**，没有被带成「保存中」或「生成完成」；随后本轮开始 → `生成中 81%` → `生成完成 100%` |
| 回归测试 | `tests/test_web_ui_contract.mjs` 新增 7 组行为断言（按前端真实派发形状喂事件），由 54 项增至 **89 项，全部通过** |
| 截图 | `验收截图/生成完成_无保存中假状态.png` |

### 修 5｜去除参考素材的用途描述

| 项 | 结论 |
|----|------|
| 修复 | 素材位上的「用途：xxx」小标签与 `.h3sd-role` CSS 全部删除；后端 `REFERENCE_ROLES` / `REFERENCE_ALIASES` 的提示词语义**原样保留**（`【已连接参考图】<Picture 1>：主角身份` 仍按素材位顺序自动分配） |
| 实测 | 素材区实测文本只有 `图片1 / car_interior_white.jpeg / @car_interior_white / 更换素材`，无用途标签 |
| 截图 | `验收截图/多参模式素材区_无用途标签与缺素材提示.png` |

### 附带修 6｜Turbo 路线的步数在界面上显示不一致

| 项 | 结论 |
|----|------|
| 现象 | 选了 `ref2va_turbo_4`（实际跑 4 步），入口卡和仪表盘却仍显示全局的「12步」 |
| 修复 | 把「路线支持模式 / 路线固定步数」收敛到 `h3sd_common.js` 的 `ROUTE_MODES` / `ROUTE_STEPS` / `routeSupportsMode` / `effectiveSteps` / `effectiveStepsLabel`（单一来源，删掉主界面里的重复实现）；入口卡与仪表盘改用 `effectiveStepsLabel`；模型面板补一句「Turbo 路线固定 4 步采样，本镜覆盖与全局步数在本次生成中不生效。」 |
| 实测 | 选 `ref2va_turbo_4` 后：入口卡 `16:9 · 480p · 5s · 4步·Turbo`；仪表盘 `多参｜16:9 横屏｜4步·Turbo｜本次生成 1 个镜头` |

---

## 三之三、本轮 13 条反馈的修复与验收（2026-11-17）

用户一次性提出 13 条反馈，全部落地。下列每条都写明**改了什么**与**怎么验的**。

| # | 反馈 | 修复 | 实测结论 |
|---|------|------|---------|
| 1 | 批量导入参考素材没办法选择其他目录 | 面板加**目录路径输入框**＋「转到该目录」＋「最近目录」下拉＋「回到 ComfyUI 输入目录」；后端 `/h3sd/materials/files` 支持 `root` 参数；非输入目录的文件自动**复制进 `input/h3sd_import/`**（同名加序号，不覆盖） | ✅ 填 `<ComfyUI 安装目录>\models` → 点「转到该目录」→ 目录树列出 `diffusion_models` / `text_encoders` / `vae` 等子目录与实际权重文件；「最近目录」随后自动收录该路径 |
| 2 | 选择导入素材后直接自动绑定 | 前端 `bindImportedMaterials()` 在导入完成后按类型找空闲槽位并**绑定＋启用**；后端 `activate_mentioned_materials()` 兜底 | ✅ 导入 `car_interior_white.jpeg` 后，左侧「图片1」立即出现缩略图且开关 `aria-pressed="true"` |
| 3 | 只有更换素材，没有移除素材选项 | 素材卡新增「移除素材」按钮（`.h3sd-upload-remove`），**只解绑不删文件**；服务器副本的删除仍在批量导入面板里 | ✅ 素材卡实测出现「更换素材 / 移除素材」两个按钮 |
| 4 | 欢迎页面画布右下方的缩略图不停抖动 | **服务端解耦**：`_without_ui_preview()` 把画布唯一会渲染的 `ui.images` 换成 `ui.h3sd_videos`——画布拿不到图片就不会挂 `<video loop>`，成片信息仍能回到工作台；同时入口卡改为**根元素只建一次 + 就地 `update()`**，不再整块 `replaceWith` | ✅ 见「三之三之二」：真实出片后 `/history` 无 `images`/`animated`，整页只剩 1 个**不带 loop** 的 `<video>`（工作台自己的播放器） |
| 5 | 本镜参数中的比例/分辨率/种子在全局没有；全局有的本镜又没有 | 全局参数补「全局画面比例 / 全局分辨率 / 全局随机种子」；本镜覆盖补「生成策略 / 参考素材策略」，两边字段**完全对齐**（不勾选＝跟随全局） | ✅ 全局参数抽屉实测含比例/分辨率/种子/生成策略/参考素材策略；本镜覆盖实测含同样 8 项 |
| 6 | 分辨率下拉菜单中多设置一些档位 | `RESOLUTIONS` 由 4 档扩到 **6 档**：360p / 480p / 512p / 720p / 768p（原生分辨率）/ 1080p（前后端同步） | ✅ 下拉实测 6 个选项 |
| 7 | 两个「自动（推荐）」分别是什么意思 | **加速策略只保留模型面板一处**（全局参数里的「运行优化」删除），含义统一为「按显卡与路线自动决定精度与卸载策略」 | ✅ 全局参数抽屉已无「运行优化」；模型面板只剩一个「加速策略」下拉 |
| 8 | 原工作流「生成时更看重什么」「参考图如何放进画面」对应哪两个选项 | 对应关系：**生成时更看重什么 → 生成策略（scheduler）**；**参考图如何放进画面 → 参考素材策略（reference_quality，match / max）**。两者在全局与本镜都可选 | ✅ 见下方「三之三之一」对应表 |
| 9 | 不需要运行档位（显卡）、低显存预设 | 界面删除这两项；后端 `gpu_profile` 固定「自动检测GPU」 | ✅ 模型面板实测只剩「生成路线 / 加速策略 / 四个模型下拉」 |
| 10 | 勾选多个镜头批量生成，右下角仍显示 1 个镜头 | 新增 `updatePlanSummary()`，**底栏计数、镜头轨标题、仪表盘**三处统一由 `parseRunPlan(state)` 驱动 | ✅ 取消勾选第 1 镜 → 底栏「本次生成 1 / 2 个镜头」、仪表盘「本次生成 1 个镜头」；全选后回到 2 / 2 |
| 11 | 生成路线好像需要四个模型，添加其余三个模型的下拉（最好自动拉取文件夹下已有模型） | 模型面板新增四个下拉：**生成主模型 / 语言核心 / 视觉核心（视频VAE）/ 声音核心（音频VAE）**；候选由后端 `scan_model_folders()` **实扫** `diffusion_models` / `text_encoders` / `vae` 三个目录得出，标「推荐」（H3 官方组件）或「非 H3 组件，可能无法加载」；5 个加载器节点新增可选 `model_name` 输入并由 runtime core 透传 | ✅ 实测四个下拉都填满真实候选（含 `minimax_h3_ref2va_pruned_int8_convrot.safetensors` 19.53GB 等），并在模型清单里正确区分推荐项 |
| 12 | 增加全局提示词输入框，也可以 @参考素材 | 新增全局提示词框；`@` 提及支持**全局作用域**——前端 `applyGlobalMentions()` 与后端 `_bind_pool_entry()` 双路保证，**对所有镜头绑定并启用** | ✅ 全局提示词写 `@car_interior_white` → 两个镜头的「图片1」都被绑定并启用 |
| 13 | 确认全局提示词、分镜提示词、分镜提示词中的选项能否成功拼接 | 新增 `control_desk_prompt.py`：`merge_prompt_text()` 合并全局与本镜；`build_director_inputs()` 统一构造导演稿；建图与**只读预览接口 `POST /h3sd/prompt-preview`** 共用同一套解析 | ✅ 预览接口返回 7 段 sections + 真实内核提示词，`@car_interior_white` 被内核解析为 `<Picture 1>` |

### 三之三之一｜原工作流两个下拉的对应关系

| 作者原工作流 | 本工作台 | 取值 |
|------------|---------|------|
| **生成时更看重什么** | **生成策略**（scheduler） | 官方基准 / 更自然 / 更锐利 / 更稳 等 |
| **参考图如何放进画面** | **参考素材策略**（reference_quality） | `match`（跟随画布）/ `max`（高保真但更慢） |

两项都出现在**全局参数**与**本镜覆盖**里，可分别设置。

### 三之三之二｜抖动问题（#4）的真实出片取证

这一条没有只看代码，而是**跑了一趟真实生成**再取证。

| 项 | 实测值 |
|----|--------|
| prompt_id | `6fdeb040-986f-43db-b9b6-cee3e6d8ec04` |
| 路线 / 模式 | `ref2va_turbo_4` / 多参（Ref2VA） |
| 参数 | 480p · 5.0s · 4 步 Turbo · 16:9（864×480，24fps，120 帧） |
| 端到端耗时 | **77.41 秒** |
| 产物 | `E001_S001_SH0003_T01_5.0s_4step_00002_.mp4`（1 296 997 B ≈ 1.24 MB） |

**抖动消失的证据**（`GET /history`）：

```json

"outputs": {

  "1.0.0.shot3_quality_master_exporter": {

    "h3sd_videos": [{

      "filename": "E001_S001_SH0003_T01_5.0s_4step_00002_.mp4",

      "subfolder": "H3ShotDesk\\未命名项目",

      "type": "output",

      "metadata": {"kind": "video", "width": 864, "height": 480, "duration": 5.0, "fps": 24.0, "frame_count": 120}

    }]

  }

}

```

* 整份 history 里 **没有 `images`、没有 `animated`、没有 `gifs`**——

  ComfyUI 前端 `setOutputsByLocatorId()` 只认 `ui.images`，

  拿不到图片就不会在节点下方挂 `video-preview` 的 `<video loop>`，

  **画布右下角那块不停抖动的缩略图因此不会出现**。

* 浏览器里整页只剩 **1 个 `<video>`**，就是工作台自己的「本镜成片」播放器

  （带 `controls`、**没有 `loop`**），不会自动循环播放。

### 三之三之三｜为此挖出来的第二个真实缺陷（并已修复）

上面的方案第一版是「把整个 `ui` 删掉」，结果**引入了新问题**：

ComfyUI 只在节点有 `ui` 时才发 `executed` 事件，

`ui` 整个删掉 → 前端收不到成片信息 → 工作台「本镜成片」永远停在上一条片子。

| 项 | 结论 |
|----|------|
| 现象 | 真实出片后，「本镜成片」仍显示上一轮的老片子（`..._00006_.mp4`），新片子没出现 |
| 根因 1 | `ui` 整个删掉 → `len(output_ui) == 0` → ComfyUI 不发 `executed` 事件（`execution.py:575`） |
| 根因 2 | `PreviewVideo` 把结果存在 **`values`** 上，不是 `images`；只有 `as_dict()` 之后才是 `{"images": [...], "animated": True}`。直接取 `ui.images` 恒为 `None` |
| 修复 | `_preview_images()` 统一按 `as_dict()` 取值；成片信息**换键**放进 `ui.h3sd_videos`——画布只认 `ui.images`，所以画布不渲染预览；工作台改从 `h3sd_videos` 读（前端 `collectOutputVideos`） |
| 回归测试 | `t19_without_ui_preview_strips_ui_but_keeps_data` 覆盖两种形态：`PreviewVideo` 对象与 dict 形式的 `ui` |
| 实测 | 重新出片后，「本镜成片」立刻显示 `E001_S001_SH0003_T01_5.0s_4step_00002_.mp4` + 下载链接；同时 history 里依然没有 `images`/`animated` |

---

## 三之四、本轮 8 条反馈的修复与验收（2026-11-18）

用户提出 8 条反馈，全部落地。验收用**独立项目「验收测试」**做实机出片，

**不污染**用户真实的「未命名项目」（13 条成片原样保留）。

| # | 反馈 | 修复 | 实测结论 |
|---|------|------|---------|
| 1 | 本镜成片预览框显示的是**第一次**生成的影片 | 成片信息改由**后端记账**提供（`control_desk_outputs.record_output` 登记「镜号 → 成片文件」），工作台按镜号回填；回填**按时间正序**写、**旧记录不许盖掉新记录**；打开工作台时先按当前项目对齐一次账本 | ✅ 第一轮出片后显示 `_00001_`，第二轮出片后**自动切到 `_00002_`**（见「三之四之一」） |
| 2 | ①提示词拼接自动转成 H3 语法 ②预览移到最下方 | 预览按官方 H3 语法编译：`@别名` → `<Picture N>`，附**对照表**与**对齐指令行**；抽屉挪到编辑列**最下方** | ✅ `POST /h3sd/prompt-preview` 实测 `@主角` → `<Picture 1>`，`token_map` 正确；编辑列滚到底可见「提示词拼接预览（H3 语法）」 |
| 3 | 缩略图还在抖 | 导出节点**彻底不产生 `ui`**（`io.NodeOutput(*result.args, ui=None)`），ComfyUI 不再发该节点的 `executed`，画布不再挂输出预览面板 | ✅ 成片后画布节点下方**不再出现输出预览面板**；成片信息改由账本提供，接口不依赖事件 |
| 4 | ①新增分镜没继承素材 ②只选中素材就绑定了 | 新增分镜**继承当前分镜的素材绑定**；素材库里**点卡片只是选中**，点「填入」才绑定 | ✅ 点卡片后左栏仍显示「— 未绑定 —」；界面顶部有「点卡片只是选中，点填入才会绑定」提示 |
| 5 | 要两条进度条 | 底栏两条：**本镜**（当前镜的采样比例）/ **全部 N 镜**（按步数加权） | ✅ 实测采样过程中 **25% → 67% → 100%**，两条都真实推进（见「三之四之二」） |
| 6 | 模型与运行档位 | 删除「生成路线」菜单，改为**六个下拉全手动选取**；Turbo 权重**可留空**；参数步数超上限**按上限跑不报错**；括号标注**自动识别** | ✅ 模型面板实测六个下拉；标注「（内核默认）」「（非 H3 组件）」「（8步上限）」「（4步上限）」自动出现 |
| 7 | 成片库要多选删除、只显示本项目 | 成片库默认**只看当前项目**（可切「全部项目」），每张卡片带复选框 + 全选/全不选 + **批量删除** | ✅ 成片库实测只列「验收测试」的 2 条；全选后「已选 2 项 / 删除所选（2）」，确认后文件与索引都清空，**未命名项目 13 条未受影响** |
| 8 | 删除第几集第几场输入框；项目选择器；新输出命名 | 集/场输入框删除；项目名输入框移到**整屏左上角**（可新建/选择已有项目）；输出命名去掉 `E001_S001_` | ✅ 集/场输入框已消失；左上角有项目名输入框 + 已有项目下拉 + 「新建项目」；成片落盘为 `H3ShotDesk/验收测试/SH0001_5.0s_12step_00001_.mp4` |

### 三之四之一｜实机出片两轮（真实成片，非模拟）

| 项 | 第一轮 | 第二轮 |
|----|--------|--------|
| 项目 | 验收测试 | 验收测试 |
| 镜头 | 镜头1（多参，绑 `car_interior_white.jpeg`） | 同上 |
| 参数 | 480p · 5.0s · 12 步 · 16:9 | 同上 |
| 落盘文件 | `SH0001_5.0s_12step_00001_.mp4`（2 211 170 B） | `SH0001_5.0s_12step_00002_.mp4`（2 014 067 B） |
| 记账接口 | `GET /h3sd/outputs/recent` 返回 `shot_index=1 / project=验收测试` | 同上，**且最新的一条排在最前** |
| 本镜成片 | 显示 `_00001_` | **显示 `_00002_`**（修复前停在 `_00001_`） |

### 三之四之二｜进度条实测采样

第二轮生成过程中，底栏两条进度的采样值：

| 时刻 | 本镜 | 全部 1 镜 | 说明 |
|------|------|-----------|------|
| 采样开始 | 0% | 2% | 加载阶段不假装 100% |
| 采样中 | **25%** | **25%** | 3/12 步 |
| 采样中 | **67%** | **67%** | 8/12 步 |
| 采样结束 | 100% | 100% | |

### 三之四之三｜验收过程中挖出来的四个真实缺陷（都已修）

| # | 现象 | 根因 | 修复 |
|---|------|------|------|
| A | **总进度一直卡在 2%** | `buildRunPlan()` 返回的是 `{shots:[…]}`，而进度统计读的是 `runtime.plan.steps` → 计划步数恒为空 → 总进度退回固定起步值 | 计划字段统一为 `steps`；新增断言 `test_web_ui_contract.mjs`（计划必须含 `steps`） |
| B | **本镜进度在加载期就显示 100%** | ComfyUI 的 `progress_state` 里，普通节点「结束」时写的是 `value=max=1`；按 `value/max` 取最大值，几个加载节点一跑完本镜就满格 | 只有 `max > 1` 的节点（采样节点，max=步数）才计入采样进度，其余节点只用来判断「哪一镜在忙」 |
| C | **本镜成片停在第一次的影片** | ①服务端 `recent_outputs` 按时间**倒序**返回，前端按同序逐条写入 → **最旧那条最后落地**；②前端传的 `since` 是 ISO(UTC)，后端 `strptime` 不认这种格式 → 过滤整个失效，每轮都把历史成片全拉回来 | 前端按时间**正序**回填 + 记录带时间戳、**旧记录不许盖掉新记录**；后端 `_parse_since` 支持 ISO(UTC)（`datetime.fromisoformat`） |
| D | 成片库里删掉成片后，**成片记账还留着** | 删除只清了成片库索引，没清账本 → 「本镜成片」会指向一个已删的文件 | `control_desk_outputs.forget_outputs()`；`delete_entry()` 删除成功后联动清理账本 |

### 三之四之四｜验收之后的清理

- 「验收测试」项目里的 2 条成片**通过成片库的批量删除功能删掉**（顺带验证了 #7①），磁盘与索引均已清空；

- 成片记账里的残留记录同步清空（`outputs.json` 现为空数组）；

- 用户的工作台状态**已复原**：项目名回到「未命名项目」、「本次生成」恢复全选 4 镜、

  镜头2 的提示词 `@image_flux3_klein_distilled_image_edit_00022_ 在中控台上蹦蹦跳跳` 原样保留；

- 空的 `output/H3ShotDesk/验收测试/` 目录因在工作区外、删除被安全策略拦下，**目录里已无任何文件**。

> **镜头1 的提示词在验收时被覆盖过一次**：验收用的是镜头1，原提示词已被测试文案覆盖，

> 现已按「镜头3 / 镜头4」的同样状态**清空**（磁盘上 2026-11-17 20:40 保存的那份工作流里，

> 镜头1 的提示词本就是空的）。需要的话直接重写即可。

---

## 四、缺陷修复记录

实机验证过程中发现并修复了 **11 个真实缺陷**。每一个都是先在浏览器里复现，再改代码，再重新验证。

（第 10 条是用户追问「保存中」时挖出来的，详见「三之二 · 修 7」；

第 11 条是修 #4 抖动时自己引入又挖出来的，详见「三之三之三」。）

| # | 现象 | 根因 | 修复 |
|---|------|------|------|
| 1 | 成片库先打开时遮罩退化成普通块级元素，弹层错位 | `.h3sd-modal` 公共样式只写在 `h3sd_materials.js` | 公共样式提到 `h3sd_common.js` 的 `ensureModalStyles()`（style id `h3sd-modal-style`），两个面板各自先调用 |
| 2 | 素材卡被压成 2 px 高的细条 | `.h3sd-file-card` 带 `overflow:hidden`，grid 自动行轨道被最小尺寸压到 0 | 改 `grid-auto-rows:max-content` + 卡片自身 `display:grid;grid-template-rows:96px auto auto`；修复后实测 188×146、缩略图 186×96 |
| 3 | 「图片库」计数恒为 0；导入的素材在下拉框里不出现；上传 `accept` 误设为 `audio/*` | 页签键用复数 `images/videos/audios`，素材池条目用单数 `image/video/audio`，两边直接匹配 | 新增 `ASSET_GROUP_BY_KIND` / `assetGroupForKind` / `MEDIA_KIND_BY_TAB` / `mediaKindFor`，统一归一 |
| 4 | `@别名` 自动绑定永远失效 | `firstFreeSlot(assets, entry.kind)` 取 `assets["image"]` 恒为 `undefined` | 经 `assetGroupForKind` 映射后再取槽位 |
| 5 | 逐镜「本次生成」勾选不更新计划 | 镜头卡 `click` 冒泡到 `setActive()` → `renderTrack()` 重建整条轨 → 复选框被替换，`change` 落不到监听器 | 卡片 click 处理里跳过 `.h3sd-plan-check` |
| 6 | 导入 / 删除的成功提示被 `renderList()` 覆盖 | 渲染顺序问题 | 调整写入顺序 |
| 7 | 删除镜头时原生 `confirm` 永久阻塞整个 ComfyUI 前端，自动化工具点不掉 | 用了 `window.confirm` / `window.alert` | 新增 `confirmDialog()` / `alertDialog()` 面板内弹窗，替换全部 12 处原生弹窗 |
| 8 | **全局参数抽屉整个不渲染** | `h3_shot_desk.js` 用了 `GPU_PROFILES` 却没有 import → 运行到 `renderInspector()` 抛 `ReferenceError` | 补上 import；并新增 `tests/test_web_imports.mjs` 把这类错误**锁死** |
| 9 | 「低显存预设」写入 8 步，但前后端步数白名单是 `(10,12,15,20)` | 预设与白名单不一致，后端会拒绝 | 前后端白名单同步加入 `8`；预设按钮改为 `await alertDialog(...)` |
| 11 | 修 #4 抖动时把 `ui` 整个删掉 → 出片后工作台「本镜成片」仍停在上一条片子 | ① ComfyUI 只在节点有 `ui` 时才发 `executed` 事件；② `PreviewVideo` 的结果在 `values` 上，不在 `images` 上 | 成片信息换键放进 `ui.h3sd_videos`（画布只认 `ui.images`，所以不渲染循环预览）；取值统一走 `as_dict()`；详见「三之三之三」 |

### 4.2 界面按反馈调整（非缺陷）

| 反馈 | 调整 |
|------|------|
| 左侧素材位显示的是「主角身份」这类角色名，不是编号 | 改为编号：**图片1…图片9 / 视频1…视频3 / 声音1…声音3 / 首帧 / 尾帧**，与作者原工作流的节点标题（`@参考图1 / 参考视频1 / @参考声音1`）一致。角色名降级为卡片上的「用途」小标签——它对应提示词语义 `【已连接参考图】<Picture 1>：主角身份`，**后端逻辑未动**。（本轮又按反馈把「用途」小标签从界面上移除，后端语义保留。） |
| 顶栏「素材库」打开的是浏览目录、按分类选文件的导入界面 | 新增 `web/h3sd_pool.js`：顶栏「素材库」改为显示**已上传的素材**（缩略图 + 文件名 + `@别名`），支持搜索、类型筛选、「填入位置」下拉（17 个槽位）、点一下填入、上传新文件、移出素材库。批量导入目录浏览仍留在左栏「图片库 N」计数位（分工不变）。 |
| 选中素材后左侧看不到内容 | 左侧缩略图从 60×52 放大到 92×88 并去掉懒加载；素材位卡片主标题改为编号；左侧栏宽 270→320px（窄屏）/ 330–400px（宽屏）。 |
| `uploadAsset()` 写死图片类型、也不返回别名 | 新增 `detectMediaKind()`（按扩展名 + MIME 判断 image/video/audio），`uploadAsset()` 自动判类型并返回 `alias`。 |

### 4.1 关于缺陷 8 的补充

`node --check` **抓不到**「用了某个常量但忘了 import」——那类错误是运行到那一行才抛的

`ReferenceError`。本次正是浏览器实机验证抓出来的。

因此新增 `tests/test_web_imports.mjs`，它会：

1. 比对每个前端文件的 import 名 vs 来源模块的 export 名；

2. 扫出文件里用到的全大写常量，确认它要么被 import、要么本地定义

   （解析时会正确跳过字符串、正则字面量与注释，避免误报）；

3. 校验关键常量确实被主界面 import。

**该检查器已做负向验证**：把 `GPU_PROFILES` 的 import 从副本里删掉后，检查器如期报出

```

[FAIL] h3_shot_desk.js 使用了常量 GPU_PROFILES，但既没有 import 也没有本地定义

[FAIL] h3_shot_desk.js 必须 import GPU_PROFILES

```

---

## 五、自动化测试结果

### 5.1 Python 单元测试

```

> python tests/test_control_desk.py

共 63 项，失败 0 项

```

覆盖：默认状态往返、v1→v2 迁移、run_plan 选镜、同批次尾帧承接、跨次运行尾帧承接、

尾帧缺失时报错、`@提及` 自动启用素材、计划摘要、素材目录列举与导入、

素材池 ID 归一、成片库分类、成片库索引与删除、GPU 档位覆盖 4070、

显卡家族识别、按显存的卸载策略、8 步低显存状态被接受、

**默认镜头模式为多参**、**文生模式带参考素材被拒绝**、

**多参模式无参考素材被拒绝**、**多参模式确实建出参考链**、

**三条生成路线可选择**、**Turbo 路线与模式冲突被拦截**、**Ref2VA Turbo 走 4 步**、

**模型清单报告权重文件**，

**模型目录实扫四类候选**、**推荐项标注**、**全局提示词并入本镜**、

**本镜覆盖 scheduler / reference_quality**、**建图传入合并后的提示词**、

**提示词预览分段**、**全局 @素材 对全部镜头生效**、

**runtime 透传 model_files**、**gpu_profile 强制自动检测GPU**、**分辨率 6 档**、

**外部目录导入不覆盖同名文件**、**目录不存在报错**、

**成片 UI 预览剥离但成片信息保留**。

本轮新增 **T23–T29 共 17 项**（导演包往返、第三方包与 v5 时间轴识别、

轻量稿按文件名匹配素材、三选项 → H3 声明句、未选素材不产生句子、

预览 = 运行期逐字相同、素材落项目子目录、素材删除删盘、

Turbo 双桶与步数上限、官方六段与任务类型与保留标记、官方切镜句式、

官方旁白句式、静音链路）。

### 5.2 前端类型映射与编号命名测试（Node）

```

> node tests/test_web_kinds.mjs

共 8 项，失败 0 项

```

其中两项专门锁定素材位编号：编号与原工作流一一对应（图片1…图片9 / 视频1…视频3 / 声音1…声音3），

关键帧为「首帧 / 尾帧」。

### 5.3 前端导入一致性测试（Node）

```

> node tests/test_web_imports.mjs

共 219 项，失败 0 项

```

### 5.4 界面契约测试（Node）

```

> node tests/test_web_ui_contract.mjs

共 195 项，失败 0 项

```

把用户实测提出的硬要求写成源码级断言，防止以后改界面时回退：

入口卡没有「生成」按钮、入口卡结构与原版一致（模式条 / 启用素材卡 / 参数摘要 / 紧凑进度条）、

素材位不出现「用途：」、进度条订阅 7 个原生队列事件、模型面板常驻且可手动换模型、

参考素材不生效必须有提示、默认镜头模式是多参、入口卡尺寸 520×330 / 高度 286、

Turbo 路线的固定步数在界面上一致（`effectiveStepsLabel` 的行为断言）、

运行状态不再出现假的「保存中」且严格按 prompt_id 归属本轮（7 组行为断言，

按前端真实的派发形状喂事件：`executing` 的 detail 是节点 id 而不是消息体）；

本轮新增第 10 节，覆盖 13 条反馈：任意目录导入、导入即绑定、素材移除、

入口卡就地更新、6 档分辨率、加速策略只留一处、四个模型下拉、

全局提示词与 @素材、提示词分段预览、批量生成镜头计数、

以及「成片信息走 `h3sd_videos`」这条不回归的断言。

本轮新增**第 14 节**，把 A–G 七节的界面契约写成断言：

预览只渲染最终提示词（不再分段展示拼接过程）、三选项面板的位置与字段、

Turbo 双下拉、素材批量删除（含「删盘」与「只解绑」两种文案）、

全局与逐镜静音、导演包导出/导入接口。

### 5.4b 导演稿技能包校验（本轮新增）

```

> python tools/validate_director_skill.py

导演稿技能包校验通过：223 项检查，0 个错误

```

它不复述一套自己的规则，而是**直接引用运行期的官方枚举**

（`TASK_TYPES` / `PROMPT_SECTIONS` / `VISUAL_RETENTION_MARKERS` /

`AUDIO_RETENTION_MARKERS`），因此「技能里写的」与「运行期认的」不可能走偏。

校验内容：SKILL 的 frontmatter 与必备章节、参考文件里两套枚举是否齐全、

`examples/` 里每份示例的段序、任务类型前缀、保留标记、切镜句式、台词标签、

三选项用途与素材 id 的对应关系。

> 另做过一次负向验证：故意喂进「非法任务类型 / 非法保留标记 / 非官方切镜句式 /

> 标签少空格 / 台词没进 `<d>` / usage 引用了不存在的素材 id」，

> 校验器逐条报出，没有漏网。

### 5.5 JS 语法检查

```

[OK] h3sd_common.js   [OK] h3sd_library.js

[OK] h3sd_materials.js [OK] h3sd_pool.js   [OK] h3_shot_desk.js

```

### 5.6 导入冒烟（对 0.44 实际服务器）

```

> python tools/smoke_import.py --url http://127.0.0.1:8188

[ok] H3ShotDesk 已注册，输出：['VIDEO', 'IMAGE', 'AUDIO', 'STRING', 'STRING']

[ok] 25 个 H3SD_* 内部节点已注册

[warn] 目标环境存在同名第三方节点（未由本扩展注册）：['LtoJ_AssetBatchExpander', ...]

[PASS] 导入冒烟通过

```

节点清单实测 **26 个**（`H3ShotDesk` + 25 个 `H3SD_*`），`/object_info` 逐一核对通过。

`[warn]` 是作者其它扩展的节点，与本项目 ID 不冲突。

### 5.7 实机接口校验（对 0.44 实际服务器）

```

> python tools/live_check.py --url http://127.0.0.1:8188

[ok] 公共节点已注册

[ok] 素材目录接口｜450 个图片素材，166 个子目录

[ok] 批量导入接口｜car_interior_white.jpeg → m1

[ok] 成片库列表接口｜{'shot': 92, 'full_film': 0, 'total': 92}

[ok] 成片库重建索引｜扫描到 92 条

[ok] 总控台任务已入队｜c29bcc38-…

[ok] 展开图执行路径（错误来自展开后的导演台）｜请填写镜头内容｜展开节点命中：True

[ok] 低显存状态任务已入队｜f68007f9-…

[ok] 低显存状态被后端接受（8步 + 4070S 档位）｜请填写镜头内容｜展开节点命中：True｜白名单拒绝：False

全部通过

```

「展开图执行路径」这一项的设计意图值得说明：提交一个**提示词为空**的总控台任务，

期望报错来自展开后的导演台节点（`h3_five_mode_nodes.py`），

而不是总控台自身。这样才能证明「状态 → 展开图 → 执行」整条链路真的通了，

而不是只到建图就停住。

### 5.8 模型信息接口实测

```

> GET http://127.0.0.1:8188/h3sd/model-info?route=ref2va_turbo_4&mode=Ref2VA

routes: standard/, fl2va_turbo_8/8, ref2va_turbo_4/4

files: 生成主模型=19.53GB; 语言核心=14.61GB; 视觉核心（视频VAE）=4.85GB;

       声音核心（音频VAE）=0.56GB; Turbo LoRA=1.82GB

```

---

## 六、低显存适配（P8）验收

针对本机 12 GB 显存 + 19.53 GB INT8 模型的情况：

| 改动 | 位置 | 验收 |
|------|------|------|
| 新增 `RTX 4070 SUPER 12GB` / `RTX 4070 12GB` 档位 | `core.py` `GPU_CHOICES` | ✅ 面板下拉可见并可选；`t10_gpu_profiles_cover_4070` 通过 |
| `_gpu_family()` 识别 4070 系 | `core.py` | ✅ `t10b_gpu_family_detection` 通过 |
| 新增 ≤16 GB 的 `tight_offload`「12GB紧致卸载」策略 | `core.py` `select_runtime_memory_strategy` | ✅ `t10c_memory_strategy_by_vram` 通过 |
| 「运行档位」由自由文本改为下拉 | `h3_shot_desk.js` | ✅ 面板实测 8 个选项 |
| 新增「低显存预设」按钮（360p / 8 步） | `h3_shot_desk.js` | ✅ 点击后仪表盘显示「360p / 5s … 8步」，并弹出面板内提示 |
| 步数白名单加入 8 | `control_desk_state.py` / `h3sd_common.js` | ✅ `t10d_low_vram_steps_are_allowed` + live_check 第 9 项 |
| **按用户反馈删除「运行档位（显卡）」与「低显存预设」两个入口** | `h3_shot_desk.js` / `control_desk_state.py` | ✅ 模型面板只剩「生成路线 / 加速策略 / 四个模型下拉」；后端 `gpu_profile` 强制「自动检测GPU」（对应单元测试「gpu_profile 强制自动检测GPU」通过） |

**内核本身没有降级**：仍然固定 INT8 ConvRot。显存策略只影响提示与报告，不切换模型精度——

这与作者原设计一致，避免不同机器跑出不同结果；需要换权重时用模型面板里的四个组件下拉。

---

## 六之二、真实出片验证（本轮新增，E1 烟测通过）

此前「真实 H3 出片」一直记为「未验证（硬件受限）」。本轮新增的 `ref2va_turbo_4` 路线

（4 步 + Turbo LoRA）把这条限制绕过去了，**在 12 GB 显存上真实出了一条片**。

### 复现步骤（全部走界面）

1. 左栏「图片库 0」→ 批量导入面板 → 勾选 `car_interior_white.jpeg` → 「加入素材池」（计数变「图片库 1」）

2. 「参考图」页签 → 「图片1」下拉选 `@car_interior_white` → 打开开关（`aria-pressed="true"`，缩略图出现）

3. 提示词填：`参考 @car_interior_white 的汽车内饰，画面缓慢向前推进，暖色光线，无人声，结尾定格在中控台。`

4. 模型面板「生成路线（模型）」选 **H3 Ref2VA 4步 Turbo（多参专用）**

5. 点「开始生成」

### 服务端实测日志

```

Requested to load MiniMaxH3VideoVAE

Model MiniMaxH3TEModel_ prepared for dynamic VRAM loading. 14956MB Staged.

Model MiniMaxH3 prepared for dynamic VRAM loading. 19995MB Staged. 208 patches attached.

  0%|          | 0/4 [00:00<?, ?it/s]

  0%|          | 0/4 [00:14<?, ?it/s,   Model Initializing ...  ]

 25%|▕▏▎▍▌▋▊▉█| 1/4 [00:14<00:42, 14.27s/it,  Model Initialization complete!  ]

 50%|████▌    | 2/4 [00:19<00:19,  9.50s/it]

100%|████████| 4/4 [00:37<00:00,  9.44s/it]

Prompt executed in 83.11 seconds

```

### 结果

| 项 | 实测值 |
|----|--------|
| 产物 | `ComfyUI/output/H3ShotDesk/未命名项目/E001_S001_SH0001_T01_5.0s_4step_00001_.mp4`（1 897 271 B ≈ 1.81 MB） |
| 文件名里的 `4step` | 证明跑的是 `ref2va_turbo_4` 的 **4 步**采样，不是全局的 12 步 |
| 采样步数 | 服务端 `0/4 → 4/4`，共 4 步 |
| 端到端耗时 | **83.11 秒**（含 14 秒模型初始化） |
| 分辨率 / 时长 | 480p / 5.0s / 16:9 |
| 画面内容 | **汽车内饰**（方向盘、仪表台、两个出风口、中控旋钮、档杆）——与参考图 `car_interior_white.jpeg` 一致 |
| 成片库 | 重建索引后条目数 **92 → 93**，新成片已被收录 |
| 工作台结果区 | 「本镜成片」面板出现该片的 `<video>` 播放器与「下载」链接 |

**结论**：12 GB 显存 + 19.53 GB INT8 主模型这条链路，在 **Ref2VA 4 步 Turbo 路线**下真实可用；

参考素材确实进了模型，成片画面与参考图一致。

> **仍未验证**：标准路线（12/20 步）在同一台机器上的真实出片质量——步数太多，

> 预计仍然极慢或 OOM。成片**质量**本身（画面对不对味、音频对不对）需要人工看片，

> 文档只记录客观事实，不代替主观评价。

---

## 七、命名独立性核对

| 项目 | 要求 | 实测 |
|------|------|------|
| 扩展目录 | `h3_shot_desk` | ✅ |
| 公共节点 | `H3ShotDesk` | ✅ `/object_info` 中存在 |
| 内部节点 | `H3SD_*` | ✅ 25 个 |
| 前端脚本 | `h3_shot_desk.js` / `h3sd_*.js` | ✅ 5 个 |
| CSS 类名 | `.h3sd-*` | ✅ |
| 品牌 | `H3分镜工作台` | ✅ |
| 状态 schema | `h3-shot-desk/*` | ✅ `h3-shot-desk/control-desk-v2.0` |
| HTTP 路由 | `/h3sd/*` | ✅ 同时挂在 `/api/h3sd/*` |
| 用户数据 | `ComfyUI/user/h3sd/` | ✅ |
| 工作流 | `H3_分镜总控台.json` | ✅ |

**兼容别名核对**：`/object_info` 中**不存在** `LtoJ_H3UnifiedControlDesk`。

目标环境里另有 80 个 `LtoJ_*` 节点，属于作者的其它扩展

（`manga_studio_nodes` / `comfyui_minimaxh3_director` / `ComfyUI-H3-LongVideo`），

**本次未做任何改动**，与本项目并存且节点 ID 不冲突。

作者推广图片与推广弹窗**未迁移**；署名只出现在 `README.md`。

---

## 八、明确「未验证」的项

以下内容**没有**通过实测，验收时不应视为已完成：

1. **标准路线（12/20 步）的真实出片质量** —— 未验证（硬件受限）。

   已验证出片的是 `ref2va_turbo_4`（4 步）路线；标准路线在 12 GB 显存上预计仍然极慢或 OOM。

2. **成片库拼接合并片** —— 按需求确认**不实现**。

   磁盘上已存在的 `FULL_FILM` 文件会被识别并单独归类，但本扩展不会生成合并片。

3. **`seedvr2` 超分权重** —— 未随扩展复制到 0.44 环境（属项目范围外的运维动作，需单独确认）。

4. **组合型素材下拉的实时性** —— `H3SD_ReferenceImageUpload` 等 Combo 在 ComfyUI

   **启动时**读取输入目录，新上传的文件不在选项里（启动时快照）。

   批量导入面板走本扩展自己的 `/h3sd/materials/files` 接口，不受此限制。

5. **成片的主观质量** —— 本文档只记录客观事实（是否出片、步数、耗时、画面与参考图是否一致），

   不代替对画风、音频的主观评价。

6. **进度条在「采样中」的中间百分比** —— 已验证 `progress` 事件能被正确换算并驱动进度条

   （实测 `H3 正在生成画面 96%`）；但由于 H3 只有 4 步、采样窗口只有 37 秒，

   更细的中间百分比没有逐档采样留证。

7. **画布节点预览的「无动画」形态** —— 本轮验证的是「画布不再出现循环播放的 `<video loop>`」

   （history 里已无 `ui.images`，整页只剩工作台自己的播放器）。

   成片缩略图因此**不再自动显示在节点下方**，要看片请用工作台「本镜成片」或成片库——

   这是「去掉抖动」的取舍，未验证用户是否更希望保留静态首帧预览。

8. **官方提示词指南的原文直连** —— `huggingface.co` 在本机不通（`web_fetch` 两次均失败），

   规范内容取自官方文档的**搜索快照**，并与官方仓库里的节点实现

   （`comfy_extras/nodes_minimax_h3.py`）交叉核对；第三方解读只作旁证。

   若官方后续修订语法，工作台的枚举需要跟着更新。

9. **导演包的「第三方成品包」真实导入** —— 代码路径已用**构造出来的第三方包结构**验证

   （`minimax-h3-director-pack` 与 v5 时间轴各一条用例），但**没有**拿第三方插件

   真实导出的 zip 走过一遍；第三方包结构若有变化，需要按实际样本再对齐。

10. **界面上的手动交互** —— 本轮实机验收走的是 **HTTP 接口 + 真实生成**，

    界面部分（顶栏的「导出/导入导演包」按钮、素材库的多选删除、三选项面板的点选）

    由 `test_web_ui_contract.mjs` 的源码级断言覆盖，**没有逐个按钮点过去**。

---

## 九、遗留清理项（需用户决定，本项目未擅自处理）

`<ComfyUI 安装目录>\user\default\workflows\H3_多参.json`

是作者原扩展遗留的工作流文件，内部全部使用 `LtoJ_*` 节点类型。

本项目**没有**覆盖或删除它。等作者原扩展被移除后，这个文件将无法打开，

可由用户自行决定删除或保留。

---

## 十、复现验收的命令

```powershell

$env:PYTHONIOENCODING='utf-8'

$PY = "python"   # 或你的 ComfyUI 内嵌 Python

# 装扩展（自动识别 ComfyUI 目录）

powershell -ExecutionPolicy Bypass -File "custom_nodes\h3_shot_director\install.ps1"

# 重启 ComfyUI 后跑测试（零依赖跑器，装了 pytest 也能用 pytest tests/）

& $PY "tests\run_tests.py"

# 实际会加载的模型文件清单

Invoke-RestMethod "http://127.0.0.1:8188/h3sd/model-info?route=ref2va_turbo_4&mode=Ref2VA"

# 本轮新增的两个本机接口

Invoke-WebRequest -Method Post -Uri "http://127.0.0.1:8188/h3sd/director-pack/export" `

  -ContentType "application/json" -Body '{"state": <状态 JSON>, "project": "验收"}' -OutFile pack.zip

Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8188/h3sd/director-pack/import" `

  -ContentType "application/zip" -InFile pack.zip

# 第三轮：项目快照的三个接口

Invoke-RestMethod "http://127.0.0.1:8188/h3sd/projects"

Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8188/h3sd/projects/save" `

  -ContentType "application/json" -Body '{"name": "验收", "state": <状态 JSON>}'

Invoke-RestMethod "http://127.0.0.1:8188/h3sd/projects/load?name=验收"

# 第三轮：节点显示名与分类（27 个已注册节点）

(Invoke-RestMethod "http://127.0.0.1:8188/object_info").PSObject.Properties |

  Where-Object { $_.Name -like "H3SD*" -or $_.Name -eq "H3ShotDesk" } |

  ForEach-Object { "$($_.Name)  $($_.Value.display_name)  [$($_.Value.category)]" }

```

> 重启 ComfyUI 时若要把日志重定向到文件，记得带上 UTF-8：

> `PYTHONIOENCODING=utf-8` 且 `PYTHONUTF8=1`，否则第三方节点（`rgthree-comfy`）

> 打印 emoji 会触发 GBK 编码错误并让 ComfyUI 起不来。

> 重定向必须用 `Start-Process -RedirectStandardOutput/-RedirectStandardError`；

> 用 `ProcessStartInfo` + 事件回调重定向会因为父进程退出而丢日志并卡住管道。

---

## 十之一、第二轮反馈（A–G 七节）验收记录

日期：2026-11-18。验收对象：本仓库源码（已同步到

`<ComfyUI 安装目录>\custom_nodes\h3_shot_director`，ComfyUI 0.44.0 已重启加载新代码）。

**隔离**：验收用独立项目名 `验收_本轮` / `验收_静音`，产出目录

`output/H3ShotDesk/验收_*`、素材目录 `input/h3sd_import/验收_*` 跑完即清，

成片记账里对应记录同步剔除；用户自己的 `未命名项目`、`验收测试` 与工作流 `H3_多参.json` 未被触碰。

### 10.1 实机验收 7 条（对真实服务器，逐条留证）

| 条 | 内容 | 结果 | 证据 |
|----|------|------|------|
| ① | **导演包导出 → 导入往返** | ✅ | 导出返回 `application/zip`（4,244,737 字节）；包内 `pack.json` / `timeline.json` / `shared_params/shared_params.json` / `asset_groups/01/group.json` 与 2 个参考实体齐全；`group.json` 里六段提示词与用途标注 `{"character":["m1"],"background":["m2"],"ambient":["m3"]}` 都在。导入报告：**镜头 1、素材 3、缺失 0**；默认**不覆盖全局设置**（`globals_kept`）；导入后三选项落位、提示词复原（`男孩在书房里回头看狗`）、素材落在 `h3sd_import/验收_本轮/` 下 |
| ② | **提示词预览 = 最终提示词** | ✅ | `POST /h3sd/prompt-preview` 返回 1198 字；用**同一份状态**走运行期内核（`build_reference_pack` → `build_balanced_chinese_prompt`）得到 1198 字，**逐字相同** |
| ③ | **三选项 → H3 声明句** | ✅ | 预览里同时出现：`<Subject 1> … defined by <Picture 1>`、`is the background reference for this shot`、`is the ambience reference for this shot`；保留标记 `fully_preserved` 与 `weak_reference` 齐备；保留分析写明 `appears in [Shot 1]`；图片各自独立编号 `<Picture 1>` / `<Picture 2>`，音频 `<Audio 1>` |
| ④ | **素材批量导入 → 项目子目录 → 批量删除（删盘）** | ✅ | `POST /h3sd/materials/import` 一次导入 2 份 → `h3sd_import/验收_本轮/batch_a.png`、`batch_b.png`，**文件真的落盘**；`POST /h3sd/materials/delete` 一次删 2 个 → 磁盘上文件**确实消失**（`磁盘还在？False`） |
| ⑤ | **Turbo 双下拉 + LoRA 挂载** | ✅ | `/h3sd/model-info` 同时认得两个桶：多参镜 → `…ref2v_turbo_4step…`、`turbo_step_cap=4`；文生镜 → `…fl2v_turbo_8step…`、`turbo_step_cap=8`。建图两镜：挂的权重分别是 ref2va / fl2va 两份，步数 `[4, 8]`，生成路线 `['fl2va_turbo_8', 'ref2va_turbo_4']` |
| ⑥ | **H3 提示词语法合规** | ✅ | 六段位置 `[0, 311, 592, 953, 1041, 1175]`＝顺序固定；summary 前缀 `reference generation + audio reference` 全在官方枚举内；保留标记 `['fully_preserved','weak_reference','weak_reference']` 全在两套枚举内；无 `<cutoff>` / `<scenetrans>`；禁止项是普通英文句 `Exclusions:`；时间轴切镜为 `At 00:02.500, the shot cuts to …` |
| ⑦ | **静音：不加载声音核心、输出无音轨 mp4** | ✅ | 建图把 `mute=True` 传进 `H3SD_H3RuntimeCore`；**真实出片**：480p / 5s / 4 步 Turbo，**70 秒**，`status=success`，落盘 `SH0001_5.0s_4step_00001_.mp4`；用 PyAV 读轨道 = **`['video']`**（**没有音轨**），时长 5.00s；成片记账写入 1 条 |

合计 **38 项断言，0 失败**。

### 10.2 这一轮实测暴露并修掉的缺陷

| # | 缺陷 | 根因 | 处理 |
|---|------|------|------|
| 1 | **参考声音时长校验直接抛 `KeyError: 'enabled'`** | `_resolve_pool_entry()` 返回的是素材池条目（没有 `enabled` 键），而 `_validate_reference_durations()` 按槽位语义去读 `item["enabled"]` | `_resolve_pool_entry()` 统一补上 `enabled: True`（进入这个函数的本来就是「已启用的槽位」） |
| 2 | **第三方导演稿里的「场景与道具：」拆不出来** | 第三方包用**全角冒号**，拆段函数只认半角 `:` | 拆段同时认 `:` 与 `：` |
| 3 | **导入后多出一个空的占位镜头** | 导入总是把新镜头**追加**到当前镜头后面 | 当前状态还是「默认空壳」时**顶替**它；已有内容时追加，且**绝不覆盖用户自己的镜头**（同号时另起 id） |
| 4 | **轻量导演稿可能把用途标到错的素材上** | 包里的 `m1` 是**包内编号**，直接按 id 匹配本机素材池会撞上同号的另一份素材 | 改成**先按文件名、再按别名**匹配本机素材，id 只作兜底 |
| 5 | **切镜句式不在官方枚举内** | 原来写 `At mm:ss.mmm, cut to …`，官方只认 `the camera/the shot cuts to / transitions to / changes to / switches to` | 改成 `At mm:ss.mmm, the shot cuts to …` |
| 6 | **旁白句式与官方不一致** | 原来写 `Narration, speaking off-screen` | 改成官方固定句 `says in an off-screen voiceover` + 「嘴唇保持闭合」说明 |
| 7 | **基础模式的对齐指令是自写改写句** | 官方对 I2VA/FL2VA/L2VA 规定的是**固定句** | 改成官方原句；`S.SS` 取有效时长两位小数，`N` 取最后一镜编号（预览与运行期同算） |

### 10.3 取舍与说明

- **用途声明写进哪一段**：计划原文要求「独立一段 `usage_declarations:`」，

  但官方全参考格式要求**恰好六段**，两者冲突。最终按官方六段实现：

  用途声明句写进 `subject_definitions`，保留关系写进 `retention_analysis`。

  计划里的 C3 与 F1/F5 在这一点上不可兼得，取 F1/F5（官方结构优先）。

- **旧状态迁移保留素材位的启用标志**：计划原文写的是「清掉旧位的 `enabled`」，

  照做会让**所有老项目的参考素材集体消失**。因此迁移**只新增用途标注**，

  不动启用状态。

- **基础模式结构不变**：F2 审计表没有把基础模式的三段结构标成不合规，

  因此 T2VA/I2VA/FL2VA/L2VA 的三段结构保持原样，只对齐了对齐指令句与切镜句式。

- **节点级向后兼容**：上传节点收到的素材项**含** `role` 键就用显式用途，

  **不含**（旧工作流）才回落按位置派用途；控制台路径**始终显式传 role**。

- **静音不是「不做声音」而是「照常出画、不出音」**：H3 的音画是联合扩散，

  音频潜空间仍会被采样然后丢弃；不加载声音核心、不解码音频、

  `CreateVideo(audio=None)` 输出无音轨 mp4。

### 10.4 官方语法依据

- 全参考模式：`https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md`

- 基础模式：`https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md`

- 官方仓库直连在本机不通（`web_fetch` 失败），规范内容取自官方文档的搜索快照，

  并与官方仓库里的节点实现（`comfy_extras/nodes_minimax_h3.py`）交叉核对；

  第三方解读仅作旁证，不作为唯一依据。

---

## 十之二、第三轮改版验收（2026-11-18，ShotDirector / H3镜导台 + 每镜卸载）

本节记录本轮 6 条需求（5 条改版 + 1 条追加）的**实机**验收过程。

验收环境：ComfyUI 0.44.0（重启后），`127.0.0.1:8188`，浏览器走真实界面操作。

### 10.2.0 同步与重启

```powershell

powershell -ExecutionPolicy Bypass -File "tools\sync_to_comfyui.ps1"

# 同步完成：23 个 Python 模块，7 个前端脚本

# 重启 ComfyUI：python.exe -s main.py --windows-standalone-build --port 8188

```

启动日志：`0.2 seconds: ...\custom_nodes\h3_shot_desk`（扩展加载无异常，无迁移报错）。

### 10.2.1 老目录迁移（只搬不删、幂等）

重启后实测（迁移在扩展 `on_load` 里跑一次）：

| 旧目录 | 迁移前 | 迁移后 |
|--------|--------|--------|
| `output/H3ShotDesk/` | 2 个成片 | **0 个**（成片已在新目录） |
| `output/H3ShotDirector/` | 0 个 | **2 个**（`未命名项目/SH0001…mp4`、`SH0002…mp4`） |
| `input/h3sd_import/` | 2 个文件 | **0 个** |
| `input/H3ShotDirector/` | 0 个 | **2 个** |
| `user/h3sd/` | `library.json` + `outputs.json` | **`outputs.json` 已搬走**；`library.json` 保留在旧目录（旧目录里那份没被删） |
| `user/H3ShotDirector/` | 1 个空索引 | **`library.json`（真实索引）+ `outputs.json`** |

- 新 `library.json` 里的路径前缀已从 `H3ShotDesk/未命名项目/…` 改写成 `H3ShotDirector/未命名项目/…`；

- 全库扫描**没有残留** `H3ShotDesk/` / `h3sd_import/` 前缀；

- 迁移函数在目标目录已存在时**逐文件合并**（同名不覆盖），旧目录里剩下的文件**不删**。

### 10.2.2 需求 1｜「开始生成」→「停止生成」可中断 ✅

| 步骤 | 实测 |
|------|------|
| 造一个占住执行器的慢任务 | `POST /prompt` 排入 `Sleep(1分30秒) → PreviewAny`，`GET /queue` 显示 `running=1` |
| 切到文生模式、点「开始生成」 | 工作台的任务 `25dc7fe9-058d-469d-8854-a67239fdd126` 进入 `pending`（排在慢任务后面） |
| 按钮状态 | 底栏按钮由「开始生成」变为**红色「停止生成」**（`class="h3sd-run stop"`），**没有禁用** |
| 点「停止生成」 | `GET /queue` → `running=1 pending=0`，**工作台那个 prompt 从队列里消失了** |
| 收口 | 按钮回到「再次生成」，总进度归零 |

> 结论：排队中的任务被**真正摘掉**（`POST /queue {delete:[id]}`），

> 运行中的任务走 `POST /interrupt {prompt_id}`（本次验收没有让真实模型跑到一半，

> 因此**「运行中中断」这条分支只做了接口与源码核对，未做真实出片中断**）。

### 10.2.3 需求 2｜「未命名项目」→「待命名项目」 ✅

| 检查 | 实测 |
|------|------|
| 项目名输入框占位符 | `待命名项目`（DOM `placeholder`） |
| 顶栏标题 | 新开时显示 `待命名项目｜第1镜` |
| 未命名时点「开始生成」 | 弹出**「项目未命名」**：`当前是「待命名项目」。请先在左上角给这个项目起个名字，再开始生成。` |
| 后端兜底 | `build_control_desk_graph()` 对空项目名抛 `ValueError: 项目未命名：请先给项目命名再开始生成。` |
| 历史写法 | 状态里的「未命名项目」一律迁移成空名（92 项 Python 用例覆盖） |

### 10.2.4 需求 3｜「保存项目」与项目快照 ✅

| 检查 | 实测 |
|------|------|
| 按钮位置 | 「新建项目」**右边**紧挨着「保存项目」（`button("h3sd-mini", "保存项目")`） |
| 保存 | `POST /api/h3sd/projects/save` → **200**；快照落在 `user/H3ShotDirector/projects.json` |
| 读回 | `GET /h3sd/projects/load?name=实机验收_镜导台` → `saved_at=2026-11-19 06:29:14`、`shots=1`、`unload_between_shots=自动（模式家族变化时）` |
| 下拉框 | 合并列表出现 `实机验收_镜导台（0 个成片｜已保存）`，与 `未命名项目（2 个成片｜未保存）` 并列 |
| 未保存徽标 | 改动后项目框旁出现 `● 未保存`；保存后徽标消失 |
| 空名保存 | `POST /api/h3sd/projects/save {name:""}` → **400** `项目未命名：请先给项目命名再保存项目。` |
| 关闭时问一句 | 点右上角 **×** 弹出三按钮：`保存 / 不保存 / 取消`，正文写清三者含义 |
| 选「不保存」 | 工作台关闭，**节点入口卡回滚成「多参」**（改动前是文生）——「退出不生效」是真的 |

### 10.2.5 需求 4｜进度条后的「本镜 / 全部」已运行时间 ✅

- 底栏两条计时器在运行态真实跳动：`本镜 0:00 / 全部 0:02` → `本镜 0:00 / 全部 0:05` → `全部 0:23`；

- 「全部」从**提交进队列**那一刻起算（含排队等待），所以慢任务占住执行器时它照样在走；

- 停止后停在最后一次读数（0:23），不归零。

### 10.2.6 需求 5｜改名 ShotDirector / H3镜导台 ✅

| 层面 | 实测 |
|------|------|
| 入口卡 | 品牌位写「H3镜导台」，角标写「ShotDirector」 |
| 工作台顶栏 | `ShotDirector`（橙色角标）+ `H3镜导台`（标题） |
| 节点显示名 | `/object_info` 实测 **27 个已注册节点全部**符合 `ShotDirector_<英文标识>|<中文名>`；公开节点为 `ShotDirector|H3镜导台` |
| 节点分类 | `ShotDirector` / `ShotDirector/H3五模式` / `ShotDirector/H3漫剧` |
| 内部标识 | `H3ShotDesk`（node_id）、`H3SD_*`、`/h3sd/*`、`.h3sd-*`、`h3-shot-desk/control-desk-v2.0` **全部未变** |
| 工作流 | 6 个 JSON 重新导出并校验通过，节点类型仍是 `H3ShotDesk` / `H3SD_*` |

### 10.2.7 需求 6｜每镜结束卸载模型、清显存 ✅（建图层已验证）

用 **ComfyUI 里已安装的这份扩展**直接建图（`custom_nodes.h3_shot_desk`），实测：

| 策略 | 镜头模式 | 实测结果 |
|------|----------|----------|
| `每镜都卸载` | T2VA→T2VA→T2VA | **2 个**卸载节点（`shot1_unload`、`shot2_unload`）；`shot2_runtime.barrier ← shot1_unload:0`、`shot3_runtime.barrier ← shot2_unload:0` |
| `自动（模式家族变化时）` | Ref2VA→T2VA（换家族） | **1 个**卸载节点，`shot2_runtime.barrier ← shot1_unload:0` |
| `自动（模式家族变化时）` | T2VA→T2VA（同族） | **0 个**卸载节点（不白白重载一次大模型） |
| `不卸载` | Ref2VA→T2VA | **0 个**卸载节点 |

- 界面下拉「每镜结束卸载模型」三档齐全（实测 DOM 文本：`自动（模式家族变化时）/ 每镜都卸载 / 不卸载`），

  并带说明：「『自动』只在下一镜要换权重家族（FL2VA ↔ 多参）时才卸载并清显存…」

- 卸载节点显示名 `ShotDirector_UnloadModels|卸载模型并清显存`，调用

  `comfy.model_management.unload_all_models()` + `gc.collect()` + `torch.cuda.empty_cache()`；

- 屏障挂在**成片内核**节点上（`H3SD_H3RuntimeCore` 的可选输入 `barrier`）——

  权重是在内核节点加载的，屏障挂在这里才能保证「上一镜清完显存，这一镜才加载」。

> **未验证**：两镜**真实连拍**时的显存回落与 OOM 规避，需要完整跑一轮两镜生成

> （12 GB 显存 + 19.53 GB 模型，属于重负载出片），本轮只做到建图与屏障接线这一层。

### 10.2.8 验收过程中挖出并修掉的两个真实缺陷

| # | 现象 | 根因 | 修法 |
|---|------|------|------|
| 1 | **工作台根本打不开**（点「打开一体化总控台」后画布无反应，控制台报 `ReferenceError: timerAllValue is not defined`） | `renderTimers()` 是**模块级函数**，却引用了只在 `openWorkbench()` 作用域里声明的 `timerShotValue` / `timerAllValue` | 两个计时节点提到模块作用域，`renderTimers()` 加空值守卫 |
| 2 | 改名时把**内部节点类型** `H3ShotDesk` 误改成 `H3ShotDirector`（导出工作流直接 `KeyError`） | 批量替换品牌串时没区分「显示名」与「内部 id」 | 改回 `H3ShotDesk`，并在导出脚本里加注释说明节点类型不能动 |

另外补了一条**自动化断言**把这类缺陷钉死（`test_web_ui_contract.mjs` 第 ⑰ 节）：

「模块级函数不许引用工作台内部变量」——负向验证时注入一次越界引用，

断言立刻报 `renderTimers → footerPlanCount`，还原后恢复全绿。

### 10.2.9 本轮自动化测试结果

```powershell

& "...\python.exe" "tests\test_control_desk.py"    # 92 项，失败 0

node "tests\test_web_imports.mjs"                   # 247 项，失败 0

node "tests\test_web_kinds.mjs"                     # 8 项，失败 0

node "tests\test_web_ui_contract.mjs"               # 423 项，失败 0

& "...\python.exe" "tools\validate_workflows.py"    # 6 个工作流全 OK

& "...\python.exe" "tools\validate_director_skill.py" # 223 项检查，0 个错误

```

### 10.2.10 本轮「明确未验证」的项

1. **两镜真实连拍时的显存回落 / OOM 规避** —— 未验证（需要完整跑一轮两镜生成）。

2. **「运行中」状态点「停止生成」的中断** —— 只验证了排队分支（队列里真被摘掉）；

   运行分支走 `POST /interrupt`，未在真实模型跑到一半时点过。

3. **「不保存」后节点 widget 的持久化回滚** —— 入口卡已回滚成「多参」（可见），

   但**未**刷新浏览器页面去核对 widget 里存的值是否也回滚了。

---

## 十一、验收结论

| 范围 | 结论 |
|------|------|
| 6 项缺失能力的界面行为 | ✅ 全部实机通过 |
| 本轮 5 项反馈修复 | ✅ 逐条实机通过（含入口卡、无用途标签、模型面板、进度轨迹） |
| 附带修 6（Turbo 步数一致） | ✅ 入口卡与仪表盘均显示 `4步·Turbo` |
| 修 7（「保存中」假状态） | ✅ 查清根因（前端 `executing` 事件的 detail 是节点 id 而非消息体），移除假状态并按 prompt_id 严格归属本轮；真实生成与「别轮串扰」两种场景均实测通过 |
| **本轮 13 条反馈** | ✅ 逐条实机通过（任意目录导入、导入即绑定、移除素材、抖动修复、参数一致、6 档分辨率、加速策略唯一、两个下拉的对应关系、删除运行档位与低显存预设、镜头计数联动、四个模型下拉、全局提示词与 @素材、提示词拼接） |
| **本轮 8 条反馈（2026-11-18）** | ✅ 逐条实机通过（本镜成片显示最新影片、H3 语法预览与下移、抖动根治、素材库选中/填入分离与新增分镜继承素材、双进度条、六下拉全手动 + Turbo 留空/步数上限、成片库项目过滤 + 批量删除、删除集场 + 左上角项目选择器 + 新输出命名） |
| 本轮 8 条的实机出片 | ✅ **真实跑通两轮**：12 步 / 480p / 5s，落盘 `SH0001_5.0s_12step_0000{1,2}_.mp4`；第二轮后「本镜成片」自动从 `_00001_` 切到 `_00002_` |
| 本轮 8 条的进度条 | ✅ 采样过程中 **25% → 67% → 100%** 真实推进（修复前：加载期假 100%、总进度卡 2%） |
| 本轮 8 条的成片库删除 | ✅ 「已选 2 项 / 删除所选（2）」→ 确认 → 磁盘文件、索引、账本同时清空；「未命名项目」13 条未受影响 |
| **第二轮 A–G 七节的实机验收** | ✅ **38 项断言全过**：导演包导出/导入往返、预览＝运行期逐字相同、三选项 → H3 声明句、素材批量导入/删盘、Turbo 双桶与家族挂载、H3 语法六段合规、**静音真实出片且成片无音轨** |
| **第二轮的静音真实出片** | ✅ 480p / 5s / 4 步 Turbo，**70 秒**出片，成片轨道 `['video']`（无音轨），成片记账写入 1 条 |
| **第二轮的导演稿技能包** | ✅ `tools/validate_director_skill.py` 223 项检查全过；另做负向验证，7 类错误逐条被抓出 |
| 第二轮修掉的 7 个真实缺陷 | ✅ 参考声音校验 KeyError、全角冒号拆段、导入多出空镜头、轻量稿按 id 撞素材、切镜句式、旁白句式、基础模式对齐指令 |
| 命名独立性 | ✅ 无 `LtoJ_H3UnifiedControlDesk` 别名，作者其它扩展未受影响 |
| **第三轮 6 条需求（2026-11-18）** | ✅ 逐条实机通过：停止生成可中断（排队中的任务真被摘掉）、待命名项目拦截、保存项目与快照、底栏两条已运行时间、ShotDirector/H3镜导台 改名、每镜卸载模型（三档策略建图取证） |
| 第三轮的老目录迁移 | ✅ `output/H3ShotDesk` → `output/H3ShotDirector`（2 个成片全部在位）、`input/h3sd_import` → `input/H3ShotDirector`、`user/h3sd` → `user/H3ShotDirector`；只搬不删、幂等、路径前缀已改写 |
| 第三轮的节点显示名 | ✅ `/object_info` 实测 27 个已注册节点全部为 `ShotDirector_<英文标识>|<中文名>`，公开节点 `ShotDirector|H3镜导台`；内部 id / 路由 / CSS / schema 一个没动 |
| 第三轮修掉的 2 个真实缺陷 | ✅ 工作台打不开（`renderTimers` 跨作用域 `ReferenceError`）、导出工作流 `KeyError`（内部节点类型被误改）；并新增第 ⑰ 节契约断言把这类缺陷钉死 |
| 自动化测试 | ✅ **92 + 8 + 247 + 423 + 223 项**全部通过（另 6 个工作流校验通过） |
| 实机接口校验 | ✅ 9 项全部通过 + `/h3sd/model-info` 与 `/h3sd/prompt-preview` 实测 |
| 低显存适配 | ✅ 显存策略落地并被后端接受；按反馈移除了运行档位与低显存预设两个入口 |
| `ref2va_turbo_4` 路线 | ✅ 已实现并**真实跑通 4 步采样**（文件名含 `4step`，服务端 `0/4 → 4/4`） |
| 真实 H3 成片 | ✅ **已出片**：480p / 5s / 4 步 Turbo / 77.41 秒（1 镜），画面与参考图一致 |
| 画布缩略图抖动（#4） | ✅ 真实出片后 `/history` 无 `ui.images`/`animated`，整页只剩 1 个**不带 loop** 的 `<video>`（工作台自己的播放器）；修法引入的「本镜成片不刷新」回归也已修掉 |
| 标准路线（12/20 步）真实出片 | ⚠️ 未验证（硬件受限，12 GB 显存预计极慢或 OOM） |
| 成片主观质量 | ⚠️ 需人工看片，文档只记录客观事实 |

**总体结论：本次交付范围（补齐 6 项能力 + 命名独立化 + 接入完整原生工作流 + 低显存档位适配）

已全部实现并通过实机验证；前 5 项与本轮 13 条反馈全部修复并逐条留证；

第二轮的 A–G 七节（导演包 + 预览＝最终提示词 + 三选项用途 + 批量导入删除 +

Turbo 双桶 + H3 语法合规 + 静音）也已全部实现，实机验收 38 项断言全过，

其中静音档**真实出片并验证成片无音轨**。

并且借 `ref2va_turbo_4` 路线，在 12 GB 显存上真实跑通 H3 出片（本轮 77.41 秒 / 上一轮 83.11 秒），

画面与参考素材一致。标准路线的出片质量仍需在更大显存的机器上复测。

**第三轮（ShotDirector / H3镜导台 + 每镜卸载）**：6 条需求全部实现并逐条实机留证——

停止生成能把排队中的任务**真摘掉**、待命名项目四处拦截生效、保存项目与快照往返正确、

底栏两条已运行时间真实跳动、27 个节点的显示名全部合规、老目录只搬不删地迁移到位、

三档卸载策略的建图与屏障接线用**已安装的那份代码**取证通过。

本轮还挖出并修掉 2 个真实缺陷（工作台打不开、导出工作流 KeyError），

并补了一条自动化断言把「跨作用域引用」这类缺陷钉死。

未验证项已在第十之二节末尾逐条列出（两镜真实连拍的显存回落、运行中点停止的中断分支、

刷新后 widget 的持久化回滚）。

另：针对「显示保存中的时候工作流在做什么工作」这一追问，已用服务端源码 + 前端派发形状 + WebSocket 抓包

三方交叉取证，确认那是一个**界面误读事件**造成的假状态（真实情况是「本轮第一个节点刚开始执行」），

现已移除该状态并让运行状态严格按 prompt_id 归属本轮。**

最后：为修 #4 抖动而动过的 `SaveVideo` 输出通道，2026-11-18 这轮又往前推了一步——

**导出节点彻底不再产生 `ui`**（`io.NodeOutput(*result.args, ui=None)`）：

ComfyUI 只在节点有 `ui` 时才发 `executed`（`execution.py:575-583`），

没有 `ui` 就没有 `executed`，画布也就不再挂那个循环预览的 `<video loop>`；

成片信息改由**后端账本**提供，工作台按镜号回填。

---

## 十二、第四轮：全面更名（2026-11-19，H3ShotDesk → H3-ShotDirector）

本轮把产品家族名从 `H3ShotDesk` 统一改为 `H3-ShotDirector`，同时保证**旧工作流、已保存画布、

磁盘项目数据一条不丢**。前面各轮（第一～第三轮）的验收内容保持原样，本章只记录第四轮。

### 12.1 更名决策与命名规则

| 位置 | 旧 | 新 | 理由 |
|------|----|----|------|
| 公开节点 node_id | `H3ShotDesk` | **`H3-ShotDirector`** | GitHub 仓库名 / node_id 主流用连字符 |
| 扩展目录（Python 包） | `h3_shot_desk` | **`h3_shot_director`** | Python 包名必须是合法标识符，不能带连字符 |
| 磁盘 schema 前缀 | `h3-shot-desk/*` | **`h3-shot-director/*`** | 磁盘 schema 与仓库/node_id 对齐 |
| 中文产品名 | H3分镜总控台 | **H3镜导台** | 用户指定 |
| 简写 `H3SD` | H3ShotDesk 的简写 | **不变** | 它同时是新旧两个名字的简写，改了会造成歧义 |

- `H3SD_*` **内部节点 id 与行为逐字未改**（26 个内部节点全部照旧）。

- 将来若做别的模型的 ShotDirector（如 `wan_shot_director` / `Wan-ShotDirector`），

  目录/节点/schema 三件套的命名规则可直接照搬，互不冲突。

### 12.2 代码改动清单

| 层 | 改动 | 位置 |
|----|------|------|
| Python | 类名 `H3SDH3UnifiedControlDesk` → `H3SDShotDirector`；`node_id="H3-ShotDirector"`；`search_aliases` 补 `H3-ShotDirector` / `H3ShotDesk` | `control_desk_nodes.py` |
| Python | 新增 `LegacyH3ShotDeskNode(H3SDShotDirector)`：覆写 `define_schema()` 改 `schema.node_id="H3ShotDesk"`、显示名加「（旧版别名）」，与服务端双注册 | `control_desk_nodes.py:108` |
| Python | 5 处 schema 常量 → `h3-shot-director/*` | `control_desk_state.py:58`、`control_desk_library.py:34`、`control_desk_outputs.py:40`、`control_desk_graph.py:472`、`control_desk_projects.py:33` |
| Python | **同代改名兼容分支**：新增 `LEGACY_RENAMED_CONTROL_DESK_SCHEMAS = ("h3-shot-desk/control-desk-v2.0",)`，在 v1 分支**之前**判断，命中则只改写 schema 字段、其余照常走 v2 解析 | `control_desk_state.py:72` |
| 前端 | `TARGET_NODE="H3-ShotDirector"`；新增 `LEGACY_TARGET_NODES=["H3ShotDesk"]`；`UI_SCHEMA="h3-shot-director/control-desk-v2.0"`；新增 `LEGACY_RENAMED_UI_SCHEMAS` | `web/h3sd_common.js` |
| 前端 | `mergeState()` 增加同代改名分支：改写 schema 后走 v2 解析，**不**落进 v1 迁移器 | `web/h3sd_common.js` |
| 前端 | `registerExtension({name:"H3-ShotDirector"})`；`beforeRegisterNodeDef` 同时接受新节点名与 legacy 节点名 | `web/h3_shot_director.js` |
| 前端 | 主文件改名 | `web/h3_shot_desk.js` → `web/h3_shot_director.js` |
| tools | 新增 `tools/_extension_package.py`：按 `control_desk_workflow_export.py` 特征**动态定位**包目录（跳过 `.` 开头目录与 `__pycache__`），今后改名不再连带改脚本 | `tools/_extension_package.py` |
| tools | `sync_to_comfyui.ps1` 重写：新目录同步 + 检测旧目录则先备份到 `.backup/legacy_h3_shot_desk` 再删除 + 复制；`-Rollback` 保留 | `tools/sync_to_comfyui.ps1` |
| tools | `PUBLIC_NODE="H3-ShotDirector"`、`LEGACY_PUBLIC_NODE="H3ShotDesk"`，新增别名节点断言 | `tools/smoke_import.py`、`tools/live_check.py` |
| 测试 | 新增 `t52`（同代 schema 不丢数据）、`t53`（legacy 别名 node_id）；81 处 import、3 处路径、显示名正则允许连字符 | `tests/test_control_desk.py`、`tests/test_web_*.mjs` |
| 文档 | 命名表、代码结构树、安装章节、5️⃣ 改名章节增补第四轮说明与兼容说明 | `README.md` |
| 文档 | 4 处品牌串 | `skills/h3-director-pack/SKILL.md` |

> **关键实现依据（勿再推导）**：ComfyUI 按 `NODE_CLASS_MAPPINGS[schema.node_id] = node_cls` 注册，

> 所以同一实现换一个新 node_id 再注册一次即可让旧画布继续认节点；

> `io.Schema` 是普通 dataclass，`GET_SCHEMA` 是 `@final`，正确的覆写点是 `define_schema()`。

> `library.json` / `outputs.json` / `projects.json` 读取时不校验 schema，只改常量即自动升级；

> 但 `control_desk_state.py` 与 `h3sd_common.js` 的 v1 迁移器会**抹平 v2 字段**，

> 所以同代改名必须走独立的「只改写 schema 字段」分支。

### 12.3 备份与回滚

| 备份 | 内容 | 位置 |
|------|------|------|
| 改名前源码 | `h3_shot_desk` 全量 62 个文件 | `.backup/pre-rename-20261119/h3_shot_desk` |
| 改名前安装副本 | 已安装扩展 52 个文件 | `.backup/pre-rename-20261119/installed_h3_shot_desk` |
| 改名前工作流 | 6 个工作流 JSON | `.backup/pre-rename-20261119/workflows` |
| 换目录时的旧安装目录 | ComfyUI `custom_nodes/h3_shot_desk` | `.backup/legacy_h3_shot_desk` |

回滚：`powershell -File tools/sync_to_comfyui.ps1 -Rollback`（从 `.backup/legacy_h3_shot_desk` 还原）。

**删旧安装目录是必做项**——两份扩展会注册同一批 `H3SD_*` node_id，按 id 覆盖导致行为不可预测。

### 12.4 自动化测试结果（本轮重跑）

```powershell

& "...\python.exe" "tests\test_control_desk.py"      # 共 94 项，失败 0 项

node "tests\test_web_imports.mjs"                     # 249/249 项检查通过

node "tests\test_web_kinds.mjs"                       # 共 8 项，失败 0 项

node "tests\test_web_ui_contract.mjs"                 # 427/427 项检查通过

& "...\python.exe" "tools\validate_workflows.py"      # 6 个工作流全 OK

& "...\python.exe" "tools\validate_director_skill.py" # 223 项检查，0 个错误

```

服务端实机校验：

- `tools/smoke_import.py` —— `H3-ShotDirector` 已注册、`H3ShotDesk` 已注册（legacy 别名）、

  26 个 `H3SD_*` 内部节点全部在册、`/object_info` 实测公开节点显示名 `ShotDirector|H3镜导台`、

  旧别名显示名 `ShotDirector|H3镜导台（旧版别名）`。

- `tools/live_check.py` —— 全部通过；其中**故意用旧 schema 字面量**提交状态，

  用来证明同代兼容分支在实机上生效。

### 12.5 界面实测（新旧画布）

| 用例 | 操作 | 实测结果 |
|------|------|----------|
| 新画布 | 载入 `H3_镜导台.json`（node type = `H3-ShotDirector`） | 节点正常渲染，**非红节点**；顶部标签 `H3_镜导台` |
| 新画布 | 点「打开一体化总控台」 | 工作台完整打开，左上角品牌显示 **`ShotDirector` / `H3镜导台`**；模式条 5 段、镜头轨、素材区、逐镜参数、底栏进度齐全 |
| 新画布 | 填项目名 → 「保存项目」 | `user/H3ShotDirector/projects.json` 落盘：**schema 自动升级为 `h3-shot-director/projects-v1.0`**，内层 state schema 为 `h3-shot-director/control-desk-v2.0`；`shots` / `globals` / `materials` / `ui` / `run_plan` 字段完整无缺 |
| **旧画布** | 载入改名前保存的画布（node type = `H3ShotDesk`，内嵌 schema = `h3-shot-desk/control-desk-v2.0`） | 节点正常渲染，**非红节点**；入口卡显示 `9:16 · 720p · 7.5s · 12步`，提示词显示写入的兼容标记 |
| **旧画布** | 点「打开一体化总控台」 | 工作台完整打开，项目名 `旧版画布兼容验证`、时长 7.5、比例 `9:16 竖屏`、分辨率 `720p`、镜头提示词**全部保留** |
| 控制台 | 浏览器 Console 全量读取 | 无本扩展的 error/warning；仅有 ComfyUI 核心与第三方（`assets.seed.*`、`crystools.monitor`、rgthree 弃用提示）的既有噪声 |

> 旧画布那一行是本轮最关键的取证：`9:16 / 720p / 7.5s` 与镜头提示词都是**故意写进去的标记值**。

> 如果兼容分支误走 v1 迁移器，这些 v2 字段会被抹平成默认值，界面就会显示 `16:9 / 480p / 5s` 且提示词为空。

> 实测全部保留 → 同代兼容分支确实生效。

### 12.6 端到端真实出片（改名后）

用改名前同一条可行路线（`ref2va_turbo_4`）在**更名后的代码**上重跑一遍真实 H3 生成：

| 项 | 值 |
|----|----|
| 路线 / 模式 | `ref2va_turbo_4` / 多参（Ref2VA），Turbo 权重 `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` |
| 参数 | 480p · 5.0s · 4 步 Turbo · 16:9（864×480，24fps，120 帧） |
| 参考素材 | `car_interior_white.jpeg`（`@car_interior_white` → `<Picture 1>`） |
| 提示词 | 参考 @car_interior_white 的汽车内饰，镜头缓慢向前推近，暖色阳光 |
| 提交 | `POST /prompt`，`class_type="H3-ShotDirector"`，prompt_id `f3a0a34a-2500-4fe2-a8dd-dd95f91998d3` |
| 结果 | `execution_success`，耗时 **86.80 秒**，服务端采样条 `0/4 → 4/4` |
| 落盘 | `output/H3ShotDirector/改名后验收/SH0001_5.0s_4step_00001_.mp4`（1 390 698 B） |
| 成片参数 | 864×480 / 24 fps / 120 帧 / 5.0 s / h264 + aac（**有音轨**，非静音档） |
| 成片库索引 | `outputs.json` schema 自动升级为 `h3-shot-director/outputs-v1.0`，新条目追加、**历史 4 条记录一条没丢** |
| 画面 | 首帧为白色汽车内饰（方向盘、仪表台、门板、暖色阳光），与参考图一致 → 参考素材确实进了生成链路 |

**路径与命名结论：与改名前完全一致**——仍是 `output/H3ShotDirector/<项目名>/SH<镜号>_<时长>_<步数>_<序号>_.mp4`，

`H3ShotDirector` 目录名、`SH` 前缀、`4step` 步数标记、`_00001_` 序号都没变。

| 截图 | 路径 |
|------|------|
| 成片首帧（与参考素材一致） | `验收截图/改名后验收_首帧.png` |

### 12.7 刻意保留不动的标识

| 标识 | 原因 |
|------|------|
| `H3SD_*`（26 个内部节点 id） | 内部实现标识，改动会波及所有内部连线与导出工作流 |
| `output/` `input/` `user/H3ShotDirector/` 目录名 | 磁盘落盘路径，改了会与历史成片分家 |
| `/h3sd/*` 接口前缀 | 本机 HTTP 接口前缀，与 node_id 无关 |
| `.h3sd-*` CSS 类名、`h3sd_*.js` 文件名 | 前端内部命名，改动面大且无收益 |
| `LEGACY_OUTPUT_ROOT = "H3ShotDesk"` | 历史迁移常量：`output/H3ShotDesk` → `output/H3ShotDirector` 的旧目录迁移仍要用它 |

### 12.8 本轮明确「未验证」的项

1. **标准路线（12/20 步）的真实出片质量** —— 仍未验证（12 GB 显存硬件受限，与前几轮一致）。

2. **两镜真实连拍的显存回落 / OOM 规避** —— 仍未验证（沿用第三轮的结论）。

3. **`H3ShotDesk` legacy 别名节点上的真实出片** —— 本轮只验证了它的**画布渲染与状态读取**；

   出片链路走的是新节点 `H3-ShotDirector`。两者是同一份实现（`LegacyH3ShotDeskNode` 只改 node_id 与显示名），

   但严格意义上「用旧 node_id 真实出片」没有单独跑过。

### 12.9 第四轮结论

| 范围 | 结论 |
|------|------|
| 命名统一 | ✅ `H3ShotDesk` / `h3_shot_desk` / `h3-shot-desk` 全部更名；`H3SD` 保留 |
| 旧画布兼容 | ✅ 旧 node_id 画布**非红节点**、工作台可开、v2 字段一条不丢 |
| 项目数据兼容 | ✅ `projects.json` / `outputs.json` / `library.json` 读取不校验 schema、写入自动升级为新前缀 |
| 工作流 | ✅ 6 个工作流全部重新导出并改名（`H3_镜导台.json` + 5 个模式工作流），校验全过 |
| 部署 | ✅ 旧安装目录备份后删除、新目录同步、ComfyUI 重启后无本扩展报错 |
| 自动化测试 | ✅ **94 + 249 + 8 + 427 + 223 项**全部通过，另 6 个工作流校验通过 |
| 界面实测 | ✅ 新画布与旧画布均实测通过，控制台无本扩展报错 |
| 端到端出片 | ✅ **改名后真实出片 1 镜**（86.80 秒），落盘路径与命名与改名前一致，首帧与参考素材一致 |

---

## 十三、第四轮补记：sageattention 失效排查与修复（2026-11-19 夜）

第四轮全面更名的**界面实测**里注意到 ComfyUI 启动日志有一条

`IMPORT FAILED: ...\custom_nodes\sageattention`，本节记录它的排查与修复。

### 13.1 诊断结论：本体没坏，坏的是两件别的事

| 现象 | 真实原因 | 判定 |
|------|----------|------|
| 启动日志 `IMPORT FAILED: custom_nodes\sageattention` | `custom_nodes/sageattention` 是当初手工编译时留下的 **SageAttention 源码仓库**（git clone，含 `.git`/`csrc`/`bench`/`example`），仓库根目录**没有 `__init__.py`**。ComfyUI `nodes.py:2271` 对 `custom_nodes` 下**每个目录**都硬要求 `<dir>/__init__.py`，找不到就抛 `FileNotFoundError` | **假故障**：它跟 pip 包重名但根本没被使用，`import sageattention` 解析到的是 site-packages |
| sage 注意力一直没生效 | `comfy/model_management.py:1740` 的 `sage_attention_enabled()` 返回 `args.use_sage_attention`，**只有命令行带 `--use-sage-attention` 才为真**。原启动命令 `main.py --windows-standalone-build --port 8188` 没有这个 flag，一直走默认 SDPA | **真未启用** |

**本体实测（证明不是包坏了）**

| 项 | 实测值 |
|----|--------|
| pip 包版本 | `sageattention 2.2.0+cu130torch2.10.0andhigher` |
| 编译产物 | `_fused` / `_qattn_sm80` / `_qattn_sm89` / `_qattn_sm90` 四个 `.pyd` 齐备 |
| 本机 GPU | RTX 4070 SUPER，实际算力 **sm89**（Ada）→ 正好命中 `_qattn_sm89.pyd` |
| 实跑 `sageattn(q,k,v)` | 通过，输出 shape/dtype 正确 |
| 与 PyTorch SDPA 对照 | 最大绝对误差 **0.017**（fp16 正常范围） |
| `sageattn3`（Blackwell 专用） | 未安装，但 sm89 用不上它 |

### 13.2 修复动作

| # | 动作 | 说明 |
|---|------|------|
| 1 | `custom_nodes/sageattention` → **`custom_nodes/sageattention.disabled`** | ComfyUI `nodes.py:2379` 的官方约定：`*.disabled` 后缀直接跳过加载。源码仓库**原地保留**（随时改回名重新编译），**零删除** |
| 2 | `run_nvidia_gpu.bat` / `run_nvidia_gpu_fast_fp16_accumulation.bat` 追加 **`--use-sage-attention`** | 以后双击启动就带着，不用记命令行 |
| 3 | 重启 ComfyUI（PID 16708 → **4584**） | 启动日志出现 `Using sage attention`；**IMPORT FAILED 清零**，12 个扩展全部加载 |

### 13.3 回归验证

| 用例 | 结果 |
|------|------|
| `tools/live_check.py` | ✅ 全部通过 |
| 多参 Turbo 4 步**真实出片** | ✅ 成功：`output/H3ShotDirector/sage验收/SH0001_5.0s_4step_00001_.mp4`，864×480 / 120 帧 / 5.0 s / h264 + aac |
| 耗时对比（同一条路线同参数） | **74.44 秒**（启用 sage 前为 **86.80 秒**）→ 快约 **14%** |
| 首帧画面 | ✅ 仍是白色汽车内饰，无黑图、无数值异常 |
| 服务端日志 | 只有 `Using sage attention`，**没有** `Error running sage attention` 或回退告警 |

> **影响面提示**：`--use-sage-attention` 是**全局**开关，ComfyUI 里所有走 attention 的模型

> 都会改用 INT8/FP8 量化内核。出片数值与启用前不完全相同（成片肉眼质量未做主观评估）。

> 回退方式：删掉两个 `.bat` 里的 `--use-sage-attention` 并重启即可。

### 13.4 第四轮补记结论

| 范围 | 结论 |
|------|------|
| sageattention 本体 | ✅ 完好可用（sm89 内核实跑通过，数值误差 0.017） |
| `IMPORT FAILED` | ✅ 根因是 `custom_nodes` 里的源码仓库残留，已用官方 `.disabled` 约定跳过，零删除 |
| sage 注意力启用 | ✅ 已加进两个启动脚本并实测生效 |
| 回归 | ✅ 实机校验全过 + 真实出片成功（74.44 秒，快约 14%） |

## 十四、第五轮补记：@ 选材「文件名没自动打出来」的定位与修复（2026-11-20）

朋友反馈：**输入 @ 能看到已绑定的素材，但用鼠标点选后，参考素材文件名没有自动打出来**；

把文件名**复制粘贴**进输入框则一切正常。本机实测同样操作正常——差异来自机器快慢。

### 14.1 根因一：鼠标点选的插入动作被「失焦关菜单」吃掉了

| 环节 | 旧行为 | 后果 |
|------|--------|------|
| 按下候选（mousedown） | 浏览器把焦点从输入框移到按钮 → 输入框 **blur** | 触发 `promptBox()` 里的 `blur` 处理器 |
| blur 后 180ms | `menu.style.display = "none"` | **候选被隐藏** |
| 松开（mouseup）→ click | 目标元素已是 `display:none` → **click 事件落空** | 插入逻辑一次都没跑，输入框里只剩那个 `@` |

旧代码（`web/h3_shot_director.js`，`promptBox()`）：

```js

input.addEventListener("blur", () => window.setTimeout(() => { menu.style.display = "none"; }, 180));

```

按下与松开之间只要超过 **180ms** 就会命中——本机点击 <180ms 正常，朋友那台慢机器**必现**。

这也解释了「复制粘贴正常」：粘贴走的是 input 事件，根本不经过这条竞态。

**修复**：候选在 **mousedown** 里 `preventDefault()`（焦点留在输入框，不会失焦）＋**当场插入**；

失焦不再挂延时定时器；插入后把焦点与光标还给输入框；一次手势只插入一次（`committed` 标记挡掉随后到达的 click）。

### 14.2 根因二：别名规则三边不一致（空格文件名 → @引用静默失效）

| 位置 | 旧规则 | 问题 |
|------|--------|------|
| 前端 `web/h3sd_common.js` `filenameAlias` | 空格/标点 → `_` | 与后端不一致 |
| 后端 `control_desk_state.py` `_alias_from_filename` | **保留空格** | 批量导入的别名带空格 |
| 后端 `control_desk_materials.py` `alias_from_filename` | **保留空格** | 同上 |
| 运行期 `h3_reference_pack.normalize_alias` | 空格/标点 → `_` | 运行期认的是下划线形式 |

提示词里 `@` 后面遇到空格就断词，别名带空格 ⇒ **@引用永远解析不出来**（不报错、素材也不生效）；

前端插入的别名与运行期别名表对不上 ⇒ 同样静默失效。

**修复**：新增唯一入口 `alias_key` / `aliasKey`（前端、后端、运行期同一套规则）：

去前导 `@` → 去扩展名 → 空格与中文标点换成 `_` → 去首尾 `_`。

素材池读入即归一（历史带空格的别名自动修正），前端插入/高亮/查找全部按归一后的别名比对。

### 14.3 实机验证（ComfyUI 0.44.0 + 扩展已同步并重启）

| 用例 | 旧版 | 新版 |
|------|------|------|
| 快点击候选 | ✅ 插入 | ✅ 插入 `@car_interior_white` |
| **慢点击（按下停 400ms 再松开）** | ❌ 输入框仍只有 `@` | ✅ **按下瞬间就写入**，松开后高亮为「有效引用」 |
| 插入后焦点 | 丢失 | 留在输入框，光标在别名之后 |
| @引用自动启用素材 | — | ✅ 图片1 开关 `已启用`；提示「本镜 1 项参考素材会一起送进 H3」 |
| 文件名带空格 `car interior test 2.jpeg` | 别名带空格，@引用失效 | ✅ 别名归一为 `@car_interior_test_2`，点击即插入并生效 |

### 14.4 回归测试

| 测试 | 结果 |
|------|------|
| `tests/test_web_kinds.mjs` | ✅ 13 项（含别名归一、写全名命中、历史带空格别名命中） |
| `tests/test_web_imports.mjs` | ✅ 251 项 |
| `tests/test_web_ui_contract.mjs` | ✅ 441 项（新增第 ⑱ 节：@ 下拉插入契约） |
| `tests/test_control_desk.py` | ✅ 99 项（新增 t54–t58：别名三边一致、池别名归一、@命中、运行期别名表一致） |

> 测试产物已清理：临时造的 `car interior test 2.jpeg` 已从输入目录删除并移出素材池。

---

## 十五、产品版本 5.0：本轮 16 项改造的验收（2026-11-24）

本轮是「**换一台机器按说明装完即可用**」的**分发就绪**轮。

验收分两层：

- **已实机/已静态验证**：本轮我自己跑出来的（自动化测试、脚本解析、装到临时目录）；

- **待实机验证**：需要真机 ComfyUI + 模型权重才能点出来，本轮**没有**实测，

  这里只写清楚**该怎么验**，不编「已通过」。

> 说明：本节只追加，不改动前面各章的结论。

### 15.1 16 项改造逐条验收

| # | 改造项 | 验收方式 | 结论 |
|---|--------|---------|------|
| 1 | **分镜提示词分行** | 逐镜提示词填「起始秒/结束秒/提示词」多行；首行须 0 秒、末行结束＝本镜时长、中间行首尾相接；填错时间应报错而不是悄悄改。自动化：`tests/test_prompt_rows.py` + `tests/test_prompt_core.py` | ✅ 自动化测试通过（行归一化与时间轴边界）；⏳ 待实机验证（界面多行编辑与保存回填） |
| 2 | **运镜两栏**（方式 + 焦点） | 逐镜面板左边选运镜方式、右边填运镜焦点；焦点里的 `@素材` 应能编译进提示词。自动化：`tests/test_camera_focus.py` | ✅ 自动化测试通过（焦点进 `detailed_description`、支持 `@` 编译）；⏳ 待实机验证 |
| 3 | **主体参考素材两栏**（用途 + 逐素材微调） | 左边选素材与用途（出镜人物/参考背景/仅作参考），右边写该素材的微调提示词；微调只影响这一份素材。自动化：`tests/test_camera_focus.py` | ✅ 自动化测试通过（微调追加 refine 句、仅出镜人物生成 `<Subject N>`）；⏳ 待实机验证 |
| 4 | **删除项目** | 新建项目 → 存素材与成片 → 删除项目 → 确认框应先列待删清单 → 确认后快照、成片目录、素材目录、索引、账本全清。自动化：`tests/test_projects.py` | ✅ 自动化测试通过（删除与清理逻辑）；⏳ 待实机验证（二次确认弹窗与磁盘实删） |
| 5 | **段间引导（运动上下文）** | 衔接方式选第 4 项；上一镜的尾帧应作为上下文接进本镜；上下文帧数只在 5/22/39/56 四档里吸附。自动化：`tests/test_segment_context.py` | ✅ 自动化测试通过（帧数吸附、建图接线、画布不一致时降级、首镜无上下文）；⏳ 待实机验证（真实出片看接缝） |
| 6 | **声音三选项**（生成/原声/静音） | 全局设一次，逐镜覆盖；静音镜应不加载声音核心、输出无音轨 mp4。自动化：`tests/test_audio_mode.py` | ✅ 自动化测试通过（三态解析与逐镜覆盖）；⏳ 待实机验证（无音轨 mp4 实际产出） |
| 7 | **进度条阶段化** | 生成时看分镜进度是否按「排队→加载权重→条件构建→采样→解码→落盘裁切」推进；总进度按分镜完成数走 | ⏳ 待实机验证（阶段权重需真机跑一轮观察） |
| 8 | **素材库重构**（只显示当前项目） | 建两个项目，各上传素材；素材库应只显示当前项目文件夹里的素材；上传即复制进项目文件夹 | ⏳ 待实机验证 |
| 9 | **成片库 Take / 重生成 / 连播** | 同一镜连生成两次 → 文件名 `Take1`、`Take2`，`Take2` 标「重生成」；勾选多条点「连播」→ 同一播放器顺序播 | ⏳ 待实机验证（自动化只覆盖索引与命名，见 `tests/test_library_outputs.py`） |
| 10 | **模型默认选择**（无「自动」） | 从没选过 → 下拉应自动填入第一个匹配项（内核默认优先）；选过再刷新 → 不被覆盖；Turbo 默认不挂；必需模型缺失 → 红色横幅 + 拦停生成 | ⏳ 待实机验证（需模型权重文件在位） |
| 11 | **问号提示 + 帮助抽屉** | 各参数名后应有问号图标，悬浮出说明；工作台右上角「?」能打开帮助抽屉，段落级长说明都在里面 | ⏳ 待实机验证 |
| 12 | **品牌名可配置（目录名不可）** | 设 `H3SD_PRODUCT_NAME` / `H3SD_PRODUCT_NAME_CN` 后重启：品牌名跟着变，而 `OUTPUT_ROOT` / `IMPORT_SUBDIR` / `USER_DIRNAME` 恒为 `H3ShotDirector` | ✅ 静态验证通过（Python 导入实测：覆盖后品牌变为设定值，三处目录名不变；不设时回落到默认值） |
| 13 | **Apache-2.0 许可证** | `LICENSE` 必须是 Apache-2.0 全文（不缩写），末尾版权行为 `Copyright 2026 H3镜导台 (ShotDirector) contributors` | ✅ 静态验证通过（与 apache.org 官方文本比对，条款无改动；版权行已替换） |
| 14 | **安装脚本 install.ps1** | 在临时目录造一个假 ComfyUI（含 `custom_nodes` + `models`）→ 跑脚本 → 扩展与 6 个工作流应落位；再测 `-ComfyRoot` 指向非法目录应报错退出 | ✅ 静态验证通过（PowerShell 5.1 解析检查通过；装到临时目录实测：扩展 28 项 + 6 个工作流全部复制到位；非法目录正确报错） |
| 15 | **安装说明与 README 清理** | 全部文档 grep 不得出现本机绝对路径、其它项目路径、以及本仓库不存在的文件引用 | ✅ 静态验证通过（见 15.2） |
| 16 | **验收记录本身的路径清理** | `验收记录.md` 里不得再出现本机绝对路径、其它项目目录名；命令改成相对路径 | ✅ 静态验证通过（见 15.2） |

### 15.2 路径与引用的清理结果（grep 复核）

本轮把下列**本机绝对路径**与**其它项目路径**全部换成了通用说法或相对路径：

| 原来的写法 | 现在改成 |
|-----------|---------|
| 本机 ComfyUI 安装目录的**绝对路径** | `<ComfyUI 安装目录>` |
| 本机内嵌 Python 的**绝对路径** | `python` |
| 其它项目目录的**绝对路径** | 仓库内相对路径（如 `tests\run_tests.py`） |
| 本机工具目录的**绝对路径** | 不再出现（自检命令里直接用 ComfyUI 自带的内嵌 Python） |

同时清掉了**指向本仓库并不存在的文件**的引用：

| 原引用 | 处理 |
|--------|------|
| `tools/sync_to_comfyui.ps1` | 换成 `custom_nodes/h3_shot_director/install.ps1` |
| `skills/h3-director-pack/` | 删除（该目录不在本仓库） |
| `tools/validate_workflows.py`、`tools/validate_director_skill.py`、`tools/export_workflows.py` | 删除（该目录不在本仓库） |
| `tools/smoke_import.py`、`tools/live_check.py`、`tools/ws_probe.ps1`、`tools/probe_prompt.py` | 删除（该目录不在本仓库） |
| `tests/test_control_desk.py`、`tests/test_web_*.mjs` | 换成实际存在的 `tests/run_tests.py` |

> **注意**：前面各章的历史记录里仍出现过这些文件名——那些是**当时的**工作目录

> 布局，保留原样以免改动已有章节的结论。本轮只清理了**指向本机/其它项目绝对路径**

> 的部分，以及「十、复现验收的命令」这一节里会照抄执行的命令。

### 15.3 本轮实际跑过的验证

| 验证 | 命令 / 做法 | 结果 |
|------|------------|------|
| 自动化测试 | `python tests/run_tests.py` | ✅ 通过 127 项，失败 0 项 |
| brand.py 语法 | `python -m py_compile custom_nodes/h3_shot_director/brand.py` | ✅ 通过 |
| brand.py 行为 | 分别在**不设**与**设置** `H3SD_PRODUCT_NAME` / `H3SD_PRODUCT_NAME_CN` 下导入 | ✅ 默认值不变；覆盖只影响品牌名，三处目录名恒为 `H3ShotDirector` |
| install.ps1 语法 | `[scriptblock]::Create([System.IO.File]::ReadAllText(...))` | ✅ 解析通过 |
| install.ps1 功能 | 造临时假 ComfyUI → 执行安装 → 检查落位 | ✅ 扩展 28 项 + 6 个工作流 JSON 全部复制到位，退出码 0 |
| install.ps1 错误路径 | `-ComfyRoot` 指向不存在的目录 | ✅ 报错退出（中文提示正常，未乱码——脚本存为 UTF-8 **带 BOM**） |
| 文档路径残留 | 全文 grep 本机绝对路径、其它项目目录名 | ✅ 分发物（README/安装说明/LICENSE/install.ps1）中零命中 |

### 15.4 本轮明确「未验证」的项

以下都需要**真机 ComfyUI + 实际模型权重**才能点出来，本轮**未实测**，

不得按「已通过」对待：

1. 界面层改动（第 1、2、3、5、6、7、8、9、10、11 项）的实机点测；

2. 段间引导的真实出片接缝效果；

3. 静音镜头产出无音轨 mp4 的实测；

4. 缺模型时的红色横幅与「去模型面板」跳转拦截；

5. 连播在浏览器里的实际播放顺序；

6. `install.ps1` 装到**真实** ComfyUI 目录后的首次启动加载（本轮只装到了临时目录）；

7. 12GB 显存机器上的成片性能（本轮未做任何生成）。

---

## 十六、第六轮补记：界面归位与对齐（2026-11-24）

用户这一轮提了 5 条界面要求（并入上一轮的 3 条共 8 条），逐条落地记录。

### 16.1 需求与落地对照

| # | 用户要求 | 落地做法 | 涉及文件 |
|---|---------|---------|---------|
| 1 | 主体参考素材固定自带两行：参考人物、参考背景 | `BUCKETS` 常量固定两行，行不可增删 | `web/h3sd_usage.js` |
| 2 | 参考文件引用改成「点击输入框 → 下拉框显示素材 → 点选」，可复选 | 自建 `h3sd-picker`：点输入框展开清单，点一下选中、再点一下取消；旧的用途单选下拉下线 | `web/h3sd_usage.js`、`web/h3_shot_director.js` |
| 3 | 微调提示词框要显示在参考人物/参考背景提示框后面 | 每行 = 素材输入框 + 每份素材一个微调框（`body.append(picker, tweaks)`） | `web/h3sd_usage.js` |
| 4 | 关注提示词拼接 | 选中素材改为**绑定并开启**（`enableMaterialSlot`）——绑着不开的话用途声明句与 `Refine:` 根本不会进提示词；微调仍按素材存 `usage_tweaks[pool_id]`，**后端零改动** | `web/h3sd_usage.js` |
| 5 | 全局参数默认展开 | `globalDrawer.open = true` | `web/h3_shot_director.js` |
| 6 | 全局提示词框与分镜提示词框样式、行距统一 | `.h3sd-prompt` 统一为 13px/1.45、padding 6px 10px、圆角 6px；镜像高亮层同步改，并改成**从计算样式回填字号/行高/字族** | `web/h3_shot_director.js`、`web/h3sd_common.js` |
| 7 | 衔接方式移入分镜参数框、声音模式移入分镜参数框、两框对齐 | 两者都进右栏「分镜参数」；右栏顶上单挂的衔接方式、编辑区里的声音下拉同时下线 | `web/h3_shot_director.js` |
| 8 | 右侧所有框体宽度、间隔统一 | `.h3sd-inspector-body` 改 grid + gap 12px，子框体外边距归零 | `web/h3_shot_director.js` |
| 9 | 运镜焦点文本框高度 = 左边下拉框高度 | 提示词框统一 `min-height:34px`，与 `.h3sd-select/.h3sd-input` 等高 | `web/h3_shot_director.js` |
| 10 | 分镜提示词文本框高度 = 左边时间轴框高度 | 同上；`textarea` 初始行数改 1 行（默认 2 行会高一截） | `web/h3_shot_director.js`、`web/h3sd_common.js` |
| 11 | 最终提示词默认不展开 | 去掉 `previewDrawer.open = true` | `web/h3_shot_director.js` |
| 12 | 段间引导的两个设置选项在 UI 里没看见 | **根因**：右栏那个衔接方式下拉改了值**没有重画右栏**，段间引导设置块（原先单独塞在右栏最底下的抽屉）不会刷新。现在衔接方式搬进分镜参数并调 `renderInspector()`，设置块紧跟其后出现 | `web/h3_shot_director.js` |

### 16.2 顺带修掉的缺陷

| 缺陷 | 说明 |
|------|------|
| `install.ps1` 不幂等 | 第二次运行会把目录套进自己（`web\web\`、`vendor\vendor\`）。复制目标改成目录本身，并补了清理旧套目录的逻辑 |
| `_css_rule` 测试辅助函数 | CSS 注释会被正则吃进选择器，导致规则永远匹配不上；现在先剥注释再匹配 |
| `test_controls_have_equal_height` 启发式 | 原来靠「选择器字符串出现在哪个文件」猜 CSS 位置，注释里提一嘴就会失灵；改成两个文件都找 |
| 素材标签口径 | 「出镜人物」统一改成「参考人物」（前端常量、后端 `USAGE_BUCKET_LABELS`、报错文案、README） |

### 16.3 本轮验证

| 验证 | 做法 | 结果 |
|------|------|------|
| 前端真语法体检 | 新增 `tests/check_js_syntax.py`：借系统 Edge 无头模式用 `new Function()` 真解析（**本机没有 node**，`node --check` 用不了） | ✅ 7 个前端文件全部通过 |
| 自动化测试 | `python tests/run_tests.py` | ✅ 通过 **141** 项，失败 0 项（新增 `test_ui_refactor.py` 14 项界面契约） |
| 未定义名扫描 | `python tests/check_undefined_names.py` | ✅ 29 个文件 0 处 |
| 安装副本一致性 | SHA256 逐文件比对源与安装副本 | ✅ 40 / 40，0 缺失 / 0 多余 / 0 差异 |
| 实机加载 | 重启 ComfyUI 后查 `/object_info` | ✅ 1532 个节点类型，本扩展 30 个节点全部注册 |
| 实机前端 | `GET /extensions/h3_shot_director/*.js` 逐个查关键字符串 | ✅ 新代码全部在线；旧样式（`h3sd-usage-body`、用途单选下拉、`previewDrawer.open = true`）全部下线 |
| 实机接口 | 21 条路由逐条实调 | ✅ 0 个 404 |
| 实机元信息 | `GET /h3sd/meta` | ✅ `usage_bucket_labels` = 参考人物 / 参考背景 |

### 16.4 本轮「未验证」的项

1. 浏览器里的**实际点测**（下拉多选、微调框输入、右栏对齐的视觉观感）——本机没有浏览器自动化环境，只做了源码级静态检查与线上字符串核对；

2. 段间引导的真实出片接缝效果（与上一轮一样仍未实测）；

3. 提示词框 `min-height:34px` 在**实际字体渲染**下的像素级高度（无浏览器实测，只保证 CSS 与初始行数口径一致）。

---

## 十七、第七轮补记：两个参数框孪生化 + 衔接方式升两级（2026-11-24）

用户这一轮的反馈是：**「分镜参数框和全局参数框的样子不一样，调整到完全一样；

框内的设置项目的数量和设置项目的位置也不一样。要求对齐。」**

同时拍板了三件事：①给「全局参数」也加一个**全局衔接方式**，两个框各 9 项一一对应；

②「跟随全局」勾选框放在**标题 + 问号**的右边；③确认并处理段间引导里的「引用上段」。

### 17.1 需求与落地对照

| # | 用户要求 | 落地做法 | 涉及文件 |
|---|---------|---------|---------|
| 1 | 两个框的设置项数量、位置都一样 | 右栏改成**一对孪生面板**：九项一一对应、同序、同控件样式；末项（参考素材策略）两边都占满整行（`.h3sd-span-all`） | `web/h3_shot_director.js` |
| 2 | 全局也要能设衔接方式 | 新增 `globals.continuity_mode`（默认 `CONTINUITY_MODES[0]`）；逐镜 `continuity.mode` 改为**可为 None＝跟随全局** | `control_desk_state.py`、`web/h3sd_common.js` |
| 3 | 段间引导的五个参数也要两级 | `globals.context_frames / context_mode / context_redraw / keep_tail / reference_prev` + 逐镜同名项（None＝跟随全局） | 同上 |
| 4 | 「跟随全局」勾选框放在标题右边 | `labelNode(label, hint, extra)` 支持附加件；`overrideRow()` 把「标题 + 问号 + 勾选框」排成一行，控件因此占满整行 | `web/h3sd_common.js`、`web/h3_shot_director.js` |
| 5 | 段间引导块两个框里都要有 | 两边用**同一个可见判断** `contextVisible`（全局或本镜生效的衔接方式是段间引导即显示），结构完全同构 | `web/h3_shot_director.js` |
| 6 | 「引用上段」怎么处理 | 见 17.2 | — |
| 7 | 顺带清理 | 失效的 `shotAudioControl(current)` 删除（声音模式已被 `overrideRow` 取代）；`continuityHint` 改用**实际生效**的衔接方式 | `web/h3_shot_director.js` |

### 17.2 「引用上段」的查证与处置

用户原话是「原参考工作流 UI 里没有它，怀疑选引导+重绘后应自动关闭，如果是就隐藏它」。

**查证结果：参考工作流里确实有这一项。** `web/js/minimax_i18n.js:100` 的

`batch.continuityFromPrev = "引用上段"`，是段落面板上的**逐段勾选框**

（`minimax_timeline.js:3213 / 6707`），后端 `director/segment_continuity.py:215`、

`director/plan.py:245` 有对应字段；官方 tooltip（`minimax_i18n.js:109`）写的是

「引导+重绘：…同镜头、同画布、上下文 22 帧；**换镜请关「引用上段」**」。

它**不在**引导方式设置里，官方也**不会**因为选了「引导+重绘」就自动关它。

所以本轮**保留**这一项，但把它从「引导方式」的子设置里**独立成一行**：

它是**总闸**（决定这一镜接不接上一镜），「引导 / 引导+重绘」只决定**怎么接**。

**没有做「选引导+重绘就自动关引用上段」**，原因是：在本项目的**逐镜**架构下，

段间引导本身就是跨镜行为，后端 `reference_prev=False` 会让 `continuity_source`

变成 `CONTINUITY_SOURCE_NONE`（完全不注入上下文）——自动关掉会让「引导+重绘」

在本项目里变成**空操作**。

### 17.3 顺带补掉的后端隐患：首镜跟随全局

全局衔接方式升格后暴露一个真问题：全局设成「段间引导」或「尾帧续镜」时，

**第一个镜头没有上一镜可承接**，原本会在建图时报错，把整条任务卡死。

现在的口径：

| 情形 | 行为 |
|------|------|
| 首镜**继承**全局的「尾帧续镜 / 段间引导」 | **静默失效**：退回第一档「纯多参切帧」，本镜自己的模式与参考素材保持不变，不注入任何来自上一镜的东西 |
| 首镜**自己写死**「尾帧续镜 / 段间引导」 | 仍然**报错**（「镜头1选择了…，但它是第一个镜头」）——那是用户明确选的，要让他自己改 |

落点：`control_desk_state.py` 的 `_effective_continuity_mode()`，状态层与计划层共用同一份解析。

### 17.3 之一、旧项目的迁移口径

逐镜衔接方式从「必有值」改成「可为 None＝跟随全局」之后，**旧项目不能被悄悄改掉**：

| 情形 | 结果 |
|------|------|
| 旧项目里每一镜都存着具体的衔接方式 | **原样保留**——那一镜的「跟随全局」勾选框打开着（= 本镜自己定），行为与升级前完全一致 |
| 新建项目 / 没设过的镜 | 逐镜为 None＝跟随全局，全局那一档说了算 |

也就是说：升级**不会**让老项目的某镜从「尾帧续镜」变成「纯多参切帧」。

想改的老项目，在「分镜参数」里取消勾选「跟随全局」即可切到全局那一档。

### 17.4 本轮验证

| 验证 | 做法 | 结果 |
|------|------|------|
| 自动化测试 | `python tests/run_tests.py` | ✅ 通过 **154** 项，失败 0 项（新增 `test_continuity_overrides.py` 9 项 + `test_ui_refactor.py` 孪生面板契约 6 项） |
| 前端真语法体检 | `python tests/check_js_syntax.py` | ✅ 7 个前端文件全部通过（借系统 Edge 无头 `new Function()` 真解析） |
| 未定义名扫描 | `python tests/check_undefined_names.py` | ✅ 29 个文件 0 处 |
| 安装副本一致性 | 逐文件 MD5 比对工作副本与安装副本 | ✅ 39 / 39 一致，0 缺失 / 0 差异 |
| 实机加载 | 重启 ComfyUI 后查 `/object_info` | ✅ 本扩展 31 个节点全部注册 |
| 实机接口 | 21 条路由逐条探活（GET 对 POST 路由会回 404，改用 OPTIONS，无副作用） | ✅ 0 个 404 |
| 实机元信息 | `GET /h3sd/meta` | ✅ `continuity_modes` = 纯多参切帧 / 尾帧续镜（关闭多参）/ 手动首帧（关闭多参）/ 段间引导（运动上下文） |
| 实机前端 | `GET /extensions/h3_shot_director/*.js` 查关键字符串 | ✅ 11 处新代码全部在线（`h3sd-follow`、`h3sd-span-all`、两个 `segmentContextBlock({ overridable: … })`、「全局衔接方式」等） |

### 17.5 本轮「未验证」的项

1. 浏览器里的**实际点测**（两个框的视觉对齐、勾选框位置、控件置灰效果）——本机没有浏览器自动化环境，

   只做了源码级静态检查与线上字符串核对；

2. 「引导+重绘」的真实接缝效果（仍未实测）；

3. 首镜继承全局后**自动降级**的实际出片行为（本轮只做了计划层验证，没有真出片）。

---

## 十八、第八轮补记：主节点入口卡尺寸锁定（2026-11-24）

用户反馈：**「主节点上，打开工作台按钮所在的深蓝色框体被鼠标点击后会改变大小。锁定它的大小。」**

这一轮**第一次用真浏览器复现**——此前所有界面验证都是源码级静态检查，

而这个问题只有在真浏览器里点一下才看得出来。

### 18.1 实机复现（浏览器点测）

在内置浏览器里打开本机 ComfyUI，画布上放一个 `H3-ShotDirector`，量三组数：

| 时刻 | DOM widget 盒子宽度 | 卡片可视宽度 | 节点尺寸 |
|------|------------------|------------|---------|
| 刚放上去 | 500px | 450px | 520×412 |
| 点一下卡片 | **243px** | **219px** | 520×412 |

点一下，深蓝框体宽度少了一半多（画布缩放 0.9，所以屏幕上是 500 → 219）。

### 18.2 根因

**不是节点尺寸变了**（`node.size` 全程 520×412），变的是 **DOM widget 的盒子宽度**：

- 盒子宽度由 ComfyUI 按**节点尺寸**算出来（节点宽 − 两侧 widget margin）；

- 而入口卡原来写的是 `width:100%`——**跟着盒子撑**。

两者互相依赖成一个**反馈环**：盒子量卡片、卡片撑盒子。

点一下时盒子在某一次测量里量到了收缩值（243px ≈ 卡片的收缩适配宽度），

盒子按这个值缩回去、卡片再跟着缩——**再也回不来**。

### 18.3 修法（三道闸）

| 闸 | 做法 | 落点 |
|----|------|------|
| ① 卡片不再跟着盒子走 | `.h3sd-entry` 去掉 `width:100%`，改由 JS 写死像素宽高（`500×286`，宽度＝节点宽 − 两侧 widget margin） | `web/h3sd_common.js`（新增 `ENTRY_WIDGET_MARGIN`）、`web/h3_shot_director.js` |
| ② 节点不许拖角改大小 | `node.resizable = false` | `attachControlDesk()` |
| ③ 算出来的尺寸永远是锁定值 | 覆写 `node.computeSize()` 一律返回 `ENTRY_SIZE`；`enforceSize()` 每次重画再把卡片尺寸写死一遍 | 同上 |

### 18.4 实机验证（浏览器点测）

| 验证 | 结果 |
|------|------|
| 连点卡片标题区两次 | 盒子 500 → 500 → 500px；卡片可视宽度 450 → 450 → 450px ✅（修复前是 500 → 243px） |
| 点「打开一体化总控台」按钮 | 工作台正常打开；盒子仍 500px、卡片仍 450×257px ✅ |
| 关掉工作台 | 盒子与卡片尺寸不变 ✅ |
| 节点尺寸 | 全程 520×412；`node.resizable === false` ✅ |
| 自动化测试 | ✅ 通过 **156** 项，失败 0 项（新增入口卡尺寸锁定契约 2 项） |
| 前端真语法体检 | ✅ 7 个前端文件全部通过（Edge 无头 `new Function()` 真解析） |
| 未定义名扫描 | ✅ 29 个文件 0 处 |
| 安装副本一致性 | ✅ 39 / 39 逐字节一致 |

### 18.5 本轮「未验证」的项

1. **不同画布缩放比例**只测了 0.9；其它缩放未逐个点测；

2. **拖动节点本体**（不是点）时卡片是否跟手——未点测；

3. 老画布上的入口卡（本轮没动数据层）未单独点测。

---

## 十九、第九轮补记：右栏白屏真缺陷（漏 import）与工作台实拍（2026-11-24）

用户要求「进入工作台截个图给我看一下」。截图过程中**当场抓出一个真缺陷**：

上一轮做的孪生面板，**右栏整块是空的**——不是样式问题，是运行时炸了。

### 19.1 缺陷

控制台实拍：

```

ReferenceError: effectiveContinuityMode is not defined

    at renderInspector (h3_shot_director.js:2527:37)

    at openWorkbench (h3_shot_director.js:3264:3)

```

**根因**：`h3_shot_director.js` 用了 `effectiveContinuityMode` / `effectiveContextSettings`，

但**没有从 `h3sd_common.js` import**——上一轮加这两个公共层函数时只改了 `h3sd_common.js`，

忘了在主文件里补导入。

**为什么前面的体检全绿**：

| 体检 | 为什么查不出来 |
|------|--------------|
| 前端真语法（Edge 无头 `new Function()` 真解析） | **import 缺失不是语法错误**——解析能过，运行时才炸 |
| Python 侧未定义名扫描（`symtable`） | 只扫 `.py`，管不到 JS |
| 前端契约测试 | 只查「字符串在不在」，不查「名字能不能解析到」 |

### 19.2 修法与新增防线

| 项 | 做法 |
|----|------|
| 修复 | 主文件的 import 列表补上 `effectiveContinuityMode` / `effectiveContextSettings` |
| 新防线 | 新增 `tests/check_js_imports.py`：扫出「用了别的 web 模块导出的名字、却没 import」——Python 侧 `check_undefined_names.py` 的前端对应物 |
| 接入 | 新增 `tests/test_js_imports.py`，并进 `run_tests.py` 的测试套件 |

### 19.3 实机验证（浏览器点测）

| 验证 | 结果 |
|------|------|
| 工作台右栏 | 「分镜参数」与「全局参数」两个框**各 9 项、默认展开** ✅ |
| 九项顺序 | 衔接方式 / 声音模式 / 视频时长（秒）/ 质量步数 / 画面比例 / 分辨率 / 随机种子 / 生成策略 / 参考素材策略；全局框逐项加「全局」前缀，顺序完全一致 ✅ |
| 跟随全局勾选框 | 逐镜那边 **9 个**（标题右侧），全局那边 0 个 ✅ |
| 跨模块引用体检 | 7 个前端文件 **0 处**缺失 ✅ |
| 自动化测试 | ✅ 通过 **157** 项，失败 0 项 |
| 前端真语法 / 未定义名 | ✅ 7 个文件真解析通过 / 29 个 Python 文件 0 处 |
| 安装副本一致性 | ✅ 39 / 39 逐字节一致 |

### 19.4 这一轮暴露的方法论

界面问题**必须在真浏览器里点**，源码级静态检查查不出「运行时才炸」的那一类：

import 缺失、变量未定义、事件回调抛错——语法都合法，界面却直接空掉。

本机现在有真浏览器（内置 Browser + 本机 ComfyUI），这类问题以后先点一遍再收工。

---

## 20. 衔接方式重构为五档 + 三处界面缺陷修复

### 20.1 需求（本轮用户拍板）

把「衔接方式」从四档改成五档，所有镜头模式下语义统一：

| 档 | 可用的镜头模式 | 行为 |
|----|---------------|------|
| 独立分镜 | 全部五种 | 完全硬切，不承接上一镜的任何东西 |
| 多参续镜 | 只有多参 | 上一镜尾帧作为额外参考帧送入 |
| 首帧续镜 | 只有首帧 | 上一镜尾帧＝本镜首帧 |
| 尾帧续镜 | 只有尾帧 | 上一镜尾帧＝本镜尾帧（L2VA 唯一帧口） |
| 高级多参续镜 | 文生/首帧/尾帧/多参（首尾帧不适用） | 段间引导：音画潜空间钉进本镜 |

- 菜单顺序：独立分镜 → 多参续镜 → 首帧续镜 → 尾帧续镜 → 高级多参续镜；**默认多参续镜**。

- **取消「引用上段」开关**：硬切改由「独立分镜」表达。

- 旧四档按语义迁移：纯多参切帧→多参续镜；尾帧续镜（关闭多参）/手动首帧（关闭多参）→首帧续镜；段间引导（运动上下文）→高级多参续镜。

### 20.2 三处界面缺陷的修法

| 缺陷 | 修法 | 实测 |
|------|------|------|
| 问号悬浮提示超出页面边界 | 右栏 .h3sd-inspector .h3sd-hint-pop 改成**以问号为基准右对齐、向左展开**（left:auto;right:-6px）；中栏/左栏仍左对齐 | 右栏浮层右边缘 1283 ≈ 问号 1277，**不越界**；中栏左对齐也不越界 ✅ |
| 中栏与右栏设置框缺提示 | 自由文本框的提示**放进框内 placeholder**；下拉/数字/开关一律**问号悬浮提示**，逐镜覆盖项额外写明「当前：本镜自己定 / 跟随全局（值）」 | 中栏 **14 项**、右栏 **27 项**，**零遗漏** ✅ |
| 进度条状态不对 | 空闲时本镜阶段文案改「待命」；总进度只统计**本次计划内**的镜号；phase 为 idle（这一轮还没跑过）时计数归零 | 「镜头 -- · 待命」「全部 1 镜 · 0/1 0%」✅ |

### 20.3 过程中被真浏览器抓出来的两个缺陷（源码级检查抓不到）

| 缺陷 | 现象 | 根因 |
|------|------|------|
| ensureHintStyles() 函数体被误删 | 整个前端白屏 | 前端文件里只剩悬空的 CSS 数组元素与一个多余的注释结束符 |
| 「全局衔接方式」下拉显示**空白** | 旧项目打开后全局下拉没有选中项 | 旧状态里的「纯多参切帧」没走归一化，select 的 value 指向不存在的选项会被浏览器清空 |

两条都补了回归断言（tests/test_ui_refactor.py），并新增

tests/test_continuity_modes.py（五档逐档口径 + 旧档迁移 + 建图接线，19 项）。

### 20.4 实机验证（浏览器点测）

| 验证 | 结果 |
|------|------|
| 衔接方式下拉 | 五档，顺序与文案全对，默认「多参续镜」✅ |
| 模式栏置灰 | 多参续镜→只多参；首帧续镜→只首帧；尾帧续镜→只尾帧；独立分镜→全可选；高级多参续镜→首尾帧灰 ✅ |
| 「高级多参续镜设置」块 | 两个框里**各出现一次**，四个参数（上下文帧数/引导方式/重绘幅度/保完整）✅ |
| 「引用上段」开关 | 界面上**已下线**（全页扫描 0 处）✅ |
| 自动化测试 | ✅ 通过 **177** 项，失败 0 项 |
| 前端真语法 / 未定义名 / 跨模块引用 | ✅ 7 个文件真解析通过 / 29 个 Python 文件 0 处 / 0 处缺失 |
| 安装副本一致性 | ✅ 39 / 39 逐字节一致 |
| 在线接口 | /h3sd/meta 五档正确、31 个节点、21 条路由无 404 ✅ |

### 20.5 这一轮的方法论

「**少写一个函数体**」和「**下拉选不中就变空白**」都是语法合法、编译通过、单测全绿的失败。

唯一挡住它们的是**在真浏览器里点一遍**——所以本轮起，前端改完一律：

静态体检 → 全量单测 → 装到 ComfyUI → **浏览器实测**（数一数提示覆盖、下拉有没有空白、模式栏对不对）。

---

---

## 21. 悬浮提示改成「全局浮层」+ 参数提示改用参考工作流口径

### 21.1 需求（本轮用户提出）

1. 右栏的悬浮提示折叠到了中栏下方（还被告示框体盖住）——要把提示移到最上方，或用别的方式保证完整显示。

2. 参数提示**优先使用参考工作流中的描述**；和本工作流有合并时**允许叠加**。

### 21.2 提示浮层：从「挂在问号底下」改成「挂在页面上的全局单例」

旧方案浮层是问号的子元素、绝对定位在问号底下，右栏问号贴着页面右边缘，

往左一展开就伸到中栏底下、还被中栏的框体盖住（用户截图里的红框）。

第 20 轮改成「以问号为基准右对齐」也没解决——**定位基准本身就错了**：

浮层挂在问号里，怎么对齐都还在中栏那个层级里。

| 改动 | 说明 |
|------|------|
| 浮层唯一 | 全局只有一个 `.h3sd-hint-pop`，挂在 `document.body` 上，不挂在问号里 |
| 定位方式 | `position:fixed`（不再是 absolute），坐标由 JS 摆 |
| 摆位规则 | 默认**向上展开**；问号贴视口顶边时改为向下；左右都夹在视口内（留 8px 边距） |
| 层级 | `z-index:1000020`，盖过工作台页面（1000000）、弹窗（1000002）、帮助抽屉（1000005） |
| 显隐 | 改由 JS 控制（mouseenter / mouseleave / focus / blur），不再依赖 CSS `:hover` |
| 跟随 | `resize` / `scroll`（capture）时重新摆位；问号已经不在了就收起来 |
| 文案换行 | `white-space:pre-line`，一段一行 |

实测：右栏「参考素材策略」浮层 左 1133 / 右 1453 / 视口宽 1531 —— **完整在视口内**，

并且**盖在中栏之上**（截图可见），不再折叠到中栏下方。

### 21.3 参数提示：参考工作流优先，有合并就叠加

参考工作流（只读插件 `comfyui_minimaxh3_director`）的中文提示文案已逐条提取，

在工作台前端建成 `REF_HINTS` 表；界面上的问号提示统一走 `hintText(参考原文, 本工作台补充)`，

固定两行显示：

```

参考工作流：……

本工作台：……

```

| 参数 | 参考工作流原文来源 |
|------|-------------------|
| 画面比例 | `tooltip.aspectRatio` |
| 声音模式 | `tooltip.audioMode` |
| 参考素材策略 | `tooltip.refImageSize` |
| 视频时长 | `tooltip.fl2vShotDuration` + 节点级时长说明 |
| 引导方式 | `tooltip.continuityMode` |
| 重绘幅度 | `tooltip.continuityRedraw` |
| 保完整 | `tooltip.continuityKeepTail` |
| 段间引导（衔接方式的高级档） | `tooltip.segmentContinuity` |
| 上下文帧数 | `tooltip.segmentContinuity` 里的「默认上下文 22 帧」 |
| 首帧 / 尾帧 | `tooltip.fl2vStartSlot` / `tooltip.fl2vEndSlot` |
| 全局提示词 | `placeholder.t2vCommonPrompt` |
| 分镜提示词 | `placeholder.batchDefault` |

**只叠加同名同义的参数。** 本工作台独有的口径（五档衔接方式、景别、镜头速度、

人物动作幅度、宫格、创作方式、步数、调度器、加速策略、模型组件）**不套参考文案**——

例如参考用的是「百万像素 / 最长边」口径，本工作台用的是 360p–1080p 档位，照搬会说错；

机制不同的（如分辨率那一项）也保留本工作台自己的说法。

顺带把几处**框内 placeholder** 按参考口径改写了：

- 全局提示词 → 「公共提示词（拼在每一镜提示词前面）」；

- 分镜提示词 → 与参考的 `placeholder.batchDefault` 对齐；

- 禁止项 → 补上「MiniMax H3 没有反向提示词框」——禁止项实际是拼进提示词的「稳定性约束」，

  参考工作流明确说 H3 没有反向提示词，这里说清楚，免得误解成有独立的负向通道。

### 21.4 本轮被真浏览器抓出来的第三个同类缺陷

`hintText()` 返回的是**字符串**，第一版直接 `appendChild(hintText(...))`，

浏览器抛 `parameter 1 is not of type 'Node'` —— 工作台中栏从「全局提示词」那一行起

整块渲染不出来（编辑器只剩模式栏和标题行），右栏一片空白。

语法检查、导入检查、未定义名扫描、179 项单测**全部照常通过**。

这是第 20 轮那两个缺陷之后的**第三例**「静态全绿、实际白屏」。

修法：三处都改回 `hintIcon(hintText(...))`；并加了一条静态断言

（`tests/test_web_layout_contract.py`），任何前端文件里出现

`appendChild(hintText` / `.append(hintText` 直接判失败。

### 21.5 实机验证（浏览器点测）

| 验证 | 结果 |
|------|------|
| 工作台渲染 | ✅ 中栏 + 右栏 49 项设置、49 个问号图标，无报错 |
| 浮层定位 | ✅ `position:fixed` + `z-index:1000020` + 挂在 `body` 上 |
| 浮层不越界 | ✅ 右栏「参考素材策略」浮层 左 1133 / 右 1453 / 视口 1531，完整在内 |
| 浮层不被盖 | ✅ 截图可见浮层**盖在中栏之上**（旧版藏到中栏底下） |
| 文案叠加 | ✅ 「参考工作流：…」+「本工作台：…」两行，`white-space:pre-line` |
| 自动化测试 | ✅ 通过 **179** 项，失败 0 项 |
| 前端真语法 / 未定义名 / 跨模块引用 | ✅ 7 个文件真解析通过 / 29 个 Python 文件 0 处 / 0 处缺失 |
| 安装副本一致性 | ✅ 39 / 39 逐字节一致 |
| 在线接口 | `/h3sd/meta` 五档正确、31 个节点、21 条路由无 404 ✅ |

### 21.6 这一轮补的静态防线

| 断言 | 挡住的失败 |
|------|-----------|
| `hintText` 必须包在 `hintIcon` 里 | DOM API 收到字符串 → 整块面板渲染不出来 |
| 浮层必须 `position:fixed` + 挂在 `body` + 由 `placeHintPop` 摆位 | 退回「挂在问号底下」→ 右栏提示伸进中栏 |
| `REF_HINTS` 必须真的接到界面上 | 参考文案表摆着不用（等于没改） |

---

---

## 22. 底栏进度条：百分比找回来 + 上下两条一样长

### 22.1 现象（本轮用户反馈）

1. 分镜进度条的**百分比不见了**；

2. **上下两个进度条长度不一**。

### 22.2 根因

| 现象 | 根因 |
|------|------|
| 分镜那一条没有百分比 | 第 20 轮给本镜进度条加了 `hidePercent`，理由是「百分比已经写进标签里，右边不重复」。但标签里的百分比**只在采样阶段才有**，于是加载权重、条件构建这些阶段**一个数字都不剩** |
| 两条条一长一短 | 底栏是 `.h3sd-progress-stack`，每行各是一个独立 grid，标签列写成 `minmax(88px,auto)` —— **列宽跟着每行自己的文案长度走**。上行「镜头 -- · 待命」短（88px），下行「全部 1 镜 · 0/1 0%」长（99px），两行的进度条起点因此错开 11px、长度差 11px |

实测（改前）：上行 track 左 725 / 宽 504，下行 track 左 736 / 宽 493；上行百分比 `null`。

### 22.3 改法

把每行的结构固定成**三格**：**标签（固定 128px）｜进度条（自适应）｜百分比（固定 42px，右对齐）**。

| 改动 | 说明 |
|------|------|
| 列宽 | `.h3sd-progress-stack .h3sd-progress` 的列宽改成 `128px minmax(70px,1fr) 42px`，**全是固定值**，不再跟内容走 |
| 百分比独立成格 | `renderProgressBar` 生成的 DOM 由「文案（标签+百分比）」改成「标签｜条｜百分比」，百分比用 `.h3sd-progress-pct` 单独占一格 |
| 本镜条的百分比 | 去掉 `hidePercent`，标签只写阶段名（「镜头 01 · 采样」），百分比交给右端那一格 → **不再重复两遍，也不再消失** |
| 窄屏 | ≤760px 时进度条本体隐藏，补一条 `minmax(0,1fr) 42px`，标签与百分比仍并排 |

### 22.4 实机验证

| 验证 | 结果 |
|------|------|
| 两条进度条起点 | 上行 765 / 下行 765，**一致** ✅ |
| 两条进度条长度 | 上行 414px / 下行 414px，**一致** ✅ |
| 百分比位置 | 两条都在 x=1187（宽 42），**上下对齐** ✅ |
| 百分比可见性 | 两条都显示「0%」，**本镜那一条不再空着** ✅ |
| 自动化测试 | ✅ 通过 **181** 项，失败 0 项（新增两条回归断言） |
| 前端真语法 / 未定义名 | ✅ 7 个文件真解析通过 / 29 个 Python 文件 0 处 |
| 安装副本一致性 | ✅ 39 / 39 逐字节一致 |

新增两条静态断言（`tests/test_web_layout_contract.py`）：

- 底栏进度条的标签列**不能**再出现 `minmax(88px,auto)`，且必须含 `128px` / `42px` 两个固定列宽；

- `hidePercent` 这个开关**不准**再出现在代码里（注释里提到不算，断言只查 `hidePercent: true` 与 `options.hidePercent`）。

---

---

## 23. 衔接方式双向锁定 + 受限项置灰 + 种子口径 + 导演包落位

### 23.1 需求（本轮用户提出六条）

1. 高级多参续镜未按多参续镜规则置灰中栏的模式选择；

2. 选择中栏模式类型后，按规则**反向**置灰分镜参数、全局参数里的衔接方式下拉；

3. 其他有限制的选项采用同样的方式置灰对应限制选项；

4. 随机种子核对「0 为随机」还是「-1 为随机」，按正确参数改提示备注；

5. 因为有选项调整，检查导演包参数的落位情况；

6. 完成后生成「导演包的详细制作方法」Skill，保证用它做出来的包能正确落位。

### 23.2 锁定做成双向的

| 方向 | 规则 | 表现 |
|------|------|------|
| 正向 | 衔接方式 → 锁哪些镜头模式（`CONTINUITY_MODE_LOCKS`） | 模式栏里不能用的模式**置灰** |
| 反向 | 镜头模式 → 能用哪些衔接方式（`allowedContinuityModesForShot`） | 两个衔接方式下拉里冲突的档位**置灰** |

本轮把「高级多参续镜」改成**与「多参续镜」同规则**（只锁多参模式）：

段间引导钉的是上一镜的多参结果，用别的模式没有上一镜的多参结果可钉。

**连带后果（重要）**：多参模式必须至少有一个已启用的参考素材，

否则生成前就会报错「镜头N是多参模式，但没有任何已启用的参考素材」。

高级档锁多参模式之后，这条约束对高级档同样成立。

界面上的两条兜底：

- **全局下拉的置灰范围**：全局那一档会强制所有「跟随全局」的镜头切到它锁定的模式，

  所以只要有一个跟随全局的镜头跟它不兼容，这档在全局下拉里就不能选；

  自己单镜定了衔接方式的镜头不受全局管，不参与这个判断。

- **换模式时的自动纠正**：生效中的衔接方式与新模式不兼容时（导入的旧状态、外部改过的状态），

  自动改成「独立分镜」——它对所有模式都成立，用户刚选的镜头模式得以保留，

  并且在模式栏下面给一行说明。

### 23.3 其他受限项：同样的置灰方式

| 选项 | 限制 | 依据 |
|------|------|------|
| 分镜图宫格 / 宫格读取顺序 | 只在多参模式生效 | 建图时只有 `Ref2VA` 才把宫格参数送进导演节点 |
| 参考素材策略（逐镜 / 全局） | 只在多参模式生效 | 参考图缩放只送进多参模式的导演节点与生成器 |
| 多参主模型 / Turbo 权重（多参） | 项目里没有多参镜头时置灰 | 家族分流：多参走 ref2va 家族 |
| 主模型 / Turbo 权重（其余四种） | 项目里没有非多参镜头时置灰 | 家族分流：其余四种走 fl2va 家族 |

置灰的做法统一成一条：`select()` 的选项可以是 `[值, 文案, 是否禁用]`，

第三项为真时该 `<option>` 带 `disabled`（看得见、点不动）。

### 23.4 随机种子：-1 才是随机

后端 `_resolve_seed()` 的口径是「种子为**负数**表示每次随机；非负数是固定种子」，

状态默认值也是 `-1`。原来的提示写的是「填 0＝每次随机」——**说反了**，已改成：

> 填 -1＝每次随机；填 0 或别的非负数＝固定种子，每次生成结果一致，方便复现。

逐镜与全局两处提示都改了，并补了断言把「0 是固定种子」钉死。

### 23.5 导演包落位检查：查出一个真缺陷并修掉

导出 → 导入的往返逐字段核了一遍，**参数**这一层没问题：

镜头模式、衔接方式、段间引导四个参数、逐镜与全局的声音模式、分行提示词、

运镜焦点、素材微调、全局种子与全局衔接方式都跟着包走。

但查出一个**素材落位**缺陷：

| 缺陷 | 现象 | 根因 |
|------|------|------|
| 同一份素材被多镜引用，导入后素材池里多出重复条目 | 两镜共用一张参考图 → 导入后素材池两条，素材库出现重复 | 包里每镜各存了一份素材文件（`asset_groups/01/…`、`asset_groups/02/…`），导入时按**文件路径**认素材，于是每镜各建一个池条目 |

修法：导入时把「源项目的素材 id → 本机池 id」的映射提到**跨镜头共用**，

同一份素材只在第一镜落一次池，后面的镜头直接复用那个条目，

文件也不再重复写一份到 input 目录。修完素材池里恢复成一条。

### 23.6 实机验证

| 验证 | 结果 |
|------|------|
| 模式栏按衔接方式置灰 | 多参续镜→只多参；首帧续镜→只首帧；尾帧续镜→只尾帧；**高级多参续镜→只多参**；独立分镜→全可选 ✅ |
| 逐镜衔接方式下拉 | 多参镜头下「首帧续镜」「尾帧续镜」置灰，其余可选 ✅ |
| 全局衔接方式下拉 | 按「跟随全局的镜头」判定；自定了档的镜头不参与 ✅ |
| 宫格 / 参考素材策略 | 多参镜头下可选，切到别的模式即置灰 ✅ |
| 模型面板家族下拉 | 项目里只有多参镜头时，fl2va 家族的主模型与 Turbo 权重置灰，并写明「暂时用不上」✅ |
| 随机种子 | 界面显示 -1，提示改为「-1＝每次随机」✅ |
| 自动化测试 | ✅ 通过 **193** 项，失败 0 项（新增 12 项） |
| 前端真语法 / 未定义名 / 跨模块引用 | ✅ 7 个文件真解析通过 / 29 个 Python 文件 0 处 / 0 处缺失 |
| 安装副本一致性 | ✅ 39 / 39 逐字节一致 |

---

## 24. 导演包制作说明书 + 导入落位缺陷修复（第 6 项需求）

### 24.1 用户指出的两个问题与整改

验收时用户提了两个问题，都打在要害上：

| # | 用户的问题 | 根因 | 整改 |
|---|---|---|---|
| 1 | 「项目有问题的情况下你硬写 skill 为什么不直接把问题修了？」 | 我把「全局衔接方式不随包落位」当成产品缺口，用说明书里的「每镜写死 `continuity.mode`」去绕——等于**用文档掩盖 bug** | **直接修产品**：导入端补齐全局参数的落位清单；说明书同步改成新口径 |
| 2 | 「你写的什么狗屁 skill，我分发项目以后，有些你提到的文档和文件都不会分发出去，其他 AI 能通过你这个 skill 知道这个导演包怎么做？」 | 说明书和校验器都在仓库根的 `.minimax/skills/` 里，而 `install.ps1` 只分发扩展目录 —— **skill 是断链的**，别人的 AI 读不到 `references/*.md` 和校验器 | **说明书与校验器搬进扩展目录**（`docs/` + `tools/`），随扩展一起走；skill 改成自包含薄壳 |

两条都改了，不是打补丁。

### 24.2 交付物（现在的形态）

| 位置 | 文件 | 作用 |
|---|---|---|
| **扩展目录（随扩展分发）** | `custom_nodes/h3_shot_director/docs/导演包制作.md` | **权威全文**：包结构 + 每个 JSON 字段表 + 「字段 → 落到界面哪里」对照 + 硬约束 + 最小可用模板 |
| **扩展目录（随扩展分发）** | `custom_nodes/h3_shot_director/tools/validate_pack.py` | 校验器（**只查不改**），零依赖（只用 `zipfile` / `json`） |
| 仓库根（MCode skill） | `.minimax/skills/h3sd-director-pack/SKILL.md` | **自包含**速查版（结构 / 字段表 / 硬约束）——拿不到扩展目录也能照着做 |
| 仓库根（MCode skill） | `.minimax/skills/h3sd-director-pack/references/*.md` | 指向扩展里那份权威全文（**只留一份全文，避免两份漂移**） |
| 仓库根（MCode skill） | `.minimax/skills/h3sd-director-pack/scripts/validate_pack.py` | 扩展里那份的**逐字节副本**，由测试锁住一致 |

`install.ps1` 复制扩展目录的全部内容 → 说明书与校验器**跟着扩展走**。

实测装机副本从 39 个文件变成 **41 个逐字节一致**（多出来的正是 `docs/` 与 `tools/`）。

### 24.3 说明书里必须写清的四条真事实

这四条都是查源码查出来的、且**从界面或包结构上看不出来**的事：

| # | 事实 | 不写清会怎样 |
|---|---|---|
| 1 | 衔接方式**锁死**镜头模式：多参续镜 / 高级多参续镜 → 只有 `Ref2VA`；首帧续镜 → `I2VA`；尾帧续镜 → `L2VA`；独立分镜不锁 | 包里写错**不报错**，导入时按锁定表把镜头模式**静默改写**；多参镜头没有素材则要到生成期才报「镜头N是多参模式，但没有任何已启用的参考素材」 |
| 2 | 全局提示词走 `shared_params/shared_params.json` 的 `prompt_text` **独立通道**，与「覆盖全局」无关 | 把它只放 `pack.json` 的 globals 里、指望勾「覆盖全局」才落位，会丢 |
| 3 | 自产包的 `keyframes` / `loras` / 本镜 `timeline` **只写不读** | 写了以为能带走，导入后其实没有对应落位 |
| 4 | **每镜都要写死 `continuity.mode`** | 全局衔接方式只在勾「覆盖全局」时随包落位；没勾时跟随全局的镜头会按**接收方**的全局档执行，上一镜尾帧承不承接就不一样了，而且不报任何错 |

### 24.4 校验器

```powershell

python <扩展目录>\tools\validate_pack.py <包.zip>

```

只查不改，分三级：**ERROR**（不能导入）/ **WARN**（可能丢参数）/ **INFO**（已知无害的事实）。

查的范围：

- 包结构：`pack.json` 的 format / formatVersion / schema、`timeline.json`、`shared_params/`、至少一个 `group.json`

- 每镜：镜头序号（唯一、连续、与目录编号一致）、镜头模式合法性、时长范围、提示词有内容、段名合法

- 衔接：`continuity.mode` 合法且**与镜头模式相容**、段间引导四参数取值范围、**衔接方式不许留空**

- 素材：多参镜头必须有素材、非多参镜头不许带素材、素材文件必须在包里、`usage` 与 `usage_tweaks` 里的 id 必须在本镜 `references` 里声明、同一源 id 在各镜的 kind 不得自相矛盾

校验器跟扩展源码是**绑在一起**的：`tests/test_skill_pack_validator.py` 拿后端**真导出的包**

去跑校验器，规则写歪了立刻红；还会断言扩展里那份说明书和校验器都在、

且校验器与 skill 目录里的副本**逐字节一致**。

### 24.5 lint（等价实现）

本机**没有 node**，跑不了官方 `node scripts/lint-skill.js`。

于是按官方脚本逐条复刻了一份 Python 版：`tests/check_skill_lint.py`

（frontmatter 解析、name kebab-case 且与目录同名、description 触发短语、

禁用 frontmatter 字段、正文 ≤500 行、README 式反模式、禁用文件、references 链接可解析）。

对 `.minimax/skills/h3sd-director-pack/` 执行结果：**8 项全 OK，0 错误 0 警告**。

### 24.6 评测（带 Skill / 不带 Skill 各做一份）

同一份需求（短片《雨夜追光》三镜：镜1 文生独立分镜、镜2 多参续镜带一张主角参考图、

镜3 高级多参续镜共用同一张图 + 段间引导 22/guide/0.1/保完整，外加全局提示词与种子 -1），

两个后台 worker 子代理各做一份包：

| | 带 Skill | 不带 Skill（只读源码自行逆向） |
|---|---|---|
| 产出耗时 | **约 5 分钟** | **80 分钟仍在逆向源码，未产出包**（中途催促收尾后仍无产出，已中止） |
| 调研动作 | 读完 SKILL.md 与两份 references 后，直接核对源码字段名 | 逐个模块翻 `control_desk_director_pack.py` / `control_desk_state.py` / `h3_reference_pack.py` / `core.py`，反复确认字段名与常量 |
| 校验器结果 | **0 错误 0 警告** | 无（没有校验器可用） |
| 真导入端到端落位 | **22 / 22 项 PASS** | 未做 |

端到端落位核验用的是扩展**自己的** `import_pack()`，逐项断言：

镜头模式、衔接方式、段间引导四参数、时长、提示词正文、素材绑定、用途桶、素材微调、

全局提示词、全局种子、跨镜共用素材在素材池里只有一条、两镜认回同一条素材、导入报告无缺失。

### 24.7 评测抓出并修掉的三个真缺陷

评测的价值不在于「有没有赢」，而在于它把说明书本身的问题逼出来了。

带 Skill 的那次评测直接指出了三处，全部已修：

| # | 缺陷 | 现象 | 修法 |
|---|---|---|---|
| 1 | **校验器与自家导出器互相打架** | 第一版校验器把「同一素材 id 在不同镜头指向不同文件」报成警告。但导出端本来就在每镜目录里各放一份副本——于是**自家导出的包必然触发自家警告** | 改成：同 id 指向不同文件**正常**（报 OK）；只查真正自相矛盾的：同 id 的 `kind` 不一致（ERROR）、`alias` 不一致（WARN） |
| 2 | **告警分级缺失，重要告警被淹没** | 「只写不读」的字段（`keyframes` / `loras` / 本镜 `timeline`、`shared_params` 里的全局参数）也报 WARN，每份包 10+ 条噪音，把**唯一要紧的那条**埋掉了 | 引入 INFO 级：只写不读 → INFO；真正会丢参数的 → WARN |
| 3 | **说明书内部两处自相矛盾** | 举例里还在教人写 `globals.continuity_mode`；失败处理里说镜头顺序看 `timeline.json`（而它导入端不读） | 举例改成「每镜写死 `continuity.mode`」；顺序说明改成「由 `group.json` 的 `index` 决定」 |

另外评测还带出一条**说明书没写清的语义**：`usage_tweaks` 是**逐镜**的——

共用一份素材的两个镜头，微调提示词要各写各的，不会自动继承。已补进说明书。

### 24.8 产品修复：导入端补齐全局参数落位

这一节是 24.1 第 1 条的落地——**不再用文档绕，直接修**。

改的是 `control_desk_director_pack._import_our_zip`：

| 修的问题 | 改法 |
|---|---|
| `globals.continuity_mode` 与 `globals.context_*` 不落位 → 跟随全局的镜头到了接收端行为就变了 | 落位清单补齐 `continuity_mode` / `context_frames` / `context_mode` / `context_redraw` / `keep_tail` |
| `globals.duration_seconds` 不落位 → 全局时长丢了 | 一并补进落位清单 |
| 落位口径不统一（有的是「包里没给就写空」，有的是「保持本机」） | 统一成「**包里给了才写，没给保持本机原样**」 |
| 包里 `globals.continuity_mode` 是空串或乱写时会被原样写进去 | 只认合法档位（`独立分镜` / `多参续镜` / `首帧续镜` / `尾帧续镜` / `高级多参续镜`），空串或乱写不落位 |
| **勾「覆盖全局」且包里没有 `globals.prompt_text` 时，全局提示词被清空** | 只在 `pack.json` 也带了 `prompt_text` 时才覆盖；`shared_params` 落位的那份不再被冲掉 |

实测（来源项目全局衔接方式＝多参续镜，接收项目全局衔接方式＝独立分镜）：

| 场景 | 修复前 | 修复后 |
|---|---|---|
| 勾「覆盖全局」 | 接收后全局＝**独立分镜**（包的 值丢了） | 接收后全局＝**多参续镜** ✅ |
| 不勾「覆盖全局」 | 接收后全局＝独立分镜 | 接收后全局＝独立分镜（保持本机，语义自洽） ✅ |
| 勾「覆盖全局」、包里只有 `shared_params` 的提示词 | 全局提示词**被清空** | 全局提示词保留 ✅ |

### 24.9 验证

| 验证 | 结果 |
|---|---|
| 单元测试 | ✅ 通过 **212** 项，失败 0 项（新增 19 项：全局参数落位、校验器与源码绑定、分发一致性） |
| Skill lint（Python 等价实现官方 `lint-skill.js` 全部规则） | ✅ 8 项全 OK，0 错误 0 警告 |
| 带 Skill 产出包跑校验器 | ✅ 0 错误 0 警告 |
| 带 Skill 产出包真导入端到端落位 | ✅ 22 / 22 项 PASS |
| **真实 HTTP 导入**（重启后的 ComfyUI 实机） | ✅ 勾「覆盖全局」：全局衔接方式＝包里的「多参续镜」、时长＝5、种子＝-1、全局提示词保留；不勾：全部保持本机原值。两种场景 0 失败 |
| 分发一致性 | ✅ 扩展内说明书与校验器都在；两份校验器逐字节一致 |
| 前端真语法 / 未定义名 / 跨模块引用 | ✅ 7 个文件真解析通过 / 30 个 Python 文件 0 处 / 0 处缺失 |
| 安装副本一致性 | ✅ 41 / 41 逐字节一致（同步后） |
| 线上接口 | ✅ `/h3sd/meta` 五档衔接方式正确、31 个节点、21 条路由无 404、线上 JS 关键字符串 20 处全命中 |

---

## 25. 镜头模式优先：衔接方式不再偷偷改写（第 25/26 节需求）

### 25.1 用户提出的问题

用户反馈：**「我在全局多帧参考的情况下，中栏的模式已经变成多参，分镜的衔接方式就无论如何

不能切换中栏的模式和分镜参数的首帧续镜和尾帧续镜了。」**

根因不在界面，在**语义**。上一轮把「衔接方式 ↔ 镜头模式」做成了**隐式双向锁定**：

1. 界面把用不了的模式与档位**置灰**；

2. 切换衔接方式时**自动改写**镜头模式；切换镜头模式时**自动改写**生效衔接方式。

两个后果叠加：全局档一旦选定，用户**没有出口**——它已经把自己的镜头模式改了；

而「置灰」是**不给理由**的，用户只看到一堆灰项，不知道该改哪一个。

本轮把这条隐式互锁拆掉，换成：**模式优先 + 冲突显式报错 + 阻断生成**。

### 25.2 口径对照（旧 → 新）

| 维度 | 旧（双向隐式锁定） | 新（模式优先 + 显式冲突） |
|---|---|---|
| 谁说了算 | 衔接方式与镜头模式互相锁 | **镜头模式优先**；衔接方式永远不改写模式 |
| 界面表现 | 用不了的模式/档位**置灰** | **一律不置灰**，所有选项永远可选 |
| 切换衔接方式 | 自动把镜头模式带到该档允许的模式 | **什么都不改** |
| 切换镜头模式 | 生效衔接方式不成立时自动改成「独立分镜」 | **什么都不改**，只把冲突指出来 |
| 不相容时 | 用户被系统自动摆平，看不出发生了什么 | **红框 + 中栏说明行 + 拦停生成**，说清镜头号、两个值、根因与可改档位 |
| 修复手段 | 系统自动改 | **没有自动修复**；只给只读指引，改哪一项由用户决定 |

### 25.3 冲突判定

前后端各有一份锁定表，口径必须一致（由测试逐字比对锁住）：

| 衔接方式 | 相容的镜头模式 |
|---|---|
| `独立分镜` | 五种模式都相容 |
| `多参续镜` | 只有 `Ref2VA`（多参） |
| `高级多参续镜` | 只有 `Ref2VA`（多参） |
| `首帧续镜` | 只有 `I2VA`（首帧） |
| `尾帧续镜` | 只有 `L2VA`（尾帧） |

**「生效衔接方式」**＝这一镜勾了「跟随全局」就取全局那一档，没勾就取本镜自己写的档。

**根因**分两种：`shot`＝这一镜自己写死了档位；`global`＝它跟随全局。

冲突是**派生状态**：不写进状态 JSON、不进导演包、不做 schema 迁移——

它每次都从「当前状态 + 锁定表」现算，因此不存在「旧状态带冲突残留」的问题。

### 25.4 首镜规则

第一镜没有上一镜可承接，所以「静默降级」和「真冲突」必须分清：

| 情形 | 结果 |
|---|---|
| 第一镜**跟随全局**，全局是续镜档 | **静默降级为「独立分镜」**，不算冲突、不报错 |
| 第一镜**显式写死**续镜档，模式与该档**不相容** | 先报**冲突**（模式不相容在前） |
| 第一镜**显式写死**续镜档，模式与该档**相容** | 报「第一个镜头没有上一镜」 |

「跟随全局」降级**只作用于第一镜**：第二镜起照常按全局档承接。

### 25.5 冲突的表现（三处，只读）

| 位置 | 表现 |
|---|---|
| 镜头参数框 / 全局衔接方式框 | **只把边框变红**（`.h3sd-field-error`）；字体、背景、其它控件一律不动 |
| 镜头轨卡片 | 加 `.conflict` 类，边框变红；边框优先级 冲突红 > 选中青 > 自定浅黄 > 默认深色 |
| 中栏 | 常驻一行只读提示（`.h3sd-notice.h3sd-conflict-notice`），**只显示本镜的冲突**：镜头号、两个打架的值、根因、可以改成哪几档。别的镜头有冲突时，只在那一镜的卡片上标红，不在中栏刷屏 |

**只改边框色**是用户拍板的口径：颜色是唯一信号，不靠文字颜色、不靠置灰、不靠弹窗。

### 25.6 生成与导出双拦

- **前端**：生成按钮在有冲突时 `disabled`；点击处理里再判一次（防状态竞态）。

- **后端**：`resolve_control_desk_plan` 在建图之前抛错，消息形如

  `镜头N：镜头模式「X」(CODE) 与 生效衔接方式「Y」冲突，请改其中一项后再生成`。

  这个检查**排在「首镜没有上一镜」之前**——模式不相容是更根本的问题。

- **导出**：导演包导出前检查冲突并抛错，消息含「导出已拦下」与逐条的镜头号、两个值、根因、候选档位。

- **导入**：**放行**。导入不静默改写 `mode`，冲突写进导入报告的 `conflicts`，前端随后自动弹出**冲突处理窗口**。

### 25.7 三项追加需求

| # | 需求 | 落地 |
|---|---|---|
| 1 | **保完整默认关闭** | 全局缺省 `keep_tail` 由 True 改成 False（逐镜缺省 / 全局默认 / 全局归一化三处），前端两处兜底值同步改成 False；显式值与老状态不动 |
| 2 | **左栏上传与素材库对齐** | 两边共用同一个 `uploadIntoPool` 流程：同一套命名去重（`uniqueFileName`）、同一套「复制进项目目录」的规则 |
| 3 | **缩略图进素材库替换** | 素材库弹窗支持 `target` 模式：`{kind,index}` 替换某个槽位、`{keyframe}` 替换首帧/尾帧；条目上出现「用于此槽位」按钮；缩略图可点；类型校验；同一素材已占别的槽位时先解绑再占位 |

补充：**参考素材区新增「上传参考X」按钮**（图片/视频/声音页签上方），

上传后占用**该类型下一个空闲槽位**，槽位满了明确提示而不是静默失败。

### 25.8 冲突处理窗口（仅导入后）

导入导演包若带着冲突，**照收不误**，随后弹一个窗口：

- **逐条**列出冲突，每条给出可选档位按钮与**后果说明**

  （例如「首帧续镜＝锁定首帧模式；本镜绑定的首帧关键帧会被上一镜尾帧顶掉」）；

- 两个**批量出口**：①全部改独立分镜；②把全局衔接方式改成一档兼容的；

- 一个**放行**出口：「放行，稍后手动改」。

**没有**强制导出的入口，也没有批量修复写回状态的动作——写回必须是用户明确点的那一下。

### 25.9 文档与校验器口径同步

| 文件 | 改动 |
|---|---|
| 扩展内 `docs/导演包制作.md` | `mode` 行、`keep_tail` 行、4.1 推论、4.5 表、自检清单同步成「冲突会被提示、生成前需逐条修改」 |
| 仓库 skill `.minimax/skills/h3sd-director-pack/SKILL.md` | 步骤 1、推论、表 5、Failure handling、`keep_tail` 行同步 |
| 扩展内 `tools/validate_pack.py`（及 skill 内副本，**逐字节一致**） | 错误文案改成「导入后会被提示冲突（生成前需逐条修改），请把 mode 改成 X，或换一档衔接方式」 |
| 仓库根 `README.md` | 能力表新增 4 条；「上下镜衔接的五种方式」整段改写成「镜头模式优先」；校验器说明补一段 |
| 扩展 `README.md` | 能力表第 5/13 行改写、新增 4 条；「核心概念」补「衔接方式与冲突」小节；校验器说明补一段 |

### 25.10 本轮修掉的真缺陷

这几处**编译能过、单测全绿**，只有真跑起来才炸：

| # | 缺陷 | 现象 | 修法 |
|---|---|---|---|
| 1 | `h3sd_pack.js` 漏导入 `button` | 跨模块引用检查直接报错 | 补导入 |
| 2 | 生成按钮点击处理里 `plan` 在 `const` 声明**之前**被使用 | 点生成必崩（TDZ ReferenceError） | 把 `const plan = parseRunPlan(state);` 前移；文案「请在左栏改」改成「请在中栏改」 |
| 3 | CSS 特异性：`.h3sd-conflict-notice`（1 类）被 `.h3sd-notice.info`（2 类）压掉 | 冲突提示行**看不见** | 改成 `.h3sd-notice.h3sd-conflict-notice` |
| 4 | 镜头卡边框靠书写顺序决定优先级 | 冲突红可能被选中青压掉 | 显式排优先级：冲突红 > 选中青 > 自定浅黄 > 默认深色 |
| 5 | 前端两处 `keep_tail` 兜底仍是 True（`?? true` / `pick(..., true)`） | 与「保完整默认关闭」口径不一致 | 两处兜底改成 False |
| 6 | 生成按钮的冲突禁用只在**运行态同步**时算一次 | 用户改完衔接方式，按钮看上去**还是可点的**（真浏览器实测才暴露：禁用状态没跟上） | 状态一变就重算：新增 `lockRunButtonOnConflict()`，在 `renderEditor()` 里调用；并在布局契约测试里加断言锁住 |

### 25.11 静态验证

| 验证 | 结果 |
|---|---|
| 单元测试 | ✅ 通过 **248** 项，失败 0 项（新增 `tests/test_continuity_conflicts.py`；改写 `tests/test_web_layout_contract.py` 的置灰契约） |
| 前端真语法 | ✅ 7 个文件真解析通过（本机无 node，用 Edge 无头模式 + `new Function` 真解析） |
| 未定义名扫描 | ✅ 30 个 Python 文件 0 处 |
| Skill lint | ✅ 8 项全 OK，0 错误 0 警告 |
| 装机副本一致性 | ✅ 同步后逐字节一致（`tests/check_live_install.py`） |

### 25.12 待用户拍板的口径（已按建议默认值实现）

| # | 待定项 | 本轮实现 |
|---|---|---|
| U1 | 首镜降级是否保留 | 保留：跟随全局的第一镜静默降级为独立分镜 |
| U3 | 是否加「本镜自己定」快捷按钮 | **未做**（要加再说） |
| U6 | 镜头轨徽标文案 | 「全局」/「自定」 |
| U7 | 自定分镜配色 | 浅黄 `#c8a44a` |
| U8 | 「自定」的判定范围 | 含 `production` 覆盖项与段间引导项 |
| U9 | 上传占哪个槽位 | 该类型下一个空闲槽位 |
| U10 | 老项目显式保完整是否提示 | 不提示 |
| U11 | 候选档位的排序 | 按「衔接方式顺序」排 |
| U12 | 导入提示放在哪几处 | 两处都放：导入报告 + 冲突处理窗口 |
| U13 | 是否提供强制导出 | 不提供 |
| U14 | 导入窗口是否预选推荐档 | 不预选 |

### 25.13 浏览器实测（重启后的 ComfyUI 实机）

在**重启后的 ComfyUI**（8188）里打开总控台真机操作，逐条验完：

| # | 验的动作 | 实际结果 |
|---|---|---|
| 1 | 逐镜「衔接方式」下拉 | 五档**全部可选**，零个置灰 ✅ |
| 2 | 「全局衔接方式」下拉 | 五档**全部可选**，零个置灰 ✅ |
| 3 | 中栏五个镜头模式 | 五个**全部可点**，零个置灰 ✅ |
| 4 | 把逐镜衔接方式改成「首帧续镜」（镜头模式是多参） | 镜头模式**没有被改写**（仍是多参）✅ |
| 5 | 同一时刻的界面表现 | 逐镜下拉**控件边框**变红（`rgb(226,109,109)`）；镜头卡加 `.conflict`、边框红（红 > 选中青 > 自定浅黄）；中栏出现常驻只读提示行 ✅ |
| 6 | 提示行内容 | 「镜头 1：镜头模式「多参」与 生效衔接方式「首帧续镜」不兼容（根因：本镜的衔接方式）／可以改成：独立分镜（完全硬切，不承接上一镜的任何东西）」——镜头号、两个值、根因、可改档位与后果**都在** ✅ |
| 7 | 切到别的镜头 | 中栏提示**只跟着本镜走**：切到没有冲突的镜头，中栏**不再显示**冲突提示；那一镜的冲突只在它自己的卡片上标红，**生成按钮照样拦停**；切回有冲突的那一镜，提示行原样回来（仍只有 1 条）✅ |
| 8 | 生成按钮 | **已禁用**，标题「有 1 处镜头模式与衔接方式冲突，请先改掉再生成」✅ |
| 9 | 把衔接方式改回「独立分镜」 | 红框、提示行都没了；生成按钮**恢复可点** ✅ |
| 10 | 把「全局衔接方式」改成「高级多参续镜」 | 本镜是「自定分镜」，**没有被全局档带着改**；徽标仍是「自定」 ✅ |
| 11 | 新建项目后切到「高级多参续镜」 | 逐镜与全局两个面板的「保完整」都显示**关闭**（`aria-pressed=false`）✅；镜头轨徽标是「全局」✅ |
| 12 | 中栏素材区 | 有**「上传参考图片」**按钮（`.h3sd-asset-toolbar`）✅ |
| 13 | 点关键帧（首帧）的缩略图 | 素材库以**替换模式**打开：标题「素材库 · 替换首帧关键帧 … 本次操作将替换：首帧关键帧」，条目上有**「用于此槽位」**按钮 ✅ |
| 14 | 往首帧槽位塞一条视频素材 | 「用于此槽位」按钮**被禁用**，提示「这个槽位只接受图片素材」——类型校验生效 ✅ |
| 15 | 带着冲突点「导出导演包」 | 弹「导出被拦下了：这个项目里有 1 处「镜头模式 × 衔接方式」冲突，导出已拦下：…请在中间栏逐条改完…」✅ |
| 16 | 导入一个带冲突的导演包 | **照收不误**，随后弹**冲突处理窗口**（逐条候选「独立分镜 — 完全硬切，不承接上一镜的任何东西」＋批量出口「所有冲突镜头改为独立分镜」＋「完成」）与**导入报告**（逐条列出冲突，并写明「这些镜头在生成前必须逐条改掉」）✅ |
| 17 | 在冲突处理窗口点逐条候选 | 该镜的冲突**当场解掉**（红框消失、提示行消失、生成按钮恢复）✅ |
| 18 | 在冲突处理窗口点批量出口 | 所有冲突镜头**一次全解** ✅ |
| 19 | 导入流程的弹窗生命周期 | 确认框在导入完成后**正确关闭**，只剩冲突处理窗口与导入报告 ✅ |
| 20 | 全程控制台 | **零**未捕获异常（`pageErrors` 为空）✅ |

> 导入用的测试包是现造的：拿扩展**自己导出的干净包**，改一镜的 `continuity.mode` 成「首帧续镜」，

> 与该镜的 `T2VA` 相冲——冲突就是这么来的（后端 `import_pack` 放行且**不改写**镜头模式，前端弹窗）。

> **这一轮浏览器实测抓出了第 6 个真缺陷**（见 25.10 第 6 条）：生成按钮的冲突禁用

> 原本只在运行态同步时算一次，用户改完衔接方式按钮看上去还是可点的——

> 静态检查与单测都发现不了，是真点出来的。修法与补上的契约断言见 25.10。

>

> **第 7 条是后来补的**：用户要求「中栏的错误提示只显示本镜的」之后改的——

> 中栏的冲突提示从「列出全部冲突镜头」改成**只列当前这一镜**（别的镜头有冲突，

> 只在那一镜的卡片上标红，生成按钮照样拦停）。改完重装了、重启了 ComfyUI，

> 按上面第 7 条重跑了一遍实机验证；契约断言见 `tests/test_web_layout_contract.py`。

### 25.14 界面观感补修：运镜焦点框那条竖滚动条

用户反馈：**「隐藏运镜焦点输入框的滚动条，影响美观了。」**

**根因不是「多了一条没必要的滚动条」，是占位文案放不下。**

运镜焦点的框只有一行高（34px），而占位文案「运镜焦点：想让镜头盯住什么？会写进提示词的导演备注，可写 @别名。」

在这个宽度（240px）下要折成两行 → 内容高度 50px > 框高 32px → 浏览器画出一条竖滚动条。

**改法（两处一起）**：

| 位置 | 改动 |
|---|---|
| `web/h3_shot_director.js`（CSS） | 新增 `.h3sd-prompt-nobar`：把滚动条藏掉（`scrollbar-width:none` + `::-webkit-scrollbar` 归零），并把预留的滚动槽也去掉（`scrollbar-gutter:auto`） |
| `web/h3_shot_director.js`（JS） | 运镜焦点的框挂上 `h3sd-prompt-nobar`；并在**进 DOM 之后**补一次 `focusBox.refresh()` |
| `tests/test_web_layout_contract.py` | 新增契约断言：运镜焦点必须用无滚动条的样式 |

**为什么还要补那一次 `refresh()`**：`promptBox` 是在还没进 DOM 时造的，

`autoGrow` 量不到高度（`scrollHeight` 为 0）就直接把高度清回默认值——

于是框一直是 1 行高。补一次刷新后，框会**按占位文案长到两行**，

既没有滚动条，占位文案也不会被裁掉。

**实测（重启后的 ComfyUI 实机）**：

| 项 | 结果 |
|---|---|
| 运镜焦点框的滚动条 | **没有了**（`scrollbar-width:none`，`scrollbar-gutter:auto`）✅ |
| 内容是否还溢出 | `scrollHeight 50 == clientHeight 50` → **不溢出** ✅ |
| 框高 | 从 32px 长到 **50px**，占位文案两行**完整显示**，不被裁 ✅ |
| 镜像高亮层是否还对齐 | `dx=0 / dw=0 / dh=0`——两层仍是**逐像素同盒子** ✅ |
| 打进真实文本后 | 仍不溢出（`scrollWidth 255 == clientWidth 255`），框随内容长高 ✅ |
| 其它提示词框 | 未受影响（全局提示词等本来就放得下）✅ |

> 单测从 249 项增加到 **250** 项（新增 1 条契约断言），全绿。

---

## 26. 第 26 节：左栏素材区 UI 统一（「上传素材」搬家 + 槽位动作对齐）

用户这一轮提了两条：

1. 左栏的「上传参考图片」按钮**更名为「上传素材」**，位置**移到「素材库」按钮后面**；

2. **参考图的槽位和关键帧的槽位不一致**，要统一 UI —— 两类槽位都要有

   **点缩略图替换 / 上传素材 / 移除素材**三个动作。

### 26.1 改了什么

| 位置 | 改动 |
|---|---|
| `web/h3_shot_director.js`（标题行） | 新增 `assetUploadButton`（「上传素材」），并入 `assetsTitleRow.append(assetsTitle, materialsButton, assetUploadButton)` —— **紧跟在「素材库」后面**；旧的 `.h3sd-asset-toolbar` 工具条整块删掉 |
| `web/h3_shot_director.js`（上传入口） | 新增共用入口 `uploadFileToPool(file, kind)`（复制进项目文件夹 → 写素材池 → 返回新条目），顶部「上传素材」、参考素材行、关键帧行**三条路都走它**；新增 `uploadIntoSlot(current, entry, group, index)`：已占着槽位＝**换掉这个槽位里的素材**，没进本镜＝**占该类型下一个空闲槽位** |
| `web/h3_shot_director.js`（`materialRow`） | 缩略图**任何时候都可点**：已进本镜＝进素材库换这个槽位；没进本镜＝直接占一个空位加进来；行内补 **「上传素材 / 更换素材」** 与 **「移除素材」**，与关键帧行同名同行为；槽位标签由「已开启 · 图片1」改成「图片1 · 已开启 / 未开启」 |
| `web/h3_shot_director.js`（`renderAssets`） | 列表**按槽位排序**：本镜占用的槽位在前，素材库里没用上的在后（后段带一行小标题「素材库里还有 N 份图片没用上：点缩略图加进本镜。」） |
| `web/h3_shot_director.js`（CSS） | 删掉 `.h3sd-asset-toolbar` 两条规则；新增 `.h3sd-asset-subhead` |
| `tests/test_asset_area_ui.py`（新） | 5 条契约：按钮位置与文案、按页签取类型、两类槽位同款三动作、列表按槽位排序、共用上传流程 |
| `tests/test_continuity_conflicts.py` | 「上传参考${kindText}」那条旧断言改成新文案（`enableMaterialSlot(current, entry)`） |

### 26.2 两处刻意保留的行为

- **「上传素材」按当前页签决定上传哪种**：参考图 → `image/*`，参考视频 → `video/*`，参考声音 → `audio/*`；

  关键帧页签**不挂**这个按钮 —— 那一页两行各自带「上传素材」，指哪一行更清楚。

- **换素材不先拆旧的**：先开新的（位满就明确提示、**旧素材仍留在原位**），开成了再把旧的从本镜解绑；

  视频槽位的「原声」开关跟着新素材走，换素材不会把设置弄丢。

### 26.3 浏览器实测（ComfyUI 实机，逐条点过）

| # | 验的动作 | 实际结果 |
|---|---|---|
| 1 | 左栏标题行 | 文本为「**当前模式素材 ｜ 素材库 ｜ 上传素材**」——上传按钮**排在「素材库」后面** ✅ |
| 2 | 旧工具条 | 页面里**不再有** `.h3sd-asset-toolbar`，页签上方那行「上传参考图片」**消失** ✅ |
| 3 | 参考图页签里还没用上的那一行 | 缩略图**可点**（`.h3sd-material-thumb.pick`）、行内只有「上传素材」；下方小标题「素材库里还有 1 份图片没用上：点缩略图加进本镜。」 ✅ |
| 4 | 点这行的缩略图 | 直接**占一个空位加进本镜**：行变成「图片1 · 已开启」，行内出现「**更换素材**」「**移除素材**」，小标题消失 ✅ |
| 5 | 点已绑定行的缩略图 | 素材库以**替换模式**打开：标题「素材库 · 替换参考图片1 … 本次操作将替换：参考图片1」，条目上有「用于此槽位」 ✅ |
| 6 | 点「移除素材」 | 该素材**从本镜移出**（行回到未绑定状态、只剩「上传素材」），**素材本身仍留在素材库里** ✅ |
| 7 | 切到关键帧页签 | 标题行只剩「当前模式素材 ｜ 素材库」（**没有**「上传素材」）；首帧行＝更换素材/移除素材，尾帧空行＝上传素材，两行缩略图都可点 ✅ |
| 8 | 上传按钮的类型 | 参考图页签 → `image/*`；参考声音页签 → `audio/*`，提示语同步变成「……占用本镜的下一个空闲**声音**参考位」 ✅ |
| 9 | 全程控制台 | **零**本扩展报错（只有 ComfyUI 自身的 legacy menu 弃用警告）✅ |

### 26.4 测试与装机

| 项 | 结果 |
|---|---|
| 单测 | **255 项通过、0 失败**（新增 5 条契约：`tests/test_asset_area_ui.py`）✅ |
| JS 语法 | 7 个前端文件全部通过（Edge 无头真解析）✅ |
| 未定义名扫描 | 30 个文件 **0** 处 ✅ |
| 装机一致性 | 工作副本与装机副本**逐字节一致**（41 个文件）✅ |
| 线上后端 | `/h3sd/meta` 五档正确、31 个节点、21 条路由**无 404** ✅ |

> 本节只动左栏素材区，**不碰状态结构**：没有新增字段、没有改 schema、没有迁移。

> 「上传素材」按钮在关键帧页签**不出现**，是刻意的：那一页每行自带「上传素材」，

> 按钮指哪一行更清楚；多一个全局入口反而不知道该填首帧还是尾帧。

---

## 27. 第 27 节：分享整合包（扩展 + 7 份 H3 权重 + 6 个工作流）

用户要求：**以本机 ComfyUI 文件夹为主目录**打一个分享整合包，

**默认把 7 个模型 / 核心 / LoRA 一起打包**，**路径和现有的一致**，

**对方粘贴到本机就能直接使用**；并且明确**不需要压缩**，复制成一个文件夹即可。

### 27.1 包的目录结构（照抄 ComfyUI 根目录）

```text

分享包/H3镜导台_整合包/

├── 00_先读我.md              给对方的安装说明

├── 一键安装.ps1              不想手动拷就运行它

├── 文件清单.txt              逐文件相对路径与体积

└── 安装包/                   ← 这一层的内容原样拷进 ComfyUI 根目录

    ├── custom_nodes/h3_shot_director/…   （扩展本体，42 个文件）

    ├── models/diffusion_models/…

    ├── models/text_encoders/…

    ├── models/vae/…

    ├── models/loras/…

    └── user/default/workflows/…          （6 个工作流）

```

「安装包」这一层**只放要落进 ComfyUI 的东西**，说明与脚本放在外层，

这样对方「把安装包的内容拷进 ComfyUI 根目录」时**不会多出杂文件**。

### 27.2 打包进去的 7 份权重

就是 `安装说明.md` 第四节那张表，**文件名一字不改**（工作台按文件名识别，

改了名字下拉里就选不到「内核默认」那一份）：

| 相对路径 | 是什么 | 必需 | 体积 |
|---|---|---|---|
| `models/diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 模型 · 多参主模型（Ref2VA） | ✅ | 19.53 GB |
| `models/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 模型 · 主模型（文生 / 首帧 / 首尾帧 / 尾帧） | ✅ | 19.53 GB |
| `models/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 核心 · 语言核心 | ✅ | 14.61 GB |
| `models/vae/minimax_h3_video_vae_fp16.safetensors` | 核心 · 视觉核心（视频 VAE） | ✅ | 4.85 GB |
| `models/vae/minimax_h3_audio_vae_fp32.safetensors` | 核心 · 声音核心（音频 VAE） | ✅ | 0.56 GB |
| `models/loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | LoRA · Turbo 4 步（多参加速） | ⬜ 可选 | 1.82 GB |
| `models/loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` | LoRA · Turbo 8 步（其余四模式加速） | ⬜ 可选 | 1.82 GB |

合计约 **64 GB**。

### 27.3 「对方粘上去就能用」是怎么确认的

不是靠嘴说，是三条实测：

| # | 验什么 | 怎么验 | 结果 |
|---|---|---|---|
| 1 | **路径抄对了** | 包里每个文件的相对路径，逐个回到本机 ComfyUI 里找同名同位置的文件 | 7 份权重全部命中，大小一字不差 ✅ |
| 2 | **内容没坏** | 扩展与工作流与工作副本**逐字节**比对；权重太大，改**首尾各 4 MB 抽样哈希** | 扩展 42 个文件、工作流 6 个 JSON 全部一致 ✅ |
| 3 | **装得上** | 在一个临时造的 ComfyUI 根目录上**真跑**`一键安装.ps1` | 扩展落在 `custom_nodes/h3_shot_director/`、6 个工作流落在 `user/default/workflows/`，**没有出现 `h3_shot_director\h3_shot_director` 套娃** ✅ |

安装脚本另外三条实测：

- `-DryRun` 只打印计划、不动手 ✅；

- 不给 `-ComfyRoot` 时**报错退出**（"没找到你的 ComfyUI 根目录"），**没有瞎猜路径**去改任何目录 ✅；

- `-SkipModels` 只装扩展与工作流（大模型已经有的场合）✅。

脚本找 ComfyUI 根目录的规则（与扩展自带的 `install.ps1` 一致）：

`-ComfyRoot` 参数 → 环境变量 `COMFYUI_ROOT` → 从当前目录 / 脚本所在位置向上找

（必须同时有 `custom_nodes` **且**有 `models` / `comfy` / `main.py` 之一，

这样**不会把别的项目目录误认成 ComfyUI**）→ 常见安装位置。

### 27.4 顺带查清的两件事

- **工作流不依赖任何外部插件**：6 个工作流里的节点类型全是 `H3SD_*` / `H3-ShotDirector`

  （本扩展）+ `PrimitiveString`（**ComfyUI 核心** `comfy_extras/nodes_primitive.py`）。

  扩展本体也只 import ComfyUI 核心的 `comfy_extras.nodes_minimax_h3` ✅

- **ComfyUI 版本要求**：需要 **0.44.0 或更新**（含原生 MiniMax H3 节点）；

  老版本上扩展会注册失败、节点搜不到 —— 已写进 `00_先读我.md` 的「前置要求」✅

### 27.5 留下的两个脚本

| 文件 | 作用 |
|---|---|
| `tools/build_share_pack.py` | 重新生成整合包（`--skip-models` 只更新扩展与工作流） |
| `tools/verify_share_pack.py` | 核对整合包：路径、逐字节一致、权重抽样一致、有没有 `__pycache__`、有没有写死本机路径 |

> 整合包**不压缩**（用户明确要求）：权重本身是量化权重，压不动；

> 目录结构与 ComfyUI 一致，对方粘贴即可用，比压缩包还少一步解压。

> 本节**没有改动扩展与后端的任何一行代码**，只新增打包与核对两个脚本。

## 28. 第 28 节：Turbo 家族分流 + 槽位动作拆分 + 右栏不跳顶 + 同步分享包

这一轮用户提了四条改动，外加一条追加：

1. **fl2va 的 Turbo 没有正确识别到**；

2. **确认参考素材槽位里视频、声音与图片的槽位样式是否一致**；

3. **把「更换素材」按钮改成「上传」+「更换素材」两个动作**；

4. **改动完后把变更文件同步进刚打包的分享文件夹**；

5. （追加）**在「全局参数」与「模型与运行档位」改设置后，右栏会跳回顶端，取消这个设定**。

### 28.1 Turbo 家族识别：根因与改法

**根因**：`control_desk_models.py` 的 `COMPONENT_COMPATIBILITY` 判 lora 兼容性时只用宽关键字

`minimax_h3`，于是两个 Turbo 文件（ref2v / fl2v）**在两个下拉里都被判成 compatible**；

后端又按家族分流 —— 多参镜一旦挂上 fl2va 那份权重，就会报「不支持多参模式」。

**改法**：

- 后端新增 `LORA_FAMILY_BY_COMPONENT`，把两个 lora 槽位各自钉死到一个家族

  （`lora_ref2va → ref2va`、`lora_fl2va → fl2va`；看不出家族的通用 Turbo 仍按老规矩归 fl2va 桶）；

- `scan_model_folders()` 改为**按家族**判定 lora 的 `compatible`，错家族的标签加「· 非本家族」；

- 前端 `fillModelSelectors()` 的 lora 下拉**只列 `compatible` 的项**；

  历史选中项若属于别的家族，显示「（不属于本家族，不会生效）」，**不偷偷换成别的权重**。

**实测**：

- 浏览器：多参 Turbo 下拉只剩 `minimax_h3_ref2v_turbo_4step…（4步上限）`，

  fl2va Turbo 下拉只剩 `minimax_h3_fl2v_turbo_8step…（8步上限）`；

- 接口 `GET /h3sd/model-info`：`folders.lora_ref2va` / `folders.lora_fl2va` 各自只剩本家族候选；

- 单元测试 `test_the_turbo_weights_are_split_by_family`（把模型根目录 monkeypatch 到临时目录做功能验证）。

### 28.2 参考素材槽位：视频、声音与图片**样式一致**

**结论：一致。**

- 三类槽位共用**同一个渲染函数** `materialRow()`、同一套类名

  （`.h3sd-material-row` / `.h3sd-material-thumb.pick` / `.h3sd-material-slot` / `.h3sd-material-cell`）；

- CSS 里**没有任何按类型分支的规则**（唯一的 `.h3sd-asset-card.audio` 属于素材库弹窗的卡片，

  不是本镜的槽位行）；

- **动作集完全相同**：点缩略图换素材 / 上传 / 更换素材 / 移除素材；

- 槽位标签统一走 `slotLabel(group, index)`，显示「图片N / 视频N / 声音N · 已开启」。

**两处功能差异（不是样式差异）**：

| 差异 | 原因 |
|---|---|
| 视频行多一个「**原声**」勾选 | 只有视频有原声可参考 |
| 缩略图内容不同：图片 → `<img>`、视频 → `<video>`、声音 → 「♪」 | 音频没有画面 |

**浏览器实测（逐行读 DOM）**：

| 页签 | 行 | 行类名 | 缩略图 | 槽位标签 | 按钮 |
|---|---|---|---|---|---|
| 参考视频 | 已绑定的视频 | `h3sd-material-row on` | `h3sd-material-thumb pick` + `<video>` | 视频1 · 已开启 | 上传 / 更换素材 / 移除素材（另有「原声」勾选） |
| 参考图 | 未绑定的图片 | `h3sd-material-row` | `h3sd-material-thumb pick` + `<img>` | —（未占槽位） | 上传 |
| 关键帧 | 首帧（已绑定） | `h3sd-material-row on` | `h3sd-material-thumb pick` + `<img>` | — | 上传 / 更换素材 / 移除素材 |
| 关键帧 | 尾帧（未绑定） | `h3sd-material-row` | `h3sd-material-thumb pick` + 「＋」 | — | 上传 / 更换素材 |

> **未验证**：实机素材库里**没有音频文件**，参考声音页签取不到已绑定的声音行，

> 所以声音行**没有实机绑定级证据**；结论来自代码路径与 CSS 比对

> （声音与视频 / 图片走的是同一个 `materialRow()` 分支）。

> 要补测：往素材库放一个音频、绑一次即可。

### 28.3 「上传」与「更换素材」拆成两个动作

原来参考行与关键帧行只有一个按钮（有素材时叫「更换素材」），两个意思挤在一起。现在拆成：

| 按钮 | 作用 |
|---|---|
| **上传** | 选本机文件 → 复制进项目文件夹 → 写进素材库 → 放进**这个槽位**（有素材＝换掉它；这一行没占槽位＝占该类型下一个空闲位） |
| **更换素材** | 到素材库里挑一份 → 放进**这个槽位**（锁定的是这个槽位，不是「随便换一个」） |
| **移除素材** | 把这份素材从本镜移出、释放槽位；素材仍留在素材库里 |

参考行（图片 / 视频 / 声音）与关键帧行（首帧 / 尾帧）**统一成这套动作与这套文案**；

缩略图仍然可点（点缩略图 ＝ 更换素材）。没占槽位的行只有「上传」一个按钮 ——

没有槽位就没有「这个槽位」可换。

**浏览器实测**：参考行 = `[上传, 更换素材, 移除素材]`；未绑定行 = `[上传]`；

关键帧首帧 = `[上传, 更换素材, 移除素材]`、尾帧 = `[上传, 更换素材]`。

### 28.4 改设置后右栏不再跳回顶端

**根因**：`renderInspector()` 每次都 `inspectorBody.replaceChildren()` 重画整栏；

内容被清空的一瞬间，滚动容器 `aside.h3sd-inspector` 的 `scrollTop` 被重置为 0，

用户改完一个设置就被弹回栏顶。（滚动容器是 `.h3sd-inspector` 本身，

`.h3sd-inspector-body` 的 `overflow` 是 `visible`，不是滚动容器 —— 已在实机上量过。）

**改法**：重画前记住 `inspector.scrollTop`，重画后还原。

**浏览器实测**（判据 ＝ 确实重画了 ＋ 滚动位置没变）：

| 触发动作 | 确实重画 | 改前 scrollTop | 改后 scrollTop |
|---|---|---|---|
| 全局参数 → 全局画面比例 | 是 | 400 | **400** |
| 模型与运行档位 → 多参主模型 | 是 | 500 | **500** |
| 模型与运行档位 → Turbo 权重（多参） | 是 | 250 | **250** |
| 本镜参数 → 衔接方式 | 是 | 300 | **300** |

> 验证手法：给 `.h3sd-inspector-body` 的**第一个子元素**打标记，重画后标记消失 ＝ 确实重画；

> 用**同值**触发 `change`（不改用户参数，只走同一条重画路径）。

### 28.5 变更同步进分享整合包

分享包的「安装包」层与本机 ComfyUI 根目录同构。本轮**只刷扩展与工作流**

（大模型没动，不重复拷 62.73 GB）：

- `tools/build_share_pack.py --skip-models` → 扩展 42 个文件、工作流 6 个 JSON 重新拷贝，

  `文件清单.txt` 重新生成；

- `tools/verify_share_pack.py` → **55 项核对全部通过**：

  7 份权重的相对路径与体积、扩展 42 个文件与工作流 6 个 JSON **逐字节一致**、

  权重首尾 4 MB 抽样哈希一致、安装包里没有 `__pycache__`、没有写死本机绝对路径。

### 28.6 回归与未验证项

| 项目 | 结果 |
|---|---|
| 单元测试（`tests/run_tests.py`） | **258 项全绿**，失败 0 |
| 前端语法（Edge 无头真解析，7 个 JS 文件） | 全部通过 |
| 未定义名扫描（30 个文件） | 0 处 |
| 装机同步 | `web/h3_shot_director.js` 与 `control_desk_models.py` 工作副本 / 装机副本 SHA256 一致 |
| 浏览器控制台 | 扩展零报错（只有 ComfyUI 核心与其他插件的既有告警） |

**未验证 / 需说明**：

1. **本机无 GPU，没有真出片**；本轮只做源码级契约 + 浏览器实测。

2. **参考声音槽位没有实机绑定证据**（素材库里没有音频文件，见 28.2）。

3. **实机项目状态里，首帧关键帧现在绑着 `char_a_qingnian_threeview.jpg`，「图片1」槽位是空的** ——

   这是上一轮浏览器实测时点「更换素材」的结果：同一份素材不能同时占两个槽位，

   绑定首帧时自动从图片位释放了。**素材本身没有丢**，仍在素材库里，点一下缩略图就能放回图片1。

4. 本节**没有改动状态 schema**（仍是 `h3-shot-director/control-desk-v2.0`），没有新增字段、没有迁移。

---

## 二十九、第六轮补记：@ 素材下拉菜单被「主体参考」压在下层（2026-11-26）

反馈：**全局提示词里输入 @ 弹出的素材清单，显示在了下方「主体参考」输入框的下面**，

应该盖在最上层。附图里能看到下拉菜单的前两行浮在主体参考之上，后几行被主体参考的

不透明面板整个盖住。

### 29.1 根因：两件事叠在一起

| # | 原因 | 机制 |
|---|------|------|
| 1 | **层叠上下文被圈住了** | 提示词框的包裹层是 `.h3sd-prompt-wrap{position:relative;isolation:isolate}`。`isolation:isolate` 会**新建一个层叠上下文**，菜单的 `z-index:20` 只在自己那一小块里生效；而包裹层自身 `z-index:auto`，于是它按**文档顺序**参与绘制 —— 排在后面的「主体参考」面板（背景 `#0e171d`，不透明）就整个盖在菜单上 |
| 2 | **绝对定位被滚动容器裁掉** | 编辑区 `.h3sd-editor{overflow:auto}`。菜单是 `position:absolute` 且包含块在包裹层内，超出编辑区可视范围的部分会被**裁掉**（分镜提示词行、运镜焦点在页面更下方，首当其冲） |

两条都与「菜单写在哪」有关，与素材本身无关。

### 29.2 改法：菜单提到 body 上画

新增共用浮层helper（`web/h3sd_common.js`）：

| 函数 | 作用 |
|------|------|
| `overlayMenu(anchor, menu, opts)` | 把菜单挂到 `document.body`、用 `position:fixed` 按锚点定位；`z-index:1000030`（高于 `.h3sd-page` 的 1000000）；下方放不下自动**翻到上方**；跟随容器滚动与窗口变化；锚点滚出视口自动收起 |
| `closeAllOverlays()` | 界面重画（`renderEditor()`）前先收掉所有开着的浮层，避免留下没人管的孤儿菜单 |

同步改了两处样式：`.h3sd-mentions` 与 `.h3sd-picker-menu` 改为 `position:fixed`，并自带

字体与 `box-sizing:border-box`（挂到 body 后就不再继承 `.h3sd-page` 的这两项了）。

### 29.3 同类输入框排查结果（全查了）

| 输入框 | 所属 | 处理 |
|--------|------|------|
| 全局提示词 | `promptBox()` | ✅ 改用浮层 |
| 分镜提示词（逐行） | `promptRowBox()` → `promptBox()` | ✅ 同上（共用同一份 `promptBox`） |
| 运镜焦点 | `promptBox()` | ✅ 同上 |
| 主体参考素材的微调提示词 | `promptBox()` | ✅ 同上 |
| 主体参考的素材清单（点输入框展开） | `h3sd_usage.js` 的 `.h3sd-picker-menu` | ✅ 也改成浮层；并修正「点外面就关」的判断 —— 菜单已经不在 `picker` 里了，点菜单**内部**不再算作点外面 |

> 全项目只有这两个下拉菜单（`grep z-index` + 逐个面板核过），其余面板没有同类弹层。

### 29.4 浏览器实测（真实 CSS ＋ 真实模块，最小复现页）

判据用 `document.elementFromPoint()` 逐行探测菜单区域**最顶层是谁**：

| 写法 | 偏移 14 | 偏移 40 | 偏移 70 | 偏移 100 | 偏移 130 |
|------|---------|---------|---------|----------|----------|
| **旧写法**（留在包裹层内、`position:absolute`） | 菜单内 | 菜单内 | ❌ `h3sd-picker-field` | ❌ `h3sd-input` | ❌ `h3sd-picker-item` |
| **新写法**（浮层） | 菜单内 | 菜单内 | 菜单内 | 菜单内 | 菜单内 |

旧写法第 3~5 行命中的是**主体参考自己的控件** ＝ 被压在下层，与反馈截图一致；

新写法每一行命中的都是菜单自身 ＝ 全程盖在最上层。

其余实测项：

| 项 | 实测值 |
|----|--------|
| @菜单挂载位置 | `BODY`（已提到最上层） |
| @菜单 `position` / `z-index` | `fixed` / `1000030` |
| 与主体参考面板纵向重叠 | 是（确实盖在它上面） |
| 菜单是否被编辑区裁剪 | 否 |
| 素材清单（主体参考） | `BODY` / `fixed` / `1000030`，同样在最上层 |
| 点候选后的输入框内容 | `@微信图片_20261119232939`（别名正确写入） |
| 点候选后菜单 | 已关闭 |

### 29.5 回归与同步

| 项目 | 结果 |
|---|---|
| 前端语法（Edge 无头真解析，7 个 JS 文件） | 全部通过 |
| 前端导入一致性（Node） | 7 个文件、**0 处**跨模块引用缺失 |
| Python 单元测试 | **251 项通过 / 7 项失败**（失败项均为环境问题，与本轮无关：6 项缺 `aiohttp`、1 项是 Python 3.14 的 `__conditional_annotations__` 误报） |
| 分享整合包 | `tools/build_share_pack.py --skip-models` 重刷扩展与工作流；`tools/verify_share_pack.py` → **55 项核对全部通过**（扩展 42 个文件逐字节一致） |

### 29.6 未验证项

1. **没有在跑起来的 ComfyUI 工作台里实测** —— 本轮是在独立复现页里，用**真实 CSS 与真实模块**

   验证层级与命中，不是实机界面。

2. 本轮**没有改动状态 schema**（仍是 `h3-shot-director/control-desk-v2.0`），没有新增字段、没有迁移。

3. 菜单翻转到上方、跟随滚动的两条分支只做了代码级实现，**未做逐帧实测**。

---

## 三十、第六轮发行：v0.91 整合包 / 升级包与版本号标记（2026-11-26）

本轮在二十九节的下拉层级修复之后，做了一次**正式发行**：整合包打版本号、

拆出「只含改动」的升级包、给项目加版本号标记。

### 30.1 版本号的两条线（刻意不合并）

| 名称 | 值 | 管什么 | 写在哪 |
|---|---|---|---|
| **发行版本** RELEASE_VERSION | **0.91** | 这一包**代码**是哪一版 | brand.py（唯一来源）→ /h3sd/meta → 界面顶栏徽标 |
| 产品版本 PRODUCT_VERSION | 5.0 | 状态格式第几代 | control_desk_state.py，写进项目状态与导演包 productVersion |

> **没有把产品版本改成 0.91**：它会写进用户已有的项目状态与导演包，

> 改它等于让旧数据的版本号对不上。发行版本是**纯只读标记**，改它不影响任何数据。

### 30.2 项目里的版本标记

| 位置 | 改动 |
|---|---|
| custom_nodes/h3_shot_director/brand.py | 新增 RELEASE_VERSION = "0.91"（唯一来源，并进 __all__） |
| custom_nodes/h3_shot_director/http_routes.py | /h3sd/meta 增加 release_version 字段 |
| custom_nodes/h3_shot_director/web/h3sd_common.js | 兜底常量 + meta 覆盖 + 写进 PRODUCT_META |
| custom_nodes/h3_shot_director/web/h3_shot_director.js | 顶栏「H3镜导台」右侧显示 **v0.91** 小徽标 |
| README.md（项目根 / 扩展） | 标出发行版本，并说明与产品版本的分工 |
| tools/build_share_pack.py、tools/verify_share_pack.py | 整合包目录名**跟随版本号**（H3镜导台_整合包v0.91），清单里也带上版本 |

### 30.3 交付物

| 位置 | 内容 |
|---|---|
| 分享包/H3镜导台_整合包v0.91/ | 原整合包改名（00_先读我.md 补了版本与升级包指引） |
| 分享包/0.91升级包/ | **新**：只含本版改动的 6 个文件（约 380 KB），附 一键升级到0.91.ps1、00_先读我.md、带 SHA256 的 更新清单.txt |

升级脚本实测（powershell -ExecutionPolicy Bypass -File "一键升级到0.91.ps1" -DryRun）：

| 项 | 实测 |
|---|---|
| 自动定位 ComfyUI 根目录 | ✅ G:/tools/ComfyUI_windows_portable/ComfyUI |
| 找得到时的行为 | 列出 6 个文件，逐个标「覆盖 / 新建」+ 一句话作用 |
| 找不到时报错退出 | ✅ 不瞎猜路径 |
| 脚本语法 | ✅ PowerShell 解析器 PARSE OK；UTF-8 **带 BOM**（PS 5.1 不带 BOM 会把中文读成 ANSI） |

升级包 payload 与扩展本体 6 个文件**逐字节一致**（SHA256 全 True）。

### 30.4 顺带修掉的一个自伤

tools/ 下两个脚本原来**写死了本机路径**（I 盘项目根、G 盘 ComfyUI 位置）——

而本项目自己的校验规则（verify_share_pack.py 第 3 项）就明令「安装包里没写死本机路径」。

已改为：WORK 从脚本位置推导、COMFY 走 COMFYUI_ROOT 环境变量（保留原位置作默认）。

改完 build_share_pack.py --skip-models 与 verify_share_pack.py 均复跑通过。

### 30.5 本轮回归

| 项目 | 结果 |
|---|---|
| 前端语法（Edge 无头真解析，7 个 JS 文件） | 全部通过 |
| 前端导入一致性 | 7 个文件、**0 处**跨模块引用缺失 |
| Python 单元测试 | **251 通过 / 7 失败**（失败项为环境问题，与前一轮同一批：6 项缺 aiohttp、1 项 __conditional_annotations__ 误报） |
| py_compile（brand.py / http_routes.py） | ✅ 通过 |
| 分享包重建 | build_share_pack.py --skip-models → 扩展 42 文件 / 工作流 6 个 |
| 分享包校验 | verify_share_pack.py → **55 项核对全部通过** |
| 装机同步 | 6 个文件 工作副本 = 装机副本（SHA256 一致） |

### 30.6 未验证项

1. **升级脚本没有真跑过一次**（只跑了 -DryRun）：真跑会覆盖装机文件，

   本轮只做试运行验证它的路径解析与文件清单。

2. **顶栏 v0.91 徽标没有实机截图**——纯前端改动，语法与导入检查都过，但没在跑起来的

   ComfyUI 里看过。

3. 本轮**没有改动状态 schema**，没有新增字段、没有迁移；用户的项目数据、快照、

   成片与素材都不受影响。

4. **GitHub 上传部分**：✅ 已完成，见 30.7。

### 30.7 GitHub 上传（已完成）

| 项 | 实测值 |
|---|---|
| 仓库 | **https://github.com/peypey84/ComfyUI-H3-ShotDirector**（**私有**） |
| 分支 / 提交 | `main`，14 个提交（13 次批量推送 + 1 个仓库初始提交） |
| 上传内容 | **102 个文件**（扩展本体 42 + 前端 7 + 工作流 6 + 工具 2 + 测试 20 + 验收记录 + README + .gitignore + 分享包脚本 3 + 0.91 升级包 12） |
| 完整性校验 | 远端 102 个 blob 与本地**逐字节一致**（102/102，Git blob SHA-1 全部匹配） |
| 清单比对 | 远端路径集合与本地**完全相同**：无缺失、无多余 |
| **未上传** | 62 GB 模型权重、整合包里与扩展重复的 `安装包/custom_nodes` 副本、`logs/`、`.trash/`、`__pycache__` |

**关于「多级仓库」的实测结论**：

| 用户的设想 | 实测 |
|---|---|
| `github.com/ComfyUI/H3/ShotDirector`（三级） | **GitHub 不支持**：仓库地址只有 `owner/repo` 两级，第三段只能是仓库内目录 |
| 在 `comfyui` 组织下建 `H3` 仓库 | **403**：`You need admin access to the organization before adding a repository to it`——该组织不属于本账号，且组织名全局唯一、无法自行注册同名 |
| 实际落地 | owner = `peypey84`，仓库名 = `ComfyUI-H3-ShotDirector`，内容平铺在仓库根 |

上传前做的三项安全检查：待上传文件**无任何密钥/口令/私钥**（扫过 api_key / token / password /

私钥等模式）；`tools/` 两个脚本里**写死的本机绝对路径已去掉**（见 30.4）；

新增 `.gitignore` 挡住权重目录与本机产物。

## 三十一、第三十一节：项目根目录交付化与仓库瘦身（2026-11-26）

本轮把「项目根目录」本身变成**可直接安装的交付物**：三组内容搬进根目录，删除整个「分享包」，

根目录文件名全部改英文，同时按用户要求**删掉扩展目录里的安装相关文件**（安装已由根目录脚本统一负责），

GitHub 仓库收缩为「成品 + 一键安装」。

### 31.1 变更前后对照

| 位置 | 变更前 | 变更后 |
|---|---|---|
| 项目根 | `custom_nodes/ user/ tools/ tests/ 分享包/ logs/ .trash/ .minimax/` + `README.md 验收记录.md .gitignore` | `custom_nodes/ user/ **models/** tools/ tests/ logs/ .trash/ .minimax/` + `README.md **INSTALL.md install.ps1 FILE_LIST.txt ACCEPTANCE.md** .gitignore` |
| `分享包/` | `H3镜导台_整合包v0.91/`（含安装包层）+ `0.91升级包/`（9 文件） | **整个删除**（本地走 mavis-trash，可恢复；仓库同步删除 12 个路径） |
| 扩展目录 | 42 个真实文件（含 `install.ps1`、`安装说明.md`） | **40 个真实文件** |
| 装机副本（G 盘 ComfyUI） | 42 个文件 | **40 个文件**（两个废弃安装件一并移除） |
| 仓库 | 100 个 blob（工具 2 + 测试 35 + 验收记录 + 分享包 12 + 扩展 42 + 工作流 6 + 根 3） | **51 个 blob**（扩展 40 + 工作流 6 + `README.md` `INSTALL.md` `install.ps1` `FILE_LIST.txt` `.gitignore`） |

### 31.2 权重迁移（models/）

| 项 | 实测值 |
|---|---|
| 方式 | 同盘 `Move-Item` rename（I: → I:），**不复制**，不额外占空间 |
| 权重数 | **7** |
| 字节合计 | **67,353,351,087**（62.73 GB） |
| 与装机副本比对 | 首尾各 4 MB 抽样哈希 **7/7 一致** |

### 31.3 删除前的安全闸

| 项 | 实测值 |
|---|---|
| 整合包 `安装包/custom_nodes/h3_shot_director/` vs 项目根副本 | SHA-256 **42/42 逐字节一致**，0 差异、0 缺失 → 确认无独有内容后才删 |
| `安装包/custom_nodes/h3_shot_director.zip` | 402,904 B，内含 `brand.py` 旧快照（3467 B，现行 3985 B），**全项目无引用** → 随分享包丢弃 |
| 删除方式 | 全部 `mavis-trash`（可恢复）：分享包整目录、扩展两个安装件、两个旧 tools 脚本 |

### 31.4 根目录 install.ps1（唯一安装入口）

| 能力 | 实现 |
|---|---|
| 参数 | `-ComfyRoot`、`-SkipModels`、`-ModelsPath <权重源目录>`、`-DryRun` |
| 源 → 目标 | `custom_nodes/<子目录>/` → `custom_nodes/`；`user/` → `user/`（**合并覆盖，不删用户自有文件**）；`models/` → `models/` |
| 脏文件过滤 | `Copy-Tree` 跳过 `__pycache__` 与 `.pyc/.pyo`（本地副本有 49 个 .pyc 缓存） |
| 权重幂等 | 目标已存在且字节数相同 → 判「已就位」并跳过，**不重拷 62.7 GB** |
| 权重探测 | `-ModelsPath` → 交付根 `models/` → 都没有就**跳过权重**：只打印提示与 7 份权重的目标路径，**不报错、不中断、不创建 models 目录**，退出码 0（详见 31.9） |
| ComfyUI 探测 | 参数 → `COMFYUI_ROOT` → 当前目录向上 → 脚本目录向上 → 常见位置（含各盘 `tools/`）；判定要求 `custom_nodes` **且** `main.py`/`comfy`/`comfy_extras` 之一；**硬排除交付根本身**；找不到就报错退出 |
| 落地自检 | 扩展 `__init__.py` + 抽样哈希、6 个工作流到位数、7 个权重到位/缺失、提醒重启 ComfyUI 与强刷浏览器 |
| 编码 | UTF-8 **带 BOM**（PS 5.1 中文不乱码），15,321 字节 |

### 31.5 安装脚本验证矩阵（**全部实测通过**）

| # | 验证项 | 实测结果 |
|---|---|---|
| C1 | BOM + PS 5.1 解析器 | BOM **True**、`PARSE OK` |
| C2 | `install.ps1 -DryRun`（在项目根运行） | `[OK] ComfyUI 根目录：G:\tools\ComfyUI_windows_portable\ComfyUI` —— **不是项目根** ✅ |
| C3 | `install.ps1 -DryRun -SkipModels` | 只列 custom_nodes / user 两组 ✅ |
| C4 | **干净环境实装**：临时造假 ComfyUI 根（`custom_nodes/` + `main.py`），用「clone 出来的仓库」（无 models）真跑 | 扩展落位 **40/40** 文件、**不套娃**、**.pyc 落地 0**、工作流 **6**、ComfyUI 自有 `settings.json` 未被动、权重缺失仅告警、**退出码 0** ✅ |
| C5 | **误判防护演练**：临时区造「有 custom_nodes + models、无 main.py」的目录 + 在项目根运行 | 两者**均未被选中**，正确落到 G 盘真 ComfyUI ✅ |
| C6 | **真实装机幂等复跑**（G 盘） | **退出码 0，用时 0.4 秒**；扩展 40/40 逐字节一致；7 个权重全部判「已就位」不重拷；两个废弃安装件不在装机里；用户自有 3 个工作流仍在（共 9 个）✅ |
| C7 | `build_file_list.py` / `verify_install.py` | 清单 **53 条**（扩展 40 + 工作流 6 + 权重 7）、权重 62.73 GB；校验 **109 项全过**、退出码 0 ✅ |
| C8 | 前端回归 | 7 个 JS 真实解析全过、跨模块引用缺失 **0** ✅ |
| C9 | 扩展 vs 装机副本 | SHA-256 40/40 一致、**文件集一致**（两边都没有 install.ps1 / 安装说明.md）✅ |
| C10 | 残留引用检查 | 交付物中无「分享包 / 整合包 / 一键安装.ps1 / 00_先读我 / 安装说明.md」旧路径引用 ✅ |
| C11 | **有 models 才装、没有就跳过且不报错** | 四场景实测全过：交付根有 models/ → 7 份判「已就位」；`-SkipModels` → 明确跳过；**clone 无 models/ 真装** → 扩展 40/40、.pyc 0、工作流 6/6、**目标 models 目录未创建**、退出码 0；`-ModelsPath` 指向不存在目录 → 提示已忽略并回落 ✅ |

> **验证过程中真的抓出两个 BUG，都已修**：

> ① `install.ps1` 的权重源路径被拼成 `models\models\…`，7 个权重全被判为「源里没有」→ 已改为源路径相对权重根、目标路径相对 ComfyUI 根；

> ② `verify_install.py` 把用户 ComfyUI 里 **3 个自有工作流**误判成「装机多出文件」、把本地 49 个 .pyc 缓存误判成「脏东西」→ 已改为「user/ 合并安装不报多余、扩展目录才严格比对」+「.pyc 只查清单与装机，缓存不作问题」。

### 31.6 Q1 / Q2 答复落地：tools 三方比对

| 文件 | 远端 blob SHA-1 | 本地 blob SHA-1 | 结论 |
|---|---|---|---|
| `tools/build_share_pack.py`（8093 B，旧版） | `1cb3cb0b651d5bbe9494c4b316c8c7d48df0cc19` | 已按新结构改名重写为 `build_file_list.py`（7267 B，`0c66a091…`） | 仓库那份是旧版**纯镜像、无独有内容** → 按「只留成品」删除，本地新版保留 |
| `tools/verify_share_pack.py`（7079 B，旧版） | `c0f083ab4f1bf02dd5bd1bdf918027e3b229f06c` | 已改名重写为 `verify_install.py`（10058 B，`b6414920…`） | 同上 |
| `custom_nodes/h3_shot_director/tools/validate_pack.py`（29878 B） | `45e02e374871c948ac9a411fe546630e9f60eb1a` | `45e02e374871c948ac9a411fe546630e9f60eb1a` | **三方完全一致**（扩展内 = 本地技能副本 = 远端），**保留**——它是导演包校验器（功能件，不是安装件） |

### 31.7 仓库最终清单（实测 tree）

| 项 | 实测值 |
|---|---|
| 仓库 | https://github.com/peypey84/ComfyUI-H3-ShotDirector（**私有**），`main` |
| 远端条目 | 61（**51 个 blob** + 10 个 tree） |
| 逐字节校验 | **51/51 与本地一致**，不一致 0、本地缺失 0 |
| 本地交付文件 vs 远端 | 51 vs 51，**远端缺失 0** |
| 禁入项 | `models/` `tools/` `tests/` `分享包/` `.minimax/` `__pycache__` 全部 **0**；`验收记录.md`、扩展 `install.ps1`、扩展 `安装说明.md` **均已移除** |
| 本轮提交 | 59 次（1 次新文件推送 + 54 次逐文件删除 + 4 次内容推送） |
| 删除清单 | 验收记录.md、tools/×2、tests/×35、分享包/×12、扩展两个安装件 = **54** 个路径 |
| 新增/更新 | `INSTALL.md`、`install.ps1`、`FILE_LIST.txt`、`.gitignore`、`README.md`、扩展 `README.md`、`brand.py`、`http_routes.py`、`web/h3sd_common.js` |

### 31.8 文档与引用同步

| 位置 | 改动 |
|---|---|
| 根 `README.md` | 发行版本行指向新结构；「三、安装」改用根级 `install.ps1`；「三之二」整节改写为「仓库就是安装包」；扩展文件树删掉两个安装件；3 处验收记录链接改为「本地验收归档 `ACCEPTANCE.md`（不随仓库分发）」 |
| 扩展 `README.md` | 3 处引用改为「仓库根目录的 `install.ps1` / `INSTALL.md`」+ 仓库地址（扩展会被复制进用户 ComfyUI，那里没有根目录，不能写相对链接） |
| `brand.py` / `http_routes.py` / `h3sd_common.js` | 3 处过时注释「整合包 / 升级包」→「交付目录」（纯注释，零行为风险） |
| `.gitignore` | 改为忽略 `/models/`、`/tools/`、`/tests/`、`/ACCEPTANCE.md`、`/.minimax/` 等；删除已失效的「分享包/*/安装包」三条 |

> **老用户怎么升级**：0.91 升级包随「分享包」一起删除了；老用户直接重跑根目录 `install.ps1`（可加 `-SkipModels`）即可覆盖升级到 v0.91 —— 安装脚本是覆盖式复制，重跑一次就把扩展文件更新了。这条已写进 `INSTALL.md` 第 9.1 节。

### 31.9 补：安装脚本按 models 目录实际存在与否决定装不装权重

用户要求：「确保安装脚本能识别是否有 MODELS，如果有就安装 MODELS，没有则不装，不要报错。」

| 改动 | 实现 |
|---|---|
| 探测顺序 | `-ModelsPath`（可指向 ComfyUI 根或 models 根）→ 交付根自带的 `models/` → 都没有则**跳过权重** |
| 目录存在但一个权重都没有 | 先数源目录里命中几份，0 份也按「没有模型」处理 |
| `-ModelsPath` 指向不存在的目录 | 打印「已忽略」并**回落到交付根的 `models/`**，不中断 |
| `-SkipModels` | 打印「已指定 -SkipModels：跳过权重安装。」 |
| 没有模型时的输出 | 提示「没有模型 —— 跳过权重安装（这不是错误，扩展与工作流照常装）」+ 列出 7 份权重的目标路径与必需/可选 |
| 落地自检 | 权重缺失改印 `[未装] …（需要模型时自行放入 models/）`，**不再用黄色告警色**（缺权重不是错误） |

四场景实测（**全部退出码 0，输出里没有任何报错**）：

| 场景 | 实测结果 |
|---|---|
| A 交付根有 `models/` | 权重来源 `I:\projects\镜导台\models`，7 份全部判「已就位」（大小相同，不重拷） |
| B `-SkipModels` | 提示「已指定 -SkipModels：跳过权重安装。」，只装扩展与工作流 |
| C **clone 出来的仓库没有 `models/`**（真装到临时假 ComfyUI） | 提示「没有模型 —— 跳过权重安装」；扩展落地 **40/40**、**.pyc 落地 0**、工作流 **6/6**、**目标 models 目录根本没被创建**、**退出码 0** |
| D `-ModelsPath` 指向不存在的目录 | 提示「-ModelsPath 指定的目录不存在，已忽略」，回落到交付根 `models/` 正常继续 |

脚本 16,218 B，UTF-8 带 BOM，PS 5.1 解析 `PARSE OK`；仓库已同步（提交 `c82d5f26`，blob `244f7732…`），复核后远端仍为 **51/51 逐字节一致**。

## 三十二、第 32 节：分镜进度条按镜推进（第一镜出片后跳 100%、下一镜归零、总进度逐镜推进）

### 32.1 现象（本轮用户反馈）

第一个视频生成完成后：

- 本镜进度条**不跳到 100%**（一直停在 95% 附近的高位）；

- 也**不归零到 0** 重新开始，第二镜开跑时还是那个高位；

- 「全部镜」总进度**也不动**，直到全部镜头跑完才一起跳到 100%。

### 32.2 根因（三处叠加，都在 `web/h3_shot_director.js`）

| # | 根因 | 依据 |
|---|---|---|
| 1 | **阶段判定扫的是整张节点表**。ComfyUI 的 `progress_state` 只过滤掉 pending 的节点，**跑完的节点会一直留在表里**。于是第一镜的 `shot1_quality_master_exporter` 一跑完，`write` 就永远为真，后面每一镜都被判成「正在落盘 95%」 | ComfyUI 0.44 `comfy_execution/progress.py` 的 `_send_progress_state` |
| 2 | **换镜的「重置」写错了字段**。`stagePercent: shotChanged ? shotPercent : …` 里的 `shotPercent` 已经被第 1 条钉成 95，所以「重置」其实重置成了 95 —— 看上去就是进度条永远停在高位 | 同上 |
| 3 | **总进度只由 `executed` 事件推进**，而导出节点不产 `ui`：ComfyUI 只在 `len(output_ui) > 0` 时才发 `executed`。`H3SD_H3QualityMasterExporter` 落盘后只调 `_record_saved_output`、返回 `io.Video.Output`，**没有 ui** → `executed` 根本不发 → `completedShots` 一直为空 → 总进度恒 0；唯一能推进的 `pullOutputRecords` 要等整轮跑完 | `nodes.py` `H3SDH3QualityMasterExporter.execute` + ComfyUI `execution.py` |

### 32.3 修法

| 改动 | 实现 |
|---|---|
| 阶段按镜隔离 | `stageFromNodes(nodes, shotIndex)`：只认当前这一镜的节点（节点 id 形如 `12.0.0.shot3_generator`，镜号由 `shotIndexFromNodeId` 取） |
| 这一镜出片 = done | 当前镜的导出节点 `state === "finished"` → 阶段判成 `done`（100%），本镜进度条当场跳满 |
| 总进度逐镜推进 | `progress_state` 里发现某镜导出节点已 `finished` → 直接 `markShotCompleted(node, 镜号)`，每完成一镜 +1/N |
| 换镜归零 | 换到新一镜时 `stagePercent` / `shotPercent` 显式归零（`switched ? 0 : …`），不再把上一镜的 95%/100% 带过来；第一镜按自然阶段起步，不做无意义的归零 |
| 别镜的采样不串台 | `progress` 事件按 `detail.node` 里的镜号过滤；当前镜已出片（stage=done）时忽略迟到的采样事件 |
| 完成态文案一致 | 这一镜已出片时按钮提示写「第 N 镜已完成」，不再写「正在生成第 N 镜」（底栏那一条已经显示「生成完成」） |

### 32.4 自动化验证（真浏览器跑真实前端代码）

新增 `tests/test_progress_state_machine.py`：**不把逻辑抄一份到 Python 里**（那样测的就不是线上跑的那份代码了），

而是把真实的 `web/h3_shot_director.js` 塞进无头 Edge（沿用 `check_js_syntax.py` 的做法），

按 ComfyUI 0.44 的 `progress_state` 语义喂一串事件，断言进度条的实际数值。

三镜连跑，每一步的实际取值：

| 步骤 | 事件 | 本镜阶段 | 本镜进度 | 总进度 | 已完成镜 |
|---|---|---|---|---|---|
| 1 | 第 1 镜 runtime 起跑 | load | 10% | 0% | — |
| 2 | 第 1 镜 director 起跑 | condition | 15% | 0% | — |
| 3 | 第 1 镜采样 3/4 步 | sample | 60% | 0% | — |
| 4 | 第 1 镜解码完成 | decode | 85% | 0% | — |
| 5 | 第 1 镜落盘（exporter 起跑） | write | 95% | 0% | — |
| 6 | **第 1 镜 exporter 跑完** | **done** | **100%** | **33.3%** | **1** |
| 7 | **第 2 镜起跑** | load | **0%（归零）** | 33.3% | 1 |
| 8 | 第 2 镜采样 2/4 步 | sample | 45% | 33.3% | 1 |
| 10 | 第 2 镜 exporter 跑完 | done | 100% | 66.7% | 1,2 |
| 11 | **第 3 镜起跑** | load | **0%（归零）** | 66.7% | 1,2 |
| 14 | 第 3 镜 exporter 跑完 | done | 100% | 100% | 1,2,3 |
| 15 | 整轮结束后迟到的采样事件 | done | 100%（不被拉回） | 100% | 1,2,3 |

**同一套测试对修复前的代码跑**（用 `git show HEAD:…` 临时换回旧文件再跑，跑完原样还原、MD5 复核一致）：

| 步骤 | 旧代码的实际取值 | 对应症状 |
|---|---|---|
| 6（第 1 镜出片） | stage=`write`、本镜 **95%**、总进度 **0%**、已完成镜 **[]** | 不跳 100%、总进度不动 |
| 7（第 2 镜起跑） | stage=`write`、本镜 **95%** | 不归零重来 |
| 全程 | 总进度恒 **0%** | 只能等整轮跑完才跳满 |

→ 旧代码下测试函数**断言失败**（`steps[5]["stage"] == "done"` 不成立），新代码**全绿**。

这条测试确实能抓住本 BUG，不是摆设。

另外补了零依赖的代码形态契约（`tests/test_web_layout_contract.py`），

把「阶段按镜过滤」「导出节点 finished = done」「总进度逐镜推进」「换镜归零」四条钉死，

防止以后有人改回去。

### 32.5 本轮验证汇总

| 项 | 结果 |
|---|---|
| `python tests/run_tests.py` | **260 项全过，0 失败** |
| `python tests/check_js_syntax.py` | 7 个前端文件语法通过（Edge 无头真解析） |
| `python tests/check_js_imports.py` | 0 处跨模块引用缺失 |
| `python tests/check_undefined_names.py` | 117 个文件，0 处未定义名 |
| 实机安装副本 | `G:\tools\ComfyUI_windows_portable\ComfyUI\custom_nodes\h3_shot_director` 已同步：**40 个文件逐字节一致**，`web/h3_shot_director.js` 的 MD5 两边都是 `53FAB2EED8120A6D00516EDF47EC5D7B` |
| `tests/check_live_install.py` | 文件一致性那一关**通过**；后面的接口实调因为**实机 ComfyUI 后端没在跑**（8188 无监听）无法执行 |

### 32.6 本轮明确「未验证」的项

- **实机界面实测**：这台机器上 ComfyUI 后端当前没在跑（`127.0.0.1:8188` 无监听，`comfyui_master.exe` 只是 Electron 管理壳），

  所以**没有做**「真机跑多镜批量生成、看着进度条跳满 100%、再归零重新爬」这一段的浏览器点测。

  状态机行为是用**真实前端源码 + 真实 ComfyUI 事件语义**在无头浏览器里跑出来的，数值可信，但**不等于真机出片**。

- **实机接口实调**：`/h3sd/meta`、`/object_info`、21 条路由、线上 JS 关键字符串这四项要等 ComfyUI 起来才能验；

  `check_live_install.py` 已把本轮的关键字符串（`isExporterNodeId`、`stageFromNodes(nodes, nextShotIndex)`、

  `markShotCompleted(node, Number(index))`、`stagePercent: switched ? 0 : …`）加进清单，下次启动后直接跑一遍即可。

- **缓存命中那一路**：源码上缓存分支同样会调 `finish_progress`（节点会带着 `finished` 进 progress_state），

  所以「这一镜出片」的判定在缓存路径上也成立；但这一路**本轮没有真机实测**。

## 三十三、第三十三节：进度条停在 85%、总进度回到 0% 的现场取证与修复（2026-11-27）

### 33.1 用户看到的现象

第 1 镜出片后、第 2 镜跑完的那一刻，底栏是：

| 条 | 显示 |
|---|---|
| 本镜 | 镜头 02 · **待命**，**85%**，本镜计时 3:11 |
| 全部 | 全部 2 镜 · **1/2**，**0%**，全部计时 6:20 |

### 33.2 现场取证：这一轮**真的失败了**，不是进度条的 BUG

服务端 `/history` 里这一轮是 `status: error`：

| 项 | 实测值 |
|---|---|
| 节点 | `H3-ShotDirector`（node_id=1） |
| 异常 | `ValueError: 声音长度短于目标画面，无法同步裁切` |
| 位置 | `nodes.py:2003 → _trim_h3_audio_video_duration → nodes.py:1920` |
| 已执行节点 | `shot1_quality_master_exporter`（第 1 镜**落盘成功**）、`shot1_generator`、`shot1_duration_trim`、**`shot2_generator`、`shot2_director`**、`shot1_runtime` … |
| 缺的那一个 | **`shot2_quality_master_exporter` 从未启动**——第 2 镜在 `duration_trim` 就断了 |

成片账本（`/h3sd/outputs/recent`）也对得上：最近一次第 1 镜落盘是 `14:28:30`，

第 2 镜的落盘记录还停在 `04:46`（上一轮）——**这一轮第 2 镜根本没有成片**。

项目配置（`/h3sd/projects/load`）：全局 `Ref2VA` + **多参续镜** + `audio_mode=generate`，

第 1 镜 5 秒、第 2 镜 **3 秒**（带 22 帧上下文续接）。

多参续镜下 H3 给的音轨比 3 秒短了一点点 → 裁切直接抛错 → **整轮批量生成被打断**。

所以「两个都该是 100%」的前提当时并不成立：第 2 镜没出片。

### 33.3 但前端的表达确实是错的，两处都要改

| 现象 | 原因 |
|---|---|
| 本镜条停在 **85%**、标签写「**待命**」 | 85% 是 `decode` 阶段（`duration_trim` 跑完、导出节点没启动）；标签写「待命」是因为底栏只认「跑/不跑」，失败态被当成空闲 |
| 全部条回到 **0%** | `execution_error` 里写死了 `percent: 0`，把已经跑完的第 1 镜（1/2）的成果抹掉了 |

### 33.4 修法

**后端（`custom_nodes/h3_shot_director/nodes.py`）——声音偏短不再打死整轮**

`_trim_h3_audio_video_duration` 原来在音轨短于目标画面时直接

`raise ValueError("声音长度短于目标画面，无法同步裁切")`，一镜差 0.1 秒就能让整轮批量生成中断。

现在改成**补静音**：这一镜是按用户设定的目标时长出片的（节点自己的口径是

「裁切到**不短于**用户目标的最小整帧时长」），画面长度不能动，

声音缺的那一截补静音即可——和同一个函数里「无音轨 → 静音成片」是同一套降级口径。

报告里新增 `audio_source_samples` / `padded_samples`，补了多少静音有账可查。

**前端（`custom_nodes/h3_shot_director/web/h3_shot_director.js`）——失败/中断如实表达**

| 改动 | 实现 |
|---|---|
| 失败/中断不再清零 | `execution_error` / `execution_interrupted` / 手动「停止生成」/ 3 秒兜底收口，四处都改成 `percent: completedPercent(runtime)`：总进度停在「已完成镜数 / 本次镜数」 |
| 状态词如实说 | 底栏本镜那条：跑起来显示当前阶段；跑完写「生成完成」、报错写「生成失败」、中断写「已停止」，不再一律写「待命」 |
| 失败态标红 | 底栏进度条接上已有的 `.h3sd-progress.failed` 样式，半截进度一眼看得出是炸了不是还在跑 |

### 33.5 验证

**前端（真浏览器跑真实前端代码，`tests/test_progress_state_machine.py`）**

新增两个场景，把**实机那一轮原样复现**：

| 场景 | 断言 | 旧代码 | 新代码 |
|---|---|---|---|
| 失败场景（2 镜） | 第 1 镜落盘 → 50%；第 2 镜断在 decode → 85%；`execution_error` 之后 | percent **0%**、看不出是炸了 | phase=failed、标签「生成失败」、percent **50%**、本镜仍 85%（断在哪就是哪）、已完成 [1] |
| 中断场景（2 镜） | 第 1 镜落盘 → 50%；手动中断之后 | percent **0%** | phase=stopped、percent **50%**、已完成 [1] |

**后端（`tests/test_audio_trim_padding.py`）**

`nodes.py` 依赖 ComfyUI 运行时（import 不了），所以把那段函数的**源码抽出来直接执行**，

测的就是线上跑的那份代码：

| 用例 | 断言 |
|---|---|
| 静态防线 | 那句会把整轮打断的 `raise` 必须不存在；`padded_samples` 要进报告 |
| 声音偏短 | 3 秒目标 + 0.1 秒声音 → 不抛异常，音轨补到 3 秒（132300 采样），画面长度不变，`padded_samples=127890`，补的那截是静音（全 0） |
| 声音偏长 | 照旧裁切，`padded_samples=0` |
| 无音轨 | 老口径不变：画面照裁、声音置静音（`muted=true`） |

**实机核验（`tests/check_live_install.py`，这一轮后端起来了，**全项通过**）**

| 项 | 结果 |
|---|---|
| 已安装副本 vs 工作副本 | **40 个文件逐字节一致** |
| `/h3sd/meta` | 衔接方式五档齐全 |
| `/object_info` | 本扩展节点 **31** 个 |
| 路由 | **21 条无 404** |
| 线上 JS 关键字符串 | **24 处全部命中**（含本轮新增的 4 处） |

另外用 Python 直接核对了线上那份 JS：阶段按镜过滤、导出节点=done、逐镜推进、

换镜归零、失败/中断/完成三种文案、failed 红色样式——**9 处全部命中**。

**全量测试**：`python tests/run_tests.py` → **268 项全过，0 失败**；

便携 Python（带 torch，音画裁切测试是真跑的）→ **268 项全过**；

`check_js_syntax.py` 7 个前端文件语法通过；`check_js_imports.py` 0 缺失；

`check_undefined_names.py` 118 个文件 0 未定义名。

### 33.6 部署

| 项 | 值 |
|---|---|
| 同步文件 | `web/h3_shot_director.js`（MD5 `53FAB2EED8120A6D00516EDF47EC5D7B`）、`nodes.py`（MD5 `E9A20C27583F299219C77575B382A315`） |
| 后端 | 改了 `nodes.py` 必须重启才生效。**已重启**：管理壳没有自动拉起后端，按它原本那条启动命令（`python.exe -s ComfyUI/main.py --windows-standalone-build --port 8188`）重新拉起，`/h3sd/meta` 14:55:37 恢复 200，扩展加载无 Traceback |
| 浏览器 | 扩展 JS 的响应头是 `Cache-Control: no-store`，**普通刷新（F5）就能拿到新代码**，不用强刷 |

### 33.7 本轮明确「未验证」的项

- **还没有用新代码真跑一次多镜批量出片**：修复已装机、后端已重启、行为已由真浏览器测试覆盖，

  但「第 2 镜声音短 → 补静音 → 成片落盘」这条**真实链路**要等下一次批量生成才能看到。

- **补静音后的听感**：若某镜的声音比目标短很多，补出来的静音会明显；

  报告里的 `audio_source_samples` / `padded_samples` 能看出补了多少。

- **本轮的浏览器点测是自动化的**（无头 Edge 驱动真实前端代码），

  底栏红色失败态的视觉效果请用户自己看一眼。

## 34. 主体清单改造（2026-11-27）

编辑区的「主体参考素材」从**固定两行**（参考人物 / 参考背景）改成**逐条添加的主体清单**。

一行一个主体，分**名称 / 类型 / 描述**三部分，外加一行绑定参考图。

### 34.1 官方原文逐条核对（直连抓取，不是搜索快照）

来源（2026-11-27 直连 HuggingFace 原文抓取）：

- <https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md>（23.5 KB）

- <https://huggingface.co/MiniMaxAI/MiniMax-H3/raw/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md>（15.7 KB）

| 官方原文 | 本轮实现 |
|---|---|
| ref §2.1：`<Subject 1> is the coffee-shop environment in <Picture 1>, featuring an exposed brick wall, …` | `subject_definition_sentence()`：`<Subject N> is the <身份短语> in <来源>, with/featuring <描述>.` |
| ref §2.1：`<Subject 2> is the fluffy white Samoyed in <Picture 2>, <Picture 3>, and <Picture 4>, with thick white fur, …` | 来源列表按官方写法：三张时 `<Picture 2>, <Picture 3>, and <Picture 4>`；两张时 `A and B` |
| ref §2："Give each item its own line and explain what its label denotes, its reference role, and the main features to follow" | 主体三段（名称＝label denotes / 类型＝reference role / 描述＝main features to follow）；**只当来源的图不另起 `<Picture N>` 行**（官方 §2.2） |
| ref §4.1：四档保留标记 `fully_preserved` / `partially_preserved` / `attribute_transfer` / `weak_reference` | 四类主体各映射到一档（见 34.4 的口径说明） |
| ref §5.2 / §5.3：正文首次出现处插入 `<Subject N>` | `@主体名` → `<Subject N>`；`@别名` → `<Picture N>` |
| base §3.1："Character identity, clothing, colors, key objects, and spatial relationships should remain consistent" | 描述框占位文案直接用这份清单 |
| ref 开头："Write all six rewrite sections in English" | `check_body_language()` **接线**（此前全仓库零调用点）→ 告警不阻断 |

### 34.2 面板契约

| 项 | 实现 | 位置 |
|---|---|---|
| 逐条添加 | 「＋ 添加主体」追加一行；行内 `×` 删除该行 | `web/h3sd_usage.js` |
| 名称 | 可编辑文本框；**原文直进英文正文**，同时是 `@` 引用键（`@` 后接规范化名） | `web/h3sd_usage.js` |
| 类型 | 官方四类下拉，选项取自 `/h3sd/meta` 的 `subject_categories`（前端不硬编码第二份词表） | `h3_official_vocab.py` / `http_routes.py` |
| 描述 | 官方 "the main features to follow"；用 `promptBox`，可 `@` 引用别的主体或素材 | `web/h3sd_usage.js` |
| 参考图 | 多选选择器；选中即**绑定并开启**本镜素材位；移除且无人再用时释放槽位 | `web/h3sd_usage.js` |
| 列宽固定 | `grid-template-columns:104px 148px minmax(0,1fr) auto`（名称 / 类型 / 描述 / 删除），参考图选择器另起一行占满 | `web/h3_shot_director.js` CSS |
| 编号 | 只有**有效主体**（有描述**或**有绑定图）才占 `<Subject N>`；空行留在界面上但不进提示词 | `h3_reference_pack.attach_subjects()` |
| 素材徽标 | 左栏素材单元格的「标注：参考人物 / 参考背景」改为「**主体：<主体名>**」（一图多主体列多个名字） | `web/h3_shot_director.js` |

### 34.3 @ 引用的分作用域与整体化

| 作用域 | 规则 | 落地 |
|---|---|---|
| 逐镜（分镜提示词 / 运镜焦点 / 主体描述） | **主体名 → `<Subject N>`**，未命中回退素材别名 → `<Picture N>`；同名主体优先 | `h3_five_mode_core._compile_mentions()` |
| 全局提示词 | **只认素材别名**。主体名写进全局框 → 报错「全局提示词只能 @素材；『X』是主体名，请写进分镜提示词里用」 | `h3_five_mode_core._compile_global_prompt()` |
| 全局段与分镜段 | **分两段编译**：全局段用素材别名表，分镜行用「主体+素材」表；产物与改造前**逐字一致**（全局段仍排在第一行的内容之前） | 状态层不再把全局拼进 `prompt_rows[0].text`，改为单独传 `global_prompt_text` |
| 提及菜单 | 候选**主体在前、素材在后** | `web/h3sd_common.js` `shotMentions()` / `subjectMentions()` |
| 整块删除 | 块区间计算 + `Backspace`/`Delete` 拦截 + **双击整块选中**；块边界用**同一套**别名表（前端 `mentionBlocks()` 与内核 `mention_core.scan_mention_blocks()` 同规则） | `web/h3sd_common.js` / `mention_core.py` |
| 对白快捷式 | `@女主角 台词: …` → `<Subject 1> (S1) says …`；说话人编号按**主体首次出现顺序**；写绑定了主体的图别名也行 | `h3_five_mode_core._compile_ref_dialogue_shortcuts()` |

### 34.4 保留标记按类固定——**这是项目口径，不是官方原文**

官方只要求「标记要与 `subject_definitions` 里定义的角色一致」，**并没有按类固定**

（官方完整示例里环境主体也用 `fully_preserved`，因为它把砖墙、沙发、霓虹灯逐项列成了要保留的特征）。

本扩展为了让「选一个类型」就能得到确定的保留关系，按类固定：

| 主体类型 | 保留标记 | 说明 |
|---|---|---|
| 人 / 动物 / 物 | `fully_preserved` | retain the identity, appearance and body proportions |
| 场景 / 背景 / 环境 | `weak_reference` | borrow the space, atmosphere and lighting only |
| 服装 / 道具 / 界面 / 效果 | `partially_preserved` | keep the shape, material and colour of the referenced items |
| 风格 / 动作 / 表情 / 姿态 | `attribute_transfer` | transfer style, action, expression or pose traits without copying identity |

### 34.5 已知取舍：名称直进正文会含中文

官方要求六段正文**全英文**。主体名称**原文直进**英文正文（用户已明确选择这一条），

所以写中文主体名 → 正文含中文 → **格式不合规**。

- 官方指南没有说混中文会失败或降质，能确定的只是格式不合规，不是已知运行故障；

- 缓解：`check_body_language()` 已**接线**（预览的「提醒」与编排报告里可见），**告警不阻断**；

  名称框旁另有中文提醒文案；

- 相对现状并不更糟：分镜提示词正文本来就常是中文。

### 34.6 旧状态迁移（一次性、幂等）

| 旧字段 | 新字段 |
|---|---|
| `usage.character` | 主体：类型＝人/动物/物，**名称＝素材别名**（所以旧提示词里的 `@别名` 照样解析成 `<Subject N>`） |
| `usage.background` | 主体：类型＝场景/背景/环境 |
| `usage.ambient` | **忽略**（不报错、不迁移） |
| `usage_tweaks[pool_id]` | 该主体的**描述**（旧的 `Refine: …` 语义并进描述） |

`usage` / `usage_tweaks` 已从**新状态**里移除；导演包同样不再导出这两个字段，

但**旧包仍能导入**（按上表迁移成主体）。

### 34.7 本轮的自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **301 项全过，0 失败**（新增 `tests/test_subjects.py`） |
| 前端语法 | `python tests/check_js_syntax.py` → 7 个前端文件语法通过 |
| 未定义名 | `python tests/check_undefined_names.py` → 122 个文件 0 未定义名 |
| 预览 = 运行期 | `tests/test_subjects.py::test_preview_matches_the_runtime_prompt_verbatim`：**逐字相同** |
| 六段结构 | 段名与顺序不变，仍是恰好六段；`summary` 里不出现未定义的标签 |

### 34.8 本轮明确「未验证」的项

- **真机界面**：本机没有浏览器，本轮的前端改动只有**源码级契约测试**覆盖；

  面板的增删行、@ 菜单顺序、整块删除、列宽对齐**必须实机点一遍**。

- **官方指南是否有更新**：原文抓取日期是 2026-11-27；日后官方改句式时，

  以 `h3_official_vocab.py` 为唯一改点（前端不硬编码第二份词表）。

## 35. 实机部署（2026-11-27）

本轮改动已同步进 ComfyUI 实机，供人工点测。

| 项 | 内容 |
|---|---|
| 工作副本 | `I:\projects\镜导台\custom_nodes\h3_shot_director` |
| 已安装副本 | `G:\tools\ComfyUI_windows_portable\ComfyUI\custom_nodes\h3_shot_director` |
| 同步文件 | 17 个（`.py` / `.js` / `.md`），逐字节 MD5 一致 |
| 旧版备份 | `G:\tools\ComfyUI_windows_portable\h3sd_backup_20261127_180309` |
| 后端 | 已重启（`python.exe -s ComfyUI/main.py --windows-standalone-build --port 8188`），扩展加载无 Traceback |
| 实机核验 | `python tests/check_live_install.py` → 40 个文件一致 / 31 个节点 / 21 条路由无 404 / 线上 JS 24 处关键串命中 |

### 35.1 实机行为（已安装副本直调 + HTTP 实调）

| 场景 | 实测输出 |
|---|---|
| 主体定义句 | `<Subject 1> is 女主角 in <Picture 1>, with long dark hair, a blue cardigan.` |
| 场景类连接词 | `<Subject 2> is the old alley in <Picture 2>, featuring an exposed brick wall.` |
| 保留标记 | 按类固定：`fully_preserved` / `weak_reference` |
| 摘要句 | `<Subject 1> supplies the character's identity and appearance for this shot.` |
| `@主体` | 分镜正文 → `<Subject 1>` |
| `@素材`（全局段） | 全局段 → `<Picture 1>`，且排在分镜正文之前 |
| 全局段误用主体名 | 报错「全局提示词只能 @素材；『女主角』是主体名，请写进分镜提示词里用」 |
| 正文语言 | 中文主体名触发告警「官方要求正文全英文，当前检测到 N 处中文（Ref2VA）」 |

`/h3sd/prompt-preview` 实调（`shot_id=1`）返回 `ok=true`，`prompt` 里 `subject_definitions` / `summary` /

`retention_analysis` / `detailed_description` 四段与内核直调**逐字一致**。

### 35.2 部署时顺手修掉的乱码

全仓扫描 `U+FFFD`（替换字符）发现 4 处**活跃代码**里的真乱码，其中 1 处是用户可见 tooltip：

| 文件 | 乱码原文 | 修正 |
|---|---|---|
| `web/h3sd_usage.js` | 「在没有别的??体用它时会被释放」 | 「没有别的主体用它时会被释放」 |
| `web/h3sd_usage.js`（注释） | 「@ 引用别的???体或素材」 | 「@ 引用别的主体或素材」 |
| `web/h3sd_common.js`（注释） | 「不再拿它当界面上???标签」 | 「不再拿它当界面上的标签」 |
| `control_desk_director_pack.py`（docstring） | 「用??在正文里」 | 「用词在正文里」 |

前三处里前两处是**历史遗留**（HEAD 提交里就有，不是本轮引入），但它们随本轮同步进了实机，已一并修掉。

`.trash/` 下的历史备份不在部署范围，保持原样。

修正后：`python tests/run_tests.py` → **301 项全过**；`python tests/check_js_syntax.py` → 7 个文件通过；

扩展目录 `U+FFFD` 计数归零。

## 36. 实机反馈的两处缺陷与修复（2026-11-27）

用户实机点测报了两条：① 点「＋添加主体」「删除主体」没反应；② @ 菜单里主体没有缩略图。

### 36.1 根因

| 现象 | 根因 |
|---|---|
| 增删主体没反应 | 主体面板是**一次性构建**的 DOM。按钮只往 `shot.subjects` 里 push / splice，调用点的 `onChange` / `onPick` 只做 `renderAssets()` + `save()`，**不会重画编辑器**（重画会把刚展开的下拉清单关掉，多选就点不下去）。于是状态变了、界面没变。 |
| 主体 @ 菜单没有缩略图 | `subjectMentions()` 给主体的 `filename` 写死空串；菜单渲染分支对 `kind === "subject"` 直接画占位字「主」。 |

### 36.2 改法

| 位置 | 改动 |
|---|---|
| `web/h3sd_usage.js` | 「＋添加主体」push 后**自己把新行插进面板**（`list.appendChild(node.wrap)`）并重算编号；「删除主体」splice 后**自己把这一行摘掉**（`node.wrap.remove()`）。两处都不重画整个编辑器。 |
| `web/h3sd_common.js` | `subjectMentions()` 取主体绑定的**第一张参考图**当 `filename`；@ 菜单渲染主体时用 `<img>`，没绑图才回退占位「主」。 |

### 36.3 这类缺陷只有真浏览器能暴露

单测、源码契约、JS 语法检查**全绿**也照样坏——所以补了 `tests/check_dom_panel.py`：

用 Edge 无头模式加载**已安装副本**的前端，真的点一次「＋添加主体」和「×」，数 DOM 里到底有几行，

再看 @ 菜单里主体那一条有没有 `<img>`。

实测输出：

```

[OK] 主体面板：添加 1→2→3、删除 3→2，DOM 真的变了

[OK] @ 菜单：主体缩略图 = /view?filename=hero.png&type=input

```

脚本是独立脚本（和 `check_live_install.py` 同风格），`tests/run_tests.py` 不收它；

机器上没有 Edge 或没装 ComfyUI 就 SKIP，不算失败。

### 36.4 本轮的自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **303 项全过，0 失败**（新增 2 条前端契约测试） |
| 真浏览器 | `python tests/check_dom_panel.py` → 2 项 OK |
| 前端语法 | `python tests/check_js_syntax.py` → 7 个文件通过 |
| 未定义名 | `python tests/check_undefined_names.py` → 120 个文件 0 未定义名 |
| 实机核验 | `python tests/check_live_install.py` → 40 个文件一致 / 31 个节点 / 21 条路由无 404 |

## 37. 第二轮实机反馈的两处缺陷与修复（2026-11-27）

用户实机点测报了两条：① 在 @ 里选完主体/素材后立刻再输入 @，菜单弹不出来；

② 分镜提示词写了几行后切换分镜再切回，文本框又变回一行高（其它自动换行的框同样）。

### 37.1 根因

| 现象 | 根因 |
|---|---|
| 选完再输 @ 菜单不弹 | `mentionFragment()` 用 `/@[^\s…]*$/` 匹配光标前的片段。选完主体后光标紧贴别名末尾（`@heroine`），再敲一个 @ 就成了 `@heroine@`——**整段**一起匹配上，查询词变成 `heroine@`，匹配不到任何候选，菜单被收起。 |
| 文本框退回一行 | 提示词框是**一次性构建**的：建框时它还没进 DOM，`grow()` 量不到 `scrollHeight`，高度停在 `rows=1`。切换分镜会整块重渲染（重新建框），切回来又是新框、又是一行高。 |

### 37.2 改法

| 位置 | 改动 |
|---|---|
| `web/h3sd_common.js`（`mentionFragment`） | 片段里夹着上一个 @ 块时，**只取最后一个 @ 之后**的部分当查询词（`whole.lastIndexOf("@")`）。`@heroine@` → 查询词为空 → 菜单照常弹出，上一个引用原样保留。 |
| `web/h3sd_common.js`（`promptBox`） | ① 建框时按内容行数给足 `input.rows`（不依赖 DOM，立刻就是多行高）；② `ResizeObserver` 回调里在**宽度变化**时重新 `grow()`，按实际内容校准精确高度。 |

`promptBox` 是所有自动换行文本框的共同入口（全局提示词、分镜提示词行、运镜焦点、主体描述），

所以两处改动一次覆盖全部。

### 37.3 真浏览器验证

`tests/check_dom_panel.py` 扩了两个场景：**选完再输 @ 菜单仍能弹**、**多行内容撑高**。

第一次跑（已安装副本还是旧代码）就**准确复现了用户的问题**：

```

AssertionError: 选完立刻再输入 @，菜单弹不出来了

```

同步修复后：

```

[OK] 主体面板：添加 1→2→3、删除 3→2，DOM 真的变了

[OK] @ 菜单：主体缩略图 = /view?filename=hero.png&type=input

[OK] @ 菜单：选完再输入 @ 仍能弹出（1 项）

[OK] 自动增高：单行 27px → 多行 87px

```

### 37.4 本轮的自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **305 项全过，0 失败**（新增 2 条契约测试；改 1 条旧断言以匹配新行为） |
| 真浏览器 | `python tests/check_dom_panel.py` → 4 项 OK（连跑两次稳定） |
| 前端语法 | `python tests/check_js_syntax.py` → 7 个文件通过 |
| 未定义名 | `python tests/check_undefined_names.py` → 120 个文件 0 未定义名 |
| 实机核验 | `python tests/check_live_install.py` → 40 个文件一致 / 31 个节点 / 21 条路由无 404 |

## 38. 镜头设定抽屉 + 五参数官方对齐 + 导演包同步（2026-11-27）

把散在编辑区的五个镜头参数（景别 / 运镜 / 镜头速度 / 人物动作幅度 / 运镜焦点）做了三件事。

### 38.1 前端：收进「镜头设定」抽屉

- 五参数控件从 `renderEditor()` 的散装位置（`div.h3sd-controls` + `div.h3sd-controls-2`）收进
  `<details class="h3sd-drawer">`，标题「镜头设定」，2 列 `h3sd-drawer-grid` 排布，运镜焦点占整行（`.h3sd-span-all`）。
- **新建分镜默认展开**（`lensDrawer.open = true`，与「分镜参数 / 全局参数」同一先例）。
- 数据模型不变：仍是逐镜 `camera.{shot_size,movement,speed,motion_strength,movement_focus}`。

### 38.2 后端：五参数对齐官方规范

- 删除自创 IR 字典（`_SHOT_SIZE_IR` / `_CAMERA_MOVEMENT_IR` / `_CAMERA_SPEED_IR` / `_MOTION_STRENGTH_IR`），
  改用 `h3_official_vocab` 官方词表 + `normalise_*`。
- 标签堆（`Shot size:` / `Camera movement:` / `camera_control_ir:`）→ 官方自然英文句，
  如 `The camera pushes in at slow speed, framing a close-up.`。
- 人物动作幅度 / 运镜焦点（官方无此维度）保留为自由文本，去掉 `Subject motion amplitude:` / `Camera focus:` 标签。
- 速度「先慢后快 / 先快后慢」官方无对应档，映射到近档并加告警提示。

### 38.3 导演包 + SKILL 同步

- 导演包导出/导入补齐五个 `camera.*` 字段（此前只带 `movement_focus`），导入端用 `*_CHOICES` 校验非法值回退「自动/未指定」。
- `docs/导演包制作.md` 字段表与示例、`.minimax/skills/h3sd-director-pack/SKILL.md` 收集项与字段表同步。
- 新增往返测试与默认展开断言。

### 38.4 本轮的自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **307 项全过，0 失败** |
| 前端语法 | `python tests/check_js_syntax.py` → 7 个文件通过 |
| 未定义名 | `python tests/check_undefined_names.py` → 0 处未定义名 |
| 跨模块引用 | `python tests/check_js_imports.py` → 0 处缺失 |
| SKILL lint | `python tests/check_skill_lint.py` → 全过 |
| DOM 面板 | `python tests/check_dom_panel.py` → 4 项 OK |

## 39. 菜单对齐官方词表（镜头设定的下拉真正换成官方档位）（2026-11-27）

### 39.1 问题：提示词是官方的，菜单还是自创的

用户在界面上「感觉没变化」，判断正确。第 38 轮只改了**值进提示词之后的输出**，
下拉菜单本身一个字没动：

| 层 | 第 38 轮结束时 | 位置 |
|---|---|---|
| 官方词表层 | 已就绪（20 运镜 / 2 幅度 / 2 速度 / 8 景别短语 + 「中文 · 英文」文案生成器） | `h3_official_vocab.py` |
| 后端下发 | 只有 `subject_categories`，镜头词表没下发 | `http_routes.py::_meta_payload` |
| 前端菜单 | 硬编码旧中文数组，与词表零关联 | `web/h3sd_common.js` 的 `SHOTS/MOVEMENTS/SPEEDS/MOTIONS` |

### 39.2 这一轮改了什么

1. **选择表改从官方词表派生**（`core.py`）：`CAMERA_MOVEMENT_CHOICES` / `CAMERA_SPEED_CHOICES` /
   `CAMERA_AMPLITUDE_CHOICES` / `SHOT_SIZE_CHOICES` 全部由 `h3_official_vocab` 展开，
   值＝官方词；`MOTION_STRENGTH_CHOICES` 保留为 `CAMERA_AMPLITUDE_CHOICES` 的别名
   （节点 widget 与项目状态一直用这个键名，改名会让老工作流失效）。
2. **「人物动作幅度」→「运镜幅度」**：官方没有「人物动作幅度」这个维度，
   官方有 `amplitude`。按用户口径，这一项直接改成官方幅度（`with small / large amplitude`）。
3. **词表下发**（`http_routes.py`）：`/h3sd/meta` 新增 `camera_options`
   （`shot_size` / `motion` / `amplitude` / `speed`，首项固定「自动/未指定」，
   标签统一「中文 · 官方英文」，如 `推近（机身前进） · Push In`）。
4. **前端读词表**（`web/h3sd_common.js`）：删掉四个硬编码数组，改为
   `shotSizeOptions() / motionOptions() / amplitudeOptions() / speedOptions()`，
   每次渲染现取 `PRODUCT_META.camera_options`（meta 是异步拉的，常量数组会永远停在兜底值）；
   只保留一份**同内容兜底快照**，并由测试锁死与后端逐条一致。
5. **菜单改数据源 + 改名**（`web/h3_shot_director.js`）：镜头设定抽屉里四项换成
   `select(shotSizeOptions()…)` 等；顺序按官方镜头三要素排：景别 / 运镜 / 运镜幅度 / 镜头速度，
   运镜焦点仍独占整行。
6. **老值自动迁移**（`core.migrate_camera_choices`，状态与导演包共用）：
   旧运镜词自带速度（`缓慢推近` → `Push In` + `at slow speed`），用户明确选过速度就以用户为准
   （`正常` 按官方口径＝省略）；`轻微/自然/明显/强烈` → 官方幅度；认不出的值回落
   「自动/未指定」而**不抛错**（`_choice` 原本是抛错的，不迁移会让老项目打不开）。
7. **提示词句补上幅度**（`h3_five_mode_core._camera_control_text`）：幅度从原来单独一句
   `The subject's movement stays subtle.` 改成并进官方句式
   `The camera pushes in with small amplitude at slow speed, framing a close-up.`。

### 39.3 菜单对齐后的实际形态

| 菜单项 | 官方维度 | 值域（存进状态的就是这些） |
|---|---|---|
| 景别 | 官方无词表（自然语言写取景） | 中文键不变，标签带官方英文短语：`特写 · a close-up` |
| 运镜 | `motion_type` | `Push In` / `Arc Shot` / `Tracking Shot` … 共 20 个 |
| 运镜幅度 | `amplitude` | `with small amplitude` / `with large amplitude` |
| 镜头速度 | `speed` | `at slow speed` / `at fast speed` |
| 运镜焦点 | 官方无（项目扩展） | 自由文本 |

「正常 / 先慢后快 / 先快后慢」下线：官方明确说 normal speed usually omitted。

### 39.4 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **318 项全过，0 失败** |
| 新增守门测试 | `tests/test_official_ui_vocab.py` 11 项：前端兜底 ≡ 官方词表、菜单不再用硬编码数组、旧档位不残留、老项目迁移、官方句式顺序 |
| meta 断言 | `tests/test_meta_routes.py::test_meta_reports_the_official_camera_options` |
| 前端语法 / 引用 / 未定义名 | 7 文件通过 / 0 缺失 / 0 未定义 |
| SKILL lint / DOM 面板 | 全过 / 4 项 OK |

### 39.5 已知取舍

- **ComfyUI 节点 widget 也跟着变**：`nodes.py` 与 `h3_five_mode_nodes.py` 的选项列表来自同一份
  `core` 常量，所以节点上的运镜/幅度/速度下拉也变成官方词。老工作流里存的旧中文值可能被
  ComfyUI 重置为第一项；内核仍保留老值映射，API 格式提交不受影响。
- **景别的值仍是中文**：官方没有景别词表，中文键同时是 `SHOT_SIZE_PHRASES` 的 key，
  改键会丢老项目，所以只把官方英文短语放进标签层。

## 40. 按官方口径改造「声音与配乐」抽屉（2026-11-27）

### 40.1 改之前

抽屉只有两个裸文本框（`环境声与动作声` / `背景配乐`），无 hint、无句数提示。
它们对应的 `overall_soundscape` / `non_diegetic_music` 本身是官方字段（三段式第 2/3 段、
六段式第 5/6 段），但官方口径一条都没落到界面上：

- 官方声景 1–4 句、配乐 1–3 句 —— 写 10 句也照发，没有 `N/A` 快捷；
- 「使用原声」在提示词层**空转**（与生成声音逐字相同）；选了原声却没素材时静默回退，
  提示词却仍写 `audio reuse` / `fully_copy`，前端也从不显示回退原因；
- 音频保留四档完全由角色自动推导，覆盖入口是死代码；`sound.enabled` 是死字段。

### 40.2 这一轮做了什么

| # | 改动 | 落点 |
|---|---|---|
| 1 | 抽屉改四段：**A 本镜声音**（与右栏同一字段双向同步）／**B 整体声景**／**C 非叙事配乐**／**D 参考声音**（逐路保留四档） | `web/h3_shot_director.js` |
| 2 | B/C 加官方句数徽标 `n/4`、`n/3`（超限标黄不阻断）＋「写 N/A」＋静音置灰；占位与 hint 按官方口径重写（画内声源的音乐不属于配乐/声景） | 同上 |
| 3 | 状态新增 `sound.source_audio`（原声轨来自哪一路）与 `sound.audio_markers[3]`（逐路标记覆盖）；删除死字段 `sound.enabled` | `control_desk_state.py`、`web/h3sd_common.js` |
| 4 | `_collect_references` 带 `retention`；新增 `_apply_source_audio_retention`（source 模式指定那一路强制 `fully_copy`，runtime 与预览同源）与 `source_audio_available` | `control_desk_state.py` |
| 5 | 包层：独立音频用 `item["retention"]` 覆盖；新增 `AUDIO_RETENTION_DETAILS`（四档各自的英文说明） | `h3_reference_pack.py` |
| 6 | 提示词：`audio reuse` 前缀放宽为「任一路 `fully_copy`」；保留句的英文说明跟随标记 | `h3_five_mode_core.py` |
| 7 | **不撒谎**：`source` 但无可用参考音频 → 提示词不写 `audio reuse`/不强制 `fully_copy`，预览告警说明会回退 | `control_desk_state.py`、`control_desk_prompt.py` |
| 8 | 句数守卫：声景>4 / 配乐>3 句 → warning（不阻断），`N/A` 记 0 句 | `h3_five_mode_core.py` |
| 9 | 界面告警：抽屉内黄条 + 编辑器黄条 + **生成前汇总确认**（可「仍然继续」，不锁按钮） | `web/h3_shot_director.js`、`web/h3sd_common.js` |
| 10 | `/h3sd/meta` 补下发 `retention_audio`、`continuity_phrases`；导演包与 SKILL 字段表同步 | `http_routes.py`、docs、SKILL |

### 40.3 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **331 项全过，0 失败** |
| 新增测试 | `tests/test_sound_drawer.py` 13 项：状态值域/老状态兼容、标记覆盖、视频原声锁 `fully_copy`、source→`fully_copy`+`audio reuse`、**无原声时不撒谎**、句数守卫、句数计数、抽屉四段与助手函数契约 |
| 前端语法 / 引用 / 未定义名 | 7 文件通过 / 0 缺失 / 0 未定义 |
| SKILL lint / DOM 面板 | 全过 / 4 项 OK |

### 40.4 本轮不做（完工后提醒项）

① 画内声音事件（时间轴带时间戳）／② 对白·演唱语法（`(S1,S2)`、`[English]`）／
④ 画面可见文字（英文双引号）——三者都属正文结构，延后；
⑤ 创作方式 ↔ 台词联动（「创作方式与宫格」抽屉）——等 ② 一起定规则；
跨切镜音频延续四短语——只下发了词表，控件延后；
`<cutoff>` / `<scenetrans>`——自造标签，永不恢复；**← 2026-11-28 推翻：官方原文里这两个标签都存在，已按官方恢复（见第 46 节）**
原声多轨混音——先研究可行性（运行期目前只取单轨，官方无口径）。
> **2026-11-28 跟进（第 46 节）**：②对白·演唱语法、④画面可见文字、跨切镜延续四短语控件、
> `<cutoff>`/`<scenetrans>` 按官方恢复、⑤创作方式↔台词联动（做法是删掉「创作方式」下拉）
> ——**这几项本轮已全部做完**；
> ①画内声音事件与原声多轨混音**仍未做**，仍是遗留项；另新增「画面风格设定取消」一条遗留。

### 40.5 补丁：素材一变，抽屉当场重绘（同日反馈）

**现象**：左栏上传参考声音后，声音抽屉里「参考声音」段仍是「本镜还没有参考声音」。

**根因**：抽屉是 `renderEditor()` 里一次性搭好的静态快照 —— A 段「原声轨来自」的下拉、
D 段逐路 `<Audio N>`、编辑器顶部的原声告警，全部在那一刻算完就不再更新；
而左栏任何素材变化（上传 / 勾选 / 移除 / 换素材）只走 `renderAssets()`。两者不连通，
所以只有切换分镜或切镜头模式（会整体 `renderEditor()`）时才看得到。

**修法**：把依赖素材的三块改成可重绘片段，并给 `renderAssets()` 挂回调：

| 片段 | 改造 | 为什么不能整体重建 |
|---|---|---|
| A 段「原声轨来自」+ 无原声黄条 | 装进 `.h3sd-audio-source{display:contents}` 容器，`replaceChildren()` 重绘 | 整体 `renderEditor()` 会把 B/C 的文本框输入与光标一起重建，还会收起抽屉 |
| D 段逐路 `<Audio N>` | 抽成 `renderAudioMarks()`，每次清空重算 | 同上；且行数随素材增减，必须重算 |
| 编辑器顶部原声告警 | 抽成 `renderAudioNotice()` | 否则传完声音后「本镜没有可用参考音频」的黄条赖着不走 |

`renderAssets()` 末尾调 `soundAudioRefresh?.()`；`display:contents` 让这三块不生成额外盒子，
两列布局与行间距和改造前逐像素一致。

**证据**：全量 `332 项全过`；新增守门测试 `test_asset_changes_repaint_the_sound_drawer`
（断言 `renderAssets` 里确有回调、D 段是函数而非一次性循环、容器用 `display:contents`）。

## 41. 上传素材多选混选 + 大文件分片 + 抽屉不再自动收起（2026-11-27）

### 41.1 改之前

- **一次只能传一种类型**：左栏「上传素材」按钮按当前页签（图片 / 视频 / 声音）写死 `accept`，
  选择框也只给一个 —— 想同时传参考图和参考声音，得分三趟。
- **多选也选不齐**：就算改成 `image/*,video/*,audio/*`，Chromium 会把这三个 MIME 家族**拆成三个
  筛选条目**、默认只显示第一种，于是「图片 + 视频 + 声音同批选」在浏览器里根本做不到。
- **大视频传不上去**：ComfyUI 的请求体上限是 `--max-upload-size`（默认 100MB），超限的整包 POST
  在**到达路由之前**就被掐掉，返回 413 —— 前端没有任何分片兜底，一个大视频一个都传不上来。
- **抽屉改完参数自己关上**：抽屉是 `renderEditor()` 里一次性搭好的静态快照，改参数触发重绘时
  `.open` 回到代码里写死的默认值 —— 「声音与配乐」改一个词，抽屉当场塌下去。
- **七个抽屉都有这个问题**：中栏五个（参考预览 / 镜头设定 / 声音与配乐 / 负面提示 / 风格）
  + 右栏两个（分镜参数 / 全局参数）；而且开合状态**全部分镜共用一份**，A 镜展开的到 B 镜也展开。
- **扩展名清单前后端各写一份，已经对不上**：后端缺 `.avif` / `.svg` / `.mpeg` / `.mpg` / `.wma`，
  前端能选、后端不认。

### 41.2 这一轮做了什么

| # | 改动 | 落点 |
|---|---|---|
| 1 | 左栏「上传素材」改为**一次多选**，图片 / 视频 / 声音同批混选；每个文件按**自己的类型**占本镜该类型的下一个空闲槽位（图 9 / 视 3 / 声 3） | `web/h3_shot_director.js`（`uploadReferenceMaterials()`） |
| 2 | `accept` 改用**扩展名清单**而不是 MIME 通配：只有扩展名清单在 Chromium 里才会合并成**一个**「自定义文件」筛选条目 | `web/h3sd_common.js`（`MEDIA_EXTENSIONS_BY_KIND` / `MEDIA_ACCEPT` / `acceptForKind()`） |
| 3 | 新增 `mediaKindOfFile()`：按文件名判定类型，**认不出就返回空串**，不当图片处理；多选场景把不支持的类型逐个点名报出 | `web/h3sd_common.js` |
| 4 | 大文件（> 8MB）自动改走**分片**（4MB / 片）；直传真的撞上 413 也自动改走分片，用户不用知道 | `web/h3sd_common.js`（`DIRECT_POST_LIMIT` / `CHUNK_SIZE` / `uploadAssetInChunks()`） |
| 5 | 分片 token 用 `m-` 前缀，与导演包的暂存 token 隔开，两边不会撞 | 同上 |
| 6 | **触发分片就弹窗**（告知型，带进度条，不额外点确认）：说明为什么改分片、每片多大、共几片、传到第几个 | `web/h3sd_common.js`（`openProgressDialog()`）、`web/h3_shot_director.js` |
| 7 | 进度弹窗抽成**共用件**，导演包导入也改用它（同类控件不许各写一份） | `web/h3sd_common.js`、`web/h3sd_pack.js` |
| 8 | 后端新增两条路由：`POST /h3sd/materials/upload-chunk`（收片）、`POST /h3sd/materials/upload-commit`（核对并搬进输入目录） | `http_routes.py` |
| 9 | 提交前核对「已收字节 == 声明总长度」，不齐返回 400「分片没传完」—— **输入目录里不留半截视频** | `http_routes.py`、`control_desk_upload.py`（`staged_status()`） |
| 10 | 落盘用 `shutil.move` 搬文件而不是整块读进内存；只取文件名主干，挡路径穿越；重名统一走 `unique_name()` | `control_desk_materials.py`（`move_into_input_dir()`、`unique_name()`） |
| 11 | 暂存目录成对清理：`*.part` 与 `*.json` sidecar 一起删；`sweep_stale()` 同时清两种，不留孤儿元数据 | `control_desk_upload.py` |
| 12 | 扩展名清单前后端**逐字对齐**（后端补 `.avif` / `.svg` / `.mpeg` / `.mpg` / `.wma`），并加契约测试守住这份一致 | `control_desk_materials.py`、`tests/test_material_upload_picker.py` |
| 13 | 抽屉开合状态**按分镜独立**记（`drawerOpenByShot`）：中栏五个 + 右栏「分镜参数」各按分镜一份，「全局参数」全局一份 | `web/h3sd_common.js`（`bindDrawer()`） |
| 14 | 新建分镜时中栏**默认只有「镜头设定」展开**，其余收起；右栏两框维持现状（默认展开） | `web/h3_shot_director.js` |
| 15 | 上传结果逐条说明：哪些进了参考位、哪些因为槽位满没进、哪些没传上去 —— **不静默失败** | `web/h3_shot_director.js`、`web/h3sd_pool.js` |
| 16 | 素材库上传同步收敛到同一套筛选器与类型判定（替换模式仍单选、限本类型），与左栏行为一致 | `web/h3sd_pool.js` |

### 41.3 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **355 项全过，0 失败**（torch 相关 3 项按既有规则 SKIP） |
| 新增测试 | `tests/test_material_upload_picker.py` 9 项：accept 用扩展名清单、多选、三类同批、类型判定、前后端清单逐字比对；`tests/test_material_chunk_upload.py` 9 项：分片字节一致、偏移不匹配报错、没传完不 ready、落盘项目目录、重名加 `_1`、路径穿越被剥、暂存清理、`sweep_stale`、两条新路由已注册；`tests/test_drawer_state.py` 5 项：七键齐全、`bindDrawer` 统一入口、按分镜分流、全局抽屉全局一份、默认值不变 |
| 改写测试 | `tests/test_asset_area_ui.py`：上传按钮不再跟随页签类型；两行上传流程统一到新签名 |
| 前端语法 / 引用 / 未定义名 | 7 文件通过 / 0 缺失 / 0 未定义 |
| SKILL lint / DOM 面板 | 全过 / 4 项 OK |

### 41.4 本轮不做（完工后提醒项）

① **真浏览器验收要在实机上做** —— 本机没有 ComfyUI 安装目录，起不了服务，以下只能由用户在 ComfyUI 里点一遍：
多选时三类文件同批勾选并各占各的位；超大视频自动分片、进度条走到底；分片中途关窗不落半截文件；
改完参数抽屉不自己关；切镜头后各分镜的抽屉状态各自保持；新建分镜只有「镜头设定」展开。

② 不改服务端 `--max-upload-size` 配置 —— 分片只绕开「单次请求体上限」，服务端设置保持原样；

③ 不做断点续传：中途断掉整份重传（暂存目录由 `sweep_stale()` 定期清）；

④ 槽位上限不变（图 9 / 视 3 / 声 3，合计 12 是节点上限）—— 本轮只改「怎么选、怎么传」，不改「能放多少」；

⑤ 导演包链路行为不变 —— 只共用进度弹窗，两边的分片机制各自独立（token 前缀隔开）；

⑥ 抽屉状态只存在内存里，**不进项目状态 / schema**，换项目时 `resetDrawerStates()` 清空；

⑦ 本轮不涉及任何本机第三方应用配置。

## 42. 声音抽屉按「本镜声音」分模式显隐（2026-11-27）

### 42.1 需求

「声音与配乐」抽屉原来是一套设置永远全显示，只有静音会把两个文本框置灰。但三种模式在后端
差别很大：使用原声时成片音轨被整条替换（声景/配乐写了也没用）、静音时参考声音仍会被写进提示词。
本轮让**界面显示什么，后端就只消费什么**。

### 42.2 显隐矩阵

| 生效模式 | 本镜声音 | 原声轨来自 | 整体声景 | 非叙事配乐 | 参考声音 |
|---|---|---|---|---|---|
| 生成声音 | 显示 | 不显示 | 显示 | 显示 | 显示（逐路四档） |
| 使用原声 | 显示 | 显示 | **不显示** | **不显示** | 显示（实际选中那路锁 `fully_copy`） |
| 静音 | 显示 | 不显示 | **不显示** | **不显示** | **不显示** |

静音只留一行说明；没有候选/指定路不可用时给黄条，不阻断生成。
抽屉下拉**不列「跟随全局」**：值等于全局即视为跟随（存 `null`），改别的值才是本镜自定义；
全局联动与右栏「覆盖」勾选都保持原样。

### 42.3 后端对齐

| # | 改动 | 落点 |
|---|---|---|
| 1 | 静音把 `references.audios` 清空、视频 `include_audio` 置假 —— 预览与建图共用这一份，`<Audio N>` 定义句/保留行/`audio reuse` 前缀一起消失 | `control_desk_state.resolve_control_desk_plan` |
| 2 | 使用原声不读用户填的声景/配乐，改由系统按实际 `<Audio N>` 写复制关系句；基础模式与取不到原声时交空串给内核默认句 | `control_desk_prompt.build_director_inputs` |
| 3 | 新增 `source_audio` 值域 `""` / `video:N` / `audio:N`（老值 `1/2/3` 迁移成 `audio:N`），规则抽成 `h3_reference_pack.select_source_audio`，状态层/运行期共用 | `h3_reference_pack.py`、`control_desk_state.py`、`h3_five_mode_nodes.py` |
| 4 | **B2 修复**：空串时也按运行期优先级把实际会用那一路强制 `fully_copy`（以前提示词写 reference、实际却拿它当整轨） | `_apply_source_audio_retention` |
| 5 | 选中独立声音时，视频原声降 `reference`，不再两路都声明「作为最终音轨」 | 同上 + `build_reference_pack` |
| 6 | 运行期接上选择：`H3SD_H3RuntimeCore` 末尾加 STRING `source_audio_select`，`_select_source_audio` 按 `video:N`/`audio:N` 取路并保留回退 | `h3_five_mode_nodes.py`、`control_desk_graph.py` |
| 7 | **B1 修复**：`retention` 从 references → `H3SD_ReferenceAudioUpload` → 声音管理 → `build_reference_pack` 全程打通（以前运行期完全忽略界面选的档位） | `nodes.py`、`control_desk_graph.py` |
| 8 | 被整轨复用的那一路，定义句与 supplies 句改成「完整音轨复用」，不再写「只借音色」 | `h3_five_mode_core.py` |

### 42.4 告警分三种

| 情况 | 文案要点 |
|---|---|
| 完全没有可用原声 | 运行期会回退「生成声音」，提示词按生成声音默认写法输出 |
| 指定那一路不存在 | 「指定的原声轨「audio:3」不可用…运行期会改用 <Audio 1>；提示词已按 <Audio 1> 书写」 |
| 基础模式选使用原声 | 只在多参模式有效，运行期回退「生成声音」 |

### 42.5 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **377 项全过，0 失败** |
| 新增 `tests/test_sound_modes.py` | 18 项：值域迁移、共用选择规则、token 编号、空串强制 fully_copy、指定路回退、静音提示词/建图双清、静音+只有声音报错、原声系统句、只留一条 fully_copy、基础模式降级、运行期选择器与 retention 接线、抽屉显隐契约、值相同即跟随、全局联动 |
| 前端语法 / 引用 / 未定义名 | 7 文件通过 / 0 缺失 / 0 未定义 |
| DOM 面板 / 实机副本 | 4 项 OK / 逐字节一致 |

### 42.6 已知取舍

- **使用原声的提示词输出会变**：不再保留用户写的声景/配乐，改为带真实 token 的复制关系句。
- **`audio_markers` 现在真的生效**：以前运行期忽略、只有预览生效，修完后两端一致。
- **静音 + 只有参考声音的 Ref2VA 会明确报错**：参考声音不参与生成后没有其它素材，需要补图/视频或改回生成声音（前端提前黄条）。
- **高级直通（自由提示词）**：内核整段跳过两段声音，显隐与系统句对它无效，保持现状。
## 43. 参考来源「精准只选一条」：两种模式共用同一个下拉 + 两处提示词撒谎修掉（2026-11-28）

> 计划里的「第 42 节」；ACCEPTANCE 的第 42 节已被上一轮的声音抽屉显隐占用，故顺延为 43。

### 43.1 改之前

- **「使用原声」默认取哪一路没有界面说法**：同时挂了参考视频（勾了「同时参考原声」）和参考声音时，
  运行期按「视频原声优先」回退到第一条带原声的参考视频；下拉里能手动改，但默认落在哪一路、
  编号怎么算，全靠读代码。
- **多参考视频 + 多参考音频时编号容易错位**：`video:N` / `audio:N` 的 N 是**启用顺序号**，
  没勾原声的视频照样占号（第三个视频的原声是 `video:3`，不是 `video:2`）—— 前后端各写一套，
  很容易分叉（这轮动手前专门做了三层核对，见 43.3）。
- **生成声音模式下根本没有这个控件**：`renderSourceAudioPart` 在 `effectiveMode !== AUDIO_MODE_SOURCE`
  时直接 return；生成声音模式的分段组装里也不挂 `sourceAudioBox`。用户没法表达「这一镜主要参考哪一路」。
- **状态层在生成声音模式下压根不解析这个字段**：`resolve_source_audio` 只在 `AUDIO_MODE_SOURCE` 下调用，
  生成模式把 `source_audio_*` 全部清空 —— 就算状态里写了 `audio:2` 也毫无作用（实测六种选择全空）。
- **生成声音模式下提示词会撒谎**：用户在「参考声音」逐路把某一档选成 `fully_copy` / `partially_copy`，
  `_collect_references` 无条件采纳；参考视频原声更是恒为 `fully_copy`。于是提示词里会出现**三句**
  「reused as the final audio track of this shot」，任务清单还挂着 `audio reuse` ——
  而运行期在生成模式是整段重新生成的，原信号根本没被复制过。
- **使用原声模式下两路都声称整轨**：目标路是 `audio:1`、用户把 `audio:2` 也设成 `fully_copy` 时，
  两路都声明「原样复用成片音轨」，运行期只取一路 → 第二句是假的。

### 43.2 这一轮做了什么

| # | 改动 | 落点 |
|---|---|---|
| 1 | 「参考来源」下拉在**使用原声**与**生成声音**两种模式下都出现，候选列表完全相同（视频原声在前、独立参考声音在后，与 `<Audio N>` 编号顺序一致） | `web/h3_shot_director.js`（`renderSourceAudioPart`）、`web/h3sd_common.js` |
| 2 | 生成声音模式下选中那一路 = **本镜主参考**（借音色/氛围），D 段那一行只读显示 `reference 🔒 本镜主参考` | `web/h3_shot_director.js`（`renderAudioMarks`） |
| 3 | 生成声音模式下复用两档（`fully_copy` / `partially_copy`）在 D 段**置灰不可选**；下拉显示的是**实际生效**的档位（残留的复用档显示为 `reference`） | 同上 |
| 4 | 使用原声模式下非目标那一路**只读**显示 `reference · 未当音轨`（与视频侧一致），用户改不动 | 同上 |
| 5 | 新增 `sourceAudioSelection()`：用户**显式指定**的那一路，**不回退**（「自动」＝不锁定主参考） | `web/h3sd_common.js` |
| 6 | 生成声音模式下主参考那一路已不可用时也告警（生成模式没有原声轨可回退，只能提示并忽略） | `web/h3sd_common.js`（`audioSourceConflicts`）、`control_desk_prompt.py` |
| 7 | 状态层两种模式**都解析** `source_audio`；生成模式下语义是「主参考」，显式指定但那一路已不在 → 告警并忽略，**不回退到视频优先** | `control_desk_state.py`（`resolve_control_desk_plan`） |
| 8 | 新增 `_apply_generate_audio_retention()`：生成模式下**任何一路都不许声明复用**（视频原声与独立参考声音一视同仁） | `control_desk_state.py` |
| 9 | `_apply_source_audio_retention()` 补齐独立声音侧：目标那一路 `fully_copy`，**其余一律 `reference`**（一个成片只能有一路音轨） | 同上 |
| 10 | 提示词任务清单的 `audio reuse` 改按**保留标记**判定（不再看素材来源）—— 被降成 `reference` 的视频原声不再谎称复用 | `h3_five_mode_core.py`（`build_task_type_prefix`） |

### 43.3 编号口径三层核对（动手前先核过，确认没有分叉）

| 层 | 参考视频侧 | 独立参考声音侧 |
|---|---|---|
| 前端候选 `sourceAudioCandidates` | 启用顺序递增；勾了原声才进候选 | 启用顺序递增 |
| 状态层 `resolve_source_audio` | 带原声视频的启用顺序号 → `[1,3]` | 启用顺序号 → `[1,2]` |
| 运行期键名 | 建图按 `item['slot']` 接 `video_{slot}` → 节点建 `ref_video_audio_{slot}`，没勾原声的不建 audio 键但照样占号 → 运行期解析出 `[1,3]` | 已启用的压紧成 `ref_audio_1..N` → `[1,2]` |

三层完全对齐 → **运行期零改动**（`_select_source_audio` 已经只取一路、共用同一份规则；
生成声音模式下运行期压根不读这个字段；`audio_retentions` 只有提示词层消费）。

### 43.4 两种模式下的「选一条」含义不同

| | 使用原声 | 生成声音 |
|---|---|---|
| 选中的那一路 = 什么 | **成片音轨**（`fully_copy`），一路不多 | **本镜主参考**（借音色/氛围，保留档 `reference`） |
| 其余各路 | 一律降为 `reference` | 保留用户设定 / 角色推导 |
| 运行期取哪一路 | 就取那一路，且**不加载模型音轨** | 没有音轨可取（模型生成）；参考声音只做条件参考 |
| 「自动」的含义 | 视频原声优先 | 不锁定主参考，各路按角色推导；**不回退到视频优先** |
| 选中那一路被删 / 取消勾选 | 回退视频原声优先 + 告警 | 告警并忽略（无处可退） |

### 43.5 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **386 项全过，0 失败** |
| 新增 `tests/check_source_audio_pick.py` | 真浏览器跑 `h3sd_common.js` 里**真实的**候选/选择函数，与后端 `resolve_source_audio` **逐字对齐**（6 种选择 × 2 种模式） |
| 改写 `tests/test_sound_drawer.py` | 生成模式的复用档必须被降级（原先把撒谎写成了期望） |
| 新增 `tests/test_sound_modes.py` 7 项 | 生成模式主参考 / 指定路不可用则忽略 / 主参考只是条件参考 / 生成模式不写 audio reuse / 非目标路降级 / 多视频多音频精准单选 / 建图接线顺序契约 |
| 新增 `tests/test_frontend_contract.py` 1 项 | 生成模式挂同一个下拉、复用两档置灰、共用件导出 `sourceAudioSelection` |
| 前端语法 / 引用 / 未定义名 / DOM | 7 文件通过 / 0 缺失 / 0 未定义 / 4 项 OK |
| 实机副本 | 43 文件逐字节一致 / 23 条路由无 404 / 线上 JS 40 处关键串命中 |

### 43.6 已知取舍

- **生成声音的「主参考」只是提示词层效果**：H3 节点没有「主参考」入参，所有参考音频一起做条件编码 →
  只能靠提示词表达与保留档标注，**没有权重差别**，界面上不承诺成「以它为主、其它都忽略」。
- **生成模式下复用两档用不到**：成片音轨是模型生成的，原信号不会被复制或部分复制，
  所以这两档在生成模式下被收敛成 `reference`、前端置灰。
- **使用原声模式下非目标路不再能逐路设档**：它们一律是 `reference`，让界面跟着后端一致
  （否则用户选完又被静默改掉）。
- **`audio reuse` 的判据从「素材来源」改成「保留标记」**：被降成 `reference` 的视频原声不再宣称复用 ——
  使用原声模式下若目标不是视频原声，任务清单里的 `audio reuse` 会少一个来源，这是修正不是回归。

### 43.7 真机验收（需要用户在 ComfyUI 里点）

1. 同时挂一条参考视频（勾「同时参考原声」）和一路参考声音 → 选「使用原声」→ 下拉里同时列出视频原声与参考声音，默认指向视频原声；成片音轨应当是视频里的声音。
2. 在下拉里手动选那路参考声音 → 成片音轨换成参考声音那条。
3. 切到「生成声音」→ **同一个下拉也在**，列出同样的素材；选一路 → D 段那一行变成 `reference 🔒 本镜主参考`；预览提示词里**没有** `audio reuse`、**没有** `reused as is`。
4. 生成声音模式下把主参考改回「自动」→ D 段所有行恢复可逐路设档。
5. 保存项目 → 重新载入 → 下拉**不是空白**，显示当前选择。
6. 一镜挂 3 个参考视频（其中 2 个勾了原声）+ 2 路独立参考声音 → 「使用原声」下拉里列出 **4 个候选**，手动选哪一路都只对应一条 `<Audio N>`。
7. 同一镜切到「生成声音」→ 同一个下拉还在，选中那一路在 D 段变成 `reference 🔒 本镜主参考`；预览提示词里**没有任何一路**写 `reused as the final audio track`。
8. 一镜挂 3 个参考视频（视频1、视频3 勾原声）+ 2 路参考声音 → 选 `video:3` → 成片音轨是**视频3**里的声音（不是视频1）；换选 `audio:2` → 成片音轨换成第 2 路参考声音。
## 44. 声音与配乐抽屉：官方口径进提示、留空即 N/A、整体排列紧凑（2026-11-28）

### 44.1 改之前

- **官方口径没写进提示**：两个文本框的问号提示是项目自己写的概述（"写 1–4 句：贯穿全片的环境底噪与拟音…"），
  官方原文查不到 —— 1–4 句概括全片环境声/动作物理声/无语言人声、台词与唱歌不重复写、
  配乐 1–3 句且不用抽象情绪词、画内音乐归正文，这些规则都不在界面里。
- **「写 N/A」按钮是多余的**：留空本来就是"不写"，按钮只是把 N/A 三个字母打进文本框。
- **徽标写着「0/4 句」，0 句到底指"没写"还是"写了 N/A"看不出来**。
- **文本框默认 76px 高**（约 5 行），抽屉被撑得很长，两段声音各占一整行。
- **抽屉排列松散**：本镜声音、整体声景、非叙事配乐、参考来源、逐路保留档各占一行，
  参考来源那格还带一条横跨两列的说明条，白白多占一行。
- **同一个「留空」在两段里含义不一致**：整体声景留空 → 内核填兜底环境声句（口径偏离表第 9 条），
  非叙事配乐留空 → N/A。同类控件口径不统一。

### 44.2 这一轮做了什么

| # | 改动 | 落点 |
|---|---|---|
| 1 | 两个文本框的问号提示**写进官方原文**（逐条照抄 `docs/官方提示词规范.md` §5.1 / §5.2），末尾补一行「本项目口径：留空＝输出 N/A」 | `web/h3_shot_director.js`（`soundTextField` 的 hint） |
| 2 | 文本框**默认一行**（`rows: 1` + 去掉 `min-height:76px`），要写长了自己往下拖 | `web/h3_shot_director.js`（CSS + `textArea`） |
| 3 | **取消「写 N/A」按钮**：留空＝这一段输出 N/A | `web/h3_shot_director.js`（`soundTextField`） |
| 4 | 徽标留空时直接显示 **N/A**（不再显示没意义的「0/N 句」）；有内容仍显示「N/N 句」，超限变橙 | 同上 |
| 5 | 内核两处构造器的兜底改成 **N/A**：整体声景留空不再填兜底环境声句 | `h3_five_mode_core.py`（基础模式 / 全参考模式各一处） |
| 6 | 口径偏离表第 9 条同步改写（登记为「未填时写 N/A」） | `docs/官方提示词规范.md` |
| 7 | 抽屉按**两列**重排：第 1 行「本镜声音 + 参考来源」，第 2 行「整体声景 + 非叙事配乐」，第 3 行逐路保留档 | `web/h3_shot_director.js`（`soundGrid.append`） |
| 8 | 参考来源的下拉、说明、告警**收进同一格**（不再有一条说明条横跨两列） | `web/h3_shot_director.js`（`.h3sd-source-audio`） |

### 44.3 排列（生成声音模式）

改之前：

    本镜声音
    整体声景              ← 独占一行（76px 高的框）
    非叙事配乐            ← 独占一行
    [参考来源说明：横跨两列]
    [参考来源下拉]
    参考声音（逐路）

改之后：

    本镜声音            参考声音来源
                        └ 说明 + 告警（同一格内）
    整体声景            非叙事配乐
    参考声音（逐路）

### 44.4 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **388 项全过，0 失败** |
| 新增 `tests/test_sound_drawer.py::test_blank_sound_sections_write_na` | 两段都留空 → 提示词里两段都是 N/A，且不再出现兜底环境声句 |
| 新增 `tests/test_frontend_contract.py::test_sound_sections_are_compact_and_blank_means_na` | 「写 N/A」按钮下线 / 文本框默认一行 / 空时徽标 N/A / 两列排列 / 官方口径进提示 |
| 改写既有断言 | 4 处断言随排列顺序与按钮下线更新 |
| 前端语法 / 引用 / 未定义名 / DOM | 7 文件通过 / 0 缺失 / 0 未定义 / 4 项 OK |
| 实机副本 | 43 文件逐字节一致 / 23 条路由无 404 / 线上 JS 44 处关键串命中 |

### 44.5 已知取舍

- **整体声景留空不再有兜底环境声句**：原来留空会由内核填 `Generate natural and accurate ambient and action sounds that match the visuals; do not add unspecified dialogue.`，
  现在留空＝N/A（与配乐段一致）。这是口径偏离表第 9 条的改写：段不留空，也不替用户猜「这一镜要有环境声」。
  **要环境声就自己写 1–4 句。**
- **官方原文与项目口径在提示里同时给出**：官方说整体声景「只有用户明确要求全片完全静音时才写 N/A」，
  本项目改成「用户不写＝这一段不描述」，提示里两句都在，不含糊。
- **N/A 不等于静音**：N/A 只表示「这一段不描述」，画内声仍由分镜提示词正文决定；只有静音镜头才是真的不出音轨。

### 44.6 真机验收（需要用户在 ComfyUI 里点）

1. 打开「声音与配乐」抽屉 → 整体声景与非叙事配乐各是**一行高**的框，右上角徽标显示 `N/A`。
2. 点问号 → 弹出的提示里能看到**官方原文**（1–4 句 / 1–3 句那两条）与「本项目口径：留空＝输出 N/A」。
3. 框里**没有**「写 N/A」按钮了。
4. 整体声景写一句 → 徽标变 `1/4 句`；写五句 → 徽标变 `5/4 句` 并变橙。
5. 布局：本镜声音与参考来源同一行；整体声景与非叙事配乐同一行；逐路参考声音独占一行。
6. 清空两段 → 预览本镜最终提示词，`overall_soundscape:` 与 `non_diegetic_music:` 两段都是 `N/A`。
7. 切到「使用原声」→ 两段文本框消失，参考来源那格只剩下拉 + 一行说明。
8. 切到「静音」→ 只剩本镜声音 + 一行说明。

## 45. 「禁止出现的内容」→「其他设定」：改名 + 挪位 + 禁止项不预填 + 反向提示词警告（2026-11-28）

### 45.1 改之前

- **抽屉标题只说了里面两样东西中的一样**：标题叫「禁止出现的内容」，但这一格装的是
  「禁止项」＋「额外导演要求」两样，第二样跟"禁止"没关系。
- **位置不趁手**：它在「创作方式与宫格（高级）」**上面**、「最终提示词」下面，中间隔着一个
  不相干的抽屉——改完设定想直接对答案，得先滚过一个无关抽屉。
- **「禁止项」是预填的**：框里躺着一串「人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、
  字幕和水印」。用户从没写过这些字，是界面替他填的；而这一栏会**整句**拼进提示词的
  「稳定性约束」段，等于替用户写了约束，还真的发给了模型。
- **反向提示词的坑没写在哪**：H3 没有独立的反向提示词通道，「不要出现 X」会变成模型要照着
  画的内容——污染模型对画面的理解，甚至与预期完全相反（模型反而把 X 画出来）。这件事
  之前既不在框里也不在帮助里。

### 45.2 这一轮做了什么

| # | 改动 | 落点 |
|---|---|---|
| 1 | 抽屉改名**「其他设定」**（它本来就装着禁止项 + 额外导演要求两样） | `web/h3_shot_director.js`（summary） |
| 2 | 位置挪到**「最终提示词」正上方**：中栏顺序＝镜头设定 → 本镜声音 → 创作方式与宫格（高级）→ 其他设定 → 最终提示词 | 同上（`editor.append` 顺序） |
| 3 | 「禁止项」输入框**不再预填**：前端 `defaultShot().negative` 与后端 `_DEFAULT_NEGATIVE` 都是空串 | `web/h3sd_common.js` / `control_desk_state.py` |
| 4 | 老版本替用户预填过的默认串一律按「未填」处理（前后端各一份清单） | `h3sd_common.js`（`normaliseNegative`）/ `control_desk_state.py`（`_negative` → `is_legacy_negative`） |
| 5 | 反向提示词的警告写进**输入框自己的备注**（控件正下方那行小字），不另开一块说明 | `web/h3_shot_director.js`（`NEGATIVE_NOTE` + `.h3sd-field-note`） |
| 6 | 导出工作流模板里的 `constraints` 默认值同步留空 | `control_desk_workflow_export.py` |

### 45.3 备注原文

> 这一栏会整句拼进提示词的「稳定性约束」段（MiniMax H3 没有独立的反向提示词框）。
> 写成「不要出现 X」这类反向描述，可能污染模型对画面的理解，甚至与预期相反——模型反而把 X 画出来。
> 建议改成正向、看得见的约束，例如「画面中只有一个人」「五官与首帧一致」「全片保持同一光线方向」。

### 45.4 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **394 项全过，0 失败**（系统 Python 与便携 Python 各跑一遍） |
| 新增 | `tests/test_other_settings_drawer.py`：改名 / 位置 / 不预填 / 老串按未填 / 警告在备注里，共 6 项 |
| 前端语法体检 | `python tests/check_js_syntax.py` → 7 个前端文件全过 |
| 实机前端 | `GET /extensions/h3_shot_director/h3_shot_director.js` → 命中「其他设定」「NEGATIVE_NOTE」「editor.append(soundDrawer, styleDrawer, otherDrawer)」；旧名「禁止出现的内容」**0 处** |
| 实机后端 | 重启后端后：`default_control_desk_state()["shots"][0]["negative"] == ""`；老默认串 → `""`；用户自写内容原样保留 |
| 安装副本 | 4 个改动文件已同步到实机副本，逐字节一致 |

### 45.5 已知取舍

- **抽屉键仍是 `negative`**：它只是开合状态的存储键，不出现在界面上；改名会让用户已经记住的
  开合状态失效，所以沿用旧键。
- **参考工作流节点的默认值没动**：`h3_five_mode_nodes.py` 里「④ 禁止出现｜建议保留」是参考
  工作流自己的节点与口径，不属于本工作台的「禁止项」输入框；工作台运行时注入的是本镜实际
  填的内容。工作台导出的工作流模板则已同步留空。
- **老项目里用户自己写过与老默认串一字不差的内容会被清掉**：与 `is_legacy_negative` 既有
  口径一致（那串字本来就是界面替用户填的）。

### 45.6 真机验收（需要用户在 ComfyUI 里点）

1. 刷新工作台 → 中栏自上而下：镜头设定 / 本镜声音 / 创作方式与宫格（高级）/ **其他设定** / 最终提示词。
2. 展开「其他设定」→ 标题是「其他设定」，里面两格：「禁止项」「额外导演要求」。
3. 「禁止项」框**是空的**（只有灰色占位提示），框正下方那行小字就是 45.3 的警告。
4. 填一句自己写的禁止项 → 预览本镜最终提示词，「稳定性约束」段里出现的是你填的那句。
## 46. 第 46 节：创作方式收敛 + 台词与画面文字整合 + 视觉保留四档（2026-11-28）

### 46.1 这一轮为什么做

两件事叠在一起：

1. **「创作方式」那三档本来就不是官方参数。** 逐条查过源码与官方文档之后确认：
   工作台里 `natural` 与 `timeline` 两种档产出的提示词**逐字节相同**（只是同一条时间轴管线的两个入口）；
   真正会改变结果的只有 `passthrough`，而它是**破坏性**的——它会丢掉段名、指令段、全局提示词、
   禁止项、声景与配乐，等于把用户填的东西默默扔掉。
2. **「H3台词与声音导演」是一个独立节点，它的设定在工作台里无处可填。**
   台词、说话人、演唱、跨切镜延续、画面里的可见文字，官方都有明确写法，
   但工作台此前完全没有入口。

### 46.2 「创作方式」的处理：删掉下拉，只留时间轴

| 项 | 结论 | 落点 |
|---|---|---|
| 三档是不是官方参数 | **不是**（官方只有基础模式与全参考模式两套语法） | `docs/官方提示词规范.md` |
| 工作台内 `natural` vs `timeline` | 产出的提示词**逐字节相同** | — |
| `passthrough` | 唯一真起作用的档，且**破坏性**（丢段名/指令段/全局提示词/禁止项/声景/配乐） | `control_desk_prompt.py` |
| 工作台界面 | **删除「创作方式」下拉**，只保留时间轴模式 | `web/h3sd_common.js`（删 `INPUT_STYLES`）、`control_desk_prompt.py`（`WORKBENCH_INPUT_MODE = "时间轴分镜"`） |
| 画布节点三档 | **保持原样**（内核分支顺序不动），只给 `input_mode` 补 tooltip | `h3_five_mode_nodes.py` |
| 形态怎么决定 | 由**分行提示词的行数**涌现：1 行＝单段描述，N 行＝时间轴分行 | `control_desk_prompt.py` |

- 老项目里 `input_style` **仍留在状态里**（导演包往返、老包兼容要用），只是界面不再消费它。
- 老项目里已经是 `passthrough` 的，本轮**弹一次**告警说明它会丢哪些东西；
  点「知道了」写 `input_style_ack`，之后不再打扰。

### 46.3 台词与画面文字：新抽屉（位置＝分镜提示词之后）

| 格 | 内容 | 落点 |
|---|---|---|
| 说话人 | 绑本镜主体（可多个）；没有参考包时用主体名 | `control_desk_dialogue.resolve_speaker_registry()` |
| 台词类型 | 对白 / 旁白 / 歌词（官方三类） | `DIALOGUE_KINDS` |
| 语言 | 官方语言标签（`[Chinese]` / `[English]` …） | `DIALOGUE_LANGUAGES` |
| 声音风格 | 官方短语（calm / clear / youthful …） | `DIALOGUE_VOICE_PHRASES` |
| 情绪 | 官方短语 | `DIALOGUE_EMOTION_PHRASES` |
| 口音 | 官方短语（standard Mandarin accent …） | `DIALOGUE_ACCENT_PHRASES` |
| 口型与声音优先级 | 项目口径四档 | `core.LIP_SYNC_PRIORITIES` |
| 台词行 | 逐行：起始秒 / 结束秒 / 台词原文 | `shot.dialogue.speakers[].lines[]` |
| 画面可见文字 | 逐行：起始秒 / 结束秒 / 文字原文 | `shot.visible_text[]` |

**说话人编号 `(S1)` 由系统按真实发声顺序一次分配、全片复用**，界面**不提供** S1/S2 输入框；
预览区给一张**只读**编号表供用户核对（`preview_shot_prompt()["speaker_table"]`）。
内联的 `@主体 台词: …` 快捷式与这个抽屉**共用同一份 registry**，两边编号不会打架。

### 46.4 官方句式对照（本机冒烟实测产出）

| 场景 | 实际产出 |
|---|---|
| 主体发声 | `女主角 (S1) in a calm clear youthful female voice with a standard Mandarin accent says: <d>[Chinese] 你终于来了.</d>` |
| 跨切镜（起点段尾） | 段尾追加 `<scenetrans>` |
| 跨切镜（后续段首） | `<scenetrans> The voice continues seamlessly across the cut.` |
| 同一人下一镜 | `in the same voice`（不再重复描述音色） |
| 画面可见文字 | `A red neon sign above the doorway reading "营业中"`（英文双引号包住，原样不译） |
| 被本镜结尾截断 | 句末写 `<cutoff>`（台词结束秒 ≥ 本镜时长时） |

- `<d>` 里**只放语言标签 + 用户原文**，语言标签后留一个空格。
- 标点统一到官方基础写法（句末 `.` / `?` / `!`，去波浪号、项目符号、重复装饰标点），
  但**句子内容逐字保留**。
- 台词 / 可见文字 / 延续短语共用一条「按时间落段」管线
  （`_build_shot_entries` → `_apply_body_items` → `_render_shot_entries`），基础模式与 Ref2VA 共用。

### 46.5 视觉保留四档：新抽屉（位置＝声音与配乐**上方**）

| 项 | 落点 |
|---|---|
| 抽屉位置 | `editor.append(visualDrawer, soundDrawer, styleDrawer, otherDrawer)` —— 视觉保留紧贴在声音与配乐上面 |
| UI 样式 | 复用声音抽屉 D 段的样式类（`h3sd-audio-marks` / `h3sd-audio-mark-row` / `h3sd-audio-token` / `h3sd-audio-role` / `h3sd-audio-lock`），两处视觉完全一致 |
| 四档 | `fully_preserved` / `partially_preserved` / `attribute_transfer` / `weak_reference`（`VISUAL_RETENTION_MARKERS`） |
| 说明句跟随 | `VISUAL_RETENTION_DETAILS`：改了档位，说明句跟着换，不再自相矛盾 |
| 存储键 | 按 **pool_id** 存（`shot.visual_markers[pool_id]`），不按序号——避免重犯 `audio_markers` 序号错位那个坑 |
| 主体自带优先 | 绑给主体的图**由主体行决定**，图行锁住并写明 |

### 46.6 前几轮的遗留项，本轮清掉哪些

| 遗留项 | 状态 |
|---|---|
| ② 对白·演唱语法（`(S1,S2)`、`[English]`） | **已做**（§46.3 / §46.4） |
| ④ 画面可见文字（英文双引号） | **已做**（§46.4） |
| 跨切镜延续四短语控件 | **已做**（台词抽屉里的「跨切镜延续」下拉，四个官方短语） |
| `<cutoff>` / `<scenetrans>` | **按官方恢复**（此前判定为「自造标签，永不恢复」，本轮查官方原文后推翻：官方 §5.4 有 `<cutoff>`，`ref` §6.4 有 `<scenetrans>`） |
| ① 画内声音事件（时间轴带时间戳） | **本轮不做**，仍是遗留项 |
| 原声多轨混音 | **本轮不做**，仍是遗留项 |
| 画面风格设定 | 用户 2026-11-28 决定取消，登记为遗留项（`STYLE_WORDS` 与 `official_vocab_payload()["style"]` 本轮未动） |

### 46.7 自动化证据

| 项 | 结果 |
|---|---|
| 全量测试 | `python tests/run_tests.py` → **437 项全过，0 失败** |
| 新增测试 | `tests/test_dialogue.py` 24 项、`tests/test_visual_retention.py` 13 项、`tests/test_director_pack.py` 新增 8 项 |
| 扩写测试 | `tests/test_drawer_state.py`（七→九个抽屉）、`tests/test_other_settings_drawer.py`（抽屉顺序断言） |
| 前端语法体检 | `python tests/check_js_syntax.py` → 7 个前端文件全过 |
| 跨模块引用 | `python tests/check_js_imports.py` → 0 处缺失 |
| 未定义名扫描 | `python tests/check_undefined_names.py` → 0 处 |
| DOM 面板契约 | `python tests/check_dom_panel.py` → 全过 |
| 台词端到端冒烟 | 基础模式两镜 → 第 1 镜 `女主角 (S1) in a calm clear youthful female voice with a standard Mandarin accent says: <d>[Chinese] 你终于来了.</d> <scenetrans>`；第 2 镜同 `(S1)` 且为 `in the same voice` |
| Git 回溯点 | 提交 `a033164` ＋ 标签 `rollback-before-shot-prompt-refactor` ＋ 分支 `feature/shot-prompt-refactor`（改造前基线，可随时回滚） |

### 46.8 导演包同步（本轮第 8 步）

| 项 | 做法 |
|---|---|
| `group.json` 新增 | `dialogue` / `visible_text` / `visual_markers`；`subjects[].retention`（**非空才写**，空＝按类目自动推导） |
| 说话人怎么出行 | `speakers[].subject` 存**主体名**（编号是逐镜算的，跨机可能对不上，名字才稳定）；导入端按名字认回本机主体，找不到 → 清空主体、保留名字，并在导入报告里记一条 |
| 视觉保留的键 | `visual_markers` 用**包内素材编号**（与 `references[].material` 同一套 id），随 `material_map` 翻译到本机 |
| 保留标记取值 | 统一走 `h3_official_vocab.normalise_retention_marker()`（单一真源），非法值清空 |
| 校验器 | 两份 `validate_pack.py` **逐字节一致**；新增 `_check_dialogue` / `_check_visible_text` / `_check_visual_markers`；词表**按路径加载** `h3_official_vocab.py`（不抄第二份字面量），加载不到就跳过相关检查并记 INFO |
| SKILL 与文档 | `SKILL.md` 与 `docs/导演包制作.md` 的字段表**逐字一致**；SKILL 新增硬约束「台词与画面文字的时间必须落在本镜时长内」 |
| 时间越界 | 导入端**报错中止**（与既有「越界要报错，不能被悄悄改成合法值」一致）；校验器同样判 ERROR |
| 老包兼容 | 老包没有这三个字段 → 导入后台词关闭、说话人空、可见文字空、视觉保留空，**零迁移报错** |

两份校验器 SHA256：`8C2BE25EB52B890D62078DF215A88BEC34B263F956B772CBCF67AFB7AF94EF8C`

### 46.9 已知取舍

1. **口型与声音优先级不写进提示词正文**：官方正文里没有「口型优先级」这一条指令句，
   所以它只作为本镜台词的设定保存、并随导演包传递 —— 提示词里只出现官方认的那几句。
2. **没有参考包时，说话人身份短语用主体名**（没有 `<Subject N>` 可用），
   因此中文主体名会触发「正文全英文」的**非阻断**告警 —— 与既有主体名行为一致。
3. **界面不提供 S1/S2 编号输入**（官方明文禁止自行编号），只在预览里给一张只读编号表；
   内联的 `@主体 台词:` 快捷式与抽屉共用同一份 registry，两边编号不会打架。
4. **`.minimax/` 被 gitignore**：`SKILL.md` 与 skill 侧那份校验器**不在 Git 提交里**（只在本机磁盘上），
   但 `tests/test_skill_pack_validator.py` 仍从磁盘读取并比对两份校验器。

### 46.10 真机验收（需要用户在 ComfyUI 里点，本机无 ComfyUI 环境）

1. 刷新工作台 → 中栏里**看不到**「创作方式」下拉；「宫格（高级）」抽屉还在（原来叫「创作方式与宫格（高级）」）。
2. 「分镜提示词」下面紧跟着「**台词与画面文字**」抽屉。
3. 「声音与配乐」**上面**紧挨着「**视觉保留**」抽屉。
4. 台词抽屉 → 启用本镜台词 → 加说话人（绑主体）→ 写一句台词 → 预览里出现 `<d>[Chinese] …</d>` 与 `(S1)`。
5. 同一个说话人在第二镜 → 编号仍是 `(S1)`，音色写 `in the same voice`。
6. 台词跨切镜 → 两段连接点都标 `<scenetrans>`，后续段首出现延续短语。
7. 台词结束秒＝本镜时长 → 句末出现 `<cutoff>`。
8. 画面可见文字 → 正文里出现 `A red neon sign above the doorway reading "营业中"`。
9. 预览底部出现**只读**说话人编号表。
10. 视觉保留抽屉改档 → 保留句的英文说明跟着换（不再自相矛盾）。
11. 老项目（`input_style = passthrough`）首次打开 → 弹一次告警；点「知道了」后不再出现。
12. 导出导演包 → 用校验器过一遍 → 在另一台机器导入 → 台词、可见文字、视觉保留都还在。

## 47. 第 47 节：工作台界面异常修复（拼错一个函数名，把整个中栏从中间截断）

### 47.1 现象

用户实机截图：中栏在「分镜提示词」之后**整片空掉** —— 「台词与画面文字」「镜头设定」
「视觉保留」「声音与配乐」「宫格（高级）」「其他设定」「最终提示词」七个抽屉一个都没有；
右栏「逐镜参数与运行计划」却好好的。

第一眼看着像「布局坏了」，其实是**渲染到一半被打断**。

### 47.2 真因：只错了一个字母

`web/h3_shot_director.js` 第 2940 行把

```js
shotDurationSeconds(current, state.globals)      // 正确的函数（已 import）
```

写成了

```js
dialogueDurationSeconds(current, state.globals)  // 全项目没有定义、也没有 import
```

`renderEditor()` 是**一次性搭好整个中栏**的函数：从上往下依次 append 模式栏 → 全局提示词 →
主体清单 → 分镜提示词 → **台词与画面文字** → 镜头设定 → 声音与配乐 → … → 最终提示词。
第 2940 行正好在「台词与画面文字」抽屉的开头，于是 `ReferenceError` 在那里抛出，
**后面所有的 append 都没执行** —— 于是中栏只剩下第 2940 行之前的那半截。

右栏没事，是因为右栏是另一个函数（`renderInspector`）搭的。

### 47.3 修法

一行改动：`dialogueDurationSeconds` → `shotDurationSeconds`（后者本来就在 import 列表里）。

### 47.4 为什么五道门全都没拦住

| 门 | 为什么没抓到 |
|---|---|
| `tests/check_js_syntax.py` | 只查语法；`dialogueDurationSeconds(` 是完全合法的调用语法 |
| `tests/check_js_imports.py` | 只核对「从别的模块 import 的名字对方有没有导出」，管不到「压根没 import」 |
| `tests/check_undefined_names.py` | 用 `symtable` 扫 **Python**，JS 一直没有等价物 |
| `tests/run_tests.py` | 纯逻辑单测，不跑浏览器 |
| 装机副本逐字节核对 | 两边**都是**错的，一致性当然通过 |
| 后端冒烟 | 台词是后端算的，前端拼错名字它照样通过 |

### 47.5 补上的守门

新增 `tests/check_js_undefined.py`，并进 `tests/run_tests.py`（现在 **439 项**）：

1. 把注释、字符串、模板字符串、**正则字面量**的内容抹掉，只留结构；
2. 收集「文件里任何地方以绑定形式出现过」的名字：import 绑定、函数/类声明、
   `const/let/var` 赋值、函数形参、catch 形参；
3. 收集「**自由调用**位置」的名字：标识符紧跟左括号，且前面不是 `.`；
   对象方法简写（`{ foo() { }`）与成员调用（`a.foo()`）不算；
4. 自由调用的名字既不在绑定集里、也不是 JS 内建/浏览器全局 → 报出来。

**反向验证（必须能抓到才算数）**：把 bug 放回一份临时副本再扫一遍 →

```
[FAIL] 前端 JS 里有 1 处「用了但没定义」的名字：
   h3_shot_director.js: 调用了但从没定义的名字：dialogueDurationSeconds
exit=1
```

这个「把 bug 放回去再验一遍」也固化成了测试项（`test_the_guard_really_catches_a_typo`），
防止守门自己以后失效。

### 47.6 真机复验（真浏览器实测，不是推演）

用真浏览器打开 `http://127.0.0.1:8188`，加载 `H3_镜导台.json` 工作流，点开工作台：

| 查 | 结果 |
|---|---|
| 中栏抽屉 | 七个全在：台词与画面文字 / 镜头设定 / 视觉保留 / 声音与配乐 / 宫格（高级）/ 其他设定 / 最终提示词 ✅ |
| 抽屉顺序 | 视觉保留紧贴在**声音与配乐上面** ✅ |
| 台词抽屉字段 | 本镜台词 / 台词语言 / 口型与声音优先级 / 跨切镜延续 / 说话人 / 画面可见文字 ✅ |
| 预览按钮 | 能点，弹的是业务提示（「镜头1选择了续镜，但它是第一个镜头，没有可以承接的上一镜」），不是报错 ✅ |
| 控制台 | **零** H3 报错（只剩 ComfyUI 自身与 TE_MAN / rgthree / crystools 的既有噪音）✅ |

### 47.7 这一轮的改动

| 文件 | 改动 |
|---|---|
| `web/h3_shot_director.js` | **1 行**：`dialogueDurationSeconds` → `shotDurationSeconds` |
| `tests/check_js_undefined.py`（新） | JS「用了但没定义」扫描器（独立脚本） |
| `tests/test_js_undefined.py`（新） | 把它并进全量测试，并自带「把 bug 放回去」的反向验证 |

### 47.8 留个记号

「语法检查 + 单测 + 装机一致」这三样**都不等于界面没坏**。
真正兜住这次事故的是两件事：真浏览器点一遍，以及「JS 里不许出现未定义的名字」这条硬门。
## 48. 第 48 节：台词与画面文字内联块（2026-11-28）

### 48.1 用户需求（原话）

> 台词与画面文字的设定和我想象的有出入。……台词与画面文字功能穿插到提示词文本框中，
> 例如输入提示词：主体1对主体2说：。「说：」后面可以通过按钮插入台词，在输入框中以整块
> 显示台词内容，并且点击这个块可以设置这个台词的参数。画面文字同理。例如：主体1从信封中
> 拿出信纸，信纸上写着：。「写着：」后面增加文字块。

### 48.2 拍板的口径

| 编号 | 决定 | 落地形态 |
|---|---|---|
| D1 | **就地替换**，不另起一行 | 用户写的引导语（如「主体1对主体2说：」）原样保留，块的位置就地换成官方句式 |
| D2 | **独立的台词抽屉整个取消** | 台词参数进内联块的属性浮层 |
| D3 | 框内尽量简洁 | 只显示台词原文，靠底色区分，不显示标记 |
| D4 | 「声音与配乐」改名 | 改叫**「背景声与配乐」**，只管背景声；抽屉键名仍是 `sound`（老项目开合状态不失效） |
| D5 | 参考音频设置进台词属性 | 台词块的「音色来源」字段 |

### 48.3 块长什么样

正文里用**透明定界符**圈住一块内容：

```
主角对镜头说：«台词:d1»你终于来了。«/台词»«文字:v1»见字如面。«/文字»
```

- 定界符 `«台词:d1»` / `«/台词»`（画面文字是 `«文字:v1»` / `«/文字»`）是**内部标记**：
  镜像层把它们画成 `color:transparent`（占宽但看不见），正文内容画成 chip（底色 + 圆角 + 下划线）；
- 定界符用**不可见字符区间**（\ue000 / \ue001）在编译时替换成占位符，避免和用户正文里的
  任何字符撞车；
- 镜像层与 textarea 渲染**完全相同的字符**（只改颜色，不改字宽），否则光标会错位；
- 复制出去自动剥掉定界符（实测见 48.6）。

### 48.4 后端两条路并存

| 来源 | 编译方式 | 说明 |
|---|---|---|
| **内联块**（新） | **就地替换**：占位符 → 官方句式 | 位置由正文决定，用户引导语不动 |
| 旧抽屉台词/画面文字（老项目） | 按时间**追加** | 老项目零改动，继续能用 |

分组键带占位符：同一时刻的多个块各成一组（否则只替换一个占位符、另一个块会丢失）。
快捷句（`@人物说：` / `旁白：`）若捕获行里已经有 `<d>`（即内联块编译出的官方句），
原样保留、不二次包裹。

### 48.5 音色来源：官方三处写法

台词块新增「音色来源」：人工描述（声线／情绪），或**复用某一路参考声音**。
选参考声音时，官方要求在**三处同时写明**这一路，实测编译产物（三处齐全）：

```
subject_definitions: <Audio 1> is the timbre_test, referenced as 主角声线.
retention_analysis: <Audio 1>: reference - use the timbre as a condition only; do not copy the original recording.
detailed_description: ... in the reference timbre of <Audio 1> with a standard Mandarin accent says: <d>[Chinese] 你终于来了.</d>
```

无人工声线时用项目简写 `in the reference timbre of <Audio N>`。

**互斥**：同一路音频不能既整轨复刻又当音色（官方 §4.2 一个标签一个保留标记）。
界面提示 + 后端以 `fully_copy` 优先：

```
浮层提示：<Audio 1> 已经是本镜的原声轨，不能再当音色来源：官方规定同一路音频只能有一种保留关系。
          换一路参考声音，或把「本镜声音」改成「生成声音」。
编译结果：retention_analysis: <Audio 1>: fully_copy - reuse the original signal as the final soundtrack.
          正文里的音色引用消失（不同时写两种保留关系）。
```

### 48.6 真机验收（真浏览器实测，10 条）

环境：`http://127.0.0.1:8188` 实机，项目「第48节验收」，镜1 多参模式。

| # | 查 | 实测结果 |
|---|---|---|
| 1 | 「＋台词」按钮 | 插入后输入框＝`«台词:d1»«/台词»`，chip 数 1，定界符 2 ✅ |
| 2 | 光标位置 | 插入后 caret=7（正好落在开定界符之后），可以直接接着打字 ✅ |
| 3 | 「＋画面文字」按钮 | 输入框＝`«台词:d1»你终于来了。«/台词»«文字:v1»见字如面。«/文字»` ✅ |
| 4 | chip 渲染 | class 分别是 `h3sd-block-chip h3sd-block-dialogue` / `h3sd-block-chip h3sd-block-visible_text` ✅ |
| 5 | 点块弹浮层 | 字段齐：说话人／名称／类型／语言／声线／情绪／口音／音色来源／口型与声音优先级／跨切镜延续／起始秒／结束秒 ✅ |
| 6 | 浮层回写 | 名称填「主角」→ `inline_blocks[0].speaker_name="主角"` ✅ |
| 7 | **就地替换（D1）** | 正文 `主角对镜头说：«台词:d1»…` → 编译产物 `主角对镜头说：The 主角 (S1) … says: <d>[Chinese] 你终于来了.</d>`，引导语原样保留 ✅ |
| 8 | 可见文字就地替换 | 编译产物 `The visible text reads "见字如面。"` ✅ |
| 9 | 复制剥离定界符 | 复制探针读到的剪贴板内容＝`主角对镜头说：你终于来了。见字如面。`（无定界符）✅ |
| 10 | 抽屉改名 | 抽屉清单＝镜头设定／视觉保留／**背景声与配乐**／宫格（高级）／其他设定／最终提示词／分镜参数／全局参数 —— 共 8 个，**没有「台词与画面文字」** ✅ |

补充实测：音色来源下拉在挂了参考声音后出现候选 `@timbre_test | <Audio 1> · …`；
选中后 `timbre_audio="@timbre_test"` 回写 ✅。控制台 21 条噪音**全部来自 ComfyUI 核心 /
TE_MAN / rgthree**，H3SD 零报错 ✅。

### 48.7 排障记号：「＋台词」点不动，其实是模态框挡住了

上一轮排查「点「＋台词」没反应」时，静态检查与无头浏览器自测**全都通过**，
真实面板里却是纹丝不动。当时怀疑过焦点、`current` 引用、按钮命中元素……都没查对。

真因：**「有未保存的修改」模态框盖在按钮上面**，点击全被它拦走。
Browser 工具第一次点按钮时的报错写得清清楚楚：

```
NotActionable: … was not actionable within 5000 ms: another element
(div.h3sd-modal "有未保存的修改 …") covers its center and would receive the click.
```

关掉模态框（点「取消」）之后，同一个按钮**一次就成**：文本框里立刻出现定界符、chip 出现、
状态落进 `ui_state`。

**教训**：界面「点了没反应」时，先看**点击到底落在了谁身上**（有覆盖元素时 Browser 会直接
点名），再怀疑代码。

### 48.8 这一轮的改动

| 文件 | 改动 |
|---|---|
| `control_desk_dialogue.py` | 内联块扫描／编译（占位符）、`merge_dialogue_blocks`、占位符 4 位补零 |
| `control_desk_state.py` | `shot.inline_blocks` 字段 + 值域清洗（绝不报错） |
| `control_desk_prompt.py` | `prompt_rows` 改用带占位符那份 |
| `h3_five_mode_core.py` | 就地替换、可见文字就地替换、音色三处写法、快捷句防吞 |
| `control_desk_director_pack.py` | 导演包导出／导入 `inline_blocks` |
| `tools/validate_pack.py` | 校验器补 `inline_blocks` 检查 |
| `web/h3sd_common.js` | 扫描／镜像渲染（chip）／复制剥离／插入／点击命中 |
| `web/h3_shot_director.js` | 「＋台词」「＋画面文字」按钮 + 参数浮层 + 删台词抽屉 + 声音抽屉改名 |
| `tests/test_inline_blocks.py`（新） | 21 项 |
| `tests/check_inline_blocks_ui.py`（新） | 真浏览器自测 6 项 |

### 48.9 自动化与守门

```
python tests\run_tests.py                # 460 项全过、0 失败
python tests\check_js_syntax.py          # 7 文件全过
python tests\check_js_undefined.py       # 0 处
python tests\check_js_imports.py         # 0 处
python tests\check_undefined_names.py    # 169 文件 0 处
python tests\check_inline_blocks_ui.py   # 6 项全过（Edge 无头真浏览器）
python .trash\sync_install.py            # 装机副本逐字节一致
python tools\verify_install.py           # 119 项全过
```

### 48.10 遗留（明确未做）

- 老项目的旧抽屉数据**只保留只读编译**，不自动迁移成内联块；
- 「把旧台词一键转成内联块」的入口**未实现**；
- 本轮**未推远端**（推送属对外发布动作，需单独确认）。
### 48.11 补记：定界符改零宽 + 空块看得见

用户实机截图指出两处：

1. 台词／画面文字的**前后有黑色空白**；
2. **新插入的块在框内看不到**（就是一段黑区），没法准确定位块的位置去设参数。

#### 48.11.1 真因

定界符原本是 «台词:d1» / «/台词» 这种**可见写法**，镜像层把它画成透明 ——
透明，但不等于零宽：每个块前面空 7 个字宽，后面空 5 个字宽，就是截图里那两段黑空白。
空块更糟：内容是空的，chip 没有任何字符，整块只剩定界符的透明占位 —— 什么都看不见。

#### 48.11.2 改法：零宽编码 + 可见占位符

| | 改前 | 改后 |
|---|---|---|
| 定界符 | «台词:d1»（7 字，可见但透明） | 5 个**零宽字符**（ZWSP／WJ／ZWNJ／ZWNBSP 组成，一个像素都不占） |
| 空块 | 什么也不画（只剩透明占位） | 块里放一个可见占位符「□」，点进去打字就自动消失 |
| 旧项目 | — | 旧写法照样认；载入时自动迁到零宽写法 |

零宽编码（前后端**逐字一致**）：每个定界符 5 个字符 —— 头一个是固定魔数（WJ），
后四个是载荷（每字符 2 bit，大端）。载荷 0＝闭定界符；1..127＝台词块开定界符
（序号＝载荷）；128..255＝画面文字块开定界符（序号＝载荷-128）。

**零宽字符能不能承载光标**：真浏览器实测（Edge 无头 + 实机面板）——
零宽串的渲染宽度实测 **0 px**；点击块内容首字，光标精确落在开定界符之后（块内），
打出的字正好进块里。

#### 48.11.3 实测

| 查 | 结果 |
|---|---|
| 块前空隙（引导语 → 第一个 chip） | **0 px**（改前是 7 个字宽） |
| 块与块之间（画面文字块 → 下一个空块） | **0 px** |
| 空块 | chip 宽 8.5 px，内容是「□」，点它弹参数浮层 ✅ |
| 空块里打字 | 占位符自动消失，chip 变成「我在这儿。」✅ |
| 复制 | 主角对镜头说：你终于来了。见字如面。我在这儿。（定界符与占位符都剥掉）✅ |
| 编译 | 零宽标记完整走通后端：主角对镜头说：The 主角 (S1) … says: <d>[Chinese] 你终于来了.</d> ✅ |
| 旧格式 | 旧写法照样扫描、照样编译（老项目零改动）✅ |
| 新旧格式编译结果 | 逐字相同 ✅ |

#### 48.11.4 顺带修的两件事

- **空块补占位符**：载入时、用户把块清空时，空块都会补上「□」（空块也要看得见、点得到）；
- **删除块**：参数浮层加了「删除这个块」；空块里按退格＝删掉整块
  （零宽定界符没法用手选中，留着这个入口才删得掉）。

#### 48.11.5 这一轮的改动

| 文件 | 改动 |
|---|---|
| `web/h3sd_common.js` | 零宽编码（扫描／迁移／剥离）、占位符整理（打字时消掉、清空时补回）、空块整块删除 |
| `web/h3_shot_director.js` | 参数浮层加「删除这个块」 |
| `control_desk_dialogue.py` | 零宽编码 + 旧格式兼容 + 占位符剥离 |
| `tests/test_inline_blocks.py` | 零宽编码／迁移／占位符／前后端一致（新增 7 项） |
| `tests/check_inline_blocks_ui.py` | 无头真浏览器：零宽实测（前隙 0 px）、空块可见、前后端编码逐字一致 |

#### 48.11.6 守门

```
python tests\run_tests.py                # 467 项全过、0 失败
python tests\check_inline_blocks_ui.py   # 9 项全过（零宽 5 字符、前隙 -1.00 px、空块 14.0 px）
```

### 48.12 补记：空块占位符的两个毛病 + 块不能套块

用户实机反馈：

1. 光标在占位符**前面**开始输入，要输入**第二个**字符占位符才消失；
2. 光标在占位符**后面**开始输入，占位符**永远不会**消失。

#### 48.12.1 真因

原来判断「占位符该不该消失」，靠的是**拿现在的文本和上一次的文本比**，
找出这次改动插在哪儿（diff 的插入点），再看占位符是不是紧挨着插入点。

但 `insertAtCaret`（插入内联块时改值的地方）**没有同步「上一次的文本」** ——
于是第一次改动时，比对的基准还是**插入块之前**的旧文本，插入点算偏了，占位符当然找不着：

| 场景 | 第一次改动时的比对基准 | 结果 |
|---|---|---|
| 占位符前面打字 | 插入块之前的旧文本 | 找不到占位符 → 不删（第二个字才对上基准 → 才删） |
| 占位符后面打字 | 插入块之前的旧文本 | 找不到占位符 → 不删；之后每次比对的文本里占位符已被挪到光标更前面 → 永远删不掉 |

#### 48.12.2 更好的方案：不比 diff，占位符只当「空」的标记

占位符的意义只有一个：**这个块还空着**。用户一动它（打字、粘贴），块里就有真话了，
占位符就该让位 —— 不管它在前面还是后面。

改法：整理正文时**逐块看内容**

- 内容里有占位符、**而且还有别的字** → 把占位符删掉（前面后面都删）；
- 内容里只剩占位符 → 留着（它就是「空」的标记）；
- 内容是空的 → 补一个占位符（空块也要看得见、点得到）。

不再依赖「上一次的文本」，也不依赖插入点 → 上面两种场景一次就修好。
顺带把「上一次的文本」这个变量整个删掉了（少一个会不同步的状态）。

#### 48.12.3 顺带堵上的三个坑

- **块不能套块**：光标在某个块**里面**时点「＋台词」，新块原来会插到块内部 ——
  块套块之后，内层的闭定界符被外层当成自己的，内层块的参数就没人认了。
  现在新块一律落在**那个块后面**。
- **输入法组字时不改值**：组字过程中改 `value` 会把中文输入法打断。
  现在 `isComposing` 期间只更新数据不动文本，等组字结束浏览器再发的那次 input 才整理。
- **空块按退格＝删掉整块**：块里只剩占位符时也算「空块」（退格＝不要这个块了）；
  参数浮层里另有「删除这个块」。

#### 48.12.4 实测（实机面板）

| 场景 | 结果 |
|---|---|
| 光标在占位符**前**打字（打 1 个字） | 占位符立刻消失，块里只剩「你」✅ |
| 光标在占位符**后**打字（打 1 个字） | 占位符立刻消失，块里只剩「好」✅ |
| 块里插新块 | 新块落在原块**后面**，两个独立块（不是套着）✅ |
| 复制 | 定界符与占位符都剥掉 ✅ |
| 编译 | 零宽标记完整走通后端 ✅ |
| 控制台 | 零 H3SD 报错（只剩 ComfyUI 核心自身的既有噪音）✅ |

#### 48.12.5 守门

```
python tests\run_tests.py                # 467 项全过、0 失败
python tests\check_inline_blocks_ui.py   # 全部通过（新增：占位符前后两个场景、防套块）
```

### 48.13 补记：怎么退出块输入 ＋「＋台词」把选中的文字变成台词块

用户实机提了两条：

1. 「开始进行块输入后如何才能退出块输入？」
2. 「点击＋台词按钮可以将选定的已输入文本变成台词」

#### 48.13.1 真因：零宽定界符让「块尾」看不见

块的定界符是**零宽**的（见 48.11）：框里只画底色，不画任何标记。
光标停在块内容末尾时，闭定界符还剩 5 个零宽字符 —— 用方向键得连按 5 次才出得去，
用户会以为「被困在块里」。而「＋台词」原来恒在光标处插一个**空块**，
已经写好的正文没有变成台词块的入口。

#### 48.13.2 退出块输入：四条明确的路

| 方式 | 行为 |
|---|---|
| **Esc** | 光标在块里 → 一次跳到**块外**（闭定界符之后）；不在块里 → 只关 @ 菜单 |
| **→ / ←** | 光标在块内容最右端按 →、最左端按 ←，**一次**跳出块（不用连按 5 次穿零宽定界符） |
| **点块外** | 点别的行、别的框 → 光标自然就在块外 |
| **参数浮层「退出这个块」** | 与「删除这个块」并列：光标移到块外，正文一个字不动 |

另外加了一条**看得见的提示**：光标在块里时，「＋台词／＋画面文字」那一行右边显示
「当前在台词块内 · Esc 退出块输入」；不在块里时这行是空的。
提示行同时兼作操作结果播报：操作完成后闪一下（如「已把选中的文字变成台词块」）。

浮层开着的时候按 Esc **只关浮层**（不挪光标）—— 弹窗的标准做法；
再按一次 Esc 才退出块输入。

#### 48.13.3 ＋台词／＋画面文字：选中文字变成块

两个按钮走**同一套逻辑**（动作与文案完全一致），按光标与选区分四种情形：

| 情形 | 行为 |
|---|---|
| 有选区、选区在**纯正文**里 | 把选中的文字**包成新块**（种类由按钮决定），光标落在块内容末尾 |
| 有选区、选区落在某个**已有块的内容**里 | 把那个块**改成目标种类**（台词块 ⇄ 画面文字块）—— 块不能套块，所以不新建 |
| 有选区、选区**横跨定界符** | 拦下不动手（套块会套出嵌套），提示「选区跨到块里了，不能再套块」 |
| 没有选区 | 在光标处插一个空块（老行为不变） |

块 id 按**正文**分配（正文是真源）：正文里这个种类已用掉的序号、参数表已占用的 id 都要避开，
新块不会跟旧块重号。块种类变了，参数条目也跟着换 id —— 说话人、声线、音色来源不会丢
（起止秒、上下文这类通用字段搬过去，种类专属字段用新种类的默认值）。

#### 48.13.4 实测（实机面板）

| 场景 | 结果 |
|---|---|
| 点块内容 | 提示行显示「当前在台词块内 · Esc 退出块输入」✅ |
| Esc（浮层已关） | 光标从 15 → 23（跳到块外），提示行清空，正文一个字没动 ✅ |
| Esc（浮层开着） | 先关浮层，光标不动 ✅ |
| 块内打字 | 字进块里（「你终于**Z**来了。」）✅ |
| ＋台词（选中「主角对镜头说：」） | 变成台词块，chip 多出「主角对镜头说：」，提示「已把选中的文字变成台词块」✅ |
| 还原 | 正文与改动前逐字相同，chip 回到 3 个 ✅ |
| 参数浮层 | 底部三个按钮：退出这个块／删除这个块／完成 ✅ |

#### 48.13.5 守门

```
python tests\run_tests.py                # 467 项全过、0 失败
python tests\check_inline_blocks_ui.py   # 全部通过（新增：Esc 退出、方向键跳块、选区包块、选区转块、跨定界符拦下）
```

### 48.14 补记：退格一次删掉整块 ＋「视觉保留」改名 ＋宫格抽屉标题

用户这一轮提了三件事：

1. 「用光标没办法直接删除这个块，需要点按多次退格才能删除，并且似乎有看不见的隐藏字符。
   我需要通过退格也可以一次性删除这个块。」
2. 「视觉保留抽屉名称改为视觉参考设定」
3. 「宫格抽屉删除（高级）」—— **只删标题里那四个字，抽屉本身留着**（口径已跟用户确认）。

#### 48.14.1 退格一次删掉整个块

真因：块的定界符是**零宽**的（48.11）。光标在块里按退格，浏览器要一个字一个字删，
删完内容还得再按 5 次去啃那些**看不见**的定界符 —— 用户根本删不掉一个块。

改法（与本项目 @ 提及块的行为保持一致）：

| 情形 | 行为 |
|---|---|
| 没有选区 + 光标在块里 + 退格／删除键 | **整块删掉**（内容与定界符一起） |
| 有选区 | 不动手：用户是在改字，选中什么删什么 |
| 块里套着 @ 提及 | 先删 @（更小的单位），不是删整个块 |
| 空块（只剩占位符） | 整块删掉（48.12 已有的规矩） |

配套：

- 块被删掉时，参数表里对应的条目**一并摘掉**（否则会留下没有正文的孤儿条目）；
- 删块后光标位置变了，提示行跟着更新（不再还写着「当前在台词块内」）；
- 块没了，参数浮层也自动关掉（别留一个已经没有对应块的浮层）。

#### 48.14.2 抽屉改名与标题

- 「视觉保留」抽屉 → **「视觉参考设定」**（抽屉标题与里面的字段名一起统一；
  官方叫法「官方视觉保留四档」留在提示文字里 —— 官方口径与项目口径分开）；
- 宫格抽屉：标题只去掉「（高级）」四个字 → **「宫格」**。抽屉、两个字段、
  宫格参数（n_grid／grid_order）与后端消费逻辑**一个字都没动**。

#### 48.14.3 实测（实机面板）

| 场景 | 结果 |
|---|---|
| 光标在台词块里按退格 | 整块删掉（含看不见的定界符），一次到位 ✅ |
| 删块后参数表 | 对应条目一并摘掉，不留孤儿 ✅ |
| 删块后提示行 | 立刻清空（不再写着「当前在台词块内」）✅ |
| 删块后参数浮层 | 自动关掉 ✅ |
| 有选区时按退格 | 只删选中的字，整块保留 ✅ |
| 抽屉列表 | 镜头设定／**视觉参考设定**／背景声与配乐／**宫格**／其他设定／最终提示词 ✅ |
| 正文 | 与改动前逐字相同（3 个块：d1／v1／d2）✅ |

#### 48.14.4 守门

```
python tests\run_tests.py                # 469 项全过、0 失败
python tests\check_inline_blocks_ui.py   # 全部通过（新增：退格一次删整块、有选区时不动块）
```

### 48.15 本轮：素材严格按项目隔离 ＋ 素材库刷新按钮 ＋ 取消抽屉里的本镜声音菜单 ＋ 块秒数跟随时间轴

用户这一轮提了三件事（第一件含两个 BUG）：

1. **BUG**：切换项目后不在新项目文件夹中的素材，仍在左栏素材库显示、仍可 @，素材库仍看得到它们的数量；
   台词与画面文字浮框里的秒数没有同步变化。
2. **新增**：素材库面板里加一个刷新按钮 —— 自己往项目文件夹里丢的素材，刷新后能显示出来并进左栏。
3. **取消**：背景声与配乐抽屉里的「本镜声音」菜单 —— 设置跟随全局与分镜。

> **口径更正（用户第二轮明确）**：素材库那个按钮是**素材库自己的刷新**
> （同步项目文件夹里的新素材），**不是**「重建成片库索引」——成片库索引重建仍留在成片库面板；
> 并且**素材库严格只显示项目文件夹里的素材**。

#### 48.15.1 素材严格按项目隔离

真因：素材池是**一份全局的工作台状态**。换项目时池子会换成新项目的快照，
但池里仍可能留着**别的项目目录**下的素材（项目改名、旧项目迁移、手工导入）。
左栏素材列表、@ 候选、素材库计数全都直接读整份池子，旧项目的素材就跟着漏过来。

改法：**只认当前项目文件夹**。归属判定只有三条，规则写在前后端两边且**一字不差**：

| 素材路径 | 当前项目已命名（如「第48节验收」） | 当前项目未命名 |
|---|---|---|
| H3ShotDirector/<当前项目>/xxx | 本项目 ✅ | 不是 ❌ |
| H3ShotDirector/<别的项目>/xxx | 不是 ❌ | 不是 ❌ |
| H3ShotDirector/xxx（专属目录根下的旧素材） | 不是 ❌ | 本项目 ✅ |
| xxx（输入目录根下的文件） | 不是 ❌ | 不是 ❌ |

项目还没起名字时，它的素材目录就是专属目录的根（H3ShotDirector/）：
根下的文件算本项目的，别的项目子目录里的不算。

- 前端（h3sd_common.js）：projectMaterialFolderOf / materialProjectFolder /
  isMaterialOfProject / projectScopedPool；
- 后端（control_desk_materials.py）：同一套规则（project_material_folder /
  material_project_folder / material_belongs_to_project / scope_pool_to_project）；
- 界面四处改用 projectScopedPool(state)：左栏素材列表、@ 候选（全局提示词与逐镜提示词）、
  素材库面板的列表与页签计数、别名解析（手动 @ 别的项目的素材不生效）；
- 素材库面板的「本项目目录 / 素材池全部」范围选择器下线（面板只管本项目的素材）；
- 左栏「本镜已开／已选」的槽位行**仍然显示**（那是本镜实际引用着的，可以「移除素材」）；
  严格口径作用于**可用列表**、@ 候选、素材库列表与计数、别名解析；
- 两边规则漂移的后果是「上传落在 A 目录、界面按 B 目录过滤」——素材会凭空消失，
  所以 tests/check_project_material_scope.py 用同一批样本逐条比对前后端。

#### 48.15.2 台词与画面文字浮框里的秒数跟随时间轴

真因：块的起止秒是**绝对秒数**，默认取「创建那一刻整镜的时长」。本镜时长一改，
分行提示词会重新摆正，块的秒数却还写着旧值 —— 浮框里写着 5 秒，实际时间段落已经变成 8 秒。

改法：块写在哪一行，就属于那一行的时间段。

- syncInlineBlockTimes(shot, oldRows, newRows)：块的秒数**正好等于**它原来那一行的起止
  → 跟着行走；用户自己填过别的秒数 → 保留用户的值，只钳制回这一行的区间；
- 落点：分行提示词重排（renderEditor / mergeState）与行边界改动（提示词行 onChange）；
- 新建块的默认秒数取**所在行**的起止（inlineBlockRowTimes），不再是整镜时长。

#### 48.15.3 素材库面板的「刷新」按钮（素材库自己的刷新）

素材库面板工具条加「刷新」按钮。它做的是**素材库自己的事**：

1. 扫当前项目的文件夹（GET /h3sd/materials/files?subfolder=H3ShotDirector/<项目>）；
2. 用与界面完全同一套归属规则（isMaterialOfProject）筛出**本项目**的文件；
3. 池子里还没有的（用户自己手动丢进去的）**自动入池**（POST /h3sd/materials/import），
   入池后左栏素材列表就能看到并使用；
4. 底部回报「刷新完成：项目文件夹里 N 个文件，新增入库 M 个｜本项目共 K 项」。

明确不做的事：

- **不重建成片库索引**（那是成片库面板的「重建索引」，/h3sd/library/rebuild）；
- **不自动删除**磁盘上已经消失的池条目 —— 删不归刷新管（那属于素材池的事，
  删要用户自己点「移出」／「删除」）。刷新只在列表里给这些条目标红
  「文件已不在文件夹里」，剩下的由用户自己决定。

#### 48.15.4 取消抽屉里的「本镜声音」菜单

同一个字段两个入口（抽屉一个、右栏「分镜参数 → 声音模式」一个），改一处要跟着重画，
很容易两边显示不一致。现在设置只剩两个地方：

- 全局那一档：「全局设定 → 全局声音模式」；
- 逐镜那一档：右栏「分镜参数 → 声音模式」（不勾「跟随全局」＝本镜自己定）。

抽屉里改成**只读**提示：「本镜声音：生成声音（跟随全局）。改设置：右栏「分镜参数 → 声音模式」……」。

#### 48.15.5 实测（实机浏览器，127.0.0.1:8188，项目「第48节验收」）

| 场景 | 结果 |
|---|---|
| 素材库面板工具条 | 上传素材／从项目文件夹批量添加／**刷新**（**没有**「重建成片库索引」）✅ |
| 手动往项目文件夹丢一个 png 后点「刷新」 | 底部提示「刷新完成：项目文件夹里 2 个文件，新增入库 1 个｜本项目共 2 项」✅ |
| 刷新后素材库列表 | 多出「@刷新自检_第48节验收 ／ 图片 · H3ShotDirector/第48节验收/刷新自检_第48节验收.png」✅ |
| 刷新后页签计数 | 全部2／图1／视0／声1（只算本项目的）✅ |
| 刷新后左栏「参考图」页签 | 出现「@刷新自检_第48节验收」缩略图行，副标题「素材库里还有 1 份图片没用上：点缩略图加进本镜。」✅ |
| @ 候选菜单（全局提示词里打 @） | 只有本项目的 2 项（@timbre_test、@刷新自检_第48节验收）✅ |
| 线上模块 isMaterialOfProject | 10 条样本逐条比对：别的项目目录／专属目录根下旧素材／输入目录根下文件 **一律不是本项目** ✅ |
| 线上模块 projectScopedPool | 只返回本项目的 2 项 ✅ |
| 线上模块 poolEntryByAlias | 本项目别名命中；别的项目的别名（Picture1）→ 不命中 ✅ |
| 素材库范围选择器 | 已下线（面板不再有「素材池全部」）✅ |
| 声音抽屉字段 | 参考声音来源／整体声景／非叙事配乐／参考声音（**没有「本镜声音」下拉**）✅ |
| 声音抽屉首行 | 「本镜声音：生成声音（跟随全局）。改设置：右栏「分镜参数 → 声音模式」……」✅ |
| 台词块浮框秒数（全局时长 5→8→5 秒） | 0/5 → **0/8** → 0/5 ✅ |
| 实测后状态 | 全局时长 5、行 0–5、四个块的秒数都回到 0–5、素材池回到 1 项、测试文件已从磁盘删除 ✅ |
| 项目文件 | 未被改写（/h3sd/projects 里 saved_at 仍是 2026-11-28 22:53:29）✅ |

#### 48.15.6 守门

```
python tests\run_tests.py                        # 475 项全过、0 失败
python tests\check_js_syntax.py                  # 7 个前端文件语法通过
python tests\check_project_material_scope.py     # 55 条样本前后端一致
python tests\check_inline_block_times.py         # 块秒数同步 8 条路径全过
python tests\check_live_install.py               # 已安装副本逐字节一致、23 条路由无 404、线上 JS 56 处命中
```

新增的守门断言（tests/test_project_material_scope.py）：

- 归属判定逐条断言严格口径（专属目录根下的旧素材、输入目录根下的文件**都不算**本项目）；
- test_pool_panel_has_a_refresh_button：素材库面板里**存在**「刷新」按钮、**存在**
  /h3sd/materials/files，**不存在**「重建成片库索引」与 /h3sd/library/rebuild。

### 48.16 提示词卫生：失效的块定界符残渣不再进最终提示词（2026-11-29）

这一轮用户只给了一句反馈：「台词设定中的方言设置好像没用」。按这条线索查下去，
**结论跟直觉相反**：方言一直都在正文里，真正坏掉的是别的东西。

#### 48.16.1 先更正判断：方言确实写进正文了

用户贴的那份本镜预览（Ref2VA ＋ 三个主体 ＋ shot_14 音色）里：

    <Subject 1> (S1) in a cheerful clear youthful female voice with a Sichuan accent says: <d>[Chinese] 今年跟我回家过年吗?</d>
    <Subject 2> (S2) in a clear youthful male voice with a Northeastern Mandarin accent says: <d>[Chinese] 今年过节咱爸妈收脑白金吗?</d>

四川话、东北话都在。而且建图与预览**共用** build_director_inputs
（control_desk_prompt.py:65「建图与预览共用这一个函数」），送进 H3 的就是这份，不会分叉。
实测：块上设了「音色来源＝主角声线（shot_14）」后，台词句会变成
using the ... voice timbre referenced from <Audio 1> with a Sichuan accent
（那一份没设音色来源，所以是手写音色描述 —— 不是功能坏了）。

#### 48.16.2 真正的缺陷：正文里漏进了零宽结构字符

那份预览里有两处**看不见**的垃圾字符：

| 位置 | 现象 | 后果 |
|---|---|---|
| `[Shot 1] ` 之后 | 2 个零宽字符 | 模型读到的是结构乱码 |
| 第二个 `<d>` 内容开头 | 5 个零宽字符（正好是一个完整的开定界符） | 官方要求 `<d>` 内只有语言标签 ＋ 用户原文，现在混进了结构字符 |

复现：按同样的形状造一份状态跑真实编译，输出与用户那份**逐字同构**（同样两处、同样位置）。

根因：定界符是零宽的，用户看不见。编辑正文时（从别处粘贴、手改文本、拆开一个块）
很容易留下残渣：不成对的开定界符、落在块内容里的嵌套定界符。
scan_inline_blocks 遇到不成对的定界符按**纯文本**放行
（前端 h3sd_common.js 与后端 control_desk_dialogue.py 同一套逻辑），
残渣一路走进最终提示词。

放大器：textarea 自己复制时会剥定界符，但**最终提示词预览是纯文本、复制出去不剥** ——
把预览粘回提示词框，残渣原样带进去并复制到多处。

#### 48.16.3 改法（四处）

1. **后端剥残渣**（control_desk_dialogue.py）：新增 strip_stray_block_markers() ——
   合法配对的定界符原样保留（正文结构不动），其余零宽字符一律剥掉（正文里与块内容里都剥）。
   compile_inline_blocks 调用它；清理过就发一条告警（「正文里有失效的块定界符，已自动清理」）。
2. **`<d>` 出口兜底**（h3_five_mode_core.py）：_dialogue_text() 剥掉零宽字符 ——
   官方要求 `<d>` 内只有语言标签 ＋ 用户原文，这一层是最后一道闸。
3. **前端提示 ＋ 一键清理**（h3sd_common.js）：strayMarkerCount() / stripStrayInlineBlockMarkers()
   （与后端**同一套**规则）；提示词行检测到残渣就在行下方挂一条提示 ＋ 「清理」按钮，
   打字时**实时刷新**。
4. **预览复制也剥**（h3_shot_director.js）：最终提示词预览的 copy 处理剥掉零宽字符 ——
   断掉「复制→粘贴→再复制」的传播链。

#### 48.16.4 验收（实机浏览器 ＋ 实机接口）

| 场景 | 结果 |
|---|---|
| 合法正文（两块的干净文本） | strip 后**逐字节不变**，removed=0 ✅ |
| 脏正文（用户同形） | 最终提示词里零宽字符 0 个，台词原文一字不改 ✅ |
| 实机 POST /h3sd/prompt-preview（脏正文） | 提示词里零宽残留 0，台词照常编译 ✅ |
| 提示词行打入两个残渣字符 | 行下方立刻出现「这一行有 2 个失效的块定界符…」＋「清理」按钮 ✅ |
| 点「清理」 | 残渣去掉、正文回到 53 字符（合法块的定界符保留）、提示条消失 ✅ |
| 预览复制（DOM 里放带残渣的文本） | 剪贴板拿到的是「正文开头结尾」，零宽字符 0 个 ✅ |
| 实测后状态 | 工作台 widget 与改动前**逐字一致**（4390 字符）、素材池 1 项、时长 5 秒 ✅ |

#### 48.16.5 守门

```
python tests\run_tests.py                    # 480 项全过、0 失败
python tests\check_js_syntax.py              # 7 个前端文件语法通过
python tests\check_block_marker_parity.py    # 11 条样本前后端一致（残渣个数与清理结果）
python tests\check_live_install.py           # 已安装副本逐字节一致、23 条路由无 404、线上 JS 56 处命中
```

新增：tests/test_inline_block_markers.py（合法输入逐字节不变／残渣被剥／端到端零残留／
清理有告警）、tests/check_block_marker_parity.py（前端镜像与后端逐条比对，真浏览器跑 JS）。

#### 48.16.6 已知限制与待拍板

- 残渣**正好紧贴**一个合法定界符时，两个会粘成一个标记 → 那个块被认成别的 id →
  **整条台词消失**（不是残渣进提示词）。这是既有行为，本轮没改；这种情形提示条可能不显示
  （那 5 个字符被当成合法定界符了）。
- 口音只在该说话人**全片第一次开口**那句生效（官方口径：首次出现要给足识别信息）；
  同一个人后续的句子一律 in the same voice，口音不重复写。
- 没绑主体也没填名称的台词块，整条台词会被丢掉（身份键为空 → 直接跳过）。
- 上面三条按用户问卷的答复再改（问卷已发出：成片方言效果／口音作用范围／没绑说话人的兜底）。

### 48.17 砍掉「方言」假开关：官方没有这个设定（2026-11-29）

#### 48.17.1 起因：不是功能坏了，是承诺错了

用户问「台词设定中的方言设置好像没用」。查下去是两件事：

1. **这个菜单从来不是用户要的**。它是我按官方 base §5.4 里的一句 `or accent`
   （说话人首次出现要给足识别信息，清单里含口音）自己加的；档位内容
   （普通话／粤语／四川话／东北话…）也是我定的 —— 官方没给过任何对照表。
   git 溯源：`23daaf2`（对齐官方语法）里**没有** `DIALOGUE_ACCENT_PHRASES`，
   `aabc29d`（台词与画面文字整合，11-28 21:26）第一次引入，方言三档就在里面。
2. **它承诺了一件做不到的事**。H3 是照台词原文念的（官方要求 `<d>` 内逐字保留用户原文），
   台词是「今年跟我回家过年好吗?」这种标准普通话，念出来必然是普通话。
   `with a Sichuan accent` 最多改韵律，改不了词汇和语法 —— 而方言的辨识度全在词汇和语法上。

**用户给的判据**：官方明确说可以设置方言就用方案二，没说就砍掉。

#### 48.17.2 官方核实（判据的依据）

| 查了什么 | 结果 |
|---|---|
| `docs/official/VIDEO_PROMPT_WRITING_GUIDE_base_en.md` | `dialect` **0 命中**；`accent` **仅 1 处**（:129），只作为说话人识别信息清单里的一项，没给任何方言词表 |
| `docs/official/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md` | `dialect` / `accent` / `Sichuan` / `Cantonese` 全 **0 命中**；官方 `<d>` 语言标签只出现过 `[English]` |
| **MiniMax H3 官方模型卡**（`MiniMaxAI/MiniMax-H3` README 原文） | `dialect` / `accent` / `Sichuan` / `Cantonese` / `Mandarin` 全 **0 命中**；只写「Stable support for 11 languages: Arabic, Chinese, English, French, German, Italian, Japanese, Korean, Portuguese, Russian, and Spanish. Additional languages are also supported to varying degrees」 |

**结论：官方没说 → 砍掉。**

> 顺带更正两处旧账：本项目的 `docs/官方提示词规范.md` 差异表第 11 条早就写着
> 「官方只给音色句式，没给『音色描述』对照表」，但当时把 accent 一起盖进「音色描述」了；
> `ACCEPTANCE.md:4470` 还把它误写成「**官方短语**」。这轮一并更正。

#### 48.17.3 改了什么

| 层 | 改动 |
|---|---|
| 词表 | 删除 `DIALOGUE_ACCENT_PHRASES`（连表带 `__all__` 登记），原地留注释说明为什么删 |
| 正文编译 | `h3_five_mode_core._delivery_phrase()` 去掉 accent 参数与口音尾巴；台词句不再拼 `with a … accent` |
| 状态 | `control_desk_state` 的说话人与内联块参数**不再读写 `accent`**；老项目里的值直接丢弃 |
| 台词参数 | `control_desk_dialogue.enrich_dialogue()` 与内联块参数不再带 `accent` |
| 界面 | 台词块**删除「口音」下拉**；「语言」下拉下加一行说明（方言要写进台词原文） |
| 老节点 | `core.LANGUAGE_ACCENTS` → `LANGUAGE_OPTIONS`（去掉三个方言档位）；显示名「语言/口音」→「语言（台词）」；**widget 名 `language_accent` 保持不变**（老工作流不丢值） |
| 导演包 | `group.json` / `shared_params` **不再导出 `accent`**；导入老包时忽略该字段；SKILL 字段表同步 |
| 文档 | 差异表第 11 条改写 + **新增第 13 条**（官方无 dialect）；`docs/导演包制作.md` 标注 accent 已废弃；README 功能表去掉「口音」 |

#### 48.17.4 顺手修掉的两个真问题

1. **老节点的语言下拉是空转的**：`_LANGUAGE_TAGS` 把 普通话／粤语／四川话／东北话
   全映射成 `Chinese` —— 选「四川话」与选「普通话」产出的提示词**逐字相同**。
   去掉方言档位后，这个下拉才真正区分语言。
2. **`[Auto]` 标签漏进正文**：选「跟随台词自动判断」时，旧代码把语言标签原样写成 `[Auto]`
   （`_LANGUAGE_TAGS` 映射到 `"Auto"` 就直接拼进 `<d>`）。现在按台词字形证据判定
   （`core._detect_spoken_language()`），中文台词 → `[Chinese]`。

#### 48.17.5 验收（实机）

| 场景 | 结果 |
|---|---|
| 老项目台词块带 `accent=四川话`，实机 POST `/h3sd/prompt-preview` | 提示词里 **0 个 accent** ✅ |
| 同上，台词原文 | 「今年跟我回家过年吗?」照常在提示词里，一字未改 ✅ |
| 台词块参数表 | 没有 `accent` 键 ✅ |
| 线上 `h3sd_common.js` | 没有 `accentOptions`、没有 `language_accents` 档位表 ✅ |
| 线上 `h3_shot_director.js` | 没有「口音」字段、没有 `accent:` 默认值 ✅ |
| 老节点收到 `language_accent=四川话` | 明确报错「不支持的语言：四川话」，不再悄悄当成普通话 ✅ |
| 老节点选「跟随台词自动判断」 | 正文是 `[Chinese]`，不是 `[Auto]` ✅ |
| 导演包 | 新包不再写 `accent`；老包带 `accent` 照样能导入（导入时忽略）✅ |

#### 48.17.6 守门

```
python tests\run_tests.py                    # 491 项全过、0 失败
python tests\check_js_syntax.py              # 7 个前端文件语法通过
python tests\check_live_install.py           # 已安装副本逐字节一致（44 个文件）、23 条路由无 404、线上 JS 56 处命中
python tests\check_live_dialect_removed.py   # 实机：提示词无 accent、台词原文照常、线上前端无口音下拉
```

新增：`tests/test_no_dialect_accent.py`（11 项：词表／语气短语／语言档位／老节点报错／
`[Auto]` 修复／正文无 accent／状态丢 accent／导演包无 accent／**老包带 accent 仍可导入**／
前端无口音下拉／全源码无 `with a … accent`）、`tests/check_live_dialect_removed.py`（实机只读验证）。

#### 48.17.7 用户侧的取舍与残留

- **方言仍然能做，但要靠台词原文**：官方没有方言开关，模型照台词念 —— 把台词写成
  四川话／东北话（「今年跟我回家过年嘛？」）并把「语言」保持 `Chinese`，是正路。
  想要**真的**方言音色，只能用「音色来源」挂一段真方言录音（官方 ref §7 写法）。
- **官方 base §5.4 仍然要求「首次出现给足识别信息」**：本项目落地的是音色（声音风格）
  与情绪（语气）两项；口音／语速没有官方的可枚举口径，所以不做。
- 48.16.6 那三条遗留里，「口音只首次出现」已作废（口音整体没了）；
  「没绑说话人整条台词被丢掉」与「残渣紧贴定界符」两条仍然存在，按用户问卷答复再改。
- 问卷第 1、2 问（成片方言效果／口音作用范围）因本节决定而**不再需要回答**；
  第 3 问（没绑说话人时的兜底）仍然待答。

### 48.18 改设置后中栏不再自己跳回顶部（2026-11-29）

#### 48.18.1 症状与根因

- **症状**：改「背景声与配乐」里的选项（例：原声来源）后，中栏（编辑区）自己弹回最上面。
- **根因**：中栏的滚动容器**就是 `editor` 自己**（CSS `.h3sd-assets,.h3sd-editor,.h3sd-inspector{…overflow:auto}`）。
  `renderEditor()` 每次都 `editor.replaceChildren()` 整栏重画 —— 内容一清空，浏览器的 `scrollTop` 跟着归 0。
  右栏 `renderInspector()` 早就写了「改前记住、改后还原」，**中栏一直缺这一段**。

#### 48.18.2 改法（只动前端一个文件）

| 层 | 改动 |
|---|---|
| 滚动 | `renderEditor(options)`：重画前记住 `editor.scrollTop`，**内容铺好之后**再还原（`lockRunButtonOnConflict()` 之后那一行） |
| 回栏顶 | `options.resetScroll` 显式标注「整栏内容被**换掉**」的流程：切镜头 `setActive`、改项目名、新建项目、删除项目、清空、导入导演包 —— 共 **6 处** |
| 保持原位 | 其余 **19 处**调用点（背景声与配乐抽屉、样式抽屉、冲突窗口改档位、镜头模式按钮、素材库 onChange、右栏、全局设置、时长输入等）保持原位 |

判据很简单：**改设置 → 保位置；换内容 → 回栏顶。**

#### 48.18.3 验收（实机浏览器 ＋ A/B 对照）

| 场景 | 修复前 | 修复后 |
|---|---|---|
| 改「背景声与配乐 → 原声来源」 | scrollTop **907 → 0**（弹回顶部）❌ | scrollTop **907 → 916**（留在原处）✅ |
| 切镜头（第 1 镜 ⇄ 第 2 镜） | — | scrollTop **300 → 0**（回栏顶，符合预期）✅ |

- 对照做法：把实机 JS 临时换成「只把滚动逻辑退回旧写法」的变体（其余逐字节相同），
  刷新页面复现 bug（归零），再换回修复版复测（保持）—— 两次都确认页面重新拉取了 JS（transferSize 非 0）。
- 修复后残留的十几像素位移是 **Chrome 的 scroll anchoring**：重画时视口上方的内容高度变了 11px，
  浏览器把滚动量同步补偿，视觉锚点没动（不是又弹走了）。
- 测试期间在浏览器里临时加过一个分镜，用来验「切镜头回栏顶」，验收后已删除；
  用户自己的项目数据没被本次测试写入（`projects.json` 的变化来自用户另一个窗口的保存，内容是用户自己的改动）。

#### 48.18.4 守门

```
python tests\run_tests.py                    # 495 项全过、0 失败
python tests\check_js_syntax.py              # 7 个前端文件语法通过
python tests\check_live_install.py           # 已安装副本逐字节一致（44 个文件）、31 个节点、23 条路由无 404、线上 JS 56 处命中
```

新增 `tests/test_editor_scroll_preserved.py`（4 项：默认保滚动三要素／声音抽屉改动保滚动／
回栏顶流程 ≥6 处且切镜头与导入包命中／中栏滚动容器仍是 editor）；
`tests/test_web_layout_contract.py` 里按老签名找 `function renderEditor() {` 的断言同步改成 `function renderEditor(`。

#### 48.18.5 说明

- **只改了前端**：`web/h3_shot_director.js`。不用重启后端，用户在 ComfyUI 里按 F5 刷新即可生效。
- 后端 Python 一行没动，实机后端进程保持原样运行。


