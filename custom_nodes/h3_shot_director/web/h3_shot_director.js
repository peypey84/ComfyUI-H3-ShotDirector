/* ShotDirector / H3镜导台 · 主界面
 *
 * 一个节点、一块全屏工作台：上方是镜头轨，中间是逐镜编辑区与素材区，
 * 右侧是逐镜参数与全局参数，底部是运行按钮。
 */

import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

import {
  ACCELERATIONS,
  ASPECTS,
  AUDIO_MODE_GENERATE,
  AUDIO_MODE_LIPSYNC,
  AUDIO_MODE_MUTE,
  AUDIO_MODE_OPTIONS,
  AUDIO_MODE_SOURCE,
  AUDIO_SOURCE_MODES,
  AUDIO_ROLES,
  CHUNK_SIZE,
  CONTINUITY_MODES,
  CONTEXT_FRAME_CHOICES,
  CONTEXT_MODE_OPTIONS,
  DEFAULT_CONTEXT_FRAMES,
  DEFAULT_CONTEXT_REDRAW,
  ENTRY_HEIGHT,
  ENTRY_SIZE,
  ENTRY_WIDGET_INSET,
  ENTRY_WIDGET_MARGIN,
  GRID_ORDERS,
  MAX_CONTEXT_REDRAW,
  MEDIA_ACCEPT,
  MIN_CONTEXT_REDRAW,
  MIN_REFERENCE_SECONDS,
  MODES,
  N_GRIDS,
  MODEL_COMPONENT_FIELDS,
  PENDING_PROJECT_LABEL,
  PROJECT_DIRNAME,
  REFERENCE_QUALITIES,
  REFERENCE_SLOT_LIMITS,
  RESOLUTIONS,
  SCHEDULERS,
  SECOND_PASS_MODES,
  SECOND_PASS_SAMPLERS,
  SECOND_PASS_SCHEDULERS,
  SECOND_PASS_SEED_MODES,
  SECOND_PASS_UPSCALE_METHODS,
  SEGMENT_CONTEXT_MODE,
  INLINE_BLOCK_LABELS,
  INLINE_BLOCK_ALPHABET,
  INDEPENDENT_CONTINUITY_MODE,
  MULTI_REF_CONTINUITY_MODE,
  FIRST_FRAME_CONTINUITY_MODE,
  LAST_FRAME_CONTINUITY_MODE,
  allowedModesForContinuity,
  STEPS,
  LEGACY_TARGET_NODES,
  TARGET_NODE,
  UNLOAD_BETWEEN_SHOTS,
  subjectMentions,
  aliasWithoutAt,
  aliasKey,
  alertDialog,
  acceptForKind,
  allowedModesForLora,
  amplitudeOptions,
  applyMentionActivation,
  assetGroupForKind,
  audioMarkerOptions,
  audioSourceConflicts,
  bindDrawer,
  bindMaterialSlot,
  button,
  choiceDialog,
  closeAllOverlays,
  confirmDialog,
  continuityCandidates,
  continuityConflicts,
  continuityEffect,
  continuityPhraseOptions,
  countEnabledReferences,
  countSentences,
  defaultDialogue,
  defaultShot,
  defaultState,
  defaultSecondPass,
  dialogueKindOptions,
  dialogueLanguageOptions,
  durationInput,
  effectiveContinuityMode,
  effectiveContextSettings,
  effectiveSteps,
  effectiveStepsLabel,
  el,
  enableMaterialSlot,
  ensureModalStyles,
  field,
  formatDurationSeconds,
  h3sdGet,
  h3sdPost,
  hintIcon,
  hintText,
  injectStyles,
  inlineBlockRowTimes,
  isGlobalShot,
  lipSyncOptions,
  loadProductMeta,
  mergeState,
  mergeSecondPass,
  mediaKindFor,
  mediaKindOfFile,
  mentionTokens,
  motionOptions,
  normaliseContinuityMode,
  normaliseSourceAudio,
  normalizeDurationSeconds,
  normalizeProjectName,
  normalizePromptRows,
  openProgressDialog,
  outputViewUrl,
  ownItemsOfShot,
  param,
  parseRunPlan,
  poolEntryById,
  projectIsNamed,
  projectMaterialSubdir,
  projectScopedPool,
  promptBox,
  promptRowBox,
  RELEASE_VERSION,
  releaseMaterialSlot,
  resetDrawerStates,
  retentionVisualOptions,
  scanInlineBlocks,
  select,
  setWidget,
  shotDurationSeconds,
  shotMentions,
  shotSizeOptions,
  slotLabel,
  sourceAudioCandidates,
  sourceAudioSelection,
  sourceAudioTarget,
  stateSignature,
  syncInlineBlockTimes,
  syncPromptText,
  textArea,
  textInput,
  timedLineRow,
  toggle,
  turboLoraForShot,
  turboStepCap,
  uploadIntoPool,
  viewUrl,
  voiceEmotionOptions,
  voiceStyleOptions,
  writeRunPlan,
  speedOptions,
  stripInlineBlockMarkers,
} from "./h3sd_common.js";

import { openLibraryDialog } from "./h3sd_library.js";
import { openPoolDialog } from "./h3sd_pool.js";
import { subjectNamesOf, subjectPanel } from "./h3sd_usage.js";
import { exportDirectorPack, openDirectorPackImport } from "./h3sd_pack.js";

const STYLE_ID = "h3sd-shot-desk-style";

/* ------------------------------------------------------------------------ */
/* 参考工作流的参数说明                                                      */
/* ------------------------------------------------------------------------ */

/**
 * 参考工作流（comfyui_minimaxh3_director）里同名参数的说明原文。
 *
 * 问号提示**优先用参考工作流的原话**：那边的措辞是官方口径，用户对得上。
 * 本工作台做了合并或补充的，再叠一段自己的说法（见 h3sd_common.js 的 hintText），
 * 固定两行显示：「参考工作流：…」在前，「本工作台：…」在后。
 *
 * 只收录**本工作台确实有对应参数**的那些。本工作台独有的参数（五档衔接方式、
 * 景别、镜头速度、运镜幅度、宫格、步数、调度器、加速策略、模型组件）
 * 不硬套参考文案——口径不一样，照搬反而会说错。
 */
const REF_HINTS = {
  aspectRatio: "宽高比（同官方 ResolutionSelector）；选「自定义」可直接设宽高",
  audioMode: "声音：生成模型音频、沿用原声、对口型（把原声编码进采样驱动口型，r2v 需挂参考音频），或静音",
  refImageSize: "本组参考图缩放。match：按成片画布面积缩小。中间三档：先缩到该最长边再走官流 max（不跟成片走）。max：官流短边 2048。默认 match，越小越快。",
  shotDuration: "本镜时长（秒）；官方按 MiniMax 的 17k+5 帧网格对齐 @ fps。",
  continuityMode: "引导：上一段 AV 作为官方 Guide 硬锁（默认，长链会慢劣化）。引导+重绘：上一段当运动初值，按幅度重画接缝（不是再叠一层官方 Guide）。同镜头、同画布、上下文 22 帧；换镜请关「引用上段」。",
  continuityRedraw: "越大越重画、越保画质，接缝可能跳；越小越跟手。0 为接缝硬锁（完全沿用上一段尾巴）。默认 0.1，范围 0–0.95。",
  continuityKeepTail: "开段间引导时，对齐网格会比界面秒数多约 12 帧（24fps≈0.5s）。默认保留，句尾不易被吞，成片会略长于时间轴；关闭则裁齐时间轴。",
  segmentContinuity: "总开关：开启后按各段「引用上段」将上一段运动/音频钉入下一段（含 r2v/v2v/rv2v）。关闭：全部硬切。默认上下文 22 帧。请勿与独立 H3 Motion Context 同装。",
  contextFrames: "默认上下文 22 帧。",
  startSlot: "选择/上传首帧（可选；都不传=文生视频；可只传尾帧）",
  endSlot: "选择/上传尾帧（可选；可只传尾帧）；可拖到其它图位",
  commonPrompt: "公共提示词（拼在每一组提示词前面，例如画风、角色、镜头语言）",
  shotPrompt:
    "描述要生成的内容（含画面、运镜、音频；MiniMax H3 无反向提示词）。" +
    "台词块／画面文字块：光标在块里时按 Esc 退出块输入（→ ← 在块边界也能一次跳出）；" +
    "块里按退格＝删掉整个块（连看不见的定界符一起删，不用一个字符一个字符地啃）；" +
    "选中正文点「＋台词」／「＋画面文字」，选中的文字就直接变成块。",
};

/**
 * 「禁止项」输入框下面的备注。
 *
 * 禁止项并不是真的反向提示词框：H3 没有独立负向通道，这一栏整句拼进提示词的
 * 「稳定性约束」段。于是「不要出现 X」这类写法会变成模型要照着画的内容——
 * 污染模型对画面的理解，甚至与预期完全相反（模型反而把 X 画出来）。
 * 所以警告就写在输入框自己的备注里：用户动笔前先看见，用不着另外找说明。
 */
function modeLabel(code) {
  return MODES.find(([value]) => value === code)?.[1] ?? "文生";
}

/** 声音模式的中文名（说明里要用，别把 generate / source / mute 甩给用户）。 */
function audioModeLabel(code) {
  return AUDIO_MODE_OPTIONS.find(([value]) => value === code)?.[1] ?? String(code ?? "");
}

function modeOptions() {
  return MODES.map(([code, label]) => [code, `${label}（${code}）`]);
}

function kindLabel(kind) {
  return kind === "image" ? "图片" : kind === "video" ? "视频" : kind === "audio" ? "声音" : "素材";
}

/* ------------------------------------------------------------------------ */
/* 二采（放大 / 同分辨率精修）                                               */
/* ------------------------------------------------------------------------ */

/** 「二采设置」标题后的总说明：白话讲清楚二采是什么、怎么选、代价多大。 */
const SECOND_PASS_OVERVIEW_HINT =
  "二采＝一采先把视频生成出来，再对成片做第二遍轻量处理。\n"
  + "同分辨率精修：尺寸不变，用很少步数（默认 3 步）+ 低去噪（默认 0.20）把画面细节打磨一下，最快也最省显存。\n"
  + "放大并二采：先把画面放大到目标百万像素，再跑一遍精修；画面更清晰，但显存和耗时都会明显增加。\n"
  + "仅放大不二采：只做放大，不跑第二次采样，最省时间。\n"
  + "默认建议：先保持「关闭」；一采画质基本满意就用「同分辨率精修」，要出高清成片再选「放大并二采」。"
  + "显存吃紧时把放大目标调低，或打开「分块处理 / 分块平铺」；二采默认不常驻显存，避免和下一镜抢显存。";

function secondPassModeLabel(code) {
  return SECOND_PASS_MODES.find(([value]) => value === String(code ?? ""))?.[1] ?? "关闭";
}

const SECOND_PASS_MODE_HINT =
  "关掉就完全按一采出片；同分辨率精修＝尺寸不变少步打磨；"
  + "放大并二采＝先放大到目标像素再精修；仅放大不二采＝只放大不采样。"
  + "这里管全局默认，每个镜头还能在「分镜参数」里单独覆盖。";

const SECOND_PASS_SHOT_MODE_HINT =
  "这一镜要不要跑二采。不勾＝跟随全局二采模式；勾上＝本镜自己定（也可以单独设成「关闭」来跳过全局二采）。";

/** 按当前分辨率与画面比例推算一采画布基准尺寸；默认 480p 16:9 为 864×480。 */
function secondPassBaseSize(resolution = "480p", aspectRatio = "16:9 横屏") {
  const shortSideByResolution = {
    "360p": 360,
    "480p": 480,
    "512p": 512,
    "720p": 720,
    "768p（原生分辨率）": 768,
    "1080p": 1080,
  };
  const short = shortSideByResolution[String(resolution)] ?? 480;
  const ratioText = String(aspectRatio ?? "").split(" ")[0];
  const parts = ratioText.split(":").map((value) => Number(value));
  const ratio = parts.length === 2 && parts[0] > 0 && parts[1] > 0 ? parts[0] / parts[1] : 16 / 9;
  const align = (value) => Math.max(32, Math.round(value / 32) * 32);
  return ratio >= 1
    ? { width: align(short * ratio), height: align(short) }
    : { width: align(short), height: align(short / ratio) };
}

/**
 * 根据目标百万像素推算 ×32 对齐后的输出尺寸。
 * 默认 2.0 MP、864×480 基准 → 1952×1088（留少量对齐余量，确保达到目标像素）。
 */
function secondPassEstimate(megapixels, base) {
  const target = Math.max(0.25, Number(megapixels) || 2.0) * 1.06 * 1e6;
  const aspect = base.width / base.height;
  const height = Math.ceil(Math.sqrt(target / aspect) / 32) * 32;
  const width = Math.round((height * aspect) / 32) * 32;
  return `${base.width}×${base.height} → ${width}×${height}（×32 对齐）`;
}

/* 各生成路线的模式与步数统一放在 h3sd_common.js；
   现在界面上的路线由用户手动选的 Turbo 权重推导（allowedModesForLora / turboStepCap）。 */

/* ------------------------------------------------------------------------ */
/* 样式                                                                      */
/* ------------------------------------------------------------------------ */
function injectDeskStyles() {
  injectStyles(`
    :root{--h3sd-ink:#0d1319;--h3sd-panel:#151e27;--h3sd-panel2:#1b2732;--h3sd-line:#2e4252;--h3sd-cyan:#65c8d8;--h3sd-audio:#ffb45e;--h3sd-copper:#d18a4a;--h3sd-bone:#edf2f4;--h3sd-muted:#91a2ad;--h3sd-ok:#6fca9a;--h3sd-danger:#e26d6d}
    .h3sd-entry{box-sizing:border-box;height:286px;border:1px solid #314756;border-radius:12px;background:linear-gradient(145deg,#121b23,#182630);color:var(--h3sd-bone);font:12px/1.4 "Microsoft YaHei UI","Segoe UI",sans-serif;overflow:hidden;pointer-events:auto}
    .h3sd-entry *,.h3sd-page *,.h3sd-modal *{box-sizing:border-box}
    .h3sd-entry-head{height:42px;padding:9px 12px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #2b3c49;background:#101820}
    .h3sd-brand{font-weight:700;letter-spacing:.04em}.h3sd-brand small{margin-left:8px;color:var(--h3sd-cyan);font-weight:500}
    .h3sd-led{display:inline-flex;gap:6px;align-items:center;color:var(--h3sd-muted)}.h3sd-led:before{content:"";width:7px;height:7px;border-radius:50%;background:var(--h3sd-ok);box-shadow:0 0 12px #6fca9a88}
    .h3sd-shotrail{display:grid;grid-template-columns:repeat(5,1fr);gap:5px;padding:9px 12px 5px}.h3sd-shotrail span{height:4px;border-radius:4px;background:#304452}.h3sd-shotrail span.active{background:var(--h3sd-cyan)}
    .h3sd-entry-body{padding:10px 12px}.h3sd-entry-summary{display:grid;grid-template-columns:1.35fr .65fr;gap:10px}.h3sd-entry-card{min-height:74px;padding:10px;border:1px solid #2d414f;border-radius:8px;background:#111a22}.h3sd-entry-card strong{display:block;margin-bottom:5px}.h3sd-entry-card p{margin:0;color:var(--h3sd-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.h3sd-count{font:700 24px/1 ui-monospace,Consolas;color:var(--h3sd-cyan)}
    .h3sd-entry-foot{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center;padding:10px 12px}.h3sd-open{border:0;border-radius:7px;padding:9px 15px;color:var(--h3sd-bone);background:#263c4b;border:1px solid #416174;font-weight:700;cursor:pointer;position:relative;z-index:3}.h3sd-open:hover{filter:brightness(1.12)}
    .h3sd-entry-foot>span{color:var(--h3sd-muted);font:11px/1.4 ui-monospace,Consolas;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-project-box{display:flex;align-items:center;gap:6px;margin-left:10px;flex:0 1 auto;min-width:0}
    .h3sd-project-input{flex:0 1 150px;min-width:90px;padding:5px 8px;border:1px solid #2e4252;border-radius:6px;background:#0e171d;color:var(--h3sd-bone);font:12px/1.3 "Microsoft YaHei UI","Segoe UI",sans-serif}
    .h3sd-project-select{flex:0 1 190px;min-width:80px;max-width:190px;padding:5px 6px;border:1px solid #2e4252;border-radius:6px;background:#0e171d;color:var(--h3sd-bone);font:12px/1.3 "Microsoft YaHei UI","Segoe UI",sans-serif}
    .h3sd-project-box .h3sd-mini{flex:none;white-space:nowrap}
    .h3sd-page{position:fixed;inset:0;z-index:1000000;background:var(--h3sd-ink);color:var(--h3sd-bone);font:13px/1.45 "Microsoft YaHei UI","Segoe UI",sans-serif;display:grid;grid-template-rows:56px auto 1fr 56px}
    .h3sd-topbar{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(44px,auto);align-items:center;padding:0 20px;border-bottom:1px solid var(--h3sd-line);background:#0f171e}
    .h3sd-topbar-left{min-width:0;overflow:hidden;display:flex;gap:16px;align-items:center}.h3sd-kicker{flex:none;color:var(--h3sd-copper);font:700 11px/1 ui-monospace,Consolas;letter-spacing:.18em}.h3sd-title{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;font-size:17px;font-weight:700;white-space:nowrap}.h3sd-shot-id{min-width:0;color:var(--h3sd-muted);font-family:ui-monospace,Consolas;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-version{flex:none;padding:2px 7px;border:1px solid #3b5a6b;border-radius:999px;color:#9fe9f5;font:700 10px/1.4 ui-monospace,Consolas;letter-spacing:.06em}
    .h3sd-topbar-center{justify-self:center;display:flex;gap:8px}.h3sd-topbar-center button{border:1px solid #3b5a6b;border-radius:7px;background:#182731;color:var(--h3sd-bone);padding:7px 13px;cursor:pointer}.h3sd-topbar-center button:hover{border-color:var(--h3sd-cyan);color:#9fe9f5}
    .h3sd-topbar-center button.h3sd-danger{border-color:#6d3b3b;color:#eeb4b4}.h3sd-topbar-center button.h3sd-danger:hover{border-color:var(--h3sd-danger);color:#f6b9b9}
    .h3sd-close{justify-self:end;width:36px;height:36px;border:1px solid var(--h3sd-line);border-radius:7px;background:#18232c;color:var(--h3sd-bone);cursor:pointer}
    .h3sd-topbar-right{display:flex;align-items:center;gap:8px;justify-self:end}
    .h3sd-track{border-bottom:1px solid var(--h3sd-line);background:#101820;padding:10px 16px;display:flex;gap:10px;align-items:stretch;overflow-x:auto;position:relative}
    /* 镜头轨标题块（镜头轨 + 成片库 + 添加分镜 / 全选 / 全不选）**冻结**在左侧：
       横向滚动卡片时这一块不动（position:sticky），背景要不透明才能盖住滑过来的卡片。
       sticky 的 left:0 是贴着滚动容器的 padding 外沿算的，左边那 16px 会漏出滑过去的卡片，
       所以用等量的负外边距 + 正内边距把背景垫到最左边（内容位置不变，
       margin-left 必须与 .h3sd-track 的 padding-left 相等），冻结时 left 也要等量左移，
       否则会停在 16px 处、左边漏出一条滑过去的卡片。 */
    .h3sd-track-head{position:sticky;left:-16px;z-index:3;display:flex;flex-direction:column;justify-content:center;gap:6px;flex:none;margin-left:-16px;padding-left:16px;padding-right:12px;border-right:1px solid #26384a;background:#101820}
    .h3sd-track-head strong{font-size:13px}.h3sd-track-head small{color:var(--h3sd-muted);font-size:11px}
    .h3sd-track-title-row{display:flex;align-items:center;gap:8px}
    .h3sd-track-head .h3sd-mini-row{display:flex;gap:5px}
    .h3sd-shotcard{position:relative;flex:none;width:176px;padding:9px 10px;border:1px solid #2c4250;border-radius:9px;background:#131d25;cursor:pointer;display:grid;gap:4px}
    .h3sd-shotcard:hover{border-color:#40606f}.h3sd-shotcard.active{border-color:var(--h3sd-cyan);background:#16262f;box-shadow:0 0 0 1px #65c8d844}
    /* 镜头轨卡片：来源徽标 + 自定分镜浅黄边框 + 冲突红框。
       边框优先级（同一张卡片上，靠「后写的覆盖先写的」生效）：
       冲突红 > 选中态青 > 自定浅黄 > 默认深色。 */
    .h3sd-shotcard.own{border-color:#c8a44a}
    .h3sd-shotcard.active{border-color:var(--h3sd-cyan)}
    .h3sd-shotcard.conflict{border-color:var(--h3sd-danger)}
    .h3sd-shotcard-top{padding-right:52px}
    .h3sd-shotcard-badge{position:absolute;top:6px;right:8px;padding:1px 6px;border:1px solid #2f4552;border-radius:999px;background:#1b2831;color:#9fb2bd;font:700 9px/1.5 "Microsoft YaHei UI","Segoe UI",sans-serif;pointer-events:none}
    .h3sd-shotcard.own .h3sd-shotcard-badge{border-color:#6d5a2f;background:#2c2617;color:#e9c47f}
    .h3sd-shotcard-top{display:flex;align-items:center;gap:7px}.h3sd-shotcard-index{font:700 11px ui-monospace,Consolas;color:var(--h3sd-cyan)}
    .h3sd-shotcard strong{font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-shotcard small{color:var(--h3sd-muted);font-size:10px}
    .h3sd-shotcard-actions{display:flex;gap:4px;margin-top:4px}
    .h3sd-mini{border:1px solid #33495a;border-radius:5px;background:#182631;color:#b7c6ce;padding:2px 7px;font-size:11px;cursor:pointer;line-height:1.4}
    .h3sd-mini:hover{border-color:var(--h3sd-cyan);color:#9fe9f5}.h3sd-mini.danger:hover{border-color:var(--h3sd-danger);color:#f3a3a3}.h3sd-mini[disabled]{opacity:.35;cursor:not-allowed}
    .h3sd-plan-check{display:inline-flex;align-items:center;gap:4px;color:var(--h3sd-muted);font-size:10px;cursor:pointer}.h3sd-plan-check input{accent-color:var(--h3sd-cyan)}
    .h3sd-stage{min-height:0;display:grid;grid-template-columns:minmax(330px,400px) minmax(380px,1fr) minmax(280px,340px);gap:1px;background:var(--h3sd-line)}
    .h3sd-assets,.h3sd-editor,.h3sd-inspector{min-width:0;min-height:0;background:var(--h3sd-panel);overflow:auto}
    .h3sd-section-head{position:sticky;top:0;z-index:3;padding:14px 16px 10px;background:#151e27ed;backdrop-filter:blur(8px);border-bottom:1px solid #283b48}
    .h3sd-section-head strong{display:block}.h3sd-section-head small{color:var(--h3sd-muted)}
    .h3sd-section-title-row{display:flex;align-items:center;gap:8px}
    .h3sd-tabs{display:flex;gap:5px;margin-top:10px;flex-wrap:wrap;align-items:center}.h3sd-tab{border:1px solid #334a5b;border-radius:6px;background:#18242d;color:var(--h3sd-muted);padding:6px 9px;cursor:pointer}.h3sd-tab.active{color:var(--h3sd-bone);border-color:var(--h3sd-cyan);background:#203744}
    .h3sd-library-row{display:flex;gap:5px;margin-top:8px}
    .h3sd-library-count{border:1px solid #3b5a6b;border-radius:6px;background:#152733;color:#7ce9f8;padding:6px 10px;cursor:pointer;font-size:11px}
    .h3sd-library-count:hover{border-color:var(--h3sd-cyan)}
    .h3sd-asset-list{padding:10px;display:grid;gap:8px}
    .h3sd-asset-card{position:relative;display:grid;grid-template-columns:92px minmax(0,1fr) auto;gap:10px;min-height:104px;padding:8px;border:1px solid #2b414f;border-radius:8px;background:#111a21;box-shadow:inset 4px 0 0 #293e4a}
    .h3sd-asset-card.enabled{box-shadow:inset 4px 0 0 var(--h3sd-cyan)}.h3sd-asset-card.audio.enabled{box-shadow:inset 4px 0 0 var(--h3sd-audio)}
    .h3sd-thumb{width:92px;height:88px;display:grid;place-items:center;border-radius:6px;background:#202c35;color:#6f818d;overflow:hidden;font:700 12px ui-monospace,Consolas}
    .h3sd-thumb img,.h3sd-thumb video{width:100%;height:100%;object-fit:cover;display:block}
    .h3sd-asset-copy{min-width:0}.h3sd-asset-copy strong,.h3sd-asset-copy small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.h3sd-asset-copy small{color:var(--h3sd-muted);margin-top:2px}
    .h3sd-notice{display:flex;gap:8px;align-items:flex-start;margin:0 10px 8px;padding:8px 9px;border:1px solid #6b5326;border-radius:8px;background:#2c2415;color:#e9c583;font-size:11px;line-height:1.55}
    .h3sd-notice.info{border-color:#2f5568;background:#13242e;color:#8fd4e6}
    /* 冲突提示：**只把边框改成红色**，字体颜色与背景颜色保持现状不变。 */
    .h3sd-notice.h3sd-conflict-notice{display:grid;gap:6px;border-color:var(--h3sd-danger)}
    .h3sd-conflict-row{display:grid;gap:3px}
    .h3sd-conflict-guide{color:#9fb2bd}
    /* 出错的设置框：只改控件边框，标签与背景不动。 */
    .h3sd-field-error .h3sd-select{border-color:var(--h3sd-danger)}
    .h3sd-editor-notice{margin:6px 0 8px}
    .h3sd-notice b{color:#ffe0a4;font-weight:700}.h3sd-notice.info b{color:#a9e7f7}
    .h3sd-notice button{flex:none;margin-top:1px;border:1px solid #7a5f2c;border-radius:6px;background:#3a2f19;color:#ffd894;padding:3px 8px;font-size:11px;cursor:pointer}
    .h3sd-notice.info button{border-color:#37647a;background:#173442;color:#9fe9f5}
    .h3sd-asset-copy select{margin-top:6px}
    .h3sd-upload{margin-top:6px;border:0;padding:0;background:none;color:var(--h3sd-cyan);cursor:pointer;font-size:11px}
    .h3sd-upload-remove{margin-left:10px;color:var(--h3sd-danger)}
    .h3sd-prompt.h3sd-prompt-global{min-height:34px}
    .h3sd-preview{margin:0 12px 12px;padding:10px;max-height:340px;overflow:auto;border:1px solid #2d424f;border-radius:8px;background:#0e171d;color:#c6d4db;font:12px/1.6 ui-monospace,Consolas;white-space:pre-wrap;word-break:break-word}
    .h3sd-inline-check{display:flex;align-items:center;gap:5px;margin-top:6px;color:var(--h3sd-muted);font-size:11px}.h3sd-inline-check input{accent-color:var(--h3sd-cyan)}
    .h3sd-stray-note{display:flex;align-items:center;gap:8px;margin:-2px 0 6px;padding:4px 8px;border:1px solid #6b4a2a;border-radius:6px;background:#2a2015;color:#e2b071;font-size:11px}
    .h3sd-stray-note span{flex:1;min-width:0}
    .h3sd-stray-note button{flex:0 0 auto;font-size:11px;padding:2px 8px}
    .h3sd-toggle{align-self:start;width:38px;height:20px;border:1px solid #435866;border-radius:12px;background:#29343c;cursor:pointer;position:relative}
    .h3sd-toggle:after{content:"";position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:50%;background:#788995;transition:.15s}
    .h3sd-toggle.on{background:#285f67;border-color:#4eb9c9}.h3sd-toggle.on:after{left:19px;background:#dffbff}
    .h3sd-editor{padding:16px 20px}.h3sd-modebar{display:flex;gap:6px;margin-bottom:12px;flex-wrap:wrap}
    .h3sd-mode{border:1px solid #334957;border-radius:6px;background:#16222b;color:var(--h3sd-muted);padding:7px 12px;cursor:pointer}
    .h3sd-mode.active{color:#0d151a;background:var(--h3sd-cyan);border-color:var(--h3sd-cyan);font-weight:700}
    /* 续镜基准：紧贴模式栏的一整行（菜单名 + 下拉 + 刷新）。
       竖向节奏和模式栏对齐，所以模式栏的下边距交给这一行来收。 */
    .h3sd-modebar{margin-bottom:10px}
    .h3sd-prev-take{display:flex;align-items:center;gap:8px;margin:0 0 12px;padding:6px 10px;border:1px solid #2d424f;border-radius:8px;background:#111c23}
    .h3sd-prev-take>label{flex:none;color:var(--h3sd-muted);font-size:12px;white-space:nowrap;letter-spacing:.02em}
    .h3sd-prev-take .h3sd-select{flex:1 1 auto;min-width:0;height:26px;padding:0 6px;font-size:12px}
    .h3sd-prev-take .h3sd-select:disabled{color:#6f808b;background:#152028;cursor:not-allowed}
    .h3sd-prev-take .h3sd-mini{flex:none}
    .h3sd-prev-take-note{flex:none;color:#c08a4a;font-size:11px;white-space:nowrap}
    .h3sd-prev-take-note:empty{display:none}
    .h3sd-take{display:flex;justify-content:space-between;align-items:end;gap:12px;margin-bottom:9px}.h3sd-take strong{font-size:16px}.h3sd-take input{width:220px}
    .h3sd-take span{color:var(--h3sd-muted);font-family:ui-monospace,Consolas;font-size:11px}
    /* 提示词框 = 透明 textarea（真正输入、真正画光标）+ 镜像高亮层（画可见文字）。
       两层必须逐像素同盒子：宽度差 1px 就会让断行点错位，光标就会跑到文字外面。
       背景画在 wrap 上，因为 textarea 会占掉一条滚动槽，镜像层要比 textarea 窄那条宽度。 */
    .h3sd-prompt-wrap{position:relative;isolation:isolate;border-radius:9px;background:#0f171d}
    .h3sd-prompt{position:relative;z-index:2;display:block;width:100%;min-height:34px;resize:vertical;border:1px solid #314754;border-radius:6px;background:transparent;color:transparent;caret-color:#fff;padding:6px 10px;font:13px/1.45 "Microsoft YaHei UI","Segoe UI",sans-serif;outline:none;scrollbar-gutter:stable}
    .h3sd-prompt::placeholder{color:#788995}.h3sd-prompt:focus{border-color:#79e9ff;box-shadow:0 0 0 2px #65c8d833}
    /* 运镜焦点的框只有一行高：占位文案一换行就把内容顶出一截，浏览器画一条竖滚动条，
       很难看。这里把滚动条藏掉（内容仍可用滚轮/方向键滚动），滚动槽也不再预留。 */
    .h3sd-prompt-nobar .h3sd-prompt{scrollbar-width:none;scrollbar-gutter:auto}
    .h3sd-prompt-nobar .h3sd-prompt::-webkit-scrollbar{width:0;height:0;display:none}
    .h3sd-highlight{position:absolute;z-index:1;inset:0;overflow:hidden;white-space:pre-wrap;overflow-wrap:break-word;border:1px solid transparent;border-radius:6px;color:var(--h3sd-bone);padding:6px 10px;font:13px/1.45 "Microsoft YaHei UI","Segoe UI",sans-serif;pointer-events:none}
    /* 素材片不能用粗体：粗体字宽和 textarea 里的原文对不上，含 @别名 的行会整行横移。
       改用下划线做强调，字宽与原文保持一致。 */
    .h3sd-highlight .valid{color:#64e9ff;background:#123f4d;border-radius:4px;text-decoration:underline;text-underline-offset:2px;text-decoration-color:#3f8497}.h3sd-highlight .valid.audio{color:var(--h3sd-audio);background:#4b321f;text-decoration-color:#8a6437}.h3sd-highlight .invalid{color:#ff8585;background:#4a2026;border-radius:4px;text-decoration:underline wavy #ff6868}
    /* 内联块（台词块／画面文字块）：定界符是**零宽**的（一个像素都不占），
       内容整块带底色。框内尽量简洁：只显示台词原文，靠底色区分，不显示任何标记。
       **不能用粗体、边框、内边距** —— 任何改变字宽的写法都会让光标与可见文字错位。 */
    .h3sd-highlight .h3sd-block-delim{color:transparent}
    .h3sd-highlight .h3sd-block-chip{border-radius:4px;text-decoration:underline;text-underline-offset:2px}
    .h3sd-highlight .h3sd-block-dialogue{background:#16382f;color:#a7ecd0;text-decoration-color:#3c7a67}
    .h3sd-highlight .h3sd-block-visible_text{background:#37311d;color:#f0dfa4;text-decoration-color:#8a7a37}
    /* 块的参数浮层：点块弹出来。挂在编辑器里，重画编辑器时跟着被清掉。 */
    .h3sd-popover{position:fixed;z-index:1000040;width:min(420px,calc(100vw - 24px));box-sizing:border-box;padding:12px;border:1px solid #426173;border-radius:10px;background:#101a22;box-shadow:0 18px 48px #000b}
    .h3sd-popover .h3sd-drawer-grid{padding:0}
    .h3sd-popover-foot{display:flex;align-items:center;gap:10px;margin-top:10px;padding-top:10px;border-top:1px solid #24333d}
    .h3sd-block-tools{margin:-2px 0 8px}
    /* 块提示行：光标在块里时提示「Esc 退出块输入」，操作完闪一下结果。 */
    .h3sd-block-hint{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--h3sd-muted);font-size:11px;line-height:1.4}
    .h3sd-block-hint.on{color:var(--h3sd-cyan)}
    .h3sd-block-hint.flash{color:#ffd27a}
    /* @素材菜单：挂到 body 上用 fixed 定位，所以自带字体与盒模型。 */
    .h3sd-mentions{position:fixed;z-index:1000030;display:grid;max-height:230px;overflow:auto;border:1px solid #426173;border-radius:8px;background:#111c24;box-shadow:0 14px 40px #000a;color:var(--h3sd-bone);font:13px/1.45 "Microsoft YaHei UI","Segoe UI",sans-serif}
    .h3sd-mentions[hidden]{display:none}
    .h3sd-mentions,.h3sd-mentions *{box-sizing:border-box}
    .h3sd-mention{display:grid;grid-template-columns:42px minmax(0,1fr) auto;align-items:center;gap:9px;width:100%;padding:8px 10px;border:0;border-bottom:1px solid #22333f;background:transparent;color:var(--h3sd-bone);text-align:left;cursor:pointer;font:inherit}
    .h3sd-mention:hover{background:#1a2b35}.h3sd-mention small{color:var(--h3sd-muted)}
    .h3sd-mention-media{width:42px;height:32px;border-radius:4px;overflow:hidden;background:#1d2a33;display:grid;place-items:center;font:700 10px ui-monospace,Consolas;color:#7f929e}
    .h3sd-mention-media img,.h3sd-mention-media video{width:100%;height:100%;object-fit:cover}
    .h3sd-controls{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-top:12px;align-items:start}
    .h3sd-controls-2{grid-template-columns:1fr 1fr}
    .h3sd-field label{display:flex;align-items:center;gap:4px;margin-bottom:4px;color:var(--h3sd-muted);font-size:11px;line-height:1.4}
    .h3sd-select,.h3sd-input,.h3sd-smalltext{width:100%;border:1px solid #314754;border-radius:6px;background:#121c24;color:var(--h3sd-bone);padding:8px;line-height:1.4;outline:none}
    .h3sd-select,.h3sd-input{height:34px}
    .h3sd-smalltext{min-height:64px;resize:vertical}
    /* 参数框里的备注：控件下方的说明文字，跟着控件走，不另起一行。 */
    .h3sd-drawer{margin-top:12px;border:1px solid #2d424f;border-radius:8px;background:#111a21}.h3sd-drawer summary{padding:10px 12px;cursor:pointer;color:var(--h3sd-cyan)}
    .h3sd-drawer-grid{display:grid;grid-template-columns:1fr 1fr;gap:9px;padding:0 12px 12px;align-items:start}
    .h3sd-inspector{padding-bottom:18px}.h3sd-inspector-body{display:grid;gap:12px;align-content:start;padding:12px}
    .h3sd-param{margin-bottom:11px}.h3sd-param label{display:flex;align-items:center;gap:4px;color:var(--h3sd-muted);font-size:11px;line-height:1.4;margin-bottom:4px}
    .h3sd-override{display:flex;align-items:center;gap:8px}.h3sd-override input[type=checkbox]{accent-color:var(--h3sd-cyan)}
    .h3sd-meter{padding:11px;border:1px solid #324957;border-radius:8px;background:#111a21}.h3sd-meter strong{display:block;color:var(--h3sd-cyan);font:700 19px ui-monospace,Consolas}.h3sd-meter p{margin:4px 0 0;color:var(--h3sd-muted)}
    .h3sd-results{margin:0;padding:12px 0 0;border-top:1px solid #2d414f}.h3sd-results-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}.h3sd-results-head strong{font-size:13px}.h3sd-results-head small{color:var(--h3sd-muted)}
    .h3sd-result-empty{padding:16px 10px;border:1px dashed #3a5060;border-radius:8px;color:var(--h3sd-muted);text-align:center;background:#101820}
    .h3sd-result-card{padding:8px;border:1px solid #365161;border-radius:9px;background:#0e171d}.h3sd-result-card video{display:block;width:100%;max-height:200px;border-radius:6px;background:#05090c}
    .h3sd-result-meta{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:8px}.h3sd-result-name{min-width:0;color:#b9c8cf;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-result-download{flex:none;padding:5px 8px;border:1px solid #437386;border-radius:6px;color:#7ce9f8;text-decoration:none;background:#18303a}
    .h3sd-footer{display:grid;grid-template-columns:minmax(0,1fr) minmax(340px,600px) auto auto;align-items:center;gap:18px;padding:0 20px;border-top:1px solid var(--h3sd-line);background:#0f171e}
    .h3sd-footer-info{display:flex;gap:18px;color:var(--h3sd-muted)}.h3sd-footer-info b{color:var(--h3sd-bone)}
    .h3sd-progress{min-width:260px;display:grid;grid-template-columns:minmax(160px,auto) minmax(130px,280px);align-items:center;gap:12px}
    .h3sd-progress-stack{display:grid;gap:5px;min-width:0}
    /* 底栏两条进度条共用同一套**固定列宽**：标签(128)｜进度条(自适应)｜百分比(42)。
       之前标签列是 minmax(88px,auto)，跟着内容走：上面一行文案短、下面一行长，
       两行的进度条起点和长度就错开了（用户反馈：上下两个进度条长度不一）。 */
    .h3sd-progress-stack .h3sd-progress{min-width:0;grid-template-columns:128px minmax(70px,1fr) 42px;gap:8px}
    .h3sd-progress-stack .h3sd-progress-copy{font-size:11px}
    .h3sd-progress-pct{color:var(--h3sd-muted);font:700 11px ui-monospace,Consolas;text-align:right;white-space:nowrap}
    .h3sd-progress-stack .h3sd-progress-track{height:5px}
    .h3sd-progress-copy{min-width:0;display:flex;align-items:baseline;justify-content:space-between;gap:10px}.h3sd-progress-copy b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.h3sd-progress-copy small{color:var(--h3sd-muted);font:700 11px ui-monospace,Consolas}
    .h3sd-progress-track{display:block;height:6px;border-radius:6px;background:#243945;overflow:hidden}.h3sd-progress-track i{display:block;height:100%;border-radius:inherit;background:linear-gradient(90deg,#397d8b,var(--h3sd-cyan));box-shadow:0 0 14px #65c8d866;transition:width .2s ease}
    .h3sd-progress.failed .h3sd-progress-track i{background:var(--h3sd-danger);box-shadow:none}
    .h3sd-progress.compact{grid-column:1/-1;min-width:0;grid-template-columns:minmax(0,1fr) 130px;gap:8px}.h3sd-progress.compact .h3sd-progress-copy{font-size:11px}.h3sd-progress.compact .h3sd-progress-track{height:4px}
    .h3sd-model-panel{margin:0;padding:10px;border:1px solid #2d424f;border-radius:8px;background:#111a21}
    .h3sd-model-panel>strong{display:block;margin-bottom:8px;color:var(--h3sd-cyan);font-size:12px}
    .h3sd-model-list{margin:8px 0 0;padding:0;list-style:none;display:grid;gap:4px}
    .h3sd-model-list li{display:grid;grid-template-columns:1fr auto;gap:8px;align-items:center;font:11px/1.5 ui-monospace,Consolas;color:var(--h3sd-muted)}
    .h3sd-model-list li b{color:#b9c8cf;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .h3sd-model-list li span{white-space:nowrap}
    .h3sd-model-list li.missing b{color:#f0a0a0}.h3sd-model-list li.missing span{color:#f0a0a0}
    .h3sd-model-list li.ok span{color:var(--h3sd-ok)}
    .h3sd-run{min-width:142px;padding:11px 18px;border:1px solid #c8862f;border-radius:8px;background:linear-gradient(180deg,#ffc46b,#e9a13c);color:#241703;font-weight:700;cursor:pointer}
    .h3sd-run:hover{filter:brightness(1.08)}
    /* 停止生成：红色实心按钮（取主题的 danger 色系），与黄色「开始生成」成对出现。 */
    .h3sd-run.stop{border-color:#b04a4a;background:linear-gradient(180deg,#ef8a8a,#d15656);color:#2a0f0f}
    .h3sd-run[disabled]{opacity:.5;cursor:not-allowed}
    .h3sd-timers{display:grid;gap:5px;min-width:104px;font:11px/1.4 ui-monospace,Consolas;color:var(--h3sd-muted)}
    .h3sd-timers>span{display:flex;justify-content:space-between;gap:10px;white-space:nowrap}
    .h3sd-timers b{color:var(--h3sd-bone);font-weight:600}
    .h3sd-timers i{font-style:normal}
    .h3sd-project-dirty{padding:2px 7px;border:1px solid #6d5a2f;border-radius:999px;background:#2c2617;color:#e9c47f;font:11px/1.4 "Microsoft YaHei UI","Segoe UI",sans-serif;white-space:nowrap}
    .h3sd-project-dirty[hidden]{display:none}
    .h3sd-empty-line{margin:2px 0 0;color:var(--h3sd-muted);font-size:11px;line-height:1.6}
    /* 主体清单：逐条添加（名称 / 类型 / 描述 / 绑定的参考图） */
    .h3sd-usage-panel{margin:10px 0;padding:10px 12px;border:1px solid #2b414f;border-radius:10px;background:#0e171d;display:grid;gap:8px}
    .h3sd-usage-head{display:flex;align-items:center;gap:6px}
    .h3sd-usage-head strong{font-size:12px;color:var(--h3sd-cyan)}
    .h3sd-usage-head .h3sd-mini{margin-left:auto}
    .h3sd-subject-list{display:grid;gap:9px}
    .h3sd-subject-wrap{display:grid;gap:6px;padding:8px;border:1px solid #223644;border-radius:8px;background:#0b141a}
    .h3sd-subject-row{display:grid;grid-template-columns:104px 148px minmax(0,1fr) auto;gap:8px;align-items:start}
    .h3sd-subject-name{display:grid;grid-template-columns:18px minmax(0,1fr);gap:5px;align-items:center}
    .h3sd-subject-index{font:11px/1.4 ui-monospace,Consolas;color:var(--h3sd-muted);text-align:right}
    .h3sd-subject-row .h3sd-input{height:34px;font-size:13px;line-height:1.45}
    .h3sd-subject-row .h3sd-select{height:34px;font-size:13px}
    .h3sd-subject-row .h3sd-prompt{min-height:34px;font-size:13px;line-height:1.45}
    .h3sd-subject-pictures{display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0}
    .h3sd-subject-pictures-label{color:var(--h3sd-muted);font-size:11px;line-height:1.4}
    .h3sd-subject-chips{display:flex;align-items:center;gap:5px;flex-wrap:wrap;min-width:0}
    .h3sd-picker-inline{width:auto}
    .h3sd-picker-inline .h3sd-picker-field{min-height:26px;padding:2px 8px;font-size:11px}
    .h3sd-usage-empty{color:var(--h3sd-muted);font-size:11px;line-height:1.6}
    .h3sd-subject-warn{color:#e9c47f;font-size:11px;line-height:1.4}
    .h3sd-subject-warn[hidden]{display:none}
    /* 素材引用输入框：点一下展开下拉清单，可多选 */
    .h3sd-picker{position:relative}
    .h3sd-picker-field{display:flex;flex-wrap:wrap;align-items:center;gap:5px;min-height:34px;padding:4px 8px;border:1px solid #314754;border-radius:6px;background:#121c24;color:var(--h3sd-bone);font-size:12px;line-height:1.4;cursor:pointer}
    .h3sd-picker-field:hover{border-color:#79e9ff}
    .h3sd-picker-field.empty{color:var(--h3sd-muted)}
    .h3sd-picker-chip{display:inline-flex;align-items:center;gap:4px;max-width:190px;padding:1px 4px 1px 7px;border:1px solid #3f6b7a;border-radius:5px;background:#14313a;color:#9fe9f5;font-size:11px}
    .h3sd-picker-chip>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .h3sd-picker-chip .h3sd-mini{padding:0 5px;line-height:1.5}
    /* 主体参考的素材清单：同样挂到 body 上用 fixed 定位，免得被编辑区裁掉或被后面的面板压住。 */
    .h3sd-picker-menu{position:fixed;z-index:1000030;display:grid;gap:6px;max-height:260px;overflow:auto;padding:8px;border:1px solid #426173;border-radius:8px;background:#111c24;box-shadow:0 14px 40px #000a;color:var(--h3sd-bone);font:13px/1.45 "Microsoft YaHei UI","Segoe UI",sans-serif}
    .h3sd-picker-menu[hidden]{display:none}
    .h3sd-picker-menu,.h3sd-picker-menu *{box-sizing:border-box}
    .h3sd-picker-item{display:grid;grid-template-columns:42px minmax(0,1fr) auto;gap:9px;align-items:center;width:100%;padding:6px 8px;border:1px solid #2f4757;border-radius:6px;background:#101c24;color:var(--h3sd-bone);text-align:left;cursor:pointer;font:inherit}
    .h3sd-picker-item.on{border-color:var(--h3sd-cyan);background:#14313a}
    .h3sd-picker-item[hidden]{display:none}
    .h3sd-picker-thumb{width:42px;height:32px;border-radius:4px;overflow:hidden;background:#1d2a33;display:grid;place-items:center;color:#7f929e;font:700 10px ui-monospace,Consolas}
    .h3sd-picker-thumb img,.h3sd-picker-thumb video{width:100%;height:100%;object-fit:cover}
    .h3sd-picker-copy{min-width:0}
    .h3sd-picker-copy strong,.h3sd-picker-copy small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-picker-copy strong{font-size:11px}
    .h3sd-picker-copy small{font-size:9px;color:var(--h3sd-muted)}
    .h3sd-picker-mark{font-size:10px;color:var(--h3sd-muted)}
    .h3sd-picker-item.on .h3sd-picker-mark{color:var(--h3sd-cyan)}
    .h3sd-mention-subject{display:grid;place-items:center;width:42px;height:32px;border-radius:4px;background:#17323c;color:#9fe9f5;font:700 11px ui-monospace,Consolas}
    .h3sd-asset-usage{color:var(--h3sd-cyan)!important}
    .h3sd-asset-subhead{margin:10px 0 4px;color:var(--h3sd-muted);font-size:11px;line-height:1.6}
    /* 分段提示词：每行 = 起始秒 / 结束秒 / 提示词 / 操作 */
    .h3sd-prompt-rows{display:grid;gap:8px}
    .h3sd-prompt-row{display:grid;grid-template-columns:84px 84px minmax(0,1fr) auto;gap:8px;align-items:start}
    .h3sd-prompt-cell{display:flex;align-items:center;gap:4px}
    .h3sd-num{padding:6px 8px;text-align:right}
    .h3sd-prompt-row-actions{display:flex;gap:4px;align-items:center}
    .h3sd-prompt-row .h3sd-prompt{min-height:34px}
    /* 左栏素材区：素材列表（缩略图 + @别名 + 文件名 + 开关） */
    .h3sd-material-row{display:grid;grid-template-columns:64px minmax(0,1fr) auto;gap:9px;align-items:center;padding:7px 8px;border:1px solid #2b414f;border-radius:8px;background:#111a21}
    .h3sd-material-row.on{border-color:#3f6b7a;box-shadow:inset 3px 0 0 var(--h3sd-cyan)}
    .h3sd-material-thumb{width:64px;height:52px;border-radius:6px;background:#202c35;color:#6f818d;overflow:hidden;display:grid;place-items:center;font:700 11px ui-monospace,Consolas}
    .h3sd-material-thumb.pick{cursor:pointer;border:1px solid #2b414f}
    .h3sd-material-thumb.pick:hover{border-color:var(--h3sd-cyan);background:#243440}
    .h3sd-material-thumb img,.h3sd-material-thumb video{width:100%;height:100%;object-fit:cover;display:block}
    .h3sd-material-copy{min-width:0}
    .h3sd-material-copy strong,.h3sd-material-copy small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-material-copy small{color:var(--h3sd-muted);font-size:10px;margin-top:2px}
    .h3sd-material-slot{color:var(--h3sd-cyan);font-size:10px}
    .h3sd-material-off{opacity:.55}
    .h3sd-material-cell{display:flex;align-items:center;gap:6px}
    /* 模型面板的红色横幅与标红下拉 */
    .h3sd-model-banner{margin:0 0 10px;padding:8px 9px;border:1px solid #6d3b3b;border-radius:8px;background:#2c1717;color:#f0a0a0;font-size:11px;line-height:1.6}
    .h3sd-select.h3sd-model-missing{border-color:#8a4a4a;color:#f0a0a0}
    .h3sd-model-flash{outline:2px solid var(--h3sd-cyan);outline-offset:2px}
    /* 帮助抽屉：段落级长说明都搬到这里 */
    .h3sd-help{position:fixed;right:18px;top:70px;z-index:1000005;width:min(430px,calc(100vw - 36px));max-height:72vh;overflow:auto;border:1px solid #354e5d;border-radius:12px;background:#111a22;color:#c6d4db;box-shadow:0 24px 70px #000c;padding:14px 16px}
    .h3sd-help h3{margin:0 0 10px;font-size:14px;color:var(--h3sd-cyan)}
    .h3sd-help section{margin-bottom:12px}
    .h3sd-help section strong{display:block;font-size:12px;color:#edf2f4;margin-bottom:4px}
    .h3sd-help p{margin:0;font-size:11px;line-height:1.7;color:#9fb0ba}
    /* 右栏所有框体：宽度一致、间距一致（外边距交给 grid 的 gap）。 */
    .h3sd-inspector-body>*{margin:0}
    /* 「跟随全局」勾选框：放在标题行里（标题 + 问号 + 勾选框），
       控件因此能占满整行 —— 两个参数框的左右边缘因此严格对齐。 */
    .h3sd-follow{flex:0 0 auto;width:12px;height:12px;margin:0;accent-color:var(--h3sd-cyan);cursor:pointer}
    /* 整行占位：两个参数框的最后一项（参考素材策略）占满整行。 */
    .h3sd-span-all{grid-column:1/-1}
    /* 声音抽屉：句数徽标（官方 1–4 / 1–3 句口径）、文本框 + 「写 N/A」、逐路保留标记。 */
    .h3sd-sentcount{flex:0 0 auto;margin-left:auto;font:700 10px/1 ui-monospace,Consolas;color:var(--h3sd-muted);border:1px solid #2e4252;border-radius:999px;padding:2px 6px}
    .h3sd-sentcount.over{color:#ffce8a;border-color:#7a5f2c;background:#2c2415}
    .h3sd-sound-box{display:grid;gap:6px;justify-items:start}
    /* 两段声音的文本框：默认一行（省高度），需要时自己往下拖。 */
    .h3sd-sound-box .h3sd-smalltext{min-height:0}
    /* 参考来源那一格：下拉 + 说明 + 告警都在同一格，不单独占一整行。 */
    .h3sd-source-audio{display:grid;gap:5px;width:100%}
    .h3sd-smalltext:disabled{opacity:.5;cursor:not-allowed}
    .h3sd-btn-mini{height:26px;padding:0 8px;font-size:11px;cursor:pointer;border:1px solid #3a5566;border-radius:6px;background:#16242e;color:var(--h3sd-muted)}
    .h3sd-btn-mini:hover{color:var(--h3sd-bone);border-color:var(--h3sd-cyan)}
    .h3sd-btn-mini:disabled{opacity:.45;cursor:not-allowed}
    .h3sd-audio-marks{display:grid;gap:6px;width:100%}
    .h3sd-audio-mark-row{display:grid;grid-template-columns:auto minmax(0,1fr) minmax(128px,.9fr);gap:8px;align-items:center;padding:6px 8px;border:1px solid #2d424f;border-radius:6px;background:#0f181f}
    .h3sd-audio-token{font:700 11px/1 ui-monospace,Consolas;color:var(--h3sd-audio)}
    .h3sd-audio-role{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--h3sd-muted);font-size:11px}
    .h3sd-audio-lock{text-align:right;font:11px/1 ui-monospace,Consolas;color:var(--h3sd-ok)}
    .h3sd-audio-note{color:var(--h3sd-muted);font-size:11px;line-height:1.6}
    /* A 段的素材派生块：contents 让它不生成盒子，里面的 field 直接落在抽屉两列里，
       但可以整块重绘（素材变了要跟着变，又不能把 B/C 的输入一起重建）。 */
    .h3sd-audio-source{display:contents}
    /* 编辑器顶部的原声告警同理：可整块重绘，但不改变编辑区的行间距。 */
    .h3sd-audio-notice{display:contents}
    /* 高级多参续镜（段间引导）的设置块：跟着衔接方式一起出现在两个参数框里。
       左右不留内边距：里面两列的左右边缘必须与上面九项严格对齐。 */
    .h3sd-context-block{grid-column:1/-1;display:grid;grid-template-columns:1fr 1fr;gap:9px;padding:9px 0;border:1px solid #2d424f;border-radius:8px;background:#0e171d}
    .h3sd-context-block>strong{grid-column:1/-1;color:var(--h3sd-cyan);font-size:11px}
    /* 二采设置入口与弹窗：共用 confirm-card 外壳，只把卡片加宽成两列参数网格。 */
    .h3sd-second-pass-bar{display:flex;justify-content:flex-start;margin-bottom:8px}
    .h3sd-second-pass-card{width:min(760px,calc(100vw - 48px));max-height:calc(100vh - 48px);grid-template-rows:auto minmax(0,1fr) auto}
    .h3sd-modal-heading{display:inline-flex;align-items:center;gap:8px}
    .h3sd-second-pass-body{white-space:normal;padding:14px 18px;overflow:auto}
    .h3sd-second-pass-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px 14px}
    .h3sd-second-pass-grid .h3sd-label{min-width:126px}
    .h3sd-second-pass-adv{grid-column:1/-1;display:grid;gap:10px;margin-top:4px;padding:10px 12px;border:1px solid #2d424f;border-radius:8px;background:#0e171d}
    .h3sd-second-pass-adv>summary{cursor:pointer;color:var(--h3sd-cyan);font-size:12px;font-weight:700}
    .h3sd-second-pass-estimate{grid-column:1/-1;color:var(--h3sd-cyan);font:11px/1.5 ui-monospace,Consolas}
    @media(max-width:760px){.h3sd-second-pass-grid{grid-template-columns:1fr}}
    @media(max-width:1050px){.h3sd-context-block{grid-template-columns:1fr}}
    @media(max-width:1200px){.h3sd-title,.h3sd-shot-id{display:none}}
    @media(max-width:1050px){.h3sd-stage{grid-template-columns:320px 1fr}.h3sd-inspector{grid-column:1/-1;max-height:240px}.h3sd-controls{grid-template-columns:1fr 1fr}.h3sd-prompt-row{grid-template-columns:78px 78px minmax(0,1fr) auto}.h3sd-footer{grid-template-columns:minmax(0,1fr) minmax(300px,1fr) auto auto}.h3sd-footer-info span:last-child{display:none}}
    @media(max-width:760px){.h3sd-page{grid-template-rows:56px auto 1fr 56px}.h3sd-topbar{grid-template-columns:1fr auto}.h3sd-topbar-center{display:none}.h3sd-footer{grid-template-columns:minmax(0,1fr) auto;padding:0 10px}.h3sd-footer-info{display:none}.h3sd-progress{min-width:0;grid-template-columns:1fr}.h3sd-progress-stack .h3sd-progress{grid-template-columns:minmax(0,1fr) 42px}.h3sd-progress-track{display:none}.h3sd-timers{display:none}.h3sd-prompt-row{grid-template-columns:1fr 1fr}.h3sd-prompt-row .h3sd-prompt-wrap{grid-column:1/-1}.h3sd-prompt-row-actions{grid-column:1/-1}.h3sd-help{right:10px;left:10px;width:auto}}
  `);
}

