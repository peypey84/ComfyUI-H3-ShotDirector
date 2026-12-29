---
name: h3sd-director-pack
description: |
  制作 H3镜导台（ShotDirector）的「导演包」ZIP，让每个参数在导入时正确落位。
  Use this skill when the user asks to 做一个/生成/导出「导演包」, "make a director pack",
  「把这个项目打包发给同事」, or asks what a 导演包 must contain. Covers the
  h3sd-director-pack/1.0 ZIP layout, the per-shot group.json fields, the global
  shared_params/pack.json fields, and the shot-mode ↔ continuity-mode locking that
  decides which parameters survive the import.
  不适用于：在工作台里点「导出导演包」按钮（扩展自带）、导入第三方导演台的包、
  以及只要提示词文本而不需要打包的情况。
---

# H3镜导台 导演包制作

## 权威资料在哪（先看这里）

**随扩展一起分发的权威全文**（装好扩展就有，别人拿到扩展 AI 也能读到）：
`custom_nodes/h3_shot_director/docs/导演包制作规范_完整版.md`；
校验器同目录上一级：`tools/validate_pack.py`（**只查不改**）。

`references/pack-layout.md` 与 `references/constraints.md` 只是**指路牌 + 速查**，不重复全文。
**如果只拿到本 skill、拿不到扩展目录**：下面「包结构 / 字段速查 / 硬约束」三节
已经是做包所需的全部关键信息，照着做即可，不会失联。

## Inputs to collect

问清下面几件事，缺一项就会做出「看着对、参数落不了位」的包：

1. **镜头清单**：每镜的标题、镜头模式（`T2VA` / `I2VA` / `FL2VA` / `L2VA` / `Ref2VA`）、时长（秒）。
2. **衔接方式**：每镜用哪一档（独立分镜 / 多参续镜 / 首帧续镜 / 尾帧续镜 / 高级多参续镜）。
   用「高级多参续镜」的镜头还要给段间引导的四个参数：上下文帧数（5 / 22 / 39 / 56）、
   引导方式（`guide` / `continue`）、重绘幅度（0–0.95）、保完整（true / false）。
3. **素材**：每镜要带的参考图 / 参考视频 / 参考声音的文件路径，以及它们分别绑给
   哪些**主体**（主体＝名称 + 官方四类之一 + 描述 + 绑定的参考图）。
   提示词里用 `@主体名` 引用主体、用 `@别名` 引用素材。
4. **镜头设定**（值一律用 MiniMax H3 官方写法）：每镜的景别（自动/未指定、远景、全景、中景、
   半身、近景、特写、由远到近、由近到远）、运镜（自动/未指定 ＋ 官方 20 个：`Zoom In`、`Zoom Out`、
   `Push In`、`Pull Out`、`Pan Left`、`Pan Right`、`Truck Left`、`Truck Right`、`Tilt Up`、`Tilt Down`、
   `Pedestal Up`、`Pedestal Down`、`Arc Shot`、`Tracking Shot`、`Static Shot`、`Shake Slightly`、
   `Shake Strongly`、`POV`、`Roll Clockwise`、`Roll Counterclockwise`）、
   运镜幅度（自动/未指定、`with small amplitude`、`with large amplitude`）、
   镜头速度（自动/未指定、`at slow speed`、`at fast speed`；正常速度官方要求省略，就用自动/未指定）、
   运镜焦点（自由文本，可 `@别名`，官方无此维度）。
   用户没给就写「自动/未指定」（运镜焦点写空串）。
   旧的「人物动作幅度」四档（轻微/自然/明显/强烈）和旧运镜词（缓慢推近/环绕运镜…）已下线，
   导入端会自动迁移成官方值；**新写的包一律用官方值**。

全局提示词、时长、步数、比例、分辨率、种子、调度器、声音模式按用户给的填；
用户没给的就按工作台默认值写（全局提示词空、时长 5 秒、步数 12、比例 16:9、分辨率 480p、
种子 -1＝每次随机、调度器官方基准、声音模式生成声音）。
5. **对口型专项**：声音模式选「对口型」（`lipsync`）时，本镜必须 `Ref2VA`、参考声音 2–15 秒、
   不能用「高级多参续镜」；提示词里用 `@参考声音1`（编译成 `<Audio 1>`）指那条原声，
   台词块正文照抄原唱逐字，口型才跟得上。

## Procedure

1. **先对齐「镜头模式 ↔ 衔接方式」**
   原因：衔接方式**锁死**镜头模式，多参模式**必须有已启用的参考素材**；不对齐要在生成前才炸，
   而包本身看着完全正常。锁定表见「硬约束」1。
   注意新语义：**导入端不再静默改写 `mode`**——不相容不拦导入，但接收方会看到**冲突处理窗口**
   （当场逐条选 / 批量套用 / 放行），**生成前必须逐条改完**。制包时就要对齐，别把返工留给对方。

2. **按目录结构搭 ZIP**
   原因：导入端**按路径找文件**，路径不对那一整段参数就静默读不到。

3. **逐镜写 `asset_groups/<NN>/group.json`**
   原因：提示词、时长、模式、衔接、段间引导、素材引用都在这里，**字段名一个都不能改**——
   改了就变成「读不到」，而不是「读错值」。

