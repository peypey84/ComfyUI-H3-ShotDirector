/* ShotDirector / H3镜导台 · 公共层
 *
 * 这里只放「多个前端模块都要用」的东西：DOM 小工具、总控台状态模型、
 * @素材联动规则、HTTP 客户端和统一样式。
 */

import { api } from "../../scripts/api.js";

export const TARGET_NODE = "H3-ShotDirector";
/** 改名前的公开节点 node_id：旧画布仍靠它认节点（服务端有同名 legacy 别名节点兜底）。 */
export const LEGACY_TARGET_NODES = ["H3ShotDesk"];
/**
 * 状态 schema（**前端自己的**标记，后端会校验这个字段）。
 *
 * 启动后会用 /h3sd/meta 返回的 ui_schema 覆盖它，但兜底值永远留着：
 * 换了前缀之后，旧工作流里的 schema 字面量还得认，否则整个项目会被当成
 * 「不认识的状态」而被清空（见 mergeState 的 acceptedStateSchemas）。
 */
export let UI_SCHEMA = "h3-shot-director/control-desk-v2.0";
/** 兜底的状态 schema：无论 meta 给出什么值，这一条永远可读。 */
export const STATE_SCHEMA_FALLBACK = "h3-shot-director/control-desk-v2.0";
export const LEGACY_UI_SCHEMAS = ["h3-shot-desk/control-desk-v1.0", "ltoj-manga/control-desk-v1.0"];
/**
 * 同代改名前的 schema 字面量：结构与当前 v2 完全一样，只是前缀换了。
 * 这类状态不能进 migrateLegacyState（那是 v1 迁移器，会把镜头与素材抹平），
 * 所以只认新的 schema 字段，其余数据一字不动。
 */
export const LEGACY_RENAMED_UI_SCHEMAS = ["h3-shot-desk/control-desk-v2.0"];
export let PRODUCT_VERSION = "5.0";
/**
 * 发行版本（交付目录这一层）。与上面的产品版本是两条线：
 * 产品版本＝状态格式第几代；发行版本＝这一包代码是哪一版。
 * 服务端 meta 给了就以它为准。
 */
export let RELEASE_VERSION = "0.91";
export const STYLE_ID = "h3sd-style";
/** 问号提示图标的样式块 id。 */
export const HINT_STYLE_ID = "h3sd-hint-style";
/** 英文名（显示层）。 */
export let PRODUCT_NAME = "ShotDirector";
/** 中文名（显示层）。 */
export let PRODUCT_NAME_CN = "H3镜导台";
/** 本项目在 input/output 里的专属目录名。 */
export let PROJECT_DIRNAME = "H3ShotDirector";
/** 历史写法：没起名字的项目曾经就叫这个。现在一律当成「未命名」。 */
export const LEGACY_UNNAMED_PROJECT = "未命名项目";
/** 未命名项目在界面上显示的名字。 */
export const PENDING_PROJECT_LABEL = "待命名项目";
/**
 * 节点尺寸：锁定值。
 *
 * 高度不是随便定的：入口卡片高 286px，DOM widget 的盒子比 computeSize 少 16px 留白，
 * 再加上节点标题栏，412 刚好把整张卡片完整装在节点框里——
 * 之前锁的是 330，卡片底部（待命/进度条那一行）会戳出节点边框。
 */
export const ENTRY_SIZE = [520, 412];
/** 入口卡片本身的高度（与作者原版一致，卡片不会被节点裁切）。 */
export const ENTRY_HEIGHT = 286;
/**
 * DOM widget 的盒子会比 computeSize 给的高度少这么多像素：
 * 前端在 widget 上下留了一点边距，盒子不够高的话卡片就会溢出到节点外面。
 */
export const ENTRY_WIDGET_INSET = 16;
/**
 * DOM widget 盒子两侧的留白（ComfyUI 的默认值）。
 *
 * 盒子宽度 = 节点宽度 - 两侧留白。入口卡片必须用这个**固定像素宽**，
 * 不能用百分比：盒子宽度是按节点尺寸算出来的，卡片再用百分比去撑盒子，
 * 两者就互相依赖成反馈环——点一下时盒子量到一个收缩值，卡片再也回不去。
 */
export const ENTRY_WIDGET_MARGIN = 10;
export const OUTPUT_HISTORY_LIMIT = 8;

/* ------------------------------------------------------------------------ */
/* 品牌元信息（启动时从 /h3sd/meta 取）                                       */
/* ------------------------------------------------------------------------ */

/**
 * 服务端报告的品牌元信息。
 *
 * 目录名、版本号以前是前端写死的：换个目录名就得改前端，改漏一处界面就会
 * 指错地方。现在统一从 ``GET /h3sd/meta`` 取，取不到就用上面的兜底常量，
 * 界面不会因此崩掉。
 */
export const PRODUCT_META = {
  schema: "",
  product_name: PRODUCT_NAME,
  product_name_cn: PRODUCT_NAME_CN,
  product_version: PRODUCT_VERSION,
  release_version: RELEASE_VERSION,
  output_root: PROJECT_DIRNAME,
  import_subdir: PROJECT_DIRNAME,
  user_dirname: PROJECT_DIRNAME,
  node_prefix: "ShotDirector_",
  ui_schema: UI_SCHEMA,
  usage_buckets: ["character", "background"],
  usage_bucket_labels: { character: "参考人物", background: "参考背景" },
  audio_modes: ["generate", "source", "mute"],
  audio_mode_labels: { generate: "生成声音", source: "使用原声", mute: "静音" },
  continuity_modes: ["独立分镜", "多参续镜", "首帧续镜", "尾帧续镜", "高级多参续镜"],
  context_frame_choices: [5, 22, 39, 56],
  context_modes: ["guide", "continue"],
  context_mode_labels: { guide: "引导", continue: "引导+重绘" },
  reference_limits: { images: 9, videos: 3, audios: 3 },
  take_pattern: "SH{shot:04d}_Take{take}_{seconds}s_{steps}step",
};

/**
 * 把服务端报告的元信息套到前端常量上。
 *
 * ``meta.ui_schema`` 是**状态 schema**：前端用它覆盖兜底常量，写出来的项目
 * 状态才能被后端认。前缀对不上时**不覆盖**——那说明后端换了一套不兼容的
 * 状态格式，硬套会把旧项目当成不认识的状态清空。
 * 旧工作流里的 schema 字面量由 ``acceptedStateSchemas`` 兜底（见
 * ``STATE_SCHEMA_FALLBACK``）。
 *
 * @param {object} meta /h3sd/meta 的返回
 * @returns {boolean} 是否真的套上了
 */
export function applyProductMeta(meta) {
  if (!meta || typeof meta !== "object") return false;
  if (meta.product_name) PRODUCT_NAME = String(meta.product_name);
  if (meta.product_name_cn) PRODUCT_NAME_CN = String(meta.product_name_cn);
  if (meta.product_version) PRODUCT_VERSION = String(meta.product_version);
  if (meta.release_version) RELEASE_VERSION = String(meta.release_version);
  if (meta.output_root) PROJECT_DIRNAME = String(meta.output_root);
  if (meta.import_subdir) PRODUCT_META.import_subdir = String(meta.import_subdir);
  if (meta.user_dirname) PRODUCT_META.user_dirname = String(meta.user_dirname);
  if (meta.node_prefix) PRODUCT_META.node_prefix = String(meta.node_prefix);
  if (meta.ui_schema) {
    const next = String(meta.ui_schema);
    if (next.startsWith("h3-shot-director/")) UI_SCHEMA = next;
    PRODUCT_META.ui_schema = next;
  }
  PRODUCT_META.product_name = PRODUCT_NAME;
  PRODUCT_META.product_name_cn = PRODUCT_NAME_CN;
  PRODUCT_META.product_version = PRODUCT_VERSION;
  PRODUCT_META.release_version = RELEASE_VERSION;
  PRODUCT_META.output_root = PROJECT_DIRNAME;
  return true;
}

/**
 * 启动时取一次品牌元信息。
 *
 * 取不到不算错误：兜底常量已经把界面撑起来了。
 *
 * @returns {Promise<object|null>} 服务端返回的元信息（取不到为 null）
 */
export async function loadProductMeta() {
  try {
    const payload = await h3sdGet("/h3sd/meta");
    applyProductMeta(payload);
    return payload;
  } catch {
    return null;
  }
}

/**
 * 当前这套状态 schema 能读哪些字面量。
 *
 * 除了当前的 schema 与兜底 schema，同代改过名的那些也照样能读。
 *
 * @returns {string[]} 可接受的 schema 字面量
 */
export function acceptedStateSchemas() {
  return [...new Set([UI_SCHEMA, STATE_SCHEMA_FALLBACK, ...LEGACY_RENAMED_UI_SCHEMAS])];
}

export const MODES = [
  ["T2VA", "文生"],
  ["I2VA", "首帧"],
  ["FL2VA", "首尾帧"],
  ["L2VA", "尾帧"],
  ["Ref2VA", "多参"],
];
/* 生成路线（历史字段）。界面上的「生成路线」菜单已删除：
   现在的路线由用户手动选的「Turbo 加速权重」自动推导。 */
export const MODEL_PROFILES = [
  ["standard", "H3 标准模型（INT8 ConvRot）"],
  ["fl2va_turbo_8", "H3 FL2VA 8步 Turbo（文生/首帧/首尾帧/尾帧）"],
  ["ref2va_turbo_4", "H3 Ref2VA 4步 Turbo（多参专用）"],
];

/* 各生成路线支持的镜头模式。与后端 control_desk_state.MODEL_PROFILE_MODES 保持一致。 */
export const ROUTE_MODES = {
  standard: ["T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"],
  fl2va_turbo_8: ["T2VA", "I2VA", "FL2VA", "L2VA"],
  ref2va_turbo_4: ["Ref2VA"],
};

/* Turbo 路线的固定步数（历史字段）。现在按 Turbo 权重文件名自动推导。 */
export const ROUTE_STEPS = {
  standard: 0,
  fl2va_turbo_8: 8,
  ref2va_turbo_4: 4,
};

export function routeSupportsMode(route, mode) {
  return (ROUTE_MODES[route] ?? ROUTE_MODES.standard).includes(String(mode));
}

/**
 * Turbo 权重文件名的步数上限。
 *
 * `minimax_h3_ref2v_turbo_4step_...` → 4，`..._turbo_8step_...` → 8；
 * 不是 Turbo 权重（或看不出步数）时返回 0。
 */
export function turboStepCap(loraName) {
  const match = /(\d+)\s*step/i.exec(String(loraName || ""));
  return match ? Number(match[1]) : 0;
}

/** Turbo 权重属于哪个模式家族：ref2va / fl2va / 空。 */
export function turboFamily(loraName) {
  const name = String(loraName || "").toLowerCase();
  if (name.includes("ref2v")) return "ref2va";
  if (name.includes("fl2v")) return "fl2va";
  return "";
}

/**
 * 所选 Turbo 权重支持哪些镜头模式。
 *
 * 不挂权重（留空）时五种模式都支持，按参数步数跑。
 */
export function allowedModesForLora(loraName) {
  const family = turboFamily(loraName);
  if (family === "ref2va") return ["Ref2VA"];
  if (family === "fl2va") return ["T2VA", "I2VA", "FL2VA", "L2VA"];
  return MODES.map(([code]) => code);
}

/** 所选 Turbo 权重是否支持这个模式。 */
export function loraSupportsMode(loraName, mode) {
  return allowedModesForLora(loraName).includes(String(mode));
}

/**
 * 实际会跑的步数。
 *
 * 参数步数取「本镜覆盖 → 全局」；选了 Turbo 权重时，参数步数超过权重上限
 * 就按上限跑（不报错）；没选权重就完全按参数走。
 */
export function effectiveSteps(state, shot) {
  const target = shot ?? state?.shots?.find((item) => item.id === state?.ui?.active_shot) ?? state?.shots?.[0];
  const base = Number(target?.production?.steps ?? state?.globals?.steps ?? 12);
  const cap = turboStepCap(turboLoraForShot(state, target));
  if (cap > 0) return Math.min(base, cap);
  return base;
}

/**
 * 这一镜实际会挂的 Turbo 权重。
 *
 * Turbo 权重按家族拆成两个下拉：多参（Ref2VA）拿 ref2va 家族，
 * 其余四种模式拿 fl2va 家族。镜头因此只可能拿到自己家族的权重。
 */
export function turboLoraForShot(state, shot) {
  const target = shot ?? state?.shots?.find((item) => item.id === state?.ui?.active_shot) ?? state?.shots?.[0];
  const files = state?.globals?.model_files ?? {};
  const mode = String(target?.mode ?? state?.globals?.mode ?? "Ref2VA");
  return mode === "Ref2VA" ? String(files.lora_ref2va ?? "") : String(files.lora_fl2va ?? "");
}

/** 步数摘要文案，例如「12步」/「4步·Turbo」。 */
export function effectiveStepsLabel(state, shot) {
  const steps = effectiveSteps(state, shot);
  const cap = turboStepCap(turboLoraForShot(state, shot));
  return cap > 0 ? `${steps}步·Turbo` : `${steps}步`;
}
export const IMAGE_ROLES = ["主角身份", "配角/对手", "场景环境", "服装造型", "关键道具", "表情状态", "画风材质", "光影色调", "分镜图/N宫格"];
export const VIDEO_ROLES = ["动作与节奏", "运镜与剪辑", "人物动作"];
export const AUDIO_ROLES = ["主角声线", "配角/对手声线", "旁白/第三角色声线"];

/* 参考素材的三选项用途。不再按位置自动派用途：用途由用户显式标注，
   没有标注的素材只占一个编号（<Picture N> / <Audio N>），不产生任何用途句。 */
/* 参考素材的用途桶。
 *
 * 「参考背景声」这一档已经下线：音频素材仍然可以当普通参考素材参与生成，
 * 只是不再产生「环境声参考声明」这一句用途句。
 * 旧状态里的 ambient 桶在解析时被忽略（内容清空），不会报错。
 */
export const USAGE_BUCKETS = [
  ["character", "参考人物", "image"],
  ["background", "参考背景", "image"],
];
export const USAGE_BUCKET_LABELS = {
  character: "参考人物",
  background: "参考背景",
};
export const USAGE_BUCKET_KINDS = {
  character: ["image"],
  background: ["image"],
};
/** 主体参考素材的三档用途（「仅作参考」＝只占编号，不产生任何用途句）。 */
export const USAGE_ROLE_OPTIONS = [
  ["character", "参考人物"],
  ["background", "参考背景"],
  ["none", "仅作参考"],
];
/** 「仅作参考」的内部值：不属于任何一个用途桶。 */
export const USAGE_ROLE_NONE = "none";

export const ASPECTS = ["16:9 横屏", "9:16 竖屏", "1:1 方形", "4:3 横屏", "3:4 竖屏"];
/* 与后端 control_desk_state.RESOLUTIONS 保持一致。768p 是 H3 的原生画布。 */
export const RESOLUTIONS = ["360p", "480p", "512p", "720p", "768p（原生分辨率）", "1080p"];
export const STEPS = [8, 10, 12, 15, 20];
export const SCHEDULERS = ["官方基准（推荐先测）", "多参考强化（推荐成片）", "稳定对照"];
/**
 * 一镜结束后的卸载策略（与后端 control_desk_state.UNLOAD_BETWEEN_SHOTS 一致）。
 * - 自动（模式家族变化时）：只有下一镜要换权重家族时才卸载（默认）；
 * - 每镜都卸载：每镜结束都卸载并清空显存；
 * - 不卸载：保持旧行为。
 */
