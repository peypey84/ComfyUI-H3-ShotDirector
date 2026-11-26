/* ShotDirector / H3镜导台 · 项目素材挑选
 *
 * 只做一件事：在**当前项目的 input 目录**里挑文件，加进素材池。
 *
 * 本轮下线的能力（不再提供）：
 *   · 任意 root 浏览（填绝对路径去别的盘找素材）；
 *   · 左侧目录树；
 *   · 最近目录（localStorage 里的历史）。
 * 素材进库的正式入口是素材库面板的「上传素材」：
 * 系统文件选择器 → 复制进项目文件夹 → 全部入池。
 */

import {
  alertDialog,
  button,
  el,
  ensureModalStyles,
  h3sdGet,
  h3sdPost,
  projectMaterialSubdir,
  viewUrl,
} from "./h3sd_common.js";

const STYLE_ID = "h3sd-materials-style";
const KIND_LABELS = { image: "图片", video: "视频", audio: "声音" };

function ensureStyles() {
  ensureModalStyles();
  if (document.getElementById(STYLE_ID)) return;
  const style = el("style");
  style.id = STYLE_ID;
  style.textContent = [
    ".h3sd-modal-card{width:min(1080px,calc(100vw - 48px));height:min(680px,calc(100vh - 48px));display:grid;grid-template-rows:auto auto 1fr auto;border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}",
    ".h3sd-modal-list{min-height:0;overflow:auto;padding:12px;display:grid;grid-template-columns:repeat(auto-fill,minmax(168px,1fr));grid-auto-rows:max-content;gap:10px;align-content:start}",
    ".h3sd-file-card{position:relative;display:grid;grid-template-rows:96px auto auto;align-content:start;border:1px solid #2b414f;border-radius:8px;background:#0e171d;overflow:hidden;cursor:pointer}",
    ".h3sd-file-card.selected{border-color:#65c8d8;box-shadow:0 0 0 1px #65c8d8}",
    ".h3sd-file-thumb{position:relative;height:96px;background:#18242d;color:#6f818d;font:700 11px ui-monospace,Consolas;overflow:hidden}",
    ".h3sd-file-thumb img,.h3sd-file-thumb video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}",
    ".h3sd-file-thumb>span{display:grid;place-items:center;height:100%}",
    ".h3sd-file-card p{margin:0;padding:6px 8px;font-size:11px;color:#b9c8cf;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".h3sd-file-card small{display:block;padding:0 8px 7px;color:#7d8f9b;font-size:10px}",
    ".h3sd-file-check{position:absolute;top:6px;left:6px;width:20px;height:20px;border-radius:50%;background:#0d1419cc;border:1px solid #4a6172;display:grid;place-items:center;color:#0d1419;font:700 12px ui-monospace,Consolas}",
    ".h3sd-file-check.on{background:#65c8d8;border-color:#65c8d8}",
  ].join("\n");
  document.head.appendChild(style);
}

/**
 * 打开项目素材挑选面板。
 *
 * @param {object} options
 * @param {object} options.state 当前总控台状态
 * @param {string} [options.kind] 初始类型筛选：image / video / audio；留空＝全部
 * @param {function} options.onImport 导入成功后的回调 (pool, added)
 */
export function openMaterialsDialog({ state, kind: initialKind = "", onImport }) {
  ensureStyles();
  const selected = new Map();
  let listing = { files: [], folders: [] };
  // 类型筛选跟着调用方走；留空＝全部类型。
  let kind = KIND_LABELS[initialKind] ? initialKind : "";
  let query = "";
  /** 本项目的素材目录（input/<项目名>/），由后端给，前端不复刻清洗规则。 */
  let projectSubfolder = "";
  const projectName = String(state?.project?.name ?? "");

  const overlay = el("div", "h3sd-modal");
  const card = el("section", "h3sd-modal-card");
  const head = el("header", "h3sd-modal-head");
  const title = el("h2", "", "项目素材");
  title.append(el("small", "", "　只列当前项目目录里的文件；勾选后加入素材池（不会复制文件）。"));
  const closeButton = button("h3sd-btn", "关闭", () => overlay.remove());
  head.append(title, closeButton);

  const tools = el("div", "h3sd-modal-tools");
  const search = el("input");
  search.type = "search";
  search.placeholder = "按文件名搜索…";
  const kindSelect = el("select");
  const allOption = el("option");
  allOption.value = "";
  allOption.textContent = "全部";
  kindSelect.appendChild(allOption);
  for (const [value, label] of Object.entries(KIND_LABELS)) {
    const option = el("option");
    option.value = value;
    option.textContent = label;
    kindSelect.appendChild(option);
  }
  kindSelect.value = kind;
  const reloadButton = button("h3sd-btn", "刷新", () => load());
  tools.append(search, kindSelect, reloadButton);
  search.addEventListener("input", () => {
    query = search.value;
    scheduleLoad();
  });
  kindSelect.addEventListener("change", () => {
    kind = kindSelect.value;
    // 切换类型时清空已选：后端按 kind 优先判定素材种类，
    // 跨类型勾选会把图片当成视频导进去。
    selected.clear();
    load();
  });

  const list = el("div", "h3sd-modal-list");

  const foot = el("footer", "h3sd-modal-foot");
  const footNote = el("small", "", "");
  const selectAllButton = button("h3sd-btn", "全选", () => {
    selected.clear();
    for (const item of listing.files ?? []) selected.set(item.filename, item);
    renderList();
  });
  const selectNoneButton = button("h3sd-btn", "清空选择", () => {
    selected.clear();
    renderList();
  });
  const importButton = button("h3sd-btn primary", "加入素材池", async () => {
    const files = [...selected.keys()];
    if (!files.length) {
      await alertDialog({ title: "无法导入", message: "请先勾选要导入的文件。" });
      return;
    }
    try {
      const result = await h3sdPost("/h3sd/materials/import", {
        pool: state.materials?.pool ?? [],
        files,
        kind,
        root: "",
        project: state.project?.name ?? "",
      });
      selected.clear();
      onImport?.(result.pool ?? state.materials?.pool ?? [], result.added ?? []);
      await load();
      footNote.textContent = `已加入 ${result.added?.length ?? 0} 项素材${result.failed?.length ? `，${result.failed.length} 项失败` : ""}`;
    } catch (error) {
      await alertDialog({ title: "导入失败", message: `导入失败：${error?.message ?? error}` });
    }
  });
  foot.append(footNote, selectAllButton, selectNoneButton, importButton);

  let timer = null;
  function scheduleLoad() {
    window.clearTimeout(timer);
    timer = window.setTimeout(load, 220);
  }

  function renderList() {
    list.replaceChildren();
    const files = listing.files ?? [];
    if (!files.length) {
      list.append(
        el(
          "div",
          "h3sd-modal-empty",
          projectName
            ? `本项目「${projectName}」还没有素材。上传的文件会复制到这个目录里。`
            : "先给项目起个名字，素材才有归属的目录。",
        ),
      );
      footNote.textContent = "目录里没有文件";
      return;
    }
    for (const item of files) {
      const cardItem = el("article", "h3sd-file-card");
      if (selected.has(item.filename)) cardItem.classList.add("selected");
      const thumb = el("div", "h3sd-file-thumb");
      if (item.kind === "image") {
        const image = el("img");
        image.src = viewUrl(item.filename);
        image.alt = item.name;
        image.loading = "lazy";
        thumb.appendChild(image);
      } else if (item.kind === "video") {
        const video = el("video");
        video.src = viewUrl(item.filename);
        video.muted = true;
        video.preload = "metadata";
        thumb.appendChild(video);
      } else {
        thumb.append(el("span", "", "♪"));
      }
      const check = el(
        "span",
        `h3sd-file-check${selected.has(item.filename) ? " on" : ""}`,
        selected.has(item.filename) ? "✓" : "",
      );
      cardItem.append(thumb, check, el("p", "", item.name), el("small", "", `${item.modified_at}｜${Math.round(item.size / 1024)}KB`));
      cardItem.addEventListener("click", () => {
        if (selected.has(item.filename)) selected.delete(item.filename);
        else selected.set(item.filename, item);
        renderList();
        footNote.textContent = `已选 ${selected.size} 项`;
      });
      list.appendChild(cardItem);
    }
    footNote.textContent = `已选 ${selected.size} 项｜目录共 ${files.length} 个文件`;
  }

  async function load() {
    try {
      const params = new URLSearchParams({ kind, query });
      if (projectSubfolder) params.set("subfolder", projectSubfolder);
      listing = await h3sdGet(`/h3sd/materials/files?${params.toString()}`);
    } catch (error) {
      footNote.textContent = `读取目录失败：${error?.message ?? error}`;
      return;
    }
    renderList();
  }

  card.append(head, tools, list, foot);
  overlay.appendChild(card);
  overlay.addEventListener("pointerdown", (event) => {
    if (event.target === overlay) overlay.remove();
  });
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") overlay.remove();
  });
  document.body.appendChild(overlay);
  // 先把项目目录解析出来再列目录：打开面板就该落在本项目的素材目录里。
  (async () => {
    if (projectName) {
      try {
        projectSubfolder = await projectMaterialSubdir(projectName);
      } catch {
        projectSubfolder = "";
      }
    }
    await load();
  })();
  search.focus();
  return overlay;
}