4. **写全局三件套**：`pack.json`（清单 + 全局参数）、`timeline.json`、`shared_params/shared_params.json`。
   原因：全局提示词走**独立通道**——`shared_params` 的 `prompt_text` 无论「覆盖全局」勾没勾都落位；
   其余全局参数只在勾了覆盖时才写。

5. **提示词按六段拆**
   原因：导入端靠段标题切分。`detailed_description` 是主体段；其余五段只影响用途推断与导演稿留存，
   不给也能导。给了 `prompt_rows` 就**按行落位**，优先于 `prompt`。

6. **跑校验器**：`python <扩展目录>\tools\validate_pack.py <包.zip>`（Windows 见文末）。
   原因：结构与相容性都能机器查，比人工翻 JSON 靠谱；**只查不改**，发现问题回第 1–5 步修。

7. **最后真的导入一次**
   原因：导入端会改写一些字段（清单见「硬约束」5），只有真导一次才知道落位对不对。
   工作台右上角「导入导演包」→ 看报告：`added_shots` / `missing` / `skipped` /
   `dropped_sections` / `conflicts` / `globals_kept` / `global_prompt`。

## 包结构

```text
项目包.zip
├── pack.json                       # 清单 + 全局参数（必需）
├── timeline.json                   # 时间轴（自产格式导入端不读，但必须留着）
├── shared_params/
│   └── shared_params.json          # 全局提示词（独立通道）
└── asset_groups/
    ├── 01/
    │   ├── group.json              # 第 1 镜的导演稿（必需）
    │   ├── Picture1.png            # 本镜的第 1 个参考图
    │   └── Voice1.wav              # 本镜的第 1 个参考声音
    ├── 02/
    │   ├── group.json
    │   └── Picture1.png
    └── 03/
        └── group.json
```

- `asset_groups/<NN>` 的 `NN` 是**两位零填充**的镜头序号，与 `group.json` 里的 `index` 一致。
- 导入端扫的是「**所有以 `group.json` 结尾的文件**」，再按文件内的 `index` 排序。
  **镜头顺序由 `index` 决定，不靠目录名**——但目录名仍要写成 `asset_groups/<NN>`。
- 素材实体文件名：`Picture<N>.<ext>` / `Video<N>.<ext>` / `Voice<N>.<ext>`，
  `N` 从 1 开始，按**本镜素材位顺序**排（图片、音频、视频各自从 1 重新编号）。
- JSON 全部 UTF-8、不加 BOM。

## 字段速查

### 每镜 `group.json`