export const UNLOAD_BETWEEN_SHOTS = ["自动（模式家族变化时）", "每镜都卸载", "不卸载"];
export const GPU_PROFILES = [
  "自动检测GPU",
  "RTX 4090D 48GB",
  "RTX 4090 48GB",
  "RTX 5090D 32GB",
  "RTX 5090 32GB",
  "RTX Pro 6000D 84GB",
  "RTX 4070 SUPER 12GB",
  "RTX 4070 12GB",
];
export const ACCELERATIONS = ["自动（推荐）", "启用", "禁止"];
/* 可手动点名的模型文件：主模型按家族分两个，其余是三个共用核心，
   Turbo 加速权重也按家族分两个。与后端 control_desk_models.MODEL_COMPONENTS 对齐。 */
export const MODEL_COMPONENT_FIELDS = [
  ["main_ref2va", "多参主模型（Ref2VA）"],
  ["main_fl2va", "主模型（文生/首帧/首尾帧/尾帧）"],
  ["language", "语言核心"],
  ["vision", "视觉核心（视频VAE）"],
  ["audio", "声音核心（音频VAE）"],
  ["lora_ref2va", "Turbo 加速权重（多参 ref2va）"],
  ["lora_fl2va", "Turbo 加速权重（文生/首帧/首尾帧/尾帧 fl2va）"],
];
export const REFERENCE_QUALITIES = ["match", "max"];
export const SHOTS = ["自动/未指定", "远景", "全景", "中景", "半身", "近景", "特写", "由远到近", "由近到远"];
export const MOVEMENTS = ["自动/未指定", "固定机位", "缓慢推近", "快速推近", "缓慢拉远", "横向跟拍", "环绕运镜", "摇镜", "俯冲运镜", "升降运镜", "手持跟随", "一镜到底"];
export const SPEEDS = ["自动/未指定", "缓慢", "正常", "快速", "先慢后快", "先快后慢"];
export const MOTIONS = ["自动/未指定", "轻微", "自然", "明显", "强烈"];
export const GRID_ORDERS = ["从左到右、从上到下", "从上到下、从左到右", "自定义顺序（写入自由提示词）"];
export const N_GRIDS = ["不使用N宫格", "2宫格", "3宫格", "4宫格", "6宫格", "9宫格"];

/* 衔接方式。五档，语义在所有镜头模式下统一（与后端
   control_desk_state.CONTINUITY_MODES 同名同值）：
     独立分镜     —— 完全硬切，不承接上一镜的任何东西；
     多参续镜     —— 上一镜尾帧作为额外参考帧（多参模式）；
     首帧续镜     —— 锁定首帧模式，上一镜尾帧作为本镜首帧；
     尾帧续镜     —— 锁定尾帧模式，上一镜尾帧作为本镜尾帧；
     高级多参续镜 —— 段间引导（运动上下文）：音画潜空间钉进本镜。 */
export const CONTINUITY_MODES = [
  "独立分镜",
  "多参续镜",
  "首帧续镜",
  "尾帧续镜",
  "高级多参续镜",
];
/** 段间引导这一档衔接方式的内部名字（界面上叫「高级多参续镜」）。 */
export const SEGMENT_CONTEXT_MODE = "高级多参续镜";
/** 完全硬切这一档。 */
export const INDEPENDENT_CONTINUITY_MODE = "独立分镜";
/** 多参续镜：上一镜尾帧作为额外参考帧。 */
export const MULTI_REF_CONTINUITY_MODE = "多参续镜";
/** 首帧续镜：锁定首帧模式。 */
export const FIRST_FRAME_CONTINUITY_MODE = "首帧续镜";
/** 尾帧续镜：锁定尾帧模式。 */
export const LAST_FRAME_CONTINUITY_MODE = "尾帧续镜";

/* 各衔接方式锁定的镜头模式。空元组＝不锁。
   「多参续镜」只在多参模式下成立；「首帧续镜」锁定首帧；「尾帧续镜」锁定尾帧；
   「高级多参续镜」**与「多参续镜」同规则**：段间引导钉的是上一镜的多参结果，
   所以只锁多参模式；「独立分镜」在所有模式下都成立。 */
export const CONTINUITY_MODE_LOCKS = {
  独立分镜: ["T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"],
  多参续镜: ["Ref2VA"],
  首帧续镜: ["I2VA"],
  尾帧续镜: ["L2VA"],
  高级多参续镜: ["Ref2VA"],
};

/** 需要「上一镜」才能成立的衔接方式：第一个镜头没有上一镜可承接。 */
export const CONTINUITY_NEEDS_PREVIOUS = [
  MULTI_REF_CONTINUITY_MODE,
  FIRST_FRAME_CONTINUITY_MODE,
  LAST_FRAME_CONTINUITY_MODE,
  SEGMENT_CONTEXT_MODE,
];

/** 这一档衔接方式允许哪些镜头模式（不锁＝全部）。 */
export function allowedModesForContinuity(mode) {
  const list = CONTINUITY_MODE_LOCKS[String(mode ?? "")];
  return list && list.length ? [...list] : ["T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA"];
}

/**
 * 这个**镜头模式**下能用哪些衔接方式（锁定表反过来查）。
 *
 * 锁定表是「衔接方式 → 允许的镜头模式」；用户在中栏选了镜头模式之后，
 * 衔接方式下拉里与它冲突的档位要**置灰**——这就是这张反表。
 *
 * 「独立分镜」对所有模式都成立，所以每一档里都有它。
 *
 * @param {string} mode 镜头模式，例如「Ref2VA」
 * @returns {string[]} 能用的衔接方式
 */
export function allowedContinuityModesForShot(mode) {
  const target = String(mode ?? "");
  return CONTINUITY_MODES.filter((continuity) =>
    (CONTINUITY_MODE_LOCKS[continuity] ?? []).includes(target),
  );
}

/**
 * 衔接方式归一化：旧四档文案先迁移到新五档，再校验是不是合法档位。
 *
 * 迁移在前、校验在后：这样旧状态读进来就是新文案，
 * 下拉框里不会出现「选项列表里没有、当前值却是它」的情况。
 *
 * @param {any} value 原始值
 * @returns {string|null} 合法档位；空或非法时返回 null
 */
export function normaliseContinuityMode(value) {
  const raw = String(value ?? "").trim();
  if (!raw) return null;
  const mapped = LEGACY_CONTINUITY_MODES[raw] ?? raw;
  return CONTINUITY_MODES.includes(mapped) ? mapped : null;
}

/* 旧四档文案 → 新五档。旧状态迁移时按语义映射，不静默改用户行为。 */
export const LEGACY_CONTINUITY_MODES = {
  纯多参切帧: "多参续镜",
  "尾帧续镜（关闭多参）": "首帧续镜",
  "手动首帧（关闭多参）": "首帧续镜",
  "段间引导（运动上下文）": "高级多参续镜",
};

/* 高级多参续镜（段间引导）的参数档位，与后端同名同值。 */
export const CONTEXT_FRAME_CHOICES = [5, 22, 39, 56];
export const DEFAULT_CONTEXT_FRAMES = 22;
export const CONTEXT_MODES = ["guide", "continue"];
export const CONTEXT_MODE_LABELS = { guide: "引导", continue: "引导+重绘" };
export const CONTEXT_MODE_OPTIONS = [["guide", "引导"], ["continue", "引导+重绘"]];
export const DEFAULT_CONTEXT_REDRAW = 0.1;
export const MIN_CONTEXT_REDRAW = 0;
export const MAX_CONTEXT_REDRAW = 0.95;

/* 声音三选项，与后端 control_desk_state.AUDIO_MODES 同名同值。 */
export const AUDIO_MODE_GENERATE = "generate";
export const AUDIO_MODE_SOURCE = "source";
export const AUDIO_MODE_MUTE = "mute";
export const AUDIO_MODES = [AUDIO_MODE_GENERATE, AUDIO_MODE_SOURCE, AUDIO_MODE_MUTE];
export const AUDIO_MODE_LABELS = {
  generate: "生成声音",
  source: "使用原声",
  mute: "静音",
};
/** 全局声音模式下拉的选项。 */
export const AUDIO_MODE_OPTIONS = [
  [AUDIO_MODE_GENERATE, "生成声音"],
  [AUDIO_MODE_SOURCE, "使用原声"],
  [AUDIO_MODE_MUTE, "静音"],
];
/** 逐镜声音模式下拉的选项：空串＝跟随全局。 */
export const SHOT_AUDIO_MODE_OPTIONS = [
  ["", "跟随全局"],
  [AUDIO_MODE_GENERATE, "生成声音"],
  [AUDIO_MODE_SOURCE, "使用原声"],
  [AUDIO_MODE_MUTE, "静音"],
];

export const INPUT_STYLES = [
  ["natural", "标准导演（推荐）"],
  ["timeline", "时间轴分镜"],
  ["passthrough", "高级直通（原样使用）"],
];

export const MIN_DURATION_SECONDS = 2;
export const MAX_DURATION_SECONDS = 15;
export const DURATION_STEP_SECONDS = 0.1;
export const MIN_REFERENCE_SECONDS = 2;
export const MAX_REFERENCE_SECONDS = 15;
export const MAX_REFERENCE_TOTAL_SECONDS = 15;
export const MAX_REFERENCE_FILES = 12;

/* ------------------------------------------------------------------------ */
/* DOM 小工具                                                                */
/* ------------------------------------------------------------------------ */
/**
 * 建一个元素。
 *
 * text 可以是字符串，也可以是 DOM 节点或节点数组——入口卡片「就地更新」时
 * 需要把子节点塞进已有元素，不能每次都重建。
 */
export function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) {
    if (typeof text === "string") {
      node.textContent = text;
    } else if (Array.isArray(text)) {
      node.append(...text);
    } else if (text instanceof Node) {
      node.appendChild(text);
    } else {
      node.textContent = String(text);
    }
  }
  return node;
}

export function button(className, text, action) {
  const result = el("button", className, text);
  result.type = "button";
  result.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    action?.(event);
  });
  return result;
}

export function select(options, value, action, className = "h3sd-select") {
  const result = el("select", className);
  for (const option of options) {
    // 选项可以是 [值, 文案] 或 [值, 文案, 是否禁用]：
    // 被当前条件限制住的档位用第三项置灰——用户看得见，但选不了。
    const [optionValue, optionLabel, disabled] = Array.isArray(option)
      ? option
      : [option, option, false];
    const entry = el("option");
    entry.value = String(optionValue);
    entry.textContent = String(optionLabel);
    if (disabled) {
      entry.disabled = true;
      entry.setAttribute("aria-disabled", "true");
    }
    result.appendChild(entry);
  }
  result.value = String(value ?? options[0] ?? "");
  result.addEventListener("change", () => action?.(result.value));
  result.addEventListener("pointerdown", (event) => event.stopPropagation());
  return result;
}

/* ------------------------------------------------------------------------ */
/* 问号提示                                                                  */
/* ------------------------------------------------------------------------ */

/**
 * 问号提示图标的样式。
 *
 * 单独成块（不寄生在工作台样式里）：提示图标在公共层，任何面板都能用。
 *
 * 布局约束（见 15.1）：图标**不占行、不撑布局**——
 *   · 13×13 的圆，flex:0 0 auto，和标签文字同一基线；
 *   · 浮层是全局唯一的 fixed 元素（挂在 body 上），悬浮/聚焦时弹出，
 *     **不进入文档流**，因此不会引起布局跳动。
 */
export function ensureHintStyles() {
  if (document.getElementById(HINT_STYLE_ID)) return;
  const style = el("style");
  style.id = HINT_STYLE_ID;
  style.textContent = [
    ".h3sd-hint{position:relative;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;width:13px;height:13px;line-height:13px;border-radius:50%;background:#2b3f4c;color:#9fb0ba;font:700 10px/13px ui-monospace,Consolas;cursor:help;user-select:none}",
    ".h3sd-hint:hover,.h3sd-hint:focus{background:#65c8d8;color:#0d151a;outline:none}",
    // 浮层**不挂在问号底下**：全局只有一个、挂在 body 上、用 fixed 定位。
    // 右栏问号贴着页面右边缘，往左一展开会伸到中栏底下、还被中栏框体盖住（用户反馈）。
    // 改成固定定位后：盖得住所有面板、不会被裁切；具体摆位由 JS 负责并夹在视口内。
    ".h3sd-hint-pop{position:fixed;left:0;top:0;z-index:1000020;display:none;width:max-content;max-width:min(320px,calc(100vw - 24px));padding:7px 9px;border:1px solid #3c5a6b;border-radius:7px;background:#0f1b23;color:#c6d4db;font:11px/1.6 \"Microsoft YaHei UI\",\"Segoe UI\",sans-serif;text-align:left;white-space:pre-line;box-shadow:0 10px 30px #000a;pointer-events:none}"
  ].join("\n");
  document.head.appendChild(style);
}

/* 提示浮层：全局只有一个，挂在 body 上（不挂在问号下面）。 */
let hintPop = null;
let hintAnchor = null;

/** 拿到（或建出）那个唯一的浮层。 */
function ensureHintPop() {
  if (hintPop && hintPop.isConnected) return hintPop;
  hintPop = el("span", "h3sd-hint-pop");
  document.body.appendChild(hintPop);
  return hintPop;
}

/**
 * 把浮层摆到问号附近：**默认向上展开**，左右都夹在视口内。
 *
 * 之前浮层挂在问号底下、用绝对定位：右栏问号贴着页面右边，往左一展开
 * 就伸到中栏底下，还会被中栏的框体盖住。现在浮层独立挂在 body 上、
 * 用 fixed 定位：盖得住任何面板，也不会被裁切。
 */
function placeHintPop(anchor, pop) {
  if (!anchor?.isConnected || !pop?.isConnected) return;
  const box = anchor.getBoundingClientRect();
  const width = pop.offsetWidth;
  const height = pop.offsetHeight;
  if (!width || !height) return;
  const gap = 8;
  const viewportWidth = window.innerWidth;
  const viewportHeight = window.innerHeight;
  let left = box.left + box.width / 2 - width / 2;
  left = Math.max(gap, Math.min(viewportWidth - width - gap, left));
  // 默认向上；问号贴着页面顶边时改成向下。
  let top = box.top - height - gap;
  if (top < gap) top = box.bottom + gap;
  if (top + height > viewportHeight - gap) {
    top = Math.max(gap, viewportHeight - height - gap);
  }
  pop.style.left = `${Math.round(left)}px`;
  pop.style.top = `${Math.round(top)}px`;
}

/** 视口变了（缩放、滚动）就重新摆一次；图标已经不在了就收起来。 */
function refreshHintPop() {
  if (!hintPop || hintPop.style.display !== "block") return;
  if (!hintAnchor || !hintAnchor.isConnected) {
    hintPop.style.display = "none";
    hintAnchor = null;
    return;
  }
  placeHintPop(hintAnchor, hintPop);
}

