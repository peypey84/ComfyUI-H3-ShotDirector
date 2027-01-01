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
export let RELEASE_VERSION = "0.92";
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
  subject_categories: [
    { value: "people_animals_objects", label: "人 / 动物 / 物", zh: "人 / 动物 / 物" },
    { value: "scenes_backgrounds_environments", label: "场景 / 背景 / 环境", zh: "场景 / 背景 / 环境" },
    { value: "clothing_props_interfaces_effects", label: "服装 / 道具 / 界面 / 效果", zh: "服装 / 道具 / 界面 / 效果" },
    { value: "styles_actions_expressions_poses", label: "风格 / 动作 / 表情 / 姿态", zh: "风格 / 动作 / 表情 / 姿态" },
  ],
  /* 镜头设定抽屉的四个下拉（兜底）。值＝MiniMax H3 官方词，标签＝「中文 · 官方英文」。
     真身只有一份：后端 h3_official_vocab.py，经 /h3sd/meta 的 camera_options 下发；
     这里只是 meta 还没到时先把界面撑起来的同内容快照，tests/test_official_ui_vocab.py
     会逐条比对两边，不许漂移。 */
  camera_options: {
    shot_size: [
      { value: "自动/未指定", label: "自动/未指定" },
      { value: "远景", label: "远景 · an extreme wide shot" },
      { value: "全景", label: "全景 · a wide shot" },
      { value: "中景", label: "中景 · a medium shot" },
      { value: "半身", label: "半身 · a medium close-up" },
      { value: "近景", label: "近景 · a close shot" },
      { value: "特写", label: "特写 · a close-up" },
      { value: "由远到近", label: "由远到近 · a wide shot that moves to a close-up" },
      { value: "由近到远", label: "由近到远 · a close-up that opens to a wide shot" },
    ],
    motion: [
      { value: "自动/未指定", label: "自动/未指定" },
      { value: "Zoom In", label: "变焦推近（机身不动） · Zoom In" },
      { value: "Zoom Out", label: "变焦拉远（机身不动） · Zoom Out" },
      { value: "Push In", label: "推近（机身前进） · Push In" },
      { value: "Pull Out", label: "拉远（机身后退） · Pull Out" },
      { value: "Pan Left", label: "左摇（原地水平摇） · Pan Left" },
      { value: "Pan Right", label: "右摇（原地水平摇） · Pan Right" },
      { value: "Truck Left", label: "左横移（机身平移） · Truck Left" },
      { value: "Truck Right", label: "右横移（机身平移） · Truck Right" },
      { value: "Tilt Up", label: "上摇（原地垂直摇） · Tilt Up" },
      { value: "Tilt Down", label: "下摇（原地垂直摇） · Tilt Down" },
      { value: "Pedestal Up", label: "升镜（整机上升） · Pedestal Up" },
      { value: "Pedestal Down", label: "降镜（整机下降） · Pedestal Down" },
      { value: "Arc Shot", label: "环绕（绕主体走弧线） · Arc Shot" },
      { value: "Tracking Shot", label: "跟拍（跟随运动主体） · Tracking Shot" },
      { value: "Static Shot", label: "固定机位（机位与镜头都不动） · Static Shot" },
      { value: "Shake Slightly", label: "轻微晃动 · Shake Slightly" },
      { value: "Shake Strongly", label: "剧烈晃动 · Shake Strongly" },
      { value: "POV", label: "主观视角（主体视点） · POV" },
      { value: "Roll Clockwise", label: "顺时针滚转 · Roll Clockwise" },
      { value: "Roll Counterclockwise", label: "逆时针滚转 · Roll Counterclockwise" },
    ],
    amplitude: [
      { value: "自动/未指定", label: "自动/未指定" },
      { value: "with small amplitude", label: "小幅度 · with small amplitude" },
      { value: "with large amplitude", label: "大幅度 · with large amplitude" },
    ],
    speed: [
      { value: "自动/未指定", label: "自动/未指定" },
      { value: "at slow speed", label: "慢速 · at slow speed" },
      { value: "at fast speed", label: "快速 · at fast speed" },
    ],
  },
  /* 官方音频保留四档（兜底，真身在后端 h3_official_vocab.RETENTION_LABELS）。 */
  retention_audio: [
    { value: "fully_copy", label: "原样复用 · fully_copy", zh: "原样复用" },
    { value: "partially_copy", label: "部分复用 · partially_copy", zh: "部分复用" },
    { value: "reference", label: "仅作参考 · reference", zh: "仅作参考" },
    { value: "weak_reference", label: "弱参考 · weak_reference", zh: "弱参考" },
  ],
  /* 官方视觉保留四档（兜底，真身在后端 h3_official_vocab.RETENTION_LABELS）。
     「视觉保留」抽屉逐路可改：官方 ref §6.3 允许为每个引用单独选标记。 */
  retention_visual: [
    { value: "fully_preserved", label: "完全保留 · fully_preserved", zh: "完全保留" },
    { value: "partially_preserved", label: "部分保留 · partially_preserved", zh: "部分保留" },
    { value: "attribute_transfer", label: "特征迁移 · attribute_transfer", zh: "特征迁移" },
    { value: "weak_reference", label: "弱参考 · weak_reference", zh: "弱参考" },
  ],
  /* 台词抽屉的官方枚举（兜底，真身在后端 h3_official_vocab）。 */
  dialogue_kinds: [
    { value: "dialogue", label: "对白 · dialogue", zh: "对白" },
    { value: "narration", label: "旁白 · narration", zh: "旁白" },
    { value: "lyric", label: "歌词 · lyric", zh: "歌词" },
  ],
  dialogue_languages: [
    { value: "Auto", label: "跟随台词自动判断", zh: "跟随台词自动判断" },
    { value: "Chinese", label: "中文", zh: "中文" },
    { value: "English", label: "英语", zh: "英语" },
    { value: "Japanese", label: "日语", zh: "日语" },
    { value: "Korean", label: "韩语", zh: "韩语" },
  ],
  /* 台词与声音导演节点的档位（兜底，真身在后端 core.py；值＝中文词）。 */
  voice_styles: [
    "自动匹配角色", "青年男声", "青年女声", "中年男声", "中年女声",
    "少年声", "少女声", "老年男声", "老年女声", "非人声线",
  ].map((value) => ({ value, label: value, zh: value })),
  voice_emotions: [
    "自然", "冷静", "紧张", "愤怒", "悲伤", "喜悦", "威严", "恐惧", "低声耳语",
  ].map((value) => ({ value, label: value, zh: value })),
  lip_sync_priorities: [
    "自然同步（推荐）", "口型优先", "声音表现优先", "不强调口型",
  ].map((value) => ({ value, label: value, zh: value })),
  /* 官方跨切镜延续四短语（兜底，真身在后端 h3_official_vocab.CONTINUITY_PHRASES）。 */
  continuity_phrases: [
    { value: "continues seamlessly across the cut", label: "无缝跨切镜延续 · continues seamlessly across the cut", zh: "无缝跨切镜延续" },
    { value: "continues uninterrupted into the next shot", label: "不间断延续到下一镜 · continues uninterrupted into the next shot", zh: "不间断延续到下一镜" },
    { value: "carries over from the previous shot", label: "从上一镜带过来 · carries over from the previous shot", zh: "从上一镜带过来" },
    { value: "remains audible across the transition", label: "转场期间持续可闻 · remains audible across the transition", zh: "转场期间持续可闻" },
  ],
  audio_modes: ["generate", "source", "lipsync", "mute"],
  audio_mode_labels: {
    generate: "生成声音",
    source: "使用原声",
    lipsync: "对口型（原声驱动）",
    mute: "静音",
  },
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
  if (Array.isArray(meta.subject_categories) && meta.subject_categories.length) {
    PRODUCT_META.subject_categories = meta.subject_categories;
  }
  if (meta.camera_options && typeof meta.camera_options === "object") {
    for (const key of Object.keys(PRODUCT_META.camera_options ?? {})) {
      const next = meta.camera_options[key];
      if (Array.isArray(next) && next.length) PRODUCT_META.camera_options[key] = next;
    }
  }
  if (Array.isArray(meta.retention_audio) && meta.retention_audio.length) {
    PRODUCT_META.retention_audio = meta.retention_audio;
  }
  if (Array.isArray(meta.continuity_phrases) && meta.continuity_phrases.length) {
    PRODUCT_META.continuity_phrases = meta.continuity_phrases;
  }
  if (Array.isArray(meta.retention_visual) && meta.retention_visual.length) {
    PRODUCT_META.retention_visual = meta.retention_visual;
  }
  if (Array.isArray(meta.dialogue_kinds) && meta.dialogue_kinds.length) {
    PRODUCT_META.dialogue_kinds = meta.dialogue_kinds;
  }
  if (Array.isArray(meta.dialogue_languages) && meta.dialogue_languages.length) {
    PRODUCT_META.dialogue_languages = meta.dialogue_languages;
  }
  [
    ["voice_styles", "voice_styles"],
    ["voice_emotions", "voice_emotions"],
    ["lip_sync_priorities", "lip_sync_priorities"],
  ].forEach(([key]) => {
    if (Array.isArray(meta[key]) && meta[key].length) PRODUCT_META[key] = meta[key];
  });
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
/**
 * 主体类目选项（来自 /h3sd/meta 的 subject_categories）。
 *
 * 前端**不硬编码第二份词表**：官方四类只有后端那一份。
 *
 * @returns {Array<{value: string, label: string}>} 下拉选项
 */
export function subjectCategoryOptions() {
  return (PRODUCT_META.subject_categories ?? []).map((item) => ({
    value: String(item.value ?? ""),
    label: String(item.zh ?? item.label ?? item.value ?? ""),
  }));
}

/** 主体类目 key → 界面文案。 */
export function subjectCategoryLabel(value) {
  const key = String(value ?? "");
  const found = subjectCategoryOptions().find((item) => item.value === key);
  return found?.label ?? key;
}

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

export const ASPECTS = ["16:9 横屏", "9:16 竖屏", "1:1 方形", "4:3 横屏", "3:4 竖屏"];
/* 与后端 control_desk_state.RESOLUTIONS 保持一致。768p 是 H3 的原生画布。 */
export const RESOLUTIONS = ["360p", "480p", "512p", "720p", "768p（原生分辨率）", "1080p"];
/* 与后端 control_desk_state.STEPS 保持一致：4 是 4 步 Turbo 权重的档。
   选了更大的步数又挂上 4 步权重时，运行期仍按权重上限静默下压（有意保留）。 */
export const STEPS = [4, 8, 10, 12, 15, 20];
export const SCHEDULERS = ["官方基准（推荐先测）", "多参考强化（推荐成片）", "稳定对照"];
/**
 * 一镜结束后的卸载策略（与后端 control_desk_state.UNLOAD_BETWEEN_SHOTS 一致）。
 * 成片生成器已经按「编码 → 采样 → 解码」分阶段加载并卸载，语言核心与主模型
 * 不会同时挂在显存里；这一项只管镜与镜之间要不要再兜底卸一次。
 * - 每镜都卸载：镜间屏障 + 再卸一次（默认，最稳）；
 * - 不卸载：只当顺序屏障，镜间不额外卸载（两镜仍然不会并发）。
 *
 * 「自动（模式家族变化时）」已取消（2026-12-03）：跨镜除了权重家族会变，
 * 成片解码与落盘同样吃显存，只在换家族时才卸载仍然会顶到上限。
 * 老项目里存的老值由后端迁移成「每镜都卸载」。
 */
export const UNLOAD_BETWEEN_SHOTS = ["每镜都卸载", "不卸载"];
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
/* 二采模式四档：值与控制台/后端状态字段严格一致，不能改名。
   null 是分镜专有的「跟随全局」，不放进下拉选项里。 */
export const SECOND_PASS_MODES = [
  ["off", "关闭"],
  ["refine", "同分辨率精修"],
  ["upscale", "放大并二采"],
  ["latent_upscale", "仅放大不二采"],
];
export const SECOND_PASS_MODE_VALUES = SECOND_PASS_MODES.map(([value]) => value);
/* 二采放大方式：nvidia_rtx_vsr 需要额外安装 nvvfx 才能用。 */
export const SECOND_PASS_UPSCALE_METHODS = [
  ["h3_latent", "h3_latent（潜在空间放大）"],
  ["lanczos", "lanczos（像素放大）"],
  ["nvidia_rtx_vsr", "nvidia_rtx_vsr（需 nvvfx）"],
];
export const SECOND_PASS_UPSCALE_VALUES = SECOND_PASS_UPSCALE_METHODS.map(([value]) => value);
export const SECOND_PASS_SAMPLERS = ["euler", "euler_ancestral", "dpmpp_2m", "dpmpp_3m_sde", "uni_pc", "lcm"];
export const SECOND_PASS_SCHEDULERS = ["beta", "simple", "normal", "exponential", "sgm_uniform", "ddim_uniform"];
export const SECOND_PASS_SEED_MODES = [
  ["inherit", "沿用一采"],
  ["offset", "在一种子上偏移"],
  ["independent", "独立种子"],
];
export const SECOND_PASS_SEED_MODE_VALUES = SECOND_PASS_SEED_MODES.map(([value]) => value);
/* 镜头设定下拉的四个选项组。**不在前端写词表**：一律经 /h3sd/meta 的
   camera_options 取后端 h3_official_vocab 的官方词，标签是「中文 · 官方英文」。
   值进状态、进提示词，都是官方写法（Push In / with small amplitude / at slow speed）。

   为什么要用函数而不是常量数组：meta 是启动后异步拉的，常量在模块加载时
   就定型了，会拿到兜底快照、永远不刷新；这里每次渲染现取，meta 一到就是官方最新。 */
export function cameraOptions(key) {
  const list = PRODUCT_META.camera_options?.[key] ?? [];
  return list.map((item) => [String(item.value ?? ""), String(item.label ?? item.value ?? "")]);
}
/** 景别：官方没有词表，值是中文键，标签带官方英文取景短语。 */
export function shotSizeOptions() {
  return cameraOptions("shot_size");
}
/** 运镜：官方 20 个 motion_type。 */
export function motionOptions() {
  return cameraOptions("motion");
}
/** 运镜幅度：官方 amplitude（小 / 大）。 */
export function amplitudeOptions() {
  return cameraOptions("amplitude");
}
/** 镜头速度：官方 speed（慢 / 快；正常速度官方要求省略＝不指定）。 */
export function speedOptions() {
  return cameraOptions("speed");
}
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