| 字段 | 类型 | 落到界面哪里 | 读不读 |
|---|---|---|---|
| `id` | string | 镜头 id（重复导入时用它认领旧镜头） | 读 |
| `title` | string | 中栏标题 | 读 |
| `index` | number | 镜头序号（**决定导入后的顺序**） | 读 |
| `mode` | string | 模式栏的镜头模式 | 读，**原样落位**；与衔接方式不相容只报冲突，不改写 |
| `duration_seconds` | number | 中栏「时长」（秒） | 读 |
| `prompt_rows` | array | 提示词框的**分行提示词** `{start, end, text}` | 读，**优先于 `prompt`**；时间轴规则见下面「8. 分行提示词的时间轴」 |
| `prompt` | object | 六段提示词（见下） | 部分读 |
| `prompt_raw` | string | 编译后的提示词（老包兜底） | 读（`director_draft` 为空时） |
| `negative` | string | 负向提示词 | 读 |
| `director_draft` | string | 导演稿原文 | 读，**优先于 `prompt_raw`** |
| `continuity.mode` | string / null | 中栏「衔接方式」 | 读。**每镜都写死** |
| `continuity.context_frames` | number / null | 段间引导「上下文帧数」 | 读（5 / 22 / 39 / 56） |
| `continuity.context_mode` | string / null | 段间引导「引导方式」 | 读（`guide` / `continue`） |
| `continuity.context_redraw` | number / null | 段间引导「重绘幅度」 | 读（0 – 0.95） |
| `continuity.keep_tail` | bool / null | 段间引导「保完整」 | 读；null＝跟随全局，**全局默认关闭（保完整＝关）** |
| `continuity.prev_output` | object / null | 中栏顶部「续镜基准」 | 读；`{filename, take}`，只带文件名不带路径。认不回该文件时清空并记 `skipped`，退回「自动（最新）」 |
| `camera.shot_size` | string | 中栏「镜头设定」→ 景别 | 读；自动/未指定、远景、全景、中景、半身、近景、特写、由远到近、由近到远（中文键，进提示词时换成官方英文取景短语） |
| `camera.movement` | string | 中栏「镜头设定」→ 运镜 | 读；自动/未指定 ＋ 官方 20 个运镜词（`Push In`、`Arc Shot`、`Tracking Shot`…），见 `h3_official_vocab.CAMERA_MOTION_TYPES` |
| `camera.speed` | string | 中栏「镜头设定」→ 镜头速度 | 读；自动/未指定、`at slow speed`、`at fast speed`（正常速度官方要求省略＝不指定） |
| `camera.motion_strength` | string | 中栏「镜头设定」→ 运镜幅度 | 读；自动/未指定、`with small amplitude`、`with large amplitude`（键名沿用历史，语义是官方 amplitude） |
| `camera.movement_focus` | string | 中栏「镜头设定」→ 运镜焦点 | 读（官方无此维度，项目扩展） |
| `camera.n_grid` | string | 中栏「镜头设定」→ N 宫格 | 读；`不使用N宫格` / `2宫格` / `3宫格` / `4宫格` / `6宫格` / `9宫格`（只有多参模式进提示词） |
| `camera.grid_order` | string | 中栏「镜头设定」→ 宫格顺序 | 读；`从左到右、从上到下` / `从上到下、从左到右` / `自定义顺序（写入自由提示词）` |
| `advanced_supplement` | string | 中栏「额外导演要求」 | 读；拼进 `Director note` |
| `production` | object | 逐镜「本镜覆盖」的生成参数 | 读；`{duration_seconds, steps, seed, aspect_ratio, resolution, scheduler, reference_quality, mute, audio_mode}`，只写非 null 的项；非法项只丢该项并记 `skipped` |
| `audio_mode` | string | 右栏「声音模式」（逐镜覆盖） | 读；空串＝不覆盖 |
| `prompt_rows[].text` 里的 `@参考声音1` | string | 编译时换成 `<Audio 1>` | 读；对口型时必写，指向锁死进采样的那条原声，编号与本镜 `references[]` 一致 |
| `sound.environment` / `sound.music` | string | 声音「整体声景」（`overall_soundscape`，1–4 句）/「非叙事配乐」（`non_diegetic_music`，1–3 句，没有就 `N/A`） | 读；只有「生成声音」模式读这两段，使用原声/静音时不读 |
| `sound.source_audio` | string | 「使用原声」用哪一路当音轨：`""`（自动，视频原声优先）/ `"video:N"`（第 N 个启用参考视频的原声，N 与 `<Video N>` 一致）/ `"audio:N"`（第 N 路启用参考声音） | 读（选中那路保留标记强制 `fully_copy`，其余路降 `reference`；老包里的 `"1"/"2"/"3"` 迁移成 `audio:N`） |
| `sound.audio_markers` | string[3] | 逐路音频保留标记覆盖：`""`＝按角色自动，或官方四档 `fully_copy` / `partially_copy` / `reference` / `weak_reference` | 读 |
| `references[]` | array | 左栏「素材库」 | 读 |
| `subjects` | array | 右栏「主体参考素材」清单（逐条） | 读 |
| `dialogue` | object | **旧抽屉**数据（「台词与画面文字」抽屉，第 48 节已取消） | 读（老包兼容）；`speakers[].subject` 按**主体名**认回本机主体，认不到就按未绑主体处理（WARN） |
| `visible_text` | array | 同上（旧抽屉 C 段「画面可见文字」） | 读（老包兼容）；`text` 逐字落位，`context` 必须英文 |
| `inline_blocks` | array | 中栏「分镜提示词」正文里的**内联块**（台词块／画面文字块） | 读；块的**正文**在 `prompt_rows` 里（带定界符，原样带走），这里只带参数 |
| `visual_markers` | object | 中栏「视觉参考设定」抽屉 | 读；键是包内素材编号（与 `references[].material` 同一套 id），导入时换成本机素材池 id |
| `usage` / `usage_tweaks` | object | **旧包**的用途三桶与微调 | 读（旧包兼容：迁移成主体） |

`prompt` 的六段（**段名与顺序都不能改**）：
`subject_definitions` / `summary` / `retention_analysis` / `detailed_description` /
`overall_soundscape` / `non_diegetic_music`。
落位：`detailed_description` → 提示词框正文；`overall_soundscape` → 整体声景（1–4 句）；
`non_diegetic_music` → 非叙事配乐（1–3 句，没有就 `N/A`）；前三段**不直接落位**（按用途重生成，原文留在 `prompt_raw`）。

`references[]` 每一项：`material`（**源素材 id**，跨镜共用同一份就写同一个 id）、
`kind`（`image`/`video`/`audio`）、`file`（包内相对路径，**必须真实存在**）、
`alias`（提示词里 `@别名` 用的名字）、
`role`（**只有第三方包带**；图片 9 档：主角身份 / 配角/对手 / 场景环境 / 服装造型 / 关键道具 /
表情状态 / 画风材质 / 光影色调 / 分镜图/N宫格；视频：动作与节奏 / 运镜与剪辑 / 人物动作；
声音：主角声线 / 配角/对手声线 / 旁白/第三角色声线，兼容旧档 环境/背景声、独立参考声音。
`""`＝仅作参考；导入端只用它推旧用途桶，最终以 `subjects` 为准）、
`existing` / `token`（**只有第三方包用**：文件已在本机、原始编号，自产包不写）。

`subjects[]` 每一项：`id`（主体 id）、`name`（身份短语，**原文直进英文正文**，也是 `@` 引用键）、
`category`（官方四类之一：`people_animals_objects` / `scenes_backgrounds_environments` /
`clothing_props_interfaces_effects` / `styles_actions_expressions_poses`）、
`description`（要跟随的特征，2–4 项英文名词短语）、`pool_ids`（绑定的**源素材 id**）、
`retention`（这一行主体的视觉保留四档：`fully_preserved` / `partially_preserved` /
`attribute_transfer` / `weak_reference`；**留空＝按类目自动推导**，非空才写）。
`pool_ids` 里的 id 必须在本镜 `references[].material` 里出现过。