window.addEventListener("resize", refreshHintPop);
window.addEventListener("scroll", refreshHintPop, true);

export function hintIcon(text) {
  ensureHintStyles();
  const icon = el("span", "h3sd-hint", "?");
  icon.tabIndex = 0;
  icon.setAttribute("role", "button");
  const pop = ensureHintPop();
  const resolve = () => (typeof text === "function" ? String(text() ?? "") : String(text ?? ""));
  icon.setAttribute("aria-label", resolve() || "说明");
  const show = () => {
    const value = resolve();
    if (!value) return;
    pop.textContent = value;
    icon.setAttribute("aria-label", value);
    pop.style.display = "block";
    hintAnchor = icon;
    placeHintPop(icon, pop);
  };
  const hide = () => {
    pop.style.display = "none";
    if (hintAnchor === icon) hintAnchor = null;
  };
  icon.addEventListener("mouseenter", show);
  icon.addEventListener("mouseleave", hide);
  icon.addEventListener("focus", show);
  icon.addEventListener("blur", hide);
  // 别让画布抢走指针事件：否则在 ComfyUI 画布上一点就变成拖拽节点。
  icon.addEventListener("pointerdown", (event) => event.stopPropagation());
  return icon;
}

/**
 * 提示文案：参考工作流里有描述的，**优先用参考工作流的原话**；
 * 本工作台做了合并或补充的，再叠一段自己的说法。
 *
 * 叠起来固定成两行，一眼能看出哪句是参考的、哪句是我们加的。
 *
 * @param {string} refText 参考工作流的描述
 * @param {string} ownText 本工作台的补充
 * @returns {string} 给 hintIcon 用的说明文字
 */
export function hintText(refText, ownText) {
  const ref = String(refText ?? "").trim();
  const own = String(ownText ?? "").trim();
  if (ref && own) return `参考工作流：${ref}\n本工作台：${own}`;
  return ref || own || "";
}

/**
 * 一个带说明的参数行：标签 + （可选）问号 + 控件。
 *
 * @param {string} label 标签文字
 * @param {HTMLElement} control 控件
 * @param {object} [options]
 * @param {string|function} [options.hint] 问号提示的说明文字
 * @returns {HTMLElement} 参数行
 */
export function field(label, control, options = {}) {
  const wrap = el("div", "h3sd-field");
  wrap.append(labelNode(label, options.hint, options.labelExtra), control);
  return wrap;
}

/**
 * 同 field，但用参数区的样式（右边栏那套）。
 *
 * @param {string} label 标签文字
 * @param {HTMLElement} control 控件
 * @param {object} [options]
 * @param {string|function} [options.hint] 问号提示的说明文字
 * @returns {HTMLElement} 参数行
 */
export function param(label, control, options = {}) {
  const wrap = el("div", "h3sd-param");
  wrap.append(labelNode(label, options.hint, options.labelExtra), control);
  return wrap;
}

/**
 * 造一个「标签 + 问号」的标签节点。
 *
 * @param {string} label 标签文字
 * @param {string|function} [hint] 问号提示的说明文字
 * @returns {HTMLElement} 标签节点
 */
function labelNode(label, hint, extra) {
  const node = el("label", "h3sd-label");
  node.append(document.createTextNode(String(label ?? "")));
  if (hint) node.appendChild(hintIcon(hint));
  if (extra) {
    node.appendChild(extra);
    // 标题里塞了勾选框之后，label 会把「点标题」变成「点勾选框」。
    // 这里拦掉：只有点勾选框本身才切换，点标题文字什么都不做。
    node.addEventListener("click", (event) => {
      if (event.target !== extra) event.preventDefault();
    });
  }
  return node;
}

export function textInput(value, action, options = {}) {
  const result = el("input", "h3sd-input");
  result.type = options.type ?? "text";
  if (options.placeholder) result.placeholder = options.placeholder;
  if (options.min !== undefined) result.min = String(options.min);
  if (options.max !== undefined) result.max = String(options.max);
  if (options.step !== undefined) result.step = String(options.step);
  result.value = value ?? "";
  const commit = () => action?.(result.value);
  result.addEventListener("change", commit);
  result.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    }
  });
  result.addEventListener("pointerdown", (event) => event.stopPropagation());
  return result;
}

export function textArea(value, action, options = {}) {
  const result = el("textarea", options.className ?? "h3sd-smalltext");
  result.value = value ?? "";
  if (options.placeholder) result.placeholder = options.placeholder;
  if (options.rows) result.rows = options.rows;
  result.addEventListener("change", () => action?.(result.value));
  result.addEventListener("pointerdown", (event) => event.stopPropagation());
  return result;
}

export function toggle(enabled, action) {
  const result = el("button", enabled ? "h3sd-toggle on" : "h3sd-toggle");
  result.type = "button";
  result.setAttribute("aria-pressed", enabled ? "true" : "false");
  result.setAttribute("aria-label", enabled ? "已启用" : "已禁用");
  result.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    action?.(!enabled);
  });
  return result;
}

/* ------------------------------------------------------------------------ */
/* 数值与时长                                                                */
/* ------------------------------------------------------------------------ */
export function normalizeDurationSeconds(value, fallback = 5) {
  const parsed = Number.parseFloat(value);
  if (!Number.isFinite(parsed)) return fallback;
  const clamped = Math.min(MAX_DURATION_SECONDS, Math.max(MIN_DURATION_SECONDS, parsed));
  return Math.round(clamped / DURATION_STEP_SECONDS) * DURATION_STEP_SECONDS;
}

export function formatDurationSeconds(value) {
  return normalizeDurationSeconds(value).toFixed(1).replace(/\.0$/, "");
}

export function durationInput(value, action) {
  const result = el("input", "h3sd-input");
  result.type = "number";
  result.min = String(MIN_DURATION_SECONDS);
  result.max = String(MAX_DURATION_SECONDS);
  result.step = String(DURATION_STEP_SECONDS);
  result.inputMode = "decimal";
  result.value = formatDurationSeconds(value);
  result.setAttribute("aria-label", "视频时长，2到15秒自由设置");
  result.title = "可输入2到15秒，精确到0.1秒";
  const commit = () => {
    const normalized = normalizeDurationSeconds(result.value, normalizeDurationSeconds(value));
    result.value = formatDurationSeconds(normalized);
    action?.(normalized);
  };
  result.addEventListener("change", commit);
  result.addEventListener("blur", commit);
  result.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
      result.blur();
    }
  });
  result.addEventListener("pointerdown", (event) => event.stopPropagation());
  return result;
}

/* ------------------------------------------------------------------------ */
/* 素材池与 @别名                                                            */
/* ------------------------------------------------------------------------ */
/**
 * 别名规范化：**前端、后端、运行期必须是同一套规则**。
 *
 * 运行期（Python 侧 ``h3_reference_pack.alias_key``）算出来的别名表，
 * 决定提示词里的 ``@名字`` 能不能换成 ``<Picture N>``。前端要是算出另一个
 * 名字，@引用就会**静默失效**：不报错，素材也不生效。
 *
 * 规则只有一条：去前导 ``@`` → 去扩展名 → 空格与标点换成下划线 → 去首尾下划线。
 *
 * @param {string} alias    文件名或别名
 * @param {string} fallback 全是噪音时用的兜底名
 * @returns {string} 规范化后的别名（**不带** ``@``）
 */