/* ------------------------------------------------------------------------ */
/* 运行状态                                                                  */
/* ------------------------------------------------------------------------ */
/* ------------------------------------------------------------------------ */
/* 进度阶段                                                                  */
/* ------------------------------------------------------------------------ */

/**
 * 一镜的链路阶段与权重。
 *
 * 排队 0% → 加载权重 10% → 条件构建 15% → 一采 40%（到 55%）
 * → 放大 5%（55–60%）→ 二采精修 20%（60–80%）→ 解码 5%（85%）→ 落盘 5%（95%）→ 完成 100%。
 * 一采用 progress_state 的 value/max 换算；55–80% 由二采自定义事件驱动
 * （二采关闭时直接由一采 55% 走到解码 85%，表现与原来一致）。
 * **全部阶段走完才到 100%**。
 */
const SHOT_STAGES = {
  queue: { label: "正在排队", percent: 0 },
  load: { label: "正在加载权重", percent: 10 },
  condition: { label: "正在构建条件", percent: 15 },
  sample: { label: "正在生成画面", percent: 15, span: 40 },
  upscale: { label: "正在放大潜在空间", percent: 55, span: 5 },
  refine: { label: "正在二采精修", percent: 60, span: 20 },
  decode: { label: "正在解码音画", percent: 85 },
  write: { label: "正在落盘", percent: 95 },
  done: { label: "生成完成", percent: 100 },
};
/** 由二采事件驱动的阶段：原生 sample 回退不许把它们盖回去。 */
const SECOND_PASS_EVENT_STAGES = new Set(["upscale", "refine"]);

/**
 * 导出节点（落盘那一环）的 id 特征。
 *
 * 这一环跑完＝这一镜的片子已经落盘＝这一镜完成。
 *
 * @param {string|number} nodeId 节点 id
 * @returns {boolean} 是不是导出节点
 */
function isExporterNodeId(nodeId) {
  const id = String(nodeId || "").toLowerCase();
  return id.includes("quality_master") || id.includes("exporter");
}

/**
 * 从 progress_state 的节点表里判断**某一镜**处在哪个阶段。
 *
 * 建图时节点按 ``shot<N>_角色`` 命名（见 control_desk_graph.py）：
 * runtime / director / generator / duration_trim / quality_master_exporter。
 *
 * 坑：ComfyUI 的 progress_state 只过滤掉 pending 的节点，**跑完的节点会一直留在表里**
 * （见 comfy_execution/progress.py 的 _send_progress_state）。
 * 所以必须按镜号过滤、只看当前这一镜的节点：
 * 否则第一镜的 exporter 一跑完，write 就永远为真，
 * 后面每一镜都被判成「正在落盘 95%」，本镜进度条再也回不到 0。
 *
 * @param {object} nodes    progress_state 里的节点表
 * @param {number} shotIndex 只看这一镜的节点；0 表示不限（整表）
 * @returns {string} 阶段键；判断不出来时返回空串
 */
function stageFromNodes(nodes, shotIndex = 0) {
  let write = false;
  let decode = false;
  let sample = false;
  let condition = false;
  let load = false;
  for (const item of Object.values(nodes ?? {})) {
    // 只看当前这一镜的节点（节点 id 里带着镜号，见 shotIndexFromNodeId）。
    const owner = shotIndexFromNodeId(item?.node_id);
    if (shotIndex && owner && owner !== shotIndex) continue;
    const id = String(item?.node_id ?? "").toLowerCase();
    const max = Number(item?.max || 0);
    if (isExporterNodeId(item?.node_id)) {
      // 导出节点跑完＝这一镜已经落盘出片＝这一镜完成。
      if (String(item?.state || "") === "finished") return "done";
      write = true;
      continue;
    }
    if (id.includes("duration_trim") || id.includes("trim") || id.includes("decode")) {
      decode = true;
      continue;
    }
    if (id.includes("director")) {
      condition = true;
      continue;
    }
    if (id.includes("runtime") || id.includes("loader")) {
      load = true;
      continue;
    }
    if (max > 1) sample = true;
  }
  if (write) return "write";
  if (decode) return "decode";
  if (sample) return "sample";
  if (condition) return "condition";
  if (load) return "load";
  return "";
}

/**
 * 总进度：按**分镜完成数**算（已完成镜数 / 本次生成镜数）。
 *
 * @param {object} runtime 运行态
 * @returns {number} 0–100
 */
function completedPercent(runtime) {
  const steps = runtime?.plan?.steps ?? [];
  if (!steps.length) return Number(runtime?.percent || 0);
  const completed = runtime?.completedShots ?? {};
  // 只数**本次计划里**的镜号：completedShots 会累积上一轮的键，
  // 直接数它的长度会算出比 100% 还大的百分比。
  const planned = steps.map((item) => Number(item?.index)).filter(Boolean);
  const done = planned.filter((index) => completed[index]).length;
  return Math.min(100, (done / planned.length) * 100);
}

/**
 * 记下一镜已经出片。
 *
 * 总进度按「已完成镜数 / 本次生成镜数」算，所以出片事件是唯一的计数依据。
 *
 * @param {object} node 节点（运行态挂在上面）
 * @param {number} shotIndex 镜号
 */
function markShotCompleted(node, shotIndex) {
  const runtime = node?.__h3sdShotDeskRuntime;
  if (!runtime || !shotIndex) return;
  runtime.completedShots = runtime.completedShots ?? {};
  if (runtime.completedShots[shotIndex]) return;
  runtime.completedShots[shotIndex] = true;
  updateRuntime(runtime, { percent: completedPercent(runtime) });
}

function makeRuntime() {
  return {
    phase: "idle",
    percent: 0,
    shotPercent: 0,
    /** 当前这一镜处在哪个链路阶段（见 SHOT_STAGES）。 */
    stage: "queue",
    /** 当前这一镜的阶段百分比。 */
    stagePercent: 0,
    /** 已经出片的镜号：总进度按这个数算。 */
    completedShots: {},
    shotIndex: 0,
    plan: null,
    label: "待命",
    promptId: "",
    startedAt: "",
    /** 本轮提交成功的时刻（毫秒）：「全部镜」计时的起点。 */
    startedAtMs: 0,
    /** 当前这一镜开始跑的时刻（毫秒）：「本镜」计时的起点。 */
    shotStartedAtMs: 0,
    listeners: new Set(),
  };
}

function updateRuntime(runtime, changes) {
  Object.assign(runtime, changes);
  runtime.listeners.forEach((listener) => listener(runtime));
}

function runtimeIsActive(runtime) {
  // stopping 也是活跃态：正在中断时按钮仍然可点，但不要再发第二次 interrupt。
  return ["submitting", "queued", "running", "stopping"].includes(runtime.phase);
}

function subscribeRuntime(runtime, listener) {
  runtime.listeners.add(listener);
  return () => runtime.listeners.delete(listener);
}

function promptIdOf(detail) {
  return String(detail?.prompt_id || detail?.promptId || "");
}

/* ------------------------------------------------------------------------ */
/* 原生队列提交探针                                                          */
/* ------------------------------------------------------------------------ */

/**
 * 记录最近一次提交给原生队列的 prompt_id。
 *
 * 工作台的进度必须严格绑定到「我们自己提交的那一轮」：否则别的 prompt、
 * 或者上一轮跑完后迟到的收尾事件（executing{node:null}）都会把状态带偏，
 * 界面就会在「再次生成」之后跳出假的「保存中」。
 *
 * ComfyUI 0.44 的 /scripts/api.js 只是 window.comfyAPI.api.api 的转发壳，
 * 和主程序用的是同一个 api 实例，所以在这里包一层 queuePrompt
 * 就能拿到服务端返回的 prompt_id。
 */
let lastQueuedPromptId = "";

function installPromptIdProbe() {
  if (!api || typeof api.queuePrompt !== "function") return;
  if (api.__h3sdPromptIdProbe) return;
  const original = api.queuePrompt;
  api.queuePrompt = function (...args) {
    return Promise.resolve(original.apply(this, args)).then((result) => {
      if (result?.prompt_id) lastQueuedPromptId = String(result.prompt_id);
      return result;
    });
  };
  api.__h3sdPromptIdProbe = true;
}

/**
 * 把毫秒数格式化成 ``mm:ss``（超过一小时是 ``h:mm:ss``）。
 *
 * @param {number} ms 毫秒
 * @returns {string} 计时文本
 */