`dialogue` 每一项：`enabled`（bool）、`language`（`Auto` / `Chinese` / `English` / `Japanese` / `Korean`）、
`lip_sync`（**已废弃（2026-12-02）**：官方提示词没有这一维度，导入了也不参与提示词）、
`continuity`（官方四句之一或空串）、`speakers`（说话人清单）。
`dialogue.speakers[]` 每一项：`name`（说话人名称）、`subject`（绑定的**主体名**）、
`voice` / `emotion`（音色、情绪档位）、`lines`。
`lines[]` 每一项：`{start, end, text, kind}`，`kind` 是 `dialogue` / `narration` / `lyric`。

`visible_text[]` 每一项：`{start, end, text, context}`——`text` 是画面上真实可见的字
（招牌／字幕／霓虹字，原样不翻译），`context` 是它的英文描述。

`inline_blocks[]` 每一项：
`{id, kind, speaker, speaker_name, kind_line, language, voice, emotion,
timbre_audio, lip_sync, continuity, start, end, context}`

* `id`：块在正文里的编号（`d1` / `v1`……），与 `prompt_rows` 里的定界符对应；
  定界符是**零宽字符**（框内看不见，也不占宽）：包里会带上这些不可见字符，
  导入时自动识别；旧包里的可见写法（`«台词:d1»`）也照样认；
* `kind`：`dialogue`（台词块）/ `visible_text`（画面文字块）；
* `speaker`：绑定的**主体名**（认不到就按未绑主体处理，WARN）；
* `kind_line`：`dialogue` / `narration` / `lyric`；
* `timbre_audio`：**参考声音的别名**（`@参考声音1`……）——本机没有同名素材就清空（skipped）；
* `start` / `end`：只是参考（块在正文里的位置才是真的），越界夹回本镜时长，不拦导入。

`visual_markers` 是「素材 id → 视觉保留四档」的覆盖表，四档是 `fully_preserved` /
`partially_preserved` / `attribute_transfer` / `weak_reference`。

旧包（带 `usage` / `usage_tweaks`）仍能导入，但**新包不再写这两个字段**。

### 全局三件套

| 字段 | 说明 |
|---|---|
| `pack.json` → `format` | 必须 `"h3sd-director-pack"` |
| `pack.json` → `formatVersion` | `1` |
| `pack.json` → `schema` | `"h3sd-director-pack/1.0"` |
| `pack.json` → `project.name` | 项目名。空名会被当成「导入项目」 |
| `pack.json` → `globals` | 全局参数，见下 |
| `pack.json` → `materials` | 素材清单，导入端不读 |
| `globals.model_files` / `globals.model_profile` | **不在包里**：模型文件只能在本机界面选；要带 Turbo 用 `globals.turbo` |
| `timeline.json` | `{schema, project, shots:[{index,id,title,mode,duration_seconds,start,length}]}` |
| `shared_params/shared_params.json` → `prompt_text` | **全局提示词（独立通道）** |

`globals` 的键（接收方在导入确认框里勾上「同时覆盖全局设置」才全部落位，**默认不勾**）：
`aspect_ratio` / `resolution` / `duration_seconds` / `steps` / `seed` / `scheduler` /
`continuity_mode` / `context_frames` / `context_mode` / `context_redraw` / `keep_tail` /
`mute` / `audio_mode` / `turbo.ref2va` / `turbo.fl2va` / `prompt_text`。

### 只写不读 / 特殊字段

| 字段 | 说明 |
|---|---|
| `group.json` → `loras` | 只写不读（只有第三方包路径会读） |
| `group.json` → `timeline` | 只写不读：本镜的帧数/帧率（顺序靠顶层 `index`） |
| `group.json` → `keyframes` 的 `*_file` | **会读**：图片实体落池并绑到本镜首/尾帧槽位（缺实体则不绑，校验器报 ERROR） |
| `group.json` → `continuity.reference_prev` | 「引用上段」开关已取消，恒为 true |
| `shared_params` 里的全局参数 | 只写不读；全局参数请写进 `pack.json` 的 `globals` |

## 调参决策（剧本 → 菜单）

**每个参数都在这张表里**：默认是什么、剧本出现什么信号时动它、往哪边动。
完整版（含原理与剧本组合）在扩展的 `docs/导演包制作规范_完整版.md` 第七章。

### 全局（`pack.json` → `globals`）