export function aliasKey(alias, fallback = "") {
  // 取文件名主干：路径分隔符两种都认，免得算出另一个名字。
  const text = String(alias ?? "").trim().replace(/^@+/, "").trim().replaceAll("\\", "/").split("/").pop() ?? "";
  if (!text) return fallback;
  // 只去掉真正的扩展名：".gitignore" 这种没有扩展名的不动。
  const dot = text.lastIndexOf(".");
  const stem = dot > 0 && dot < text.length - 1 ? text.slice(0, dot) : text;
  const cleaned = stem
    .trim()
    .replace(/[\s，。；;：:！？!?,、<>\[\]{}()（）]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return cleaned || fallback;
}

export function filenameAlias(filename, fallback = "素材") {
  const clean = String(filename ?? "").replaceAll("\\", "/").split("/").pop() ?? "";
  return aliasKey(clean, fallback);
}

export function aliasWithoutAt(alias) {
  return String(alias ?? "").trim().replace(/^@/, "").trim();
}

export function emptySlot() {
  return { pool_id: "", enabled: false, include_audio: false };
}

export function poolEntryById(state, poolId) {
  if (!poolId) return null;
  return (state.materials?.pool ?? []).find((entry) => entry.id === poolId) ?? null;
}

export function poolEntryByAlias(state, token) {
  // 按**规范化**后的别名比对：历史素材池里可能存着带空格的别名
  // （旧版批量导入没做归一），归一之后两边才对得上。
  const needle = aliasKey(aliasWithoutAt(token));
  if (!needle) return null;
  const pool = state.materials?.pool ?? [];
  return (
    pool.find((entry) => aliasKey(aliasWithoutAt(entry.alias)) === needle) ??
    pool.find((entry) => entry.filename === token || entry.filename === needle) ??
    pool.find((entry) => aliasKey(entry.filename) === needle) ??
    null
  );
}

/**
 * 把若干素材从状态里彻底摘掉：素材池条目、各镜素材位、三选项用途桶。
 *
 * 「删除」（连磁盘文件一起删）和「移出」（只清引用、不动磁盘）共用这一段清理，
 * 两者唯一的差别只在要不要先调删盘接口。
 *
 * @param {object} state 总控台状态
 * @param {string[]} filenames 输入目录相对路径集合
 * @returns {{removedIds: string[]}} 被摘掉的素材池 id
 */
export function removeMaterialsFromState(state, filenames) {
  const targets = new Set(
    (filenames ?? [])
      .map((item) => String(item ?? "").replaceAll("\\", "/").trim())
      .filter(Boolean),
  );
  const pool = state?.materials?.pool ?? [];
  const dropped = new Set(
    pool
      .filter((entry) => targets.has(String(entry?.filename ?? "").replaceAll("\\", "/")))
      .map((entry) => entry.id),
  );
  if (!dropped.size) return { removedIds: [] };
  if (!state.materials) state.materials = {};
  state.materials.pool = pool.filter((entry) => !dropped.has(entry.id));
  for (const item of state?.shots ?? []) {
    for (const group of ["images", "videos", "audios"]) {
      for (const slot of item.assets?.[group] ?? []) {
        if (dropped.has(slot.pool_id)) {
          slot.pool_id = "";
          slot.enabled = false;
          slot.include_audio = false;
        }
      }
    }
    for (const key of ["first_frame", "last_frame"]) {
      const slot = item.assets?.[key];
      if (slot && dropped.has(slot.pool_id)) {
        slot.pool_id = "";
        slot.enabled = false;
      }
    }
    if (!item.usage) item.usage = {};
    for (const bucket of ["character", "background"]) {
      item.usage[bucket] = (item.usage[bucket] ?? []).filter((id) => !dropped.has(id));
    }
    // 微调提示词也跟着清：素材没了，它的微调也没意义。
    if (item.usage_tweaks) {
      for (const id of dropped) delete item.usage_tweaks[id];
    }
  }
  return { removedIds: [...dropped] };
}

export function slotGroupsFor(kind) {
  if (kind === "image") return IMAGE_ROLES;
  if (kind === "video") return VIDEO_ROLES;
  if (kind === "audio") return AUDIO_ROLES;
  return [];
}

/**
 * 素材类型（单数）与分镜里的素材分组（复数）不是同一套命名。
 * 素材池用 image / video / audio，分镜用 images / videos / audios。
 * 任何按类型定位分组的地方都必须先过这张表。
 */
export const ASSET_GROUP_BY_KIND = {
  image: "images",
  video: "videos",
  audio: "audios",
};

export function assetGroupForKind(kind) {
  return ASSET_GROUP_BY_KIND[kind] ?? kind;
}

/**
 * 素材页签键（复数）到素材类型（单数）的映射。
 * 页签叫 images / videos / audios，素材池条目叫 image / video / audio。
 */
export const MEDIA_KIND_BY_TAB = {
  images: "image",
  videos: "video",
  audios: "audio",
  keyframes: "image",
};

export function mediaKindFor(tab) {
  return MEDIA_KIND_BY_TAB[tab] ?? "image";
}

/* ------------------------------------------------------------------------ */
/* 素材位的显示名                                                            */
/* ------------------------------------------------------------------------ */
/*
 * 左侧素材区用编号展示（图片1、图片2……），与作者原工作流里
 * 「@参考图1 / 参考视频1 / @参考声音1」的节点标题一致。
 *
 * 而 IMAGE_ROLES / VIDEO_ROLES / AUDIO_ROLES 是**提示词语义**：
 * 后端会把它们拼进「【已连接参考图】<Picture 1>：主角身份」这类角色说明，
 * 所以角色本身不能丢，只是不再拿它当界面上���标签。
 */
export const IMAGE_SLOT_LABELS = [
  "图片1", "图片2", "图片3", "图片4", "图片5",
  "图片6", "图片7", "图片8", "图片9",
];
export const VIDEO_SLOT_LABELS = ["视频1", "视频2", "视频3"];
export const AUDIO_SLOT_LABELS = ["声音1", "声音2", "声音3"];

export const SLOT_LABELS_BY_GROUP = {
  images: IMAGE_SLOT_LABELS,
  videos: VIDEO_SLOT_LABELS,
  audios: AUDIO_SLOT_LABELS,
};

/**
 * 取某个素材位的显示名（图片1 / 视频2 / 声音3 / 首帧 / 尾帧）。
 * @param {string} group 素材分组：images / videos / audios / keyframes
 * @param {number} index  组内序号（从 0 开始）
 */
export function slotLabel(group, index) {
  if (group === "keyframes") {
    return index === 0 ? "首帧" : "尾帧";
  }
  const labels = SLOT_LABELS_BY_GROUP[group] ?? [];
  return labels[index] ?? `位置${index + 1}`;
}

/* ------------------------------------------------------------------------ */
/* 状态模型 v2                                                               */
/* ------------------------------------------------------------------------ */
export function defaultShot(index = 1) {
  return {
    id: `shot-${index}`,
    title: `镜头${index}`,
    // 与作者原版一致：默认多参，参考素材默认参与生成。
    mode: "Ref2VA",
    prompt_text: "",
    // 分行提示词：每行 = {start, end, text}。
    // 缺省时后端会用 prompt_text 回填成一行；前端这边也做同样的镜像。
    prompt_rows: [],
    input_style: "natural",
    camera: {
      shot_size: "自动/未指定",
      movement: "自动/未指定",
      speed: "自动/未指定",
      motion_strength: "自动/未指定",
      n_grid: "不使用N宫格",
      grid_order: "从左到右、从上到下",
      // 运镜焦点：自由文本，可含 @别名。会落到提示词的 Director note 里。
      movement_focus: "",
    },
    continuity: {
      // 衔接方式：null＝跟随全局（globals.continuity_mode）。
      mode: null,
      first_frame_pool_id: "",
      // 高级多参续镜（段间引导）的参数：null＝跟随全局。
      context_frames: null,
      context_mode: null,
      context_redraw: null,
      keep_tail: null,
    },
    sound: { enabled: true, environment: "", music: "" },
    negative: "人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、字幕和水印",
    advanced_supplement: "",
    production: {
      duration_seconds: null,
      steps: null,
      seed: null,
      aspect_ratio: null,
      resolution: null,
      scheduler: null,
      reference_quality: null,
      // 静音覆盖：null＝跟随全局（旧字段，保留兼容）。
      mute: null,
      // 声音覆盖：null＝跟随全局，取值 generate / source / mute。
      audio_mode: null,
    },
    // 主体参考素材的用途桶。没有标注的素材只占编号，不产生任何用途句。
    usage: { character: [], background: [] },
    // 每份素材的微调提示词：{素材池 id: 微调文本}。
    usage_tweaks: {},
    // 导入来的导演稿原文，导出时原样带回。
    director_draft: "",
    assets: {
      images: IMAGE_ROLES.map(() => ({ ...emptySlot() })),
      videos: VIDEO_ROLES.map(() => ({ ...emptySlot() })),
      audios: AUDIO_ROLES.map(() => ({ ...emptySlot() })),
      first_frame: { ...emptySlot() },
      last_frame: { ...emptySlot() },
    },
    status: "pending",
    last_output: null,
  };
}

/**
 * 项目名归一化。
 *
 * 「未命名」不再是一个独立项目，而是「待命名项目」：
 * 空串和历史写法「未命名项目」都算**没有名字**（返回空串），
 * 这样旧工作流打开后也必须先命名才能开始生成。
 *
 * @param {*} raw 原始项目名
 * @returns {string} 归一化后的项目名（空串＝未命名）
 */
export function normalizeProjectName(raw) {
  const name = String(raw ?? "").trim();
  if (!name || name === LEGACY_UNNAMED_PROJECT) return "";
  return name;
}

/**
 * 当前状态是不是「有名字的项目」。
 * @param {object} state 总控台状态
 * @returns {boolean}
 */
export function projectIsNamed(state) {
  return Boolean(normalizeProjectName(state?.project?.name));
}

/**
 * 素材池条目的路径迁移：产品改名后专属目录换了名字。
 *
 * 旧状态里的 ``h3sd_import/<项目>/xxx.png`` 要改成
 * ``H3ShotDirector/<项目>/xxx.png``，否则素材会指向不存在的路径。
 *
 * @param {object} state 总控台状态（原地修改）
 * @returns {number} 改写了几条
 */
export function migrateMaterialPaths(state) {
  let touched = 0;
  for (const entry of state?.materials?.pool ?? []) {
    for (const key of ["filename", "subfolder"]) {
      const value = String(entry?.[key] ?? "");
      if (!value.includes("h3sd_import/")) continue;
      entry[key] = value.replaceAll("h3sd_import/", `${PROJECT_DIRNAME}/`);
      touched += 1;
    }
  }
  return touched;
}

/**
 * 状态的「脏检查」签名。
 *
 * 只看会影响项目设置的字段；``last_output`` 与 ``status`` 是出片时自动变的，
 * 算进去的话刚出完片就会误报「未保存」。
 *
 * @param {object} state 总控台状态
 * @returns {string} 稳定签名字符串
 */
export function stateSignature(state) {
  const shots = (state?.shots ?? []).map((shot) => ({
    id: shot?.id ?? "",
    title: shot?.title ?? "",
    mode: shot?.mode ?? "",
    prompt_text: shot?.prompt_text ?? "",
    prompt_rows: shot?.prompt_rows ?? [],
    negative: shot?.negative ?? "",
    advanced_supplement: shot?.advanced_supplement ?? "",
    camera: shot?.camera ?? {},
    sound: shot?.sound ?? {},
    production: shot?.production ?? {},
    continuity: shot?.continuity ?? {},
    director_draft: shot?.director_draft ?? "",
    usage: shot?.usage ?? {},
    usage_tweaks: shot?.usage_tweaks ?? {},
    assets: shot?.assets ?? {},
  }));
  const pool = (state?.materials?.pool ?? []).map((entry) => ({
    id: entry?.id ?? "",
    filename: entry?.filename ?? "",
    alias: entry?.alias ?? "",
    kind: entry?.kind ?? "",
  }));
  return JSON.stringify({
    project: { name: normalizeProjectName(state?.project?.name) },
    globals: state?.globals ?? {},
    shots,
    pool,
    run_plan: String(state?.run_plan ?? ""),
  });
}

export function defaultState() {
  return {
    schema: UI_SCHEMA,
    product_version: PRODUCT_VERSION,
    // 项目名默认为空：「未命名」不再是独立项目，而是「待命名项目」，
    // 必须先命名才能开始生成。
    project: { name: "", episode: 1, scene: 1 },
    globals: {
      mode: "Ref2VA",
      aspect_ratio: "16:9 横屏",
      resolution: "480p",
      duration_seconds: 5,
      steps: 12,
      seed: -1,
      scheduler: SCHEDULERS[0],
      gpu_profile: "自动检测GPU",
      model_profile: "standard",
      reference_quality: "match",
      acceleration: ACCELERATIONS[0],
      // 一镜结束是否卸载模型、清空显存（默认只在权重家族变化时卸载）。
      unload_between_shots: UNLOAD_BETWEEN_SHOTS[0],
      balance_audio_visual: true,
      auto_fill_missing: true,
      // 全局提示词：所有镜头共用，排在各镜提示词之前。
      prompt_text: "",
      // 全局声音模式：生成声音 / 使用原声 / 静音。
      audio_mode: AUDIO_MODE_GENERATE,
      // 全局衔接方式：所有镜头默认用这一档，逐镜可以覆盖（null＝跟随全局）。
      continuity_mode: MULTI_REF_CONTINUITY_MODE,
      // 高级多参续镜（段间引导）的全局默认值：逐镜没覆盖时用这一份。
      context_frames: DEFAULT_CONTEXT_FRAMES,
      context_mode: "guide",
      context_redraw: DEFAULT_CONTEXT_REDRAW,
      keep_tail: false,
      // 旧字段：全局静音勾选。保留兼容，与 audio_mode 同步。
      mute: false,
      // 手动点名的模型文件；留空＝还没选过（面板会填入第一个匹配项）。
      // 主模型按家族分两个：多参一个，其余四种模式共用一个。
      model_files: {
        main_ref2va: "",
        main_fl2va: "",
        language: "",
        vision: "",
        audio: "",
        lora_ref2va: "",
        lora_fl2va: "",
      },
    },
    shots: [defaultShot(1)],
    materials: { pool: [] },
    ui: { active_shot: "shot-1", active_asset_tab: "images", advanced_open: false, focus_index: 1 },
    run_plan: "all",
  };
}

function mergeCamera(raw = {}) {
  const base = defaultShot().camera;
  return { ...base, ...(raw ?? {}) };
}

/**
 * 衔接方式的归一化：第五档「高级多参续镜（段间引导）」的参数也要跟着走。
 *
 * @param {object} raw 状态里的 continuity
 * @returns {object}
 */
function mergeContinuity(raw = {}) {
  const base = defaultShot().continuity;
  const value = { ...base, ...(raw ?? {}) };
  // null ＝ 跟随全局，必须原样保留：写回具体值＝「本镜自己定」，
  // 两者不是一回事，混了就会把「跟随全局」悄悄变成「本镜覆盖」。
  const empty = (item) => item === null || item === undefined || item === "";
  value.mode = normaliseContinuityMode(value.mode);
  value.context_frames = empty(value.context_frames)
    ? null
    : CONTEXT_FRAME_CHOICES.includes(Number(value.context_frames))
      ? Number(value.context_frames)
      : null;
  value.context_mode = empty(value.context_mode)
    ? null
    : CONTEXT_MODES.includes(String(value.context_mode))
      ? String(value.context_mode)
      : null;
  const redraw = Number(value.context_redraw);
  value.context_redraw = empty(value.context_redraw)
    ? null
    : Number.isFinite(redraw)
      ? Math.min(MAX_CONTEXT_REDRAW, Math.max(MIN_CONTEXT_REDRAW, redraw))
      : null;
  value.keep_tail = empty(value.keep_tail) ? null : Boolean(value.keep_tail);
  return value;
}

/**
 * 本镜实际生效的衔接方式：逐镜优先，其次全局。
 *
 * @param {object} state 总控台状态
 * @param {object} shot 当前分镜
 * @returns {string}
 */
export function effectiveContinuityMode(state, shot, index = null) {
  const own = normaliseContinuityMode(shot?.continuity?.mode);
  if (own) return own;
  const global = normaliseContinuityMode(state?.globals?.continuity_mode) ?? MULTI_REF_CONTINUITY_MODE;
  // 第一个镜头没有上一镜可承接：跟随全局的续镜档在这里静默失效，退回「独立分镜」。
  // 与后端 control_desk_state._effective_continuity_mode 逐字对齐，
  // 否则会出现「界面说冲突、实际不冲突」。
  if (Number(index) === 1 && CONTINUITY_NEEDS_PREVIOUS.includes(global)) {
    return INDEPENDENT_CONTINUITY_MODE;
  }
  return global;
}

/**
 * 这个镜头的镜头模式可以配哪几档衔接方式（冲突指引用）。
 *
 * 候选 = { 与 mode 相容的档 } ∩ { 对这一镜真的生效的档 }：
 *
 * * 相容性来自 CONTINUITY_MODE_LOCKS（独立分镜对五个模式全都成立）；
 * * 「有效性」指这一档能不能用 —— 第一个镜头没有上一镜可承接，
 *   所以需要上一镜的四档（多参 / 首帧 / 尾帧 / 高级多参）对它无效。
 *
 * 顺序是确定性的：全局档优先，其次按镜头模式的常见对应，
 * 「独立分镜」永远排最后（它是「放弃续镜」的兜底）。
 *
 * 与后端 control_desk_state.continuity_candidates 逐字对齐。
 *
 * @param {string} mode 镜头模式
 * @param {number|null} index 镜头序号（1 基）；第 1 镜有额外限制
 * @param {object|null} state 总控台状态（用来读全局档）
 * @returns {string[]} 可行的衔接方式档位
 */
export function continuityCandidates(mode, index = null, state = null) {
  const target = String(mode ?? "");
  let list = CONTINUITY_MODES.filter((item) =>
    (CONTINUITY_MODE_LOCKS[item] ?? []).includes(target),
  );
  if (Number(index) === 1) {
    list = list.filter((item) => !CONTINUITY_NEEDS_PREVIOUS.includes(item));
  }
  const globalMode =
    normaliseContinuityMode(state?.globals?.continuity_mode) ?? MULTI_REF_CONTINUITY_MODE;
  const preferred = [];
  if (list.includes(globalMode)) preferred.push(globalMode);
  const common = {
    I2VA: FIRST_FRAME_CONTINUITY_MODE,
    L2VA: LAST_FRAME_CONTINUITY_MODE,
  }[target];
  if (common && list.includes(common) && !preferred.includes(common)) preferred.push(common);
  if (target === "Ref2VA") {
    const order =
      globalMode === SEGMENT_CONTEXT_MODE
        ? [SEGMENT_CONTEXT_MODE, MULTI_REF_CONTINUITY_MODE]
        : [MULTI_REF_CONTINUITY_MODE, SEGMENT_CONTEXT_MODE];
    for (const item of order) {
      if (list.includes(item) && !preferred.includes(item)) preferred.push(item);
    }
  }
  const rest = list.filter(
    (item) => !preferred.includes(item) && item !== INDEPENDENT_CONTINUITY_MODE,
  );
  if (list.includes(INDEPENDENT_CONTINUITY_MODE)) rest.push(INDEPENDENT_CONTINUITY_MODE);
  return [...preferred, ...rest];
}


/**
 * 状态里所有「镜头模式 × 生效衔接方式」不相容的镜头。
 *
 * 冲突是**派生状态**：不写进状态 JSON，也不进导演包。
 * 界面用它画红框、提示行与禁用生成按钮；后端在生成前用同一份判定拦截。
 *
 * 与后端 control_desk_state.continuity_conflicts 逐字对齐。
 *
 * @param {object} state 总控台状态
 * @returns {Array<object>} 冲突列表
 */
export function continuityConflicts(state) {
  const shots = state?.shots ?? [];
  const conflicts = [];
  shots.forEach((shot, offset) => {
    const index = offset + 1;
    const mode = String(shot?.mode ?? "");
    const own = normaliseContinuityMode(shot?.continuity?.mode);
    const continuity = effectiveContinuityMode(state, shot, index);
    const allowed = CONTINUITY_MODE_LOCKS[continuity] ?? [
      "T2VA",
      "I2VA",
      "FL2VA",
      "L2VA",
      "Ref2VA",
    ];
    if (allowed.includes(mode)) return;
    conflicts.push({
      index,
      mode,
      continuity,
      allowed: [...allowed],
      root: own ? "shot" : "global",
      candidates: continuityCandidates(mode, index, state),
    });
  });
  return conflicts;
}

/** 各衔接方式的后果说明（写进冲突指引与候选按钮里）。 */
export const CONTINUITY_EFFECTS = {
  独立分镜: "完全硬切，不承接上一镜的任何东西",
  多参续镜: "上一镜尾帧作为额外参考帧",
  高级多参续镜: "接上一镜的运动上下文（段间引导），并启用段间引导参数",
  首帧续镜: "锁定首帧模式；本镜绑定的首帧关键帧会被上一镜尾帧顶掉",
  尾帧续镜: "锁定尾帧模式；本镜绑定的尾帧关键帧会被上一镜尾帧顶掉",
};

/**
 * 这一档衔接方式的后果说明。
 *
 * @param {string} mode 衔接方式档位
 * @returns {string}
 */
export function continuityEffect(mode) {
  return CONTINUITY_EFFECTS[String(mode ?? "")] ?? "";
}

/**
 * 这一镜自己定了哪些项（相对全局）。
 *
 * @param {object} shot 分镜
 * @param {object} state 总控台状态
 * @returns {string[]} 自定项的中文名
 */
export function ownItemsOfShot(shot, state) {
  const items = [];
  const continuity = shot?.continuity ?? {};
  if (normaliseContinuityMode(continuity.mode)) items.push("衔接方式");
  if (String(shot?.mode ?? "") !== String(state?.globals?.mode ?? "")) items.push("生成模式");
  const production = shot?.production ?? {};
  const productionLabels = {
    duration_seconds: "时长",
    steps: "步数",
    seed: "种子",
    aspect_ratio: "画面比例",
    resolution: "分辨率",
    scheduler: "生成策略",
    reference_quality: "参考素材策略",
    audio_mode: "声音模式",
    mute: "静音",
  };
  for (const [key, label] of Object.entries(productionLabels)) {
    const value = production[key];
    if (value !== null && value !== undefined && value !== "") items.push(label);
  }
  const contextLabels = {
    context_frames: "引导帧数",
    context_mode: "引导方式",
    context_redraw: "重绘强度",
    keep_tail: "保完整",
  };
  for (const [key, label] of Object.entries(contextLabels)) {
    const value = continuity[key];
    if (value !== null && value !== undefined) items.push(label);
  }
  return items;
}

/**
 * 这一镜是不是「全局分镜」（完全跟随全局，没有任何自定项）。
 *
 * 镜头轨卡片的右上角徽标与「改全局档只同步全局分镜」都用这一份判定。
 *
 * @param {object} shot 分镜
 * @param {object} state 总控台状态
 * @returns {boolean}
 */
export function isGlobalShot(shot, state) {
  if (!shot) return true;
  return ownItemsOfShot(shot, state).length === 0;
}

/**
 * 本镜实际生效的段间引导参数：逐镜没设置（null）时用全局的。
 *
 * @param {object} state 总控台状态
 * @param {object} shot 当前分镜
 * @returns {{context_frames: number, context_mode: string, context_redraw: number, keep_tail: boolean}}
 */
export function effectiveContextSettings(state, shot) {
  const own = shot?.continuity ?? {};
  const global = state?.globals ?? {};
  const pick = (key, fallback) => {
    const value = own[key];
    if (value !== null && value !== undefined) return value;
    const globalValue = global[key];
    if (globalValue !== null && globalValue !== undefined) return globalValue;
    return fallback;
  };
  return {
    context_frames: Number(pick("context_frames", DEFAULT_CONTEXT_FRAMES)),
    context_mode: String(pick("context_mode", "guide")),
    context_redraw: Number(pick("context_redraw", DEFAULT_CONTEXT_REDRAW)),
    keep_tail: Boolean(pick("keep_tail", false)),
  };
}

/**
 * 每份素材的微调提示词：{素材池 id: 文本}。
 *
 * @param {object} raw 状态里的 usage_tweaks
 * @returns {Record<string, string>}
 */
export function mergeUsageTweaks(raw) {
  const result = {};
  if (!raw || typeof raw !== "object") return result;
  for (const [key, value] of Object.entries(raw)) {
    const id = String(key ?? "").trim();
    if (!id) continue;
    result[id] = String(value ?? "");
  }
  return result;
}

function mergeSlot(raw = {}) {
  return {
    pool_id: String(raw?.pool_id ?? ""),
    enabled: Boolean(raw?.enabled),
    include_audio: Boolean(raw?.include_audio),
  };
}

/**
 * 三个用途桶的归一化。
 *
 * 旧状态没有 usage 字段时，按「图位 0/1＝人物、图位 2..8＝背景、音频位＝声音」
 * 迁移一次，让旧项目打开后仍然可用；新状态只有用户显式标注的桶才算数。
 */
export function mergeUsage(raw, assets = {}) {
  const usage = { character: [], background: [] };
  if (raw && typeof raw === "object") {
    for (const [bucket] of USAGE_BUCKETS) {
      const values = raw[bucket];
      if (!Array.isArray(values)) continue;
      for (const item of values) {
        const id = String(item ?? "").trim();
        if (id && !usage[bucket].includes(id)) usage[bucket].push(id);
      }
    }
    return usage;
  }
  const images = assets?.images ?? [];
  images.forEach((slot, index) => {
    if (!slot?.enabled || !slot?.pool_id) return;
    const bucket = index < 2 ? "character" : "background";
    if (!usage[bucket].includes(slot.pool_id)) usage[bucket].push(slot.pool_id);
  });
  return usage;
}

/**
 * 本镜的实际时长：本镜覆盖优先，其次全局。
 *
 * @param {object} shot 当前分镜
 * @param {object} globals 全局参数
 * @returns {number} 秒
 */
export function shotDurationSeconds(shot, globals) {
  const value = shot?.production?.duration_seconds;
  if (value === null || value === undefined || value === "") {
    return Number(globals?.duration_seconds ?? 5) || 5;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : Number(globals?.duration_seconds ?? 5) || 5;
}

/** 秒数按 0.1 秒取整（与后端的 DURATION_STEP_SECONDS 一致）。 */
export function roundSeconds(value) {
  return Math.round((Number(value) || 0) * 10) / 10;
}

/**
 * 分行提示词的归一化。
 *
 * 缺省时（只有旧的 prompt_text）回填成一行；
 * 存在时逐行读出 start / end / text。
 *
 * @param {Array} rawRows 状态里的 prompt_rows
 * @param {string} promptText 状态里的 prompt_text（回填用）
 * @returns {Array<{start: number, end: number|null, text: string}>}
 */
export function mergePromptRows(rawRows, promptText = "") {
  const source = Array.isArray(rawRows) ? rawRows : [];
  if (source.length) {
    return source.map((item) => ({
      start: Number(item?.start ?? 0) || 0,
      end: item?.end === null || item?.end === undefined ? null : Number(item.end) || 0,
      text: String(item?.text ?? ""),
    }));
  }
  // 旧状态只有一整段提示词：回填成一行（后端也是这么做的）。
  return [{ start: 0, end: null, text: String(promptText ?? "") }];
}

/**
 * 把分行提示词摆正。
 *
 * 规矩只有三条：首行从 0 开始；末行结束＝本镜时长；相邻行首尾相接。
 * 后端校验时也是这三条，前端摆正了就不会被后端判成「时间轴不连续」。
 *
 * @param {Array} rows 分行提示词
 * @param {number} duration 本镜时长（秒）
 * @returns {Array<{start: number, end: number, text: string}>}
 */
export function normalizePromptRows(rows, duration = 5) {
  const max = Math.max(0, Number(duration) || 0);
  const source = Array.isArray(rows) && rows.length ? rows : [{ start: 0, end: max, text: "" }];
  const list = source.map((row) => ({
    start: Number(row?.start ?? 0) || 0,
    end: row?.end === null || row?.end === undefined ? null : Number(row.end) || 0,
    text: String(row?.text ?? ""),
  }));
  list[0].start = 0;
  for (let index = 0; index < list.length; index += 1) {
    const start = Math.min(max, Math.max(0, list[index].start));
    let end = list[index].end === null ? null : Math.min(max, Math.max(0, list[index].end));
    if (end === null) end = index === list.length - 1 ? max : start;
    if (end < start) end = start;
    list[index].start = roundSeconds(start);
    list[index].end = roundSeconds(end);
  }
  list[list.length - 1].end = roundSeconds(max);
  for (let index = 0; index < list.length - 1; index += 1) {
    list[index + 1].start = list[index].end;
  }
  return list;
}

/**
 * 分行提示词拼回纯文本（行内容用换行连接）。
 *
 * @param {Array} rows 分行提示词
 * @returns {string}
 */
export function syncPromptText(rows) {
  return (rows ?? []).map((row) => String(row?.text ?? "")).join("\n");
}

export function mergeShot(raw, index) {
  const base = defaultShot(index);
  const assets = raw?.assets ?? {};
  const production = raw?.production ?? {};
  const mergedAssets = {
    images: (assets.images ?? base.assets.images).map((slot) => mergeSlot(slot)),
    videos: (assets.videos ?? base.assets.videos).map((slot) => mergeSlot(slot)),
    audios: (assets.audios ?? base.assets.audios).map((slot) => mergeSlot(slot)),
    first_frame: mergeSlot(assets.first_frame),
    last_frame: mergeSlot(assets.last_frame),
  };
  return {
    ...base,
    ...(raw ?? {}),
    id: String(raw?.id ?? base.id),
    title: String(raw?.title ?? base.title),
    mode: raw?.mode ?? base.mode,
    prompt_text: String(raw?.prompt_text ?? ""),
    prompt_rows: mergePromptRows(raw?.prompt_rows, raw?.prompt_text),
    input_style: raw?.input_style ?? base.input_style,
    camera: mergeCamera(raw?.camera),
    continuity: mergeContinuity(raw?.continuity),
    sound: { ...base.sound, ...(raw?.sound ?? {}) },
    negative: String(raw?.negative ?? base.negative),
    advanced_supplement: String(raw?.advanced_supplement ?? ""),
    production: { ...base.production, ...(production ?? {}) },
    usage: mergeUsage(raw?.usage, mergedAssets),
    usage_tweaks: mergeUsageTweaks(raw?.usage_tweaks),
    director_draft: String(raw?.director_draft ?? ""),
    assets: mergedAssets,
    status: raw?.status ?? base.status,
    last_output: raw?.last_output ?? null,
  };
}

function migrateLegacyState(raw) {
  const base = defaultState();
  const director = raw?.director ?? {};
  const production = director?.production ?? {};
  const camera = director?.camera ?? {};
  const sound = director?.sound ?? {};
  const shotMeta = director?.shot ?? {};
  const assets = raw?.assets ?? {};
  const pool = [];
  const poolIndex = new Map();

  const importSlot = (slot, kind) => {
    const filename = String(slot?.filename ?? "").trim();
    if (!filename) return { ...emptySlot() };
    // 旧别名也要归一，否则迁过来的素材在提示词里 @ 不出来。
    const alias = aliasKey(aliasWithoutAt(slot?.bound_image_alias ?? "")) || filenameAlias(filename);
    let entry = poolIndex.get(filename);
    if (!entry) {
      entry = {
        id: `m${pool.length + 1}`,
        kind,
        filename,
        alias,
        duration_seconds: Number(slot?.duration_seconds ?? 0) || 0,
        added_at: "",
      };
      pool.push(entry);
      poolIndex.set(filename, entry);
    }
    return { pool_id: entry.id, enabled: Boolean(slot?.enabled), include_audio: Boolean(slot?.include_audio) };
  };

  const shot = defaultShot(1);
  shot.mode = director?.mode ?? shot.mode;
  shot.prompt_text = String(director?.prompt_text ?? "");
  shot.camera = mergeCamera(camera);
  shot.sound = { ...shot.sound, ...(sound ?? {}) };
  shot.negative = String(director?.negative ?? shot.negative);
  shot.advanced_supplement = String(director?.advanced_supplement ?? "");
  shot.assets.images = (assets.images ?? []).map((slot) => importSlot(slot, "image"));
  shot.assets.videos = (assets.videos ?? []).map((slot) => importSlot(slot, "video"));
  shot.assets.audios = (assets.audios ?? []).map((slot) => importSlot(slot, "audio"));
  shot.assets.first_frame = importSlot(assets.first_frame, "image");
  shot.assets.last_frame = importSlot(assets.last_frame, "image");

  base.shots = [shot];
  base.materials = { pool };
  base.project = {
    name: normalizeProjectName(shotMeta.project),
    episode: Number(shotMeta.episode ?? 1) || 1,
    scene: Number(shotMeta.scene ?? 1) || 1,
  };
  base.globals = {
    ...base.globals,
    mode: shot.mode,
    aspect_ratio: String(production.aspect_ratio ?? base.globals.aspect_ratio),
    resolution: String(production.resolution ?? base.globals.resolution),
    duration_seconds: normalizeDurationSeconds(production.duration_seconds ?? base.globals.duration_seconds),
    steps: Number(production.steps ?? base.globals.steps),
    seed: Number(production.seed ?? base.globals.seed),
    scheduler: String(production.scheduler ?? base.globals.scheduler),
    gpu_profile: String(production.gpu_profile ?? base.globals.gpu_profile),
    model_profile: String(production.model_profile ?? base.globals.model_profile),
    reference_quality: String(production.reference_quality ?? base.globals.reference_quality),
    acceleration: String(raw?.runtime?.acceleration ?? base.globals.acceleration),
  };
  base.ui = { ...base.ui, active_shot: shot.id };
  return base;
}

export function mergeState(value) {
  let raw = {};
  try {
    raw = typeof value === "string" ? JSON.parse(value) : value ?? {};
  } catch {
    raw = {};
  }
  const schema = String(raw?.schema ?? "");
  if (LEGACY_UI_SCHEMAS.includes(schema)) return migrateLegacyState(raw);
  if (acceptedStateSchemas().includes(schema)) {
    // 同代（或同代改名）：只认新的 schema 字段，其余数据（镜头、素材、项目名）一字不动。
    raw = { ...raw, schema: UI_SCHEMA };
  } else if (schema) {
    return defaultState();
  }

  const base = defaultState();
  const globals = raw?.globals ?? {};
  const project = raw?.project ?? {};
  const ui = raw?.ui ?? {};
  const shots = Array.isArray(raw?.shots) && raw.shots.length ? raw.shots : base.shots;
  base.globals = { ...base.globals, ...globals };
  base.globals.duration_seconds = normalizeDurationSeconds(base.globals.duration_seconds);
  // 全局衔接方式：旧四档文案先迁移到新五档。
  // 不迁移的话，下拉框里根本没有这一项，浏览器会把选中值清空——
  // 界面上就是一个**空白下拉**，用户看不出当前是哪一档。
  base.globals.continuity_mode = normaliseContinuityMode(base.globals.continuity_mode)
    ?? MULTI_REF_CONTINUITY_MODE;
  base.globals.prompt_text = String(base.globals.prompt_text ?? "");
  // 全局声音模式：generate / source / mute。旧的 mute 勾选与它同步。
  base.globals.audio_mode = AUDIO_MODES.includes(String(base.globals.audio_mode))
    ? String(base.globals.audio_mode)
    : AUDIO_MODE_GENERATE;
  base.globals.mute = base.globals.audio_mode === AUDIO_MODE_MUTE;
  base.globals.model_files = {
    main_ref2va: "",
    main_fl2va: "",
    language: "",
    vision: "",
    audio: "",
    lora_ref2va: "",
    lora_fl2va: "",
    ...(base.globals.model_files ?? {}),
  };
  for (const key of ["main_ref2va", "main_fl2va", "language", "vision", "audio", "lora_ref2va", "lora_fl2va"]) {
    base.globals.model_files[key] = String(base.globals.model_files[key] ?? "");
  }
  // 旧状态只有一个 ``lora``：按文件名里的家族落到对应桶里。
  const legacyLora = String(raw?.globals?.model_files?.lora ?? "").trim();
  if (legacyLora) {
    const family = turboFamily(legacyLora);
    if (family === "ref2va" && !base.globals.model_files.lora_ref2va) {
      base.globals.model_files.lora_ref2va = legacyLora;
    } else if (family === "fl2va" && !base.globals.model_files.lora_fl2va) {
      base.globals.model_files.lora_fl2va = legacyLora;
    } else if (!base.globals.model_files.lora_ref2va && !base.globals.model_files.lora_fl2va) {
      base.globals.model_files.lora_fl2va = legacyLora;
    }
  }
  base.project = { ...base.project, ...project };
  base.project.name = normalizeProjectName(base.project.name);
  base.shots = shots.map((shot, index) => mergeShot(shot, index + 1));
  // 分行提示词按本镜时长摆正：首行 0、末行＝时长、相邻行首尾相接。
  // 后端校验时间轴时用的也是这三条，前端先摆正就不会被判成「不连续」。
  for (const item of base.shots) {
    const duration = shotDurationSeconds(item, base.globals);
    item.prompt_rows = normalizePromptRows(item.prompt_rows, duration);
    item.prompt_text = syncPromptText(item.prompt_rows);
    // 逐镜声音模式：null＝跟随全局。
    const audio = item.production?.audio_mode;
    item.production.audio_mode = audio === null || audio === undefined || audio === ""
      ? null
      : (AUDIO_MODES.includes(String(audio)) ? String(audio) : null);
    item.production.mute = item.production.audio_mode === null
      ? null
      : item.production.audio_mode === AUDIO_MODE_MUTE;
  }
  base.materials = {
    pool: Array.isArray(raw?.materials?.pool) ? raw.materials.pool : [],
  };
  // 素材池里的相对路径要跟着专属目录改名一起迁移。
  migrateMaterialPaths(base);
  base.ui = { ...base.ui, ...ui };
  base.ui.focus_index = Math.min(Math.max(1, Number(base.ui.focus_index) || 1), base.shots.length);
  if (!base.shots.some((shot) => shot.id === base.ui.active_shot)) {
    base.ui.active_shot = base.shots[0].id;
  }
  base.run_plan = String(raw?.run_plan ?? "all");
  return base;
}

/* ------------------------------------------------------------------------ */
/* 运行计划                                                                  */
/* ------------------------------------------------------------------------ */
export function parseRunPlan(state) {
  const plan = String(state?.run_plan ?? "all").trim() || "all";
  if (plan.toLowerCase() === "all") return state.shots.map((_, index) => index + 1);
  const picked = new Set();
  for (const chunk of plan.split(/[,，\s]+/)) {
    const index = Number.parseInt(chunk, 10);
    if (Number.isInteger(index) && index >= 1 && index <= state.shots.length) picked.add(index);
  }
  return [...picked].sort((a, b) => a - b);
}

export function writeRunPlan(state, indices) {
  const all = state.shots.length;
  if (indices.length === all) {
    state.run_plan = "all";
    return;
  }
  // "-" 表示「本次一个都不生成」；后端只把 "all" 当成特殊值。
  state.run_plan = indices.length ? indices.join(",") : "-";
}

/* ------------------------------------------------------------------------ */
/* @素材联动                                                                 */
/* ------------------------------------------------------------------------ */
export function mentionTokens(text) {
  const result = new Set();
  const pattern = /@([^\s，。；;：:！？!?,、@"'（）()\[\]]+)/g;
  let match = pattern.exec(String(text ?? ""));
  while (match) {
    // 归一后再比对：写全名（带扩展名）或历史带空格的别名都能对上同一条素材。
    result.add(aliasKey(aliasWithoutAt(match[1])));
    match = pattern.exec(String(text ?? ""));
  }
  return result;
}

export function firstFreeSlot(assets, mediaKind) {
  const group = assets?.[assetGroupForKind(mediaKind)];
  if (!Array.isArray(group)) return null;
  const used = new Set(group.map((slot) => slot.pool_id).filter(Boolean));
  const pool = group.find((slot) => !slot.pool_id);
  if (pool) return pool;
  // 全部占满时复用第一个未被引用的素材位。
  const reusable = group.find((slot) => !used.has(slot.pool_id));
  return reusable ?? group[0] ?? null;
}

export function findSlotByPoolId(assets, poolId) {
  for (const kind of ["images", "videos", "audios"]) {
    const group = assets?.[kind];
    if (!Array.isArray(group)) continue;
    const found = group.find((slot) => slot.pool_id === poolId);
    if (found) return found;
  }
  return null;
}

/* 每类参考素材的槽位上限（节点上限）：图 9 / 视 3 / 声 3。 */
export const REFERENCE_SLOT_LIMITS = { images: 9, videos: 3, audios: 3 };
/** 图 + 视 + 声合计上限（与后端 control_desk_state.MAX_REFERENCE_FILES 一致）。 */
export const MAX_REFERENCE_FILES_TOTAL = 12;

/**
 * 本镜已启用的参考素材数量（图片 + 视频 + 声音；关键帧不计入）。
 *
 * @param {object} shot 当前分镜
 * @returns {number}
 */
export function countEnabledReferences(shot) {
  const assets = shot?.assets ?? {};
  const groups = [...(assets.images ?? []), ...(assets.videos ?? []), ...(assets.audios ?? [])];
  return groups.filter((slot) => slot.enabled && slot.pool_id).length;
}

/**
 * 把素材从本镜的槽位上摘掉（释放槽位）。
 *
 * 摘掉之后后面的槽位整体前移一格、末尾补一个空位：
 * 这样「已开启的素材」永远占着前面连续的槽位，
 * 槽位顺序＝开启顺序＝运行期的 <Picture 0>、<Picture 1> 编号顺序。
 *
 * @param {object} shot 当前分镜
 * @param {string} poolId 素材池 id
 * @returns {boolean} 是否真的摘掉了
 */
export function releaseMaterialSlot(shot, poolId) {
  for (const group of ["images", "videos", "audios"]) {
    const slots = shot?.assets?.[group];
    if (!Array.isArray(slots)) continue;
    const index = slots.findIndex((slot) => slot.pool_id === poolId);
    if (index < 0) continue;
    slots.splice(index, 1);
    slots.push({ pool_id: "", enabled: false, include_audio: false });
    return true;
  }
  return false;
}

/**
 * 只绑定、不开启：把素材放到本镜该类型的一个空闲槽位上。
 *
 * 「主体参考素材」面板选中素材时走这条：素材进了本镜，
 * 但开关仍然由用户在左栏自己开。
 *
 * @param {object} shot 当前分镜
 * @param {object} entry 素材池条目
 * @returns {object|null} 绑到的槽位
 */
export function bindMaterialSlot(shot, entry) {
  const group = assetGroupForKind(entry?.kind ?? "image");
  const slots = shot?.assets?.[group];
  if (!Array.isArray(slots)) return null;
  const existing = slots.find((slot) => slot.pool_id === entry.id);
  if (existing) return existing;
  const free = slots.find((slot) => !slot.pool_id);
  if (!free) return null;
  free.pool_id = entry.id;
  free.enabled = false;
  return free;
}

/**
 * 开启一份素材：绑定到该类型下一个空闲槽位。
 *
 * 开启顺序＝槽位顺序＝运行期 <Picture 0>、<Picture 1> 的编号顺序。
 * 达上限时不开，并说明为什么。
 *
 * @param {object} shot 当前分镜
 * @param {object} entry 素材池条目
 * @returns {{ok: boolean, slot?: object, index?: number, reason?: string}}
 */
export function enableMaterialSlot(shot, entry) {
  const kind = entry?.kind ?? "image";
  const group = assetGroupForKind(kind);
  const slots = shot?.assets?.[group];
  if (!Array.isArray(slots)) return { ok: false, reason: "素材位不可用" };
  const existing = slots.find((slot) => slot.pool_id === entry.id);
  if (existing?.enabled) return { ok: true, slot: existing, index: slots.indexOf(existing) };
  const limit = REFERENCE_SLOT_LIMITS[group] ?? slots.length;
  const enabledCount = slots.filter((slot) => slot.enabled && slot.pool_id).length;
  if (enabledCount >= limit) {
    const label = group === "images" ? "图片" : group === "videos" ? "视频" : "声音";
    return { ok: false, reason: `本镜${label}参考已达 ${limit} 个（节点上限）` };
  }
  if (countEnabledReferences(shot) >= MAX_REFERENCE_FILES_TOTAL) {
    return { ok: false, reason: `本镜参考素材合计已达 ${MAX_REFERENCE_FILES_TOTAL} 个（节点上限）` };
  }
  // 同一份素材不能占两个槽位：先从旧位置摘掉。
  releaseMaterialSlot(shot, entry.id);
  const target = slots[enabledCount];
  if (!target) return { ok: false, reason: "素材位已满" };
  if (target.pool_id) {
    // 目标位置被「绑了但没开启」的素材占着：把它挪到后面的空位去。
    const free = slots.findIndex((slot, index) => index > enabledCount && !slot.pool_id);
    if (free < 0) return { ok: false, reason: "素材位已满" };
    slots[free] = target;
  }
  slots[enabledCount] = {
    pool_id: entry.id,
    enabled: true,
    include_audio: Boolean(target.include_audio),
  };
  return { ok: true, slot: slots[enabledCount], index: enabledCount };
}

/**
 * 本镜已开启的素材（按槽位顺序＝开启顺序）。
 *
 * @param {object} state 总控台状态
 * @param {object} shot 当前分镜
 * @param {string} [kind] 只看某类素材：image / video / audio；留空＝全部
 * @returns {Array<object>} 素材池条目
 */
export function enabledMaterials(state, shot, kind = "") {
  const groups = kind
    ? [assetGroupForKind(kind)]
    : ["images", "videos", "audios"];
  const result = [];
  for (const group of groups) {
    for (const slot of shot?.assets?.[group] ?? []) {
      if (!slot.enabled || !slot.pool_id) continue;
      const entry = poolEntryById(state, slot.pool_id);
      if (entry) result.push(entry);
    }
  }
  return result;
}

/**
 * 「@文件名」自动启用素材开关。
 *
 * 提示词里出现的 @别名 / @文件名，会自动：
 *   1. 把对应素材挂到当前分镜的第一个空闲素材位；
 *   2. 打开该素材位的「参与本次生成」开关。
 */
export function applyMentionActivation(state, shot) {
  if (!shot) return [];
  const tokens = mentionTokens(shot.prompt_text);
  // 全局提示词里的 @素材 对所有镜头生效。
  for (const token of mentionTokens(state?.globals?.prompt_text)) tokens.add(token);
  if (!tokens.size) return [];
  const touched = [];
  for (const token of tokens) {
    const entry = poolEntryByAlias(state, token);
    if (!entry) continue;
    // 走统一的开启入口：开启顺序＝槽位顺序＝运行期的 <Picture N> 编号顺序。
    const result = enableMaterialSlot(shot, entry);
    if (!result.ok) continue;
    touched.push(entry.id);
  }
  return touched;
}

export function shotMentions(state, shot) {
  const result = [];
  for (const kind of ["images", "videos", "audios"]) {
    for (const slot of shot?.assets?.[kind] ?? []) {
      const entry = poolEntryById(state, slot.pool_id);
      if (!entry) continue;
      result.push({
        ...entry,
        // 高亮要按**规范化**别名匹配：提示词里写的是运行期认的那个名字。
        alias: `@${aliasKey(aliasWithoutAt(entry.alias))}`,
        kind: entry.kind ?? kind,
        slot,
        enabled: Boolean(slot.enabled),
      });
    }
  }
  return result;
}

export function mentionFragment(input) {
  const cursor = input.selectionStart ?? input.value.length;
  const left = input.value.slice(0, cursor);
  const match = left.match(/@[^\s，。；;：:！？!?,、\n]*$/);
  if (!match) return null;
  return { start: cursor - match[0].length, end: cursor, query: match[0].slice(1) };
}

export function renderMentionHighlight(input, overlay, mentions) {
  const text = input.value;
  const sorted = [...mentions].sort((a, b) => String(b.alias).length - String(a.alias).length);
  overlay.replaceChildren();
  let cursor = 0;
  while (cursor < text.length) {
    if (text[cursor] !== "@") {
      const next = text.indexOf("@", cursor);
      overlay.append(document.createTextNode(text.slice(cursor, next < 0 ? text.length : next)));
      cursor = next < 0 ? text.length : next;
      continue;
    }
    const mention = sorted.find((candidate) => text.startsWith(candidate.alias, cursor));
    if (mention) {
      overlay.append(el("span", `valid ${mention.kind}`, mention.alias));
      cursor += mention.alias.length;
      continue;
    }
    const match = text.slice(cursor).match(/^@[^\s，。；;：:！？!?,、\n]*/)?.[0] || "@";
    overlay.append(el("span", "invalid", match));
    cursor += match.length;
  }
  if (text.endsWith("\n")) overlay.append(document.createTextNode("\n "));
  overlay.scrollTop = input.scrollTop;
  overlay.scrollLeft = input.scrollLeft;
}

/* ------------------------------------------------------------------------ */
/* 浮层菜单                                                                  */
/* ------------------------------------------------------------------------ */

/** 当前打开的浮层菜单：界面重画时要把它们都收掉，否则会剩下没人管的孤儿菜单。 */
const openOverlays = new Set();

/**
 * 把所有浮层菜单收起来。
 *
 * 界面重画（renderEditor 等）会把输入框连同菜单一起换掉，
 * 菜单却挂在 body 上——不收就会变成孤儿，还挡在界面前面。
 */
export function closeAllOverlays() {
  for (const item of [...openOverlays]) item.hide();
  openOverlays.clear();
}

/**
 * 把下拉菜单挂到 body 上、按锚点定位（fixed）。
 *
 * 为什么必须提出去（用户实测：全局提示词的 @素材 清单被压在「主体参考」下面）：
 *   · 提示词框的包裹层 .h3sd-prompt-wrap 是 isolation:isolate，自成一个层叠上下文，
 *     菜单的 z-index 只在它自己那一小块里生效；后面的面板按文档顺序画，
 *     会直接盖在菜单上面。
 *   · .h3sd-editor / .h3sd-assets 又是 overflow:auto，
 *     绝对定位的菜单超出容器就被裁掉。
 * 挂到 body + position:fixed 之后，这两种遮挡都躲开了；
 * z-index 再抬到 .h3sd-page（1000000）之上，整个工作台都压得住。
 *
 * @param {HTMLElement} anchor 锚点（输入框 / 触发按钮）
 * @param {HTMLElement} menu 菜单元素
 * @param {object} [options]
 * @param {number} [options.gap] 锚点与菜单的间距（px）
 * @param {number} [options.inset] 菜单左右各收进多少（px）
 * @param {number} [options.maxHeight] 菜单最大高度（px）
 * @returns {{show: Function, hide: Function, isOpen: Function, reposition: Function}}
 */
export function overlayMenu(anchor, menu, options = {}) {
  const { gap = 5, inset = 0, maxHeight = 240 } = options;
  let open = false;

  /** 按锚点摆好：默认挂在下方，下方放不下就翻到上方。 */
  function place() {
    if (!open) return;
    const rect = anchor.getBoundingClientRect();
    /* 锚点已经滚出视口：菜单跟着没意义，直接收掉。 */
    if (rect.bottom < 0 || rect.top > window.innerHeight) {
      hide();
      return;
    }
    const width = Math.max(160, rect.width - inset * 2);
    const left = Math.min(Math.max(8, rect.left + inset), Math.max(8, window.innerWidth - width - 8));
    menu.style.width = `${width}px`;
    menu.style.left = `${left}px`;
    const below = window.innerHeight - rect.bottom - gap - 8;
    const above = rect.top - gap - 8;
    const flip = below < 120 && above > below;
    const room = Math.max(120, Math.min(flip ? above : below, maxHeight));
    menu.style.maxHeight = `${room}px`;
    menu.style.top = flip ? "auto" : `${rect.bottom + gap}px`;
    menu.style.bottom = flip ? `${window.innerHeight - rect.top + gap}px` : "auto";
  }

  function show() {
    if (!menu.isConnected) document.body.appendChild(menu);
    open = true;
    menu.hidden = false;
    openOverlays.add(controller);
    place();
    /* 容器滚动、窗口变化时，菜单要跟着锚点走。 */
    document.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
  }

  function hide() {
    open = false;
    menu.hidden = true;
    openOverlays.delete(controller);
    document.removeEventListener("scroll", place, true);
    window.removeEventListener("resize", place);
    /* 界面上的东西被换掉时，菜单也别留在 body 里占地方。 */
    menu.remove();
  }

  const controller = {
    show,
    hide,
    isOpen: () => open,
    reposition: place,
  };
  /* 菜单已经脱离工作台那一层：别让事件继续往上传到 ComfyUI 的画布上。 */
  menu.addEventListener("pointerdown", (event) => event.stopPropagation());
  return controller;
}

/* ------------------------------------------------------------------------ */
/* 提示词输入框（带 @ 高亮与提及菜单）                                       */
/* ------------------------------------------------------------------------ */

/**
 * 造一个带 @ 高亮与自动绑定的提示词输入框。
 *
 * 结构：透明 textarea（真正输入、真正画光标）+ 镜像高亮层（画可见文字）。
 * 两层必须逐像素同盒子：宽度差 1px 就会让断行点错位，光标就会跑到文字外面。
 *
 * 高度会**随换行自动增高**（autoGrow）：基础高度是一行，
 * 写满几行就长到几行，@ 高亮镜像层跟着一起长。
 *
 * @param {object} options
 * @param {string} options.value 当前文本
 * @param {string} options.placeholder 占位文案
 * @param {() => Array} options.mentions 当前可用的 @素材（用于高亮）
 * @param {() => Array} options.candidates 提及菜单里的候选素材
 * @param {(value: string) => void} options.onChange 文本变化回调
 * @param {() => void} [options.onCommit] 需要落盘时调用（插入提及之后）
 * @param {boolean} [options.compact] 是否用全局提示词的小号样式
 * @param {boolean} [options.autoGrow] 是否随换行自动增高（默认开）
 * @param {number} [options.rows] 文本框的初始行数（默认 1 行＝与下拉框等高）
 * @returns {object} {wrap, input, refresh, renderMenu}
 */
export function promptBox({
  value = "",
  placeholder = "",
  mentions = () => [],
  candidates = () => [],
  onChange = null,
  onCommit = null,
  compact = false,
  autoGrow = true,
  rows = 1,
} = {}) {
  const wrap = el("div", "h3sd-prompt-wrap");
  const overlay = el("div", "h3sd-highlight");
  const input = el("textarea", compact ? "h3sd-prompt h3sd-prompt-global" : "h3sd-prompt");
  input.value = value ?? "";
  input.placeholder = placeholder;
  /* 初始行数决定空框的默认高度：textarea 默认 2 行，会比旁边的下拉框高一截。
     一行起步＝34px，与下拉框、输入框等高。 */
  input.rows = Math.max(1, Number(rows) || 1);
  const menu = el("div", "h3sd-mentions");
  menu.hidden = true;
  /* 菜单提到 body 上画：留在 wrap 里会被后面的面板压住，也会被编辑区的 overflow 裁掉。 */
  const popup = overlayMenu(input, menu, { gap: 5, inset: 10, maxHeight: 230 });
  wrap.append(overlay, input);

  /* 镜像层要和 textarea 完全同盒子，否则断行点不同，光标就会和可见文字错位。
     宽度按 clientWidth（含内边距、不含滚动条槽）反推，保证两层的文字可用宽度一致；
     高度同理，滚动条出现时 textarea 的可视区会变矮，镜像层要跟着变。 */
  const syncBox = () => {
    const width = input.clientWidth;
    const height = input.clientHeight;
    if (!width || !height) {
      // 还没进 DOM，量不到尺寸：交回 CSS 默认值，等 ResizeObserver 首次回调再同步
      overlay.style.width = "";
      overlay.style.height = "";
      return;
    }
    const cs = getComputedStyle(input);
    const borderX = parseFloat(cs.borderLeftWidth) + parseFloat(cs.borderRightWidth);
    const borderY = parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth);
    overlay.style.width = `${width + borderX}px`;
    overlay.style.height = `${height + borderY}px`;
    overlay.style.padding = cs.padding;
    overlay.style.overflowWrap = cs.overflowWrap;
    /* 字面（字号 / 行高 / 字族）也必须一模一样：字号差一点，断行点就不同，
       含 @别名 的那一行会整行横移，光标会跑到文字外面。 */
    overlay.style.fontSize = cs.fontSize;
    overlay.style.lineHeight = cs.lineHeight;
    overlay.style.fontFamily = cs.fontFamily;
  };
  /* 滚动也必须同步：textarea 一滚动（滚轮、方向键、输入时浏览器自动把光标滚进视野），
     镜像层不跟就会上下错开，文字停在一处、光标跑到另一处。 */
  const syncScroll = () => {
    overlay.scrollTop = input.scrollTop;
    overlay.scrollLeft = input.scrollLeft;
  };
  /* 随换行自动增高：基础高度一行，写满几行长到几行。 */
  const grow = () => {
    if (!autoGrow) return;
    input.style.height = "auto";
    const needed = input.scrollHeight;
    if (!needed) {
      input.style.height = "";
      return;
    }
    const cs = getComputedStyle(input);
    const borderY = parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth);
    input.style.height = `${needed + borderY}px`;
  };
  const refresh = () => {
    grow();
    syncBox();
    renderMentionHighlight(input, overlay, mentions());
    syncScroll();
  };
  /* 一次手势只插入一次：mousedown 里已经插过，随后到达的 click 就被挡掉。 */
  let committed = false;
  /**
   * 把选中的素材别名插进提示词。
   *
   * 插进去的是**规范化**别名（空格/标点换成下划线）——运行期的别名表
   * 就是这么算的，插别的名字，@引用会静默失效。
   */
  const commitMention = (entry, fragment) => {
    if (committed) return;
    committed = true;
    const alias = `@${aliasKey(aliasWithoutAt(entry.alias))}`;
    const before = input.value.slice(0, fragment.start);
    const after = input.value.slice(fragment.end);
    input.value = `${before}${alias}${after}`;
    const caret = before.length + alias.length;
    onChange?.(input.value);
    refresh();
    popup.hide();
    onCommit?.();
    // 焦点与光标还给输入框：用户可以接着往下写。
    input.focus({ preventScroll: true });
    input.setSelectionRange(caret, caret);
  };
  const renderMenu = () => {
    const fragment = mentionFragment(input);
    if (!fragment) {
      popup.hide();
      return;
    }
    const query = fragment.query.toLowerCase();
    const bound = mentions();
    const list = candidates();
    const matched = list.filter((entry) => {
      const alias = aliasKey(aliasWithoutAt(entry.alias)).toLowerCase();
      return !query || alias.includes(query) || String(entry.filename).toLowerCase().includes(query);
    });
    if (!matched.length) {
      popup.hide();
      return;
    }
    menu.replaceChildren();
    committed = false;
    matched.slice(0, 40).forEach((entry) => {
      const item = button("h3sd-mention", "", () => commitMention(entry, fragment));
      /* 候选按下时**别让输入框失焦**（用户实测：文件名一个字符都打不出来）。
       *
       * 失焦会触发 blur 把菜单关掉；机器慢的时候 mouseup 落在菜单关掉之后，
       * click 事件就落空了——插入逻辑一次都没跑过。
       * 所以这里：mousedown 里 preventDefault（焦点留在输入框）＋当场插入，
       * click 只留一个兜底（键盘触发时没有 mousedown）。
       */
      item.addEventListener("mousedown", (event) => {
        event.preventDefault();
        commitMention(entry, fragment);
      });
      const media = el("span", "h3sd-mention-media");
      if (entry.kind === "image") {
        const image = el("img");
        image.src = viewUrl(entry.filename);
        image.alt = entry.alias;
        media.appendChild(image);
      } else if (entry.kind === "video") {
        const video = el("video");
        video.src = viewUrl(entry.filename);
        video.muted = true;
        media.appendChild(video);
      } else {
        media.append(el("span", "", "♪"));
      }
      const copy = el("span");
      copy.append(el("strong", "", `@${aliasKey(aliasWithoutAt(entry.alias))}`));
      copy.append(el("small", "", entry.filename));
      const mark = bound.some((item2) => item2.id === entry.id) ? "已绑定" : "未绑定";
      item.append(media, copy, el("small", "", mark));
      menu.appendChild(item);
    });
    popup.show();
  };

  input.addEventListener("input", () => {
    onChange?.(input.value);
    refresh();
    renderMenu();
  });
  input.addEventListener("scroll", syncScroll);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") popup.hide();
  });
  /* 失焦就收菜单。
   *
   * 这里**不能**再挂延时关闭：候选按下时已经 preventDefault 过，焦点本来
   * 就不会离开输入框；一旦这里还延时关菜单，机器慢的时候 mouseup 落在
   * 菜单关掉之后，click 就落空了，文件名一个字符都打不出来。
   */
  input.addEventListener("blur", () => { popup.hide(); });
  // 用户拖 textarea 下沿改高度、或滚动条出现导致可用宽度变化时，镜像层要重新对齐
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(() => {
      syncBox();
      syncScroll();
    }).observe(input);
  }
  refresh();
  return { wrap, input, refresh, renderMenu };
}

