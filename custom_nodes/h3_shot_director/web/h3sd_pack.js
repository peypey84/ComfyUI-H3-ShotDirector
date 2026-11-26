/* ShotDirector / H3镜导台 · 导演包导入导出
 *
 * 导演包 = 成品导演稿 + 参考文件实体。导出把当前项目的提示词（真正送进模型
 * 的那一份）、分镜设置与参考素材实体打成一个 ``.h3sdpack.zip``；
 * 导入则全链路自动：解包 → 媒体落进 ``input/H3ShotDirector/<项目名>/`` →
 * 建素材池 → 按用途填进镜头的主体参考素材 → 提示词与分镜设置复原。
 *
 * 也接受第三方导演台的成品包（``minimax-h3-director-pack``）、第三方 v5
 * 时间轴（工作流 JSON）与轻量导演稿 JSON。
 *
 * 大文件（100MB 以上）不能整包 POST：ComfyUI 服务端的请求体上限是
 * ``--max-upload-size``（默认 100MB），超了直接 413。所以大包改走分片上传，
 * 传到本机临时目录再拿 token 去导入——多大都能导。
 */

import { api } from "../../scripts/api.js";

import {
  MODES,
  alertDialog,
  button,
  confirmDialog,
  continuityCandidates,
  continuityConflicts,
  continuityEffect,
  el,
  ensureModalStyles,
} from "./h3sd_common.js";

/** 超过这个大小就改走分片上传（服务端上限默认 100MB，留足余量）。 */
const DIRECT_POST_LIMIT = 8 * 1024 * 1024;
/** 每一片多大：4MB，够小，任何合理的服务端上限都吃得下。 */
const CHUNK_SIZE = 4 * 1024 * 1024;

/**
 * 导出导演包并触发下载。
 *
 * @param {object} options
 * @param {object} options.state   当前总控台状态
 * @param {string} options.project 项目名
 */