| 参数 | 默认 | 怎么调 |
|---|---|---|
| `aspect_ratio` | `16:9 横屏` | 竖屏短视频 `9:16 竖屏`；信息流 `1:1 方形`；老片 `4:3 横屏` / `3:4 竖屏` |
| `resolution` | `480p` | 试跑 480p；成片 720p / 768p（原生）；1080p 只给 ≥24GB；360p / 512p 只用来验动作 |
| `duration_seconds` | `5.0` | 2–4s＝一个动作/一句台词；5–8s＝完整调度；10–15s＝长镜头（行数要跟上） |
| `steps` | `12` | 试跑 8；常规 12；细节密集 15/20。挂 Turbo 时被压到 4/8 |
| `seed` | `-1` | `-1` 每次随机（探索）；固定正整数＝可复现（改稿对比） |
| `scheduler` | `官方基准（推荐先测）` | 先测用 simple；多参考成片用「多参考强化」；要对照用「稳定对照」。Turbo 下无效 |
| `gpu_profile` | `自动检测GPU` | 识别不出显卡才手动选；12GB 卡选 `RTX 4070 SUPER 12GB`。**只写不读**：随包发出去，接收方仍按自己的显卡检测 |
| `reference_quality` | `match` | 人脸/产品特写要一致才用 `max`（更慢更吃显存）；**全局这份不随包走** |
| `acceleration` | `自动（推荐）` | 1080p 建议 `禁止`（sage 在 12GB 上会崩）；其余保持自动 |
| `unload_between_shots` | `每镜都卸载` | 12GB 保持；24GB+ 单家族连拍可「不卸载」省重载 |
| `mute` | `false` | 整片后期配音就 `true`（无音轨） |
| `audio_mode` | `生成声音` | `使用原声`＝只换音轨；`对口型`（`lipsync`）＝原声钉死进采样、画面跟口型（需 `Ref2VA` + `@参考声音1`→`<Audio 1>`，不能段间引导）；`静音`＝无声；逐镜可覆盖 |
| `continuity_mode` | `多参续镜` | 整片默认接法；**每镜仍要写死** |
| `context_frames` | `22` | 动作大/镜头晃用 39 或 56；静态对话 5 够 |
| `context_mode` | `guide` | 要一模一样接上用 `guide`；要自然过渡用 `continue` |
| `context_redraw` | `0.1` | `continue` 下接缝跳变就加到 0.3–0.5（上限 0.95） |
| `keep_tail` | `false` | **画面连贯优先就开**（打斗/追车）：无缝，但每镜多约 0.5s |
| `reference_prev` | `true` | 废弃字段，不用动 |
| `turbo.ref2va` / `turbo.fl2va` | 空 | 要快就挂对应家族权重：步数上限 4/8、策略固定 euler+simple、只支持该家族模式 |
| `prompt_text` | 空 | 全片统一画风/世界观；**全局段只能 @素材，不能 @主体** |

### 逐镜（`group.json`）

| 参数 | 默认 | 怎么调 |
|---|---|---|
| `mode` | 跟随全局 `Ref2VA` | 纯文 `T2VA`；图起手 `I2VA`；首尾定 `FL2VA`；只定尾 `L2VA`；带参考 `Ref2VA`。受衔接方式锁定 |
| `duration_seconds` | 跟随全局 | 快切 2–3s；情绪停留 8–10s；改完同步 `prompt_rows` 末行 |
| `camera.shot_size` | `自动/未指定` | 全景/远景交代空间；中景/半身对话；近景/特写情绪；`由远到近`/`由近到远` 做镜头内变化 |
| `camera.movement` | `自动/未指定` | 压迫 Push In；抽离 Pull Out；展示 Pan/Tilt/Tracking；晃动感 Shake Slightly/Strongly；炫技 Arc Shot/POV/Roll。**只用官方 20 词，`Handheld`/`Whip Pan` 这类自造词进不了提示词** |
| `camera.speed` | `自动/未指定` | 正常速度留空；强调 `at fast speed`；铺陈 `at slow speed` |
| `camera.motion_strength` | `自动/未指定` | 轻微 `with small amplitude`；夸张 `with large amplitude` |
| `camera.movement_focus` | 空 | 多主体时指明跟谁（自由文本，支持 @） |
| `camera.n_grid` | `不使用N宫格` | 参考图是多格分镜拼图才选 2/3/4/6/9宫格（只 Ref2VA 生效） |
| `camera.grid_order` | `从左到右、从上到下` | 竖排改「从上到下」；顺序特殊用自定义并写进正文 |
| `continuity.mode` | `null` | 硬切 `独立分镜`；构图接得上 `多参续镜`；首帧 `首帧续镜`；尾帧 `尾帧续镜`；动作真接 `高级多参续镜` |
| `continuity.context_frames` | `null` | 只对这一镜调：动作大 39/56 |
| `continuity.context_mode` | `null` | 只对这一镜调：硬接 guide / 自然 continue |
| `continuity.context_redraw` | `null` | 只对这一镜调：0–0.95 |
| `continuity.keep_tail` | `null` | 只对这一镜要无缝时 `true` |
| `continuity.prev_output` | `null` | 上一镜有多个 Take 且要指定时写 `{filename, take}`（只跨批生效） |
| `production.duration_seconds` | `null` | 第三方兜底；自产写顶层 |
| `production.steps` | `null` | 只这一镜要更精细/更快（8 / 12 / 20，受 Turbo 上限） |
| `production.seed` | `null` | 只这一镜要固定/更换；用完清回 null |
| `production.resolution` / `aspect_ratio` | `null` | 一般别单独调，混用会破坏续镜（画布不一致就不注入上下文） |
| `production.scheduler` | `null` | 这一镜参考特别多用「多参考强化」 |
| `production.reference_quality` | `null` | 这一镜必须高保真才 `max` |
| `production.mute` / `production.audio_mode` | `null` | 逐镜静音 / 逐镜换声音模式 |
| `audio_mode` | 空串 | 同上的顶层写法；空串＝跟随全局 |
| `advanced_supplement` | 空 | 官方六段装不下的**约束**（字幕字体、不要 logo），拼进 Director note |
| `negative` | 空 | 反复出现的瑕疵（水印/文字/畸变的手）；只写要避免的 |
| `sound.environment` | 空 | 场景环境声 1–4 句英文；不写就没声景 |
| `sound.music` | 空 | 配乐 1–3 句；不要配乐写 `N/A` |
| `sound.source_audio` | 空 | `video:N` 用第 N 路视频原声；`audio:N` 用第 N 路参考声音 |
| `sound.audio_markers` | `["","",""]` | 逐路：空＝自动；`fully_copy` / `partially_copy` / `reference` / `weak_reference` |