/**
 * 造一个「分段提示词」的行表格。
 *
 * 每行 = [起始秒][结束秒][提示词][＋行][删行]。
 * 时间的规矩：
 *   · 首行的起始秒固定 0，不可编辑；
 *   · 末行的结束秒固定＝本镜时长，不可编辑（编辑由分镜时长决定）；
 *   · 第 i 行的结束秒与第 i+1 行的起始秒是同一个边界，改一边另一边跟着动；
 *   · 所有秒数钳制在 [0, 本镜时长]，步进 0.1 秒。
 *
 * @param {object} options
 * @param {Array} options.rows 现有的分行提示词
 * @param {number} options.duration 本镜时长（秒）
 * @param {() => Array} options.mentions 当前可用的 @素材
 * @param {() => Array} options.candidates 提及菜单里的候选素材
 * @param {(rows: Array) => void} options.onChange 行内容变化回调
 * @param {() => void} [options.onCommit] 需要落盘时调用
 * @returns {object} {wrap, refresh}
 */
export function promptRowBox({
  rows = [],
  duration = 5,
  mentions = () => [],
  candidates = () => [],
  onChange = null,
  onCommit = null,
} = {}) {
  const wrap = el("div", "h3sd-prompt-rows");
  const list = el("div", "h3sd-prompt-row-list");
  wrap.append(list);
  const max = Math.max(0, Number(duration) || 0);
  const local = (Array.isArray(rows) && rows.length ? rows : [{ start: 0, end: max, text: "" }])
    .map((row) => ({
      start: Number(row?.start ?? 0) || 0,
      end: row?.end === null || row?.end === undefined ? max : Number(row.end) || 0,
      text: String(row?.text ?? ""),
    }));
  /** 每行的 DOM 引用：改时间时只改数值，不重建整张表（否则光标会丢）。 */
  const rowNodes = [];

  const clamp = (value) => Math.min(max, Math.max(0, roundSeconds(Number(value) || 0)));
  const emit = () => onChange?.(local.map((row) => ({ ...row })));

  /** 改第 index 行的起始秒：它是与上一行共享的那个边界。 */
  const setStart = (index, raw) => {
    const value = clamp(raw);
    local[index].start = value;
    if (index > 0) local[index - 1].end = Math.max(local[index - 1].start, value);
    if (local[index].end < value) local[index].end = value;
    refreshNumbers();
    emit();
    onCommit?.();
  };
  /** 改第 index 行的结束秒：它是与下一行共享的那个边界。 */
  const setEnd = (index, raw) => {
    const value = Math.max(local[index].start, clamp(raw));
    local[index].end = value;
    if (index + 1 < local.length) local[index + 1].start = value;
    refreshNumbers();
    emit();
    onCommit?.();
  };

  const refreshNumbers = () => {
    rowNodes.forEach((node, index) => {
      if (!local[index]) return;
      node.start.value = String(local[index].start);
      node.end.value = String(local[index].end);
    });
  };

  /** 在第 index 行后面插一行：把这一行的时间对半分，前半留给原行、后半给新行。 */
  const addRow = (index) => {
    const row = local[index];
    const start = row.start;
    const end = row.end === null ? max : row.end;
    const mid = roundSeconds((start + end) / 2);
    const canSplit = mid > start && mid < end;
    row.end = canSplit ? mid : end;
    local.splice(index + 1, 0, { start: canSplit ? mid : end, end, text: "" });
    renderRows();
    emit();
    onCommit?.();
  };

  /** 删掉一行：它占的那段时间并进上一行，末行仍然结束在本镜时长。 */
  const removeRow = (index) => {
    if (local.length <= 1) return;
    const removed = local[index];
    local.splice(index, 1);
    if (index < local.length && index > 0) {
      local[index - 1].end = removed.end === null ? max : removed.end;
    }
    local[0].start = 0;
    for (let i = 0; i < local.length - 1; i += 1) local[i + 1].start = local[i].end;
    local[local.length - 1].end = max;
    renderRows();
    emit();
    onCommit?.();
  };

  function renderRows() {
    list.replaceChildren();
    rowNodes.length = 0;
    local.forEach((row, index) => {
      const node = el("div", "h3sd-prompt-row");
      const start = el("input", "h3sd-input h3sd-num");
      start.type = "number";
      start.step = "0.1";
      start.min = "0";
      start.max = String(max);
      start.value = String(row.start);
      start.setAttribute("aria-label", `第 ${index + 1} 行起始秒`);
      const end = el("input", "h3sd-input h3sd-num");
      end.type = "number";
      end.step = "0.1";
      end.min = "0";
      end.max = String(max);
      end.value = String(row.end);
      end.setAttribute("aria-label", `第 ${index + 1} 行结束秒`);
      if (index === 0) {
        start.readOnly = true;
        start.title = "首行的起始秒固定为 0";
      } else {
        start.title = "与上一行共享的时间点：改这里，上面那行的结束秒跟着变";
      }
      if (index === local.length - 1) {
        end.readOnly = true;
        end.title = "末行的结束秒由分镜时长决定";
      } else {
        end.title = "与下一行共享的时间点：改这里，下面那行的起始秒跟着变";
      }
      start.addEventListener("change", () => setStart(index, start.value));
      end.addEventListener("change", () => setEnd(index, end.value));
      const box = promptBox({
        value: row.text,
        mentions,
        candidates,
        autoGrow: true,
        onChange: (value) => {
          row.text = value;
          emit();
        },
        onCommit,
      });
      const addButton = button("h3sd-mini", "＋行", () => addRow(index));
      addButton.title = "在本格后面加一行：这一格的时间会拆成两半";
      const removeButton = button("h3sd-mini danger", "删行", () => removeRow(index));
      removeButton.title = "删掉这一行：它的时间并进上一行";
      removeButton.disabled = local.length <= 1;
      const startCell = el("div", "h3sd-prompt-cell");
      startCell.append(start);
      if (index === 0) startCell.append(hintIcon("首行的起始秒固定为 0"));
      const endCell = el("div", "h3sd-prompt-cell");
      endCell.append(end);
      if (index === local.length - 1) endCell.append(hintIcon("末行的结束秒由分镜时长决定"));
      const actions = el("div", "h3sd-prompt-row-actions");
      actions.append(addButton, removeButton);
      node.append(startCell, endCell, box.wrap, actions);
      list.appendChild(node);
      rowNodes.push({ start, end });
    });
  }

  renderRows();
  return { wrap, refresh: refreshNumbers };
}