/* 声音四选项，与后端 control_desk_state.AUDIO_MODES 同名同值。 */
export const AUDIO_MODE_GENERATE = "generate";
export const AUDIO_MODE_SOURCE = "source";
export const AUDIO_MODE_LIPSYNC = "lipsync";
export const AUDIO_MODE_MUTE = "mute";
export const AUDIO_MODES = [
  AUDIO_MODE_GENERATE,
  AUDIO_MODE_SOURCE,
  AUDIO_MODE_LIPSYNC,
  AUDIO_MODE_MUTE,
];
export const AUDIO_MODE_LABELS = {
  generate: "生成声音",
  source: "使用原声",
  lipsync: "对口型（原声驱动）",
  mute: "静音",
};
/** 全局声音模式下拉的选项。 */
export const AUDIO_MODE_OPTIONS = [
  [AUDIO_MODE_GENERATE, "生成声音"],
  [AUDIO_MODE_SOURCE, "使用原声"],
  [AUDIO_MODE_LIPSYNC, "对口型（原声驱动）"],
  [AUDIO_MODE_MUTE, "静音"],
];
/** 逐镜声音模式下拉的选项：空串＝跟随全局。 */
export const SHOT_AUDIO_MODE_OPTIONS = [
  ["", "跟随全局"],
  [AUDIO_MODE_GENERATE, "生成声音"],
  [AUDIO_MODE_SOURCE, "使用原声"],
  [AUDIO_MODE_LIPSYNC, "对口型（原声驱动）"],
  [AUDIO_MODE_MUTE, "静音"],
];
/** 需要原声轨的两档：都要选「原声轨来自」，只是用不用它驱动画面不同。 */
export const AUDIO_SOURCE_MODES = [AUDIO_MODE_SOURCE, AUDIO_MODE_LIPSYNC];

/* 「创作方式」三档已从工作台移除（2026-11-28）：三档不是官方参数，工作台里
   「自然描述」与「时间轴分镜」产出逐字节相同，只有「高级直通」真正起作用——
   而它会静默丢掉段名、指令段、全局提示词、禁止项、声景与配乐。
   「形态」改由分行提示词的**行数**涌现：一行＝单段描述，多行＝切镜结构。
   画布节点的三档保持原样（见 h3_five_mode_nodes.py）。 */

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
  /** 开关自管理视觉状态：点击后立即翻转样式并回写 aria。
   *  旧实现只在构建时捕获 enabled，点击仅回调 action 改数据、按钮本身不翻转——
   *  弹窗不重建的场景（如「二采设置」弹窗，setField 只 save()+重绘右栏）看起来
   *  就是「点击没反应」，重开弹窗才看到新值；且连点两次永远发同一个旧值，
   *  关不回去。自管理状态后单击/连点都正确，调用方重绘重建也不冲突。 */
  let current = Boolean(enabled);
  const paint = () => {
    result.classList.toggle("on", current);
    result.setAttribute("aria-pressed", current ? "true" : "false");
    result.setAttribute("aria-label", current ? "已启用" : "已禁用");
  };
  paint();
  result.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    current = !current;
    paint();
    action?.(current);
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
  // 只在**当前项目**的素材里找：别的项目的素材不该被 @ 引用激活。
  const pool = projectScopedPool(state);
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
    // 主体条目：绑定的素材没了，绑定关系也要摘掉。
    for (const subject of item.subjects ?? []) {
      if (!subject || typeof subject !== "object") continue;
      subject.pool_ids = (subject.pool_ids ?? []).filter((id) => !dropped.has(id));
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
 * 所以角色本身不能丢，只是不再拿它当界面上的标签。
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

/**
 * 老版本给「禁止项」预填过的默认串。
 *
 * 这些字用户从没写过，是界面替他填的，一律按「未填」处理：
 * 否则老项目一打开就凭空多出一段约束（而它会真的进提示词）。
 */
export const LEGACY_NEGATIVE_DEFAULTS = [
  "人物复制、脸部漂移、肢体变形、道具重复、画面闪烁、字幕和水印",
  "人物复制、脸部漂移、肢体变形、武器重复、闪烁、字幕和水印",
];

/**
 * 禁止项归一化：老默认串 → 空串，其它原样保留。
 *
 * @param {*} value 原始值
 * @returns {string} 归一化后的禁止项
 */
export function normaliseNegative(value) {
  const text = String(value ?? "");
  return LEGACY_NEGATIVE_DEFAULTS.includes(text.trim()) ? "" : text;
}

/**
 * 二采参数默认值（与控制台状态字段契约一一对应）。
 *
 * 二采＝一采成片出来后再跑一遍轻量处理：要么同分辨率少步精修，
 * 要么先放大再少步精修。默认关闭，开启时用小额步数与低去噪，
 * 避免把一采的画面风格洗掉。
 */
export function defaultSecondPass() {
  return {
    megapixels: 2.0,
    upscale_method: "h3_latent",
    latent_upscale_model: "",
    upscale_model: "",
    sampler: "euler",
    scheduler: "beta",
    steps: 3,
    denoise: 0.20,
    passes: 1,
    seed_mode: "inherit",
    seed: 0,
    skip_fl2v: true,
    keep_loaded: false,
    enable_latent_chunking: false,
    enable_tiling: false,
    tile_count: 2,
    tile_overlap: 128,
    model: "",
    lora: "",
    confirm_first_pass: false,
  };
}

/** 全局二采模式合法化；非法值回落成 off。 */
export function normaliseSecondPassMode(value, fallback = "off") {
  const mode = String(value ?? "").trim();
  return SECOND_PASS_MODE_VALUES.includes(mode) ? mode : fallback;
}

/** 分镜二采模式合法化：**null 必须原样保留**（null＝跟随全局，不是 off）。 */
export function normaliseShotSecondPassMode(value) {
  if (value === null || value === undefined || value === "") return null;
  const mode = String(value).trim();
  return SECOND_PASS_MODE_VALUES.includes(mode) ? mode : null;
}

function clampSecondPassNumber(value, fallback, min, max, integer = false) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return fallback;
  const clamped = Math.min(max, Math.max(min, parsed));
  return integer ? Math.round(clamped) : Math.round(clamped * 1000) / 1000;
}

/** 合并并合法化 state.globals.second_pass，缺项补默认、非法值纠正。 */
export function mergeSecondPass(raw) {
  const base = defaultSecondPass();
  const item = raw && typeof raw === "object" ? raw : {};
  return {
    ...base,
    megapixels: clampSecondPassNumber(item.megapixels, base.megapixels, 1.0, 4.0),
    upscale_method: SECOND_PASS_UPSCALE_VALUES.includes(String(item.upscale_method ?? ""))
      ? String(item.upscale_method)
      : base.upscale_method,
    latent_upscale_model: String(item.latent_upscale_model ?? ""),
    upscale_model: String(item.upscale_model ?? ""),
    sampler: SECOND_PASS_SAMPLERS.includes(String(item.sampler ?? ""))
      ? String(item.sampler)
      : base.sampler,
    scheduler: SECOND_PASS_SCHEDULERS.includes(String(item.scheduler ?? ""))
      ? String(item.scheduler)
      : base.scheduler,
    steps: clampSecondPassNumber(item.steps, base.steps, 1, 12, true),
    denoise: clampSecondPassNumber(item.denoise, base.denoise, 0.01, 1),
    passes: clampSecondPassNumber(item.passes, base.passes, 1, 4, true),
    seed_mode: SECOND_PASS_SEED_MODE_VALUES.includes(String(item.seed_mode ?? ""))
      ? String(item.seed_mode)
      : base.seed_mode,
    seed: clampSecondPassNumber(item.seed, base.seed, -1, 2147483647, true),
    skip_fl2v: item.skip_fl2v === undefined ? base.skip_fl2v : Boolean(item.skip_fl2v),
    keep_loaded: item.keep_loaded === undefined ? base.keep_loaded : Boolean(item.keep_loaded),
    enable_latent_chunking: item.enable_latent_chunking === undefined
      ? base.enable_latent_chunking
      : Boolean(item.enable_latent_chunking),
    enable_tiling: item.enable_tiling === undefined ? base.enable_tiling : Boolean(item.enable_tiling),
    tile_count: clampSecondPassNumber(item.tile_count, base.tile_count, 1, 8, true),
    tile_overlap: clampSecondPassNumber(item.tile_overlap, base.tile_overlap, 0, 512, true),
    model: String(item.model ?? ""),
    lora: String(item.lora ?? ""),
    confirm_first_pass: item.confirm_first_pass === undefined
      ? base.confirm_first_pass
      : Boolean(item.confirm_first_pass),
  };
}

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
      // 高级多参续镜（段间引导）的参数：null＝跟随全局。
      context_frames: null,
      context_mode: null,
      context_redraw: null,
      keep_tail: null,
      // 续镜基准：承接上一镜的哪个成片；null＝自动取最新那条。
      // 只对本镜有意义（每镜的上一镜不同），不跟随全局。
      prev_output: null,
    },
    // 声音与配乐：两个官方段（overall_soundscape / non_diegetic_music）
    // ＋「使用原声」用哪一路（source_audio）＋ 逐路音频保留标记覆盖（audio_markers）。
    sound: { environment: "", music: "", source_audio: "", audio_markers: ["", "", ""] },
    // 禁止项：默认**留空**。这一栏整句拼进提示词，预填等于替用户写了约束。
    negative: "",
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
      // 二采覆盖：null＝跟随全局，取值 off / refine / upscale / latent_upscale。
      second_pass_mode: null,
    },
    // 主体清单：逐条添加（名称 / 类型 / 描述 / 绑定的参考图）。
    subjects: [],
    // 台词与画面文字（官方 §5.4／§5.5）：逐镜结构化台词。
    dialogue: defaultDialogue(),
    // 画面可见文字：招牌／字幕／霓虹字，原样保留。
    visible_text: [],
    // 内联块参数（台词块／画面文字块）：按块 id 与正文里的块对应。
    inline_blocks: [],
    // 视觉保留四档：按素材池 id 存。
    visual_markers: {},
    // 导入来的导演稿原文，导出时原样带回。
    director_draft: "",
    assets: {
      images: IMAGE_ROLES.map(() => ({ ...emptySlot() })),
      videos: VIDEO_ROLES.map(() => ({ ...emptySlot() })),
      audios: AUDIO_ROLES.map(() => ({ ...emptySlot() })),
      first_frame: { ...emptySlot() },
      last_frame: { ...emptySlot() },
      // 被「模式不支持参考素材」自动关掉的位：切回多参时由后端恢复。
      auto_disabled: [],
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
    subjects: shot?.subjects ?? [],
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
      // 全局提示词：所有镜头共用，排在各镜提示词之前。
      prompt_text: "",
      // 全局声音模式：生成声音 / 使用原声 / 静音。
      audio_mode: AUDIO_MODE_GENERATE,
      // 二采总开关与二采参数：默认关闭，开启后走一采后的放大/精修链路。
      second_pass_mode: "off",
      second_pass: defaultSecondPass(),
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
    ui: { active_shot: "shot-1", active_asset_tab: "images", focus_index: 1 },
    run_plan: "all",
  };
}

function mergeCamera(raw = {}) {
  const base = defaultShot().camera;
  return { ...base, ...(raw ?? {}) };
}

/* 官方音频保留四档（与后端 h3_reference_pack.AUDIO_RETENTION_MARKERS 同值）。
   「原样复用 / 部分复用 / 仅作条件参考 / 弱参考」——逐路音频只能取这四档之一，
   空串表示「按素材角色自动推导」。 */
export const AUDIO_RETENTION_MARKERS = [
  "fully_copy",
  "partially_copy",
  "reference",
  "weak_reference",
];

/**
 * 原声轨选择归一化（与后端 h3_reference_pack.normalise_source_audio 同值域）。
 *
 * 值域：``""``（自动）/ ``"video:N"``（第 N 个启用视频的原声）/ ``"audio:N"``（第 N 路声音）。
 * 老项目存过 ``"1"/"2"/"3"``（第 N 路独立参考声音），这里迁移成 ``audio:N``。
 *
 * @param {*} value 任意历史值
 * @returns {string} 规范值
 */
export function normaliseSourceAudio(value) {
  const text = String(value ?? "").trim().toLowerCase();
  if (!text) return "";
  const digit = /^([1-9][0-9]*)$/.exec(text);
  if (digit) {
    const index = Number(digit[1]);
    return index <= 3 ? `audio:${index}` : "";
  }
  const match = /^(video|audio):([1-9][0-9]*)$/.exec(text);
  if (!match) return "";
  const index = Number(match[2]);
  return index <= 3 ? `${match[1]}:${index}` : "";
}

/**
 * 声音归一化：丢掉历史死字段 ``enabled``，校验原声轨与逐路保留标记。
 *
 * @param {object} raw 状态里的 shot.sound
 * @returns {{environment: string, music: string, source_audio: string, audio_markers: string[]}}
 */
function mergeSound(raw = {}) {
  const markers = Array.isArray(raw?.audio_markers) ? raw.audio_markers : [];
  return {
    environment: String(raw?.environment ?? ""),
    music: String(raw?.music ?? ""),
    source_audio: normaliseSourceAudio(raw?.source_audio),
    audio_markers: [0, 1, 2].map((index) => {
      const marker = String(markers[index] ?? "").trim();
      return AUDIO_RETENTION_MARKERS.includes(marker) ? marker : "";
    }),
  };
}

/**
 * 续镜基准的归一化：只认「文件名 / 路径 / Take 号」三样。
 *
 * 允许只有文件名没有路径：导演包跨机器往返时路径一定不同，
 * 接收方按文件名去成片账本里认回本地路径。
 *
 * @param {object|null} raw 状态里的 continuity.prev_output
 * @returns {{filename: string, path: string, take: number}|null}
 */