export async function exportDirectorPack({ state, project = "" }) {
  const response = await api.fetchApi("/h3sd/director-pack/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ state, project }),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload?.error || `导出失败：${response.status}`);
  }
  const blob = await response.blob();
  const missing = response.headers.get("X-H3SD-Missing") || "";
  const name = `${project || "导演包"}.h3sdpack.zip`;
  const url = URL.createObjectURL(blob);
  try {
    const link = el("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 4000);
  }
  return { name, missing: missing ? missing.split("; ") : [] };
}

/**
 * 分片上传一个导演包，返回上传标识（token）。
 *
 * 一次只在内存里留一片，110MB 的包也不会把浏览器撑爆。
 *
 * @param {File} file 用户选的文件
 * @param {function} [onProgress] 进度回调 (已传字节, 总字节)
 * @returns {Promise<string>} 上传标识
 */
async function uploadDirectorPackInChunks(file, onProgress) {
  const token = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
  const total = file.size;
  let offset = 0;
  while (offset < total) {
    const end = Math.min(offset + CHUNK_SIZE, total);
    const chunk = await file.slice(offset, end).arrayBuffer();
    const query = new URLSearchParams({
      token,
      offset: String(offset),
      total: String(total),
      name: file.name || "",
    });
    const response = await api.fetchApi(`/h3sd/director-pack/upload?${query.toString()}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: chunk,
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload?.ok === false) {
      const detail = payload?.error || `上传失败：${response.status}`;
      throw new Error(
        response.status === 413
          ? `${detail}（服务端上传上限太小，调大 ComfyUI 的 --max-upload-size 即可）`
          : detail,
      );
    }
    offset = end;
    onProgress?.(offset, total);
  }
  return token;
}

/**
 * 把文件读成 base64。
 *
 * JSON 里塞不了裸字节，所以小包改走 JSON 时用 base64 带二进制。
 * 8MB 的包 base64 之后约 10.7MB，仍远低于 ComfyUI 的 100MB 上限。
 *
 * @param {File} file
 * @returns {Promise<string>} base64 正文
 */
function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result || "");
      resolve(text.slice(text.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error || new Error("读取文件失败"));
    reader.readAsDataURL(file);
  });
}

/**
 * 导入一个导演包文件。
 *
 * @param {object} options
 * @param {File} options.file       用户选的文件
 * @param {object} options.state     当前总控台状态
 * @param {function} options.onImported 导入成功后的回调 (state, report)
 * @param {function} [options.onProgress] 进度回调 (已传字节, 总字节)
 */
export async function importDirectorPack({ file, state, onImported, onProgress }) {
  let token = "";
  if (file.size > DIRECT_POST_LIMIT) {
    // 大包：先分片传到服务端临时目录，再拿 token 去做真正的导入。
    token = await uploadDirectorPackInChunks(file, onProgress);
  }
  const body = token
    ? { upload_token: token }
    : { pack_base64: await readFileAsBase64(file) };
  // 带上当前状态：后端拿到它才能「并入当前项目」——
  // 不带的话后端只能基于默认空壳合并，等于把用户当前的镜头整个换掉。
  if (state) body.state = state;
  const response = await api.fetchApi("/h3sd/director-pack/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload?.ok === false) {
    throw new Error(payload?.error || `导入失败：${response.status}`);
  }
  onImported?.(payload.state, payload.report ?? {});
  return payload.report ?? {};
}

/** 导入进度弹层：上百 MB 的包要传一会儿，得让用户看见进度。 */
function openImportProgress() {
  ensureModalStyles();
  const style = el("style");
  style.textContent = `
    .h3sd-pack-progress{width:min(420px,calc(100vw - 48px));border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}
    .h3sd-pack-progress-body{padding:18px}
    .h3sd-pack-progress-body p{margin:0 0 12px;font-size:13px;color:#c6d4db}
    .h3sd-pack-progress-bar{height:8px;border-radius:999px;background:#1d2c36;overflow:hidden}
    .h3sd-pack-progress-fill{height:100%;width:0;border-radius:999px;background:linear-gradient(90deg,#65c8d8,#7ce9f8);transition:width .2s ease}
  `;
  document.head.appendChild(style);

  const overlay = el("div", "h3sd-modal");
  const card = el("section", "h3sd-pack-progress");
  const head = el("header", "h3sd-modal-head");
  head.append(el("h2", "", "正在导入导演包"));
  const body = el("div", "h3sd-pack-progress-body");
  const label = el("p", "", "准备中…");
  const bar = el("div", "h3sd-pack-progress-bar");
  const fill = el("div", "h3sd-pack-progress-fill");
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

/**
 * 镜头模式的中文名（公共模块的 MODES 是 [代码, 名字] 的列表）。
 *
 * @param {string} code 模式代码
 * @returns {string}
 */
function modeLabelOf(code) {
  const hit = MODES.find((item) => Array.isArray(item) && item[0] === code);
  return hit ? hit[1] : String(code ?? "");
}

/**
 * 导入后的「冲突处理窗口」。
 *
 * 导入**不拦**冲突：导演包多半是 AI 制的，AI 对 Skill 的理解可能有偏差，
 * 拦下来等于什么都做不了。但冲突逐条列出来：
 *   · 每条给一组候选档位按钮（按钮上直接写着档位名与后果），点一下即落位；
 *   · 两个批量出口：全部改独立分镜 / 全局衔接方式改成某个兼容档；
 *   · 「放行，稍后手动改」：什么都不改，冲突留在工作台的提示行里逐条显示。
 *
 * @param {object} options
 * @param {object} options.state 当前工作台状态（导入后的）
 * @param {Array} [options.conflicts] 冲突列表
 * @param {function} [options.onChange] 改动后的回调 (state)
 */
export async function openConflictResolver({ state, conflicts = [], onChange }) {
  ensureModalStyles();
  const style = el("style");
  style.textContent = [
    ".h3sd-conflict-resolver{width:min(780px,calc(100vw - 48px));max-height:min(760px,calc(100vh - 48px));display:flex;flex-direction:column;border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}",
    ".h3sd-conflict-resolver-body{padding:14px 16px;overflow:auto;display:grid;gap:12px}",
    ".h3sd-conflict-card{border:1px solid #6d3030;border-radius:10px;background:#141d24;padding:10px 12px}",
    ".h3sd-conflict-card h4{margin:0 0 6px;font-size:13px;color:#f0b8b8}",
    ".h3sd-conflict-card p{margin:0 0 8px;font-size:12px;color:#c6d4db;line-height:1.6}",
    ".h3sd-conflict-candidates{display:flex;gap:8px;flex-wrap:wrap}",
    ".h3sd-conflict-candidates button{font-size:11px;padding:5px 10px;text-align:left;white-space:normal;line-height:1.5}",
    ".h3sd-conflict-resolver-foot{display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding:12px 16px;border-top:1px solid #283b48}",
  ].join("\n");
  document.head.appendChild(style);

  const overlay = el("div", "h3sd-modal");
  const card = el("section", "h3sd-conflict-resolver");
  const head = el("header", "h3sd-modal-head");
  head.append(el("h2", "", "导入完成，但有镜头模式与衔接方式对不上"));
  head.append(button("h3sd-btn", "关闭", () => overlay.remove()));
  const body = el("div", "h3sd-conflict-resolver-body");
  const foot = el("footer", "h3sd-conflict-resolver-foot");
  card.append(head, body, foot);
  overlay.appendChild(card);
  document.body.appendChild(overlay);

  /** 把某镜的衔接方式定成 candidate（写成本镜自己定的档）。 */
  function applyShot(index, candidate) {
    const shot = (state.shots ?? [])[Number(index) - 1];
    if (!shot) return;
    shot.continuity = shot.continuity ?? {};
    shot.continuity.mode = candidate;
  }

  /**
   * 可以整体改成的全局档位：必须与**所有跟随全局**的镜头都兼容。
   *
   * @returns {string[]}
   */
  function globalOptions() {
    const followers = [];
    (state.shots ?? []).forEach((shot, offset) => {
      if (!String(shot?.continuity?.mode ?? "").trim()) {
        followers.push({ shot, index: offset + 1 });
      }
    });
    if (!followers.length) return [];
    let common = null;
    for (const item of followers) {
      const list = continuityCandidates(item.shot.mode, item.index, state);
      common = common === null ? [...list] : common.filter((name) => list.includes(name));
    }
    const current = String(state.globals?.continuity_mode ?? "");
    return (common ?? []).filter((name) => name !== current);
  }

  function render() {
    const current = continuityConflicts(state);
    body.replaceChildren();
    foot.replaceChildren();
    if (!current.length) {
      body.appendChild(el("p", "h3sd-empty-line", "冲突都处理完了：现在没有镜头需要再改。"));
      foot.appendChild(button("h3sd-btn primary", "完成", () => overlay.remove()));
      return;
    }
    for (const item of current) {
      const box = el("div", "h3sd-conflict-card");
      box.append(el("h4", "", `镜头 ${item.index}`));
      const text = el("p");
      text.append(el("b", "", `镜头模式「${modeLabelOf(item.mode)}」`));
      text.append(document.createTextNode(
        ` 与 生效衔接方式「${item.continuity}」不兼容`
        + `（根因：${item.root === "global" ? "全局衔接方式" : "本镜的衔接方式"}）`,
      ));
      box.append(text);
      const row = el("div", "h3sd-conflict-candidates");
      for (const candidate of item.candidates ?? []) {
        const effect = continuityEffect(candidate);
        const pick = button("h3sd-btn", effect ? `${candidate} — ${effect}` : candidate, () => {
          applyShot(item.index, candidate);
          onChange?.(state);
          render();
        });
        pick.title = `把镜头 ${item.index} 的衔接方式改成「${candidate}」`;
        row.appendChild(pick);
      }
      box.append(row);
      body.appendChild(box);
    }
    // 批量出口①：全部改独立分镜（独立分镜对五个模式都成立，永远可行）。
    const allIndependent = button("h3sd-btn", "所有冲突镜头改为独立分镜", () => {
      for (const item of current) applyShot(item.index, "独立分镜");
      onChange?.(state);
      render();
    });
    allIndependent.title = "＝放弃续镜语义：这一镜不承接上一镜的任何东西，所有镜头模式都能用。";
    foot.appendChild(allIndependent);
    // 批量出口②：全局衔接方式改成某个兼容档（只对跟随全局的冲突有效）。
    const options = globalOptions();
    if (current.some((item) => item.root === "global") && options.length) {
      for (const name of options) {
        const setGlobal = button("h3sd-btn", `全局衔接方式改为「${name}」`, () => {
          state.globals = state.globals ?? {};
          state.globals.continuity_mode = name;
          onChange?.(state);
          render();
        });
        setGlobal.title = continuityEffect(name);
        foot.appendChild(setGlobal);
      }
    }
    // 放行：什么都不改，冲突留在工作台的提示行里逐条显示。
    const pass = button("h3sd-btn", "放行，稍后手动改", () => overlay.remove());
    pass.title = "什么都不改：导入已完成，冲突会留在工作台中间的提示行里，你自己在工作台逐镜改。";
    foot.appendChild(pass);
  }

  render();
  return overlay;
}

/**
 * 打开文件选择框并导入。
 *
 * 导入前先问一句「会不会覆盖全局设置」——默认**不覆盖**。
 */
export async function openDirectorPackImport({ state, onImported, onChanged }) {
  const input = el("input");
  input.type = "file";
  input.accept = ".zip,.json,.h3sdpack.zip,application/zip,application/json";
  input.addEventListener("change", async () => {
    const file = input.files?.[0];
    if (!file) return;
    const confirmed = await confirmDialog({
      title: "导入导演包",
      message: [
        `即将导入：${file.name}`,
        "",
        "导入内容会并入当前项目：新增分镜与素材，素材自动落到 input/H3ShotDirector/<项目名>/，",
        "并按包里标注的用途填进每一镜的主体参考素材。",
        "",
        "全局提示词按包导入（包里没有公共提示词就保持原样）；",
        "分辨率、步数、种子、Turbo 权重默认保持不变。",
      ].join("\n"),
      confirmText: "导入",
    });
    if (!confirmed) return;
    let progress = null;
    try {
      progress = openImportProgress();
      const report = await importDirectorPack({
        file,
        state,
        onImported,
        onProgress: (done, total) => {
          const ratio = total ? done / total : 0;
          progress?.update(
            `上传素材包 ${(done / 1048576).toFixed(1)} / ${(total / 1048576).toFixed(1)} MB（${Math.round(ratio * 100)}%）`,
            ratio,
          );
        },
      });
      progress?.update("正在解包…", 1);
      progress?.close();
      progress = null;
      // 导入不拦冲突，但逐条说清楚：可以当场逐条选、可以批量套用、也可以放行后手动改。
      const conflicts = continuityConflicts(state);
      if (conflicts.length) {
        await openConflictResolver({ state, conflicts, onChange: onChanged });
      }
      await showImportReport(report, continuityConflicts(state));
    } catch (error) {
      progress?.close();
      progress = null;
      await alertDialog({ title: "导入失败", message: `导入失败：${error?.message ?? error}` });
    }
  });
  input.click();
}

/** 把导入报告摆到用户面前：缺什么、跳过什么，都要说清楚。 */
export async function showImportReport(report, conflicts = []) {
  const lines = [];
  lines.push(`新增分镜：${report.added_shots ?? 0}`);
  lines.push(`新增素材：${report.added_materials ?? 0}`);
  lines.push(`全局设置：${report.globals_kept ? "保持不变" : "已按包里覆盖"}`);
  // 全局提示词单独一条：它不受「全局参数保持不变」约束，单独说清楚。
  const globalPrompt = report.global_prompt ?? {};
  lines.push(
    globalPrompt.applied
      ? `全局提示词：已按包落位（${globalPrompt.chars ?? 0} 字）`
      : `全局提示词：${globalPrompt.note || "包里没有公共提示词，保持原样"}`,
  );
  const missing = report.missing ?? [];
  if (missing.length) {
    lines.push("");
    lines.push(`缺失素材（${missing.length}）：`);
    lines.push(...missing.map((item) => `· ${item}`));
  }
  const dropped = report.dropped_sections ?? [];
  if (dropped.length) {
    lines.push("");
    lines.push("提示词段落的处理：");
    lines.push(...dropped.map((item) => `· ${item}`));
  }
  const skipped = report.skipped ?? [];
  if (skipped.length) {
    lines.push("");
    lines.push("跳过的内容：");
    lines.push(...skipped.map((item) => `· ${item}`));
  }
  // 冲突也在报告里逐条列出来（工作台中栏的提示行也会同步显示）。
  if (conflicts.length) {
    lines.push("");
    lines.push(`镜头模式 × 衔接方式 冲突（${conflicts.length}）：`);
    lines.push(...conflicts.map((item) =>
      `· 镜头${item.index}：镜头模式「${modeLabelOf(item.mode)}」与「${item.continuity}」不兼容`
      + `（根因：${item.root === "global" ? "全局衔接方式" : "本镜的衔接方式"}）`,
    ));
    lines.push("这些镜头在生成前必须逐条改掉（改镜头模式或改衔接方式，改哪一边由你决定）。");
  }
  await alertDialog({
    title: "导演包导入完成",
    message: lines.join("\n"),
  });
}