/* ------------------------------------------------------------------------ */
/* 节点与文件                                                                */
/* ------------------------------------------------------------------------ */
/**
 * 告诉前端「这张图被我们改了」。
 *
 * ComfyUI 前端不是随时把工作流写盘的：它只在自己捕捉到图变化之后才会
 *   ① 把工作流标记成「已改动」（isModified）；
 *   ② 派发 graphChanged 事件 → 512ms 防抖后把整张图序列化进本地草稿，
 *      刷新页面时恢复用的就是这份草稿。
 * 而我们这套界面是「代码里直接改隐藏 widget」，前端那套捕捉逻辑看不见：
 * 改完页面里看着是对的，刷新一下又退回旧状态——删掉的素材会冒回来。
 *
 * 所以这里按前端的原生口径补发画布变更事件（前端自己在 document 上监听
 * 这两个子类型：before-change 记一次变更计数，after-change 计数归零时
 * 立刻把当前图收进 activeState），再兜底通知一次 graphChanged。
 *
 * @param {object} node 改状态的节点
 * @returns {boolean} 是否至少用上了一种通知方式
 */
export function notifyGraphChanged(node) {
  const graph = node?.graph ?? null;
  try {
    if (typeof document !== "undefined" && typeof CustomEvent === "function") {
      document.dispatchEvent(
        new CustomEvent("litegraph:canvas", { detail: { subType: "before-change" } }),
      );
      document.dispatchEvent(
        new CustomEvent("litegraph:canvas", { detail: { subType: "after-change" } }),
      );
    } else {
      graph?.change?.(true);
    }
  } catch (error) {
    console.warn("[H3SD] 通知前端图变更失败", error);
  }
  try {
    // 兜底：直接喊一嗓子「图变了」，让前端的防抖保存把当前图写进草稿。
    globalThis.comfyAPI?.api?.api?.dispatchCustomEvent?.("graphChanged", null);
  } catch (error) {
    console.warn("[H3SD] 通知前端图变更失败", error);
  }
  return true;
}