function mergePrevOutput(raw) {
  if (!raw || typeof raw !== "object") return null;
  const path = String(raw.path ?? "").trim().replace(/\\/g, "/").replace(/^\/+|\/+$/g, "");
  let filename = String(raw.filename ?? "").trim().replace(/\\/g, "/");
  filename = filename.split("/").pop() ?? "";
  if (!filename && path) filename = path.split("/").pop() ?? "";
  if (!filename) return null;
  const take = Number.parseInt(raw.take, 10);
  return {
    filename,
    path,
    take: Number.isFinite(take) && take > 0 ? take : 0,
  };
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
  value.prev_output = mergePrevOutput(value.prev_output);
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
/* ------------------------------------------------------------------------ */
/* 声音与配乐                                                                */
/* ------------------------------------------------------------------------ */

/** 音频保留标记的下拉选项（值＝官方标记，标签＝「中文 · 英文」）。 */
export function audioMarkerOptions() {
  const list = PRODUCT_META.retention_audio ?? [];
  return [
    ["", "按素材角色自动"],
    ...list.map((item) => [String(item.value ?? ""), String(item.label ?? item.value ?? "")]),
  ];
}

/** 视觉保留标记的下拉选项（值＝官方标记，标签＝「中文 · 英文」）。 */
export function retentionVisualOptions() {
  const list = PRODUCT_META.retention_visual ?? [];
  return [
    ["", "自动（按用途/类目推导）"],
    ...list.map((item) => [String(item.value ?? ""), String(item.label ?? item.value ?? "")]),
  ];
}

/** 台词类型的下拉选项（官方 dialogue_kinds）。 */
export function dialogueKindOptions() {
  const list = PRODUCT_META.dialogue_kinds ?? [];
  return list.map((item) => [String(item.value ?? ""), String(item.label ?? item.value ?? "")]);
}

/** 台词语言标签的下拉选项（官方 dialogue_languages）。 */
export function dialogueLanguageOptions() {
  const list = PRODUCT_META.dialogue_languages ?? [];
  return list.map((item) => [String(item.value ?? ""), String(item.label ?? item.value ?? "")]);
}

/** 跨切镜延续短语（官方四短语 + 不写）。 */
export function continuityPhraseOptions() {
  const list = PRODUCT_META.continuity_phrases ?? [];
  return [
    ["", "不写（台词不跨切镜）"],
    ...list.map((item) => [String(item.value ?? ""), String(item.label ?? item.value ?? "")]),
  ];
}

/** 声线档位（项目口径，与台词与声音导演节点同一份）。 */
export function voiceStyleOptions() {
  return _plainValueOptions(PRODUCT_META.voice_styles);
}

/** 情绪/语气档位（项目口径）。 */
export function voiceEmotionOptions() {
  return _plainValueOptions(PRODUCT_META.voice_emotions);
}

/** 口型与声音优先级（项目口径）。 */
export function lipSyncOptions() {
  return _plainValueOptions(PRODUCT_META.lip_sync_priorities);
}

/** 值与文案是同一个中文词的项目档位。 */
function _plainValueOptions(list) {
  return (list ?? []).map((item) => [
    String(item?.value ?? ""),
    String(item?.label ?? item?.value ?? ""),
  ]);
}

/**
 * 数句子：中英文句末标点与换行都断句；`N/A` / `none` 记 0 句。
 *
 * 与后端 `h3_five_mode_core.count_sentences` 同口径（官方声景 1–4 句、配乐 1–3 句）。
 * 英文的「.」只在后面跟空白时才算句末，避免把 `00:04.500` 这种时间戳切碎。
 *
 * @param {string} value
 * @returns {number}
 */
export function countSentences(value) {
  const text = String(value ?? "").trim();
  if (!text) return 0;
  if (["N/A", "NONE", "NA"].includes(text.toUpperCase().replace(/\.+$/, ""))) return 0;
  return text
    .split(/(?<=[.!?;])(?=\s)|[。！？；;]+|[\r\n]+/)
    .map((part) => part.replace(/^[\s.,，、；;。]+|[\s.,，、；;。]+$/g, ""))
    .filter(Boolean).length;
}

/** 这一镜能不能取到「原声」：有勾了原声的参考视频，或有启用的参考声音。 */
export function audioSourceAvailable(shot) {
  const assets = shot?.assets ?? {};
  const videos = Array.isArray(assets.videos) ? assets.videos : [];
  const audios = Array.isArray(assets.audios) ? assets.audios : [];
  if (videos.some((slot) => slot?.enabled && slot?.include_audio)) return true;
  return audios.some((slot) => slot?.enabled && String(slot?.pool_id ?? "").trim());
}

/** 本镜最终生效的声音模式（逐镜覆盖优先，其次全局）。 */
export function effectiveAudioMode(state, shot) {
  const own = shot?.production?.audio_mode;
  if (own) return String(own);
  return String(state?.globals?.audio_mode ?? "generate");
}

/**
 * 本镜可作原声的候选，编号与提示词里的 ``<Video N>`` / ``<Audio N>`` 一致。
 *
 * 视频按**启用顺序**编 ``video:N``（与 ``<Video N>`` 同号），只有勾了「同时参考原声」
 * 的才进候选；独立参考声音按启用顺序编 ``audio:N``，``token`` 是提示词里的
 * ``<Audio k>``（视频原声排在前面）。规则与后端 ``h3_reference_pack`` 完全一致。
 *
 * @param {object} state
 * @param {object} shot
 * @returns {{videos: object[], audios: object[], soundtrackCount: number}}
 */
export function sourceAudioCandidates(state, shot) {
  const assets = shot?.assets ?? {};
  const videos = Array.isArray(assets.videos) ? assets.videos : [];
  const audios = Array.isArray(assets.audios) ? assets.audios : [];
  const videoCandidates = [];
  let videoIndex = 0;
  for (const slot of videos) {
    if (!slot?.enabled || !String(slot?.pool_id ?? "").trim()) continue;
    videoIndex += 1;
    if (!slot.include_audio) continue;
    videoCandidates.push({
      kind: "video",
      index: videoIndex,
      slot,
      entry: poolEntryById(state, slot.pool_id),
    });
  }
  const soundtrackCount = videoCandidates.length;
  videoCandidates.forEach((item, position) => {
    item.position = position;
    item.token = `<Audio ${position + 1}>`;
  });
  const audioCandidates = [];
  let audioIndex = 0;
  for (const slot of audios) {
    if (!slot?.enabled || !String(slot?.pool_id ?? "").trim()) continue;
    audioIndex += 1;
    audioCandidates.push({
      kind: "audio",
      index: audioIndex,
      slot,
      entry: poolEntryById(state, slot.pool_id),
    });
  }
  audioCandidates.forEach((item, position) => {
    item.position = position;
    item.token = `<Audio ${soundtrackCount + position + 1}>`;
  });
  return { videos: videoCandidates, audios: audioCandidates, soundtrackCount };
}

/**
 * 「使用原声」实际会用哪一路 —— 与后端 ``select_source_audio`` 同规则。
 *
 * 显式指定且存在就用它；否则回退「第一个视频原声 → 第一路独立声音」。
 *
 * @returns {{requested: string, kind: string, index: number, token: string,
 *            candidate: object|null, fallback: boolean, problem: string}}
 */
export function sourceAudioTarget(state, shot) {
  const candidates = sourceAudioCandidates(state, shot);
  const requested = normaliseSourceAudio(shot?.sound?.source_audio);
  let candidate = null;
  if (requested) {
    const [kind, index] = requested.split(":");
    candidate =
      candidates[kind === "video" ? "videos" : "audios"].find(
        (item) => item.index === Number(index),
      ) ?? null;
  }
  const fallback = Boolean(requested) && !candidate;
  if (!candidate) {
    candidate = candidates.videos[0] ?? candidates.audios[0] ?? null;
  }
  return {
    requested,
    kind: candidate?.kind ?? "",
    index: candidate?.index ?? 0,
    token: candidate?.token ?? "",
    candidate,
    fallback,
    problem: candidate ? (fallback ? "selected_missing" : "") : "none",
  };
}

/**
 * 用户**显式指定**的那一路（**不回退**）—— 生成声音模式的「本镜主参考」用它。
 *
 * 与 {@link sourceAudioTarget} 的区别：那个函数带「视频原声优先」的自动回退
 * （使用原声模式要的就是这个回退）；这个函数**不回退**：没指定、或那一路已经
 * 不在候选里，就当作「没有主参考」，并把 selected_missing 记进 problem 供告警。
 *
 * @param {object} state
 * @param {object} shot
 * @returns {{requested: string, kind: string, index: number, token: string,
 *            candidate: object|null, available: boolean, problem: string}}
 */
export function sourceAudioSelection(state, shot) {
  const candidates = sourceAudioCandidates(state, shot);
  const requested = normaliseSourceAudio(shot?.sound?.source_audio);
  if (!requested) {
    return {
      requested: "",
      kind: "",
      index: 0,
      token: "",
      candidate: null,
      available: false,
      problem: "",
    };
  }
  const [kind, index] = requested.split(":");
  const list = kind === "video" ? candidates.videos : candidates.audios;
  const candidate = list.find((item) => item.index === Number(index)) ?? null;
  return {
    requested,
    kind: candidate ? kind : "",
    index: candidate ? candidate.index : 0,
    token: candidate ? candidate.token : "",
    candidate,
    available: Boolean(candidate),
    problem: candidate ? "" : "selected_missing",
  };
}

/**
 * 「原声选择没生效」的镜头清单（不拦生成，只在界面上提示）。
 *
 * 三种原因分开说：基础模式没参考素材 / 完全没有可用原声 / 指定那一路不存在已回退。
 *
 * @returns {Array<{index: number, title: string, reason: string}>}
 */
export function audioSourceConflicts(state) {
  const shots = state?.shots ?? [];
  const conflicts = [];
  shots.forEach((shot, offset) => {
    const mode = effectiveAudioMode(state, shot);
    if (mode === "generate") {
      // 生成声音：选中的那一路是「本镜主参考」。没有主参考不是错误；
      // 指定的那一路已经不在候选里才要告警 —— 生成模式没有原声轨可回退，只能忽略。
      const selection = sourceAudioSelection(state, shot);
      if (selection.requested && !selection.available) {
        conflicts.push({
          index: offset + 1,
          title: String(shot?.title ?? `镜头${offset + 1}`),
          reason:
            `指定的主参考「${selection.requested}」不可用（对应素材未启用或不存在），已忽略；`
            + "本镜不锁定主参考，各路参考声音按素材角色参与。",
        });
      }
      return;
    }
    if (mode !== "source") return;
    const target = sourceAudioTarget(state, shot);
    if (shot?.mode !== "Ref2VA") {
      conflicts.push({
        index: offset + 1,
        title: String(shot?.title ?? `镜头${offset + 1}`),
        reason:
          "「使用原声」只在多参模式有效：基础模式没有参考素材，运行期会回退成「生成声音」。",
      });
      return;
    }
    if (target.problem === "none") {
      conflicts.push({
        index: offset + 1,
        title: String(shot?.title ?? `镜头${offset + 1}`),
        reason:
          "选了「使用原声」，但本镜没有可用参考音频（参考视频未勾原声、也没有启用的参考声音）；生成时会回退成「生成声音」。",
      });
      return;
    }
    if (target.problem === "selected_missing") {
      conflicts.push({
        index: offset + 1,
        title: String(shot?.title ?? `镜头${offset + 1}`),
        reason: `指定的原声轨「${target.requested}」不可用（对应素材未启用或不存在），运行期会改用 ${target.token}；提示词已按 ${target.token} 书写。`,
      });
    }
  });
  return conflicts;
}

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
  // mode_own＝用户显式勾了「本镜自己定」；老状态没有这个标记时仍按 mode 是否不同判断，
  // 免得升级后全局改动把原来自定的镜头模式冲掉。
  if (
    shot?.mode_own === true
    || String(shot?.mode ?? "") !== String(state?.globals?.mode ?? "")
  ) {
    items.push("生成模式");
  }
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
/**
 * 主体清单的归一化。
 *
 * 名称保留原文（它就是提示词里的身份短语），同名自动加 `_2` 后缀；
 * 绑定的素材 id 原样留着，由后端按本镜素材池剔除失效的那些。
 *
 * @param {any} raw 状态里的 subjects
 * @returns {Array<object>} 主体条目
 */
/** 台词块默认值（官方 base §5.4／§5.5）。没有编号字段——编号由系统分配。 */
export function defaultDialogue() {
  return {
    enabled: false,
    language: "Auto",
    lip_sync: "自然同步（推荐）",
    continuity: "",
    speakers: [],
  };
}

/** 归一化台词块（老状态没有这个键 → 默认值，零迁移）。 */
export function mergeDialogue(raw) {
  const base = defaultDialogue();
  if (!raw || typeof raw !== "object") return base;
  const speakers = Array.isArray(raw.speakers) ? raw.speakers : [];
  return {
    enabled: Boolean(raw.enabled),
    language: String(raw.language ?? base.language),
    lip_sync: String(raw.lip_sync ?? base.lip_sync),
    continuity: String(raw.continuity ?? ""),
    speakers: speakers.map((speaker) => ({
      name: String(speaker?.name ?? ""),
      subject: String(speaker?.subject ?? ""),
      voice: String(speaker?.voice ?? ""),
      emotion: String(speaker?.emotion ?? ""),
      lines: (Array.isArray(speaker?.lines) ? speaker.lines : []).map((line) => ({
        start: line?.start === null || line?.start === undefined ? null : Number(line.start),
        end: line?.end === null || line?.end === undefined ? null : Number(line.end),
        text: String(line?.text ?? ""),
        kind: String(line?.kind ?? "dialogue"),
      })),
    })),
  };
}

/**
 * 归一化内联块参数表（台词块／画面文字块）。
 *
 * 值域清洗：非法值回落默认，**绝不报错** —— 正文是唯一真源，
 * 参数表只是附着的设置（正文里有、参数表里没有，就现场补一份默认值）。
 */
export function mergeInlineBlocks(raw) {
  const list = Array.isArray(raw) ? raw : [];
  const seen = new Set();
  return list
    .filter((item) => {
      const id = String(item?.id ?? "").trim();
      if (!id || seen.has(id)) return false;
      seen.add(id);
      return true;
    })
    .map((item) => ({
      id: String(item?.id ?? "").trim(),
      kind: item?.kind === "visible_text" ? "visible_text" : "dialogue",
      speaker: String(item?.speaker ?? ""),
      speaker_name: String(item?.speaker_name ?? ""),
      kind_line: String(item?.kind_line ?? "dialogue"),
      language: String(item?.language ?? "Auto"),
      voice: String(item?.voice ?? "自动匹配角色"),
      emotion: String(item?.emotion ?? "自然"),
      timbre_audio: String(item?.timbre_audio ?? ""),
      lip_sync: String(item?.lip_sync ?? "自然同步（推荐）"),
      continuity: String(item?.continuity ?? ""),
      start: Number(item?.start ?? 0) || 0,
      end: Number(item?.end ?? 0) || 0,
      context: String(item?.context ?? ""),
    }));
}

/** 归一化画面可见文字列表。 */
export function mergeVisibleText(raw) {
  const list = Array.isArray(raw) ? raw : [];
  return list.map((item) => ({
    start: item?.start === null || item?.start === undefined ? null : Number(item.start),
    end: item?.end === null || item?.end === undefined ? null : Number(item.end),
    text: String(item?.text ?? ""),
    context: String(item?.context ?? ""),
  }));
}

/**
 * 归一化视觉保留四档覆盖。
 *
 * **按素材池 id 存**，不按序号 —— 删掉靠前的素材后，其余素材的档位不会串位
 * （音频的 audio_markers 按序号存，是个已知限制，视觉侧不再犯）。
 */
export function mergeVisualMarkers(raw) {
  const result = {};
  if (!raw || typeof raw !== "object") return result;
  Object.keys(raw).forEach((key) => {
    const id = String(key ?? "").trim();
    const marker = String(raw[key] ?? "").trim();
    if (id && marker) result[id] = marker;
  });
  return result;
}

export function mergeSubjects(raw) {
  const subjects = [];
  const used = new Set();
  const source = Array.isArray(raw) ? raw : [];
  source.forEach((item, index) => {
    if (!item || typeof item !== "object") return;
    const name = String(item.name ?? "").trim();
    const key = aliasKey(name);
    let finalName = name;
    if (key) {
      let candidate = key;
      let suffix = 2;
      while (used.has(candidate)) {
        candidate = `${key}_${suffix}`;
        suffix += 1;
      }
      used.add(candidate);
      if (candidate !== key) finalName = `${name}_${suffix - 1}`;
    }
    subjects.push({
      id: String(item.id ?? `s${index + 1}`),
      name: finalName,
      category: String(item.category ?? "people_animals_objects"),
      description: String(item.description ?? ""),
      pool_ids: Array.isArray(item.pool_ids) ? item.pool_ids.map((value) => String(value)) : [],
      // 视觉保留四档（用户在「视觉保留」抽屉里给这一行主体选的那一档）。
      retention: String(item.retention ?? ""),
    });
  });
  return subjects;
}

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
    // 这三位是被系统自动关掉的（切回多参要恢复），必须跟着状态走，
    // 否则一次渲染就把这个记录丢了。
    auto_disabled: Array.isArray(assets.auto_disabled) ? [...assets.auto_disabled] : [],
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
    // 「原样直通」老项目的一次性告警确认位（原文一直在分行提示词里，没丢）。
    input_style_ack: Boolean(raw?.input_style_ack),
    camera: mergeCamera(raw?.camera),
    continuity: mergeContinuity(raw?.continuity),
    sound: mergeSound(raw?.sound),
    negative: normaliseNegative(raw?.negative ?? base.negative),
    advanced_supplement: String(raw?.advanced_supplement ?? ""),
    production: {
      ...base.production,
      ...(production ?? {}),
      // null＝跟随全局，必须原样保留（不能变成默认 off）。
      second_pass_mode: normaliseShotSecondPassMode(production.second_pass_mode),
    },
    subjects: mergeSubjects(raw?.subjects),
    // 台词与画面文字（官方 §5.4／§5.5）与视觉保留四档：老状态没有这些键 → 走默认值。
    dialogue: mergeDialogue(raw?.dialogue),
    visible_text: mergeVisibleText(raw?.visible_text),
    inline_blocks: mergeInlineBlocks(raw?.inline_blocks),
    visual_markers: mergeVisualMarkers(raw?.visual_markers),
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
  shot.sound = mergeSound(sound);
  shot.negative = normaliseNegative(director?.negative ?? shot.negative);
  shot.advanced_supplement = String(director?.advanced_supplement ?? "");
  shot.assets.images = (assets.images ?? []).map((slot) => importSlot(slot, "image"));
  shot.assets.videos = (assets.videos ?? []).map((slot) => importSlot(slot, "video"));
  shot.assets.audios = (assets.audios ?? []).map((slot) => importSlot(slot, "audio"));
  shot.assets.first_frame = importSlot(assets.first_frame, "image");
  shot.assets.last_frame = importSlot(assets.last_frame, "image");
  shot.assets.auto_disabled = Array.isArray(assets.auto_disabled) ? [...assets.auto_disabled] : [];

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
  base.globals.second_pass_mode = normaliseSecondPassMode(base.globals.second_pass_mode);
  base.globals.second_pass = mergeSecondPass(base.globals.second_pass);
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
    // 行时间摆正的同时，台词块／画面文字块的秒数也跟着摆正：
    // 块写在哪一行，就属于那一行的时间段（时长一改，浮框里的秒数必须跟着变）。
    const previousRows = item.prompt_rows;
    item.prompt_rows = normalizePromptRows(previousRows, duration);
    syncInlineBlockTimes(item, previousRows, item.prompt_rows);
    // 旧式可见定界符（«台词:d1»）**占宽**：框内块的前后会留一段黑空白。
    // 迁到零宽写法，块与正文严丝合缝。
    item.prompt_rows = item.prompt_rows.map((row) => ({
      ...row,
      text: migrateInlineBlockMarkers(row.text),
    }));
    item.prompt_text = syncPromptText(item.prompt_rows);
    // 逐镜声音模式：null＝跟随全局。与全局同值也归一成 null——
    // 抽屉里没有「跟随全局」这一项，「值等于全局」就是跟随（全局改了本镜跟着变）。
    const audio = item.production?.audio_mode;
    const own = audio === null || audio === undefined || audio === ""
      ? null
      : (AUDIO_MODES.includes(String(audio)) ? String(audio) : null);
    item.production.audio_mode =
      own && own === base.globals.audio_mode ? null : own;
    item.production.mute = item.production.audio_mode === null
      ? null
      : item.production.audio_mode === AUDIO_MODE_MUTE;
    // 二采覆盖：null＝跟随全局，合法四档之外的历史脏值也归一成 null。
    item.production.second_pass_mode = normaliseShotSecondPassMode(item.production?.second_pass_mode);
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
    if (!entry) {
      for (const subject of subjectMentions(state, shot)) {
        if (subject.alias.slice(1) !== token) continue;
        for (const poolId of subject.poolIds) {
          const bound = poolEntryById(state, poolId);
          if (!bound) continue;
          const opened = enableMaterialSlot(shot, bound);
          if (opened.ok) touched.push(bound.id);
        }
      }
      continue;
    }
    // 走统一的开启入口：开启顺序＝槽位顺序＝运行期的 <Picture N> 编号顺序。
    const result = enableMaterialSlot(shot, entry);
    if (!result.ok) continue;
    touched.push(entry.id);
  }
  return touched;
}