### 内容（提示词 / 主体 / 方块）

| 参数 | 默认 | 怎么调 |
|---|---|---|
| `prompt_rows` | `[]` | 几乎每镜都该用；一镜一段写 1 行，有调度按时间拆（行数 ≈ 时长÷2–3s） |
| `prompt.detailed_description` | 空 | 只在没有 `prompt_rows` 时读 |
| `prompt.subject_definitions` / `summary` / `retention_analysis` | 空 | 系统重生成，写了不落位 |
| `prompt.overall_soundscape` / `non_diegetic_music` | 空 | `sound.*` 的兜底，优先写 `sound.*` |
| `subjects[].category` | `人 / 动物 / 物` | 决定保留句：人物＝完全保留；场景＝弱参考；服装/道具＝部分保留；风格/动作＝特征迁移。**选错类目是最常见的「不像」原因** |
| `subjects[].retention` | 空（按类目推导） | 四档手选，只在「类目对但这一镜要求不同」时写 |
| `subjects[].description` | 空 | 2–4 项英文名词短语（外貌/材质/款式），不写动作 |
| `subjects[].pool_ids` | 空 | 绑参考图；绑了才出定义句与保留句 |
| `references[].alias` | 文件名 | 起个能读出来的短名，正文 `@别名` 就指向它 |
| `references[].role` | 空 | 只有第三方包带；自产包留空 |
| `inline_blocks[].kind` | `dialogue` | 说话＝dialogue；招牌/字幕＝visible_text（必须带英文 `context`） |
| `inline_blocks[].kind_line` | `dialogue` | 对白 / `narration` 旁白 / `lyric` 歌词 |
| `inline_blocks[].speaker` | 空 | 写主体名，声线跟着角色走；认不回退回 `speaker_name` |
| `inline_blocks[].speaker_name` | 空 | 没绑主体时的显示名 |
| `inline_blocks[].language` | `Auto` | 台词语种明确时写 Chinese/English/Japanese/Korean |
| `inline_blocks[].voice` / `emotion` | 空 | 音色按年龄性别；情绪按这一句的语气 |
| `inline_blocks[].timbre_audio` | 空 | 要借某路参考声音的音色就写它的别名 |
| `inline_blocks[].continuity` | 空 | 台词跨切镜延续才写官方四句 |
| `inline_blocks[].lip_sync` | 空 | **已废弃**，别填 |
| `inline_blocks[].start` / `end` | 空 | 只是参考（正文位置才算），越界夹回不拦导入 |
| `dialogue.enabled` / `dialogue.speakers[]` | 空 | 老格式，新包不写（台词走 inline_blocks） |
| `visible_text[]` | 空 | 老格式；新包用 `inline_blocks` 的 visible_text |
| `visual_markers` | `{}` | 单个素材这一镜要换保留档时写（键＝素材 id） |
| `keyframes` | 空 | I2VA / FL2VA / L2VA 必须带图片实体 |

### 剧本信号 → 组合（照抄）

- **打斗/追车/长镜头拆分**：`高级多参续镜` + `keep_tail=true` + `context_frames=39` + `context_mode=continue`
- **正反打对话**：`独立分镜` 或 `多参续镜` + 中景/半身 + 台词块（voice+emotion）+ `sound.environment`
- **情绪特写**：`特写` + `Push In` + `at slow speed` + 6–8 秒 + `sound.music`
- **空镜开场**：`T2VA` + 全景/远景 + Pan + 必须写 `sound.environment`
- **产品/道具特写**：`Ref2VA` + `reference_quality=max` + 道具类目 + `fully_preserved` + 20 步
- **12GB 试跑**：480p + 8 步 + 每镜卸载 + 加速自动，跑通再逐项加

## 硬约束

### 1. 衔接方式 ↔ 镜头模式：锁定是双向的

| 衔接方式 | 锁定的镜头模式 |
|---|---|
| 独立分镜 | 五种都行（不锁） |
| 多参续镜 | 只有 `Ref2VA`（多参） |
| 高级多参续镜 | 只有 `Ref2VA`（多参） |
| 首帧续镜 | 只有 `I2VA`（首帧） |
| 尾帧续镜 | 只有 `L2VA`（尾帧） |

两条推论：

1. **镜头模式不会被改写，但不相容会拦下生成。**
   模式优先：包里 `mode` 写什么就落什么。`mode` 写 `T2VA`、`continuity.mode` 写「多参续镜」时，
   导入**照常完成**（不拦、不回滚），但接收方会看到一个**冲突处理窗口**：
   可以当场逐条选、可以批量套用、也可以放行后自己在工作台逐镜改；
   不改完就生成不了。
2. **非多参模式下不能带参考素材。** 参考位会被自动关掉（切回多参模式时恢复），
   带进去的素材在那一镜下不参与生成。

### 2. 每镜都要写死 `continuity.mode`

生效衔接方式的判定链：本镜 `continuity.mode`（写死了就用它）
→ 全局 `globals.continuity_mode`（勾「覆盖全局」时随包落位）
→ 都没有：回落到「多参续镜」。

**每镜都写死**（例如镜头 1 写「独立分镜」）。理由：全局衔接方式只有在勾「覆盖全局」时才随包落位；
没勾时跟随全局的镜头按**接收方**的全局档执行——上一镜尾帧承不承接就不一样了，而且不报任何错。

