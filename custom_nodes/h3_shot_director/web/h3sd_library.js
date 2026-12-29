/* ShotDirector / H3镜导台 · 成片库
 *
 * 成片库只做「识别、检索、预览、删除」，不提供拼接：
 * 单镜成片与作者体系遗留的合并成片（FULL_FILM）会被分别归类。
 *
 * 默认只显示**当前项目**文件夹里的成片（output/H3ShotDirector/<项目>/），
 * 并且支持多选后批量删除（参考原总控台）。
 */

import { alertDialog, button, confirmDialog, el, ensureModalStyles, h3sdGet, h3sdPost } from "./h3sd_common.js";

const STYLE_ID = "h3sd-library-style";
const KIND_LABELS = { shot: "单镜成片", full_film: "合并成片" };

function ensureStyles() {
  ensureModalStyles();
  if (document.getElementById(STYLE_ID)) return;
  const style = el("style");
  style.id = STYLE_ID;
  style.textContent = `
    .h3sd-library-card{width:min(1020px,calc(100vw - 48px));height:min(700px,calc(100vh - 48px));display:grid;grid-template-rows:auto auto 1fr auto;border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}
    .h3sd-library-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));grid-auto-rows:max-content;gap:12px;padding:14px;align-content:start;overflow:auto}
    .h3sd-library-item{display:grid;grid-template-rows:auto auto auto;align-content:start;gap:7px;border:1px solid #2b414f;border-radius:10px;background:#0e171d;padding:9px;position:relative}
    .h3sd-library-item.selected{border-color:#65c8d8;box-shadow:0 0 0 1px #65c8d8}
    .h3sd-library-item video{width:100%;max-height:170px;border-radius:6px;background:#05090c}
    .h3sd-library-name{font-size:12px;color:#c6d4db;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .h3sd-library-meta{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11px;color:#8fa2ae}
    .h3sd-library-tag{border:1px solid #3d5867;border-radius:999px;padding:1px 8px;color:#9fd7e3}
    .h3sd-library-tag.full{border-color:#7a5c2e;color:#e8c184}
    .h3sd-library-tag.gone{border-color:#6d3b3b;color:#e59c9c}
    .h3sd-library-actions{display:flex;gap:8px}
    .h3sd-library-pick{position:absolute;top:8px;left:8px;z-index:2;display:flex;align-items:center;gap:6px;padding:3px 8px;border-radius:6px;background:#0b141add;border:1px solid #2b414f;font-size:11px;color:#c6d4db;cursor:pointer}
    .h3sd-library-pick input{margin:0;accent-color:#65c8d8}
    .h3sd-library-selected{color:#9fd7e3}
    .h3sd-library-info{display:flex;align-items:center;gap:6px;min-width:0;overflow:hidden;white-space:nowrap}
    .h3sd-library-tag.regen{border-color:#7a5c2e;color:#e8c184}
    .h3sd-library-player{width:min(720px,100%);margin:0 14px 10px;border:1px solid #2f4757;border-radius:8px;background:#05090c;display:block}
    .h3sd-library-player[hidden]{display:none}
  `;
  document.head.appendChild(style);
}

/**
 * 打开成片库面板。
 *
 * @param {object} options
 * @param {string} options.project 当前项目名（默认只显示这个项目下的成片）
 */