/**
 * 本镜的主体清单（@ 候选里的「主体」部分）。
 *
 * 主体名就是提示词里的身份短语，@ 键用**规范化名**（aliasKey）——
 * 与运行期 `h3_reference_pack.alias_key` 同一套规则，两边必须一致，
 * 否则 @引用会静默失效。
 *
 * @param {object} state 总控台状态
 * @param {object} shot 当前分镜
 * @returns {Array<object>} 主体候选
 */
export function subjectMentions(state, shot) {
  const result = [];
  for (const subject of shot?.subjects ?? []) {
    const name = String(subject?.name ?? "").trim();
    if (!name) continue;
    const poolIds = Array.isArray(subject?.pool_ids) ? subject.pool_ids : [];
    /* 主体在 @ 菜单里也要有缩略图：用它绑定的**第一张参考图**。
     *
     * 只写了描述、没绑图的主体没有图可显示，菜单里退回占位「主」。
     */
    const bound = poolIds.map((id) => poolEntryById(state, id)).filter(Boolean);
    result.push({
      id: String(subject?.id ?? ""),
      alias: `@${aliasKey(name)}`,
      name,
      kind: "subject",
      category: String(subject?.category ?? ""),
      filename: bound[0]?.filename ?? "",
      poolIds,
    });
  }
  return result;
}