### 3. 多参镜头必须有素材

`Ref2VA`（多参）模式的镜头必须至少有一份**已启用**的参考素材（图片 / 视频 / 声音任一）。
否则要等到生成期才报「镜头N是多参模式，但没有任何已启用的参考素材」——
包本身、导入报告全都正常。所以要在包这一层就挡下来。

### 4. 数值取值范围

| 参数 | 合法取值 |
|---|---|
| `duration_seconds` | 2 ≤ d ≤ 15（秒，步长 0.1）；越界**导入失败并报错** |
| `steps` | 8 / 10 / 12 / 15 / 20；越界**导入失败并报错** |
| `continuity.context_frames` | 5 / 22 / 39 / 56 |
| `continuity.context_mode` | `guide` / `continue` |
| `continuity.context_redraw` | 0 – 0.95 |
| `seed` | 任意整数。**负数＝每次随机**，0 或别的非负数＝固定种子（可复现） |
| 参考素材数量 | 单镜 ≤ 12 个文件 |
| 参考素材总时长 | ≤ 15 秒 |

### 5. 导入端会改写 / 丢弃的东西

| 东西 | 会发生什么 |
|---|---|
| `mode` 与 `continuity.mode` 不相容 | **不改写** `mode`：导入照常完成，随后弹出**冲突处理窗口**，生成前必须逐条改完 |
| `continuity.mode` 为 null | 落到本机全局值或「多参续镜」（不改写模式） |
| `continuity.mode` 写了不认识的值 | **导入失败并报错**（不会归一化） |
| `production` 里某一项非法 | 只丢这一项并记进 `skipped`，其它项照常落位 |
| `prompt` 的主体定义 / 摘要 / 保留分析三段 | 不落位（按用途重生成），原文留在 `prompt_raw` |
| `subjects[].pool_ids` / `references[].material` / `visual_markers` 的键 | 源素材 id → 本机新分配的池 id |
| `dialogue.speakers[].subject` 认不到同名主体 | 降级成未绑主体说话人（保留 `name`），导入报告 `skipped` 里记一条，**不阻断导入** |
| `inline_blocks[].speaker` 认不到同名主体 | 降级成未绑主体（保留 `speaker_name`），导入报告 `skipped` 里记一条，**不阻断导入** |
| `inline_blocks[].timbre_audio` 本机没有同名参考声音 | 清空该块音色来源（退回人工描述的音色），导入报告 `skipped` 里记一条，**不阻断导入** |
| `visible_text[].text` 是空的 | 丢弃该条（空的可见文字没有意义），导入报告 `skipped` 里记一条 |
| `visual_markers` 的值不在官方四档内 | 清空该条（照音频 `audio_markers` 的做法） |
| `references[].file` | 包内字节 → 写入 `input/H3ShotDirector/<项目名>/`，同名自动加序号 |
| 镜头 id | 与本机已有镜头撞 id 时改成 `shot-N` |
| 同一个包重复导入 | 按 `director_draft`（或同 id + 同稿）判定为「更新」，不产生重复镜头；记进 `updated_shots`，不计入 `added_shots` |
| 只有 `timeline.json` 没有 `pack.json` | 认 `schema = h3sd-director-pack/timeline-v1.0` → 按清单建镜头骨架，报告提示「此包不含导演稿」 |
| 本机项目不是「默认空壳」 | 导入的镜头**追加**在已有镜头后面，不覆盖用户自己的镜头 |

### 6. 素材落位规则

1. **一份素材只落一次池。** 同一份素材被多镜引用时，各镜的 `references[].material`
   必须写**同一个源素材 id**。写不同的 id → 素材库里出现多条重复条目。
2. **素材文件必须在包里。** `references[].file` 指向的路径要在 ZIP 里真实存在。
3. **别名要能对上提示词。** 别名规则：去扩展名 → 空格与标点换成下划线 → 去首尾下划线。
4. **主体靠 `subjects` 表达，不靠文件名。** 主体 = 名称 + 官方四类之一 + 描述 + 绑定的参考图。
5. **`subjects[].pool_ids` 里的 id，必须在本镜 `references[].material` 里。**
6. **跨镜共用的素材，`file` 指向各自目录下的副本即可**（导出端就是这么写的）。
   同一个 id 出现在不同文件路径上是**正常的**；导入端按源 id 认回来，
   素材池里只会落一条，第二份也不会重复写盘。

### 7. 台词与画面文字的时间必须落在本镜时长内

`dialogue.speakers[].lines[]` 与 `visible_text[]` 的 `start` / `end` 都要落在
`0 – duration_seconds` 之间，且 `start` < `end`（`end` 可以留空＝还没定）。

越界**会拦下导入**（与分行提示词同一口径）：用户填错了必须让用户看见，
不能悄悄改成合法值——否则接收方以为自己填的是 8 秒、实际跑的是 5 秒。
校验器把越界判成 **ERROR**，制包时就要改干净。

**例外**：`inline_blocks[]` 的 `start` / `end` 只是参考（块在正文里的位置才是真的），
越界只会被**夹回**本镜时长、`end < start` 夹平成 `end = start`，并记一条 skipped，**不拦导入**。

### 8. 分行提示词的时间轴（`prompt_rows`）

一行＝时间轴上一段，所有行必须**首尾相接、正好铺满整镜**：