export async function openLibraryDialog({ project = "" } = {}) {
  ensureStyles();
  const overlay = el("div", "h3sd-modal");
  const card = el("section", "h3sd-library-card");
  const head = el("header", "h3sd-modal-head");
  const title = el("h2", "", "成片库");
  const counts = el("small", "", "");
  title.append(counts);
  const closeButton = button("h3sd-btn", "关闭", () => close());
  head.append(title, closeButton);

  const tools = el("div", "h3sd-modal-tools");
  const search = el("input");
  search.type = "search";
  search.placeholder = "按文件名或项目搜索…";
  const kindSelect = el("select");
  for (const [value, label] of [["", "全部"], ...Object.entries(KIND_LABELS)]) {
    const option = el("option");
    option.value = value;
    option.textContent = label;
    kindSelect.appendChild(option);
  }
  // 范围：默认只看当前项目，需要时可以切到全部项目。
  const scopeSelect = el("select");
  const scopeProject = el("option");
  scopeProject.value = project;
  scopeProject.textContent = project ? `本项目（${project}）` : "本项目";
  const scopeAll = el("option");
  scopeAll.value = "";
  scopeAll.textContent = "全部项目";
  scopeSelect.append(scopeProject, scopeAll);
  scopeSelect.value = project;

  const selectAllButton = button("h3sd-btn", "全选", () => {
    for (const item of grid.querySelectorAll(".h3sd-library-item")) {
      const box = item.querySelector("input[type=checkbox]");
      if (!box) continue;
      box.checked = true;
      item.classList.add("selected");
      selected.add(box.value);
    }
    updateSelected();
  });
  const selectNoneButton = button("h3sd-btn", "全不选", () => {
    for (const item of grid.querySelectorAll(".h3sd-library-item")) {
      const box = item.querySelector("input[type=checkbox]");
      if (!box) continue;
      box.checked = false;
      item.classList.remove("selected");
    }
    selected.clear();
    updateSelected();
  });
  const rebuildButton = button("h3sd-btn", "重建索引", async () => {
    rebuildButton.disabled = true;
    rebuildButton.textContent = "扫描中…";
    try {
      await h3sdPost("/h3sd/library/rebuild", {});
      await load();
    } catch (error) {
      await alertDialog({ title: "重建索引失败", message: `重建索引失败：${error?.message ?? error}` });
    } finally {
      rebuildButton.disabled = false;
      rebuildButton.textContent = "重建索引";
    }
  });
  // 连播：按当前排序把选中的成片在**同一个播放器**里顺序播放。
  const playSelectedButton = button("h3sd-btn", "连播", () => playSelected());
  playSelectedButton.disabled = true;
  tools.append(search, kindSelect, scopeSelect, selectAllButton, selectNoneButton, playSelectedButton, rebuildButton);

  // 连播用的播放器：只建一次，换 src 续播。
  const player = el("video", "h3sd-library-player");
  player.controls = true;
  player.preload = "metadata";
  player.hidden = true;

  /**
   * 退出播放器原生全屏。
   *
   * 全屏是用户点 <video controls> 的原生按钮进入的：连播结束只把播放器
   * 隐藏掉，<video> 仍占着 document.fullscreenElement，成片库看得见却点不动，
   * 必须按 ESC 才能恢复。收尾和关面板时都要主动退出全屏。
   */
  const exitPlayerFullscreen = () => {
    const full = document.fullscreenElement || document.webkitFullscreenElement || null;
    if (!full || (full !== player && !player.contains(full))) return;
    try {
      const exit = document.exitFullscreen || document.webkitExitFullscreen;
      if (typeof exit === "function") {
        Promise.resolve(exit.call(document)).catch(() => {});
      }
    } catch {
      // 已经不在全屏或浏览器拒绝退出时忽略，不能挡住连播收尾。
    }
  };
  const close = () => {
    exitPlayerFullscreen();
    overlay.remove();
  };

  const grid = el("div", "h3sd-library-grid");
  const foot = el("footer", "h3sd-modal-foot");
  const note = el("small", "", "成片库不提供拼接；删除会同时移除索引记录和磁盘文件。");
  const selectedLabel = el("span", "h3sd-library-selected", "已选 0 项");
  const deleteSelectedButton = button("h3sd-btn danger", "删除所选（0）", () => deleteSelected());
  deleteSelectedButton.disabled = true;
  foot.append(note, selectedLabel, deleteSelectedButton);

  let query = "";
  let kind = "";
  let scope = project;
  /** 勾选的成片 id。 */
  const selected = new Set();
  /** 当前列表（服务端已按「镜号升序 → 同镜 Take 升序」排好）。 */
  let allEntries = [];
  /** 连播播放单：按当前排序把选中的成片排好。 */
  let playlist = [];
  let playIndex = -1;

  /** 播下一条；播完最后一条就收起来。 */
  const playNext = () => {
    playIndex += 1;
    if (playIndex >= playlist.length) {
      player.pause();
      exitPlayerFullscreen();
      playIndex = -1;
      player.hidden = true;
      return;
    }
    const entry = playlist[playIndex];
    player.src = entry?.preview_url ?? "";
    player.play().catch(() => {});
  };
  player.addEventListener("ended", playNext);

  /** 开始连播：选中项按当前排序依次播。 */
  const playSelected = () => {
    playlist = allEntries.filter((entry) => selected.has(entry.id));
    if (!playlist.length) return;
    playIndex = -1;
    player.hidden = false;
    playNext();
  };

  function updateSelected() {
    const count = selected.size;
    selectedLabel.textContent = `已选 ${count} 项`;
    deleteSelectedButton.textContent = `删除所选（${count}）`;
    deleteSelectedButton.disabled = count === 0;
    playSelectedButton.disabled = count === 0;
  }

  async function deleteSelected() {
    const ids = [...selected];
    if (!ids.length) return;
    const confirmed = await confirmDialog({
      title: "批量删除成片",
      message: `确认删除选中的 ${ids.length} 个成片？\n索引记录和磁盘文件会同时删除，且不可恢复。`,
      confirmText: "删除",
      danger: true,
    });
    if (!confirmed) return;
    try {
      const result = await h3sdPost("/h3sd/library/delete-batch", { ids, remove_file: true });
      const failed = result.failed ?? [];
      if (failed.length) {
        await alertDialog({
          title: "部分成片删除失败",
          message: `已删除 ${result.removed ?? 0} 个，${failed.length} 个失败：\n${failed.map((item) => `· ${item.error}`).join("\n")}`,
        });
      }
      selected.clear();
      await load();
    } catch (error) {
      await alertDialog({ title: "删除失败", message: `删除失败：${error?.message ?? error}` });
    }
  }

  async function load() {
    grid.replaceChildren(el("div", "h3sd-modal-empty", "正在读取成片库…"));
    let payload = {};
    try {
      const params = new URLSearchParams({ query, kind });
      if (scope) params.set("project", scope);
      payload = await h3sdGet(`/h3sd/library/entries?${params.toString()}`);
    } catch (error) {
      grid.replaceChildren(el("div", "h3sd-modal-empty", `读取失败：${error?.message ?? error}`));
      return;
    }
    const entries = payload.entries ?? [];
    allEntries = entries;
    const summary = payload.counts ?? {};
    counts.textContent = `　单镜 ${summary.shot ?? 0}｜合并成片 ${summary.full_film ?? 0}${scope ? `｜项目 ${scope}` : "｜全部项目"}`;
    grid.replaceChildren();
    if (!entries.length) {
      grid.appendChild(el("div", "h3sd-modal-empty", "成片库是空的。生成完成后点「重建索引」即可扫描。"));
      updateSelected();
      return;
    }
    for (const entry of entries) {
      const item = el("article", "h3sd-library-item");
      const pick = el("label", "h3sd-library-pick");
      const box = el("input");
      box.type = "checkbox";
      box.value = entry.id;
      box.checked = selected.has(entry.id);
      if (box.checked) item.classList.add("selected");
      pick.append(box, el("span", "", "选中"));
      box.addEventListener("change", () => {
        if (box.checked) {
          selected.add(entry.id);
          item.classList.add("selected");
        } else {
          selected.delete(entry.id);
          item.classList.remove("selected");
        }
        updateSelected();
      });
      const video = el("video");
      video.controls = true;
      video.preload = "metadata";
      video.src = entry.preview_url;
      const name = el("div", "h3sd-library-name", entry.filename);
      name.title = entry.relative_path;
      const meta = el("div", "h3sd-library-meta");
      const tag = el("span", `h3sd-library-tag${entry.kind === "full_film" ? " full" : ""}`, KIND_LABELS[entry.kind] ?? "成片");
      if (!entry.exists) tag.classList.add("gone");
      // 镜号 · Take N；Take ≥ 2 的是重生成那一版，打个角标标出来。
      const shotIndex = Number(entry.shot_index || 0);
      const take = Number(entry.take || 0);
      const info = el("span", "h3sd-library-info");
      const parts = [];
      if (shotIndex > 0) parts.push(`镜号 ${String(shotIndex).padStart(2, "0")}`);
      if (take > 0) parts.push(`Take ${take}`);
      if (parts.length) info.append(el("span", "", parts.join(" · ")));
      if (entry.is_regenerate || take >= 2) info.append(el("span", "h3sd-library-tag regen", "重生成"));
      const when = el("span", "", entry.modified_at ?? "");
      meta.append(tag, info, when);
      const actions = el("div", "h3sd-library-actions");
      const open = el("a", "h3sd-btn", "在浏览器打开");
      open.href = entry.preview_url;
      open.target = "_blank";
      open.rel = "noreferrer";
      const remove = button("h3sd-btn danger", "删除", async () => {
        const confirmed = await confirmDialog({
          title: "删除成片",
          message: `确认删除成片「${entry.filename}」？\n索引记录和磁盘文件会同时删除，且不可恢复。`,
          confirmText: "删除",
          danger: true,
        });
        if (!confirmed) return;
        try {
          const result = await h3sdPost("/h3sd/library/delete", { id: entry.id, remove_file: true });
          if (!result.ok) {
            await alertDialog({ title: "删除失败", message: result.error || "删除失败" });
            return;
          }
          selected.delete(entry.id);
          await load();
        } catch (error) {
          await alertDialog({ title: "删除失败", message: `删除失败：${error?.message ?? error}` });
        }
      });
      actions.append(open, remove);
      item.append(pick, video, name, meta, actions);
      grid.appendChild(item);
    }
    updateSelected();
  }

  let timer = null;
  search.addEventListener("input", () => {
    query = search.value;
    window.clearTimeout(timer);
    timer = window.setTimeout(load, 220);
  });
  kindSelect.addEventListener("change", () => {
    kind = kindSelect.value;
    load();
  });
  scopeSelect.addEventListener("change", () => {
    scope = scopeSelect.value;
    selected.clear();
    load();
  });

  card.append(head, tools, player, grid, foot);
  overlay.appendChild(card);
  overlay.addEventListener("pointerdown", (event) => {
    if (event.target === overlay) close();
  });
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
  document.body.appendChild(overlay);
  await load();
  return overlay;
}