export function shotMentions(state, shot) {
  // 主体在前、素材在后（用户已定：主体排前，素材照旧可用）。
  const result = [...subjectMentions(state, shot)];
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

/** @ 引用块的切词规则：与运行期 Python `mention_core._MENTION_CHARACTER` 一致。 */
const MENTION_CHARACTER = /[\w\u3400-\u9fff.\-]/;

/**
 * 扫描文本里的 @ 引用块区间 ``[start, end)``。
 *
 * 规则与运行期（Python ``mention_core.scan_mention_blocks``）**完全一致**：
 *   · 每个 ``@`` 处取**最长**匹配的已知别名；
 *   · 匹配不上就整段跳过（那是无效引用，界面上会高亮成红波浪线）。
 *
 * 高亮、整块删除、内核编译三处必须用同一套边界——否则会出现
 * 「界面上是一整块、内核按另一个边界切」的静默不一致。
 *
 * @param {string} text 文本
 * @param {Array} mentions 已知别名（对象带 ``alias`` 字段）
 * @returns {Array<{start:number,end:number,alias:string}>} 区间列表
 */
export function mentionBlocks(text, mentions) {
  const source = String(text ?? "");
  const aliases = [...new Set(
    (mentions ?? [])
      .map((item) => String(item?.alias ?? ""))
      .filter((alias) => alias.startsWith("@") && alias.length >= 2),
  )].sort((a, b) => b.length - a.length);
  const blocks = [];
  let cursor = 0;
  while (cursor < source.length) {
    if (source[cursor] !== "@") {
      cursor += 1;
      continue;
    }
    const matched = aliases.find((alias) => source.startsWith(alias, cursor));
    if (matched) {
      blocks.push({ start: cursor, end: cursor + matched.length, alias: matched });
      cursor += matched.length;
      continue;
    }
    let end = cursor + 1;
    while (end < source.length && MENTION_CHARACTER.test(source[end])) end += 1;
    cursor = end;
  }
  return blocks;
}

export function mentionFragment(input) {
  const cursor = input.selectionStart ?? input.value.length;
  const left = input.value.slice(0, cursor);
  const match = left.match(/@[^\s，。；;：:！？!?,、\n]*$/);
  if (!match) return null;
  const whole = match[0];
  /* 片段里可能**夹着上一个 @ 块**：选完一个主体/素材后光标紧贴别名末尾，
   * 用户接着再敲一个 @，整段会一起匹配上（"@heroine@"），查询词就变成
   * "heroine@"——匹配不到任何候选，菜单再也不弹。
   * 所以这里只取**最后一个 @** 之后的部分当查询词。 */
  const at = whole.lastIndexOf("@");
  if (at > 0) {
    return { start: cursor - whole.length + at, end: cursor, query: whole.slice(at + 1) };
  }
  return { start: cursor - whole.length, end: cursor, query: whole.slice(1) };
}

/* ------------------------------------------------------------------------ */
/* 内联块：提示词正文里的台词块与画面文字块                                */
/* ------------------------------------------------------------------------ */

/**
 * 内联块的种类标签。
 *
 * 与后端 `control_desk_dialogue.BLOCK_KIND_LABELS` **逐字一致**：
 * 界面上的「台词」「文字」就是正文里定界符写的那两个字。
 */
export const INLINE_BLOCK_LABELS = { dialogue: "台词", visible_text: "文字" };

/**
 * 内联块定界符：**零宽**编码。
 *
 * 为什么不用 «台词:d1» 这种可见写法：可见写法**占宽** —— 框内块的前后会
 * 留下一段黑空白（用户实测截图）；新插入的空块更是什么也不画，看着就是
 * 一段黑区，用户根本找不到块。零宽写法块与正文严丝合缝。
 *
 * 编码（与后端 `control_desk_dialogue` **逐字一致**）：
 * 每个定界符 5 个字符 —— 头一个是固定魔数（WJ），后四个是载荷
 * （每个字符 2 bit，大端）。载荷 0＝闭定界符；1..127＝台词块开定界符
 * （序号＝载荷）；128..255＝画面文字块开定界符（序号＝载荷-128）。
 */
export const INLINE_BLOCK_ALPHABET = ["\u200b", "\u2060", "\u200c", "\ufeff"];
const INLINE_BLOCK_MAGIC = "\u2060";
const INLINE_BLOCK_MARKER_LEN = 5;

/** 空块的可见占位符：块里还没写内容时，框内显示这个方块。 */
export const INLINE_BLOCK_PLACEHOLDER = "□";

/** 旧式可见定界符（老项目）：迁移到零宽写法时认。 */
const INLINE_BLOCK_OLD_OPEN = /«(台词|文字):([A-Za-z0-9_]+)»/y;
const INLINE_BLOCK_OLD_CLOSE = /«\/(台词|文字)»/g;
const INLINE_BLOCK_OLD_ID = /^[dv]\d+$/;

/** 块 id 里的序号（d12 → 12）；认不出来就当 1。 */
export const inlineBlockIndex = (id) => {
  const digits = String(id ?? "").replace(/\D/g, "");
  const number = Number.parseInt(digits || "1", 10);
  return Math.max(1, Math.min(127, Number.isFinite(number) ? number : 1));
};

/** 载荷值 → 5 个零宽字符。 */
const encodeInlineMarker = (value) => {
  const number = Number(value) & 0xff;
  let out = INLINE_BLOCK_MAGIC;
  for (let shift = 6; shift >= 0; shift -= 2) {
    out += INLINE_BLOCK_ALPHABET[(number >> shift) & 0x03];
  }
  return out;
};

/** 读 index 处的定界符载荷；那里不是定界符就返回 null。 */
const decodeInlineMarker = (text, index) => {
  if (text[index] !== INLINE_BLOCK_MAGIC) return null;
  if (index + INLINE_BLOCK_MARKER_LEN > text.length) return null;
  let value = 0;
  for (let offset = 1; offset < INLINE_BLOCK_MARKER_LEN; offset += 1) {
    const digit = INLINE_BLOCK_ALPHABET.indexOf(text[index + offset]);
    if (digit < 0) return null;
    value = (value << 2) | digit;
  }
  return value;
};

/** 块的开定界符（零宽：用户看不见，也不占宽）。 */
export function inlineBlockMarker(kind, id) {
  const base = kind === "visible_text" ? 128 : 0;
  return encodeInlineMarker(base + inlineBlockIndex(id));
}

/** 块的闭定界符（零宽；闭定界符不区分种类）。 */
export function inlineBlockEndMarker() {
  return encodeInlineMarker(0);
}

/** 序号 → 块 id（跟 nextBlockId 同一套命名）。 */
export function inlineBlockId(kind, index) {
  return (kind === "visible_text" ? "v" : "d") + index;
}

/**
 * 扫描正文里的内联块区间 `[start, end)`。
 *
 * 规则与运行期（Python `control_desk_dialogue.scan_inline_blocks`）**完全一致**：
 *   · 开定界符 `«台词:d1»` / `«文字:v1»`；
 *   · 闭定界符必须**同一种** `«/台词»` / `«/文字»`；
 *   · 定界符不成对 → 这段**退回纯文本**（不当作块，也不报错）。
 *
 * 高亮渲染、点击命中、复制剥离三处必须用同一套边界 ——
 * 否则会出现「界面上是一整块、内核按另一个边界切」的静默不一致。
 *
 * @param {string} text 文本
 * @returns {Array<{kind:string,id:string,start:number,end:number,content_start:number,content_end:number,content:string}>}
 */
export function scanInlineBlocks(text) {
  const source = String(text ?? "");
  const blocks = [];
  let cursor = 0;
  while (cursor < source.length) {
    const value = decodeInlineMarker(source, cursor);
    if (value !== null) {
      if (value === 0) {
        /* 孤立的闭定界符：跳过（后面还有块）。 */
        cursor += INLINE_BLOCK_MARKER_LEN;
        continue;
      }
      /* 开定界符：往后找下一个闭定界符（载荷 0）。 */
      let closeAt = -1;
      let scan = cursor + INLINE_BLOCK_MARKER_LEN;
      while (scan < source.length) {
        const found = decodeInlineMarker(source, scan);
        if (found === null) {
          scan += 1;
          continue;
        }
        if (found === 0) {
          closeAt = scan;
          break;
        }
        scan += INLINE_BLOCK_MARKER_LEN;
      }
      if (closeAt < 0) {
        /* 不成对：退回纯文本。 */
        cursor += INLINE_BLOCK_MARKER_LEN;
        continue;
      }
      const kind = value >= 128 ? "visible_text" : "dialogue";
      const index = value >= 128 ? value - 128 : value;
      const contentStart = cursor + INLINE_BLOCK_MARKER_LEN;
      blocks.push({
        kind,
        id: inlineBlockId(kind, index),
        start: cursor,
        end: closeAt + INLINE_BLOCK_MARKER_LEN,
        content_start: contentStart,
        content_end: closeAt,
        content: source.slice(contentStart, closeAt),
      });
      cursor = closeAt + INLINE_BLOCK_MARKER_LEN;
      continue;
    }
    /* 旧式可见定界符（老项目）：照旧认。 */
    INLINE_BLOCK_OLD_OPEN.lastIndex = cursor;
    const opened = INLINE_BLOCK_OLD_OPEN.exec(source);
    if (opened) {
      const label = opened[1];
      let matched = null;
      INLINE_BLOCK_OLD_CLOSE.lastIndex = opened.index + opened[0].length;
      let candidate = INLINE_BLOCK_OLD_CLOSE.exec(source);
      while (candidate) {
        if (candidate[1] === label) {
          matched = candidate;
          break;
        }
        candidate = INLINE_BLOCK_OLD_CLOSE.exec(source);
      }
      if (!matched) {
        cursor = opened.index + opened[0].length;
        continue;
      }
      const contentStart = opened.index + opened[0].length;
      blocks.push({
        kind: label === "文字" ? "visible_text" : "dialogue",
        id: opened[2],
        start: opened.index,
        end: matched.index + matched[0].length,
        content_start: contentStart,
        content_end: matched.index,
        content: source.slice(contentStart, matched.index),
      });
      cursor = matched.index + matched[0].length;
      continue;
    }
    cursor += 1;
  }
  return blocks;
}

/**
 * 把旧式可见定界符换成零宽定界符，并给空块补上可见占位符。
 *
 * 旧写法 «台词:d1» 占宽（框内留黑空白），新写法一个像素都不占。
 * id 不是 dN/vN 的块**原样保留**：它的参数按原 id 绑定，换编号会串位。
 * 空块补上占位符：空块也要看得见、点得到（否则用户找不到块）。
 *
 * @param {string} text 文本
 * @returns {string} 迁移后的文本
 */
export function migrateInlineBlockMarkers(text) {
  const source = String(text ?? "");
  const blocks = scanInlineBlocks(source);
  if (!blocks.length) return source;
  const pieces = [];
  let cursor = 0;
  for (const block of blocks) {
    pieces.push(source.slice(cursor, block.start));
    cursor = block.end;
    const content = source.slice(block.content_start, block.content_end);
    const oldFormat = source.slice(block.start, block.start + 1) === "«";
    if (oldFormat && !INLINE_BLOCK_OLD_ID.test(block.id)) {
      /* id 不是 dN/vN：原样保留（它的参数按原 id 绑定，换编号会串位）。 */
      pieces.push(
        source.slice(block.start, block.content_start),
        content || INLINE_BLOCK_PLACEHOLDER,
        source.slice(block.content_end, block.end),
      );
      continue;
    }
    const open = oldFormat
      ? inlineBlockMarker(block.kind, block.id)
      : source.slice(block.start, block.content_start);
    const close = oldFormat
      ? inlineBlockEndMarker()
      : source.slice(block.content_end, block.end);
    pieces.push(open, content || INLINE_BLOCK_PLACEHOLDER, close);
  }
  pieces.push(source.slice(cursor));
  return pieces.join("");
}

/**
 * 这个块待在哪一行（按正文里的定界符找）。
 *
 * @param {Array} rows 分行提示词
 * @param {string} blockId 块 id
 * @returns {number} 行号；找不到返回 -1
 */
export function inlineBlockRowIndex(rows, blockId) {
  const needle = String(blockId ?? "");
  if (!needle) return -1;
  const list = Array.isArray(rows) ? rows : [];
  for (let index = 0; index < list.length; index += 1) {
    const hit = scanInlineBlocks(list[index]?.text ?? "").find(
      (item) => String(item?.id ?? "") === needle,
    );
    if (hit) return index;
  }
  return -1;
}

/**
 * 块所在那一行的时间（起止秒）。
 *
 * @param {Array} rows 分行提示词
 * @param {string} blockId 块 id
 * @returns {object|null} {start, end}；找不到返回 null
 */
export function inlineBlockRowTimes(rows, blockId) {
  const index = inlineBlockRowIndex(rows, blockId);
  if (index < 0) return null;
  const row = rows[index] ?? {};
  const start = Number(row.start ?? 0) || 0;
  const end = Number(row.end ?? start) || start;
  return { start, end };
}

/**
 * 台词块／画面文字块的秒数跟分行提示词同步。
 *
 * 块写在哪一行，就属于那一行的时间段。本镜时长一改、行边界一挪，
 * 浮框里的「起始秒／结束秒」必须跟着走 —— 否则浮框还写着旧秒数，
 * 送进 H3 的台词时间却按新时间段走，界面上对不上。
 *
 * 规矩：
 *   · 块的秒数**正好等于**它原来那一行的起止 → 它是在「跟着行」，改成新行的起止；
 *   · 用户自己填过别的秒数 → 保留用户的值，只钳制回这一行的区间里。
 *
 * @param {object} shot 当前分镜（原地改 shot.inline_blocks）
 * @param {Array} oldRows 改动前的分行提示词
 * @param {Array} newRows 改动后的分行提示词
 * @returns {number} 改了几条
 */
export function syncInlineBlockTimes(shot, oldRows, newRows) {
  const blocks = Array.isArray(shot?.inline_blocks) ? shot.inline_blocks : [];
  if (!blocks.length) return 0;
  const before = Array.isArray(oldRows) ? oldRows : [];
  const after = Array.isArray(newRows) ? newRows : [];
  let touched = 0;
  for (let index = 0; index < after.length; index += 1) {
    const oldRow = before[index];
    const newRow = after[index];
    if (!newRow) continue;
    const newStart = Number(newRow.start ?? 0) || 0;
    const newEnd = Number(newRow.end ?? newStart) || newStart;
    for (const hit of scanInlineBlocks(newRow.text ?? "")) {
      const params = blocks.find((item) => String(item?.id ?? "") === String(hit?.id ?? ""));
      if (!params) continue;
      const rawStart = Number(params.start);
      const rawEnd = Number(params.end);
      const start = Number.isFinite(rawStart) ? rawStart : newStart;
      const end = Number.isFinite(rawEnd) ? rawEnd : newEnd;
      const followsRow = Boolean(
        oldRow &&
        start === (Number(oldRow.start ?? 0) || 0) &&
        end === (Number(oldRow.end ?? 0) || 0),
      );
      if (followsRow) {
        if (params.start !== newStart || params.end !== newEnd) {
          params.start = newStart;
          params.end = newEnd;
          touched += 1;
        }
        continue;
      }
      // 用户自己定过：保留用户的值，只钳制回这一行的区间里。
      const clampedStart = Math.min(Math.max(start, newStart), newEnd);
      const clampedEnd = Math.min(Math.max(end, clampedStart), newEnd);
      if (params.start !== clampedStart || params.end !== clampedEnd) {
        params.start = clampedStart;
        params.end = clampedEnd;
        touched += 1;
      }
    }
  }
  return touched;
}

/**
 * 输入框里的内联块整理：
 *   · 块里**已经有字了** → 占位符是多余的，删掉（它在前面后面都删）；
 *   · 块是空的 → 占位符补回去（空块也要看得见、点得到）。
 *
 * 占位符只是「这个块还空着」的标记：用户一动它（打字、粘贴），
 * 块里就有真话了，占位符就该让位。
 *
 * 不靠「和上一次的值比」来定位：那样只要有别处改过值，基准就偏，
 * 会出现「打一个字没反应、打第二个字才消失」这种怪事。
 *
 * @param {string} value 现在的文本
 * @param {number} caret 现在的光标位置
 * @returns {{value: string, caret: number}} 整理后的文本与光标
 */
export function normaliseInlineContent(value, caret) {
  let text = String(value ?? "");
  let pos = Math.max(0, Math.min(Number(caret) || 0, text.length));
  const blocks = scanInlineBlocks(text);
  for (let index = blocks.length - 1; index >= 0; index -= 1) {
    const block = blocks[index];
    const content = text.slice(block.content_start, block.content_end);
    if (!content || !content.includes(INLINE_BLOCK_PLACEHOLDER)) continue;
    /* 内容里只剩占位符 → 它就是「空」的标记，留着（空块也要看得见）。 */
    if (!content.split(INLINE_BLOCK_PLACEHOLDER).join("").trim()) continue;
    let rebuilt = "";
    for (const ch of content) {
      if (ch === INLINE_BLOCK_PLACEHOLDER) continue;
      rebuilt += ch;
    }
    const cut = block.content_start;
    text = text.slice(0, cut) + rebuilt + text.slice(block.content_end);
    /* 光标前面删掉了几个占位符，光标就往前挪几个。 */
    if (pos > cut) {
      let before = 0;
      for (let i = 0; i < Math.min(pos - cut, content.length); i += 1) {
        if (content[i] === INLINE_BLOCK_PLACEHOLDER) before += 1;
      }
      pos = Math.max(cut, pos - before);
    }
  }
  /* 空块补占位符：从后往前补，偏移才不会乱。 */
  const empty = scanInlineBlocks(text);
  for (let index = empty.length - 1; index >= 0; index -= 1) {
    const block = empty[index];
    const content = text.slice(block.content_start, block.content_end);
    if (content.trim()) continue;
    const at = block.content_start;
    text = text.slice(0, at) + INLINE_BLOCK_PLACEHOLDER + text.slice(at);
    if (pos > at) pos += 1;
  }
  return { value: text, caret: pos };
}

/** 复制到剪贴板时把定界符剥掉：用户复制的是台词原文，不是内部标记。 */
export function stripInlineBlockMarkers(text) {
  return String(text ?? "")
    .replace(/[\u200b\u2060\u200c\ufeff]/g, "")
    .replace(/«[^»]*»?/g, "")
    .split(INLINE_BLOCK_PLACEHOLDER)
    .join("");
}

/**
 * 这一段文本里有多少个**失效**的块定界符字符。
 *
 * 定界符是零宽的，用户看不见。编辑正文时（从别处粘贴、拆开一个块、手改文本）
 * 很容易留下残渣：不成对的开定界符、落在块内容里的嵌套定界符。
 * 这些字符会一路走进最终提示词（甚至钻进 ``<d>`` 里），必须能被发现。
 *
 * 规则与后端 ``control_desk_dialogue.strip_stray_block_markers`` **完全一致**：
 * 合法配对的定界符不算残渣（开定界符与闭定界符保留，**块内容里的零宽字符算残渣**）。
 *
 * @param {string} text 文本
 * @returns {number} 残渣字符个数
 */
export function strayMarkerCount(text) {
  const source = String(text ?? "");
  const blocks = scanInlineBlocks(source);
  const keep = new Set();
  for (const block of blocks) {
    for (let index = block.start; index < block.content_start; index += 1) keep.add(index);
    for (let index = block.content_end; index < block.end; index += 1) keep.add(index);
  }
  let stray = 0;
  for (let index = 0; index < source.length; index += 1) {
    if (keep.has(index)) continue;
    if (INLINE_BLOCK_ALPHABET.includes(source[index])) stray += 1;
  }
  return stray;
}

/**
 * 剥掉失效的块定界符残渣（合法配对的原样保留）。
 *
 * @param {string} text 文本
 * @returns {string} 清理后的文本
 */
export function stripStrayInlineBlockMarkers(text) {
  const source = String(text ?? "");
  const blocks = scanInlineBlocks(source);
  const keep = new Set();
  for (const block of blocks) {
    for (let index = block.start; index < block.content_start; index += 1) keep.add(index);
    for (let index = block.content_end; index < block.end; index += 1) keep.add(index);
  }
  let out = "";
  for (let index = 0; index < source.length; index += 1) {
    const char = source[index];
    if (keep.has(index) || !INLINE_BLOCK_ALPHABET.includes(char)) {
      out += char;
      continue;
    }
  }
  return out;
}

export function renderMentionHighlight(input, overlay, mentions) {
  const text = input.value;
  const sorted = [...mentions].sort((a, b) => String(b.alias).length - String(a.alias).length);
  /* 内联块：定界符画成透明（占宽不显形），内容画成整块带底色的 chip。 */
  const blocks = scanInlineBlocks(text);
  overlay.replaceChildren();
  let cursor = 0;
  let blockIndex = 0;
  const nextBlockStart = () => (blockIndex < blocks.length ? blocks[blockIndex].start : Infinity);
  while (cursor < text.length) {
    const block = blocks[blockIndex];
    if (block && block.start === cursor) {
      overlay.append(el("span", "h3sd-block-delim", text.slice(block.start, block.content_start)));
      overlay.append(
        el("span", `h3sd-block-chip h3sd-block-${block.kind}`, text.slice(block.content_start, block.content_end)),
      );
      overlay.append(el("span", "h3sd-block-delim", text.slice(block.content_end, block.end)));
      cursor = block.end;
      blockIndex += 1;
      continue;
    }
    if (text[cursor] !== "@") {
      const next = text.indexOf("@", cursor);
      /* 普通文本不能跨过块：下一个块的开头就是它的终点。 */
      const stop = Math.min(next < 0 ? text.length : next, nextBlockStart());
      overlay.append(document.createTextNode(text.slice(cursor, stop)));
      cursor = stop;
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
  /* 点块回调：命中内联块时把块交出去，让上层弹参数浮层。 */
  onBlockClick = null,
  /* 光标进出块时上报（上层据此提示「Esc 退出块输入」）。 */
  onBlockFocus = null,
  /* 块被删掉时上报（上层据此把参数条目一并摘掉）。 */
  onBlockRemoved = null,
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
  /* 初始行数决定空框的默认高度：textarea 默认 2 行，会比旁边的下拉框高一截。
     一行起步＝34px，与下拉框、输入框等高。
     内容里有换行时按行数给足：切换分镜会重建框（新框还没进 DOM，量不到内容
     高度），不按行数给足就会退回一行高——多行内容看不见了。 */
  const contentRows = String(value ?? "").split("\n").length;
  input.rows = Math.max(1, Number(rows) || 1, contentRows);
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
  /**
   * 空的内联块**整块**删除。
   *
   * 块里的内容是普通文字，退格要一个字一个字删（不能把整块抹掉）；
   * 但**空块**没有内容可删 —— 这时退格就是「把这个块删掉」，
   * 否则零宽定界符留着，用户根本没法把块清出去。
   *
   * @returns {boolean} 这次是否真的删掉了一整块
   */
  const deleteEmptyInlineBlock = (event) => {
    const blocks = scanInlineBlocks(input.value);
    if (!blocks.length) return false;
    const caret = input.selectionStart ?? 0;
    const anchor = input.selectionEnd ?? caret;
    if (anchor !== caret) return false;
    const target = blocks.find((block) => {
      /* 只剩占位符也算空块：里面没有真话，退格就是「把这个块删掉」。 */
      const content = input.value.slice(block.content_start, block.content_end);
      if (content.split(INLINE_BLOCK_PLACEHOLDER).join("").trim()) return false;
      return caret > block.start && caret <= block.end;
    });
    if (!target) return false;
    event.preventDefault();
    input.value = `${input.value.slice(0, target.start)}${input.value.slice(target.end)}`;
    /* 参数条目一并摘掉：不然会留下没有正文的孤儿条目。 */
    onBlockRemoved?.(target.id, target.kind);
    onChange?.(input.value);
    refresh();
    onCommit?.();
    input.focus({ preventScroll: true });
    input.setSelectionRange(target.start, target.start);
    reportBlockFocus();
    return true;
  };

  /**
   * 退格／删除键：**一次**删掉整个内联块。
   *
   * 块的定界符是零宽的：光标在块里按退格，浏览器本来要一个字一个字删，
   * 删完内容还得再按 5 次去啃那些**看不见**的定界符 —— 用户根本删不掉一个块。
   * 现在：光标在块里（**没有选区**）按退格或删除键 → 整块一起没。
   *
   * 有选区时不动手：用户是在改字，选中什么删什么（改字仍然一个字符一个字符来）。
   *
   * @returns {boolean} 这次是否真的删掉了一整块
   */
  const deleteInlineBlock = (event) => {
    const blocks = scanInlineBlocks(input.value);
    if (!blocks.length) return false;
    const caret = input.selectionStart ?? 0;
    const anchor = input.selectionEnd ?? caret;
    if (anchor !== caret) return false;
    const target = blocks.find(
      (block) => caret >= block.content_start && caret <= block.content_end,
    );
    if (!target) return false;
    event.preventDefault();
    input.value = `${input.value.slice(0, target.start)}${input.value.slice(target.end)}`;
    onBlockRemoved?.(target.id, target.kind);
    onChange?.(input.value);
    refresh();
    onCommit?.();
    input.focus({ preventScroll: true });
    input.setSelectionRange(target.start, target.start);
    reportBlockFocus();
    return true;
  };

  /**
   * @ 引用**整块**删除。
   *
   * 一个 @ 块是一块，不该被一个字一个字地删：光标贴着块尾按退格、
   * 贴着块首按删除、或者光标落在块中间，整块一起没。
   *
   * @returns {boolean} 这次是否真的删掉了一整块
   */
  const deleteMentionBlock = (event) => {
    const blocks = mentionBlocks(input.value, mentions());
    if (!blocks.length) return false;
    const caret = input.selectionStart ?? 0;
    const anchor = input.selectionEnd ?? caret;
    const low = Math.min(caret, anchor);
    const high = Math.max(caret, anchor);
    let target = null;
    if (anchor !== caret) {
      // 有选区：选区碰到哪块就删哪块。
      target = blocks.find((block) => high > block.start && low < block.end) ?? null;
    } else if (event.key === "Backspace") {
      // 光标在块内或紧贴块尾 → 往前删就是删整块。
      target = blocks.find((block) => caret > block.start && caret <= block.end) ?? null;
    } else if (event.key === "Delete") {
      // 光标在块内或紧贴块首 → 往后删就是删整块。
      target = blocks.find((block) => caret >= block.start && caret < block.end) ?? null;
    }
    if (!target) return false;
    event.preventDefault();
    const before = input.value.slice(0, target.start);
    const after = input.value.slice(target.end);
    input.value = `${before}${after}`;
    onChange?.(input.value);
    refresh();
    onCommit?.();
    input.focus({ preventScroll: true });
    input.setSelectionRange(target.start, target.start);
    return true;
  };

  /**
   * 点块：光标落在块里（内容或定界符）→ 回调，让上层弹参数浮层。
   *
   * 命中用**光标位置**而不是鼠标坐标：镜像层是 pointer-events:none，
   * 点击落在 textarea 上，浏览器已经把光标放到点中的那个字旁边了 ——
   * 直接用光标位置，天然跟「块在哪几个字之间」对齐。
   */
  const handleBlockClick = (event) => {
    if (!onBlockClick) return;
    const caret = input.selectionStart ?? 0;
    const blocks = scanInlineBlocks(input.value);
    const inContent = blocks.find(
      (block) => caret >= block.content_start && caret <= block.content_end,
    );
    const target =
      inContent || blocks.find((block) => caret >= block.start && caret < block.end);
    if (!target) return;
    onBlockClick(target, { event, input });
  };

  /**
   * 光标现在落在哪个块里（内容区间内）；不在块里返回 null。
   *
   * 「在块里」＝光标在开定界符之后、闭定界符之前（含两端）：
   * 这时候打进框里的字会进块里；越过闭定界符就是块外了。
   */
  const blockAtCaret = () => {
    const caret = input.selectionStart ?? 0;
    const block = scanInlineBlocks(input.value).find(
      (item) => caret >= item.content_start && caret <= item.content_end,
    );
    return block ?? null;
  };

  /**
   * 把「光标现在在哪个块」报给上层（上层据此提示「Esc 退出块输入」）。
   *
   * reason 区分两件事：
   *   · caret —— 光标动了（点、按键、删块之后）；
   *   · blur —— 输入框失焦（弹参数浮层时也会瞬时失焦，那一次别当真）。
   */
  const reportBlockFocus = () => {
    if (!onBlockFocus) return;
    onBlockFocus(blockAtCaret(), { input, reason: "caret" });
  };

  /**
   * 退出块输入：光标跳到块的**外面**（闭定界符之后）。
   *
   * 块用的是零宽定界符：光标停在块内容末尾时，闭定界符还剩 5 个零宽字符，
   * 用方向键得连按 5 次才出得去 —— 用户会以为「被困在块里」。
   * Esc 一下就出去；方向键在块边界也一次跳出去。
   *
   * @returns {boolean} 这次是否真的退出了块
   */
  const exitInlineBlock = () => {
    const block = blockAtCaret();
    if (!block) return false;
    input.focus({ preventScroll: true });
    input.setSelectionRange(block.end, block.end);
    reportBlockFocus();
    return true;
  };

  /**
   * 在光标处插入一段文字（内联块的定界符就是这么插进去的）。
   *
   * @param {string} text 要插入的文字
   * @param {number|null} caretOffset 插入后光标落在哪（相对新文本）
   * @param {number|null} at 插到哪儿（默认＝当前光标处）
   * @returns {number} 插入后光标应该落在的位置（相对新文本的偏移）
   */
  const insertAtCaret = (text, caretOffset = null, at = null) => {
    const caret = at === null ? (input.selectionStart ?? input.value.length) : at;
    input.value = `${input.value.slice(0, caret)}${text}${input.value.slice(caret)}`;
    const next = caret + (caretOffset === null ? text.length : caretOffset);
    onChange?.(input.value);
    refresh();
    onCommit?.();
    return next;
  };

  /**
   * 用 text **替换当前选区**；返回插入后光标应落在的位置。
   *
   * 「把选中的文字变成台词块」靠它：选中的字整段进块里，不会留在块外。
   *
   * @param {string} text 要写进去的文字
   * @param {number|null} caretOffset 光标落在新文字的哪个位置
   * @returns {number} 光标应落在的位置
   */
  const replaceSelection = (text, caretOffset = null) => {
    const start = input.selectionStart ?? 0;
    const end = input.selectionEnd ?? start;
    input.value = `${input.value.slice(0, start)}${text}${input.value.slice(end)}`;
    const next = start + (caretOffset === null ? text.length : caretOffset);
    onChange?.(input.value);
    refresh();
    onCommit?.();
    return next;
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
      const name = String(entry.name ?? "").toLowerCase();
      return !query
        || alias.includes(query)
        || name.includes(query)
        || String(entry.filename).toLowerCase().includes(query);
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
      if (entry.kind === "subject") {
        media.classList.add("h3sd-mention-subject");
        if (entry.filename) {
          /* 主体用它绑定的第一张参考图当缩略图（与素材同一套取图方式）。 */
          const image = el("img");
          image.src = viewUrl(entry.filename);
          image.alt = entry.alias;
          media.appendChild(image);
        } else {
          media.append(el("span", "", "主"));
        }
      } else if (entry.kind === "image") {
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
      if (entry.kind === "subject") {
        copy.append(el("small", "", `${subjectCategoryLabel(entry.category)} · ${entry.poolIds?.length ?? 0} 张参考图`));
      } else {
        copy.append(el("small", "", entry.filename));
      }
      const mark = bound.some((item2) => item2.id === entry.id) ? "已绑定" : "未绑定";
      item.append(media, copy, el("small", "", entry.kind === "subject" ? "主体" : mark));
      menu.appendChild(item);
    });
    popup.show();
  };

  input.addEventListener("input", (event) => {
    /* 输入法组字中：别动值（组字时改值会把输入法打断）。
       组字结束浏览器还会再发一次 input，那时再整理。 */
    if (event.isComposing) {
      onChange?.(input.value);
      refresh();
      renderMenu();
      reportBlockFocus();
      return;
    }
    /* 内联块整理：块里有真话了，占位符让位；空块补回占位符（空块也要看得见）。 */
    const next = normaliseInlineContent(input.value, input.selectionStart ?? 0);
    if (next.value !== input.value) {
      input.value = next.value;
      input.setSelectionRange(next.caret, next.caret);
    }
    onChange?.(input.value);
    refresh();
    renderMenu();
    reportBlockFocus();
  });
  input.addEventListener("scroll", syncScroll);
  input.addEventListener("click", handleBlockClick);
  /* 光标进出块：报给上层（提示「Esc 退出块输入」）。 */
  input.addEventListener("click", reportBlockFocus);
  input.addEventListener("keyup", reportBlockFocus);
  input.addEventListener("select", reportBlockFocus);
  input.addEventListener("focus", reportBlockFocus);
  /* 复制：把定界符剥掉 —— 用户复制的是台词原文，不是内部标记。 */
  input.addEventListener("copy", (event) => {
    const clipboard = event.clipboardData;
    if (!clipboard) return;
    const start = input.selectionStart ?? 0;
    const end = input.selectionEnd ?? start;
    const selected = input.value.slice(start, end);
    const hasMarker =
      selected.includes("«") ||
      selected.includes("»") ||
      INLINE_BLOCK_ALPHABET.some((symbol) => selected.includes(symbol));
    if (!hasMarker) return;
    clipboard.setData("text/plain", stripInlineBlockMarkers(selected));
    event.preventDefault();
  });
  input.addEventListener("keydown", (event) => {
    /* Esc：先关 @ 菜单；光标在块里就顺手退出块输入。 */
    if (event.key === "Escape") {
      popup.hide();
      if (exitInlineBlock()) event.preventDefault();
      return;
    }
    /* 方向键在块边界一次跳出：不用连按 5 次穿过零宽定界符。 */
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      const caret = input.selectionStart ?? 0;
      const anchor = input.selectionEnd ?? caret;
      if (anchor === caret) {
        const blocks = scanInlineBlocks(input.value);
        const hit =
          event.key === "ArrowRight"
            ? blocks.find((block) => caret === block.content_end)
            : blocks.find((block) => caret === block.content_start);
        if (hit) {
          event.preventDefault();
          const to = event.key === "ArrowRight" ? hit.end : hit.start;
          input.setSelectionRange(to, to);
          reportBlockFocus();
          return;
        }
      }
    }
    if (event.key === "Backspace" || event.key === "Delete") {
      if (deleteEmptyInlineBlock(event)) return;
      /* @ 提及是更小的单位：块里套着 @ 时，删的是 @，不是整个块。 */
      if (deleteMentionBlock(event)) return;
      /* 块里按退格＝删掉整个块（一次删干净，不用去啃看不见的定界符）。 */
      deleteInlineBlock(event);
    }
  });
  /* 双击整块选中：先选中，再按一次退格就整块删掉。 */
  input.addEventListener("dblclick", (event) => {
    const blocks = mentionBlocks(input.value, mentions());
    const caret = input.selectionStart ?? 0;
    const target = blocks.find((block) => caret >= block.start && caret <= block.end);
    if (!target) return;
    event.preventDefault();
    input.setSelectionRange(target.start, target.end);
  });
  /* 失焦就收菜单。
   *
   * 这里**不能**再挂延时关闭：候选按下时已经 preventDefault 过，焦点本来
   * 就不会离开输入框；一旦这里还延时关菜单，机器慢的时候 mouseup 落在
   * 菜单关掉之后，click 就落空了，文件名一个字符都打不出来。
   */
  input.addEventListener("blur", () => {
    popup.hide();
    onBlockFocus?.(null, { input, reason: "blur" });
  });
  // 用户拖 textarea 下沿改高度、或滚动条出现导致可用宽度变化时，镜像层要重新对齐
  if (typeof ResizeObserver !== "undefined") {
    /* 建框的时候它**还没进 DOM**，量不到 scrollHeight，高度会停在 1 行；
     * 切换分镜会整块重渲染（重新建框），切回来又变回 1 行——多行内容看不到了。
     * 这里第一次量到宽度就按内容重新撑开；宽度变了也要重算（换行点变了）。
     * 只在宽度变化时重算，避免自己改高度又触发自己。 */
    let lastWidth = 0;
    new ResizeObserver(() => {
      syncBox();
      syncScroll();
      const width = input.clientWidth;
      if (width && width !== lastWidth) {
        lastWidth = width;
        grow();
      }
    }).observe(input);
  }
  refresh();
  return { wrap, input, refresh, renderMenu, insertAtCaret, replaceSelection };
}

/**
 * 一行「起始秒 / 结束秒 / 内容 / ＋行 / 删行」——**三处共用的同一套行控件**。
 *
 * 分行提示词、台词行、画面可见文字行都用它：动作集与按钮文案完全一致
 * （＋行 / 删行），时间输入统一两个数字框，列宽由 CSS 固定
 * （固定列宽 + 内容列 1fr + 读数列右对齐）。
 *
 * 时间怎么改由调用方决定（分行提示词两行共享边界，台词行各自独立），
 * 这里只负责把控件按同一套样子造出来。
 *
 * @param {object} options
 * @param {number} options.start 起始秒
 * @param {number} options.end 结束秒
 * @param {number} options.max 本镜时长（秒），用来钳制输入
 * @param {number} options.index 行号（从 0 起），只用于无障碍标签
 * @param {HTMLElement} [options.content] 内容控件
 * @param {boolean} [options.startReadOnly] 起始秒是否只读
 * @param {boolean} [options.endReadOnly] 结束秒是否只读
 * @param {boolean} [options.removeDisabled] 删行按钮是否置灰
 * @param {string} [options.startHint] 起始秒的问号说明
 * @param {string} [options.endHint] 结束秒的问号说明
 * @param {string} [options.addHint] 「＋行」按钮的说明
 * @param {string} [options.removeHint] 「删行」按钮的说明
 * @param {(value: string) => void} [options.onStart] 改起始秒
 * @param {(value: string) => void} [options.onEnd] 改结束秒
 * @param {() => void} [options.onAdd] 点「＋行」
 * @param {() => void} [options.onRemove] 点「删行」
 * @returns {object} {row, startInput, endInput}
 */
export function timedLineRow({
  start = 0,
  end = 0,
  max = 0,
  index = 0,
  content = null,
  startReadOnly = false,
  endReadOnly = false,
  removeDisabled = false,
  startHint = "",
  endHint = "",
  startTitle = "",
  endTitle = "",
  addHint = "在本格后面加一行",
  removeHint = "删掉这一行",
  onStart = null,
  onEnd = null,
  onAdd = null,
  onRemove = null,
} = {}) {
  const row = el("div", "h3sd-prompt-row");
  const startInput = el("input", "h3sd-input h3sd-num");
  startInput.type = "number";
  startInput.step = "0.1";
  startInput.min = "0";
  startInput.max = String(max);
  startInput.value = String(start);
  startInput.setAttribute("aria-label", `第 ${index + 1} 行起始秒`);
  startInput.title = startTitle || startHint;
  startInput.readOnly = startReadOnly;
  startInput.addEventListener("change", () => onStart?.(startInput.value));
  const endInput = el("input", "h3sd-input h3sd-num");
  endInput.type = "number";
  endInput.step = "0.1";
  endInput.min = "0";
  endInput.max = String(max);
  endInput.value = String(end);
  endInput.setAttribute("aria-label", `第 ${index + 1} 行结束秒`);
  endInput.title = endTitle || endHint;
  endInput.readOnly = endReadOnly;
  endInput.addEventListener("change", () => onEnd?.(endInput.value));
  const startCell = el("div", "h3sd-prompt-cell");
  startCell.append(startInput);
  if (startHint) startCell.append(hintIcon(startHint));
  const endCell = el("div", "h3sd-prompt-cell");
  endCell.append(endInput);
  if (endHint) endCell.append(hintIcon(endHint));
  const actions = el("div", "h3sd-prompt-row-actions");
  const addButton = button("h3sd-mini", "＋行", () => onAdd?.());
  addButton.title = addHint;
  const removeButton = button("h3sd-mini danger", "删行", () => onRemove?.());
  removeButton.title = removeHint;
  removeButton.disabled = removeDisabled;
  actions.append(addButton, removeButton);
  row.append(startCell, endCell);
  if (content) row.append(content);
  row.append(actions);
  return { row, startInput, endInput, addButton, removeButton };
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
  /* 点块回调：命中内联块时把块交出去。 */
  onBlockClick = null,
  /* 光标进出块时上报（上层据此提示「Esc 退出块输入」）。 */
  onActiveBlock = null,
  /* 参数表里已占用的块 id：新块不能重号（参数按 id 绑定，重号会串位）。 */
  reservedBlockIds = () => [],
  /* 块被删掉时上报（上层据此把参数条目一并摘掉）。 */
  onRemoveBlock = null,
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
  /** 每个输入框的句柄：插入内联块时要找到「光标现在在哪一行」。 */
  const rowBoxes = [];
  /** 最后被点过的那一行：插入块时插到这一行里。 */
  let focusedBox = null;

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
    rowBoxes.length = 0;
    local.forEach((row, index) => {
      const box = promptBox({
        value: row.text,
        mentions,
        candidates,
        autoGrow: true,
        onChange: (value) => {
          row.text = value;
          emit();
          // 残渣提示要跟着打字实时刷新：不然用户打完字才知道正文里有脏字符。
          updateNotice?.();
        },
        onCommit,
        onBlockClick,
        onBlockFocus: (block, detail) => onActiveBlock?.(block, detail),
        onBlockRemoved: (id, kind) => onRemoveBlock?.(id, kind),
      });
      box.input.addEventListener("focus", () => {
        focusedBox = box;
      });
      rowBoxes.push(box);
      // 与台词行、画面可见文字行**同一套**行控件（动作与文案完全一致）。
      const built = timedLineRow({
        start: row.start,
        end: row.end,
        max,
        index,
        content: box.wrap,
        startReadOnly: index === 0,
        endReadOnly: index === local.length - 1,
        removeDisabled: local.length <= 1,
        startHint: index === 0 ? "首行的起始秒固定为 0" : "",
        endHint: index === local.length - 1 ? "末行的结束秒由分镜时长决定" : "",
        startTitle:
          index === 0
            ? "首行的起始秒固定为 0"
            : "与上一行共享的时间点：改这里，上面那行的结束秒跟着变",
        endTitle:
          index === local.length - 1
            ? "末行的结束秒由分镜时长决定"
            : "与下一行共享的时间点：改这里，下面那行的起始秒跟着变",
        addHint: "在本格后面加一行：这一格的时间会拆成两半",
        removeHint: "删掉这一行：它的时间并进上一行",
        onStart: (value) => setStart(index, value),
        onEnd: (value) => setEnd(index, value),
        onAdd: () => addRow(index),
        onRemove: () => removeRow(index),
      });
      list.appendChild(built.row);
      /* 正文里有失效的块定界符（零宽、用户看不见）→ 挂一条提示 + 一键清理。
         这些字符会走进最终提示词（甚至钻进 <d> 里），必须让用户能发现。 */
      let notice = null;
      const updateNotice = () => {
        const count = strayMarkerCount(row.text);
        if (!count) {
          notice?.remove();
          notice = null;
          return;
        }
        if (!notice) {
          notice = el("div", "h3sd-stray-note");
          list.appendChild(notice);
        }
        notice.replaceChildren();
        notice.append(
          el(
            "span",
            "",
            `这一行有 ${count} 个失效的块定界符（复制粘贴或改字留下的，会进最终提示词）`,
          ),
        );
        const fix = button("h3sd-btn", "清理", () => {
          const cleaned = stripStrayInlineBlockMarkers(row.text);
          if (cleaned === row.text) return;
          row.text = cleaned;
          box.input.value = cleaned;
          emit();
          onCommit?.();
          renderRows();
        });
        fix.title = "把这一行里失效的定界符残渣删掉（合法的块不受影响）";
        notice.appendChild(fix);
      };
      updateNotice();
      rowNodes.push({ start: built.startInput, end: built.endInput });
    });
  }

  /**
   * 插入／转换一个内联块。
   *
   * 三种情形（看光标与选区）：
   *   ① **有选区、选区在纯正文里** → 把选中的文字**包成新块**
   *      （「点＋台词把选定的文字变成台词」就是这一条）。
   *   ② **有选区、选区落在某个已有块的内容里** → 把那个块**改成目标种类**
   *      （台词块 ⇄ 画面文字块）。块不能套块，所以不新建块。
   *   ③ **没有选区** → 在光标处插一个空块（老行为）。
   *
   * 选区横跨定界符（选到了块标记）→ 什么都不改：套块会套出嵌套。
   *
   * 没有聚焦的行就当最后一行的末尾（总得有个地方插）。
   *
   * @param {string} kind 块的种类：dialogue / visible_text
   * @returns {object|null} {kind, id, action, message}
   */
  const insertBlock = (kind) => {
    const box = focusedBox || rowBoxes[rowBoxes.length - 1];
    if (!box) return null;
    const label = INLINE_BLOCK_LABELS[kind] ?? "块";
    const value = box.input.value;
    const selStart = box.input.selectionStart ?? 0;
    const selEnd = box.input.selectionEnd ?? selStart;
    const selected = value.slice(selStart, selEnd);
    const blocks = scanInlineBlocks(value);
    const hasSelection = selEnd > selStart && selected.trim().length > 0;
    /* 分配块 id：正文里这个种类已用掉的序号、参数表已占用的 id，都要避开。 */
    const allocateId = () => {
      const used = new Set(
        blocks
          .filter((block) => block.kind === kind)
          .map((block) => inlineBlockIndex(block.id)),
      );
      const reserved = new Set(reservedBlockIds().map((id) => String(id ?? "")));
      let index = 1;
      while (index < 127 && (used.has(index) || reserved.has(inlineBlockId(kind, index)))) {
        index += 1;
      }
      return inlineBlockId(kind, index);
    };
    if (hasSelection) {
      const overlap = blocks.filter((block) => selStart < block.end && selEnd > block.start);
      if (!overlap.length) {
        /* ① 纯正文里的选区 → 包成新块。 */
        const id = allocateId();
        const open = inlineBlockMarker(kind, id);
        const close = inlineBlockEndMarker();
        const caret = box.replaceSelection(
          `${open}${selected}${close}`,
          open.length + selected.length,
        );
        box.input.focus({ preventScroll: true });
        box.input.setSelectionRange(caret, caret);
        return { kind, id, action: "wrapped", message: `已把选中的文字变成${label}块` };
      }
      if (overlap.length === 1) {
        const block = overlap[0];
        if (selStart >= block.content_start && selEnd <= block.content_end) {
          if (block.kind === kind) {
            return { kind, id: block.id, action: "unchanged", message: `这段已经是${label}块了` };
          }
          /* ② 选区在某个块的内容里 → 把那个块改成目标种类。 */
          const id = allocateId();
          const open = inlineBlockMarker(kind, id);
          box.input.value = `${value.slice(0, block.start)}${open}${value.slice(block.content_start)}`;
          /* 派发 input 事件：行数据（prompt_rows）与落盘都跟着走。 */
          box.input.dispatchEvent(new Event("input", { bubbles: true }));
          box.input.focus({ preventScroll: true });
          box.input.setSelectionRange(selStart, selStart);
          return {
            kind,
            id,
            previousId: block.id,
            action: "converted",
            message: `已把这段改成${label}块`,
          };
        }
      }
      return { kind, id: null, action: "blocked", message: "选区跨到块里了，不能再套块" };
    }
    /* ③ 没有选区 → 光标处插一个空块。 */
    const id = allocateId();
    const open = inlineBlockMarker(kind, id);
    const close = inlineBlockEndMarker();
    /* 光标在别的块**里面** → 新块插到那个块**后面**。
       块不能套块：套了以后内层的闭定界符会被外层当成自己的，
       内层块的参数也就没人认了（新块直接落在外块尾巴上）。 */
    let at = box.input.selectionStart ?? box.input.value.length;
    const inside = blocks.find((block) => at > block.start && at < block.end);
    if (inside) at = inside.end;
    /* 中间放一个可见占位符：新插入的块一眼看得见，也能点进去直接打字。 */
    const caret = box.insertAtCaret(open + INLINE_BLOCK_PLACEHOLDER + close, open.length, at);
    box.input.focus({ preventScroll: true });
    box.input.setSelectionRange(caret, caret);
    return { kind, id, action: "inserted", message: `已插入一个空${label}块` };
  };

  renderRows();
  return { wrap, refresh: refreshNumbers, insertBlock };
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
 * 媒体扩展名清单（按素材类型分组）。
 *
 * 这份清单是「文件选择窗口」的唯一依据：accept 用**扩展名**而不是 MIME 通配，
 * Chromium 才会把三类合成**一个**「自定义文件」筛选条目 ——
 * 用 image/*,video/*,audio/* 会被拆成三个条目、默认只显示第一种，
 * 于是「一次选不了图片、视频、声音」。
 *
 * 与后端 control_desk_materials.KIND_EXTENSIONS 一一对应（tests 会逐条比对）。
 */
export const MEDIA_EXTENSIONS_BY_KIND = {
  image: [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".avif", ".svg"],
  video: [".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".mpeg", ".mpg"],
  audio: [".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma"],
};

/** 全部媒体扩展名拼成的 accept：图 + 视 + 声一次选。 */
export const MEDIA_ACCEPT = Object.values(MEDIA_EXTENSIONS_BY_KIND).flat().join(",");

/** 某一种素材的 accept（关键帧 / 替换槽位用；不认识就给全部）。 */
export function acceptForKind(kind) {
  const list = MEDIA_EXTENSIONS_BY_KIND[kind];
  return list ? list.join(",") : MEDIA_ACCEPT;
}

/**
 * 按文件名判断素材类型：image / video / audio / 空串。
 *
 * 空串＝**不支持的文件类型**（既不是图也不是视也不是声）：多选场景下要把它挑出来
 * 报出文件名，而不是当图片塞进图位（detectMediaKind 对未知扩展名兜底是 image）。
 *
 * @param {File} file 用户选的文件
 * @returns {string} image / video / audio / ""（不支持）
 */
export function mediaKindOfFile(file) {
  const name = String(file?.name ?? "").toLowerCase();
  for (const [kind, list] of Object.entries(MEDIA_EXTENSIONS_BY_KIND)) {
    if (list.some((extension) => name.endsWith(extension))) return kind;
  }
  return "";
}

/** 直传阈值：超过这个大小就改走分片（服务端 --max-upload-size 默认 100MB）。 */
export const DIRECT_POST_LIMIT = 8 * 1024 * 1024;

/** 每一片多大：4MB，够小，任何合理的服务端上限都吃得下。 */
export const CHUNK_SIZE = 4 * 1024 * 1024;

/**
 * 上传失败：带一个 HTTP 状态码，好让上层判断要不要改走分片。
 *
 * 文案里**不带**「上传失败：」前缀 —— 调用方会统一加一次，
 * 否则弹窗里会出现「上传失败：上传失败：413」这种双份前缀。
 */
function uploadError(message, status = 0) {
  const error = new Error(message);
  error.status = status;
  return error;
}

/**
 * 一次 POST 把文件整个塞给 ComfyUI 的 /upload/image。
 *
 * 服务端的请求体上限是 --max-upload-size（默认 100MB），超过就在**进路由之前**
 * 被掐掉 → 413。所以大文件不能走这条路。
 */
async function uploadAssetDirect(file, kind, subfolder) {
  const body = new FormData();
  body.append("image", file, file.name);
  body.append("type", "input");
  body.append("overwrite", "true");
  if (subfolder) body.append("subfolder", String(subfolder));
  const response = await api.fetchApi("/upload/image", { method: "POST", body });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw uploadError(
      response.status === 413
        ? "413：文件超过服务端单次上传上限"
        : `服务端拒绝了这次上传（${response.status}）`,
      response.status,
    );
  }
  const name = payload?.name ? `${payload.subfolder ? `${payload.subfolder}/` : ""}${payload.name}` : "";
  if (!name) throw uploadError("上传接口没有返回文件名");
  const resolved = kind || detectMediaKind(name, file.type);
  return {
    filename: name,
    kind: resolved,
    alias: filenameAlias(name, "素材"),
    type: payload?.type ?? resolved,
  };
}

/**
 * 分片上传一个素材：一片一片传到服务端临时目录，全部到齐后再提交落盘。
 *
 * 与导演包的导入是同一套机制（control_desk_upload.append_chunk）：
 *   ① 每片 4MB 单独 POST —— 单次请求体永远低于服务端上限，不会再 413；
 *   ② 服务端把每片**追加**到暂存文件，浏览器内存里始终只有一片；
 *   ③ 最后一次 commit 由服务端核对「已收字节 == 总长度」，齐了才把文件搬进输入目录，
 *      没齐就拒绝 —— 输入目录里不会留下半截视频。
 *
 * @param {File} file 用户选的文件
 * @param {object} options
 * @param {string} [options.kind] 期望的类型；留空按文件名判断
 * @param {string} [options.project] 项目名（服务端据此算落盘目录）
 * @param {function} [options.onProgress] 进度回调 (已传字节, 总字节)
 * @param {function} [options.onChunked] 触发分片时的回调（用来弹进度窗）
 * @returns {Promise<{filename: string, kind: string, alias: string, type: string}>}
 */
export async function uploadAssetInChunks(file, options = {}) {
  const { kind = "", project = "", onProgress, onChunked } = options;
  const total = Number(file?.size ?? 0);
  // token 加 m- 前缀：与导演包的暂存 token 隔开，两边不会撞。
  const token = `m-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
  onChunked?.({ file, total, chunkSize: CHUNK_SIZE });
  let offset = 0;
  while (offset < total) {
    const end = Math.min(offset + CHUNK_SIZE, total);
    const chunk = await file.slice(offset, end).arrayBuffer();
    const query = new URLSearchParams({
      token,
      offset: String(offset),
      total: String(total),
      name: file?.name ?? "",
    });
    const response = await api.fetchApi(`/h3sd/materials/upload-chunk?${query.toString()}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: chunk,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload?.ok === false) {
      throw uploadError(payload?.error || `分片上传失败：${response.status}`, response.status);
    }
    offset = end;
    onProgress?.(offset, total);
  }
  const response = await api.fetchApi("/h3sd/materials/upload-commit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, name: file?.name ?? "", project: String(project ?? "") }),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload?.ok === false) {
    throw uploadError(payload?.error || `分片上传没有完成：${response.status}`, response.status);
  }
  const name = String(payload?.filename ?? "");
  if (!name) throw uploadError("上传接口没有返回文件名");
  const resolved = kind || payload?.kind || detectMediaKind(name, file.type);
  return {
    filename: name,
    kind: resolved,
    alias: filenameAlias(name, "素材"),
    type: payload?.type ?? resolved,
  };
}