| 规则 | 违反的后果 |
|---|---|
| 首行 `start` 固定 0 | 不报错，导入时被改写成 0（校验器 WARN） |
| 末行 `end` 固定＝`duration_seconds` | 不报错，导入时被改写（WARN） |
| 第 i 行 `end` ＝ 第 i+1 行 `start` | **ERROR，整包导入失败**（「不连续」） |
| 起点严格递增 | **ERROR**（「早于上一行结束秒」） |
| 每行 `start`、非末行 `end` 落在 `0 – 时长` | **ERROR**（「超出本镜时长」） |
| `start` / `end` 写 `null` | 自动补齐（取上一行 end / 下一行 start） |

- **`text` 只写这一段画面**：不要自己写时间码、不要写「切到」——时间由 `start` 承担，
  连接短语由系统按官方写法生成（`[Shot 2] At 00:02.500, the shot cuts to …`）。
- 只写一行＝整镜一段（等价于不分行）。
- 台词块／画面文字块的正文也在这份 `text` 里（带零宽定界符），参数在 `inline_blocks`。

### 9. 提示词引用模式（`@` 编译口径）

素材与主体都靠 `@` 引用，编译时换成官方标签：

| 写法 | 编译成 | 前提 |
|---|---|---|
| `@主角`（主体名） | `<Subject N>` | 本镜 `subjects[].name` |
| `@Picture1`（素材别名） | `<Picture N>` | 本镜 `references[].alias` + `kind: image` |
| `@参考视频1` | `<Video N>` | 同上，`kind: video` |
| `@参考声音1` | `<Audio N>` | 同上，`kind: audio` |

1. **主体优先**：同名既是主体名又是素材别名时→ `<Subject N>`。
2. **全局提示词只能 @素材**，写主体名不生效（主体编号逐镜算）。
3. **没声明就找不到**：@ 了但本镜没有对应主体／素材，不会去素材池里抓。
4. 素材只占编号，**主体才产生定义句与保留句**（见 6. 素材落位规则第 4 条）。

## Output contract

- 一个 `*.zip` 导演包，结构见上面「包结构」。
- 校验器输出：逐项 `OK` / `WARN` / `INFO`，或逐条 `ERROR` 指出哪个文件、哪个字段、为什么不行。
- 一份**落位说明**给用户看：每镜落到了哪些参数、哪些被导入端改写或丢弃、
  哪些素材没找到。

## Failure handling

- 校验器报「多参模式（Ref2VA）但没有任何参考素材」→ 补素材，或把该镜改成文生；
  不要靠生成期报错兜底。
- 校验器报「衔接方式与镜头模式不相容」→ 按锁定表改 `mode`，或换一档衔接方式；
  改完用校验器复验一遍（导入端不再静默改写，这一条必须自己改干净）。
- 校验器报「continuity.mode 为空」→ 每镜写死；全局衔接方式只在勾「覆盖全局」时随包落位，
  没勾就听对方那边的全局档。
- 导入报告 `missing` 非空 → 多半是包里引用的素材文件没落盘；
  核对 `group.json` 的 `references[].file` 与 `asset_groups/<NN>/` 下的真实文件名。
- 导入后镜头顺序不对 → 顺序由各 `group.json` 的 `index` 决定（`timeline.json` 导入端不读），
  序号要唯一、连续、从 1 开始。
- 导入后每镜提示词都重复了公共提示词 → 全局提示词只放 `shared_params`，
  不要在每镜的 `prompt` 里再写一遍。
- 导入后所有镜头都变成了多参模式 → 多半是有镜头把 `continuity.mode` 留空了。每镜写死。
- 素材库出现重复条目 → 同一份素材跨镜写了不同的 `material` id。
- 主体绑不上素材 → `subjects[].pool_ids` 里的 id 与本镜 `references` 对不上。
- 台词落不进提示词 → 检查说话人是否绑了本镜主体、台词时间是否越界。

## Examples

Input:「三镜短片：镜头1 文生 5 秒、独立分镜；镜头2 多参续镜 5 秒，带一张主角参考图；
镜头3 高级多参续镜 5 秒，同一张参考图，上下文 22 帧、引导、重绘 0.1、保完整。」

Output: 一个含 `asset_groups/01..03` 的 ZIP。镜头2/3 的 `mode` 写 `Ref2VA`、
`continuity.mode` 分别写「多参续镜」「高级多参续镜」；两镜的 `references[].material`
用**同一个源素材 id**；**三镜的 `continuity.mode` 都写死**；
`pack.json` 的 `globals.seed` 写 `-1`。

完整的最小可用模板（两镜）见 `references/pack-layout.md`，
或随扩展分发的 `custom_nodes/h3_shot_director/docs/导演包制作规范_完整版.md` 第六节；
硬约束的完整版见 `references/constraints.md`。

## Windows (win32) platform notes

- 校验脚本用 `python`（Windows 上是 `python` 或 `py`，**不是** `python3`）。
  ComfyUI 自带的内嵌 Python 也能跑：`python_embeded\python.exe tools\validate_pack.py <包.zip>`。
- 只用标准库（`zipfile` / `json`），不需要 pip 装任何东西。
- 打包用 PowerShell 的 `Compress-Archive` 会丢空目录，而 `asset_groups/<NN>/` 必须真的有文件；
  用 Python 的 `zipfile` 写更稳。