export function setWidget(node, state) {
  const widget = node.widgets?.find((item) => item.name === "ui_state");
  if (!widget) return;
  widget.value = JSON.stringify(state);
  widget.callback?.(widget.value);
  node.graph?.setDirtyCanvas?.(true, true);
  // 光改 widget 前端不知道，状态就存不下来（刷新后回退）。
  notifyGraphChanged(node);
}

export function viewUrl(filename) {
  const clean = String(filename ?? "").replaceAll("\\", "/");
  if (!clean) return "";
  const parts = clean.split("/");
  const name = parts.pop();
  const subfolder = parts.join("/");
  const query = new URLSearchParams({ filename: name, type: "input" });
  if (subfolder) query.set("subfolder", subfolder);
  return api.apiURL(`/view?${query.toString()}`);
}

export function outputViewUrl(item) {
  const filename = String(item?.filename || item?.name || "");
  if (!filename) return "";
  const query = new URLSearchParams({
    filename,
    subfolder: String(item?.subfolder || ""),
    type: String(item?.type || "output"),
  });
  return api.apiURL(`/view?${query.toString()}`);
}

/**
 * 判断文件属于哪种素材类型（image / video / audio）。
 * 优先看扩展名，其次看浏览器给的 MIME。
 */
export function detectMediaKind(name, mime = "") {
  const lower = String(name ?? "").toLowerCase();
  if (/\.(mp4|webm|mov|mkv|m4v|avi|mpeg|mpg)$/.test(lower)) return "video";
  if (/\.(mp3|wav|ogg|flac|m4a|aac|opus|wma)$/.test(lower)) return "audio";
  if (/\.(png|jpe?g|gif|webp|bmp|avif|svg|tiff?)$/.test(lower)) return "image";
  const type = String(mime ?? "").toLowerCase();
  if (type.startsWith("video/")) return "video";
  if (type.startsWith("audio/")) return "audio";
  if (type.startsWith("image/")) return "image";
  return "image";
}

