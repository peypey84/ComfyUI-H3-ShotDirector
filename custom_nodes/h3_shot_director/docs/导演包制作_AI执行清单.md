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

# 导演包制作 · AI 执行清单（交互式 6 门）

> 本清单是**执行索引**，完整交互式规则见主文件 `.minimax/skills/h3sd-director-pack/SKILL.md`；
> 字段详表见该目录 `references/pack-fields.md`，调参见 `references/tuning.md`，
> 硬约束细则见 `references/constraints.md`，权威全文见同目录 `导演包制作规范_完整版.md`。
> 随扩展分发时，这些文件都在扩展/仓库内，AI 照本清单即可完成。

## 进度与恢复

一次只做一门，每门结束输出简短摘要并**等用户确认**才进入下一门。进度保存到
`<项目>/.minimax/skills/h3sd-director-pack/state.json`：

```json
{
  "started_at": "2026-12-30T18:00:00+08:00",
  "updated_at": "2026-12-30T18:01:00+08:00",
  "gate": 1,
  "answers": { "scope": {}, "globals": {}, "shots": [], "materials": {}, "subjects": [], "lipsync": {}, "prompts": [], "import": {} }
}
```

存在未完成的 `state.json` 时先问「继续上次（第 N 门）还是重新开始」，再动手。

| 门 | 确认内容 | 落盘键 |
|---|---|---|
| 1 目标与范围 | 新建包／改现有包／批量、项目名、目标工作台路径 | `answers.scope` |
| 2 项目与全局 | 全局提示词、时长、步数、比例、分辨率、种子、调度器、声音模式；**二采** `second_pass_mode`（`off`/`refine`/`upscale`/`latent_upscale`，默认 `off`）与 `second_pass` 对象（`megapixels=2.0, upscale_method=h3_latent, steps=3, scheduler=beta, denoise=0.20, sampler=euler, skip_fl2v=true, keep_loaded=false` 等，留空＝默认） | `answers.globals` |
| 3 镜头清单与衔接锁定 | 逐镜标题／模式／时长／衔接方式（高级多参续镜另给段间引导四参），**按锁定表当场校验**「镜头模式↔衔接方式」与「多参模式必须有已启用素材」，冲突当场提示修正 | `answers.shots` |
| 4 素材／主体／别名 | 参考图／视频／声音路径与别名、主体四分类与 `pool_ids` 绑定、**对口型专项** | `answers.materials` / `subjects` / `lipsync` |
| 5 逐镜提示词、镜头设定与二采覆盖 | 六段拆提示词、官方景别／20 个运镜词／幅度／速度（旧值迁移说明见 `tuning.md`）、**逐镜 `production.second_pass_mode`**（跟随全局 `null`／`off`／`refine`／`upscale`／`latent_upscale`，包里只写非 null 覆盖）；输出每镜摘要待确认 | `answers.prompts` |
| 6 校验与执行 | 写 ZIP → `python <扩展目录>\tools\validate_pack.py <包.zip>`（只查不改）→ **真正导入** → 冲突处理 → 报告 | `answers.import` |

## 门 3 锁定表（当场校验）

| 衔接方式 | 锁定的镜头模式 |
|---|---|
| 独立分镜 | 五种都行（不锁） |
| 多参续镜 | 只有 `Ref2VA`（多参） |
| 高级多参续镜 | 只有 `Ref2VA`（多参） |
| 首帧续镜 | 只有 `I2VA`（首帧） |
| 尾帧续镜 | 只有 `L2VA`（尾帧） |

不相容不会改写 `mode`，但导入后会弹冲突处理窗口、生成前必须逐条改完；非多参模式不能带参考素材；
每镜写死 `continuity.mode`；`Ref2VA` 镜头必须有至少一份已启用参考素材。

## 门 4 对口型专项

声音模式选「对口型」（`lipsync`）时，本镜必须 `Ref2VA`、参考声音 2–15 秒、
不能用「高级多参续镜」；提示词里用 `@参考声音1`（编译成 `<Audio 1>`）指那条原声，
台词块正文照抄原唱逐字，口型才跟得上。

## 门 6 真正执行导入

1. 按 ZIP 目录结构写包：`pack.json`、`timeline.json`、`shared_params/shared_params.json`、
   `asset_groups/<NN>/group.json` 与素材实体（UTF-8 无 BOM，用 Python `zipfile`）。
   全局 `second_pass_mode` / `second_pass` 写进 `pack.json` 的 `globals` 与
   `shared_params/shared_params.json` 的 `globals`；逐镜只写非 null 的 `production.second_pass_mode`。
2. 跑 `python <扩展目录>/tools/validate_pack.py <包.zip>`（**只查不改**），ERROR 清零。
3. POST `http://127.0.0.1:8188/h3sd/director-pack/import`（`application/json`）：
   `{ "pack_base64": "<ZIP base64>", "state": <当前工作台状态>, "overwrite_globals": <门2确认值> }`；
   大包（>8MB）先逐片 POST `/h3sd/director-pack/upload?token=...&offset=...&total=...&name=...`
   再以 `{ "upload_token": token, "state": ..., "overwrite_globals": ... }` 导入；
   或在工作台右上角点「导入导演包」。
4. 若 `report.conflicts` 非空，进入冲突处理窗口（`web/h3sd_pack.js:209 openConflictResolver` 对应交互）：
   逐条选候选档位／批量套用／放行后手动改，生成前必须改完。
5. 按 `showImportReport` 字段汇报：`added_shots` / `updated_shots` / `added_materials` / `missing` /
   `skipped` / `dropped_sections` / `conflicts` / `globals_kept` / `global_prompt`，
   并说明二采设置落位（全局是否因 `overwrite_globals` 落位、哪些镜有逐镜覆盖、有无非法覆盖被 `skipped`）。

## 最小自检

- 每镜 `continuity.mode` 写死、锁定表逐镜通过、多参镜头有素材；
- 正文英文（台词／可见文字／`@别名`／品牌专名照抄原文），人物三视图只用一张整图；
- `prompt_rows` 首尾相接铺满整镜；对口型四前提齐备；二采逐镜只写非 null 覆盖；
- 校验器无 ERROR，导入报告与二采落位已向用户汇报。