/**
 * 上传一个素材到 ComfyUI 输入目录。
 *
 * 小文件照旧一次 POST；大文件（> 8MB）直接分片；
 * 直传真的撞上 413（服务端上限比 8MB 还小）也自动改走分片 —— 用户不用知道。
 *
 * @param {File} file
 * @param {object} options
 * @param {string} [options.kind] 期望的类型；留空则按文件名/MIME 自动判断。
 * @param {string} [options.subfolder] 输入目录下的子目录；留空＝直接落在输入目录根。
 *   素材库上传会传 ``H3ShotDirector/<项目名>/``，让本项目造出来的文件集中在一起，
 *   面板上就能按路径区分「删除」（删盘）与「移出」（不动磁盘）。
 * @param {string} [options.project] 项目名（分片提交时服务端据此算落盘目录）
 * @param {function} [options.onProgress] 分片进度回调 (已传字节, 总字节)
 * @param {function} [options.onChunked] 触发分片时的回调（用来弹进度窗）
 * @returns {Promise<{filename: string, kind: string, alias: string, type: string}>}
 */
export async function uploadAsset(file, options = {}) {
  const { kind = "", subfolder = "", project = "", onProgress, onChunked } = options;
  if (Number(file?.size ?? 0) > DIRECT_POST_LIMIT) {
    return uploadAssetInChunks(file, { kind, project, onProgress, onChunked });
  }
  try {
    return await uploadAssetDirect(file, kind, subfolder);
  } catch (error) {
    if (error?.status === 413) {
      return uploadAssetInChunks(file, { kind, project, onProgress, onChunked });
    }
    throw error;
  }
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
 * @param {string} [options.project] 项目名（分片上传时服务端据此算落盘目录）
 * @param {function} [options.onProgress] 分片进度回调 (已传字节, 总字节)
 * @param {function} [options.onChunked] 触发分片时的回调（用来弹进度窗）
 * @returns {Promise<{entry: object, pool: Array}>} 新增（或复用）的条目与新的素材池
 */
export async function uploadIntoPool(file, options = {}) {
  const { kind = "", subfolder = "", pool = [], project = "", onProgress, onChunked } = options;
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
  const uploaded = await uploadAsset(renamed, { kind, subfolder, project, onProgress, onChunked });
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

/**
 * 项目素材目录名（``H3ShotDirector/`` 下面那一层）。
 *
 * 清洗规则与后端 ``control_desk_materials.project_subdir`` **一字不差**：
 * 非法字符换下划线 → 空白压成下划线 → 去掉首尾的 `` . _``。
 * 两边一旦漂移，后果是「上传落在 A 目录、界面按 B 目录过滤」：素材会凭空消失。
 * （tests/test_project_material_scope.py 会逐条比对两边。）
 *
 * @param {string} project 项目名
 * @returns {string} 目录名；项目没名字时返回空串
 */
export function projectMaterialFolderOf(project = "") {
  const raw = String(project ?? "").trim();
  if (!raw) return "";
  const cleaned = raw
    .replace(/[<>:"/\\|?*\u0000-\u001f]+/g, "_")
    .replace(/\s+/g, "_")
    .replace(/^[.\s_]+|[.\s_]+$/g, "");
  return cleaned;
}

/**
 * 素材路径属于哪个项目目录。
 *
 * ``H3ShotDirector/<项目>/xxx`` → ``<项目>``；
 * ``H3ShotDirector/xxx``（旧素材，没有项目归属）与输入目录根下的文件 → 空串。
 *
 * @param {string} filename 相对 ComfyUI 输入目录的路径
 * @returns {string} 项目目录名；不属于任何项目时为空串
 */
export function materialProjectFolder(filename = "") {
  const path = String(filename ?? "").replaceAll("\\", "/");
  const root = PRODUCT_META.import_subdir || PROJECT_DIRNAME;
  if (!path.startsWith(`${root}/`)) return "";
  const rest = path.slice(root.length + 1);
  const slash = rest.indexOf("/");
  if (slash <= 0) return "";
  return rest.slice(0, slash);
}

/**
 * 这份素材是不是当前项目的。
 *
 * 口径是**严格**的：只认当前项目文件夹里的那些。
 *   · 当前项目目录里 → 是；
 *   · 别的项目目录里 → 不是（换了项目就不该再出现，也不该再能 @）；
 *   · 专属目录根下的旧素材、输入目录根下的文件 → 也不是（它们不属于任何项目，
 *     项目文件夹之外的东西不进项目素材库）。
 *
 * 项目还没起名字时，它的素材目录就是专属目录的根（H3ShotDirector/）：
 * 根下的文件算本项目的，别的项目子目录里的不算。
 *
 * @param {object} entry 素材池条目
 * @param {string} project 当前项目名
 * @returns {boolean}
 */
export function isMaterialOfProject(entry, project = "") {
  const filename = String(entry?.filename ?? "").replaceAll("\\", "/");
  if (!filename) return false;
  const root = PRODUCT_META.import_subdir || PROJECT_DIRNAME;
  const folder = projectMaterialFolderOf(project);
  const prefix = folder ? `${root}/${folder}/` : `${root}/`;
  if (!filename.startsWith(prefix)) return false;
  if (!folder) {
    // 未命名项目：专属目录根下的文件算，别人的项目子目录里的不算。
    if (filename.slice(prefix.length).includes("/")) return false;
  }
  return true;
}

/**
 * 当前项目能用的素材池（别的项目的素材一律剔除）。
 *
 * 素材池是**一份全局的工作台状态**：换项目时池子会换成新项目的快照，
 * 但池里仍可能留着别的项目目录下的素材（项目改名、旧项目迁移、手工导入）。
 * 左栏素材列表、@ 候选、素材库计数一律只认这一份 ——
 * 否则「换了项目还能用旧项目的素材」，成片就会串素材。
 *
 * @param {object} state 总控台状态
 * @returns {Array<object>} 素材池条目
 */
export function projectScopedPool(state) {
  const project = normalizeProjectName(state?.project?.name ?? "");
  const pool = Array.isArray(state?.materials?.pool) ? state.materials.pool : [];
  return pool.filter((entry) => isMaterialOfProject(entry, project));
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
    .h3sd-confirm-check{display:flex;gap:8px;align-items:flex-start;margin-top:12px;padding:10px 12px;border:1px solid #2b3f4c;border-radius:8px;background:#0e161d;white-space:normal;cursor:pointer}
    .h3sd-confirm-check input{margin-top:2px;accent-color:#d18a4a}
    .h3sd-confirm-check span{font-size:12.5px;color:#a9bcc8}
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
 *
 * 传了 `checkbox` 时返回值变成 `{confirmed, checked}`，没传则仍是布尔值——
 * 这样既有调用点一行都不用改，需要勾选的场景又能一次问完两件事。
 *
 * @param {{label: string, defaultChecked?: boolean}} [checkbox] 选项勾选框
 * @returns {Promise<boolean|{confirmed: boolean, checked: boolean}>}
 */
export function confirmDialog({
  title = "确认操作",
  message = "",
  confirmText = "确定",
  cancelText = "取消",
  danger = false,
  checkbox = null,
} = {}) {
  ensureModalStyles();
  return new Promise((resolve) => {
    const overlay = el("div", "h3sd-modal");
    const card = el("section", "h3sd-confirm-card");
    const head = el("header", "h3sd-modal-head");
    head.append(el("h2", "", title));
    const body = el("div", "h3sd-confirm-body", message);
    let box = null;
    if (checkbox) {
      box = el("label", "h3sd-confirm-check");
      const input = el("input");
      input.type = "checkbox";
      input.checked = Boolean(checkbox.defaultChecked);
      box.append(input, el("span", "", String(checkbox.label || "")));
      body.append(box);
    }
    const foot = el("footer", "h3sd-modal-foot");
    const finish = (confirmed) => {
      overlay.remove();
      if (!checkbox) {
        resolve(confirmed);
        return;
      }
      const checked = Boolean(box?.querySelector("input")?.checked);
      resolve({ confirmed, checked: confirmed ? checked : false });
    };
    const cancel = button("h3sd-btn", cancelText, () => finish(false));
    const ok = button(`h3sd-btn ${danger ? "danger" : "primary"}`, confirmText, () => finish(true));
    foot.append(el("small", "", ""));
    if (cancelText) foot.append(cancel);
    foot.append(ok);
    card.append(head, body, foot);
    overlay.appendChild(card);
    overlay.addEventListener("pointerdown", (event) => {
      if (event.target === overlay) finish(false);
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
 * 带进度条的模态弹窗：上传这类要传一阵子的事，得让用户看见进度。
 *
 * 导演包导入与素材分片上传共用这一件（同类控件不许各写一份）。
 *
 * @param {object} options
 * @param {string} [options.title] 标题
 * @param {string} [options.note] 初始正文（进度文字会覆盖它）
 * @returns {{update: function(string, number): void, close: function(): void}}
 */
export function openProgressDialog({ title = "处理中…", note = "" } = {}) {
  ensureModalStyles();
  const style = el("style");
  style.textContent = `
    .h3sd-progress-card{width:min(420px,calc(100vw - 48px));border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}
    .h3sd-progress-body{padding:18px}
    .h3sd-progress-body p{margin:0 0 12px;font-size:13px;color:#c6d4db;white-space:pre-line}
    .h3sd-progress-bar{height:8px;border-radius:999px;background:#1d2c36;overflow:hidden}
    .h3sd-progress-fill{height:100%;width:0;border-radius:999px;background:linear-gradient(90deg,#65c8d8,#7ce9f8);transition:width .2s ease}
  `;
  document.head.appendChild(style);
  const overlay = el("div", "h3sd-modal");
  const card = el("section", "h3sd-progress-card");
  const head = el("header", "h3sd-modal-head");
  head.append(el("h2", "", title));
  const body = el("div", "h3sd-progress-body");
  const label = el("p", "", note || "准备中…");
  const bar = el("div", "h3sd-progress-bar");
  const fill = el("div", "h3sd-progress-fill");
  bar.append(fill);
  body.append(label, bar);
  card.append(head, body);
  overlay.append(card);
  document.body.appendChild(overlay);
  return {
    update(text, ratio) {
      label.textContent = text;
      fill.style.width = `${Math.max(0, Math.min(1, Number(ratio) || 0)) * 100}%`;
    },
    close() {
      overlay.remove();
      style.remove();
    },
  };
}

/* ------------------------------------------------------------------------ */
/* 抽屉的展开状态                                                            */
/* ------------------------------------------------------------------------ */

/**
 * 抽屉开合状态：**按分镜分组**记。
 *
 * 抽屉每次重绘都会被重建（renderEditor 走 replaceChildren），open 属性回到代码里
 * 写死的默认值 —— 于是「背景声与配乐」改个参数就自己关上了。这里把用户的开合记下来，
 * 重建时还原；每个分镜各记一份，互不影响。
 */
const drawerOpenByShot = new Map();

/** 全局抽屉（所有镜头共用）的开合状态。 */
const drawerOpenGlobal = new Map();

/** 某个分镜的抽屉状态表（没有就建一张空的）。 */
function drawerTable(shotId) {
  const key = String(shotId ?? "");
  if (!drawerOpenByShot.has(key)) drawerOpenByShot.set(key, new Map());
  return drawerOpenByShot.get(key);
}

/**
 * 记住抽屉的展开状态：建抽屉时按记住的值还原，用户手动开合时再记回去。
 *
 * @param {HTMLDetailsElement} node 抽屉节点
 * @param {object} options
 * @param {string} options.key 抽屉的稳定键（preview / lens / sound / negative / style / shot / global）
 * @param {boolean} [options.defaultOpen] 没有记录时的默认值
 * @param {string|null} [options.shotId] 所属分镜 id；null＝全局抽屉（所有镜头共用一份状态）
 * @returns {HTMLDetailsElement} 同一个节点，方便链式写
 */
export function bindDrawer(node, { key, defaultOpen = false, shotId = null } = {}) {
  const table = shotId ? drawerTable(shotId) : drawerOpenGlobal;
  const saved = table.get(key);
  node.open = typeof saved === "boolean" ? saved : defaultOpen;
  node.dataset.drawer = key;
  // 点 summary 的那一瞬间，浏览器**还没**切换 open（切换发生在事件派发之后）。
  // 这里同步把「用户想要的状态」记下来，不等 toggle 事件。
  //
  // 为什么必须同步：toggle 是异步任务。用户「刚点开抽屉就改下拉」时，重建会发生在
  // toggle 派发**之前**，那时候状态还没记住 → 抽屉又关上了（真浏览器里验过）。
  node.addEventListener("click", (event) => {
    const summary = node.querySelector("summary");
    if (!summary || !summary.contains(event.target)) return;
    table.set(key, !node.open);
  });
  // toggle 是异步事件：程序化还原也会触发它，写回的是同一个值，幂等不震荡。
  node.addEventListener("toggle", () => {
    table.set(key, node.open);
  });
  return node;
}

/** 清空记住的抽屉状态（换项目时用）。 */
export function resetDrawerStates() {
  drawerOpenByShot.clear();
  drawerOpenGlobal.clear();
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