function formatElapsed(ms) {
  const total = Math.max(0, Math.floor(Number(ms || 0) / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  const mm = hours > 0 ? String(minutes).padStart(2, "0") : String(minutes);
  const ss = String(seconds).padStart(2, "0");
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`;
}

/**
 * 底栏两条计时的显示节点。
 *
 * 放在模块作用域：``renderTimers`` 是模块级函数，工作台打开时才把节点挂上来。
 */
let timerShotValue = null;
let timerAllValue = null;

/**
 * 渲染底栏的两条「已运行时间」。
 *
 * 「全部」＝从提交进队列算起（含排队等待）；
 * 「本镜」＝当前这一镜开始出进度算起。
 *
 * @param {object} current 运行态
 */
function renderTimers(current) {
  if (!timerShotValue || !timerAllValue) return;
  const now = Date.now();
  const totalStart = Number(current?.startedAtMs || 0);
  const shotStart = Number(current?.shotStartedAtMs || 0);
  timerAllValue.textContent = formatElapsed(totalStart ? now - totalStart : 0);
  timerShotValue.textContent = formatElapsed(shotStart ? now - shotStart : 0);
}

/**
 * 渲染进度条。
 *
 * @param {HTMLElement} container 进度条容器
 * @param {object} runtime         运行态
 * @param {boolean} compact        紧凑模式（节点上的小卡片用）
 */
function renderRuntime(container, runtime, compact = false) {
  const active = runtimeIsActive(runtime);
  const percent = Math.max(0, Math.min(100, Number(runtime.percent || 0)));
  const copy = el("span", "h3sd-progress-copy");
  copy.append(el("b", "", runtime.label || "等待生成"), el("small", "", `${Math.round(percent)}%`));
  const track = el("span", "h3sd-progress-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", runtime.label || "生成进度");
  track.setAttribute("aria-valuemin", "0");
  track.setAttribute("aria-valuemax", "100");
  track.setAttribute("aria-valuenow", String(Math.round(percent)));
  const bar = el("i");
  bar.style.width = `${active ? Math.max(2, percent) : percent}%`;
  track.append(bar);
  container.className = `h3sd-progress${compact ? " compact" : ""}${active ? " active" : ""}${runtime.phase === "failed" ? " failed" : ""}`;
  container.replaceChildren(copy, track);
}

/**
 * 渲染一条独立的进度条（底栏用：一条本镜、一条全部镜头）。
 *
 * 结构固定三格：**标签（固定宽）｜进度条（自适应）｜百分比（固定宽、右对齐）**。
 * 三格列宽都是固定的，两条进度条的起点、长度、百分比位置就完全对齐
 * （之前标签列按内容自适应，上下行文案长度不同 → 两条条一长一短）。
 *
 * 百分比单独占一格，不再塞进标签里：分镜进度条的百分比一度整个消失
 * （非采样阶段标签里没有数字、右边又被单独藏掉，一个数都看不到）。
 *
 * @param {HTMLElement} container 容器
 * @param {string} label     标签，例如「本镜 第 3 镜」
 * @param {number} percent   0–100
 * @param {boolean} active   是否正在运行
 * @param {boolean} failed   是否失败态（进度条标红，别让半截进度看着像还在跑）
 */
function renderProgressBar(container, label, percent, active, failed = false) {
  const value = Math.max(0, Math.min(100, Number(percent || 0)));
  const copy = el("span", "h3sd-progress-copy");
  copy.append(el("b", "", label));
  const track = el("span", "h3sd-progress-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", label);
  track.setAttribute("aria-valuemin", "0");
  track.setAttribute("aria-valuemax", "100");
  track.setAttribute("aria-valuenow", String(Math.round(value)));
  const bar = el("i");
  bar.style.width = `${active ? Math.max(2, value) : value}%`;
  track.append(bar);
  // 百分比单独一格：两条进度条的百分比上下对齐，读数时不用来回找。
  const pct = el("small", "h3sd-progress-pct", `${Math.round(value)}%`);
  container.className = `h3sd-progress mini${active ? " active" : ""}${failed ? " failed" : ""}`;
  container.replaceChildren(copy, track, pct);
}

/**
 * 订阅 ComfyUI 的原生队列事件，把运行阶段如实反映到进度条上。
 *
 * ComfyUI 0.44 的事件语义（源码 + 实测抓包确认，见 验收记录.md）：
 * - `execution_start` / `execution_success` / `execution_error` / `execution_interrupted`
 *   都带 prompt_id：分别是「本轮开始」「本轮全部执行完毕」「本轮出错」「本轮被中断」。
 * - `executing` 的 detail **不是消息体**，而是节点 id：
 *   节点开始执行 → detail = display_node || node；整轮执行完 → detail = null
 *   （服务端在 execute() 返回之后才发这一条）。它跟「保存文件」没有任何关系。
 * - `progress` / `progress_state` 带 prompt_id：采样进度，value/max 是数字不是对象。
 *
 * 关键点：
 * - 所有事件都按 prompt_id 严格归属，只接受「当前这一轮」的进度；
 *   本轮 prompt_id 由提交时 /prompt 响应里的 prompt_id 直接认领（见 installPromptIdProbe），
 *   还没认领时一律不接受结束类事件，
 *   否则别轮的收尾事件会串进来，把界面带偏。
 * - 采样进度换算成 0–92%，留 8% 给解码与落盘。
 */
function installRuntimeTracking(node, refreshEntry, onFinished) {
  if (node.__h3sdShotDeskRuntime) return node.__h3sdShotDeskRuntime;
  const runtime = makeRuntime();
  node.__h3sdShotDeskRuntime = runtime;
  /** 事件是否属于「当前这一轮」：本轮 prompt_id 必须已经绑定，且与事件里的完全一致 */
  const owns = (detail) => {
    const promptId = promptIdOf(detail);
    if (!promptId || !runtime.promptId) return false;
    return runtime.promptId === promptId;
  };
  /** 是否已经收到过「确实属于本轮」的事件（带 prompt_id 且匹配）。
   *  只有确认之后，无 prompt_id 的信号（如 executing 收尾）才允许收口本轮。 */
  let confirmed = false;
  /** 只从「本轮正在执行」的事件里认领 prompt_id；结束类事件绝不认领 */
  const bind = (detail) => {
    if (runtime.promptId) return;
    const promptId = promptIdOf(detail);
    if (promptId) runtime.promptId = promptId;
  };
  const accepts = (detail) => {
    if (!runtimeIsActive(runtime)) return false;
    if (!owns(detail)) return false;
    confirmed = true;
    return true;
  };
  const handlers = {
    execution_start: (event) => {
      const detail = event?.detail ?? {};
      if (!runtimeIsActive(runtime)) return;
      // 还没认领本轮时，用这一轮的 execution_start 兜底认领（正常情况下
      // 提交成功时就已经从 /prompt 响应里拿到了 prompt_id，这里只是兜底）。
      bind(detail);
      if (!accepts(detail)) return;
      updateRuntime(runtime, {
        phase: "running",
        label: "正在准备 H3 生成",
        stage: "load",
        stagePercent: SHOT_STAGES.load.percent,
        shotPercent: Math.max(runtime.shotPercent, SHOT_STAGES.load.percent),
      });
    },
    progress: (event) => {
      const detail = event?.detail ?? {};
      if (!runtimeIsActive(runtime)) return;
      bind(detail);
      if (!accepts(detail)) return;
      const maximum = Number(detail.max || 0);
      const value = Number(detail.value || 0);
      const ratio = maximum > 0 ? Math.min(1, value / maximum) : 0;
      // 采样进度属于某一个具体节点（detail.node 形如 12.0.0.shot3_generator），
      // 别的镜的采样进度不能拿来盖住当前镜的进度。
      const owner = shotIndexFromNodeId(detail.node);
      if (owner && runtime.shotIndex && owner !== runtime.shotIndex) return;
      // 当前这一镜已经出片（导出节点跑完）时，后到的采样事件不许把 100% 拉回采样中。
      if (runtime.stage === "done") return;
      // 二采事件优先级高于原生 sample 回退：别把「正在二采精修」盖回「正在生成画面」。
      if (SECOND_PASS_EVENT_STAGES.has(runtime.stage)) return;
      // 采样阶段占 40% 权重：条件构建 15% 起步，按 value/max 走到 55%。
      const samplerPercent = SHOT_STAGES.sample.percent + SHOT_STAGES.sample.span * ratio;
      updateRuntime(runtime, {
        phase: "running",
        label: runtime.shotIndex ? `正在生成第 ${runtime.shotIndex} 镜` : "H3 正在生成画面",
        stage: "sample",
        stagePercent: Math.max(runtime.stagePercent, samplerPercent),
        shotPercent: Math.max(runtime.shotPercent, samplerPercent),
        percent: completedPercent(runtime),
      });
    },
    progress_state: (event) => {
      const detail = event?.detail ?? {};
      if (!runtimeIsActive(runtime)) return;
      bind(detail);
      if (!accepts(detail)) return;
      // 展开子图的节点 id 形如 <前缀>.shot3_generator，从里面能读出镜号，
      // 于是「本镜进度」和「所有分镜总进度」都能算出来（用户反馈第 5 条）。
      //
      // 坑：ComfyUI 的 progress_state 里，普通节点「开始」时写的是 value=0/max=1，
      // 「结束」时写的是 value=max=1。只看 value/max 的话，几个加载节点一跑完
      // 本镜进度就会直接显示 100%（实际采样还没开始）。所以只有 max > 1 的节点
      // 才算真正的采样步数节点，其余节点只用来判断「哪一镜在忙」。
      const nodes = detail.nodes || {};
      const perShot = {};
      for (const item of Object.values(nodes)) {
        const index = shotIndexFromNodeId(item?.node_id);
        if (!index) continue;
        const value = Number(item?.value || 0);
        const max = Number(item?.max || 0);
        const state = String(item?.state || "");
        const bucket = perShot[index] || { value: 0, max: 0, stepped: false, busy: false, exported: false };
        if (max > 1) {
          bucket.value = Math.max(bucket.value, value);
          bucket.max = Math.max(bucket.max, max);
          bucket.stepped = true;
        }
        if (state === "running") bucket.busy = true;
        // 导出节点跑完＝这一镜的片子已经落盘＝这一镜完成。
        if (state === "finished" && isExporterNodeId(item?.node_id)) bucket.exported = true;
        perShot[index] = bucket;
      }
      // 总进度按**分镜完成数**算：已完成镜数 / 本次生成镜数。
      // 每完成一镜就 +1/N，不用等整轮跑完：
      // 导出节点不产 ui，ComfyUI 根本不会给它发 executed 事件
      // （execution.py 里只有 len(output_ui) > 0 才发），
      // 以前只能等 execution_success 再拉一次账本，于是总进度一直不动。
      for (const [index, item] of Object.entries(perShot)) {
        if (item.exported) markShotCompleted(node, Number(index));
      }
      // 当前镜头：优先取「正在采样」的那一镜，其次取「正在跑节点」的那一镜。
      // **已经出片的那一镜不再当当前镜**：它要停在自己的 100% 上，等下一镜开跑再切过去。
      let activeIndex = 0;
      for (const [index, item] of Object.entries(perShot)) {
        if (item.exported) continue;
        if (item.stepped && item.busy) activeIndex = Number(index);
      }
      if (!activeIndex) {
        for (const [index, item] of Object.entries(perShot)) {
          if (item.exported) continue;
          if (item.busy) activeIndex = Number(index);
        }
      }
      // 没有节点在跑：停在当前这一镜上（刚出完片的那一镜要显示 100%）。
      if (!activeIndex) activeIndex = runtime.shotIndex || 0;
      // 连当前镜都还没有：取表里编号最大的那一镜。
      if (!activeIndex) {
        activeIndex = Object.keys(perShot).map(Number).sort((a, b) => b - a)[0] || 0;
      }
      const nextShotIndex = activeIndex || runtime.shotIndex || 0;
      const shotChanged = Boolean(nextShotIndex) && nextShotIndex !== runtime.shotIndex;
      // 换镜（第一镜除外）要把「本镜」进度归零重来：
      // 第一镜的 95%/100% 不该带到第二镜身上。以前这里写的是 shotPercent，
      // 而它被上一镜的 write 阶段钉在 95，于是「重置」其实重置成了 95，
      // 看上去就是进度条永远停在高位。
      const switched = shotChanged && Boolean(runtime.shotIndex);
      // 当前处在哪个链路阶段：只看**这一镜**的节点。
      // 落盘 > 解码 > 采样 > 条件构建 > 加载权重。
      const stage = stageFromNodes(nodes, nextShotIndex) || (shotChanged ? "queue" : runtime.stage);
      // 二采事件优先级高于原生 sample 回退：只有落盘/解码/完成这些更靠后的阶段
      // 才能接过二采阶段，否则保留二采标签与百分比（用 Math.max 防回退）。
      if (!shotChanged && SECOND_PASS_EVENT_STAGES.has(runtime.stage)
        && !["write", "decode", "done"].includes(stage)) {
        updateRuntime(runtime, {
          shotIndex: nextShotIndex,
          stagePercent: Math.max(runtime.stagePercent, runtime.shotPercent),
          shotPercent: Math.max(runtime.stagePercent, runtime.shotPercent),
          percent: completedPercent(runtime),
          ...(shotChanged ? { shotStartedAtMs: Date.now() } : {}),
        });
        return;
      }
      const active = nextShotIndex ? perShot[nextShotIndex] : null;
      const sampling = active && active.stepped && active.max > 0
        ? Math.min(1, active.value / active.max)
        : 0;
      const shotPercent = stage === "sample"
        ? SHOT_STAGES.sample.percent + SHOT_STAGES.sample.span * sampling
        : (SHOT_STAGES[stage]?.percent ?? 0);
      updateRuntime(runtime, {
        phase: "running",
        // 这一镜已经出片时，按钮提示要说「已完成」，
        // 不能再写「正在生成第 N 镜」——底栏那一条已经显示「生成完成」了。
        label: nextShotIndex
          ? (stage === "done" ? `第 ${nextShotIndex} 镜已完成` : `正在生成第 ${nextShotIndex} 镜`)
          : "H3 正在生成画面",
        stage,
        stagePercent: switched ? 0 : Math.max(runtime.stagePercent, shotPercent),
        shotPercent: switched ? 0 : shotPercent,
        shotIndex: nextShotIndex,
        // 总进度按分镜完成数算（已完成镜数 / 本次生成镜数）。
        percent: completedPercent(runtime),
        // 换镜了就重新起「本镜」计时。
        ...(shotChanged ? { shotStartedAtMs: Date.now() } : {}),
      });
    },
    executing: (event) => {
      const detail = event?.detail;
      if (!runtimeIsActive(runtime)) return;
      // ComfyUI 0.44 的前端把 executing 事件的 detail 换成了「节点 id」而不是消息体：
      //   节点开始执行 → detail = display_node || node（数字/字符串）
      //   整轮执行完   → detail = null（服务端在 execute() 返回后才发这一条）
      // 这类事件没有 prompt_id，分不清是谁的，所以只用来看「有没有节点在跑」，
      // 不用来推进状态；真正的状态一律由带 prompt_id 的事件决定。
      const asMessage = detail !== null && typeof detail === "object";
      const ended = asMessage ? detail.node == null : detail === null;
      if (!ended) {
        // 某个节点开始执行：只能说明服务端在干活，不能说明是本轮。
        // 所以不推进阶段，避免别轮的节点把本轮误判成「已经在生成」。
        return;
      }
      // 整轮执行完毕：这条事件没有 prompt_id，只能在「已经确认是本轮」时兜底收口。
      if (!confirmed || runtime.phase !== "running") return;
      updateRuntime(runtime, {
        phase: "done",
        label: "生成完成",
        stage: "done",
        stagePercent: SHOT_STAGES.done.percent,
        shotPercent: SHOT_STAGES.done.percent,
        percent: 100,
        promptId: "",
      });
    },
    execution_success: (event) => {
      const detail = event?.detail ?? {};
      if (!accepts(detail)) return;
      updateRuntime(runtime, {
        phase: "done",
        label: "生成完成",
        stage: "done",
        stagePercent: SHOT_STAGES.done.percent,
        shotPercent: SHOT_STAGES.done.percent,
        percent: 100,
        promptId: "",
      });
      // 本轮结束：向服务端要一次「这一轮真正落盘了哪些成片」，按镜号回填。
      onFinished?.(runtime);
    },
    execution_error: (event) => {
      const detail = event?.detail ?? {};
      if (!accepts(detail)) return;
      updateRuntime(runtime, {
        phase: "failed",
        label: "生成失败，请查看错误报告",
        // 已经跑完的那几镜是实打实的成果，不能被一次报错抹成 0%：
        // 总进度停在「已完成镜数 / 本次镜数」，一眼看得出这一轮跑到哪儿断的。
        percent: completedPercent(runtime),
        promptId: "",
      });
    },
    execution_interrupted: (event) => {
      const detail = event?.detail ?? {};
      if (!accepts(detail)) return;
      updateRuntime(runtime, {
        phase: "stopped",
        label: "生成已停止",
        // 同上：中断也不该把已经跑完的镜子的进度清零。
        percent: completedPercent(runtime),
        promptId: "",
      });
    },
  };
  /**
   * 二采事件归属：先按 prompt_id 严格绑定（沿用本轮 owns/bind/accepts），
   * 再按 shot_index 与当前镜匹配；runtime.stage === "done" 之后不再更新。
   */
  const secondPassEvent = (detail) => {
    if (!runtimeIsActive(runtime)) return null;
    bind(detail);
    if (!accepts(detail)) return null;
    if (runtime.stage === "done") return null;
    const index = Number(detail?.shot_index || 0);
    if (index && runtime.shotIndex && index !== runtime.shotIndex) return null;
    return index || 0;
  };
  handlers.h3sd_second_pass_stage = (event) => {
    const detail = event?.detail ?? {};
    const index = secondPassEvent(detail);
    if (index === null) return;
    const phase = String(detail.phase || "");
    const label = String(detail.label || "");
    const changes = { phase: "running", ...(index ? { shotIndex: index } : {}) };
    if (phase === "upscale") {
      const percent = SHOT_STAGES.upscale.percent;
      Object.assign(changes, {
        stage: "upscale",
        label: label || SHOT_STAGES.upscale.label,
        stagePercent: Math.max(runtime.stagePercent, percent),
        shotPercent: Math.max(runtime.shotPercent, percent),
      });
    } else if (phase === "refine") {
      const percent = SHOT_STAGES.refine.percent;
      Object.assign(changes, {
        stage: "refine",
        label: label || SHOT_STAGES.refine.label,
        stagePercent: Math.max(runtime.stagePercent, percent),
        shotPercent: Math.max(runtime.shotPercent, percent),
      });
    } else if (phase === "done") {
      // 二采阶段收尾：推到 80%，后续由原生解码/落盘/完成接管。
      // 这里绝不把 runtime.stage 设成 "done"（那是整镜出片）。
      const percent = SHOT_STAGES.refine.percent + SHOT_STAGES.refine.span;
      Object.assign(changes, {
        stage: "refine",
        label: label || SHOT_STAGES.refine.label,
        stagePercent: Math.max(runtime.stagePercent, percent),
        shotPercent: Math.max(runtime.shotPercent, percent),
      });
    } else {
      return;
    }
    updateRuntime(runtime, changes);
  };
  handlers.h3sd_second_pass_progress = (event) => {
    const detail = event?.detail ?? {};
    const index = secondPassEvent(detail);
    if (index === null) return;
    if (String(detail.phase || "refine") !== "refine") return;
    const maximum = Number(detail.max || 0);
    const value = Number(detail.value || 0);
    const ratio = maximum > 0 ? Math.min(1, Math.max(0, value / maximum)) : 0;
    const percent = SHOT_STAGES.refine.percent + SHOT_STAGES.refine.span * ratio;
    updateRuntime(runtime, {
      phase: "running",
      stage: "refine",
      label: String(detail.label || SHOT_STAGES.refine.label),
      stagePercent: Math.max(runtime.stagePercent, percent),
      shotPercent: Math.max(runtime.shotPercent, percent),
      ...(index ? { shotIndex: index } : {}),
    });
  };
  Object.entries(handlers).forEach(([name, handler]) => api.addEventListener(name, handler));
  subscribeRuntime(runtime, () => refreshEntry?.());
  const oldRemoved = node.onRemoved;
  node.onRemoved = function () {
    Object.entries(handlers).forEach(([name, handler]) => api.removeEventListener(name, handler));
    runtime.listeners.clear();
    return oldRemoved?.apply(this, arguments);
  };
  return runtime;
}

/* ------------------------------------------------------------------------ */
/* 节点上的启动卡片                                                          */
/* ------------------------------------------------------------------------ */

/** 统计当前分镜已启用的参考素材数量（与作者原版的"启用素材"计数一致）。 */
function enabledAssetCount(state) {
  const shot = state.shots?.find((item) => item.id === state.ui?.active_shot) ?? state.shots?.[0];
  const assets = shot?.assets ?? {};
  const groups = [...(assets.images ?? []), ...(assets.videos ?? []), ...(assets.audios ?? [])];
  const references = groups.filter((slot) => slot.enabled && slot.pool_id).length;
  const frames = [assets.first_frame, assets.last_frame].filter((slot) => slot?.enabled && slot?.pool_id).length;
  return references + frames;
}

/**
 * 画入口卡片。
 *
 * 结构与作者原版一致：头（品牌 / 镜号 / 状态灯）→ 模式条 → 主体（提示词卡 + 启用素材卡）
 * → 脚（参数摘要 + 「打开一体化总控台」按钮 + 紧凑进度条）。
 * 卡片上没有"生成"按钮：原版节点只有"打开"一个入口。
 *
 * 卡片**只建一次**，之后用返回的 update() 就地改内容。
 * 以前每次刷新都 replaceWith 一个新节点，节点下方那块视频预览会被反复拆装，
 * 缩略图就会不停抖动（这是用户实测反馈的第 4 条）。
 */
function createEntry(node, state, open) {
  const runtime = node.__h3sdShotDeskRuntime || makeRuntime();
  const root = el("div", "h3sd-entry");
  // 卡片尺寸**写死**：不用百分比宽度。
  // DOM widget 的盒子宽度是按节点尺寸算出来的，卡片再用百分比去撑盒子，
  // 两者就互相依赖成反馈环：点一下时盒子量到一个收缩值（实测 500px → 243px），
  // 卡片就再也回不去了——用户实测反馈「点一下深蓝框体就变大小」。
  root.style.width = `${ENTRY_SIZE[0] - ENTRY_WIDGET_MARGIN * 2}px`;
  root.style.height = `${ENTRY_HEIGHT}px`;
  const head = el("div", "h3sd-entry-head");
  const brand = el("div", "h3sd-brand", "H3镜导台");
  const brandNote = el("small", "");
  brand.append(brandNote);
  const led = el("span", "h3sd-led", runtime.label || "待命");
  node._h3sdShotDeskLed = led;
  head.append(brand, led);

  const rail = el("div", "h3sd-shotrail");
  const railItems = MODES.map(([code]) => {
    const item = el("span");
    rail.append(item);
    return { code, item };
  });

  const body = el("div", "h3sd-entry-body");
  const summary = el("div", "h3sd-entry-summary");
  const prompt = el("div", "h3sd-entry-card");
  const promptTitle = el("strong", "");
  const promptText = el("p", "");
  prompt.append(promptTitle, promptText);
  const counter = el("div", "h3sd-entry-card");
  const counterValue = el("span", "h3sd-count", "0");
  counter.append(el("strong", "", "启用素材"), counterValue);
  summary.append(prompt, counter);
  body.append(summary);

  const foot = el("div", "h3sd-entry-foot");
  const profile = el("span", "");
  const compactProgress = el("div");
  foot.append(profile, button("h3sd-open", "打开一体化总控台", open), compactProgress);

  root.append(head, rail, body, foot);
  // 不让画布抢走卡片上的指针事件，否则按钮点不动、卡片也拖不动。
  root.addEventListener("pointerdown", (event) => event.stopPropagation());

  /** 就地刷新卡片内容，不重建任何 DOM。 */
  const update = (nextState) => {
    const shots = nextState?.shots ?? [];
    if (!shots.length) return;
    const focusIndex = Math.min(Math.max(1, Number(nextState.ui?.focus_index) || 1), shots.length);
    brandNote.textContent = `第 ${String(focusIndex).padStart(2, "0")} 镜｜共 ${shots.length} 镜`;
    led.textContent = runtime.label || "待命";

    const active = shots.find((shot) => shot.id === nextState.ui?.active_shot) ?? shots[0];
    for (const entry of railItems) {
      entry.item.className = entry.code === active?.mode ? "active" : "";
    }

    promptTitle.textContent = modeLabel(active?.mode);
    promptText.textContent = active?.prompt_text || "尚未填写镜头内容";
    counterValue.textContent = String(enabledAssetCount(nextState));

    const globals = nextState.globals ?? {};
    const duration = active?.production?.duration_seconds ?? globals.duration_seconds ?? 5;
    const steps = effectiveStepsLabel(nextState, active);
    const aspect = String(active?.production?.aspect_ratio ?? globals.aspect_ratio ?? "16:9 横屏").split(" ")[0];
    const resolution = active?.production?.resolution ?? globals.resolution ?? "480p";
    profile.textContent = `${aspect} · ${resolution} · ${formatDurationSeconds(duration)}s · ${steps}`;
    renderRuntime(compactProgress, runtime, true);
  };

  update(state);
  return { root, update };
}

/* ------------------------------------------------------------------------ */
/* 工作台                                                                    */
/* ------------------------------------------------------------------------ */
function openWorkbench(node, state, refreshEntry) {
  const runtime = node.__h3sdShotDeskRuntime || makeRuntime();
  let activeIndex = Math.min(Math.max(1, Number(state.ui.focus_index) || 1), state.shots.length);
  let assetTab = state.ui.active_asset_tab || "images";
  let removeRuntimeListener = null;
  let assetNotice = "";
  /** 中栏的一次性说明（放在模式栏下面，比如衔接方式被自动纠正时）。 */
  let editorNotice = "";
  /** 底栏与右栏仪表盘共用的「本次生成几个镜头」计数。 */
  let footerPlanCount = null;
  let footerPlanTotal = null;
  let meterNote = null;
  /**
   * 「未保存」徽标的刷新函数。
   * 声明放在最前面：``save()`` 在任何地方都能调用它，
   * 而真正的徽标要等顶栏建好之后才存在（所以先用空函数顶上）。
   */
  let dirtyBadgeUpdater = () => {};

  /**
   * 「背景声与配乐」抽屉里依赖左栏素材的那两块（A 段原声轨、D 段参考声音）的重绘入口。
   *
   * 抽屉是 renderEditor 时一次性搭好的静态快照，而左栏素材一改只走 renderAssets()；
   * 不挂这个钩子，传完声音素材后抽屉会一直停在打开那一刻，看着像「没反应」。
   */
  let soundAudioRefresh = null;
  /**「视觉参考设定」抽屉依赖左栏素材（主体行 / 参考图行 / 参考视频行），素材一改就要重绘。 */
  let visualMarksRefresh = null;

  const page = el("div", "h3sd-page");
  page.tabIndex = -1;

  const save = () => {
    setWidget(node, state);
    refreshEntry?.();
    // 有没有「未保存」要实时反映在项目框旁边。
    dirtyBadgeUpdater();
  };

  const shot = () => state.shots[activeIndex - 1];

  /**
   * 参考素材只有「多参」模式会送进 H3。
   * 用户绑了素材却停在别的模式，成片就会和参考素材毫无关系。
   * 这里直接把该镜切到多参，并留下一句明确说明。
   */
  const ensureReferenceMode = () => {
    const current = shot();
    if (!current || current.mode === "Ref2VA") return false;
    // 「多参续镜 / 首帧续镜 / 尾帧续镜」都锁定了自己的模式，
    // 不能为了塞参考素材把它们改成多参（那会改掉用户选的衔接方式）。
    if (allowedModesForContinuity(String(current.continuity?.mode ?? "")).length < 5) return false;
    current.mode = "Ref2VA";
    assetNotice = "已切到多参模式：只有多参模式会把参考素材一起送进 H3。";
    return true;
  };

  /**
   * 包一层 field：冲突时给这一行加错误类。
   * 错误态**只改控件边框**，标签字体与背景都不动。
   */
  const conflictField = (label, control, options, isBad) => {
    const node = field(label, control, options);
    node.classList.toggle("h3sd-field-error", Boolean(isBad && isBad()));
    return node;
  };

  /** 当前状态里所有冲突镜头的序号集合（红框、红字、禁生成都用它）。 */
  const conflictIndexSet = () => new Set(continuityConflicts(state).map((item) => item.index));

  /**
   * 改全局档 / 全局生成模式后，**只同步「全局分镜」**：
   * 完全跟随全局的那些镜头跟着变；自己定过项的镜头保持原样
   * （可能因此冲突 → 提示行会指出来）。
   *
   * @param {Array|null} targets 要同步的镜头（默认＝当前的全局分镜）
   */
  const syncGlobalShots = (targets = null) => {
    const target = String(state.globals?.mode ?? "");
    if (!target) return;
    const list = targets ?? (state.shots ?? []).filter((item) => isGlobalShot(item, state));
    for (const item of list) {
      item.mode = target;
      delete item.mode_own;
    }
  };

  /** 模式决定素材页签（与作者原版一致：首帧类走关键帧，其余走参考图）。 */
  const assetTabForMode = (mode) => (["I2VA", "FL2VA", "L2VA"].includes(String(mode)) ? "keyframes" : "images");

  /**
   * 本镜最终是不是静音。
   *
   * 逐镜覆盖优先（production.audio_mode）；没覆盖就看全局（globals.audio_mode）。
   */
  const isShotMuted = (current) => {
    const override = current?.production?.audio_mode;
    if (override === AUDIO_MODE_MUTE) return true;
    if (override === AUDIO_MODE_GENERATE || AUDIO_SOURCE_MODES.includes(String(override))) return false;
    return state.globals?.audio_mode === AUDIO_MODE_MUTE;
  };

  /**
   * 全局提示词里可用的 @素材：**当前项目**素材池里的条目。
   *
   * 别的项目的素材一律不出现 —— 换了项目还 @ 得到旧项目的素材，成片就会串素材。
   */
  const globalMentions = () => projectScopedPool(state).map((entry) => ({
    ...entry,
    // 高亮按规范化别名匹配，和运行期的别名表是同一个名字。
    alias: `@${aliasKey(aliasWithoutAt(entry.alias))}`,
  }));

  /**
   * 本次计划里真正会进 H3 的音频素材文件名（启用的参考声音 + 勾了「原声」的参考视频）。
   * 老素材池条目的 duration_seconds 都是 0，点「开始生成」前拿这些文件名现量一次。
   */
  const plannedAudioFilenames = (plan) => {
    const names = new Set();
    const planSet = new Set(plan);
    (state.shots ?? []).forEach((item, offset) => {
      if (!planSet.has(offset + 1)) return;
      for (const group of ["audios", "videos"]) {
        for (const slot of item?.assets?.[group] ?? []) {
          if (!slot?.enabled || !slot?.pool_id) continue;
          if (group === "videos" && !slot.include_audio) continue;
          const entry = poolEntryById(state, slot.pool_id);
          if (entry?.filename) names.add(entry.filename);
        }
      }
    });
    return [...names];
  };

  /** 量出未知时长的音轨，回填素材池；探测失败不拦生成，按「时长未知」处理。 */
  const refreshAudioDurations = async (plan) => {
    const pending = plannedAudioFilenames(plan).filter((name) => {
      const entry = (state.materials?.pool ?? []).find((item) => item.filename === name);
      return !entry || !(Number(entry.duration_seconds) > 0);
    });
    if (!pending.length) return;
    try {
      const result = await h3sdPost("/h3sd/materials/durations", { files: pending });
      const durations = result?.durations ?? {};
      let changed = false;
      for (const [name, seconds] of Object.entries(durations)) {
        const entry = (state.materials?.pool ?? []).find((item) => item.filename === name);
        if (entry && Number(seconds) > 0) {
          entry.duration_seconds = Number(seconds);
          changed = true;
        }
      }
      if (changed) save();
    } catch (error) {
      console.warn("[H3SD] 素材时长探测失败", error);
    }
  };

  /** 本次计划里「音频不足 2 秒」的镜头清单；时长未知（0）不算，交给后端原规则。 */
  const shortAudioProblems = (plan) => {
    const problems = [];
    const planSet = new Set(plan);
    (state.shots ?? []).forEach((item, offset) => {
      if (!planSet.has(offset + 1)) return;
      for (const group of ["audios", "videos"]) {
        for (const slot of item?.assets?.[group] ?? []) {
          if (!slot?.enabled || !slot?.pool_id) continue;
          if (group === "videos" && !slot.include_audio) continue;
          const entry = poolEntryById(state, slot.pool_id);
          const duration = Number(entry?.duration_seconds) || 0;
          if (duration > 0 && duration < MIN_REFERENCE_SECONDS) {
            problems.push({
              index: offset + 1,
              title: String(item?.title ?? `镜头${offset + 1}`),
              kind: group === "audios" ? "参考声音" : "参考视频原声",
              filename: String(entry?.filename ?? ""),
              duration,
            });
          }
        }
      }
    });
    return problems;
  };

  /**
   * 全局提示词里的 @素材：对**所有镜头**生效。
   *
   * 每一镜都会把被引用的素材绑定到自己的第一个空闲素材位并启用，
   * 这样「全局写一次，所有镜头都用得上」才真的成立。
   */
  function applyGlobalMentions() {
    const tokens = mentionTokens(state.globals.prompt_text);
    if (!tokens.size) return false;
    let touched = false;
    for (const shotItem of state.shots) {
      for (const entry of projectScopedPool(state)) {
        const alias = aliasKey(aliasWithoutAt(entry.alias));
        if (!tokens.has(alias) && !tokens.has(aliasKey(entry.filename))) continue;
        // 走统一的开启入口：开启顺序＝槽位顺序＝运行期的 <Picture N> 编号顺序。
        const result = enableMaterialSlot(shotItem, entry);
        if (!result.ok) continue;
        touched = true;
      }
    }
    return touched;
  }


  /**
   * 读取服务端算出来的拼接结果（只读，不建图、不排队）。
   *
   * 界面**只显示最终送进模型的那一份提示词**：预览与运行期共用同一套参考包
   * 构建函数与同一套内核提示词函数，所以这里看到的就是真正会送进 H3 的内容。
   */
  async function refreshPromptPreview(output) {
    output.textContent = "正在计算…";
    try {
      const response = await api.fetchApi("/h3sd/prompt-preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ state, shot_id: activeIndex }),
      });
      const payload = await response.json();
      if (!response.ok || payload?.ok === false) {
        output.textContent = `预览失败：${payload?.error ?? response.status}`;
        return;
      }
      const lines = [];
      lines.push(payload.prompt || "（内核没有产出提示词）");
      // 说话人编号表（只读）：官方要求「同一说话人跨镜头保持同一个 ID」，
      // 这张表给用户核对编号对不对得上（编号由系统分配，不可编辑）。
      const speakers = payload.speaker_table ?? [];
      if (speakers.length) {
        lines.push("");
        lines.push("说话人编号（只读）：");
        speakers.forEach((item) => {
          const first = `第${item.first_shot}镜 ${Number(item.first_start ?? 0).toFixed(2)}秒`;
          const shotIds = Array.isArray(item.shot_ids) ? item.shot_ids : [];
          const spread = shotIds.length > 1 ? `，出现在第 ${shotIds.join("、")} 镜` : "";
          const who = item.label || item.subject || "（未命名说话人）";
          lines.push(`· ${item.id} = ${who}（首次${first}${spread}）`);
        });
      }
      if (payload.warnings?.length) {
        lines.push("");
        lines.push("提醒：");
        lines.push(...payload.warnings.map((item) => `· ${item}`));
      }
      output.textContent = lines.join("\n");
    } catch (error) {
      output.textContent = `预览失败：${error?.message ?? error}`;
    }
  }

  const setActive = (index) => {
    const next = Math.min(Math.max(1, index), state.shots.length);
    activeIndex = next;
    state.ui.focus_index = next;
    state.ui.active_shot = shot()?.id ?? "";
    renderTrack();
    renderEditor({ resetScroll: true });
    renderAssets();
    renderInspector();
    save();
  };

  /* --------------------------- 顶栏 --------------------------- */
  const topbar = el("header", "h3sd-topbar");
  const topLeft = el("div", "h3sd-topbar-left");
  const kicker = el("span", "h3sd-kicker", "ShotDirector");
  const title = el("span", "h3sd-title", "H3镜导台");
  /* 发行版本徽标：一眼看清自己装的是哪一版（产品版本 5.0 管的是状态格式，不显示在这里）。 */
  const version = el("span", "h3sd-version", `v${RELEASE_VERSION}`);
  version.title = `发行版本 v${RELEASE_VERSION}`;
  const shotId = el("span", "h3sd-shot-id");

  /**
   * 项目选择器 + 保存项目。
   *
   * 「项目」现在有两层：
   * - **项目文件**（服务器上的快照）：点「保存项目」写进去，切项目时读出来；
   * - **工作台当前状态**（节点 widget）：随手改都会写进节点。
   *
   * 两者的差异就是「未保存」：右上角 × 关闭、切项目、新建项目时都会问一句。
   */
  const projectBox = el("div", "h3sd-project-box");
  const projectInput = el("input");
  projectInput.type = "text";
  projectInput.className = "h3sd-project-input";
  projectInput.value = normalizeProjectName(state.project?.name);
  projectInput.placeholder = PENDING_PROJECT_LABEL;
  projectInput.title = `项目名称：成片会落在 output/${PROJECT_DIRNAME}/<项目名>/；未命名时不能生成`;
  const projectSelect = el("select");
  projectSelect.className = "h3sd-project-select";
  projectSelect.title = "选择已有项目（载入它最后一次保存的状态）";
  const projectNewButton = button("h3sd-mini", "新建项目");
  const projectSaveButton = button("h3sd-mini", "保存项目");
  projectSaveButton.title = "把当前项目的各项设置存成项目文件（切项目时按它回填）";
  const projectDeleteButton = button("h3sd-mini danger", "删除项目");
  projectDeleteButton.title = "删除这个项目的全部内容（快照、素材与成片目录）";
  const projectDirtyBadge = el("span", "h3sd-project-dirty", "● 未保存");
  projectDirtyBadge.hidden = true;

  /** 深拷贝一份状态（回滚时要用）。 */
  const cloneState = (value) => JSON.parse(JSON.stringify(value ?? {}));
  /** 基线：当前项目「最后一次保存」的状态。 */
  let baselineState = cloneState(state);
  let baselineSignature = stateSignature(state);

  const isDirty = () => stateSignature(state) !== baselineSignature;
  const updateDirtyBadge = () => {
    projectDirtyBadge.hidden = !isDirty();
  };
  dirtyBadgeUpdater = updateDirtyBadge;

  const applyProjectName = (name) => {
    const clean = normalizeProjectName(name);
    state.project.name = clean;
    projectInput.value = clean;
    // 换项目＝换一套成片：上一部片子还挂在镜头上，面板就会继续显示别的项目的成片。
    // 所以先清掉各镜的成片记录，再把新项目的成片账本拉回来。
    clearShotOutputs(state);
    save();
    renderTrack();
    renderInspector();
    updateDirtyBadge();
    node.__h3sdPullOutputRecords?.("", clean);
    void reloadOutputTakes(clean);
  };

  /** 用一份新状态整体替换当前状态（原地改同一个对象，入口卡片才不会停在旧状态上）。 */
  const replaceState = (next) => {
    Object.keys(state).forEach((key) => delete state[key]);
    Object.assign(state, next);
    // 整个状态换掉了，抽屉的开合状态也一起换掉。
    // 分镜 id 是 shot-1 / shot-2，**各项目都一样** —— 不清的话，
    // 换项目后会接着上一个项目的抽屉开合继续用。
    resetDrawerStates();
  };

  const loadProjects = async () => {
    try {
      const payload = await h3sdGet("/h3sd/projects");
      const projects = payload.projects ?? [];
      projectSelect.replaceChildren();
      const blank = el("option");
      blank.value = "";
      blank.textContent = "选择已有项目…";
      projectSelect.appendChild(blank);
      for (const item of projects) {
        const option = el("option");
        option.value = item.name;
        const films = Number(item.films ?? 0);
        option.textContent = `${item.name}（${films} 个成片｜${item.saved ? "已保存" : "未保存"}）`;
        projectSelect.appendChild(option);
      }
    } catch (error) {
      projectSelect.replaceChildren();
    }
  };

  /** 未保存确认：保存 / 不保存 / 取消。 */
  const confirmUnsaved = async () => {
    const choice = await choiceDialog({
      title: "有未保存的修改",
      message: [
        "当前项目的设置已经改过，但还没有保存。",
        "",
        "· 保存：先存成项目文件，再继续",
        "· 不保存：这些修改作废，回到最后一次保存的状态",
        "· 取消：什么都不做",
      ].join("\n"),
      choices: [
        { id: "save", label: "保存", kind: "primary" },
        { id: "discard", label: "不保存" },
        { id: "cancel", label: "取消" },
      ],
    });
    return choice ?? "cancel";
  };

  /** 保存项目：把当前设置写进服务器上的项目文件。 */
  const saveProject = async () => {
    // 未命名项目不保存：保存文件名就是项目名，没有名字就没有归属。
    if (!projectIsNamed(state)) {
      await alertDialog({
        title: "项目未命名",
        message: "当前是「待命名项目」。\n请先在左上角给这个项目起个名字，再保存项目。",
      });
      return false;
    }
    const name = normalizeProjectName(state.project?.name);
    try {
      await h3sdPost("/h3sd/projects/save", { name, state });
    } catch (error) {
      await alertDialog({ title: "保存失败", message: `保存项目失败：${error?.message ?? error}` });
      return false;
    }
    baselineState = cloneState(state);
    baselineSignature = stateSignature(state);
    updateDirtyBadge();
    await loadProjects();
    return true;
  };

  /** 切到另一个项目：载入它最后一次保存的状态。 */
  const switchProject = async (name) => {
    if (isDirty()) {
      const choice = await confirmUnsaved();
      if (choice === "cancel") return;
      if (choice === "save" && !(await saveProject())) return;
    }
    let snapshot = null;
    try {
      const payload = await h3sdGet(`/h3sd/projects/load?name=${encodeURIComponent(name)}`);
      snapshot = payload?.state ?? null;
    } catch (error) {
      snapshot = null;
    }
    const next = snapshot ? mergeState(snapshot) : defaultState();
    next.project.name = name;
    replaceState(next);
    activeIndex = Math.min(Math.max(1, Number(state.ui?.focus_index) || 1), state.shots.length);
    state.ui.focus_index = activeIndex;
    state.ui.active_shot = state.shots[activeIndex - 1]?.id ?? "";
    clearShotOutputs(state);
    // 成片索引也跟着换项目：「续镜基准」不能列上一个项目的 Take。
    node.__h3sdOutputTakes = [];
    baselineState = cloneState(state);
    baselineSignature = stateSignature(state);
    projectInput.value = name;
    save();
    renderTrack();
    renderEditor({ resetScroll: true });
    renderAssets();
    renderInspector();
    updateDirtyBadge();
    node.__h3sdPullOutputRecords?.("", name);
    void reloadOutputTakes(name);
    await loadProjects();
  };

  /** 新建项目：开一个全新空白项目（1 个空镜头）。 */
  const newProject = async () => {
    const name = projectInput.value.trim();
    if (!name) {
      await alertDialog({ title: "项目名不能为空", message: "先给这个项目起个名字。" });
      return;
    }
    if (isDirty()) {
      const choice = await confirmUnsaved();
      if (choice === "cancel") return;
      if (choice === "save" && !(await saveProject())) return;
    }
    try {
      await h3sdPost("/h3sd/projects/create", { name });
    } catch (error) {
      await alertDialog({ title: "新建项目失败", message: `新建项目失败：${error?.message ?? error}` });
      return;
    }
    const next = defaultState();
    next.project.name = name;
    replaceState(next);
    activeIndex = 1;
    assetTab = "images";
    assetNotice = "";
    projectInput.value = name;
    clearShotOutputs(state);
    baselineState = cloneState(state);
    baselineSignature = stateSignature(state);
    save();
    renderTrack();
    renderEditor({ resetScroll: true });
    renderAssets();
    renderInspector();
    updateDirtyBadge();
    node.__h3sdPullOutputRecords?.("", name);
    void reloadOutputTakes(name);
    await loadProjects();
  };

  /**
   * 输入项目名的二次确认框。
   *
   * 删除项目不可逆，所以除了确认弹窗还要用户亲手把项目名敲一遍。
   *
   * @param {string} name 项目名
   * @returns {Promise<string|null>} 输入的名字；取消返回 null
   */
  function promptProjectName(name) {
    ensureModalStyles();
    return new Promise((resolve) => {
      const overlay = el("div", "h3sd-modal");
      const card = el("section", "h3sd-confirm-card");
      const head = el("header", "h3sd-modal-head");
      head.append(el("h2", "", "再确认一次"));
      const body = el("div", "h3sd-confirm-body");
      body.append(el("div", "", `请输入项目名「${name}」以确认删除：`));
      const input = el("input", "h3sd-input");
      input.type = "text";
      input.placeholder = name;
      body.appendChild(input);
      const foot = el("footer", "h3sd-modal-foot");
      const close = (result) => {
        overlay.remove();
        resolve(result);
      };
      foot.append(el("small", "", ""));
      foot.append(button("h3sd-btn", "取消", () => close(null)));
      foot.append(button("h3sd-btn danger", "删除项目", () => close(input.value.trim())));
      card.append(head, body, foot);
      overlay.appendChild(card);
      overlay.addEventListener("pointerdown", (event) => {
        if (event.target === overlay) close(null);
      });
      document.body.appendChild(overlay);
      input.focus();
    });
  }

  /**
   * 「二采设置」弹窗：集中编辑全局二采模式与 state.globals.second_pass 参数。
   *
   * 外壳沿用 promptProjectName() 的 h3sd-modal + h3sd-confirm-card，
   * 只加宽成两列参数网格；标题「二采设置」后挂总说明问号，
   * 每个控件再用 field(..., {hint}) 配独立问号。
   * 所有改动即时走 save() 持久化 ui_state 并重绘右栏，Esc / 点遮罩关闭。
   */
  function openSecondPassSettings() {
    ensureModalStyles();
    if (!state.globals.second_pass_mode) state.globals.second_pass_mode = "off";
    state.globals.second_pass = mergeSecondPass(state.globals.second_pass);
    const sp = () => state.globals.second_pass;
    const setField = (key, value) => {
      sp()[key] = value;
      save();
      renderInspector();
    };
    const setNumber = (key, raw, fallback, min, max, integer = false) => {
      const parsed = Number(raw);
      const safe = Number.isFinite(parsed) ? Math.min(max, Math.max(min, parsed)) : fallback;
      setField(key, integer ? Math.round(safe) : Math.round(safe * 1000) / 1000);
    };

    const overlay = el("div", "h3sd-modal");
    const card = el("section", "h3sd-confirm-card h3sd-second-pass-card");
    const head = el("header", "h3sd-modal-head");
    const heading = el("span", "h3sd-modal-heading");
    heading.append(el("h2", "", "二采设置"), hintIcon(SECOND_PASS_OVERVIEW_HINT));
    head.append(heading);

    const body = el("div", "h3sd-confirm-body h3sd-second-pass-body");
    const grid = el("div", "h3sd-second-pass-grid");
    const current = shot();
    const base = secondPassBaseSize(
      current?.production?.resolution ?? state.globals.resolution,
      current?.production?.aspect_ratio ?? state.globals.aspect_ratio,
    );
    const estimate = el("div", "h3sd-second-pass-estimate", secondPassEstimate(sp().megapixels, base));

    const latentModelPicker = select([["", "自动（不指定）"]], sp().latent_upscale_model, (value) => {
      setField("latent_upscale_model", value);
    });

    grid.append(
      field("二采模式", select(SECOND_PASS_MODES, state.globals.second_pass_mode, (value) => {
        state.globals.second_pass_mode = value;
        save();
        renderInspector();
      }), { hint: SECOND_PASS_MODE_HINT }),
      field("放大目标（百万像素）", textInput(sp().megapixels, (value) => {
        setNumber("megapixels", value, 2.0, 1.0, 4.0);
        estimate.textContent = secondPassEstimate(sp().megapixels, base);
      }, { type: "number", min: "1.0", max: "4.0", step: "0.1" }), {
        hint: "放大到约多少百万像素（默认 2.0）。下面一行实时给出按 ×32 对齐后的推算尺寸；"
          + "可选 1.0–4.0，数值越大越清晰，但显存和耗时涨得很快，显存不够可先降到 1.0–1.5。",
      }),
      estimate,
      field("放大方式", select(SECOND_PASS_UPSCALE_METHODS, sp().upscale_method, (value) => {
        setField("upscale_method", value);
      }), {
        hint: "h3_latent＝在潜在空间放大（默认，较省显存）；lanczos＝常规像素放大；"
          + "nvidia_rtx_vsr＝调用 NVIDIA RTX VSR，需要额外安装 nvvfx，没装会报错。",
      }),
      field("潜空间放大权重", latentModelPicker, {
        hint: "h3_latent 放大用的权重；留空＝自动使用默认放大器。候选来自 /h3sd/model-info "
          + "对 latent_upscale_models 目录的实扫结果。",
      }),
      field("二采样步数", textInput(sp().steps, (value) => setNumber("steps", value, 3, 1, 12, true), {
        type: "number", min: "1", max: "12", step: "1",
      }), {
        hint: "二采只跑很少步（默认 3 步），步数越多越细也越慢；二采不该把一采的画面风格洗掉。",
      }),
      field("二采调度器", select(SECOND_PASS_SCHEDULERS, sp().scheduler, (value) => {
        setField("scheduler", value);
      }), {
        hint: "二采的噪声调度器，默认 beta。与一采的「生成策略」分开，不受 Turbo 权重影响。",
      }),
      field("二采去噪强度", textInput(sp().denoise, (value) => setNumber("denoise", value, 0.20, 0.01, 1), {
        type: "number", min: "0.01", max: "1", step: "0.01",
      }), {
        hint: "默认 0.20：只轻微打磨细节、保留一采构图；调高会重画更多内容，也可能改变人物和光影。",
      }),
      field("二采采样器", select(SECOND_PASS_SAMPLERS, sp().sampler, (value) => {
        setField("sampler", value);
      }), {
        hint: "二采的采样器，默认 euler（稳、快）。",
      }),
      field("二采模型覆写", textInput(sp().model, (value) => setField("model", String(value).trim()), {
        placeholder: "留空＝复用一采主模型",
      }), {
        hint: "留空＝复用一采的主模型；填了文件名则二采单独加载这份 UNET（显存多一份开销）。",
      }),
      field("二采 LoRA 覆写", textInput(sp().lora, (value) => setField("lora", String(value).trim()), {
        placeholder: "留空＝卸一采 Turbo LoRA 复用主模型",
      }), {
        hint: "留空＝卸掉一采的 Turbo LoRA，直接复用主模型做精修（默认，最省显存）；"
          + "要单独挂精修 LoRA 时填这里的文件名。",
      }),
      field("跳过 FL2VA 二采", toggle(Boolean(sp().skip_fl2v), (value) => setField("skip_fl2v", value)), {
        hint: "默认开：文生/首帧/首尾帧/尾帧（FL2VA）镜头只跑一采，只有多参镜头走二采；"
          + "关掉则所有镜头都按二采模式跑，耗时会明显变长。",
      }),
      field("二采后保留模型", toggle(Boolean(sp().keep_loaded), (value) => setField("keep_loaded", value)), {
        hint: "默认关：二采结束就卸模型、腾出显存给解码和下一镜；"
          + "打开后模型常驻显存，连着出多镜会快一点，但显存紧张时容易 OOM。",
      }),
    );

    const advanced = el("details", "h3sd-drawer h3sd-second-pass-adv");
    advanced.append(el("summary", "", "高级参数"));
    const advGrid = el("div", "h3sd-second-pass-grid");
    advGrid.append(
      field("精修轮次", textInput(sp().passes, (value) => setNumber("passes", value, 1, 1, 4, true), {
        type: "number", min: "1", max: "4", step: "1",
      }), {
        hint: "二采重复几轮（默认 1）。每多一轮就多一份耗时与显存压力，一般不用改。",
      }),
      field("种子模式", select(SECOND_PASS_SEED_MODES, sp().seed_mode, (value) => {
        setField("seed_mode", value);
      }), {
        hint: "沿用一采＝直接用本镜种子；偏移＝在一采种子上加偏移；独立＝用下面填的固定种子。"
          + "默认沿用，保证二采不换构图。",
      }),
      field("二采种子", textInput(sp().seed, (value) => setNumber("seed", value, 0, -1, 2147483647, true), {
        type: "number", min: "-1", step: "1",
      }), {
        hint: "只在种子模式选「独立种子」时生效；-1＝每次随机，0 或正数＝固定种子方便复现。",
      }),
      field("潜在空间分块", toggle(Boolean(sp().enable_latent_chunking), (value) => {
        setField("enable_latent_chunking", value);
      }), {
        hint: "显存吃紧时打开：把潜在空间拆成小块处理，慢一点但不容易爆显存。默认关。",
      }),
      field("分块平铺", toggle(Boolean(sp().enable_tiling), (value) => setField("enable_tiling", value)), {
        hint: "VAE 解码/编码分块平铺，降低显存峰值；画面可能有轻微接缝，默认关。",
      }),
      field("平铺块数", textInput(sp().tile_count, (value) => setNumber("tile_count", value, 2, 1, 8, true), {
        type: "number", min: "1", max: "8", step: "1",
      }), {
        hint: "开启分块后切成几块（默认 2）；块数越多每块越小、越省显存。",
      }),
      field("平铺重叠", textInput(sp().tile_overlap, (value) => setNumber("tile_overlap", value, 128, 0, 512, true), {
        type: "number", min: "0", max: "512", step: "16",
      }), {
        hint: "相邻块重叠的像素数（默认 128），用来减轻接缝；越大越稳也越慢。",
      }),
    );
    advanced.append(advGrid);
    body.append(grid, advanced);

    const foot = el("footer", "h3sd-modal-foot");
    const finish = () => {
      document.removeEventListener("keydown", onKeyDown);
      overlay.remove();
    };
    const onKeyDown = (event) => {
      if (event.key === "Escape") finish();
    };
    foot.append(el("small", "", "改动即时保存，关闭弹窗不回滚"));
    foot.append(button("h3sd-btn primary", "完成", finish));
    card.append(head, body, foot);
    overlay.appendChild(card);
    overlay.addEventListener("pointerdown", (event) => {
      if (event.target === overlay) finish();
    });
    document.body.appendChild(overlay);
    document.addEventListener("keydown", onKeyDown);

    // 从后端 /h3sd/model-info 扫描已装权重，填进「潜空间放大权重」下拉。
    const refreshLatentModels = async () => {
      try {
        const params = new URLSearchParams({ route: "standard", mode: String(current?.mode ?? "Ref2VA") });
        for (const [key, value] of Object.entries(state.globals.model_files ?? {})) {
          params.set(key, String(value ?? ""));
        }
        params.set("latent_upscale", String(sp().latent_upscale_model ?? ""));
        const response = await api.fetchApi(`/h3sd/model-info?${params.toString()}`);
        const payload = await response.json().catch(() => ({}));
        const folders = payload?.folders ?? {};
        const candidates = folders.latent_upscale_model?.candidates
          ?? folders.latent_upscale?.candidates
          ?? [];
        const options = [["", "自动（不指定）"]];
        for (const candidate of candidates) {
          options.push([candidate.name, candidate.label || candidate.name]);
        }
        const chosen = String(sp().latent_upscale_model ?? "");
        if (chosen && !options.some(([value]) => value === chosen)) {
          options.push([chosen, `${chosen}（当前指定）`]);
        }
        latentModelPicker.replaceChildren();
        for (const [value, label] of options) {
          const option = el("option");
          option.value = String(value);
          option.textContent = String(label);
          latentModelPicker.appendChild(option);
        }
        latentModelPicker.value = chosen;
      } catch {
        // 扫描失败（离线/服务未就绪）就保留「自动」，不打断参数设置。
      }
    };
    void refreshLatentModels();
  }

  /**
   * 删除项目：确认弹窗列出待删清单 → 要求输入项目名二次确认 → 调删除接口。
   *
   * 删除成功后当前工作台回到空白状态（项目名、镜头、素材引用都清掉），
   * 项目列表重新拉一遍。
   */
  const deleteProject = async () => {
    const name = normalizeProjectName(state.project?.name);
    if (!name) {
      await alertDialog({ title: "项目未命名", message: "当前是「待命名项目」，没有可删除的项目。" });
      return;
    }
    let preview = null;
    try {
      preview = await h3sdGet(`/h3sd/projects/delete-preview?name=${encodeURIComponent(name)}`);
    } catch (error) {
      await alertDialog({ title: "读取待删清单失败", message: `读取待删清单失败：${error?.message ?? error}` });
      return;
    }
    const items = preview?.items ?? [];
    const warnings = preview?.warnings ?? [];
    const lines = [
      `确认删除项目「${name}」？`,
      "",
      "下面这些会被删掉：",
      ...(items.length
        ? items.map((item) => `· ${item.label}：${item.path}${item.count ? `（${item.count} 项）` : ""}`)
        : ["· （没有列出内容）"]),
    ];
    if (warnings.length) {
      lines.push("", "注意：", ...warnings.map((item) => `· ${item}`));
    }
    lines.push("", "这一步不可撤销。");
    const confirmed = await confirmDialog({
      title: "删除项目",
      message: lines.join("\n"),
      confirmText: "继续",
      cancelText: "取消",
      danger: true,
    });
    if (!confirmed) return;
    const typed = await promptProjectName(name);
    if (typed !== name) {
      if (typed !== null) {
        await alertDialog({ title: "项目名不匹配", message: "输入的项目名和当前项目不一致，已取消删除。" });
      }
      return;
    }
    try {
      await h3sdPost("/h3sd/projects/delete", { name });
    } catch (error) {
      await alertDialog({ title: "删除失败", message: `删除失败：${error?.message ?? error}` });
      return;
    }
    // 删掉了：当前工作台回到空白状态。
    const fresh = defaultState();
    Object.keys(state).forEach((key) => delete state[key]);
    Object.assign(state, fresh);
    resetDrawerStates();
    activeIndex = 1;
    assetTab = "images";
    assetNotice = "";
    projectInput.value = "";
    baselineState = cloneState(state);
    baselineSignature = stateSignature(state);
    renderTrack();
    renderEditor({ resetScroll: true });
    renderAssets();
    renderInspector();
    save();
    updateDirtyBadge();
    await loadProjects();
  }

  projectInput.addEventListener("change", () => applyProjectName(projectInput.value));
  projectSelect.addEventListener("change", () => {
    const name = projectSelect.value;
    projectSelect.value = "";
    if (!name) return;
    switchProject(name);
  });
  projectNewButton.addEventListener("click", newProject);
  projectSaveButton.addEventListener("click", () => saveProject());
  projectDeleteButton.addEventListener("click", () => deleteProject());

  projectBox.append(projectInput, projectSelect, projectNewButton, projectSaveButton, projectDeleteButton, projectDirtyBadge);
  topLeft.append(kicker, title, version, shotId, projectBox);
  loadProjects();
  // 进工作台就重扫一次成片库：让「续镜基准」列出的都是磁盘上真有的 Take
  //（上次退出后手工删掉/加进去的成片也一并认回来）。
  void reloadOutputTakes(state.project?.name ?? "", { rebuild: true });
  /**
   * 基线初始化：当前项目如果有已保存的快照，就以那份快照为准
   *（界面上的设置与「最后一次保存」之间的差异才算未保存）。
   */
  (async () => {
    const name = normalizeProjectName(state.project?.name);
    if (name) {
      try {
        const payload = await h3sdGet(`/h3sd/projects/load?name=${encodeURIComponent(name)}`);
        const snapshot = payload?.state;
        if (snapshot && typeof snapshot === "object") {
          baselineState = cloneState(snapshot);
          baselineSignature = stateSignature(baselineState);
          updateDirtyBadge();
          return;
        }
      } catch (error) {
        // 读不到就按「打开工作台时的状态」算。
      }
    }
    baselineState = cloneState(state);
    baselineSignature = stateSignature(state);
    updateDirtyBadge();
  })();
  const topCenter = el("div", "h3sd-topbar-center");
  const libraryButton = button("h3sd-mini", "成片库", async () => {
    try {
      // 只显示当前项目文件夹里的成片（用户反馈第 7 条）。
      await openLibraryDialog({ project: state.project?.name || "" });
    } catch (error) {
      await alertDialog({ title: "打开成片库失败", message: `打开成片库失败：${error?.message ?? error}` });
    }
  });
  const materialsButton = button("h3sd-mini", "素材库", () => {
    // 顶栏「素材库」＝项目素材面板：上传、删除、移出都在里面。
    openPoolDialog({
      state,
      shot: shot(),
      group: assetTab,
      onChange: () => {
        renderAssets();
        renderEditor();
        save();
      },
    });
  });
  const exportPackButton = button("", "导出导演包", async () => {
    // 未命名项目不导出：包名与素材落地目录都依赖项目名，
    // 兜底成「未命名项目」会在磁盘上造出一个没有主人的目录。
    if (!projectIsNamed(state)) {
      await alertDialog({
        title: "项目未命名",
        message: "当前是「待命名项目」。\n请先在左上角给这个项目起个名字，再导出导演包。",
      });
      return;
    }
    // 导出前先拦冲突：包是往外送的，冲突的包流出去 → 对方导入后才发现问题，
    // 双方返工、还容易互相甩钲。在自己这一侧拦住最省事。
    const conflicts = continuityConflicts(state);
    if (conflicts.length) {
      const lines = [
        `这个项目里有 ${conflicts.length} 处「镜头模式 × 衔接方式」冲突，导出已拦下：`,
        "",
      ];
      for (const item of conflicts) {
        lines.push(
          `· 镜头${item.index}：镜头模式「${modeLabel(item.mode)}」与 生效衔接方式「${item.continuity}」冲突`
          + `（根因：${item.root === "global" ? "全局衔接方式" : "本镜的衔接方式"}）`,
        );
        const candidates = item.candidates ?? [];
        if (candidates.length) {
          lines.push(
            `    可以改成：${candidates.map((name) => `${name}（${continuityEffect(name)}）`).join(" / ")}`,
          );
        }
      }
      lines.push("");
      lines.push("请在中间栏逐条改完（改镜头模式或改衔接方式，改哪一边由你决定），再导出。");
      await alertDialog({ title: "导出被拦下了", message: lines.join("\n") });
      return;
    }
    try {
      const result = await exportDirectorPack({
        state,
        project: state.project?.name || "导演包",
      });
      const missing = result.missing ?? [];
      if (missing.length) {
        await alertDialog({
          title: "导出的导演包缺素材",
          message: `包已经下载，但有 ${missing.length} 份素材文件找不到，没写进包里：\n${missing.map((item) => `· ${item}`).join("\n")}`,
        });
      }
    } catch (error) {
      await alertDialog({ title: "导出失败", message: `导出失败：${error?.message ?? error}` });
    }
  });
  exportPackButton.title = "把当前项目的成品导演稿与参考素材打成一个 .h3sdpack.zip";
  // 「清空」：把工作台**内容**清成空白，但**不清除当前项目**。
  // 为什么单独给一个按钮：改项目名只换名字，分镜、提示词、素材池都还在原地；
  // 真要推倒重来的时候，得有一个入口把它们一次清干净——而且动手前必须先问一句。
  // 为什么保留项目：项目名是成片目录、项目快照与素材归属的锚点，
  // 顺手把它抹回「待命名项目」等于把用户从当前项目里踢出去，
  // 清完还得重新起名、重新保存才能继续干活。
  async function clearWorkbench() {
    // 有名字的项目才谈得上「保留项目」；待命名项目本来就无主，照旧清成空白。
    const projectName = normalizeProjectName(state.project?.name);
    const keepProject = Boolean(projectName);
    const confirmed = await confirmDialog({
      title: keepProject ? `清空「${projectName}」的内容` : "清空工作台",
      message: [
        keepProject
          ? `工作台内容会清成空白，但仍留在「${projectName}」这个项目里：`
          : "整个工作台会回到默认的空白状态：",
        "· 分镜只保留 1 个空镜头，现在这些分镜的提示词与素材绑定全部消失",
        "· 全局提示词清空",
        "· 素材池清空（只断引用，不动磁盘文件）",
        keepProject
          ? `· 项目名保留为「${projectName}」（不会回到「${PENDING_PROJECT_LABEL}」）`
          : "· 项目名回到「待命名项目」（未命名不能生成）",
        "",
        "磁盘上的素材文件、服务器上已有的成片记录都不会被删除。",
        keepProject
          ? "服务器上已保存的项目文件还是旧内容：点「保存项目」才会被这次清空覆盖；不保存就关掉，旧内容会回来。"
          : "",
        keepProject ? "确定要清空这个项目的内容吗？" : "这一步不可撤销，确定要清空吗？",
      ].filter(Boolean).join("\n"),
      confirmText: "清空",
    });
    if (!confirmed) return;
    // 原地改同一个 state 对象：工作台内外都指着它，
    // 换成新对象的话入口卡片会停在旧状态上。
    const fresh = defaultState();
    // 保留项目身份（名字、集数、场次都跟着留着）：清的是内容，不是项目。
    if (keepProject) fresh.project = cloneState(state.project);
    Object.keys(state).forEach((key) => delete state[key]);
    Object.assign(state, fresh);
    resetDrawerStates();
    activeIndex = 1;
    assetTab = "images";
    assetNotice = "";
    projectInput.value = state.project.name;
    if (!keepProject) {
      // 待命名项目没有可保存的项目文件，清空后的状态直接作为新基线。
      baselineState = cloneState(state);
      baselineSignature = stateSignature(state);
    }
    // 保留了项目时基线不动：服务器上那份快照还是旧内容，
    // 角标如实显示「未保存」，让用户自己决定什么时候点「保存项目」覆盖它。
    renderTrack();
    renderEditor({ resetScroll: true });
    renderAssets();
    renderInspector();
    save();
    updateDirtyBadge();
    await loadProjects();
  }
  const clearButton = button("h3sd-danger", "清空", clearWorkbench);
  clearButton.title = "把工作台内容清成空白（分镜只留 1 个），保留当前项目";
  const importPackButton = button("", "导入导演包", async () => {
    // 未命名项目不导入：导入的内容要并入某个项目，素材也要落到项目子目录。
    if (!projectIsNamed(state)) {
      await alertDialog({
        title: "项目未命名",
        message: "当前是「待命名项目」。\n请先在左上角给这个项目起个名字，再导入导演包。",
      });
      return;
    }
    openDirectorPackImport({
      state,
      onImported: (nextState) => {
        Object.assign(state, nextState);
        // 导演包会换掉整套分镜（分镜 id 还是 shot-N）：抽屉状态跟着换。
        resetDrawerStates();
        // 全局提示词里的 @别名 对每一镜都生效：不调用的话，导进来的公共素材
        // 只会待在素材池里，不会真的绑到各镜的素材位上。
        applyGlobalMentions();
        activeIndex = Math.min(Math.max(1, Number(state.ui?.focus_index) || 1), state.shots.length);
        renderTrack();
        renderEditor({ resetScroll: true });
        renderAssets();
        renderInspector();
        save();
      },
      // 冲突处理窗口里改了档位：重画一遍并存回去。
      onChanged: () => {
        renderTrack();
        renderEditor();
        renderAssets();
        renderInspector();
        save();
      },
    });
  });
  importPackButton.title = "导入 .h3sdpack.zip、第三方导演台成品包或 v5 时间轴，素材自动落位并填进主体参考素材";
  // 「素材库」「成片库」搬到左栏各自的位置去了，顶栏只剩这三个入口。
  // 顺序按「清空 | 导入导演包 | 导出导演包」：破坏性操作放最左，导出放最右。
  topCenter.append(clearButton, importPackButton, exportPackButton);
  const closeButton = button("h3sd-close", "×", async () => {
    // 有未保存的改动时，先问一句：保存 / 不保存 / 取消。
    // 「不保存」＝把状态整体回滚到最后一次保存的样子（节点上也不留这些改动），
    // 这样「未保存的修改退出后不生效」才是真的。
    if (isDirty()) {
      const choice = await confirmUnsaved();
      if (choice === "cancel") return;
      if (choice === "save") {
        if (!(await saveProject())) return;
      } else {
        replaceState(cloneState(baselineState));
        activeIndex = Math.min(Math.max(1, Number(state.ui?.focus_index) || 1), state.shots.length);
        state.ui.focus_index = activeIndex;
        state.ui.active_shot = state.shots[activeIndex - 1]?.id ?? "";
        projectInput.value = normalizeProjectName(state.project?.name);
        save();
        renderTrack();
        renderEditor();
        renderAssets();
        renderInspector();
      }
    }
    window.clearInterval(timerHandle);
    removeRuntimeListener?.();
    page.remove();
  });
  closeButton.setAttribute("aria-label", "关闭工作台");

  /* 帮助抽屉：段落级的长说明都搬到这里，参数行只留问号提示。 */
  const HELP_SECTIONS = [
    {
      title: "模型与运行档位",
      items: [
        "主模型、语言核心、视觉核心、声音核心：从没选过时自动填入目录里第一个匹配项（内核默认优先）；目录里一个都没有时面板顶部会挂红色横幅，并且不让开始生成。",
        "Turbo 加速权重按家族分两个下拉（多参一个、其余四种模式一个），默认不挂：不挂就按参数里的步数跑；挂上之后步数超过权重上限会自动按上限跑。",
        "「每镜结束卸载模型」：默认每镜都卸载（最稳）；不卸载＝权重常驻显存，只建议单镜或显存富余时用。",
        "面板底部的文件清单列出这一趟真正会加载的模型，并标出是用户选择还是内核默认。",
      ],
    },
    {
      title: "主体参考素材",
      items: [
        "两行固定：参考人物、参考背景。点输入框展开素材清单，点一下选中、再点一下取消，可以多选。",
        "选中的素材会同时绑定并开启本镜的素材位：用途声明句与微调提示词只对**已开启**的素材生效，绑着不开的话界面看着有用途、提示词里却没有。",
        "两个桶互斥：一份素材同一时刻只能在一行里；在另一行点它＝把它挪过来，素材本身仍然留在本镜。",
        "每份素材下面的微调提示词会追加进它自己的用途声明句（Refine: …），只影响这一份素材。",
        "只要素材、不想给它用途声明，就别放进这两行：它会作为普通参考素材参与生成，只占编号。",
      ],
    },
    {
      title: "声音",
      items: [
        "全局三档：生成声音 / 使用原声 / 静音。逐镜在右栏「分镜参数」里覆盖（跟随全局 / 生成声音 / 使用原声 / 静音）。",
        "使用原声优先取参考视频的原声，其次参考音频，都没有就回退成生成声音并提示；静音一定不产音轨。",
      ],
    },
    {
      title: "衔接方式",
      items: [
        "衔接方式五档：独立分镜 / 多参续镜 / 首帧续镜 / 尾帧续镜 / 高级多参续镜。在右栏「分镜参数」里逐镜设，全局那一份是所有镜头的默认值。",
        "独立分镜：完全硬切，不承接上一镜的任何东西；所有镜头模式都能选。",
        "多参续镜：上一镜的成片尾帧作为额外参考帧送进 H3，多参考素材保持开启；只在多参模式可用。",
        "首帧续镜：锁定首帧模式，本镜首帧＝上一镜成片的最后一帧；其它镜头模式不可选。",
        "尾帧续镜：锁定尾帧模式，本镜尾帧＝上一镜成片的最后一帧；其它镜头模式不可选。",
        "高级多参续镜＝段间引导：把上一镜的运动上下文接进这一镜；首尾帧模式不适用，其余模式都行。",
        "选中「高级多参续镜」之后，上下文帧数、引导方式、重绘幅度、保完整会紧跟它出现在同一格里。",
        "上下文帧数 5 / 22 / 39 / 56：帧数越多动作接得越稳，也越吃显存。",
        "引导＝把上一镜硬锁进条件；引导+重绘＝把上一镜当运动初值，接缝按重绘幅度重画。",
        "「保完整」保留上一镜的完整尾巴。首镜没有上一镜，所有续镜方式在首镜自动失效。",
      ],
    },
    {
      title: "素材库",
      items: [
        "「上传素材」把系统里选中的文件复制进项目文件夹（重名自动加 _1 / _2），并全部填进素材池。",
        "「删除」连磁盘上的文件一起删；「移出素材库」只清引用，磁盘文件保持不动。",
        "左栏素材列表的开关默认关闭；打开＝绑到本镜该类型的下一个空闲槽位（图 9 / 视 3 / 声 3），关闭＝解绑并释放槽位。",
        "关键帧（首帧 / 尾帧）走另外两个槽位，不占 9 / 3 / 3 的名额。",
      ],
    },
  ];
  const helpPanel = el("div", "h3sd-help");
  helpPanel.hidden = true;
  helpPanel.append(el("h3", "", "帮助"));
  for (const section of HELP_SECTIONS) {
    const block = el("section");
    block.append(el("strong", "", section.title));
    for (const item of section.items) block.append(el("p", "", item));
    helpPanel.appendChild(block);
  }
  const helpButton = button("h3sd-mini", "?");
  helpButton.title = "打开帮助（各面板的说明都在这里）";
  helpButton.setAttribute("aria-label", "打开帮助");
  helpButton.addEventListener("click", () => {
    helpPanel.hidden = !helpPanel.hidden;
  });
  const topRight = el("div", "h3sd-topbar-right");
  topRight.append(helpButton, closeButton);
  topbar.append(topLeft, topCenter, topRight);
  page.append(helpPanel);

  /* -------------------------- 镜头轨 -------------------------- */
  const track = el("section", "h3sd-track");
  const trackHead = el("div", "h3sd-track-head");
  const trackTitle = el("strong", "", "镜头轨");
  const trackNote = el("small", "", "");
  const trackActions = el("div", "h3sd-mini-row");
  const addShotButton = button("h3sd-mini", "＋ 添加分镜", () => {
    const template = defaultShot(state.shots.length + 1);
    template.prompt_text = "";
    // 新分镜从空白开始：素材开关默认是关的，带哪些素材由用户自己开。
    state.shots.push(template);
    setActive(state.shots.length);
    assetNotice = "新分镜已创建：素材开关默认关闭，需要的素材自己打开。";
  });
  const selectAllButton = button("h3sd-mini", "全选", () => {
    writeRunPlan(state, state.shots.map((_, index) => index + 1));
    syncTrackChecks();
    save();
  });
  const selectNoneButton = button("h3sd-mini", "全不选", () => {
    writeRunPlan(state, []);
    syncTrackChecks();
    save();
  });
  trackActions.append(addShotButton, selectAllButton, selectNoneButton);
  // 「成片库」搬到「镜头轨」标题后面：同一行，不另起一行占地方。
  const trackTitleRow = el("div", "h3sd-track-title-row");
  trackTitleRow.append(trackTitle, libraryButton);
  trackHead.append(trackTitleRow, trackNote, trackActions);
  track.append(trackHead);

  const moveShot = (index, offset) => {
    const target = index + offset;
    if (target < 0 || target >= state.shots.length) return;
    const [item] = state.shots.splice(index, 1);
    state.shots.splice(target, 0, item);
    activeIndex = target + 1;
    state.ui.focus_index = activeIndex;
    state.ui.active_shot = shot()?.id ?? "";
    renderTrack();
    renderEditor();
    renderAssets();
    save();
  };

  const duplicateShot = (index) => {
    const source = state.shots[index];
    const copy = JSON.parse(JSON.stringify(source));
    copy.id = `shot-${Date.now().toString(36)}`;
    copy.title = `${source.title} 副本`;
    copy.status = "pending";
    state.shots.splice(index + 1, 0, copy);
    setActive(index + 2);
  };

  const removeShot = async (index) => {
    if (state.shots.length <= 1) {
      await alertDialog({ title: "无法删除", message: "至少要保留一个镜头。" });
      return;
    }
    const confirmed = await confirmDialog({
      title: "删除镜头",
      message: `确认删除「${state.shots[index].title}」？\n该镜头会从本次生成计划里移除。`,
      confirmText: "删除",
      danger: true,
    });
    if (!confirmed) return;
    state.shots.splice(index, 1);
    const plan = parseRunPlan(state).filter((item) => item <= state.shots.length);
    writeRunPlan(state, plan);
    setActive(Math.min(index + 1, state.shots.length));
  };

  const toggleRun = (index, enabled) => {
    const plan = new Set(parseRunPlan(state));
    if (enabled) plan.add(index);
    else plan.delete(index);
    writeRunPlan(state, [...plan].sort((a, b) => a - b));
    // 只同步勾选状态，不重建整条镜头轨：重建会把子节点全部清空，
    // scrollLeft 随之归零，于是每点一次勾选框整条轨就往前跳回第 1 镜。
    syncTrackChecks();
    save();
  };

  /**
   * 把「本次生成」的勾选状态同步到现有卡片上（不重建卡片）。
   *
   * 卡片的顺序就是镜头顺序，`querySelectorAll` 拿到的是同一顺序，
   * 所以第 N 个复选框对应第 N 镜。
   */
  function syncTrackChecks() {
    const plan = new Set(parseRunPlan(state));
    track.querySelectorAll(".h3sd-plan-check input").forEach((input, index) => {
      input.checked = plan.has(index + 1);
    });
    updatePlanSummary();
  }

  function renderTrack() {
    // 重建卡片前记下横向滚动位置：先清空子节点会让 scrollWidth 缩水、scrollLeft 归零。
    // 用户横着翻到第 30 镜时，任何一次重画（改设置、冲突刷新）都不该把他弹回开头。
    const keepScroll = track.scrollLeft;
    [...track.children].slice(1).forEach((child) => child.remove());
    const plan = new Set(parseRunPlan(state));
    state.shots.forEach((item, index) => {
      const card = el("article", "h3sd-shotcard");
      if (index + 1 === activeIndex) card.classList.add("active");
      // 来源徽标：全局分镜（完全跟随全局）／自定分镜（有自己定的项）。
      // 边框优先级：冲突红 > 选中态青 > 自定浅黄 > 默认深色。
      const globalShot = isGlobalShot(item, state);
      card.classList.add(globalShot ? "global" : "own");
      if (conflictIndexSet().has(index + 1)) card.classList.add("conflict");
      const badge = el("span", "h3sd-shotcard-badge", globalShot ? "全局" : "自定");
      const ownItems = ownItemsOfShot(item, state);
      badge.title = globalShot
        ? "全局分镜：衔接方式、生成模式与所有参数都跟随全局。"
        : `自定分镜：自己定了${ownItems.join("、") || "部分设置"}。`;
      card.append(badge);
      const top = el("div", "h3sd-shotcard-top");
      top.append(el("span", "h3sd-shotcard-index", String(index + 1).padStart(2, "0")));
      const name = el("strong", "", item.title || `镜头${index + 1}`);
      top.append(name);
      const meta = el("small", "", `${modeLabel(item.mode)}｜${formatDurationSeconds(item.production?.duration_seconds ?? state.globals.duration_seconds)}s`);
      const checkLabel = el("label", "h3sd-plan-check");
      const check = el("input");
      check.type = "checkbox";
      check.checked = plan.has(index + 1);
      check.title = "参与本次生成";
      check.addEventListener("change", () => toggleRun(index + 1, check.checked));
      checkLabel.append(check, document.createTextNode("本次生成"));
      const actions = el("div", "h3sd-shotcard-actions");
      const up = button("h3sd-mini", "◀", () => moveShot(index, -1));
      up.title = "前移";
      up.disabled = index === 0;
      const down = button("h3sd-mini", "▶", () => moveShot(index, 1));
      down.title = "后移";
      down.disabled = index === state.shots.length - 1;
      const copy = button("h3sd-mini", "⧉", () => duplicateShot(index));
      copy.title = "复制镜头";
      const remove = button("h3sd-mini danger", "✕", () => removeShot(index));
      remove.title = "删除镜头";
      actions.append(up, down, copy, remove);
      card.append(top, meta, checkLabel, actions);
      // 勾选「本次生成」时不能走 setActive：setActive 会重建整条镜头轨，
      // 复选框一旦被替换，随后的 change 事件就落不到监听器上，计划不会更新。
      // 同理，勾选本身也走 syncTrackChecks 就地改状态，不重建卡片。
      card.addEventListener("click", (event) => {
        if (event.target.closest(".h3sd-plan-check")) return;
        setActive(index + 1);
      });
      track.append(card);
    });
    updatePlanSummary();
    shotId.textContent = `${normalizeProjectName(state.project.name) || PENDING_PROJECT_LABEL}｜第${activeIndex}镜`;
    // 卡片重建完再把横向位置放回去（新内容更长时浏览器会自己夹到合法范围）。
    if (track.scrollLeft !== keepScroll) track.scrollLeft = keepScroll;
  }

  /* -------------------------- 素材区 -------------------------- */
  const assetsPanel = el("aside", "h3sd-assets");
  const assetsHead = el("div", "h3sd-section-head");
  const assetsTitle = el("strong", "", "当前模式素材");
  const assetsNote = el("small", "", "");
  const tabs = el("div", "h3sd-tabs");
  // 「素材库」搬到「当前模式素材」标题后面：同一行。
  // 原来的四个计数位（图片库 N / 视频库 N / 声音库 N / 关键帧库 N）已经下线：
  // 左栏现在直接是素材列表，计数没有意义了。
  const assetsTitleRow = el("div", "h3sd-section-title-row");
  // 「上传素材」紧跟在「素材库」后面（用户第 26 条）：两个入口并排摆在一起，
  // 不用再往下翻找上传按钮。上传哪种素材由当前页签决定（参考图 / 参考视频 / 参考声音）；
  // 关键帧页签不挂它 —— 那一页每行都自带「上传素材」，指哪一行更清楚。
  const assetUploadButton = button("h3sd-mini", "上传素材", () => {
    if (assetTab === "keyframes") return;
    uploadReferenceMaterials();
  });
  assetsTitleRow.append(assetsTitle, materialsButton, assetUploadButton);
  assetsHead.append(assetsTitleRow, assetsNote, tabs);
  const assetNoticeBox = el("div");
  const assetList = el("div", "h3sd-asset-list");
  assetsPanel.append(assetsHead, assetNoticeBox, assetList);

  /**
   * 画一条素材列表行：缩略图 + @别名 + 文件名 + 开关。
   *
   * 开关默认关闭。打开＝这份素材绑定到本镜该类型的下一个空闲槽位；
   * 关闭＝解绑并释放槽位。已开启的素材排在最前面（按开启顺序）。
   *
   * @param {object} current 当前分镜
   * @param {object} entry 素材池条目
   * @returns {HTMLElement} 素材行
   */
  /**
   * 打开素材库并锁定到某个槽位（点缩略图换素材）。
   *
   * target：{ kind: "images", index: 0 } ＝参考图片1；
   *        { keyframe: "first_frame" } ＝首帧关键帧。
   * 不传 target 就是普通浏览（顶栏「素材库」按钮的老用法）。
   *
   * @param {object|null} target 目标槽位
   */
  function openPoolForSlot(target) {
    openPoolDialog({
      state,
      shot: shot(),
      group: target?.kind ?? assetTab,
      target,
      onChange: () => {
        renderAssets();
        renderEditor();
        save();
      },
    });
  }

  /**
   * 把一个文件传进素材池：复制进项目文件夹 → 写进素材池。
   *
   * 左栏（参考素材行 / 关键帧行）与素材库共用这一条流程：
   * 重名自动加 _1 / _2，不会覆盖项目文件夹里的同名文件。
   *
   * @param {File} file 待上传的文件
   * @param {string} kind image / video / audio
   * @param {object} [options]
   * @param {function} [options.onProgress] 分片进度回调 (已传字节, 总字节)
   * @param {function} [options.onChunked] 触发分片时的回调（用来弹进度窗）
   * @returns {Promise<object>} 新的素材池条目
   */
  async function uploadFileToPool(file, kind, options = {}) {
    const subfolder = await projectMaterialSubdir(state.project?.name ?? "");
    const result = await uploadIntoPool(file, {
      kind,
      subfolder,
      pool: state.materials?.pool ?? [],
      // 项目名要透传下去：分片上传时服务端据此算落盘目录。
      project: state.project?.name ?? "",
      onProgress: options.onProgress,
      onChunked: options.onChunked,
    });
    state.materials.pool = result.pool;
    return result.entry;
  }

  /**
   * 参考素材区上传：一次可以选多个文件，图片 / 视频 / 声音能同批混选。
   *
   * 每个文件按**自己的类型**占用本镜该类型的下一个空闲槽位（图 9 / 视 3 / 声 3）。
   * 槽位满了要明确提示，不静默失败：文件仍然进素材库，只是没占参考位。
   */
  async function uploadReferenceMaterials() {
    const kindLabels = { image: "图片", video: "视频", audio: "声音" };
    const input = el("input");
    input.type = "file";
    // 用扩展名清单而不是 MIME 通配：浏览器会把多个 MIME 家族拆成三个筛选条目、
    // 默认只显示第一种，于是「一次选不了图片、视频、声音」。
    input.accept = MEDIA_ACCEPT;
    input.multiple = true;
    input.addEventListener("change", async () => {
      const files = [...(input.files ?? [])];
      if (!files.length) return;
      const current = shot();
      if (!current) return;
      // 先分出「能传」与「不能传」：不支持的类型直接点名报出来，不当图片处理。
      const supported = [];
      const skipped = [];
      for (const file of files) {
        const kind = mediaKindOfFile(file);
        if (!kind) {
          skipped.push(file.name);
          continue;
        }
        supported.push({ file, kind });
      }
      if (!supported.length) {
        await alertDialog({
          title: "这些文件传不了",
          message: `不支持的文件类型（只收图片 / 视频 / 声音）：\n${skipped
            .map((name) => `· ${name}`)
            .join("\n")}`,
        });
        return;
      }
      assetUploadButton.disabled = true;
      const bound = [];
      const failed = [];
      let progress = null;
      try {
        for (let index = 0; index < supported.length; index += 1) {
          const item = supported[index];
          assetsNote.textContent = `上传中 ${index + 1} / ${supported.length} 个…`;
          let entry = null;
          try {
            entry = await uploadFileToPool(item.file, item.kind, {
              // 触发分片就弹窗：告诉用户为什么改分片、传到哪了。
              onChunked: ({ file, total, chunkSize }) => {
                progress?.close();
                progress = openProgressDialog({
                  title: "文件较大，正在分片上传",
                  note: [
                    `${file.name}（${(total / 1048576).toFixed(1)} MB）超过服务端单次上传上限，`,
                    `已自动改用分片上传：每片 ${(chunkSize / 1048576).toFixed(0)} MB，约 ${Math.ceil(
                      total / chunkSize,
                    )} 片。`,
                    "传输完成前请不要关闭窗口。",
                  ].join("\n"),
                });
              },
              onProgress: (done, total) => {
                const ratio = total ? done / total : 0;
                progress?.update(
                  `正在上传 ${item.file.name}（第 ${index + 1} / ${supported.length} 个）· ${(
                    done / 1048576
                  ).toFixed(1)} / ${(total / 1048576).toFixed(1)} MB（${Math.round(ratio * 100)}%）`,
                  ratio,
                );
              },
            });
          } catch (error) {
            failed.push({ name: item.file.name, reason: error?.message ?? String(error) });
            continue;
          }
          const enabled = enableMaterialSlot(current, entry);
          if (!enabled.ok) {
            // 装不下参考位：文件已经在素材库里了，只是没占位 —— 说清楚，不静默丢弃。
            failed.push({ name: item.file.name, reason: enabled.reason ?? "本镜的素材位已经满了。" });
            continue;
          }
          bound.push({
            entry,
            label: slotLabel(assetGroupForKind(item.kind), enabled.index ?? 0),
          });
        }
      } finally {
        progress?.close();
        progress = null;
        assetUploadButton.disabled = false;
      }
      if (bound.length) ensureReferenceMode();
      renderAssets();
      save();
      // 结果要说清楚：哪些进了参考位、哪些没进、哪些没传上去。
      const lines = [];
      if (bound.length) {
        const counts = { image: 0, video: 0, audio: 0 };
        for (const item of bound) counts[item.entry.kind] = (counts[item.entry.kind] ?? 0) + 1;
        const detail = Object.entries(counts)
          .filter(([, count]) => count)
          .map(([kind, count]) => `${kindLabels[kind] ?? kind} ${count}`)
          .join(" / ");
        lines.push(`已上传 ${bound.length} 项：${detail}。`);
        lines.push(`占用参考位：${bound.map((item) => item.label).join("、")}。`);
      }
      if (failed.length) {
        lines.push("", "这些没能进参考位：");
        for (const item of failed) lines.push(`· ${item.name}：${item.reason}`);
      }
      if (skipped.length) {
        lines.push("", "不支持的文件类型（已跳过）：");
        for (const name of skipped) lines.push(`· ${name}`);
      }
      if (failed.length || skipped.length) {
        await alertDialog({ title: "上传完成，有几项没进去", message: lines.join("\n") });
        return;
      }
      assetNotice = lines.join(" ");
      renderAssets();
    });
    input.click();
  }

  /**
   * 参考素材行的「上传素材 / 更换素材」。
   *
   * 已经占着槽位 → 换掉那个槽位里的素材（原来那份留在素材库里，只是不再被本镜引用）；
   * 还没进本镜 → 占用该类型下一个空闲槽位（与顶部「上传素材」同一套行为）。
   *
   * @param {object} current 当前分镜
   * @param {object} entry 这一行对应的素材池条目
   * @param {string} group 素材分组：images / videos / audios
   * @param {number} index 它占着的槽位下标；-1＝还没进本镜
   */
  async function uploadIntoSlot(current, entry, group, index) {
    const kind = entry.kind ?? "image";
    const input = el("input");
    input.type = "file";
    input.accept = kind === "image" ? "image/*" : kind === "video" ? "video/*" : "audio/*";
    input.addEventListener("change", async () => {
      const file = input.files?.[0];
      if (!file) return;
      try {
        const newEntry = await uploadFileToPool(file, kind);
        const slots = current.assets?.[group] ?? [];
        const oldSlot = index >= 0 ? slots[index] : null;
        const oldId = oldSlot?.pool_id ?? "";
        const oldIncludeAudio = Boolean(oldSlot?.include_audio);
        // 先开新的：位满时旧素材还留在原位，不会先把用户的素材拆了。
        const enabled = enableMaterialSlot(current, newEntry);
        if (!enabled.ok) {
          await alertDialog({
            title: "素材位已满",
            message: enabled.reason ?? "本镜的素材位已经满了。",
          });
          renderAssets();
          save();
          return;
        }
        if (oldId && oldId !== newEntry.id) {
          // 换掉：旧素材从本镜移出（素材库条目保留，只是不再被本镜引用）。
          releaseMaterialSlot(current, oldId);
        }
        // 视频槽位的「原声」开关跟着素材走：换素材不该把设置弄丢。
        if (oldIncludeAudio && enabled.slot && enabled.slot !== oldSlot) {
          enabled.slot.include_audio = true;
        }
        ensureReferenceMode();
        renderAssets();
        save();
      } catch (error) {
        await alertDialog({ title: "上传失败", message: `上传失败：${error?.message ?? error}` });
      }
    });
    input.click();
  }

  /**
   * 参考素材行：素材池里的一条素材在本镜的样子。
   *
   * 三个动作与关键帧行完全一致：点缩略图替换、上传素材 / 更换素材、移除素材。
   *
   * @param {object} current 当前分镜
   * @param {object} entry 素材池条目
   * @param {number} [slotIndex] 它占着的槽位下标；-1＝素材池里有、还没进本镜
   * @returns {HTMLElement} 素材行
   */
  function materialRow(current, entry, slotIndex = -1) {
    const kind = entry.kind ?? "image";
    const group = assetGroupForKind(kind);
    const slots = current.assets?.[group] ?? [];
    // slotIndex ≥ 0＝这一行占着本镜的一个槽位；-1＝还没进本镜。
    const index = slotIndex >= 0 ? slotIndex : slots.findIndex((item) => item.pool_id === entry.id);
    const slot = index >= 0 ? slots[index] : null;
    const on = Boolean(slot?.enabled);
    const bound = index >= 0;
    const row = el("article", `h3sd-material-row${on ? " on" : ""}`);
    const thumb = el("div", "h3sd-material-thumb pick");
    // 点缩略图：已进本镜的 → 进素材库换掉它占着的那个槽位；
    // 还没进本镜的 → 直接占一个空位加进来。
    thumb.title = bound ? "点缩略图到素材库里换素材" : "点缩略图：把这份素材加进本镜参考";
    thumb.addEventListener("click", async () => {
      if (bound) {
        openPoolForSlot({ kind: group, index });
        return;
      }
      const result = enableMaterialSlot(current, entry);
      if (!result.ok) {
        await alertDialog({ title: "加不进这个素材", message: result.reason ?? "本镜的素材位已经满了。" });
        return;
      }
      ensureReferenceMode();
      renderAssets();
      save();
    });
    if (kind === "image") {
      const image = el("img");
      image.src = viewUrl(entry.filename);
      image.alt = entry.alias ?? entry.filename;
      image.loading = "lazy";
      thumb.appendChild(image);
    } else if (kind === "video") {
      const video = el("video");
      video.src = viewUrl(entry.filename);
      video.muted = true;
      video.preload = "metadata";
      thumb.appendChild(video);
    } else {
      thumb.appendChild(el("span", "", "♪"));
    }
    const copy = el("div", "h3sd-material-copy");
    copy.append(el("strong", "", `@${aliasKey(aliasWithoutAt(entry.alias))}`));
    copy.append(el("small", "", entry.filename ?? ""));
    if (bound) {
      copy.append(el("small", "h3sd-material-slot", `${slotLabel(group, index)} · ${on ? "已开启" : "未开启"}`));
    }
    // 主体标注：这张图被哪些主体引用（在「主体参考素材」面板里改）。
    const subjectNames = subjectNamesOf(current, entry.id);
    if (subjectNames.length) {
      copy.append(el("small", "h3sd-asset-usage", `主体：${subjectNames.join("、")}`));
    }
    // 上传：选本机文件放进这个槽位（有素材＝换掉这份；没占槽位＝占下一个空闲位）。
    const upload = button("h3sd-upload", "上传", () => {
      uploadIntoSlot(current, entry, group, bound ? index : -1);
    });
    upload.title = bound
      ? "上传一个新文件，替换这个槽位里的素材"
      : "上传一个文件，占用本镜该类型下一个空闲参考位";
    copy.append(upload);
    if (bound) {
      // 更换素材：到素材库里挑一份放进这个槽位（点缩略图是同一件事，这里做成显式按钮）。
      const change = button("h3sd-upload", "更换素材", () => {
        openPoolForSlot({ kind: group, index });
      });
      change.title = "到素材库里挑一份，替换这个槽位里的素材";
      copy.append(change);
      const remove = button("h3sd-upload h3sd-upload-remove", "移除素材", () => {
        releaseMaterialSlot(current, entry.id);
        renderAssets();
        save();
      });
      remove.title = "把这个素材从本镜移出，释放槽位";
      copy.append(remove);
    }
    const cell = el("div", "h3sd-material-cell");
    if (kind === "video" && slot) {
      const wrap = el("label", "h3sd-inline-check");
      const input = el("input");
      input.type = "checkbox";
      input.checked = Boolean(slot.include_audio);
      input.title = "同时参考这段视频的原声";
      input.addEventListener("change", () => {
        slot.include_audio = input.checked;
        // 声音抽屉的「原声轨来自」与「参考声音」都靠这个勾选算候选，必须当场重绘。
        renderAssets();
        save();
      });
      wrap.append(input, document.createTextNode("原声"));
      cell.appendChild(wrap);
    }
    // 达上限时开关置灰，并说清楚为什么（不是说明，是状态）。
    const limit = REFERENCE_SLOT_LIMITS[group] ?? slots.length;
    const enabledCount = slots.filter((item) => item.enabled && item.pool_id).length;
    const full = enabledCount >= limit;
    const kindText = kind === "image" ? "图片" : kind === "video" ? "视频" : "声音";
    const control = toggle(on, async (next) => {
      if (!next) {
        // 关闭＝解绑并释放槽位（后面素材的编号会往前挪）。
        releaseMaterialSlot(current, entry.id);
        renderAssets();
        save();
        return;
      }
      const result = enableMaterialSlot(current, entry);
      if (!result.ok) {
        await alertDialog({
          title: "开不了这个素材",
          message: result.reason ?? "本镜的素材位已经满了。",
        });
        renderAssets();
        return;
      }
      ensureReferenceMode();
      renderAssets();
      save();
    });
    if (!on && full) {
      control.disabled = true;
      control.title = `本镜${kindText}参考已达 ${limit} 个（节点上限）`;
    }
    cell.appendChild(control);
    row.append(thumb, copy, cell);
    return row;
  }

  /**
   * 关键帧行：首帧 / 尾帧。
   *
   * 关键帧走另外两个槽位，**不占**图片 9 / 视频 3 / 声音 3 的名额。
   *
   * @param {object} current 当前分镜
   * @param {string} which first_frame / last_frame
   * @param {string} label 首帧 / 尾帧
   * @returns {HTMLElement} 关键帧行
   */
  function keyframeRow(current, which, label) {
    const slot = current.assets?.[which] ?? { pool_id: "", enabled: false };
    const entry = poolEntryById(state, slot.pool_id);
    const row = el("article", `h3sd-material-row${slot.enabled ? " on" : ""}`);
    const thumb = el("div", "h3sd-material-thumb");
    // 关键帧：点缩略图（包括空槽位的「＋」）进素材库换素材。
    thumb.classList.add("pick");
    thumb.title = "点缩略图到素材库里换素材";
    thumb.addEventListener("click", () => openPoolForSlot({ keyframe: which }));
    if (entry) {
      const image = el("img");
      image.src = viewUrl(entry.filename);
      image.alt = label;
      thumb.appendChild(image);
    } else {
      thumb.appendChild(el("span", "", "＋"));
    }
    const copy = el("div", "h3sd-material-copy");
    copy.append(el("strong", "", label));
    copy.append(el("small", "", entry ? entry.filename : "尚未绑定素材"));
    // 上传：选本机文件放进这个关键帧（有素材＝换掉这份，没有＝填进去）。
    const upload = button("h3sd-upload", "上传", async () => {
      const input = el("input");
      input.type = "file";
      input.accept = "image/*";
      input.addEventListener("change", async () => {
        const file = input.files?.[0];
        if (!file) return;
        try {
          // 走共用上传流程（uploadFileToPool → uploadIntoPool）：
          // 文件落在本项目的素材子目录，素材库里就能把它当「本项目产物」删掉；
          // 重名自动加 _1 / _2，不再覆盖项目文件夹里的同名文件。
          const newEntry = await uploadFileToPool(file, "image");
          slot.pool_id = newEntry.id;
          slot.enabled = true;
          renderAssets();
          save();
        } catch (error) {
          await alertDialog({ title: "上传失败", message: `上传失败：${error?.message ?? error}` });
        }
      });
      input.click();
    });
    upload.title = "上传一张图，放进这个关键帧";
    copy.append(upload);
    // 更换素材：到素材库里挑一张放进这个关键帧（点缩略图是同一件事）。
    const change = button("h3sd-upload", "更换素材", () => {
      openPoolForSlot({ keyframe: which });
    });
    change.title = "到素材库里挑一张，放进这个关键帧";
    copy.append(change);
    if (entry) {
      const remove = button("h3sd-upload h3sd-upload-remove", "移除素材", () => {
        slot.pool_id = "";
        slot.enabled = false;
        renderAssets();
        save();
      });
      remove.title = "把这个关键帧清空";
      copy.append(remove);
    }
    const cell = el("div", "h3sd-material-cell");
    cell.appendChild(
      hintIcon(
        hintText(
          which === "first_frame" ? REF_HINTS.startSlot : REF_HINTS.endSlot,
          which === "first_frame"
            ? "这一镜的开场画面。「首帧续镜」时首帧由上一镜的成片尾帧自动注入，这里绑的图不参与；其余模式用这里绑定的首帧。"
            : "这一镜的结束画面。「尾帧续镜」时尾帧由上一镜的成片尾帧自动注入，这里绑的图不参与；其余模式用这里绑定的尾帧。",
        ),
      ),
    );
    cell.appendChild(
      toggle(Boolean(slot.enabled), async (next) => {
        if (next && !slot.pool_id) {
          await alertDialog({ title: "还缺素材", message: "先给这个关键帧上传一张图。" });
          return;
        }
        slot.enabled = next;
        renderAssets();
        save();
      }),
    );
    row.append(thumb, copy, cell);
    return row;
  }

  function renderAssets() {
    // 中栏「背景声与配乐」和「视觉参考设定」都是按本镜素材算的；
    // 这个函数有多处提前 return（无当前镜 / 关键帧页签 / 素材库为空），
    // 所以两块刷新必须放在最前面，左栏一改就同步，不能放在函数末尾。
    soundAudioRefresh?.();
    visualMarksRefresh?.();
    const current = shot();
    if (!current) return;
    assetsNote.textContent = `${current.title}｜${modeLabel(current.mode)}`;
    const kinds = [
      ["images", "参考图"],
      ["videos", "参考视频"],
      ["audios", "参考声音"],
      ["keyframes", "关键帧"],
    ];
    tabs.querySelectorAll(".h3sd-tab").forEach((item) => item.remove());
    for (const [key, label] of kinds) {
      const tab = button(`h3sd-tab${assetTab === key ? " active" : ""}`, label, () => {
        assetTab = key;
        state.ui.active_asset_tab = key;
        renderAssets();
        save();
      });
      tabs.append(tab);
    }

    /* 参考素材是否真的会生效：只有多参模式会把它们送进 H3。 */
    const referenceCount = countEnabledReferences(current);
    const usesReferences = current.mode === "Ref2VA";
    assetNoticeBox.replaceChildren();
    if (assetNotice) {
      const note = el("div", "h3sd-notice info");
      note.append(el("span", "", assetNotice));
      assetNoticeBox.append(note);
      assetNotice = "";
    } else if (!usesReferences && referenceCount > 0) {
      const note = el("div", "h3sd-notice");
      const text = el("span");
      text.append(el("b", "", `${modeLabel(current.mode)}模式不会使用参考素材。`));
      text.append(document.createTextNode(`本镜已开启 ${referenceCount} 项参考素材，切到多参模式后才会一起送进 H3。`));
      const jump = button("h3sd-mini", "切到多参模式", () => {
        current.mode = "Ref2VA";
        current.mode_own = current.mode !== state.globals.mode;
        assetNotice = "已切到多参模式：参考素材会随本镜一起送进 H3。";
        renderEditor();
        renderAssets();
        save();
      });
      note.append(text, jump);
      assetNoticeBox.append(note);
    } else if (!usesReferences && assetTab !== "keyframes") {
      const note = el("div", "h3sd-notice info");
      const text = el("span");
      text.append(el("b", "", "参考素材需要在多参模式下使用。"));
      text.append(document.createTextNode("开启素材会自动把本镜切到多参模式。"));
      const jump = button("h3sd-mini", "切到多参模式", () => {
        current.mode = "Ref2VA";
        current.mode_own = current.mode !== state.globals.mode;
        assetNotice = "已切到多参模式：参考素材会随本镜一起送进 H3。";
        renderEditor();
        renderAssets();
        save();
      });
      note.append(text, jump);
      assetNoticeBox.append(note);
    } else if (usesReferences) {
      const note = el("div", "h3sd-notice info");
      note.append(el("span", "", referenceCount
        ? `多参模式：本镜 ${referenceCount} 项参考素材会一起送进 H3。`
        : "多参模式：还没有开启参考素材，请至少开启一张参考图、参考视频或参考声音。"));
      assetNoticeBox.append(note);
    }

    // 「上传素材」住在标题行里、紧跟「素材库」：参考素材三个页签共用它，
    // 上传哪种素材由当前页签决定。关键帧页签不挂 —— 那一页每行自带「上传素材」。
    if (assetTab === "keyframes") {
      if (assetUploadButton.parentNode) assetUploadButton.remove();
    } else if (!assetUploadButton.parentNode) {
      assetsTitleRow.append(assetUploadButton);
    }
    if (assetTab !== "keyframes") {
      assetUploadButton.title =
        "一次可选多个图片 / 视频 / 声音：复制进项目文件夹并写进素材库，然后按各自的类型占用本镜的下一个空闲参考位";
    }

    assetList.replaceChildren();
    if (assetTab === "keyframes") {
      assetList.append(keyframeRow(current, "first_frame", "首帧"));
      assetList.append(keyframeRow(current, "last_frame", "尾帧"));
      return;
    }
    // 素材列表：本镜已占用的槽位排在前面（按槽位顺序＝运行期编号顺序），
    // 素材库里还没用上的排在后面 —— 点缩略图就能加进本镜。
    const kind = mediaKindFor(assetTab);
    const group = assetGroupForKind(kind);
    const slots = current.assets?.[group] ?? [];
    const boundRows = [];
    for (let index = 0; index < slots.length; index += 1) {
      const entry = poolEntryById(state, slots[index]?.pool_id ?? "");
      if (entry) boundRows.push({ entry, index });
    }
    const boundIds = new Set(boundRows.map((item) => item.entry.id));
    // 只列**当前项目**的素材：别的项目的素材换了项目就不该再出现。
    const rest = projectScopedPool(state).filter(
      (entry) => (entry.kind ?? "image") === kind && !boundIds.has(entry.id),
    );
    if (!boundRows.length && !rest.length) {
      assetList.append(el("p", "h3sd-empty-line", "素材库里还没有这类素材。点上面的「上传素材」或「素材库」加进来。"));
      return;
    }
    for (const item of boundRows) {
      assetList.append(materialRow(current, item.entry, item.index));
    }
    if (rest.length) {
      const kindText = kind === "image" ? "图片" : kind === "video" ? "视频" : "声音";
      assetList.append(el("p", "h3sd-asset-subhead", `素材库里还有 ${rest.length} 份${kindText}没用上：点缩略图加进本镜。`));
      for (const entry of rest) {
        assetList.append(materialRow(current, entry, -1));
      }
    }
  }

  /* --------------------------- 编辑区 -------------------------- */
  const editor = el("section", "h3sd-editor");

  /**
   * 「开始生成」按钮在下面才创建，这里先留一个位置。
   *
   * 为什么要提前声明：冲突禁用状态必须在**状态一变就重算**。
   * 只在运行态同步（syncRuntime）里算一次的话，用户改完衔接方式，
   * 按钮看上去还是可点的——那等于没拦。
   */
  let runButton = null;

  /**
   * 有「镜头模式 × 生效衔接方式」冲突时，把「开始生成」锁住。
   * 运行中不动它（那时按钮要能点「停止生成」），那一段由 syncRuntime 管。
   *
   * @returns {void}
   */
  const lockRunButtonOnConflict = () => {
    if (!runButton) return;
    if (runtimeIsActive(runtime) || runtime.phase === "stopping") return;
    const blocking = continuityConflicts(state).filter((item) => parseRunPlan(state).includes(item.index));
    runButton.disabled = blocking.length > 0;
    runButton.title = blocking.length > 0
      ? `有 ${blocking.length} 处镜头模式与衔接方式冲突，请先改掉再生成`
      : "按当前参数生成选中的镜头";
  };

  /**
   * 重画中栏（编辑区）。
   *
   * `options.resetScroll`：整栏内容被**换掉**时（切镜头、换项目、导入导演包）回到栏顶；
   * 只是改了一个设置（背景声与配乐、镜头模式、全局档）时**保持原来的滚动位置** ——
   * 整栏重画会先把内容清空，scrollTop 随之归 0，用户改完设置就被弹回栏顶。
   */
  function renderEditor(options) {
    const current = shot();
    if (!current) return;
    /* 编辑区要整个换掉了：先把还开着的浮层菜单收掉，别留下没人管的孤儿菜单。 */
    closeAllOverlays();
    // 改前记住，改后还原（内容重新铺好之后高度才准）。
    const keepScroll = options?.resetScroll ? 0 : editor.scrollTop;
    editor.replaceChildren();

    // 模式栏：五个模式**永远都能点**（模式优先语义）。
    // 与生效衔接方式不兼容时**不自动改任何一方** —— 由提示行指出冲突，改哪一边由用户决定。
    // 每种镜头模式是干什么的：悬浮在按钮上就能看到，不用猜。
    const MODE_HINTS = {
      T2VA: "文生音视频：只靠提示词生成画面与声音，不需要任何素材。",
      I2VA: "首帧音视频：从这张首帧开始；「首帧续镜」时首帧自动换成上一镜的尾帧。",
      FL2VA: "首尾帧音视频：开场与结束画面都指定，中间由模型补全。",
      L2VA: "尾帧音视频：指定这一镜的结束画面，倒着铺开整镜；「尾帧续镜」时这里接上一镜的尾帧。",
      Ref2VA: "多参音视频：参考图、参考视频、参考声音一起送进 H3；「多参续镜」时上一镜的尾帧也作为一张额外参考帧。",
    };
    const modebar = el("div", "h3sd-modebar");
    for (const [code, label] of modeOptions()) {
      const modeButton = button(
        `h3sd-mode${current.mode === code ? " active" : ""}`,
        label,
        async () => {
          // 模式优先：只改镜头模式，**不动衔接方式**。
          // 与生效衔接方式不兼容时由提示行指出冲突，改哪一边由用户自己决定。
          current.mode = code;
          current.mode_own = code !== state.globals.mode;
          // 素材页签跟着模式走（与作者原版一致）。
          assetTab = assetTabForMode(code);
          state.ui.active_asset_tab = assetTab;
          // Turbo 权重按家族拆成两个下拉：镜头只拿自己家族的权重，
          // 所以切换模式不会再出现「权重不支持该模式」的报错。
          renderEditor();
          renderAssets();
          renderInspector();
          renderTrack();
          save();
        },
      );
      modeButton.title = MODE_HINTS[code] ?? label;
      modebar.append(modeButton);
    }
    editor.append(modebar);
    // 续镜基准：紧贴模式栏的一整行（菜单名 + 下拉 + 刷新），只承接上一镜。
    // 镜头 1 没有上一镜，这一行不出现；不是续镜档位时置灰并说明。
    node.__h3sdRefreshTakeBar = null;
    const prevTakeBar = buildPrevTakeBar(current);
    if (prevTakeBar) editor.append(prevTakeBar);
    if (editorNotice) {
      const notice = el("div", "h3sd-notice info h3sd-editor-notice");
      notice.append(el("span", "", editorNotice));
      editor.append(notice);
    }
    // 声音告警（不拦生成）：选了「使用原声」但本镜取不到原声 —— 运行期会回退成生成声音，
    // 所以这里只提示，不锁「开始生成」。
    // 这条告警取决于左栏素材，素材一改就得重算，因此放在可重绘容器里（抽屉 A 段另有一份）。
    const audioNoticeHolder = el("div", "h3sd-audio-notice");
    editor.append(audioNoticeHolder);
    const renderAudioNotice = () => {
      audioNoticeHolder.replaceChildren();
      const audioIssues = audioSourceConflicts(state).filter((item) => item.index === activeIndex);
      if (!audioIssues.length) return;
      const notice = el("div", "h3sd-notice h3sd-editor-notice");
      notice.append(el("span", "", audioIssues[0].reason));
      audioNoticeHolder.append(notice);
    };
    renderAudioNotice();
    // 冲突提示行：常驻，**只显示本镜的冲突**（只把边框变红，字体与背景不变）。
    // 别的镜头有冲突：在那一镜的卡片上标红，生成按钮拦停——不在中栏刷屏。
    // 这里是**只读指引**：不给批量改写按钮，改哪一边由用户自己决定。
    const conflicts = continuityConflicts(state).filter((item) => item.index === activeIndex);
    if (conflicts.length) {
      const notice = el("div", "h3sd-notice info h3sd-conflict-notice");
      for (const item of conflicts) {
        const row = el("div", "h3sd-conflict-row");
        const head = el("div");
        head.append(el("b", "", `镜头 ${item.index}`));
        head.append(document.createTextNode(
          `：镜头模式「${modeLabel(item.mode)}」与 生效衔接方式「${item.continuity}」不兼容`
            + `（根因：${item.root === "global" ? "全局衔接方式" : "本镜的衔接方式"}）`));
        const guide = el("div", "h3sd-conflict-guide");
        guide.append(document.createTextNode(
          `可以改成：${item.candidates.map((name) => `${name}（${continuityEffect(name)}）`).join(" / ")}`));
        row.append(head, guide);
        notice.append(row);
      }
      editor.append(notice);
    }

    const take = el("div", "h3sd-take");
    const titleInput = textInput(current.title, (value) => {
      current.title = value;
      renderTrack();
      save();
    });
    const meta = el("span", "", `镜头 ${activeIndex}｜${modeLabel(current.mode)}｜${formatDurationSeconds(current.production?.duration_seconds ?? state.globals.duration_seconds)}s`);
    take.append(titleInput, meta);
    editor.append(take);

    // 全局提示词：所有镜头共用，排在各镜提示词之前（用户反馈第 12 条）。
    // 说明挂在标签旁的问号上，正文只留控件。
    const globalHead = el("div", "h3sd-field");
    const globalLabel = el("label", "h3sd-label");
    globalLabel.append(document.createTextNode("全局提示词"));
    globalLabel.appendChild(
      hintIcon(
        hintText(REF_HINTS.commonPrompt, "所有镜头共用的总设定，排在各镜提示词之前；写 @ 别名可让这份素材对全部镜头生效。"),
      ),
    );
    globalHead.append(globalLabel);
    editor.append(globalHead);
    const globalBox = promptBox({
      value: state.globals.prompt_text ?? "",
      placeholder: "公共提示词（拼在每一镜提示词前面）：人物身份、画风、世界观、氛围。",
      compact: true,
      mentions: globalMentions,
      candidates: () => state.materials?.pool ?? [],
      onChange: (value) => {
        state.globals.prompt_text = value;
        if (applyGlobalMentions()) {
          globalBox.refresh();
          renderAssets();
        }
        save();
      },
    });
    editor.append(globalBox.wrap);

    // 主体清单：逐条添加（名称 / 类型 / 描述 / 绑定的参考图）。
    const usageBox = subjectPanel({
      state,
      shot: current,
      muted: isShotMuted(current),
      onChange: () => {
        renderAssets();
        save();
      },
      // 选中主体参考＝这一镜要用多参考素材：跟左栏开关同一套逻辑，切到多参模式。
      // 这里**不重画编辑器**：重画会把刚展开的下拉清单关掉，多选就点不下去了。
      onPick: () => {
        ensureReferenceMode();
        renderAssets();
        save();
      },
      onCommit: save,
    });
    editor.append(usageBox);

    // 分镜提示词：按时间轴分行。首行从 0 秒开始，末行结束＝本镜时长。
    const shotHead = el("div", "h3sd-field");
    const shotLabel = el("label", "h3sd-label");
    shotLabel.append(document.createTextNode("分镜提示词"));
    shotLabel.appendChild(
      hintIcon(
        hintText(
          REF_HINTS.shotPrompt,
          "一行一个时间段：首行从 0 秒开始，末行结束＝本镜时长；改一行的时间会带动相邻行，「＋行」会把这一格的时间拆成两半。",
        ),
      ),
    );
    shotHead.append(shotLabel);
    editor.append(shotHead);
    const shotDuration = shotDurationSeconds(current, state.globals);
    // 行提示词按本镜时长摆正（首行 0、末行＝时长、相邻行首尾相接）。
    // 摆正的同时，台词块／画面文字块的秒数也跟着摆正：
    // 块写在哪一行，就属于那一行的时间段 —— 时长一改，浮框里的秒数必须跟着变。
    const previousRows = current.prompt_rows ?? [];
    const nextRows = normalizePromptRows(previousRows, shotDuration);
    current.prompt_rows = nextRows;
    current.prompt_text = syncPromptText(nextRows);
    syncInlineBlockTimes(current, previousRows, nextRows);
    // 逐镜作用域的 @ 候选：**主体在前、素材在后**（用户已定）。
    const shotScopeCandidates = () => [
      ...subjectMentions(state, current),
      ...projectScopedPool(state),
    ];

    // ── 内联块：台词块／画面文字块 ───────────────────────────────────────
    // 块就写在提示词正文里：定界符用户看不见（镜像层画成透明，只占宽），
    // 整块内容带底色显示；点块弹参数浮层。
    // 参数按块 id 存在 shot.inline_blocks —— 正文是唯一真源，参数表只是附着的设置。
    const inlineBlocks = Array.isArray(current.inline_blocks)
      ? current.inline_blocks
      : (current.inline_blocks = []);
    /** 块的参数浮层现在开着没有：开浮层会让输入框瞬时失焦，这时不能把提示清掉。 */
    let blockPanelOpen = false;
    /** 当前开着的块浮层的关闭函数：块被删掉时顺手把它关掉。 */
    let closeBlockPanel = null;
    /** 取块的参数；没有就建一份默认值（绝不报错）。 */
    const blockParams = (id, kind) => {
      let item = inlineBlocks.find((entry) => String(entry?.id ?? "") === String(id));
      if (!item) {
        item = {
          id: String(id),
          kind: kind === "visible_text" ? "visible_text" : "dialogue",
          speaker: "",
          speaker_name: "",
          kind_line: "dialogue",
          language: "Auto",
          voice: "自动匹配角色",
          emotion: "自然",
          timbre_audio: "",
          lip_sync: "自然同步（推荐）",
          continuity: "",
          start: 0,
          end: shotDuration,
          context: "",
        };
        // 块写在哪一行，秒数就从哪一行取（默认不是整镜时长）。
        const times = inlineBlockRowTimes(current.prompt_rows, String(id));
        if (times) {
          item.start = times.start;
          item.end = times.end;
        }
        inlineBlocks.push(item);
      }
      return item;
    };
    /**
     * 块的种类变了（台词 ⇄ 画面文字）：参数条目跟着换 id。
     *
     * 参数按块 id 绑定：id 换了，条目就得搬过去，否则改好的说话人、
     * 音色来源全丢。通用的字段（起止秒、上下文）搬过去，种类专属的字段
     * 用新种类的默认值。
     */
    const convertBlockParams = (previousId, nextId, kind) => {
      const at = inlineBlocks.findIndex(
        (entry) => String(entry?.id ?? "") === String(previousId),
      );
      const old = at >= 0 ? inlineBlocks[at] : null;
      if (at >= 0) inlineBlocks.splice(at, 1);
      const fresh = blockParams(nextId, kind);
      fresh.kind = kind;
      if (old) {
        ["start", "end", "context"].forEach((key) => {
          if (old[key] !== undefined && old[key] !== null) fresh[key] = old[key];
        });
      }
      return fresh;
    };
    /** 音色来源的候选：本镜的各路参考声音（官方 §2.4 的 <Audio N>）。 */
    const timbreCandidates = () => {
      const candidates = sourceAudioCandidates(state, current);
      return candidates.audios
        .map((item) => {
          const raw = String(item.entry?.alias ?? "");
          if (!raw) return null;
          return {
            alias: "@" + aliasKey(aliasWithoutAt(raw)),
            token: item.token,
            filename: String(item.entry?.filename ?? ""),
          };
        })
        .filter(Boolean);
    };
    /**
     * 块的参数浮层：点块弹出来，改完就地落盘。
     *
     * 浮层挂在编辑器里：重画编辑器时它跟着被清掉，不会变成没人管的孤儿浮层。
     */
    const openBlockPanel = (block, detail) => {
      blockPanelOpen = true;
      const params = blockParams(block.id, block.kind);
      const panel = el("div", "h3sd-popover");
      const grid = el("div", "h3sd-drawer-grid");
      const notice = el("div", "h3sd-notice h3sd-span-all");
      /** 音色来源与「本镜原声」互斥：同一路音频不能既复刻又当音色（官方 §4.2）。 */
      const renderNotice = () => {
        notice.replaceChildren();
        const picked = timbreCandidates().find((item) => item.alias === params.timbre_audio);
        if (!picked) return;
        const ownMode = current.production?.audio_mode ?? null;
        const effectiveMode = String(ownMode ?? state.globals?.audio_mode ?? AUDIO_MODE_GENERATE);
        if (!AUDIO_SOURCE_MODES.includes(String(effectiveMode))) return;
        const target = sourceAudioTarget(state, current);
        if (!target?.token || target.token !== picked.token) return;
        notice.append(
          document.createTextNode(
            picked.token +
              " 已经是本镜的原声轨，不能再当音色来源：官方规定同一路音频只能有一种保留关系。" +
              "换一路参考声音，或把「本镜声音」改成「生成声音」。",
          ),
        );
      };
      /** 改一个参数：落盘 + 重画告警（音色来源变了，互斥提示要跟着变）。 */
      const setParam = (key, value) => {
        params[key] = value;
        save();
        renderNotice();
      };
      const numberField = (label, key) => {
        const input = el("input", "h3sd-input");
        input.type = "number";
        input.step = "0.1";
        input.min = "0";
        input.max = String(shotDuration);
        input.value = String(Number(params[key] ?? 0));
        input.addEventListener("change", () => {
          const value = Number.parseFloat(input.value);
          params[key] = Number.isFinite(value) ? Math.max(0, value) : 0;
          input.value = String(params[key]);
          save();
        });
        return field(label, input);
      };
      /** 秒数那一行：歌词块把它整行藏起来（时间跟所在行走）。 */
      let timeRow = null;
      if (block.kind === "visible_text") {
        grid.append(
          numberField("起始秒", "start"),
          numberField("结束秒", "end"),
          field(
            "英文上下文",
            textInput(params.context, (value) => setParam("context", value), {
              placeholder: "这个句子在画面里怎么出现，例如：A red neon sign above the doorway",
            }),
          ),
        );
      } else {
        const subjectOptions = [["", "（不绑主体）"]];
        (current.subjects ?? []).forEach((subject) => {
          subjectOptions.push([String(subject.name ?? ""), String(subject.name ?? "")]);
        });
        const timbreOptions = [["", "人工描述（用下面的声线／情绪）"]];
        timbreCandidates().forEach((item) => {
          timbreOptions.push([item.alias, item.token + " · " + item.filename]);
        });
        grid.append(
          field(
            "说话人",
            select(subjectOptions, params.speaker, (value) => setParam("speaker", value)),
            {
              hint:
                "绑了主体，说话人的身份短语与跨镜编号都由主体决定" +
                "（官方要求同一说话人跨镜保持同一个 (Sx)）。",
            },
          ),
          field(
            "名称",
            textInput(params.speaker_name, (value) => setParam("speaker_name", value), {
              placeholder: "不绑主体时，用它识别这个说话人",
            }),
          ),
          field(
            "类型",
            select(dialogueKindOptions(), params.kind_line, (value) => {
              setParam("kind_line", value);
              // 歌词的唱词有快有慢，秒数填不出来：时间交给所在行（见 syncInlineBlockTimes）。
              if (timeRow) timeRow.style.display = value === "lyric" ? "none" : "";
            }),
            {
              hint:
                "歌词＝唱出来的句子，编译成「… sings: <d>[语言] 原文</d>」。" +
                "歌词块不用填秒数：它在正文里的位置就是它的时间。",
            },
          ),
          field(
            "语言",
            select(dialogueLanguageOptions(), params.language, (value) => setParam("language", value)),
            {
              hint:
                "官方只认语言标签，没有方言开关：想让角色说四川话／东北话，" +
                "把台词原文本身写成方言 —— 模型是照台词念的。",
            },
          ),
          field(
            "声线",
            select(voiceStyleOptions(), params.voice, (value) => setParam("voice", value)),
          ),
          field(
            "情绪",
            select(voiceEmotionOptions(), params.emotion, (value) => setParam("emotion", value)),
          ),
          field(
            "音色来源",
            select(timbreOptions, params.timbre_audio, (value) => setParam("timbre_audio", value)),
            {
              hint:
                "复用某一路参考声音当说话人的音色来源：官方会在正文、定义句、保留句三处同时写明这一路。",
            },
          ),
          // 「口型与声音优先级」已取消（2026-12-02）：官方提示词没有这一维度，
          // 档位存了也不会进提示词。老包里的值仍然原样保留，只是不再提供入口。
          field(
            "跨切镜延续",
            select(continuityPhraseOptions(), params.continuity, (value) => setParam("continuity", value)),
          ),
        );
        // 秒数：台词块保留（要写清这一句落在行内哪一段）；歌词块隐藏 —— 唱词
        // 有快有慢、句首句尾还有非歌词段，手填秒数纯属反人类，时间跟着所在行走。
        timeRow = el("div", "h3sd-span-all");
        timeRow.append(numberField("起始秒", "start"), numberField("结束秒", "end"));
        timeRow.style.display = String(params.kind_line ?? "") === "lyric" ? "none" : "";
        grid.append(timeRow);
      }
      grid.append(notice);
      /** 删掉这个块：正文里的定界符与内容一起抹掉，参数也一并去掉。 */
      const removeBlock = () => {
        const input = detail?.input;
        if (!input) {
          close();
          return;
        }
        const hit = scanInlineBlocks(input.value).find(
          (item) => String(item?.id ?? "") === String(block.id ?? ""),
        );
        if (hit) {
          input.value = input.value.slice(0, hit.start) + input.value.slice(hit.end);
          input.setSelectionRange(hit.start, hit.start);
          /* 派发 input 事件：行数据（prompt_rows）跟着更新。 */
          input.dispatchEvent(new Event("input", { bubbles: true }));
        }
        const at = inlineBlocks.findIndex(
          (item) => String(item?.id ?? "") === String(block.id ?? ""),
        );
        if (at >= 0) inlineBlocks.splice(at, 1);
        close();
        save();
      };
      /** 退出这个块：光标跳到块外（闭定界符之后），正文一个字不动。 */
      const exitBlock = () => {
        const input = detail?.input;
        if (input) {
          const hit = scanInlineBlocks(input.value).find(
            (item) => String(item?.id ?? "") === String(block.id ?? ""),
          );
          if (hit) {
            input.focus({ preventScroll: true });
            input.setSelectionRange(hit.end, hit.end);
          }
        }
        close();
      };
      const foot = el("div", "h3sd-popover-foot");
      foot.append(
        button("h3sd-mini", "退出这个块", () => exitBlock()),
        button("h3sd-mini danger", "删除这个块", () => removeBlock()),
        button("h3sd-mini", "完成", () => close()),
        el("span", "h3sd-audio-note", "正文里的定界符是内部标记：复制出去会自动去掉。"),
      );
      panel.append(grid, foot);
      const x = Number(detail?.event?.clientX ?? 0);
      const y = Number(detail?.event?.clientY ?? 0);
      const place = () => {
        const width = panel.offsetWidth || 340;
        const height = panel.offsetHeight || 220;
        let left = x;
        let top = y + 8;
        if (left + width > window.innerWidth - 8) left = Math.max(8, window.innerWidth - width - 8);
        if (top + height > window.innerHeight - 8) top = Math.max(8, y - height - 8);
        panel.style.left = left + "px";
        panel.style.top = top + "px";
      };
      const onOutside = (event) => {
        if (!panel.contains(event.target)) close();
      };
      const onKey = (event) => {
        if (event.key !== "Escape") return;
        /* Esc 先关浮层：别顺手把光标也挪出块了（再按一次 Esc 才退出块输入）。 */
        event.stopPropagation();
        close();
      };
      const close = () => {
        blockPanelOpen = false;
        closeBlockPanel = null;
        document.removeEventListener("mousedown", onOutside, true);
        document.removeEventListener("keydown", onKey, true);
        window.removeEventListener("resize", place);
        panel.remove();
      };
      closeBlockPanel = close;
      editor.appendChild(panel);
      place();
      document.addEventListener("mousedown", onOutside, true);
      document.addEventListener("keydown", onKey, true);
      window.addEventListener("resize", place);
      renderNotice();
    };
    /** 提示行里块的叫法（按钮上写的是「＋台词」「＋画面文字」）。 */
    const BLOCK_HINT_LABELS = { dialogue: "台词块", visible_text: "画面文字块" };
    /**
     * 块提示行：
     *   · 平时（光标在块里）显示「当前在台词块内 · Esc 退出块输入」；
     *   · 操作完闪一下结果（「已把选中的文字变成台词块」）。
     */
    const blockHint = el("span", "h3sd-block-hint");
    let blockHintText = "";
    let blockHintFlash = "";
    let blockHintTimer = null;
    const renderBlockHint = () => {
      const text = blockHintFlash || blockHintText;
      blockHint.textContent = text;
      blockHint.classList.toggle("on", Boolean(text));
      blockHint.classList.toggle("flash", Boolean(blockHintFlash));
    };
    /** 闪一下操作结果（几秒后回到常态提示）。 */
    const flashBlockHint = (text) => {
      blockHintFlash = text || "";
      if (blockHintTimer) clearTimeout(blockHintTimer);
      blockHintTimer = setTimeout(() => {
        blockHintTimer = null;
        blockHintFlash = "";
        renderBlockHint();
      }, 4000);
      renderBlockHint();
    };
    const shotBox = promptRowBox({
      rows: current.prompt_rows,
      duration: shotDuration,
      mentions: () => shotMentions(state, current),
      candidates: () => shotScopeCandidates(),
      onChange: (rows) => {
        // 行边界一挪，块里的秒数跟着挪（台词块／画面文字块都写在某一行里）。
        const previousRows = current.prompt_rows ?? [];
        current.prompt_rows = rows;
        current.prompt_text = syncPromptText(rows);
        syncInlineBlockTimes(current, previousRows, rows);
        const touched = applyMentionActivation(state, current);
        if (touched.length) renderAssets();
        save();
      },
      onCommit: save,
      onBlockClick: (block, detail) => openBlockPanel(block, detail),
      /* 光标进出块：提示行告诉用户「怎么退出块输入」。 */
      onActiveBlock: (block, detail) => {
        /* 浮层打开会让输入框瞬时失焦：这一次别把提示清掉（提示要留着教用户怎么退出）。
           光标真动的时候（点、按键、删块之后）还是要如实更新。 */
        if (!block && detail?.reason === "blur" && blockPanelOpen) return;
        blockHintText = block
          ? `当前在${BLOCK_HINT_LABELS[block.kind] ?? "块"}内 · Esc 退出块输入`
          : "";
        renderBlockHint();
      },
      /* 参数表里已占用的 id：新块不能重号（参数按 id 绑定）。 */
      reservedBlockIds: () => inlineBlocks.map((entry) => String(entry?.id ?? "")),
      /* 块被删掉：参数条目一并摘掉（不然会留下没有正文的孤儿条目）。 */
      onRemoveBlock: (id) => {
        const at = inlineBlocks.findIndex(
          (entry) => String(entry?.id ?? "") === String(id ?? ""),
        );
        if (at >= 0) inlineBlocks.splice(at, 1);
        /* 块没了，浮层也就没有对应的块了：顺手关掉。 */
        closeBlockPanel?.();
      },
    });
    editor.append(shotBox.wrap);
    // 插入块：插进当前聚焦的那一行（没聚焦就插最后一行），光标落在定界符之间。
    const blockTools = el("div", "h3sd-prompt-row-actions h3sd-block-tools");
    /**
     * 插入块的统一入口：台词／画面文字两个按钮共用同一套逻辑。
     *
     *  · 有选区 → 把选中的文字变成块（选区在已有块里就改那个块的种类）；
     *  · 没选区 → 在光标处插一个空块。
     */
    const addBlock = (kind) => {
      const result = shotBox.insertBlock(kind);
      if (!result) return;
      if (result.action === "converted") {
        convertBlockParams(result.previousId, result.id, kind);
      } else if (result.id) {
        blockParams(result.id, kind);
      }
      save();
      flashBlockHint(result.message || "");
    };
    const dialogueButton = button("h3sd-mini", "＋台词", () => addBlock("dialogue"));
    dialogueButton.title =
      "有选区：把选中的文字变成台词块；没选区：在光标处插一个空台词块";
    const textButton = button("h3sd-mini", "＋画面文字", () => addBlock("visible_text"));
    textButton.title =
      "有选区：把选中的文字变成画面文字块；没选区：在光标处插一个空画面文字块";
    blockTools.append(dialogueButton, textButton, blockHint);
    shotHead.append(blockTools);
    // 提示词拼接预览：放到编辑器最下方（用户反馈第 2 条）。
    // 最终提示词：默认**收起**。要看了再点开，省得每次编辑都占半屏。
    const previewDrawer = el("details", "h3sd-drawer");
    previewDrawer.append(el("summary", "", "最终提示词（送进 H3 的原文）"));
    // 抽屉每次重绘都会被重建，展开状态要记住（按分镜记，见 bindDrawer）。
    bindDrawer(previewDrawer, { key: "preview", defaultOpen: false, shotId: current.id });
    const previewOutput = el("pre", "h3sd-preview");
    previewOutput.textContent = "点下面的按钮，看看这一镜最终会送进 H3 的提示词。";
    /* 复制预览时把零宽结构字符剥掉：预览是给人看的、也是粘回提示词框的干净文本。
       不剥的话，失效的块定界符会被复制回正文，越滚越多。 */
    previewOutput.addEventListener("copy", (event) => {
      const clipboard = event.clipboardData;
      if (!clipboard) return;
      const selected = String(window.getSelection?.()?.toString() ?? "");
      const source = selected || previewOutput.textContent;
      if (!INLINE_BLOCK_ALPHABET.some((symbol) => source.includes(symbol))) return;
      clipboard.setData("text/plain", stripInlineBlockMarkers(source));
      event.preventDefault();
    });
    const previewTools = el("div", "h3sd-drawer-grid");
    previewTools.append(button("h3sd-btn", "预览本镜最终提示词", () => refreshPromptPreview(previewOutput)));
    previewDrawer.append(previewTools, previewOutput);

    // 镜头设定：景别/运镜/运镜幅度/镜头速度/运镜焦点收进一个抽屉，新建分镜默认展开。
    // 四个下拉的值与文案全部来自官方词表（h3_official_vocab → /h3sd/meta 的
    // camera_options），前端不写第二份；标签统一是「中文 · 官方英文」。
    const lensDrawer = el("details", "h3sd-drawer");
    lensDrawer.open = true;
    // 记住用户的开合：用户手动收起后，改参数不会再把它撑开。
    bindDrawer(lensDrawer, { key: "lens", defaultOpen: true, shotId: current.id });
    lensDrawer.append(el("summary", "", "镜头设定"));
    const lensGrid = el("div", "h3sd-drawer-grid");
    lensGrid.append(
      field("景别", select(shotSizeOptions(), current.camera.shot_size, (value) => { current.camera.shot_size = value; save(); }), {
        hint: "这一镜的取景范围：从远景到特写。官方没有景别词表，要求用自然语言描述取景，所以标签里给的是英文取景短语。",
      }),
      field("运镜", select(motionOptions(), current.camera.movement, (value) => { current.camera.movement = value; save(); }), {
        hint: "镜头的运动方式，取自官方 20 个运镜词：推近 / 拉远 / 摇 / 横移 / 升降 / 环绕 / 跟拍 / 固定…",
      }),
      field("运镜幅度", select(amplitudeOptions(), current.camera.motion_strength, (value) => { current.camera.motion_strength = value; save(); }), {
        hint: "官方的运镜幅度（amplitude）：小幅度 / 大幅度。这一项以前叫「人物动作幅度」—— 官方没有那个维度，已按官方口径改名改值。",
      }),
      field("镜头速度", select(speedOptions(), current.camera.speed, (value) => { current.camera.speed = value; save(); }), {
        hint: "官方只有慢速 / 快速两档；正常速度官方要求省略，所以「自动/未指定」就是不写速度。",
      }),
    );
    const focusBox = promptBox({
      value: current.camera.movement_focus ?? "",
      placeholder: "运镜焦点：想让镜头盯住什么？会写进提示词的导演备注，可写 @别名。",
      mentions: () => shotMentions(state, current),
      candidates: () => shotScopeCandidates(),
      onChange: (value) => {
        current.camera.movement_focus = value;
        save();
      },
      onCommit: save,
    });
    // 运镜焦点只有一行高：占位文案换行会顶出一条竖滚动条 —— 藏掉滚动条，
    // 再让框按内容长高（promptBox 建的时候还没进 DOM，量不到高度，自动增高会失效）。
    focusBox.wrap.classList.add("h3sd-prompt-nobar");
    const focusField = field("运镜焦点", focusBox.wrap);
    focusField.classList.add("h3sd-span-all");
    lensGrid.append(focusField);
    lensDrawer.append(lensGrid);
    editor.append(lensDrawer);
    focusBox.refresh();

    // ── 背景声与配乐（按官方口径分四段） ─────────────────────────────
    // A 本镜声音：**只读**。设置入口统一到「全局声音模式」与右栏「分镜参数 → 声音模式」
    //     （不勾＝跟随全局），抽屉里不再放第二个入口。
    // B/C 就是官方三段式的第 2、3 段（overall_soundscape / non_diegetic_music），
    //     官方句数分别是 1–4 与 1–3，超了只提醒不阻断。
    // D 参考声音：逐路 <Audio N> 的官方保留四档（视频原声锁 fully_copy）。
    const soundDrawer = el("details", "h3sd-drawer");
    soundDrawer.append(el("summary", "", "背景声与配乐"));
    // 这一抽屉以前改个参数就自己关上：重绘重建后按记住的状态还原。
    bindDrawer(soundDrawer, { key: "sound", defaultOpen: false, shotId: current.id });
    const soundGrid = el("div", "h3sd-drawer-grid");

    // ---- A. 本镜声音（只读：设置统一在全局与右栏「分镜参数」） ----
    const muted = isShotMuted(current);
    const ownAudioMode = current.production?.audio_mode ?? null;
    const effectiveMode = String(
      ownAudioMode ?? state.globals?.audio_mode ?? AUDIO_MODE_GENERATE,
    );
    /**
     * 本镜声音模式在抽屉里**只读**。
     *
     * 同一个字段两个入口，改一处另一处要跟着重画，很容易两边显示不一致。
     * 现在设置只有两个地方：全局那一档在「全局设定 → 全局声音模式」，
     * 逐镜那一档在右栏「分镜参数 → 声音模式」（不勾「跟随全局」＝本镜自己定）。
     */
    const modeNote = el("p", "h3sd-audio-note h3sd-span-all");
    modeNote.append(
      document.createTextNode(
        `本镜声音：${audioModeLabel(effectiveMode)}（${ownAudioMode ? "本镜自己定" : "跟随全局"}）。` +
          "改设置：右栏「分镜参数 → 声音模式」；全局那一档在「全局设定 → 全局声音模式」。",
      ),
    );
    if (String(effectiveMode) === AUDIO_MODE_LIPSYNC) {
      modeNote.append(
        document.createTextNode(
          " 对口型＝这条原声会被编码进采样、音频那一路锁死不动，画面只能跟着它做口型：" +
            "字速与句末都是原唱的，模型改不了。机位越稳、人物动作越小，对得越准。",
        ),
      );
    }

    // A 段里依赖素材的那部分（原声轨下拉 / 告警）单独放进一个容器：
    // display:contents 让它不产生额外盒子，子项仍落在 soundGrid 的两列里，
    // 但可以随时 replaceChildren() 重绘，不用整个 renderEditor 把 B/C 的输入一起重建。
    const sourceAudioBox = el("div", "h3sd-audio-source");
    const renderSourceAudioPart = () => {
      sourceAudioBox.replaceChildren();
      if (muted) return;
      const isSource = AUDIO_SOURCE_MODES.includes(String(effectiveMode));
      const candidates = sourceAudioCandidates(state, current);
      // 使用原声：带「视频原声优先」的自动回退；生成声音：只认用户显式指定的那一路。
      const target = isSource ? sourceAudioTarget(state, current) : sourceAudioSelection(state, current);
      const options = [[
        "",
        isSource
          ? (candidates.videos.length ? "自动（视频原声优先）" : "自动（第一路参考声音）")
          : "自动（按素材角色自动推导）",
      ]];
      candidates.videos.forEach((item) => {
        options.push([
          `video:${item.index}`,
          `参考视频原声 · <Video ${item.index}> → ${item.token}`,
        ]);
      });
      candidates.audios.forEach((item) => {
        options.push([
          `audio:${item.index}`,
          `${item.token} · 参考声音${item.index} · ${item.entry?.filename ?? "（未知素材）"}`,
        ]);
      });
      if (target.requested && !options.some(([value]) => value === target.requested)) {
        options.push([target.requested, `${target.requested}（已不可用）`, true]);
      }
      const onPick = (next) => {
        current.sound.source_audio = normaliseSourceAudio(next);
        save();
        renderEditor();
      };
      // 下拉 + 说明 + 告警都收进同一格：抽屉按两列排，省掉单独占一行的说明条。
      const holder = el("div", "h3sd-source-audio");
      holder.append(
        select(options, target.requested, onPick),
        el(
          "p",
          "h3sd-audio-note",
          isSource
            ? `使用原声：整体声景与非叙事配乐由系统按 ${target.token || "<Audio N>"} 写复制关系句，不读取那两个输入框。`
            : "生成声音：选中的那一路＝本镜主参考（借音色/氛围），其余参考声音按各自的保留档参与。",
        ),
      );
      if (isSource) {
        if (target.problem === "none") {
          const warn = el("div", "h3sd-notice");
          warn.append(document.createTextNode(
            "本镜选了「使用原声」，但没有可用的参考音频（参考视频没勾「同时参考原声」，也没有启用的参考声音）：生成时会自动回退成「生成声音」，提示词按生成声音的默认写法输出。",
          ));
          holder.append(warn);
        } else if (target.problem === "selected_missing") {
          const warn = el("div", "h3sd-notice");
          warn.append(document.createTextNode(
            `指定的原声轨「${target.requested}」不可用（对应素材未启用或不存在），运行期会改用 ${target.token}；提示词已按 ${target.token} 书写。`,
          ));
          holder.append(warn);
        }
        sourceAudioBox.append(field("原声轨来自", holder, {
          hint: "「使用原声」用哪一路当最终音轨。编号与提示词里的 <Audio N> / <Video N> 一致；选中的那一路保留标记固定 fully_copy（原信号原样复用），其余路自动降级。",
        }));
        return;
      }
      // 生成声音：同一个下拉，含义是「本镜主参考」（借音色/氛围，不是成片音轨）。
      if (target.requested && !target.available) {
        const warn = el("div", "h3sd-notice");
        warn.append(document.createTextNode(
          `指定的主参考「${target.requested}」不可用（对应素材未启用或不存在），已忽略；本镜不锁定主参考，各路参考声音按素材角色参与。`,
        ));
        holder.append(warn);
      }
      sourceAudioBox.append(field("参考声音来源", holder, {
        hint: "生成声音模式下选哪一路当本镜的主参考（借它的音色/氛围）。编号与提示词里的 <Audio N> 一致。留空＝不锁定，各路按素材角色自动推导。",
      }));
    };

    // ---- B / C. 官方两段：整体声景 / 非叙事配乐 ----
    const soundTextField = (label, hint, placeholder, value, limit, onChange) => {
      const badge = el("span", "h3sd-sentcount");
      const refresh = () => {
        const raw = String(area.value ?? "").trim();
        const count = countSentences(raw);
        // 留空＝这一段输出 N/A：空的时候不显示「0/N 句」，直接显示 N/A。
        badge.textContent = raw ? `${count}/${limit} 句` : "N/A";
        badge.classList.toggle("over", count > limit);
      };
      // 默认一行；官方上限句数写进问号提示，界面上不再占地方。
      const area = textArea(value, onChange, { placeholder, rows: 1 });
      area.addEventListener("input", refresh);
      if (muted) area.disabled = true;
      const holder = el("div", "h3sd-sound-box");
      holder.append(area);
      const node = field(label, holder, { hint, labelExtra: badge });
      refresh();
      return node;
    };

    const environmentField = soundTextField(
      "整体声景",
      "官方段名 overall_soundscape。\n官方原文：1–4 个英文句子，一个连续段落，概括全片环境声、动作物理声、无语言人声（风雨、交通、脚步、衣物摩擦、撞击、呼吸、笑声、喘息…）；台词、唱歌，以及与某镜同步的画内声不重复写在这里；只有用户明确要求全片完全静音时才写 N/A。\n本项目口径：留空＝输出 N/A（这一段不描述环境声）。台词写在分镜提示词正文里，不要写进这一栏；配乐也不要写进来。",
      "雨点打在铁皮棚上，远处车流低鸣，脚步踩过湿地面…（留空＝N/A）",
      current.sound.environment,
      4,
      (value) => { current.sound.environment = value; save(); },
    );
    const musicField = soundTextField(
      "非叙事配乐",
      "官方段名 non_diegetic_music。\n官方原文：1–3 个英文句子，只写观众听得到的配乐：配器、速度、节奏、动态变化；不要用抽象情绪词，也不要解释配乐的情绪功能；角色听得到的收音机／电视／电话音乐属于画内事件，写进 integrated_multimodal_description；没有配乐 → N/A。\n本项目口径：留空＝输出 N/A。画内有声源的音乐（收音机/电视/手机外放）请写进分镜提示词正文，不写在这一栏。",
      "低沉鼓点逐渐加速，弦乐压着情绪…（留空＝N/A）",
      current.sound.music,
      3,
      (value) => { current.sound.music = value; save(); },
    );

    // ---- D. 参考声音：逐路官方保留四档 ----
    const audioMarkRows = el("div", "h3sd-audio-marks h3sd-span-all");
    const renderAudioMarks = () => {
      audioMarkRows.replaceChildren();
      // 静音镜头整段不显示（也不参与提示词），重绘时直接清空即可。
      if (muted) return;
      const videoTracks = (current.assets?.videos ?? []).filter(
        (slot) => slot?.enabled && slot?.include_audio,
      ).length;
      const enabledAudios = (current.assets?.audios ?? []).filter(
        (slot) => slot?.enabled && String(slot?.pool_id ?? "").trim(),
      );
      const markerValues = Array.isArray(current.sound.audio_markers) ? current.sound.audio_markers : [];
      const isSource = AUDIO_SOURCE_MODES.includes(String(effectiveMode));
      // 「使用原声」/「对口型」时，运行期实际会选中的那一路锁 fully_copy（含自动回退选中的）。
      // 「生成声音」时，用户指定的那一路是「本镜主参考」——只借音色/氛围，不是成片音轨。
      const target = isSource ? sourceAudioTarget(state, current) : sourceAudioSelection(state, current);
      // 生成声音模式下复用两档运行期做不到（成片音轨是模型生成的）→ 下拉里置灰不可选。
      const markerOptions = isSource
        ? audioMarkerOptions()
        : audioMarkerOptions().map(([value, label]) => (
          value === "fully_copy" || value === "partially_copy"
            ? [value, `${label}（生成声音用不到）`, true]
            : [value, label]
        ));
      // 下拉显示的是**实际生效**的档位：生成模式下复用两档一律按 reference 生效。
      const shownMarker = (offset) => {
        const stored = String(markerValues[offset] ?? "");
        if (!isSource) return stored;
        return stored === "fully_copy" || stored === "partially_copy" ? "reference" : stored;
      };
      for (let track = 0; track < videoTracks; track += 1) {
        const isTarget = isSource && target?.kind === "video" && target.candidate?.position === track;
        const isMain = !isSource && target?.kind === "video" && target.candidate?.position === track;
        const row = el("div", "h3sd-audio-mark-row");
        row.append(
          el("span", "h3sd-audio-token", `<Audio ${track + 1}>`),
          el(
            "span",
            "h3sd-audio-role",
            isTarget
              ? "参考视频原声 · 本镜原声"
              : isMain
                ? "参考视频原声 · 本镜主参考"
                : "参考视频原声 · 仅作参考",
          ),
          el(
            "span",
            "h3sd-audio-lock",
            isTarget
              ? "fully_copy 🔒 本镜原声"
              : isMain
                ? "reference 🔒 本镜主参考"
                : "reference · 未当音轨",
          ),
        );
        audioMarkRows.append(row);
      }
      enabledAudios.forEach((slot, offset) => {
        const token = `<Audio ${videoTracks + offset + 1}>`;
        const role = AUDIO_ROLES[Math.min(offset, AUDIO_ROLES.length - 1)];
        const entry = poolEntryById(state, slot.pool_id);
        const isTarget = isSource && target?.kind === "audio" && target.candidate?.position === offset;
        const isMain = !isSource && target?.kind === "audio" && target.candidate?.position === offset;
        const row = el("div", "h3sd-audio-mark-row");
        row.append(
          el("span", "h3sd-audio-token", token),
          el(
            "span",
            "h3sd-audio-role",
            `${role} · ${entry?.filename ?? "（未知素材）"}${isTarget ? " · 本镜原声" : isMain ? " · 本镜主参考" : ""}`,
          ),
          isTarget
            ? el("span", "h3sd-audio-lock", "fully_copy 🔒 本镜原声")
            : isMain
              ? el("span", "h3sd-audio-lock", "reference 🔒 本镜主参考")
              : isSource
                ? el("span", "h3sd-audio-lock", "reference · 未当音轨")
                : select(markerOptions, shownMarker(offset), (next) => {
                  const markers = Array.isArray(current.sound.audio_markers)
                    ? [...current.sound.audio_markers]
                    : ["", "", ""];
                  while (markers.length < AUDIO_ROLES.length) markers.push("");
                  markers[offset] = next;
                  current.sound.audio_markers = markers;
                  save();
                }),
        );
        audioMarkRows.append(row);
      });
      if (!videoTracks && !enabledAudios.length) {
        audioMarkRows.append(el("div", "h3sd-audio-note", "本镜还没有参考声音；左栏「参考声音」里挂上素材后，这里会逐路出现 <Audio N>。"));
      }
    };
    const audioMarksField = field("参考声音", audioMarkRows, {
      hint: "官方音频保留四档：原样复用 fully_copy（原信号做成片音轨）/ 部分复用 partially_copy / 仅作条件参考 reference（只借音色，不复制录音）/ 弱参考 weak_reference（只保留氛围类别）。\n留空＝按素材角色自动推导。\n「使用原声」：被选作音轨的那一路固定 fully_copy，其余路一律降为「仅作参考」（一个成片只能有一路音轨）。\n「生成声音」：成片音轨由模型生成，复用两档用不到（置灰），只剩 reference / weak_reference 可选；被指定为主参考的那一路显示为「本镜主参考」。",
    });

    // ---- 按「本镜声音」决定抽屉里出现哪几段（界面藏起来的，后端也不再消费） ----
    if (muted) {
      soundGrid.append(
        modeNote,
        el(
          "p",
          "h3sd-audio-note h3sd-span-all",
          "静音镜头不出音轨，整体声景与非叙事配乐会写成 N/A；参考声音也不参与生成。",
        ),
      );
    } else if (AUDIO_SOURCE_MODES.includes(String(effectiveMode))) {
      soundGrid.append(modeNote, sourceAudioBox, audioMarksField);
    } else {
      soundGrid.append(modeNote, sourceAudioBox, environmentField, musicField, audioMarksField);
    }
    soundDrawer.append(soundGrid);

    // 三块一起挂出去：左栏素材一变（上传 / 勾选 / 移除 / 换素材），renderAssets 会回调这里。
    // 编辑器顶部的原声告警也一起重算，否则传完声音后那条黄条会赖着不走。
    soundAudioRefresh = () => {
      renderSourceAudioPart();
      renderAudioMarks();
      renderAudioNotice();
    };
    soundAudioRefresh();

    const styleDrawer = el("details", "h3sd-drawer");
    // 标题里的「（高级）」四个字按用户要求去掉：就叫「宫格」。
    styleDrawer.append(el("summary", "", "宫格"));
    bindDrawer(styleDrawer, { key: "style", defaultOpen: false, shotId: current.id });
    const styleGrid = el("div", "h3sd-drawer-grid");
    styleGrid.append(

      field("分镜图宫格", select(
        // 宫格只在多参模式下有意义：建图时只有 Ref2VA 才把宫格参数送进导演节点。
        N_GRIDS.map((value) => [value, value, current.mode !== "Ref2VA"]),
        current.camera.n_grid,
        (value) => { current.camera.n_grid = value; save(); },
      ), {
        hint: "把一张参考图切成几宫格再读：2 宫格＝上下两块，3 宫格＝三行，依此类推。不使用＝整张图当成一张。",
      }),
      field("宫格读取顺序", select(
        // 同宫格：只有多参模式用得上。
        GRID_ORDERS.map((value) => [value, value, current.mode !== "Ref2VA"]),
        current.camera.grid_order,
        (value) => { current.camera.grid_order = value; save(); },
      ), {
        hint: "宫格里几格的先后：从左到右还是从上到下。自定义＝按你写的顺序排。顺序会写进自由提示词。",
      }),
    );
    // 老项目的一次性告警：原来是「原样直通」，现已按官方结构输出（原文仍在）。
    if (current.input_style === "passthrough" && !current.input_style_ack) {
      const migrateNotice = el("div", "h3sd-audio-note h3sd-span-all");
      migrateNotice.append(
        el(
          "span",
          "",
          "这一镜原来是「原样直通（高级）」，现已按官方三段／六段结构输出；" +
            "提示词原文一直保留在分行提示词里，没有丢失。",
        ),
        button("h3sd-mini", "知道了", () => {
          current.input_style_ack = true;
          save();
          renderEditor();
        }),
      );
      styleGrid.append(migrateNotice);
    }
    styleDrawer.append(styleGrid);

    // ── 视觉保留（官方 ref §6.3：逐条选保留关系标记） ────────────────────────
    // 位置：紧挨在「背景声与配乐」**上方**（用户指定）。设置逻辑与 UI 参考声音
    // 抽屉 D 段「参考声音」逐路四档的做法 —— 连行结构与样式类都用同一套，
    // 两处看上去必须一模一样。
    const visualDrawer = el("details", "h3sd-drawer");
    visualDrawer.append(el("summary", "", "视觉参考设定"));
    bindDrawer(visualDrawer, { key: "visual", defaultOpen: false, shotId: current.id });
    const visualGrid = el("div", "h3sd-drawer-grid");
    const visualMarkRows = el("div", "h3sd-audio-marks h3sd-span-all");
    // 视觉保留只写在多参模式的六段式正文里（retention_analysis 段）。
    const visualDisabled = current.mode !== "Ref2VA";
    const renderVisualMarks = () => {
      visualMarkRows.replaceChildren();
      if (visualDisabled) {
        visualMarkRows.append(
          el(
            "div",
            "h3sd-audio-note",
            "视觉保留只写在多参模式的六段式正文里（retention_analysis 段）。" +
              "本镜是基础模式，这一段不会出现 —— 改成多参模式就能逐路选档位。",
          ),
        );
        return;
      }
      const markerOptions = retentionVisualOptions();
      // 主体行：绑给主体的参考图由**主体这一行**决定保留关系。
      (current.subjects ?? []).forEach((subject) => {
        const row = el("div", "h3sd-audio-mark-row");
        row.append(
          el("span", "h3sd-audio-token", subject.name || "未命名主体"),
          el("span", "h3sd-audio-role", `主体 · ${subject.category ?? ""}`),
          select(markerOptions, subject.retention ?? "", (value) => {
            subject.retention = value;
            save();
          }),
        );
        visualMarkRows.append(row);
      });
      // 参考图 / 参考视频行：编号按**开启顺序**（与官方 <Picture N> 一致）。
      [
        ["images", "参考图", "<Picture "],
        ["videos", "参考视频", "<Video "],
      ].forEach(([group, label, tokenPrefix]) => {
        const slots = current.assets?.[group] ?? [];
        let used = 0;
        slots.forEach((slot) => {
          if (!slot?.enabled) return;
          const poolId = String(slot?.pool_id ?? "").trim();
          if (!poolId) return;
          used += 1;
          const entry = poolEntryById(state, poolId);
          const bound =
            group === "images" &&
            (current.subjects ?? []).some((subject) =>
              (subject.pool_ids ?? []).includes(poolId),
            );
          const row = el("div", "h3sd-audio-mark-row");
          row.append(
            el("span", "h3sd-audio-token", `${tokenPrefix}${used}>`),
            el(
              "span",
              "h3sd-audio-role",
              `${label} · ${entry?.filename ?? "（未知素材）"}`,
            ),
            bound
              ? el("span", "h3sd-audio-lock", "由主体那行决定 🔒")
              : select(markerOptions, current.visual_markers?.[poolId] ?? "", (value) => {
                  const markers = { ...(current.visual_markers ?? {}) };
                  if (value) markers[poolId] = value;
                  else delete markers[poolId];
                  current.visual_markers = markers;
                  save();
                }),
          );
          visualMarkRows.append(row);
        });
      });
      if (!visualMarkRows.childElementCount) {
        visualMarkRows.append(
          el(
            "div",
            "h3sd-audio-note",
            "本镜还没有主体与参考素材。左栏挂上素材、在「主体清单」里加主体后，" +
              "这里会逐路出现。",
          ),
        );
      }
    };
    visualGrid.append(
      field("视觉参考设定", visualMarkRows, {
        hint:
          "官方视觉保留四档：完全保留 fully_preserved / 部分保留 partially_preserved / " +
          "特征迁移 attribute_transfer / 弱参考 weak_reference。\n" +
          "留空＝按素材用途或主体类目自动推导。\n" +
          "官方 ref §6.3 要求「标记要与该标签在 subject_definitions 里定义的角色一致」—— " +
          "改之前先想清楚这张素材在本镜里扮演什么角色。\n" +
          "绑给主体的图由**主体那行**决定（图那行会锁住并写明）。",
      }),
    );
    visualDrawer.append(visualGrid);
    // 左栏素材一改（上传 / 勾选 / 移除 / 换素材），这一抽屉要跟着重画。
    visualMarksRefresh = renderVisualMarks;
    renderVisualMarks();

    editor.append(visualDrawer, soundDrawer, styleDrawer);
    // 最终提示词放最后：先写上面这些，再看拼出来是什么。
    // 已删除「其他设定」抽屉；中栏顺序：镜头设定 → 视觉参考设定 → 背景声与配乐 → 宫格 → 最终提示词。
    editor.append(previewDrawer);
    // 状态可能刚变过（改衔接方式、改模式、改全局档）：重算一次冲突锁定。
    lockRunButtonOnConflict();
    // 内容重新铺好之后再把滚动位置放回去（高度这时才算得准）。
    editor.scrollTop = keepScroll;
  }

  /**
   * 衔接方式这一项的问号说明。
   *
   * 用的是**实际生效**的衔接方式（逐镜覆盖优先，其次全局）：
   * 不勾「跟随全局」时说明不能写全局那一档，否则与下拉框里的值对不上。
   */
  function continuityHint(current) {
    const mode = effectiveContinuityMode(state, current);
    const own = continuityOwnHint(mode, activeIndex <= 1);
    // 「高级多参续镜」＝参考工作流里的「段间引导」：只有这一档才叠参考原话。
    return hintText(mode === SEGMENT_CONTEXT_MODE ? REF_HINTS.segmentContinuity : "", own);
  }

  /**
   * 衔接方式这一档**本工作台自己**的说明。
   *
   * 五档是本工作台独有的口径，参考工作流没有同名参数，所以这里只有自己的一套话；
   * 参考那边对应的「段间引导」原话由 continuityHint 叠在上面。
   *
   * @param {string} mode 实际生效的衔接方式
   * @param {boolean} isFirst 是不是首镜
   * @returns {string} 说明文字
   */
  function continuityOwnHint(mode, isFirst) {
    const allowed = allowedModesForContinuity(mode)
      .map((code) => MODES.find(([value]) => value === code)?.[1] ?? code)
      .join("、");
    if (mode === INDEPENDENT_CONTINUITY_MODE) {
      return "独立分镜：完全硬切。这一镜不承接上一镜的任何东西（不接尾帧、不接运动上下文），多参考素材照常使用。所有镜头模式都可选。";
    }
    if (mode === MULTI_REF_CONTINUITY_MODE) {
      if (isFirst) {
        return "首镜没有上一镜可承接：多参续镜从第 2 镜开始生效，首镜这一项自动失效。";
      }
      return "多参续镜：上一镜的成片尾帧作为额外参考帧一起送入 H3，多参考素材保持开启。只在多参模式下可用。";
    }
    if (mode === FIRST_FRAME_CONTINUITY_MODE) {
      if (isFirst) {
        return "首镜没有上一镜可承接：首帧续镜从第 2 镜开始生效，首镜这一项自动失效。";
      }
      return "首帧续镜：自动切到首帧模式，多参考素材关闭；本镜首帧 = 上一镜成片的最后一帧。上一镜不在本次生成范围时，需要它已经生成过。";
    }
    if (mode === LAST_FRAME_CONTINUITY_MODE) {
      if (isFirst) {
        return "首镜没有上一镜可承接：尾帧续镜从第 2 镜开始生效，首镜这一项自动失效。";
      }
      return "尾帧续镜：自动切到尾帧模式，多参考素材关闭；本镜尾帧 = 上一镜成片的最后一帧（尾帧模式只有这一个帧口）。上一镜不在本次生成范围时，需要它已经生成过。";
    }
    if (isFirst) {
      return "首镜没有上一镜可承接：高级多参续镜在首镜上不注入上下文，从第 2 镜开始生效。";
    }
    return "高级多参续镜（段间引导）：把上一镜的运动上下文接进这一镜。上下文帧数、引导方式与重绘幅度在下面的「高级多参续镜设置」里调。可用模式：" + allowed + "（首尾帧模式不适用）。";
  }

  /* -------------------------- 参数区 -------------------------- */
  const inspector = el("aside", "h3sd-inspector");
  const inspectorHead = el("div", "h3sd-section-head");
  inspectorHead.append(el("strong", "", "逐镜参数与运行计划"));
  const inspectorBody = el("div", "h3sd-inspector-body");
  inspector.append(inspectorHead, inspectorBody);

  /**
   * 全局声音模式：生成声音 / 使用原声 / 静音。
   *
   * 静音＝不加载声音核心、不解码音频，成片是无音轨 mp4；
   * 使用原声＝优先取参考视频的原声，其次参考音频，都没有就回退成生成声音。
   */
  function globalAudioControl() {
    return select(AUDIO_MODE_OPTIONS, state.globals?.audio_mode ?? AUDIO_MODE_GENERATE, (next) => {
      state.globals.audio_mode = next;
      // 旧字段与新字段同步：老工作流与旧接口还读 globals.mute。
      state.globals.mute = next === AUDIO_MODE_MUTE;
      save();
      renderInspector();
      renderEditor();
    });
  }

  /**
   * 一个「本镜覆盖」参数行。
   *
   * 结构：标题 + 问号 + **跟随全局勾选框**（都在标题那一行），下面才是控件。
   * 勾选框放在标题右边，控件就能占满整行——**左右边缘与右栏「全局参数」
   * 那一套完全对齐**，两个框看上去就是一对孪生面板。
   *
   * @param {string} label 标题
   * @param {object} options
   * @param {function} options.get 读当前值（null/undefined＝跟随全局）
   * @param {function} options.set 写当前值
   * @param {HTMLElement} options.control 控件
   * @param {function} [options.parse] 控件值 → 状态值
   * @param {function} [options.format] 状态值 → 说明文字
   * @param {function} [options.globalValue] 全局当前值（写进问号说明）
   * @param {string|function} [options.hint] 问号说明
   * @param {function} [options.after] 改动后额外要重画的东西
   * @returns {HTMLElement} 参数行
   */
  function overrideRow(label, options) {
    const {
      get,
      set,
      control,
      parse = (value) => value,
      format = (value) => String(value ?? ""),
    } = options;
    const value = get();
    const overridden = value !== null && value !== undefined;
    const follow = el("input", "h3sd-follow");
    follow.type = "checkbox";
    follow.checked = overridden;
    follow.title = "勾上＝本镜自己定；不勾＝跟随全局";
    control.disabled = !overridden;
    const commit = (raw) => {
      set(parse(raw));
      save();
      renderInspector();
      options.after?.();
    };
    control.addEventListener("change", () => commit(control.value));
    follow.addEventListener("change", () => {
      set(follow.checked ? parse(control.value) : null);
      save();
      renderInspector();
      options.after?.();
    });
    // 「跟随全局：{当前值}」放进问号图标，不占行。
    return field(label, control, {
      hint:
        options.hint
        ?? (() =>
          overridden
            ? "本镜已覆盖全局设置。"
            : `跟随全局：${format(options.globalValue ? options.globalValue() : "")}`),
      labelExtra: follow,
    });
  }

  /**
   * 「本镜覆盖」类参数的问号说明：功能说明 + 当前到底用的是哪一份。
   *
   * 标题右侧的勾选框只写「跟随全局」四个字，看不出全局那一份具体是什么值；
   * 这里把两份都写清楚，省得用户来回切换试。
   *
   * @param {string} text 这个参数是干什么的
   * @param {function} isOwn 读「本镜是不是自己定了」
   * @param {function} globalText 读全局那一份的说明文字
   * @param {string} [refText] 参考工作流里的同名参数说明（叠在第一行）
   * @returns {function} hintIcon 能吃的说明函数
   */
  function ownOrGlobalHint(text, isOwn, globalText, refText = "") {
    return () => hintText(refText, `${text} 当前：${isOwn() ? "本镜自己定" : `跟随全局（${globalText()}）`}。`);
  }

  /** 「本镜覆盖」的一行：读写 production 里的字段。 */
  /**
   * 有没有挂上 Turbo 权重。
   *
   * 挂上之后运行期会把采样固定成 euler + simple（步数也会按上限压），
   * 界面的「生成策略」这时是不生效的——必须在旁边说清楚，
   * 否则用户改了策略却看不出任何变化，会以为参数坏了。
   *
   * @returns {boolean}
   */
  function turboMounted() {
    const files = state.globals?.model_files ?? {};
    return Boolean(
      String(files.lora_ref2va ?? "").trim() || String(files.lora_fl2va ?? "").trim(),
    );
  }

  /** 生成策略这一项在「挂了 Turbo」与「没挂」时的说明。 */
  const SCHEDULER_HINT_TURBO =
    "已挂 Turbo 权重：运行期固定用 euler + simple 采样，这一项会被忽略（不会报错，也不会提醒）。"
    + "想改调度器，先在「模型」面板把 Turbo 权重改成「不挂」。";

  function overrideControl(label, key, control, parse, format, options = {}) {
    const current = shot();
    const production = current.production ?? (current.production = {});
    return overrideRow(label, {
      get: () => production[key] ?? null,
      set: (value) => {
        production[key] = value;
      },
      control,
      parse,
      format,
      globalValue: () => state.globals[key],
      ...options,
    });
  }

  /**
   * 段间引导（运动上下文）的设置块。
   *
   * 右栏两个框的结构必须一模一样，所以这段设置**两边都出现**：
   *   · 「分镜参数」里＝逐镜的值，不勾＝跟随全局；
   *   · 「全局参数」里＝全局的默认值。
   *
   * 以前这里还有一个「引用上段」总闸开关，现在已经取消：
   * 硬切改由衔接方式的「独立分镜」那一档承担，选中「高级多参续镜」
   * 就一定接上一镜，不需要再单独开关。
   *
   * @param {object} options
   * @param {boolean} [options.overridable] true＝逐镜（可覆盖全局）
   * @returns {HTMLElement} 设置块
   */
  function segmentContextBlock(options = {}) {
    const overridable = options.overridable === true;
    const current = shot();
    const own = current.continuity;
    const global = state.globals;
    // 全局那一框要显示**全局自己的值**；逐镜那一框显示实际生效的值
    // （逐镜覆盖优先，其次全局）。两边都用同一套控件，结构完全一致。
    const globalValues = {
      context_frames: Number(global.context_frames ?? DEFAULT_CONTEXT_FRAMES),
      context_mode: String(global.context_mode ?? "guide"),
      context_redraw: Number(global.context_redraw ?? DEFAULT_CONTEXT_REDRAW),
      keep_tail: Boolean(global.keep_tail ?? false),
    };
    const effective = overridable ? effectiveContextSettings(state, current) : globalValues;
    const block = el("div", "h3sd-context-block");
    block.append(el("strong", "", "高级多参续镜设置"));

    /**
     * 全局那一份的值怎么写进说明里。别把 guide / continue 这种代码原样甩给用户。
     */
    const describe = (key, value) => {
      if (key === "context_frames") return `${value} 帧`;
      if (key === "context_mode") {
        return CONTEXT_MODE_OPTIONS.find(([code]) => code === value)?.[1] ?? String(value ?? "");
      }
      if (key === "keep_tail") return value ? "保留完整尾巴" : "裁齐时间轴";
      return String(value ?? "");
    };

    /**
     * 一个设置项：逐镜那边带「跟随全局」勾选框，全局那边不带。
     *
     * @param {string} hint 本工作台自己的说明
     * @param {string} [refText] 参考工作流里的同名参数说明（叠在第一行）
     */
    const row = (label, control, key, parse, hint, refText = "") => {
      if (!overridable) {
        control.addEventListener("change", () => {
          global[key] = parse(control.value);
          save();
          renderInspector();
        });
        return field(label, control, { hint: hintText(refText, hint) });
      }
      return overrideRow(label, {
        get: () => own[key] ?? null,
        set: (value) => {
          own[key] = value;
        },
        control,
        parse,
        format: (value) => String(value ?? ""),
        globalValue: () => describe(key, global[key]),
        // 逐镜那边要额外说清楚：当前用的是本镜那一份，还是全局那一份。
        hint: ownOrGlobalHint(
          hint,
          () => own[key] !== null && own[key] !== undefined,
          () => describe(key, global[key]),
          refText,
        ),
      });
    };

    /**
     * 开关项：全局那边直接切；逐镜那边勾上「跟随全局」才生效。
     *
     * @param {string} label 标题
     * @param {string} key 状态字段
     * @param {string} hint 问号说明
     * @param {boolean} [startValue] 起始值（不给就用实际生效的值）
     * @param {string} [refText] 参考工作流里的同名参数说明（叠在第一行）
     */
    const toggleRow = (label, key, hint, startValue, refText = "") => {
      const start = startValue === undefined ? Boolean(effective[key]) : Boolean(startValue);
      const control = toggle(start, (next) => {
        if (overridable) own[key] = next;
        else global[key] = next;
        save();
        renderInspector();
      });
      control.title = label;
      if (!overridable) return field(label, control, { hint: hintText(refText, hint) });
      const follow = el("input", "h3sd-follow");
      follow.type = "checkbox";
      follow.checked = own[key] !== null && own[key] !== undefined;
      follow.title = "勾上＝本镜自己定；不勾＝跟随全局";
      follow.addEventListener("change", () => {
        own[key] = follow.checked ? start : null;
        save();
        renderInspector();
      });
      control.disabled = !follow.checked;
      return field(label, control, {
        hint: ownOrGlobalHint(
          hint,
          () => own[key] !== null && own[key] !== undefined,
          () => describe(key, global[key]),
          refText,
        ),
        labelExtra: follow,
      });
    };

    block.append(
      row(
        "上下文帧数",
        select(
          CONTEXT_FRAME_CHOICES.map((value) => [String(value), `${value} 帧`]),
          String(effective.context_frames),
        ),
        "context_frames",
        (value) => Number(value),
        "从上一镜带多少帧运动上下文过来：帧数越多动作接得越稳，也越吃显存。",
        REF_HINTS.contextFrames,
      ),
      row(
        "引导方式",
        select(CONTEXT_MODE_OPTIONS, effective.context_mode),
        "context_mode",
        (value) => String(value),
        "引导＝把上一镜硬锁进条件；引导+重绘＝把上一镜当运动初值，接缝按重绘幅度重画。",
        REF_HINTS.continuityMode,
      ),
      row(
        "重绘幅度",
        textInput(String(effective.context_redraw), () => {}, {
          type: "number",
          min: String(MIN_CONTEXT_REDRAW),
          max: String(MAX_CONTEXT_REDRAW),
          step: "0.05",
        }),
        "context_redraw",
        (value) => {
          const parsed = Number.parseFloat(value);
          return Math.min(
            MAX_CONTEXT_REDRAW,
            Math.max(MIN_CONTEXT_REDRAW, Number.isFinite(parsed) ? parsed : DEFAULT_CONTEXT_REDRAW),
          );
        },
        "接缝处重画的比例：0＝硬锁不重画，越大越自由、接缝也越容易跳。只在「引导+重绘」时生效。",
        REF_HINTS.continuityRedraw,
      ),
      toggleRow("保完整", "keep_tail", "开＝保留上一镜的完整尾巴，接缝更自然。", undefined, REF_HINTS.continuityKeepTail),
    );
    return block;
  }

  /**
   * 把成片库索引读进内存（「续镜基准」的候选来源）。
   *
   * 只读**磁盘上真实存在**的成片：账本里会留着已经删掉的 Take，
   * 选它只会在建图时炸「成片文件不存在」，所以候选一律以扫描结果为准。
   *
   * @param {string} project 项目名；空串＝全部项目
   * @param {object} [options]
   * @param {boolean} [options.rebuild] 先让服务端重扫输出目录（「刷新」按钮 / 进面板时）
   * @returns {Promise<boolean>} 是否读成功
   */
  async function loadOutputTakes(project, { rebuild = false } = {}) {
    try {
      if (rebuild) await h3sdPost("/h3sd/library/rebuild", {});
      const query = new URLSearchParams();
      if (project) query.set("project", String(project));
      const payload = await h3sdGet(`/h3sd/library/entries?${query.toString()}`);
      node.__h3sdOutputTakes = Array.isArray(payload?.entries) ? payload.entries : [];
      return true;
    } catch (error) {
      return false;
    }
  }

  /** 重读索引并让「续镜基准」就地换一批候选（不重画整块面板）。 */
  async function reloadOutputTakes(project, { rebuild = false } = {}) {
    const ok = await loadOutputTakes(project, { rebuild });
    node.__h3sdRefreshTakeBar?.();
    return ok;
  }
  // 一镜出片之后（工作台之外的回调）也能触发重扫，让新 Take 立刻可选。
  node.__h3sdReloadTakes = reloadOutputTakes;

  /**
   * 上一镜在磁盘上的全部 TAKE 成片（最新在前，同一文件只留一条）。
   *
   * @param {number} index 上一镜的序号（1 起）
   */
  function previousShotTakes(index) {
    const project = String(state.project?.name ?? "");
    const rows = Array.isArray(node.__h3sdOutputTakes) ? node.__h3sdOutputTakes : [];
    const seen = new Set();
    return rows
      .filter((record) => Number(record?.shot_index) === index)
      .filter((record) => !project || String(record.project || "") === project)
      .sort(
        (a, b) =>
          Number(b?.mtime || 0) - Number(a?.mtime || 0)
          || Number(b?.take || 0) - Number(a?.take || 0),
      )
      .filter((record) => {
        const key = String(record?.relative_path || record?.filename || "");
        if (!key || seen.has(key)) return false;
        seen.add(key);
        return true;
      });
  }

  /** 一条成片的显示文案：Take2 · 8.0s · 01:35。 */
  function describeTake(record) {
    const take = Number(record?.take) || 0;
    const stamp = String(record?.modified_at || record?.at || "");
    const time = stamp.length >= 16 ? stamp.slice(11, 16) : "";
    const seconds = String(record?.filename || "").match(/_(\d+(?:\.\d+)?)s_/);
    const parts = [take ? `Take${take}` : "成片"];
    if (seconds) parts.push(`${seconds[1]}s`);
    if (time) parts.push(time);
    return parts.join(" · ");
  }

  /**
   * 「续镜基准」：菜单名 + 下拉 + 刷新，整行排在模式栏下面（中栏顶部）。
   *
   * 下拉里**只有上一镜的 TAKE 成片**（磁盘上真有的那些，最新在前）；
   * 默认选中最新那一条＝不写死（`prev_output` 存 null），以后多出一个 Take
   * 就自动接新的那个；只有手动选了旧 Take 才写死。
   * 「刷新」重扫输出目录 → 换掉这批候选，不用退出重进工作台。
   *
   * 它真正生效的场景是「上一镜不在本次生成范围」（跨批续接）：
   * 同批生成时上一镜的画面就在内存里，比任何磁盘成片都新，这一项被忽略。
   *
   * @param {object} current 当前分镜
   * @returns {HTMLElement|null} 镜头 1 没有上一镜，返回 null
   */
  function buildPrevTakeBar(current) {
    if (activeIndex <= 1) return null;

    const bar = el("div", "h3sd-prev-take");
    const label = el("label", "", "续镜基准");
    label.title = "本镜承接上一镜的哪一个成片";
    const control = select([], "", (value) => applyTake(value));
    const refreshButton = button("h3sd-mini", "刷新", () => refreshTakes());
    refreshButton.title = "重新扫描输出目录，刷新「上一镜的 TAKE 成片」列表";
    const note = el("span", "h3sd-prev-take-note");

    /** 选中项写回状态。选「最新那一条」＝不指定（跟着最新走）。 */
    function applyTake(value) {
      const path = String(value || "").trim();
      const takes = previousShotTakes(activeIndex - 1);
      const newest = String(takes[0]?.relative_path || takes[0]?.filename || "");
      if (!path || path === newest) {
        // 选中最新＝不写死：以后多出一个 Take，这一镜自动接新的那个。
        current.continuity.prev_output = null;
        save();
        return;
      }
      const record = takes.find((item) => String(item.relative_path || item.filename || "") === path);
      current.continuity.prev_output = {
        filename: record?.filename ?? path.split("/").pop() ?? "",
        path,
        take: Number(record?.take) || 0,
      };
      save();
    }

    /** 把当前候选写进下拉（只换选项，不动整块面板）。 */
    function fill() {
      const takes = previousShotTakes(activeIndex - 1);
      const stored = current.continuity?.prev_output ?? null;
      const storedPath = String(stored?.path || "").trim();
      const paths = takes.map((record) => String(record.relative_path || record.filename || ""));
      // 选过的那条已经不在磁盘上：留一条占位，别让下拉显示成空值、用户以为没选中。
      const broken = Boolean(storedPath) && !paths.includes(storedPath);
      control.replaceChildren();
      if (!takes.length) {
        const option = el("option");
        option.value = "";
        option.textContent = "上一镜还没有成片";
        control.appendChild(option);
      }
      for (const [index, record] of takes.entries()) {
        const option = el("option");
        option.value = paths[index];
        option.textContent = describeTake(record);
        control.appendChild(option);
      }
      if (broken) {
        const option = el("option");
        option.value = storedPath;
        option.textContent = `Take${stored?.take || "?"}（文件已不在）`;
        control.appendChild(option);
      }
      // 没指定（或指定的那条不在了）就选最新一条：默认永远是「最新」。
      control.value = storedPath && paths.includes(storedPath) ? storedPath : paths[0] ?? "";
      if (broken) control.value = storedPath;
      // 独立分镜＝硬切，这一项选了也不会被读；置灰并说明，别让人白选。
      const independent =
        effectiveContinuityMode(state, current, activeIndex) === INDEPENDENT_CONTINUITY_MODE;
      control.disabled = independent || !takes.length;
      note.textContent = independent ? "本镜是独立分镜，这一项不生效" : broken ? "选中的成片已删除" : "";
    }

    async function refreshTakes() {
      refreshButton.disabled = true;
      refreshButton.textContent = "刷新中…";
      const project = String(state.project?.name ?? "");
      const ok = await reloadOutputTakes(project, { rebuild: true });
      refreshButton.disabled = false;
      refreshButton.textContent = "刷新";
      if (!ok) {
        await alertDialog({
          title: "刷新成片库失败",
          message: "刷新成片库失败：没能读到输出目录。请确认 ComfyUI 服务正常后再试。",
        });
        return;
      }
      // 成片库面板与右栏「本镜成片」读的是同一份索引，一起刷新。
      node.__h3sdShotDeskRenderResults?.();
      node.__h3sdPullOutputRecords?.("", project);
    }

    fill();
    bar.append(label, control, note, refreshButton);
    // 切项目 / 刷新 / 账本回填之后，让这一行就地换候选（不动输入焦点）。
    node.__h3sdRefreshTakeBar = fill;
    return bar;
  }

  // 账本回填（生成结束 / 切项目）之后，让「续镜基准」的候选跟着刷新。
  node.__h3sdRenderInspector = renderInspector;

  function renderInspector() {
    const current = shot();
    if (!current) return;
    // 改一个设置就重画整栏的话，滚动位置会被清零（内容先被清空 → scrollTop 归 0），
    // 用户改完设置就被弹回栏顶。改前记住、改后还原。
    const keepScroll = inspector.scrollTop;
    inspectorBody.replaceChildren();

    // 分镜参数抽屉上方：二采设置的统一入口（弹窗里改的是全局二采参数）。
    const secondPassBar = el("div", "h3sd-second-pass-bar");
    secondPassBar.append(button("h3sd-btn-mini", "二采设置", openSecondPassSettings));
    inspectorBody.append(secondPassBar);

    /* ------------------------------------------------------------------ *
     * 右栏两个框是**一对孪生面板**：项目、顺序、控件样式完全一样，       *
     * 逐镜那边多一个标题右侧的「跟随全局」勾选框。                        *
     * 每个设置项一一对应，最后一项（参考素材策略）两边都占满整行。        *
     * ------------------------------------------------------------------ */

    // 段间引导（运动上下文）：两个框里同时出现，结构一模一样。
    // 只要「全局」或「本镜生效」的衔接方式里有一档是段间引导，两个框都显示这一块——
    // 否则两个框的设置项数量就会不一样（这正是用户反馈的那一条）。
    const contextVisible =
      state.globals.continuity_mode === SEGMENT_CONTEXT_MODE ||
      effectiveContinuityMode(state, current) === SEGMENT_CONTEXT_MODE;

    // 分镜参数：本镜自己的东西，不勾＝跟随全局。
    const shotDrawer = el("details", "h3sd-drawer");
    shotDrawer.open = true;
    // 右栏「分镜参数」也是本镜的东西：按分镜记状态。
    bindDrawer(shotDrawer, { key: "shot", defaultOpen: true, shotId: current.id });
    shotDrawer.append(el("summary", "", "分镜参数（本镜覆盖，不勾选＝跟随全局）"));
    const shotGrid = el("div", "h3sd-drawer-grid");
    const modeRow = overrideRow("生成模式", {
      get: () => (current.mode_own ? String(current.mode ?? "") : null),
      set: (value) => {
        if (value === null) {
          delete current.mode_own;
          current.mode = state.globals.mode;
        } else {
          current.mode = String(value);
          current.mode_own = true;
        }
      },
      control: select(modeOptions(), current.mode_own ? current.mode : state.globals.mode),
      parse: (value) => String(value),
      globalValue: () => modeLabel(String(state.globals.mode ?? "")),
      hint: ownOrGlobalHint(
        "这一镜用哪种生成方式（文生 / 首帧 / 首尾帧 / 首尾帧音视频 / 多参）。不勾＝跟随全局生成模式；"
          + "勾上＝本镜自己定，之后改全局也不会动它。模式与生效衔接方式不兼容时由冲突提示指出。",
        () => Boolean(current.mode_own),
        () => modeLabel(String(state.globals.mode ?? "")),
      ),
      after: () => {
        renderEditor();
        renderAssets();
        renderTrack();
      },
    });
    modeRow.classList.toggle("h3sd-field-error", conflictIndexSet().has(activeIndex));
    const continuityRow = overrideRow("衔接方式", {
        get: () => current.continuity.mode ?? null,
        set: (value) => {
          // 模式优先：改档位**不改镜头模式**。不兼容时由提示行指出冲突。
          current.continuity.mode = value;
        },
        control: select(
          // 不置灰：任何档都能选 —— 能选到「消除冲突的那一档」才是关键。
          CONTINUITY_MODES.map((value) => [value, value]),
          effectiveContinuityMode(state, current, activeIndex),
        ),
        parse: (value) => String(value),
        globalValue: () => state.globals.continuity_mode,
        hint: () => continuityHint(current),
        after: () => {
          renderEditor();
          renderAssets();
          renderTrack();
        },
      });
    // 冲突时这个框的边框变红（只改边框，字体与背景不变）。
    continuityRow.classList.toggle("h3sd-field-error", conflictIndexSet().has(activeIndex));
    shotGrid.append(
      modeRow,
      continuityRow,
      overrideRow("声音模式", {
        get: () => current.production?.audio_mode ?? null,
        set: (value) => {
          current.production = current.production ?? {};
          current.production.audio_mode = value;
          current.production.mute = value === null ? null : value === AUDIO_MODE_MUTE;
        },
        control: select(AUDIO_MODE_OPTIONS, current.production?.audio_mode ?? state.globals.audio_mode),
        parse: (value) => String(value),
        globalValue: () => state.globals.audio_mode,
        hint: ownOrGlobalHint(
          "本镜的声音模式。跟随全局时用全局设置；使用原声取参考视频或参考音频的原声，取不到就回退成生成声音。",
          () => current.production?.audio_mode != null,
          () => audioModeLabel(state.globals.audio_mode),
          REF_HINTS.audioMode,
        ),
        after: () => {
          renderEditor();
          renderAssets();
        },
      }),
      overrideControl("视频时长（秒）", "duration_seconds", durationInput(current.production?.duration_seconds ?? state.globals.duration_seconds, () => {}), (value) => normalizeDurationSeconds(value), (value) => `${formatDurationSeconds(value)}秒`, {
        after: () => renderEditor(),
        hint: ownOrGlobalHint(
          "这一镜成片有多长（2–15 秒）。改这里只影响本镜。",
          () => current.production?.duration_seconds != null,
          () => `${formatDurationSeconds(state.globals.duration_seconds)}秒`,
          REF_HINTS.shotDuration,
        ),
      }),
      overrideControl("质量步数", "steps", select(STEPS.map((value) => `${value}步`), `${current.production?.steps ?? state.globals.steps}步`, () => {}), (value) => Number.parseInt(String(value).replace("步", ""), 10), (value) => `${value}步`, {
        hint: ownOrGlobalHint(
          "这一镜跑多少步采样。步数越多越精细也越慢；Turbo 权重有自己的步数上限，超出会自动按上限跑。",
          () => current.production?.steps != null,
          () => `${state.globals.steps}步`,
        ),
      }),
      overrideControl("画面比例", "aspect_ratio", select(ASPECTS, current.production?.aspect_ratio ?? state.globals.aspect_ratio, () => {}), (value) => value, (value) => value, {
        hint: ownOrGlobalHint(
          "这一镜的画面比例：横屏、竖屏、方形等。和分辨率一起决定输出尺寸。",
          () => current.production?.aspect_ratio != null,
          () => String(state.globals.aspect_ratio ?? ""),
          REF_HINTS.aspectRatio,
        ),
      }),
      overrideControl("分辨率", "resolution", select(RESOLUTIONS, current.production?.resolution ?? state.globals.resolution, () => {}), (value) => value, (value) => value, {
        hint: ownOrGlobalHint(
          "这一镜的输出分辨率。分辨率越高越吃显存，显存不够时会被降级处理。",
          () => current.production?.resolution != null,
          () => String(state.globals.resolution ?? ""),
        ),
      }),
      overrideControl("随机种子", "seed", textInput(current.production?.seed ?? state.globals.seed, () => {}, { type: "number" }), (value) => Number.parseInt(value, 10), (value) => (Number(value) >= 0 ? String(value) : "每次随机"), {
        hint: ownOrGlobalHint(
          "这一镜的随机种子。填 -1＝每次随机；填 0 或别的非负数＝固定种子，每次生成结果一致，方便复现。",
          () => current.production?.seed != null,
          () => (Number(state.globals.seed) >= 0 ? String(state.globals.seed) : "每次随机"),
        ),
      }),
      // 生成策略与参考素材策略原本只在全局有，本镜无法单独覆盖；
      // 这里补上，全局与本镜才是同一套参数（用户反馈第 5 条）。
      overrideControl("生成策略", "scheduler", select(SCHEDULERS, current.production?.scheduler ?? state.globals.scheduler, () => {}), (value) => value, (value) => value, {
        hint: ownOrGlobalHint(
          turboMounted()
            ? SCHEDULER_HINT_TURBO
            : "这一镜用哪个采样调度器。不同调度器的出片质感和速度不一样。",
          () => current.production?.scheduler != null,
          () => String(state.globals.scheduler ?? ""),
        ),
      }),
      overrideControl("参考素材策略", "reference_quality", select(
        // 参考图缩放只送进多参模式的导演节点与生成器：别的模式下这一项是死的。
        REFERENCE_QUALITIES.map((value) => [
          value,
          value === "match" ? "match（跟随画布）" : "max（高保真但更慢）",
          current.mode !== "Ref2VA",
        ]),
        current.production?.reference_quality ?? state.globals.reference_quality,
        () => {},
      ), (value) => value, (value) => value, {
        hint: ownOrGlobalHint(
          "多参模式下参考素材怎么贴合画布：match＝跟随画布（快）；max＝高保真但更慢。只在多参模式有意义。",
          () => current.production?.reference_quality != null,
          () => String(state.globals.reference_quality ?? ""),
          REF_HINTS.refImageSize,
        ),
      }),
      // 二采开关：不勾＝跟随全局，勾上＝本镜自己定（可选「关闭」跳过全局二采）。
      overrideControl("二采", "second_pass_mode", select(
        SECOND_PASS_MODES,
        current.production?.second_pass_mode ?? state.globals.second_pass_mode,
        () => {},
      ), (value) => String(value), secondPassModeLabel, {
        hint: ownOrGlobalHint(
          SECOND_PASS_SHOT_MODE_HINT,
          () => current.production?.second_pass_mode != null,
          () => secondPassModeLabel(state.globals.second_pass_mode),
        ),
      }),
    );
    // 段间引导（运动上下文）：两边都出现，结构一样。
    if (contextVisible) {
      shotGrid.append(segmentContextBlock({ overridable: true }));
    }
    // 最后一项占满整行：两个框的收尾一模一样。
    shotGrid.lastElementChild?.classList.add("h3sd-span-all");

    shotDrawer.append(shotGrid);
    inspectorBody.append(shotDrawer);

    // 全局参数：默认展开（用户反馈：全局参数默认展开）。
    const globalDrawer = el("details", "h3sd-drawer");
    globalDrawer.open = true;
    // 「全局参数」是所有镜头共用的：状态全局一份，不按分镜记。
    bindDrawer(globalDrawer, { key: "global", defaultOpen: true, shotId: null });
    globalDrawer.append(el("summary", "", "全局参数（所有镜头共用）"));
    const globalGrid = el("div", "h3sd-drawer-grid");
    globalGrid.append(
      // 全局生成模式：与分镜参数的「生成模式」同宽（各占一列），两框逐行对齐。
      field("全局生成模式", select(
        // 五种生成模式全列出来（用户反馈第 2 条），不再只留多参：
        // 与衔接方式不兼容时用冲突提示指出，而不是把选项藏起来。
        modeOptions(),
        state.globals.mode,
        (value) => {
          // 只同步「全局分镜」；自己定过项的镜头不动。
          const targets = (state.shots ?? []).filter((item) => isGlobalShot(item, state));
          state.globals.mode = value;
          syncGlobalShots(targets);
          editorNotice = "";
          save();
          renderInspector();
          renderEditor();
          renderAssets();
          renderTrack();
        },
      ), {
        hint: hintText(
          REF_HINTS.segmentContinuity,
          "所有镜头默认的生成模式。完全跟随全局的镜头（「全局分镜」）跟着它变；"
            + "自己定过生成模式的镜头不受影响。五种模式都能选；与衔接方式不兼容时会红框提示具体冲突。",
        ),
      }),
      conflictField("全局衔接方式", select(
        // 不置灰：任何档都能选。与镜头模式冲突时由提示行指出（哪几镜、可以往哪改）。
        CONTINUITY_MODES.map((value) => [value, value]),
        state.globals.continuity_mode,
        (value) => {
          const targets = (state.shots ?? []).filter((item) => isGlobalShot(item, state));
          state.globals.continuity_mode = value;
          // 不再静默改写全局生成模式：用户选了什么就是什么，
          // 与衔接方式不兼容时由冲突提示指出，交给用户决定改哪一项。
          // 只同步「全局分镜」：自定分镜不动（可能因此冲突 → 提示行指出）。
          syncGlobalShots(targets);
          editorNotice = "";
          save();
          renderInspector();
          renderEditor();
          renderAssets();
          renderTrack();
        },
      ), {
        hint: hintText(
          REF_HINTS.segmentContinuity,
          "所有镜头默认的衔接方式；逐镜可以在上面的「分镜参数」里覆盖。五档："
            + "独立分镜＝完全硬切，所有镜头模式都能选；"
            + "多参续镜＝上一镜尾帧作为额外参考帧，只在多参模式可用；"
            + "首帧续镜＝锁定首帧模式；尾帧续镜＝锁定尾帧模式；"
            + "高级多参续镜＝段间引导，把上一镜的运动上下文接进来，首尾帧模式不适用。",
        ),
      }, () => continuityConflicts(state).some((item) => item.root === "global")),
      // 全局声音模式：所有镜头默认用这一档，逐镜可以在「分镜参数」里改。
      field("全局声音模式", globalAudioControl(), {
        hint: hintText(REF_HINTS.audioMode, "所有镜头默认的声音模式：生成声音 / 使用原声 / 对口型 / 静音。"),
      }),
      field("全局视频时长（秒）", durationInput(state.globals.duration_seconds, (value) => { state.globals.duration_seconds = value; save(); renderTrack(); renderEditor(); }), {
        hint: hintText(REF_HINTS.shotDuration, "所有镜头默认的成片时长（2–15 秒）。逐镜可以在「分镜参数」里单独改。"),
      }),
      field("全局质量步数", select(STEPS.map((value) => `${value}步`), `${state.globals.steps}步`, (value) => { state.globals.steps = Number.parseInt(value, 10); save(); }), {
        hint: "所有镜头默认的采样步数。步数越多越精细也越慢；Turbo 权重有步数上限，超出会自动按上限跑。",
      }),
      // 画面比例、分辨率、种子原本只能逐镜设置，这里补成全局默认，
      // 每个镜头仍然可以在「本镜覆盖」里单独改（用户反馈第 5 条）。
      field("全局画面比例", select(ASPECTS, state.globals.aspect_ratio, (value) => { state.globals.aspect_ratio = value; save(); renderInspector(); renderTrack(); }), {
        hint: hintText(REF_HINTS.aspectRatio, "所有镜头默认的画面比例：横屏、竖屏、方形等。和分辨率一起决定输出尺寸。"),
      }),
      field("全局分辨率", select(RESOLUTIONS, state.globals.resolution, (value) => { state.globals.resolution = value; save(); renderInspector(); renderTrack(); }), {
        hint: "所有镜头默认的输出分辨率。分辨率越高越吃显存。",
      }),
      field("全局随机种子", textInput(state.globals.seed, (value) => { state.globals.seed = Number.parseInt(value, 10); save(); }, { type: "number" }), {
        hint: "所有镜头默认的随机种子。填 -1＝每次随机；填 0 或别的非负数＝固定种子，每次生成结果一致，方便复现。",
      }),
      field("全局生成策略", select(SCHEDULERS, state.globals.scheduler, (value) => { state.globals.scheduler = value; save(); }), {
        hint: turboMounted()
          ? SCHEDULER_HINT_TURBO
          : "所有镜头默认的采样调度器。不同调度器的出片质感和速度不一样。",
      }),
      field("全局参考素材策略", select(
        // 全局这一项只有项目里存在多参镜头时才有意义。
        REFERENCE_QUALITIES.map((value) => [
          value,
          value === "match" ? "match（跟随画布）" : "max（高保真但更慢）",
          !(state.shots ?? []).some((item) => String(item?.mode ?? "") === "Ref2VA"),
        ]),
        state.globals.reference_quality,
        (value) => { state.globals.reference_quality = value; save(); },
      ), {
        hint: hintText(
          REF_HINTS.refImageSize,
          "多参模式下参考素材怎么贴合画布：match＝跟随画布（快）；max＝高保真但更慢。只在多参模式有意义。",
        ),
      }),
      // 全局二采：所有镜头默认的二采档位；具体放大/精修参数在「二采设置」里调。
      field("全局二采", select(SECOND_PASS_MODES, state.globals.second_pass_mode, (value) => {
        state.globals.second_pass_mode = value;
        save();
      }), {
        hint: SECOND_PASS_MODE_HINT,
      }),
    );
    // 段间引导：全局这一框与分镜参数同时显示这一块。
    if (contextVisible) {
      globalGrid.append(segmentContextBlock({ overridable: false }));
    }
    // 第一行「全局生成模式」与「分镜参数」里的「生成模式」同宽（各占一列），
    // 两个框逐行一一对应；末项（参考素材策略）同样独占整行。
    globalGrid.lastElementChild?.classList.add("h3sd-span-all");

    globalDrawer.append(globalGrid);
    inspectorBody.append(globalDrawer);

    // 模型与运行档位是常驻面板：用户要能随时看到并手动切换用哪个模型。
    inspectorBody.append(modelPanel());

    const meter = el("div", "h3sd-meter");
    const effective = current.production?.duration_seconds ?? state.globals.duration_seconds;
    meterNote = el("p", "");
    meter.append(
      el("strong", "", `${state.globals.resolution} / ${formatDurationSeconds(effective)}s`),
      meterNote,
    );
    inspectorBody.append(meter);
    updatePlanSummary();

    const results = el("section", "h3sd-results");
    inspectorBody.append(results);
    renderResults(results);
    // 还原滚动位置：重画之后用户还停在刚才那一段，不会被弹回栏顶。
    inspector.scrollTop = keepScroll;
  }

  /**
   * 「模型与运行档位」面板。
   *
   * 「生成路线」菜单已经删除：模型和核心文件**全部手动选取**。
   * 下拉里一共六项——多参主模型、其余四模式主模型、语言核心、视觉核心、
   * 声音核心，以及 Turbo 加速权重（LoRA）。Turbo 权重的步数上限从文件名
   * 自动读出来，参数步数超过上限时按上限跑，不会报错。
   *
   * 按用户决定：运行档位（显卡）与低显存预设已从界面删除，
   * 显卡一律自动检测；加速策略只在这里保留一处。
   */
  function modelPanel() {
    const box = el("div", "h3sd-model-panel");
    box.append(el("strong", "", "模型与运行档位"));

    // 红色横幅：必需组件一个都没扫到时出现（状态，不是说明）。
    const banner = el("div", "h3sd-model-banner");
    banner.hidden = true;
    box.append(banner);

    box.append(field("加速策略", select(ACCELERATIONS, state.globals.acceleration, (value) => {
      state.globals.acceleration = value;
      save();
    }), {
      hint: "自动检测并选用最合适的加速方式；显存吃紧时可以改成「禁止」。",
    }));

    // 一镜结束要不要卸载模型、清空显存。
    // 批量生成时两种模式（FL2VA / REF2VA）的权重同时挂在显存里会 OOM，
    // 所以这一项是防显存不足的开关，不是加速项。
    box.append(field("每镜结束卸载模型", select(UNLOAD_BETWEEN_SHOTS, state.globals.unload_between_shots, (value) => {
      state.globals.unload_between_shots = value;
      save();
    }), {
      hint: "生成器已按「编码 → 采样 → 解码」分阶段加载卸载，语言核心与主模型不会同时占显存。每镜都卸载＝镜间再兜底卸一次（默认，最稳）；不卸载＝镜间只当顺序屏障，两镜仍然不会并发。",
    }));

    // 七个下拉：候选全部来自磁盘目录实扫。
    const selectors = {};
    const currentShot = shot();
    // 家族专用的下拉（多参一套 / 其余四种模式一套）：项目里没有这一家族的镜头时，
    // 它对任何镜头都不会被用到 → 置灰，免得用户以为改了有用。
    const familyInUse = {
      ref2va: (state.shots ?? []).some((item) => String(item?.mode ?? "") === "Ref2VA"),
      fl2va: (state.shots ?? []).some((item) => String(item?.mode ?? "") !== "Ref2VA"),
    };
    for (const [key, label] of MODEL_COMPONENT_FIELDS) {
      const isLora = key.startsWith("lora");
      const family = key === "main_ref2va" || key === "lora_ref2va"
        ? "ref2va"
        : key === "main_fl2va" || key === "lora_fl2va"
          ? "fl2va"
          : "";
      const dead = Boolean(family) && !familyInUse[family];
      // 主模型与核心**没有**「自动」这一档：从没选过时会自动填入第一个匹配项。
      // Turbo 权重保留「不挂」这一档，并且默认就是不挂。
      const emptyLabel = isLora ? "不挂 Turbo 权重（按参数步数运行）" : "";
      const picker = select(emptyLabel ? [["", emptyLabel]] : [], "", (value) => {
        state.globals.model_files = { ...(state.globals.model_files ?? {}), [key]: value };
        save();
        renderInspector();
        renderTrack();
      });
      selectors[key] = picker;
      if (dead) {
        picker.disabled = true;
        picker.title = family === "ref2va"
          ? "项目里没有多参镜头，这一份暂时用不上"
          : "项目里没有文生/首帧/首尾帧/尾帧镜头，这一份暂时用不上";
      }
      const chosen = String(state.globals.model_files?.[key] ?? "");
      const cap = isLora ? turboStepCap(chosen) : 0;
      const requested = Number(state.globals.steps ?? 12);
      box.append(field(label, picker, {
        hint: () => {
          if (dead) {
            return family === "ref2va"
              ? "项目里没有多参（Ref2VA）镜头：这一族的主模型与 Turbo 权重暂时用不上，切到多参镜头就会解禁。"
              : "项目里没有文生/首帧/首尾帧/尾帧镜头：这一族的主模型与 Turbo 权重暂时用不上，切到别的镜头就会解禁。";
          }
          if (!isLora) {
            return "候选来自本机模型目录的实扫结果；从没选过时自动填第一个匹配项（内核默认优先）。";
          }
          const weight = String(state.globals.model_files?.[key] ?? "");
          const limit = turboStepCap(weight);
          if (!limit) {
            return "Turbo 权重按家族分两个下拉：多参（Ref2VA）一个，其余四种模式一个；默认不挂，按参数步数跑。";
          }
          return requested > limit
            ? `Turbo 权重上限 ${limit} 步，当前参数 ${requested} 步，已按 ${limit} 步运行（不会报错）。`
            : `Turbo 权重上限 ${limit} 步，当前参数 ${requested} 步，按参数跑。`;
        },
      }));
    }

    // Turbo 权重按家族分流之后，镜头只可能拿到自己家族的权重。
    // 这里仍然做一次核对：万一有人手工把不兼容的权重塞进了另一个桶，
    // 生成前就把话说清楚。
    const planned = parseRunPlan(state);
    const conflicts = planned
      .map((index) => state.shots[index - 1])
      .filter(Boolean)
      .filter((item) => {
        const weight = turboLoraForShot(state, item);
        if (!weight) return false;
        return !allowedModesForLora(weight).includes(item.mode);
      });
    if (conflicts.length) {
      // 红色行内提示：错误与警告必须一眼看见，不改成悬浮。
      const note = el("div", "h3sd-model-banner");
      note.append(el("b", "", "Turbo 权重与模式不匹配"));
      note.append(
        document.createTextNode(
          `：镜头 ${conflicts.map((item) => item.title).join("、")}。请换权重或改这些镜头的模式。`,
        ),
      );
      box.append(note);
    }

    const list = el("ul", "h3sd-model-list");
    box.append(list);
    loadModelInfo(list, selectors, banner);
    return box;
  }

  /**
   * 用服务端实扫到的目录结果填充模型下拉。
   *
   * 下拉元素本身保留（change 监听器还在），只换 option。
   *
   * 两件事：
   *   · **从没选过的组件自动填第一个匹配项**（recommended 优先，其次 compatible）；
   *     Turbo 权重例外——默认不挂，保持「按参数步数跑」的语义。
   *   · **必需组件一个候选都没有** → 下拉标红 + 面板顶部红色横幅。
   *
   * @param {object} selectors 下拉元素表
   * @param {object} folders 服务端实扫结果
   * @param {HTMLElement} banner 顶部红色横幅
   */
  function fillModelSelectors(selectors, folders, banner) {
    const missing = [];
    for (const [key, picker] of Object.entries(selectors)) {
      const info = folders?.[key];
      const candidates = info?.candidates ?? [];
      const isLora = key.startsWith("lora");
      const current = String(state.globals.model_files?.[key] ?? "");
      const options = [];
      if (isLora) options.push(["", "不挂 Turbo 权重（按参数步数运行）"]);
      for (const candidate of candidates) {
        // Turbo 下拉只列**本家族**的权重：两个家族的权重不通用，
        // 混在一起会让多参镜挂上 fl2va 那份，后端按家族分流就会报「不支持多参模式」。
        if (isLora && !candidate.compatible) continue;
        options.push([candidate.name, candidate.label]);
      }
      picker.replaceChildren();
      for (const [value, label] of options) {
        const option = el("option");
        option.value = String(value);
        option.textContent = String(label);
        picker.appendChild(option);
      }
      let chosen = current;
      if (!chosen && !isLora) {
        // 从没被用户选过：默认填「第一个匹配项」（内核默认 > 兼容 H3 组件 > 名称序）。
        const first = candidates.find((candidate) => candidate.recommended || candidate.compatible);
        if (first) {
          chosen = first.name;
          state.globals.model_files = { ...(state.globals.model_files ?? {}), [key]: chosen };
          save();
        }
      }
      if (chosen && !options.some(([value]) => value === chosen)) {
        // 之前选的文件不在这个下拉里：要么已经不在目录里了，
        // 要么它是**别家族**的 Turbo 权重（挂上也不生效）。如实标出来，不偷偷换别的权重。
        const stillThere = candidates.some((candidate) => candidate.name === chosen);
        const option = el("option");
        option.value = chosen;
        option.textContent = stillThere
          ? `${chosen}（不属于本家族，不会生效）`
          : `${chosen}（目录中已不存在）`;
        picker.appendChild(option);
      }
      picker.value = chosen;
      if (!isLora && !candidates.length) {
        picker.classList.add("h3sd-model-missing");
        missing.push(info?.label ?? key);
      } else {
        picker.classList.remove("h3sd-model-missing");
      }
    }
    if (banner) {
      banner.replaceChildren();
      if (missing.length) {
        banner.hidden = false;
        banner.append(el("b", "", "未找到可用的模型文件"));
        banner.append(
          document.createTextNode(
            `：${missing.join("、")}。请把模型文件放进 ComfyUI 的模型目录后重新打开工作台。`,
          ),
        );
      } else {
        banner.hidden = true;
      }
    }
  }

  /** 读取服务端报告的"这一趟会加载哪些模型文件"。 */
  async function loadModelInfo(list, selectors, banner) {
    const current = shot();
    const mode = current?.mode ?? "Ref2VA";
    const selection = state.globals.model_files ?? {};
    try {
      const params = new URLSearchParams({ route: "standard", mode });
      for (const [key, value] of Object.entries(selection)) {
        params.set(key, String(value ?? ""));
      }
      const response = await api.fetchApi(`/h3sd/model-info?${params.toString()}`);
      const payload = await response.json();
      if (selectors) fillModelSelectors(selectors, payload.folders, banner);
      list.replaceChildren();
      for (const file of payload.files ?? []) {
        const item = el("li", file.exists ? "ok" : "missing");
        const source = file.source ? `｜${file.source}` : "";
        item.append(
          el("b", "", file.filename),
          el("span", "", file.exists ? `${file.size_gb} GB${source}` : "文件缺失"),
        );
        list.append(item);
      }
      if (payload.note) {
        const item = el("li", "");
        item.append(el("b", "", "说明"), el("span", "", "INT8 固定"));
        list.append(item);
      }
    } catch (error) {
      list.replaceChildren();
      const item = el("li", "missing");
      item.append(el("b", "", `模型信息读取失败：${error?.message ?? error}`), el("span", "", ""));
      list.append(item);
    }
  }

  function renderResults(container) {
    const current = shot();
    const head = el("div", "h3sd-results-head");
    head.append(el("strong", "", "本镜成片"), el("small", "", "生成完成后可直接播放"));
    container.replaceChildren(head);
    const record = current?.last_output;
    if (!record?.url) {
      container.append(el("div", "h3sd-result-empty", "这个镜头还没有生成记录"));
      return;
    }
    const card = el("article", "h3sd-result-card");
    const video = el("video");
    video.controls = true;
    video.preload = "metadata";
    video.src = record.url;
    const meta = el("div", "h3sd-result-meta");
    const name = el("span", "h3sd-result-name", record.filename ?? "");
    name.title = record.path ?? "";
    const download = el("a", "h3sd-result-download", "下载");
    download.href = record.url;
    download.download = record.filename ?? "成片.mp4";
    download.addEventListener("pointerdown", (event) => event.stopPropagation());
    meta.append(name, download);
    card.append(video, meta);
    container.append(card);
  }

  /* --------------------------- 底栏 --------------------------- */
  const footer = el("footer", "h3sd-footer");
  const footerInfo = el("div", "h3sd-footer-info");
  const footerProgressStack = el("div", "h3sd-progress-stack");
  const footerProgressShot = el("div");
  const footerProgressAll = el("div");
  footerProgressStack.append(footerProgressShot, footerProgressAll);
  // 进度条后面：两条「已运行时间」（本镜 / 全部镜）。
  const footerTimers = el("div", "h3sd-timers");
  const timerShotRow = el("span");
  const timerAllRow = el("span");
  timerShotValue = el("i", "", "00:00");
  timerAllValue = el("i", "", "00:00");
  timerShotRow.append(el("b", "", "本镜"), timerShotValue);
  timerAllRow.append(el("b", "", "全部"), timerAllValue);
  footerTimers.append(timerShotRow, timerAllRow);
  /** 计时器句柄：只在运行态存在，离开活跃态就清掉。 */
  let timerHandle = null;

  /**
   * 本次要生成哪几镜、各自多少步。
   *
   * 「所有分镜的总进度」按这些步数加权：一镜 4 步、另一镜 12 步时，
   * 总进度不会因为镜头数少就冲到 100%。
   */
  function buildRunPlan() {
    const indices = parseRunPlan(state);
    // 字段名必须是 steps：进度统计按「每一镜各跑多少步」加权，
    // 读不到这个字段就会退化成固定百分比（总进度会一直卡在起步值）。
    return {
      steps: indices.map((index) => ({
        index,
        steps: effectiveSteps(state, state.shots[index - 1]),
      })),
    };
  }

  /**
   * 模型自检：必需组件缺失或文件不在磁盘。
   *
   * 没选过的组件按面板那套规则补上「第一个匹配项」；
   * 补不上（目录里一个候选都没有）才算真的缺。
   *
   * @param {Array} targets 本次要生成的镜头
   * @returns {Promise<string[]>} 缺失项清单（空＝没问题）
   */
  async function checkRequiredModels(targets) {
    const missing = [];
    const mode = targets?.[0]?.mode ?? state.globals.mode ?? "Ref2VA";
    const selection = { ...(state.globals.model_files ?? {}) };
    let payload = null;
    try {
      const params = new URLSearchParams({ route: "standard", mode });
      for (const [key, value] of Object.entries(selection)) {
        params.set(key, String(value ?? ""));
      }
      const response = await api.fetchApi(`/h3sd/model-info?${params.toString()}`);
      payload = await response.json();
      if (!response.ok || !payload) return [];
    } catch {
      // 读不到模型信息就不拦：服务端临时不可用不该把用户挡在门外。
      return [];
    }
    for (const file of payload.files ?? []) {
      if (file.exists) continue;
      missing.push(`${file.role}：文件不在磁盘上（${file.filename}）`);
    }
    const folders = payload.folders ?? {};
    for (const [key, label] of MODEL_COMPONENT_FIELDS) {
      if (key.startsWith("lora")) continue;
      if (String(selection[key] ?? "").trim()) continue;
      const candidates = folders?.[key]?.candidates ?? [];
      const first = candidates.find((item) => item.recommended || item.compatible);
      if (!first) {
        missing.push(`${label}：没找到可用的模型文件`);
        continue;
      }
      state.globals.model_files = { ...(state.globals.model_files ?? {}), [key]: first.name };
      selection[key] = first.name;
      save();
    }
    return missing;
  }

  /**
   * 把模型面板滚到眼前（自检拦停时的「去模型面板」）。
   */
  function focusModelPanel() {
    const panel = inspectorBody.querySelector(".h3sd-model-panel");
    if (!panel) return;
    panel.scrollIntoView({ block: "start", behavior: "smooth" });
    panel.classList.add("h3sd-model-flash");
    window.setTimeout(() => panel.classList.remove("h3sd-model-flash"), 1800);
  }

  /**
   * 生成前自检：把"参考素材不会生效""模型路线与模式冲突"这类问题
   * 在排队之前就摆到用户面前，并给出一步就能修好的按钮。
   */
  async function preflight() {
    const plan = parseRunPlan(state);
    const targets = plan.map((index) => state.shots[index - 1]).filter(Boolean);

    // 模型自检先做：模型没配好，跑起来也是白跑。
    const missingModels = await checkRequiredModels(targets);
    if (missingModels.length) {
      const confirmed = await confirmDialog({
        title: "模型文件不完整",
        message: [
          "这次生成要用到的模型文件有问题：",
          ...missingModels.map((item) => `· ${item}`),
          "",
          "请在模型面板里选好这些文件（或把文件补进 ComfyUI 的模型目录）再生成。",
        ].join("\n"),
        confirmText: "去模型面板",
        cancelText: "返回",
        danger: true,
      });
      if (confirmed) focusModelPanel();
      return false;
    }

    const missingReferences = targets.filter(
      (item) => item.mode === "Ref2VA" && countEnabledReferences(item) === 0,
    );
    if (missingReferences.length) {
      const names = missingReferences.map((item) => item.title).join("、");
      const confirmed = await confirmDialog({
        title: "多参模式缺少参考素材",
        message: `${names} 是多参模式，但没有任何已启用的参考素材。\n多参模式没有参考素材就没有意义。\n\n是否把这些镜头改成「文生」模式？`,
        confirmText: "改成文生",
      });
      if (!confirmed) return false;
      for (const item of missingReferences) item.mode = "T2VA";
    }

    const ignoredReferences = targets.filter(
      (item) => item.mode !== "Ref2VA" && countEnabledReferences(item) > 0,
    );
    if (ignoredReferences.length) {
      const names = ignoredReferences.map((item) => item.title).join("、");
      const confirmed = await confirmDialog({
        title: "参考素材不会生效",
        message: `${names} 不是多参模式，已启用的参考素材不会送进 H3，成片会和素材无关。\n\n是否把这些镜头切成「多参」？`,
        confirmText: "切到多参",
      });
      if (!confirmed) return false;
      for (const item of ignoredReferences) item.mode = "Ref2VA";
    }

    // Turbo 权重按家族分流：镜头只拿自己家族的权重，正常不会冲突。
    // 仍然核对一次，防止有人手工把不兼容的权重塞进了另一个桶。
    const conflicts = targets.filter((item) => {
      const weight = turboLoraForShot(state, item);
      if (!weight) return false;
      return !allowedModesForLora(weight).includes(item.mode);
    });
    if (conflicts.length) {
      const names = conflicts.map((item) => item.title).join("、");
      const confirmed = await confirmDialog({
        title: "Turbo 权重与镜头模式冲突",
        message: `镜头 ${names} 的 Turbo 权重与它们的模式不匹配。\n\n是否清空这两个 Turbo 权重下拉，改为按参数步数运行？`,
        confirmText: "清空 Turbo 权重",
      });
      if (!confirmed) return false;
      state.globals.model_files = {
        ...(state.globals.model_files ?? {}),
        lora_ref2va: "",
        lora_fl2va: "",
      };
    }

    renderEditor();
    renderAssets();
    renderInspector();
    renderTrack();
    save();
    return true;
  }

  /**
   * 停止这一轮生成。
   *
   * ComfyUI 0.44 的两个接口要一起用：
   * - ``api.interrupt(prompt_id)`` → ``POST /interrupt {prompt_id}``：
   *   **只对正在运行的 prompt 生效**（服务端在队列里找不到它就跳过）；
   * - ``api.deleteItem("queue", prompt_id)`` → ``POST /queue {delete:[id]}``：
   *   把**还在排队**的 prompt 摘掉。
   *
   * 提交中（还没拿到 prompt_id）时先记一个 stopRequested，
   * 等 prompt_id 一认领就立刻中断。
   */
  let stopRequested = false;
  let stopFallbackTimer = null;
  const stopRun = async () => {
    const promptId = String(runtime.promptId || "");
    updateRuntime(runtime, { phase: "stopping", label: "正在停止生成…" });
    if (!promptId) {
      // 还没提交成功：等 prompt_id 到了再中断。
      stopRequested = true;
      return;
    }
    try {
      if (typeof api.deleteItem === "function") {
        await api.deleteItem("queue", promptId);
      }
      if (typeof api.interrupt === "function") {
        await api.interrupt(promptId);
      }
    } catch (error) {
      // 中断请求失败不抛给用户：3 秒兜底会把它收成「已停止」。
      console.warn("[H3SD] 中断生成失败", error);
    }
    // 兜底：3 秒内没等到服务端的确认（execution_interrupted / execution_success），
    // 就自己收口，免得按钮一直停在「停止中…」。
    window.clearTimeout(stopFallbackTimer);
    stopFallbackTimer = window.setTimeout(() => {
      if (runtime.phase === "stopping") {
        // 同上：手动中断也不该把已经跑完的镜子的进度清零。
        updateRuntime(runtime, { phase: "stopped", label: "生成已停止", percent: completedPercent(runtime), promptId: "" });
      }
    }, 3000);
  };

  runButton = button("h3sd-run", "开始生成", async () => {
    // 运行中＝点一下就停。
    if (runtimeIsActive(runtime)) {
      await stopRun();
      return;
    }
    // 未命名项目（待命名项目）不能生成：成片要落进 output/H3ShotDirector/<项目名>/，
    // 没有项目名就没有归属。
    if (!projectIsNamed(state)) {
      await alertDialog({
        title: "项目未命名",
        message: "当前是「待命名项目」。\n请先在左上角给这个项目起个名字，再开始生成。",
      });
      return;
    }
    const plan = parseRunPlan(state);
    // 前端先判一次冲突：有冲突直接拦下，不发请求。
    const blocking = continuityConflicts(state).filter((item) => plan.includes(item.index));
    if (blocking.length) {
      await alertDialog({
        title: "有冲突还没改",
        message: blocking
          .map((item) => `镜头 ${item.index}：镜头模式「${modeLabel(item.mode)}」与 生效衔接方式「${item.continuity}」不兼容`)
          .join("\n")
          + "\n\n请在中栏改掉其中一项后再生成。",
      });
      return;
    }
    if (!plan.length) {
      await alertDialog({ title: "没有可生成的镜头", message: "请至少勾选一个要生成的镜头。" });
      return;
    }
    // 任意一镜音频短于 2 秒 → 硬拦并弹窗：H3 要求每段参考音频 2–15 秒，
    // 老素材的时长是 0，先向服务端现量一次，再把真正短于 2 秒的列出来。
    await refreshAudioDurations(plan);
    const shortAudios = shortAudioProblems(plan);
    if (shortAudios.length) {
      await alertDialog({
        title: "有镜头音频不足 2 秒",
        message:
          shortAudios
            .map((item) =>
              `镜头 ${item.index}（${item.title}）的${item.kind}「${item.filename}」只有 `
              + `${item.duration.toFixed(2)} 秒；H3 要求每段至少 ${MIN_REFERENCE_SECONDS} 秒。`,
            )
            .join("\n")
          + "\n\n请换成 2 秒以上的音频（或移除该音频／取消视频「原声」）后再开始生成。",
      });
      return;
    }
    // 声音告警（**不阻断**）：选了「使用原声」但这些镜头取不到原声，运行期会回退成生成声音。
    // 汇总成一次确认，用户可以选择「仍然继续」。
    const audioWarnings = audioSourceConflicts(state).filter((item) => plan.includes(item.index));
    if (audioWarnings.length) {
      const proceed = await confirmDialog({
        title: "有镜头取不到原声",
        message:
          audioWarnings.map((item) => `镜头 ${item.index}（${item.title}）：${item.reason}`).join("\n")
          + "\n\n这些镜头会按「生成声音」出片。仍然继续吗？",
        confirmText: "仍然继续",
        cancelText: "先去改",
      });
      if (!proceed) return;
    }
    if (!(await preflight())) return;
    lastQueuedPromptId = "";
    stopRequested = false;
    updateRuntime(runtime, {
      phase: "submitting",
      promptId: "",
      percent: 0,
      shotPercent: 0,
      stage: "queue",
      stagePercent: 0,
      completedShots: {},
      shotIndex: 0,
      label: "正在提交到原生队列",
      startedAt: new Date().toISOString(),
      startedAtMs: Date.now(),
      shotStartedAtMs: 0,
      plan: buildRunPlan(),
    });
    save();
    try {
      const accepted = await app.queuePrompt();
      if (accepted === false) {
        updateRuntime(runtime, { phase: "failed", label: "未进入队列，请查看节点错误", percent: 0, promptId: "" });
        return;
      }
      // 提交成功就立刻认领这一轮的 prompt_id：
      // 之后所有事件都按它严格归属，别轮的收尾事件不会再把状态带偏。
      if (lastQueuedPromptId) updateRuntime(runtime, { promptId: lastQueuedPromptId });
      // 提交过程中用户点了「停止生成」：prompt_id 一到手就中断它。
      if (stopRequested && lastQueuedPromptId) {
        stopRequested = false;
        try {
          if (typeof api.deleteItem === "function") {
            await api.deleteItem("queue", lastQueuedPromptId);
          }
          if (typeof api.interrupt === "function") {
            await api.interrupt(lastQueuedPromptId);
          }
        } catch (error) {
          console.warn("[H3SD] 中断生成失败", error);
        }
        updateRuntime(runtime, { phase: "stopped", label: "生成已停止", percent: completedPercent(runtime), promptId: "" });
        return;
      }
      if (runtime.phase === "submitting") {
        updateRuntime(runtime, { phase: "queued", label: "已进入队列，等待执行", percent: 0, stage: "queue", stagePercent: 0 });
      }
    } catch (error) {
      updateRuntime(runtime, { phase: "failed", label: "任务提交失败", percent: 0, promptId: "" });
      await alertDialog({ title: "任务提交失败", message: `任务提交失败：${error?.message ?? error}` });
    }
  });
  const syncRuntime = (current) => {
    // 两条进度：①本镜（当前正在生成的那一镜，按链路阶段）②所有分镜的总进度（按完成镜数）。
    const stage = SHOT_STAGES[current.stage] ?? SHOT_STAGES.queue;
    const shotNumber = current.shotIndex ? String(current.shotIndex).padStart(2, "0") : "--";
    const running = runtimeIsActive(current);
    // 标签只写阶段名，百分比由进度条右端那一格单独显示（不再重复两遍）。
    // **空闲时不显示「正在排队」**：那一行只在真正排队时才有意义。
    // 但也不能一律写「待命」：一轮跑完却写着「待命」，
    // 分不清到底是成了、炸了还是被人停了——这里如实说（用户反馈：停在 85% 像卡住）。
    const idleText = current.phase === "done" ? "生成完成"
      : current.phase === "failed" ? "生成失败"
      : current.phase === "stopped" ? "已停止"
      : "待命";
    // 二采阶段的标签由后端事件给出（如「正在放大潜在空间」「正在二采精修」），
    // 直接显示 runtime.label；其余阶段沿用 SHOT_STAGES 的固定文案。
    const stageText = running
      ? (SECOND_PASS_EVENT_STAGES.has(current.stage) && current.label ? current.label : stage.label)
      : idleText;
    // 失败/中断时把本镜那条标红。
    const failed = current.phase === "failed" || current.phase === "stopped";
    renderProgressBar(
      footerProgressShot,
      `镜头 ${shotNumber} · ${stageText}`,
      Number(current.stagePercent || current.shotPercent || 0),
      running,
      failed,
    );
    // 总进度：完成数只统计**本次计划内**的镜头。
    // 之前直接数 completedShots 的键，而那个字典会累积上一轮的镜号，
    // 于是「只有 1 镜」时会显示成「全部 1 镜 · 2/1」（用户反馈的第三条）。
    const plannedList = parseRunPlan(state);
    const planned = plannedList.length;
    const completed = current.completedShots ?? {};
    // 「待命」＝这一轮还没跑过：此时 completedShots 里是**上一轮**留下的，
    // 拿它当本轮进度就会凭空显示成「1/1」。跑过一轮之后（phase 不是 idle）
    // 才让这个计数留下来。
    const done = current.phase === "idle"
      ? 0
      : plannedList.filter((index) => completed[index]).length;
    renderProgressBar(
      footerProgressAll,
      `全部 ${planned} 镜 · ${done}/${planned}`,
      Number(current.percent || 0),
      running,
    );
    // 运行中＝按钮变成「停止生成」（红色、可点）；空闲＝「开始生成」（黄色）。
    const active = running;
    runButton.classList.toggle("stop", active);
    // 冲突时不允许开始生成（前端这一道；后端 resolve_control_desk_plan 还有一道）。
    const blocking = continuityConflicts(state).filter((item) =>
      parseRunPlan(state).includes(item.index));
    runButton.disabled = current.phase === "stopping" || blocking.length > 0;
    runButton.title = active
      ? `${current.label || "正在生成"}｜点一下可以停止这一轮`
      : blocking.length > 0
        ? `有 ${blocking.length} 处镜头模式与衔接方式冲突，请先改掉再生成`
        : "按当前参数生成选中的镜头";
    runButton.textContent = active
      ? current.phase === "stopping"
        ? "停止中…"
        : "停止生成"
      : ["done", "failed", "stopped"].includes(current.phase)
        ? "再次生成"
        : "开始生成";
    renderTimers(current);
    // 计时器只在运行态存在：离开活跃态就停掉，别让定时器一直跑。
    if (active && !timerHandle) {
      timerHandle = window.setInterval(() => renderTimers(runtime), 500);
    } else if (!active && timerHandle) {
      window.clearInterval(timerHandle);
      timerHandle = null;
    }
  };
  removeRuntimeListener = subscribeRuntime(runtime, syncRuntime);
  syncRuntime(runtime);

  const plan = parseRunPlan(state);
  footerPlanCount = el("b", "", String(plan.length));
  footerPlanTotal = el("b", "", String(state.shots.length));
  const planText = el("span", "");
  planText.append("本次生成 ", footerPlanCount, " / ", footerPlanTotal, " 个镜头");
  footerInfo.append(planText, el("span", "", "输出：视频 / 画面 / 声音 / 报告"));
  footer.append(footerInfo, footerProgressStack, footerTimers, runButton);

  /**
   * 把「本次生成几个镜头」同步到所有会显示它的地方。
   *
   * 以前底栏的这个数字只在打开工作台时算一次：勾选多个镜头后再看右下角，
   * 仍然写着 1 个镜头（用户实测反馈第 10 条）。
   */
  function updatePlanSummary() {
    const planned = parseRunPlan(state);
    if (footerPlanCount) footerPlanCount.textContent = String(planned.length);
    if (footerPlanTotal) footerPlanTotal.textContent = String(state.shots.length);
    trackNote.textContent = `共 ${state.shots.length} 镜｜本次生成 ${planned.length} 镜`;
    if (meterNote) {
      const current = shot();
      const effective = current?.production?.duration_seconds ?? state.globals.duration_seconds;
      meterNote.textContent = `${current ? modeLabel(current.mode) : ""}｜${state.globals.aspect_ratio}｜${effectiveStepsLabel(state, current)}｜本次生成 ${planned.length} 个镜头`;
    }
  }

  /* --------------------------- 组装 --------------------------- */
  const stage = el("section", "h3sd-stage");
  stage.append(assetsPanel, editor, inspector);
  page.append(topbar, track, stage, footer);
  page.addEventListener("pointerdown", (event) => event.stopPropagation());
  document.body.appendChild(page);
  page.focus();

  renderTrack();
  renderEditor();
  renderAssets();
  renderInspector();

  node.__h3sdShotDeskRenderResults = () => {
    const current = shot();
    if (current) renderResults(inspectorBody.querySelector(".h3sd-results"));
  };
}

/* ------------------------------------------------------------------------ */
/* 节点挂载                                                                  */
/* ------------------------------------------------------------------------ */
function collectOutputVideos(message) {
  const roots = [message, message?.output, message?.ui];
  for (const root of roots) {
    // h3sd_videos：后端把成片信息换了个键传出来（画布才不会渲染循环播放的预览）。
    const list = root?.video || root?.videos || root?.images || root?.h3sd_videos;
    if (!Array.isArray(list)) continue;
    const items = list
      .map((item) => ({
        filename: String(item?.filename || item?.name || ""),
        subfolder: String(item?.subfolder || "").replaceAll("\\", "/"),
        type: String(item?.type || "output"),
      }))
      .filter((item) => item.filename && /\.(?:mp4|webm|mov|mkv)$/i.test(item.filename));
    if (items.length) return items;
  }
  return [];
}

/**
 * 从展开子图的节点 id 里解析镜号。
 *
 * 我们建图时把每个镜头的节点都命名为 ``shot3_generator`` 这种形式
 * （见 ``control_desk_graph.py``），ComfyUI 展开后仍保留这个 id，
 * 所以 ``executed`` / ``progress_state`` 事件里都能直接看出是第几镜。
 */
function shotIndexFromNodeId(nodeId) {
  const match = /shot(\d+)_/i.exec(String(nodeId || ""));
  return match ? Number(match[1]) : 0;
}

/** 从成片文件名里解析镜号：``..._SH0003_5.0s_4step_00002_.mp4`` → 3。 */
function shotIndexFromFilename(filename) {
  const match = /SH(\d+)/i.exec(String(filename || ""));
  return match ? Number(match[1]) : 0;
}

/**
 * 成片记录的时间戳（毫秒）。
 *
 * 服务端给的 ``timestamp`` 是秒；ISO 字符串按 UTC 解析；
 * 两者都取不到时按「刚刚」算——事件回填的记录一定是这一轮刚出的。
 */
function outputStamp(token) {
  const value = Number(token);
  if (Number.isFinite(value) && value > 0) return value < 1e11 ? value * 1000 : value;
  const parsed = Date.parse(String(token || ""));
  if (Number.isFinite(parsed)) return parsed;
  return Date.now();
}

/**
 * 清掉各镜的成片记录。
 *
 * 切换项目时必须清：上一部片子的 ``last_output`` 还挂在镜头上，
 * 面板上就会继续显示别的项目的成片（用户实测反馈第 3 条）。
 *
 * @param {object} state 总控台状态
 * @returns {number} 清掉了几条成片记录
 */
function clearShotOutputs(state) {
  let cleared = 0;
  for (const shot of state?.shots ?? []) {
    if (shot.last_output) {
      shot.last_output = null;
      cleared += 1;
    }
    // 成片完成会把状态置成 done；清掉记录后要还原成待生成。
    if (shot.status === "done") shot.status = "pending";
  }
  return cleared;
}

/**
 * 把一条成片信息写进对应分镜的「本镜成片」记录。
 *
 * 以前这里写的是**当前聚焦镜**，多镜批量时每条记录都互相覆盖，
 * 于是面板上常常停着第一次生成的那部片子。现在按镜号写，谁的片子归谁。
 *
 * 另外还按时间戳排了序：服务端默认按时间**倒序**返回记录，
 * 顺序没理顺的话，最早那条会最后写进去，界面就停在第一次生成的影片上；
 * 所以旧记录一律不许盖掉新记录。
 *
 * 最后还按**项目**归属做一道保险：别的项目的成片记录一律拒收，
 * 免得切项目时旧项目的片子盖到新项目头上。
 *
 * @param {object} state  总控台状态
 * @param {object} item   成片信息（filename / subfolder / type / project）
 * @param {number} shotIndex 镜号（0＝解析不出来）
 * @param {string} token 缓存破坏标记（同一份记录重复拉取时不会变）
 * @returns {boolean} 是否真的改了记录
 */
function applyOutputRecord(state, item, shotIndex, token = "") {
  const index = Number(shotIndex) || 0;
  if (!index) return false;
  const target = state?.shots?.[index - 1];
  if (!target) return false;
  const currentProject = String(state?.project?.name ?? "");
  const recordProject = String(item?.project ?? "").trim();
  // 当前项目未命名时，任何成片记录都没有归属，一律不收
  // （否则别的项目的片子会挂到这个镜头上）。
  if (!currentProject) return false;
  if (recordProject && currentProject && recordProject !== currentProject) return false;
  const filename = String(item?.filename || "");
  if (!filename) return false;
  const url = outputViewUrl({ filename, subfolder: item?.subfolder, type: item?.type });
  if (!url) return false;
  const stamp = outputStamp(token);
  if (target.last_output?.stamped && stamp < Number(target.last_output.stamped)) return false;
  const next = {
    filename,
    path: item?.subfolder ? `${item.subfolder}/${filename}` : filename,
    subfolder: String(item?.subfolder || ""),
    type: String(item?.type || "output"),
    url: token ? `${url}${url.includes("?") ? "&" : "?"}t=${encodeURIComponent(token)}` : url,
    at: new Date().toISOString(),
    stamped: stamp,
    project: currentProject,
  };
  if (target.last_output?.filename === next.filename && target.last_output?.url === next.url) return false;
  target.last_output = next;
  target.status = "done";
  return true;
}

function attachControlDesk(node) {
  const widget = node.widgets?.find((item) => item.name === "ui_state");
  const state = mergeState(widget?.value);
  // 成片库索引缓存：中栏「续镜基准」下拉的候选来源（由工作台重扫时写入）。
  node.__h3sdOutputTakes = Array.isArray(node.__h3sdOutputTakes) ? node.__h3sdOutputTakes : [];
  if (widget) {
    widget.computeSize = () => [0, -4];
    widget.hidden = true;
  }
  let launcher = null;
  let launcherWidget = null;
  let entry = null;
  let sizeFrame = 0;
  function enforceSize() {
    // 只在确实不一致时改尺寸，并合并到下一帧：
    // setSize 会触发 onResize → 再 setSize，来回改尺寸本身就是一种抖动。
    if (sizeFrame) return;
    sizeFrame = window.requestAnimationFrame(() => {
      sizeFrame = 0;
      const width = Number(node.size?.[0] || 0);
      const height = Number(node.size?.[1] || 0);
      // 尺寸是锁死的：拖了也拉回锁定值，免得卡片被节点裁切或戳出边框。
      if (Math.abs(width - ENTRY_SIZE[0]) > 1 || Math.abs(height - ENTRY_SIZE[1]) > 1) {
        node.setSize?.(ENTRY_SIZE);
      }
      // 卡片宽度也重新写死：任何一次测量都不许把它带偏。
      lockCardSize();
    });
  };

  /**
   * 把卡片的像素宽高写死。
   *
   * 盒子宽度 = 节点宽度 - 两侧留白（ComfyUI 的 widget margin），
   * 卡片必须与它严格一致：盒子按卡片量、卡片按盒子撑会形成反馈环。
   */
  function lockCardSize() {
    if (!launcher) return;
    const margin = Number(launcherWidget?.margin ?? ENTRY_WIDGET_MARGIN) || 0;
    const width = `${ENTRY_SIZE[0] - margin * 2}px`;
    const height = `${ENTRY_HEIGHT}px`;
    if (launcher.style.width !== width) launcher.style.width = width;
    if (launcher.style.height !== height) launcher.style.height = height;
  }
  const clearNativePreview = () => {
    node.hideOutputImages = true;
    node.imgs = null;
    node.animatedImages = null;
    node.preview = null;
  };
  // 入口卡只建一次，之后只就地更新内容。
  // 以前每次刷新都 replaceWith，节点下方那块视频预览会被反复拆装，
  // 缩略图就会不停抖动（用户实测反馈第 4 条）。
  const refreshEntry = () => {
    entry?.update(state);
    enforceSize();
  };

  /**
   * ComfyUI 每执行完一个导出节点就发一次 executed。
   *
   * 展开子图的节点 id 形如 ``<前缀>.shot3_quality_master_exporter``，
   * 从里面就能直接读出镜号：**谁出的片就记到谁头上**，
   * 不再像以前那样一律写到「当前聚焦镜」，多镜批量时互相覆盖。
   */
  const onExecutedEvent = (event) => {
    const detail = event?.detail ?? {};
    const displayId = String(detail.display_node || "");
    if (displayId && displayId !== String(node.id)) return;
    const shotIndex = shotIndexFromNodeId(detail.node);
    if (!shotIndex) return;
    const generated = collectOutputVideos(detail.output);
    if (!generated.length) return;
    // 出片＝这一镜走完了链路（落盘阶段），总进度跟着动。
    markShotCompleted(node, shotIndex);
    if (applyOutputRecord(state, generated[0], shotIndex)) {
      setWidget(node, state);
      node.__h3sdShotDeskRenderResults?.();
      refreshEntry();
      if (node._h3sdShotDeskLed) node._h3sdShotDeskLed.textContent = "成片可播放";
    }
  };
  api.addEventListener("executed", onExecutedEvent);

  /**
   * 向服务端要「这一轮真正落盘了哪些成片」，按镜号回填。
   *
   * 这是「本镜成片」最可靠的来源：缓存命中时 ComfyUI 不会发 executed，
   * 多镜批量时 executed 又会互相覆盖，而服务端自己的账本不会。
   */
  const pullOutputRecords = async (since, project = "") => {
    try {
      const query = new URLSearchParams();
      if (since) query.set("since", String(since));
      if (project) query.set("project", String(project));
      const response = await api.fetchApi(`/h3sd/outputs/recent?${query.toString()}`);
      const payload = await response.json();
      if (!response.ok || payload?.ok === false) return false;
      let touched = false;
      // 服务端按时间倒序返回，这里按时间正序回填：最后写进去的才是最新的一条。
      const records = [...(payload.records ?? [])].sort(
        (a, b) => outputStamp(a?.timestamp ?? a?.at) - outputStamp(b?.timestamp ?? b?.at),
      );
      // 「续镜基准」的候选不从这里取：账本会留着已删掉的 Take，
      // 候选一律用磁盘扫描结果（工作台重扫时写进 __h3sdOutputTakes）。
      for (const record of records) {
        const index = Number(record.shot_index) || shotIndexFromFilename(record.filename);
        const applied = applyOutputRecord(
          state,
          {
            filename: record.filename,
            subfolder: record.subfolder,
            type: record.type,
            // 服务端已按项目过滤，这里再透传一次，双保险。
            project: record.project ?? "",
          },
          index,
          String(record.timestamp ?? record.at ?? ""),
        );
        if (applied) touched = true;
      markShotCompleted(node, index);
      }
      if (touched) {
        setWidget(node, state);
        node.__h3sdShotDeskRenderResults?.();
        refreshEntry();
        node.__h3sdRenderInspector?.();
        // 新成片已经落盘：重扫一次成片库，让「续镜基准」立刻能选到它。
        void node.__h3sdReloadTakes?.(String(state.project?.name ?? ""), { rebuild: true });
      }
      return touched;
    } catch (error) {
      return false;
    }
  };
  // 工作台在 attachControlDesk 之外（openWorkbench），切项目时要用它重拉账本，
  // 所以挂到节点上供那边调用。
  node.__h3sdPullOutputRecords = pullOutputRecords;

  entry = createEntry(node, state, () => openWorkbench(node, state, refreshEntry));
  launcher = entry.root;
  launcherWidget = node.addDOMWidget?.("h3sd_control_desk", "control_desk", launcher, { serialize: false, hideOnZoom: false });
  if (launcherWidget) {
    // 盒子要比卡片高一截：前端给 DOM widget 的盒子比 computeSize 少一段留白，
    // 盒子不够高，卡片底部就会溢出到节点边框外面（用户反馈：卡片戳出节点）。
    // 节点尺寸是锁死的，盒子宽度直接按锁定值算。
    launcherWidget.computeSize = () => [ENTRY_SIZE[0] - 24, ENTRY_HEIGHT + ENTRY_WIDGET_INSET];
  }
  // 卡片尺寸按真实留白写死（先按默认值写一遍，挂上 widget 后再校准）。
  lockCardSize();
  // 节点本身也不许被拖角改大小：这是「锁死大小」的第一道闸。
  node.resizable = false;
  // 第二道闸：无论前端怎么算节点尺寸，算出来永远是锁定值。
  const originalComputeSize = node.computeSize?.bind(node);
  node.computeSize = (out) => {
    originalComputeSize?.(out);
    const locked = [ENTRY_SIZE[0], ENTRY_SIZE[1]];
    // 有人把结果写进传入的数组时也要同步写回去。
    if (Array.isArray(out)) {
      out[0] = locked[0];
      out[1] = locked[1];
    }
    return locked;
  };
  installRuntimeTracking(node, refreshEntry, (runtime) => {
    pullOutputRecords(runtime?.startedAt || "", String(state.project?.name || ""));
  });
  // 先按当前项目把「本镜成片」对齐到服务端账本：
  // 面板要显示的是这个项目里最近落盘的那部片子，而不是上一次的残留（用户反馈第 1 条）。
  pullOutputRecords("", String(state.project?.name || ""));
  clearNativePreview();
  refreshEntry();

  const oldExecuted = node.onExecuted;
  node.onExecuted = function (message) {
    const result = oldExecuted?.apply(this, arguments);
    const generated = collectOutputVideos(message);
    if (generated.length) {
      // 事件里拿不到节点 id 时，从文件名里的 SH0003 解析镜号；解析不出才回退到聚焦镜。
      const index = shotIndexFromFilename(generated[0].filename)
        || Math.min(Math.max(1, Number(state.ui.focus_index) || 1), state.shots.length);
      markShotCompleted(node, index);
      if (applyOutputRecord(state, generated[0], index)) {
        setWidget(node, state);
        node.__h3sdShotDeskRenderResults?.();
        refreshEntry();
        if (node._h3sdShotDeskLed) node._h3sdShotDeskLed.textContent = "成片可播放";
      }
    }
    clearNativePreview();
    window.setTimeout(clearNativePreview, 0);
    window.setTimeout(clearNativePreview, 200);
    window.setTimeout(refreshEntry, 220);
    return result;
  };

  const oldRemoved = node.onRemoved;
  node.onRemoved = function () {
    api.removeEventListener("executed", onExecutedEvent);
    return oldRemoved?.apply(this, arguments);
  };

  const oldResize = node.onResize;
  node.onResize = function () {
    const result = oldResize?.apply(this, arguments);
    window.setTimeout(enforceSize, 0);
    return result;
  };
  node.onDblClick = function () {
    openWorkbench(node, state, refreshEntry);
    return true;
  };
}

injectDeskStyles();
installPromptIdProbe();
// 品牌元信息（目录名、版本号）启动时取一次：取不到就用兜底常量，界面不会崩。
loadProductMeta();
app.registerExtension({
  name: "H3-ShotDirector",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    // 新节点与改名前的 legacy 别名节点都要挂上入口卡。
    if (nodeData?.name !== TARGET_NODE && !LEGACY_TARGET_NODES.includes(nodeData?.name)) return;
    const previous = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const result = previous?.apply(this, arguments);
      window.setTimeout(() => attachControlDesk(this), 0);
      return result;
    };
  },
});