/**
 * 上传一个素材到 ComfyUI 输入目录。
 *
 * @param {File} file
 * @param {string} kind 期望的类型；留空则按文件名/MIME 自动判断。
 * @param {string} subfolder 输入目录下的子目录；留空＝直接落在输入目录根。
 *   素材库上传会传 ``H3ShotDirector/<项目名>/``，让本项目造出来的文件集中在一起，
 *   面板上就能按路径区分「删除」（删盘）与「移出」（不动磁盘）。
 * @returns {Promise<{filename: string, kind: string, alias: string, type: string}>}
 */
export async function uploadAsset(file, kind = "", subfolder = "") {
  const body = new FormData();
  body.append("image", file, file.name);
  body.append("type", "input");
  body.append("overwrite", "true");
  if (subfolder) body.append("subfolder", String(subfolder));
  const response = await api.fetchApi("/upload/image", { method: "POST", body });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(`上传失败：${response.status}`);
  const name = payload?.name ? `${payload.subfolder ? `${payload.subfolder}/` : ""}${payload.name}` : "";
  if (!name) throw new Error("上传接口没有返回文件名");
  const resolved = kind || detectMediaKind(name, file.type);
  return {
    filename: name,
    kind: resolved,
    alias: filenameAlias(name, "素材"),
    type: payload?.type ?? resolved,
  };
}
/**
 * 把文件名改成不重名的：重名就加 _1 / _2。
 *
 * @param {string} name 原文件名
 * @param {Set<string>} used 已经占用的文件名
 * @returns {string} 不重名的文件名
 */
export function uniqueFileName(name, used) {
  const base = String(name ?? "素材");
  if (!used.has(base)) return base;
  const dot = base.lastIndexOf(".");
  const stem = dot > 0 ? base.slice(0, dot) : base;
  const suffix = dot > 0 ? base.slice(dot) : "";
  let index = 1;
  let candidate = `${stem}_${index}${suffix}`;
  while (used.has(candidate)) {
    index += 1;
    candidate = `${stem}_${index}${suffix}`;
  }
  return candidate;
}

/**
 * 上传一个文件进素材池：重名去重 → 复制进项目文件夹 → 写入素材池。
 *
 * 左栏（关键帧 / 参考素材区）与素材库**共用这一条流程**，行为从此一致：
 * 都会复制进项目文件夹、都会重名自动加 _1 / _2、都会进素材池。
 *
 * @param {File} file 用户选的文件
 * @param {object} options
 * @param {string} options.kind 期望类型（image / video / audio）；留空＝自动判断
 * @param {string} options.subfolder 输入目录下的子目录（项目目录）
 * @param {Array} options.pool 现有素材池条目
 * @returns {Promise<{entry: object, pool: Array}>} 新增（或复用）的条目与新的素材池
 */
export async function uploadIntoPool(file, options = {}) {
  const { kind = "", subfolder = "", pool = [] } = options;
  const used = new Set(
    pool.map((entry) => String(entry?.filename ?? "").split("/").pop()),
  );
  const name = uniqueFileName(file?.name ?? "素材", used);
  const renamed =
    name === file?.name
      ? file
      : new File([file], name, {
          type: file.type,
          lastModified: file.lastModified || Date.now(),
        });
  const uploaded = await uploadAsset(renamed, kind, subfolder);
  const existing = pool.find((entry) => entry.filename === uploaded.filename);
  if (existing) return { entry: existing, pool: [...pool] };
  const entry = {
    id: `m${Date.now().toString(36)}`,
    kind: uploaded.kind,
    filename: uploaded.filename,
    alias: uploaded.alias,
    duration_seconds: 0,
    added_at: "",
  };
  return { entry, pool: [...pool, entry] };
}


/* ------------------------------------------------------------------------ */
/* HTTP 客户端                                                               */
/* ------------------------------------------------------------------------ */
export async function h3sdGet(path) {
  const response = await api.fetchApi(path, { headers: { Accept: "application/json" } });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload?.ok === false) {
    throw new Error(payload?.error || `请求失败：${response.status}`);
  }
  return payload;
}

export async function h3sdPost(path, body) {
  const response = await api.fetchApi(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok && response.status !== 207) {
    throw new Error(payload?.error || `请求失败：${response.status}`);
  }
  if (payload?.ok === false && !payload?.failed) {
    throw new Error(payload?.error || "请求失败");
  }
  return payload;
}

/**
 * 当前项目的素材子目录（``H3ShotDirector/<项目名>``）。
 *
 * 命名规则只有后端一份（``control_desk_materials.project_subdir``），
 * 前端不自己清洗，免得两套正则漂移。
 *
 * 本项目上传的文件都落在这个子目录里，于是素材库就能按路径区分：
 * 落在这里的＝本项目产物＝可删；用户自己放在输入目录里的＝只移出、不删盘。
 *
 * @param {string} project 项目名
 * @returns {Promise<string>} 子目录（相对 ComfyUI 输入目录）
 */
export async function projectMaterialSubdir(project = "") {
  const query = new URLSearchParams({ project: String(project ?? "") });
  const payload = await h3sdGet(`/h3sd/materials/project-subdir?${query.toString()}`);
  return String(payload?.subfolder ?? "");
}

/* ------------------------------------------------------------------------ */
/* 统一样式                                                                  */
/* ------------------------------------------------------------------------ */
export function injectStyles(css) {
  if (document.getElementById(STYLE_ID)) {
    const existing = document.getElementById(STYLE_ID);
    existing.textContent = `${existing.textContent}\n${css}`;
    return existing;
  }
  const style = el("style");
  style.id = STYLE_ID;
  style.textContent = css;
  document.head.appendChild(style);
  return style;
}

/* ------------------------------------------------------------------------ */
/* 弹层公共样式                                                              */
/* ------------------------------------------------------------------------ */
const MODAL_STYLE_ID = "h3sd-modal-style";

/**
 * 注入弹层公共样式（遮罩、标题栏、工具条、按钮）。
 * 成片库与批量导入是两块独立面板，谁先打开都可能。
 * 因此公共外壳必须单独成块，不能寄生在其中一块面板的样式里。
 */
export function ensureModalStyles() {
  if (document.getElementById(MODAL_STYLE_ID)) return;
  const style = el("style");
  style.id = MODAL_STYLE_ID;
  style.textContent = `
    .h3sd-modal{position:fixed;inset:0;z-index:1000002;display:grid;place-items:center;padding:24px;background:#05090dcc;backdrop-filter:blur(8px)}
    .h3sd-modal *{box-sizing:border-box}
    .h3sd-modal-head{display:flex;align-items:center;justify-content:space-between;padding:14px 18px;border-bottom:1px solid #2b3f4c;background:#141f28}
    .h3sd-modal-head h2{margin:0;font-size:16px}
    .h3sd-modal-head small{color:#8fa2ae;margin-left:10px}
    .h3sd-modal-tools{display:flex;gap:8px;align-items:center;padding:12px 18px;border-bottom:1px solid #263846;background:#101820;flex-wrap:wrap}
    .h3sd-modal-tools input[type=search],.h3sd-modal-tools select{border:1px solid #314754;border-radius:6px;background:#121c24;color:#edf2f4;padding:8px 10px;outline:none}
    .h3sd-modal-tools input[type=search]{min-width:240px;flex:1}
    .h3sd-modal-foot{display:flex;align-items:center;gap:10px;padding:12px 18px;border-top:1px solid #2b3f4c;background:#121b23}
    .h3sd-modal-foot small{color:#8fa2ae;margin-right:auto}
    .h3sd-modal-empty{grid-column:1/-1;padding:40px;text-align:center;color:#8fa2ae}
    .h3sd-confirm-card{width:min(460px,calc(100vw - 48px));display:grid;grid-template-rows:auto auto auto;border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}
    .h3sd-confirm-body{padding:18px;font-size:13px;line-height:1.7;color:#c6d4db;white-space:pre-wrap}
    .h3sd-btn{border:1px solid #416174;border-radius:7px;background:#1d2f3a;color:#edf2f4;padding:8px 14px;cursor:pointer}
    .h3sd-btn.primary{background:#d18a4a;border-color:#d18a4a;color:#101820;font-weight:700}
    .h3sd-btn.danger{border-color:#8a4a4a;color:#f0a0a0}
    .h3sd-btn[disabled]{opacity:.5;cursor:not-allowed}
  `;
  document.head.appendChild(style);
}

/**
 * 面板内确认框。
 *
 * 不用 window.confirm：原生确认框会阻塞整个 ComfyUI 前端，
 * 在工作台里尤其突兀，而且自动化工具点不掉它。
 * @returns {Promise<boolean>} 用户点「确定」为 true，点取消或点遮罩为 false
 */
export function confirmDialog({
  title = "确认操作",
  message = "",
  confirmText = "确定",
  cancelText = "取消",
  danger = false,
} = {}) {
  ensureModalStyles();
  return new Promise((resolve) => {
    const overlay = el("div", "h3sd-modal");
    const card = el("section", "h3sd-confirm-card");
    const head = el("header", "h3sd-modal-head");
    head.append(el("h2", "", title));
    const body = el("div", "h3sd-confirm-body", message);
    const foot = el("footer", "h3sd-modal-foot");
    const close = (result) => {
      overlay.remove();
      resolve(result);
    };
    const cancel = button("h3sd-btn", cancelText, () => close(false));
    const ok = button(`h3sd-btn ${danger ? "danger" : "primary"}`, confirmText, () => close(true));
    foot.append(el("small", "", ""));
    if (cancelText) foot.append(cancel);
    foot.append(ok);
    card.append(head, body, foot);
    overlay.appendChild(card);
    overlay.addEventListener("pointerdown", (event) => {
      if (event.target === overlay) close(false);
    });
    document.body.appendChild(overlay);
    ok.focus?.();
  });
}

/**
 * 面板内提示框（没有取消按钮）。
 * @returns {Promise<boolean>} 点掉即 true
 */
export function alertDialog({ title = "提示", message = "", confirmText = "知道了" } = {}) {
  return confirmDialog({ title, message, confirmText, cancelText: null });
}

/**
 * 面板内**三选一**弹窗。
 *
 * 「有未保存的改动」需要用户明确表态：保存 / 不保存 / 取消，
 * 两按钮的 confirmDialog 表达不了，所以单独做一个。
 *
 * @param {object} options
 * @param {string} options.title 标题
 * @param {string} options.message 正文
 * @param {Array<{id: string, label: string, kind?: string}>} options.choices 按钮（按顺序渲染）
 * @returns {Promise<string|null>} 选中的 id；点遮罩或按 Esc 返回 null（=取消）
 */
export function choiceDialog({ title = "请选择", message = "", choices = [] } = {}) {
  ensureModalStyles();
  return new Promise((resolve) => {
    const overlay = el("div", "h3sd-modal");
    const card = el("section", "h3sd-confirm-card");
    const head = el("header", "h3sd-modal-head");
    head.append(el("h2", "", title));
    const body = el("div", "h3sd-confirm-body", message);
    const foot = el("footer", "h3sd-modal-foot");
    const close = (result) => {
      overlay.remove();
      resolve(result);
    };
    foot.append(el("small", "", ""));
    for (const item of choices) {
      const kind = String(item?.kind ?? "");
      const className = kind ? `h3sd-btn ${kind}` : "h3sd-btn";
      foot.append(button(className, String(item?.label ?? ""), () => close(String(item?.id ?? ""))));
    }
    card.append(head, body, foot);
    overlay.appendChild(card);
    overlay.addEventListener("pointerdown", (event) => {
      if (event.target === overlay) close(null);
    });
    document.body.appendChild(overlay);
    foot.querySelector(".h3sd-btn")?.focus?.();
  });
}
