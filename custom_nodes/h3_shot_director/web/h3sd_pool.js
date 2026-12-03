/* ShotDirector / H3镜导台 · 素材库（项目素材面板）
 *
 * 顶栏「素材库」按钮打开这个面板。面板里**没有左侧目录树**：
 * 只列出当前项目 input 目录里的素材，缩略图网格摆开。
 *
 * 三种操作：
 *   · 上传素材：系统文件选择器 → 复制进项目文件夹（重名自动加 _1 / _2）→ 全部填入素材池；
 *   · 删除：连磁盘上的文件一起删（本项目目录里的素材才给这个入口）；
 *   · 移出素材库：只清素材池条目与镜头引用，磁盘文件保持不动。
 */

import {
  MEDIA_ACCEPT,
  PRODUCT_META,
  acceptForKind,
  alertDialog,
  button,
  confirmDialog,
  el,
  ensureModalStyles,
  h3sdGet,
  h3sdPost,
  isMaterialOfProject,
  mediaKindOfFile,
  openProgressDialog,
  projectMaterialSubdir,
  projectScopedPool,
  releaseMaterialSlot,
  removeMaterialsFromState,
  uploadIntoPool,
  viewUrl,
} from "./h3sd_common.js";

import { openMaterialsDialog } from "./h3sd_materials.js";

const STYLE_ID = "h3sd-pool-style";
const KIND_LABELS = { image: "图片", video: "视频", audio: "声音" };
/** 分栏：原版用「图 / 视 / 声」三个字，这里再补一个「全部」。 */
const KIND_TABS = [
  { key: "", label: "全部" },
  { key: "image", label: "图" },
  { key: "video", label: "视" },
  { key: "audio", label: "声" },
];
/**
 * 本项目目录的兜底前缀（启动时会用 /h3sd/meta 里的 import_subdir 覆盖）。
 *
 * 判断「是不是本项目的素材」主要看素材路径是不是落在当前项目目录里；
 * 这个前缀只是项目没命名时的兜底。
 */
let PROJECT_OWNED_PREFIX = "H3ShotDirector/";

function ensureStyles() {
  ensureModalStyles();
  if (document.getElementById(STYLE_ID)) return;
  const style = el("style");
  style.id = STYLE_ID;
  style.textContent = [
    ".h3sd-pool-card{width:min(960px,calc(100vw - 48px));height:min(620px,calc(100vh - 48px));display:grid;grid-template-rows:auto auto 1fr auto;border:1px solid #354e5d;border-radius:14px;overflow:hidden;background:#111a22;color:#edf2f4;box-shadow:0 24px 70px #000c}",
    ".h3sd-pool-tabs{display:flex;gap:6px;flex-wrap:wrap}",
    ".h3sd-pool-tab{border:1px solid #2b414f;border-radius:999px;background:#0e171d;color:#9fb0ba;font-size:12px;padding:4px 12px;cursor:pointer}",
    ".h3sd-pool-tab.active{border-color:#65c8d8;color:#7ce9f8;background:#132430}",
    ".h3sd-pool-grid{min-height:0;overflow:auto;padding:10px 12px;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));grid-auto-rows:max-content;gap:10px;align-content:start}",
    ".h3sd-pool-card-item{display:grid;grid-template-rows:96px auto auto;align-content:start;border:1px solid #2b414f;border-radius:8px;background:#0e171d;overflow:hidden}",
    ".h3sd-pool-card-item.used{border-color:#3f6b7a}",
    ".h3sd-pool-thumb{position:relative;height:96px;background:#18242d;color:#6f818d;font:700 11px ui-monospace,Consolas;overflow:hidden}",
    ".h3sd-pool-thumb img,.h3sd-pool-thumb video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}",
    ".h3sd-pool-thumb>span{display:grid;place-items:center;height:100%}",
    ".h3sd-pool-name{margin:0;padding:6px 8px;font-size:11px;color:#b9c8cf;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".h3sd-pool-meta{padding:0 8px 4px;font-size:10px;color:#7d8f9b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".h3sd-pool-card-actions{display:flex;gap:6px;padding:0 8px 8px}",
    ".h3sd-pool-card-actions button{flex:1;font-size:11px;padding:3px 6px}",
    ".h3sd-pool-used{font-size:10px;color:#7ce9f8;margin-left:6px}",
    ".h3sd-pool-card-item.gone{opacity:.62}",
    ".h3sd-pool-gone{color:#e59c9c}",
    ".h3sd-pool-target-note{color:#7ce9f8}",
  ].join("\n");
  document.head.appendChild(style);
}

/**
 * 文件名去重（uniqueFileName）与上传流程（uploadIntoPool）已上移到 h3sd_common.js：
 * 左栏（关键帧 / 参考素材区）与素材库共用同一条流程，行为从此一致。
 */
/**
 * 打开素材库面板。
 *
 * @param {object} options
 * @param {object} options.state   当前总控台状态
 * @param {object} options.shot    当前镜头（用来标出「本镜已开」的素材）
 * @param {string} options.group    当前左侧页签（images / videos / audios / keyframes）
 * @param {function} options.onChange 绑定 / 移除后回调 (state)
 */
export function openPoolDialog({ state, shot, group = "images", onChange, target = null }) {
  ensureStyles();
  // target：这次弹窗是不是「锁定某个槽位」的替换操作。
  //   { kind: "images", index: 0 }  → 参考图片1
  //   { keyframe: "first_frame" }  → 首帧关键帧
  // 不传 target 时行为与从前完全一样（顶栏「素材库」按钮的老用法）。
  const targetKind = target && target.keyframe
    ? "image"
    : (({ images: "image", videos: "video", audios: "audio" })[target && target.kind] || "");
  const targetName = target && target.keyframe
    ? (target.keyframe === "first_frame" ? "首帧关键帧" : "尾帧关键帧")
    : target && target.kind
      ? `参考${(({ images: "图片", videos: "视频", audios: "声音" })[target.kind] || "")}${Number(target.index) + 1}`
      : "";
  PROJECT_OWNED_PREFIX = `${PRODUCT_META.import_subdir || PROJECT_OWNED_PREFIX}`;
  let kindFilter = "";
  let query = "";
  /** 当前项目的素材目录（input/<项目>/）。 */
  let projectSubfolder = "";
  /** 刷新时扫到的项目文件夹内容（用来标出「文件已不在文件夹里」的条目）。 */
  let folderFiles = [];

  const overlay = el("div", "h3sd-modal");
  const card = el("section", "h3sd-pool-card");
  const head = el("header", "h3sd-modal-head");
  const title = el("h2", "", targetName ? `素材库 · 替换${targetName}` : "素材库");
  title.append(
    el(
      "small",
      "",
      "　只列**当前项目文件夹**里的素材。上传的文件会复制进项目文件夹，重名自动加 _1 / _2。" +
        "自己往文件夹里丢的素材，点「刷新」补进素材库。",
    ),
  );
  if (targetName) {
    title.append(el("small", "h3sd-pool-target-note", `　本次操作将替换：${targetName}`));
  }
  const closeButton = button("h3sd-btn", "关闭", () => overlay.remove());
  head.append(title, closeButton);

  const tools = el("div", "h3sd-modal-tools");
  const tabs = el("div", "h3sd-pool-tabs");
  const search = el("input");
  search.type = "search";
  search.placeholder = "按文件名或别名搜索…";
  const uploadButton = button("h3sd-btn primary", "上传素材", () => pickFiles());
  const browseButton = button("h3sd-btn", "从项目文件夹批量添加", () => openProjectFiles());
  // 刷新：重新扫描**项目文件夹**，把还没入库的文件补进素材库。
  // 用户会自己往项目文件夹里丢素材（从别处拷进来的、生成器吐出来的）：
  // 那些文件磁盘上有、素材库里没有。刷新＝把两边对齐 —— 新文件自动入库
  // （它们本来就在本项目的文件夹里＝本项目的素材），入库后左栏就能看到并使用。
  const refreshButton = button("h3sd-btn", "刷新", async () => {
    await refreshFolder();
  });
  refreshButton.title =
    "重新扫描项目文件夹：手动加进去的素材会自动补进素材库（左栏随之可见）";
  tools.append(tabs, search, uploadButton, browseButton, refreshButton);

  const grid = el("div", "h3sd-pool-grid");
  const foot = el("footer", "h3sd-modal-foot");
  const footNote = el("small", "", "");
  foot.append(footNote, button("h3sd-btn", "关闭", () => overlay.remove()));

  search.addEventListener("input", () => {
    query = search.value.trim().toLowerCase();
    renderList();
  });
  /** 这份素材是不是当前项目目录里的。 */
  function isProjectOwned(entry) {
    const filename = String(entry?.filename ?? "").replaceAll("\\", "/");
    if (projectSubfolder) return filename.startsWith(`${projectSubfolder}/`);
    return filename.startsWith(PROJECT_OWNED_PREFIX);
  }

  /** 这份素材在本镜是不是已经开着。 */
  function usedLabel(entry) {
    for (const key of ["images", "videos", "audios"]) {
      for (const slot of shot?.assets?.[key] ?? []) {
        if (slot.pool_id === entry.id && slot.enabled) return "本镜已开";
        if (slot.pool_id === entry.id) return "本镜已选";
      }
    }
    return "";
  }

  /**
   * 上传：系统文件选择器 → 复制进项目文件夹 → 全部填入素材池。
   *
   * 重名的文件在落盘前先改名（_1 / _2），避免把项目目录里的旧文件覆盖掉。
   */
  async function pickFiles() {
    const input = el("input");
    input.type = "file";
    // 扩展名清单：浏览器把图 / 视 / 声合成**一个**「自定义文件」筛选条目，
    // 一次能混着勾三类（MIME 通配会被拆成三个条目、默认只显示第一种）。
    // 替换模式只收本类型。
    input.accept = targetKind ? acceptForKind(targetKind) : MEDIA_ACCEPT;
    // 替换模式只收一个文件：一次传几个，不知道该替换哪一个。
    input.multiple = !target;
    input.addEventListener("change", async () => {
      const files = [...(input.files ?? [])];
      if (!files.length) return;
      uploadButton.disabled = true;
      let progress = null;
      try {
        const subfolder = await projectMaterialSubdir(state.project?.name ?? "");
        const project = state.project?.name ?? "";
        let pool = state.materials?.pool ?? [];
        const added = [];
        const skipped = [];
        const failed = [];
        for (let index = 0; index < files.length; index += 1) {
          const file = files[index];
          const kind = mediaKindOfFile(file);
          if (!kind) {
            skipped.push(file.name);
            continue;
          }
          try {
            // 与左栏共用同一条上传流程：重名去重 → 复制进项目文件夹 → 写进素材池。
            const result = await uploadIntoPool(file, {
              kind,
              subfolder,
              pool,
              project,
              onChunked: ({ file: chunked, total, chunkSize }) => {
                progress?.close();
                progress = openProgressDialog({
                  title: "文件较大，正在分片上传",
                  note: [
                    `${chunked.name}（${(total / 1048576).toFixed(1)} MB）超过服务端单次上传上限，`,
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
                  `正在上传 ${file.name}（第 ${index + 1} / ${files.length} 个）· ${(
                    done / 1048576
                  ).toFixed(1)} / ${(total / 1048576).toFixed(1)} MB（${Math.round(ratio * 100)}%）`,
                  ratio,
                );
              },
            });
            pool = result.pool;
            added.push(result.entry);
          } catch (error) {
            failed.push({ name: file.name, reason: error?.message ?? String(error) });
          }
        }
        state.materials.pool = pool;
        onChange?.(state);
        renderList();
        footNote.textContent = `已上传 ${added.length} 项到项目文件夹${
          skipped.length ? `（跳过 ${skipped.length} 项不支持的类型）` : ""
        }`;
        // 替换模式：上传的就是这一份，直接落到目标槽位。
        if (target && added.length === 1) {
          await applyToTarget(added[0]);
        }
        if (failed.length || skipped.length) {
          const lines = [];
          if (failed.length) {
            lines.push("这些没能传上去：");
            for (const item of failed) lines.push(`· ${item.name}：${item.reason}`);
          }
          if (skipped.length) {
            if (lines.length) lines.push("");
            lines.push("不支持的文件类型（已跳过）：");
            for (const name of skipped) lines.push(`· ${name}`);
          }
          await alertDialog({ title: "上传完成，有几项没进去", message: lines.join("\n") });
        }
      } catch (error) {
        await alertDialog({ title: "上传失败", message: `上传失败：${error?.message ?? error}` });
      } finally {
        progress?.close();
        progress = null;
        uploadButton.disabled = false;
      }
    });
    input.click();
  }

  /**
   * 刷新：重新扫描项目文件夹，把还没入库的文件补进素材库。
   *
   * 用户自己往项目文件夹里丢的素材（从别处拷进来的、生成器吐出来的）磁盘上有、
   * 素材库里没有。刷新＝把两边对齐：新文件**自动入库**（它们本来就在本项目的
   * 文件夹里＝本项目的素材），入库后左栏素材列表就能看到并使用。
   *
   * 只认**本项目文件夹**里的文件：别的项目目录里的文件不进本项目。
   * 磁盘上已经不在的条目**不删**（那属于素材池的事，删要用户自己点「移出」），
   * 只在列表里标出来。
   */
  async function refreshFolder() {
    refreshButton.disabled = true;
    refreshButton.textContent = "扫描中…";
    try {
      const project = state.project?.name ?? "";
      const params = new URLSearchParams();
      if (projectSubfolder) params.set("subfolder", projectSubfolder);
      const payload = await h3sdGet(`/h3sd/materials/files?${params.toString()}`);
      const listed = payload.files ?? [];
      // 只要本项目文件夹里的：别的项目目录里的文件不进本项目。
      const mine = listed.filter((file) =>
        isMaterialOfProject({ filename: String(file?.filename ?? "") }, project),
      );
      const known = new Set(
        (state.materials?.pool ?? []).map((entry) => String(entry?.filename ?? "")),
      );
      const fresh = mine
        .filter((file) => !known.has(String(file?.filename ?? "")))
        .map((file) => String(file.filename ?? ""));
      let added = 0;
      if (fresh.length) {
        const result = await h3sdPost("/h3sd/materials/import", {
          pool: state.materials?.pool ?? [],
          files: fresh,
          kind: "",
          root: "",
          project,
        });
        state.materials.pool = result.pool ?? state.materials?.pool ?? [];
        added = (result.added ?? []).length;
        onChange?.(state);
      }
      folderFiles = mine;
      renderList();
      const total = projectScopedPool(state).length;
      footNote.textContent =
        `刷新完成：项目文件夹里 ${mine.length} 个文件，新增入库 ${added} 个｜本项目共 ${total} 项`;
    } catch (error) {
      await alertDialog({ title: "刷新失败", message: `刷新失败：${error?.message ?? error}` });
    } finally {
      refreshButton.disabled = false;
      refreshButton.textContent = "刷新";
    }
  }

  /** 从项目文件夹里批量挑（项目目录内的文件，只引用不复制）。 */
  function openProjectFiles() {
    openMaterialsDialog({
      state,
      onImport: (pool, added) => {
        state.materials.pool = pool;
        onChange?.(state);
        renderList();
        footNote.textContent = `已加入 ${added?.length ?? 0} 项素材`;
      },
    });
  }

  /**
   * 行内入口：本项目目录里的＝删除（连磁盘文件一起删），其余＝移出（只清引用）。
   */
  function removeEntry(entry) {
    const owned = isProjectOwned(entry);
    confirmDialog({
      title: owned ? "删除素材" : "从素材库移除",
      message: owned
        ? [
            `确认删除「${entry.filename}」？`,
            "",
            "磁盘上的文件会被真删除，素材池条目与各镜头里的引用也会一并解除。",
            "",
            "此操作不可撤销。",
          ].join("\n")
        : [
            `确认把「${entry.filename}」移出素材库？`,
            "",
            "只解除素材池条目与各镜头里的引用，磁盘上的文件保持不动。",
          ].join("\n"),
      confirmText: owned ? "删除文件" : "移出",
      danger: true,
    }).then(async (confirmed) => {
      if (!confirmed) return;
      if (owned) {
        try {
          const result = await h3sdPost("/h3sd/materials/delete", { files: [entry.filename], root: "" });
          const failed = result?.failed ?? [];
          if (failed.length) {
            await alertDialog({
              title: "删除没有全部成功",
              message: `这些文件没能删掉：\n${failed.map((item) => `· ${item?.filename ?? item}`).join("\n")}\n素材池条目与引用保持原样。`,
            });
            return;
          }
          removeMaterialsFromState(state, [entry.filename]);
          onChange?.(state);
          renderList();
          footNote.textContent = `已删除 ${entry.filename}（磁盘文件、池条目与镜头引用都已清掉）`;
        } catch (error) {
          await alertDialog({ title: "删除失败", message: `删除失败：${error?.message ?? error}` });
        }
        return;
      }
      removeMaterialsFromState(state, [entry.filename]);
      onChange?.(state);
      renderList();
      footNote.textContent = `已移出 ${entry.filename}（磁盘文件保持不动）`;
    });
  }

  function renderTabs() {
    // 计数只算**当前项目**的素材：别的项目的素材不占本项目的名额。
    const pool = projectScopedPool(state);
    const counts = { image: 0, video: 0, audio: 0 };
    for (const entry of pool) {
      if (entry.kind in counts) counts[entry.kind] += 1;
    }
    tabs.replaceChildren();
    for (const tab of KIND_TABS) {
      const count = tab.key ? counts[tab.key] ?? 0 : pool.length;
      const node = el("button", `h3sd-pool-tab${kindFilter === tab.key ? " active" : ""}`, `${tab.label}${count}`);
      node.addEventListener("click", () => {
        kindFilter = tab.key;
        renderList();
      });
      tabs.appendChild(node);
    }
  }

  /**
   * 把素材落到目标槽位（替换语义）。
   *
   * 替换**不受「下一个空闲槽位」逻辑与槽位上限影响**：替换不是新增。
   * 但同一份素材不能同时占两个位 —— 它要是已经占了本镜的别的槽位，先解绑那个。
   *
   * @param {object} entry 素材池条目
   */
  async function applyToTarget(entry) {
    const current = shot;
    if (!current || !target || !entry) return;
    const kind = entry.kind ?? "image";
    if (targetKind && kind !== targetKind) {
      await alertDialog({
        title: "素材类型不对",
        message: `这个槽位只接受${KIND_LABELS[targetKind] ?? targetKind}素材，这一份是${KIND_LABELS[kind] ?? kind}。`,
      });
      return;
    }
    const slot = targetSlotOf(current);
    if (!slot) {
      await alertDialog({ title: "槽位不存在", message: "这个槽位已经不在了，请重试。" });
      return;
    }
    releaseOtherSlots(current, entry.id, slot);
    slot.pool_id = entry.id;
    slot.enabled = true;
    onChange?.(state);
    renderList();
    overlay.remove();
  }

  /**
   * 目标槽位对象：参考位是数组里的一项，关键帧是单独的对象。
   *
   * @param {object} current 当前分镜
   * @returns {object|null}
   */
  function targetSlotOf(current) {
    if (target.keyframe) {
      const assets = current.assets ?? (current.assets = {});
      return assets[target.keyframe] ?? (assets[target.keyframe] = { pool_id: "", enabled: false });
    }
    const slots = current.assets?.[target.kind] ?? [];
    return slots[Number(target.index)] ?? null;
  }

  /**
   * 同一份素材不能占两个位：把它在本镜其它槽位上的占用先解绑。
   *
   * @param {object} current 当前分镜
   * @param {string} poolId 素材池 id
   * @param {object} keepSlot 要保留（正在写入）的槽位
   */
  function releaseOtherSlots(current, poolId, keepSlot) {
    for (const group of ["images", "videos", "audios"]) {
      const slots = current.assets?.[group] ?? [];
      const taken = slots.some((slot) => slot !== keepSlot && slot.pool_id === poolId);
      if (taken) {
        releaseMaterialSlot(current, poolId);
        break;
      }
    }
    for (const key of ["first_frame", "last_frame"]) {
      const slot = current.assets?.[key];
      if (slot && slot !== keepSlot && slot.pool_id === poolId) {
        slot.pool_id = "";
        slot.enabled = false;
      }
    }
  }

  function renderList() {
    renderTabs();
    grid.replaceChildren();
    // 只列**当前项目**的素材：换了项目，旧项目的素材不再出现，也不再能 @。
    const pool = projectScopedPool(state);
    const items = pool.filter((entry) => {
      if (kindFilter && entry.kind !== kindFilter) return false;
      if (!query) return true;
      const haystack = `${entry.filename} ${entry.alias ?? ""}`.toLowerCase();
      return haystack.includes(query);
    });
    if (!items.length) {
      grid.append(
        el(
          "div",
          "h3sd-modal-empty",
          pool.length
            ? "没有匹配的素材，换个关键字或类型试试。"
            : "素材库里还没有素材。点「上传素材」把文件复制进项目文件夹。",
        ),
      );
      footNote.textContent = pool.length
        ? `本项目共 ${pool.length} 项｜当前显示 ${items.length} 项`
        : "本项目还没有素材";
      return;
    }
    for (const entry of items) {
      const item = el("article", "h3sd-pool-card-item");
      const used = usedLabel(entry);
      if (used) item.classList.add("used");
      const thumb = el("div", "h3sd-pool-thumb");
      if (entry.kind === "image") {
        const image = el("img");
        image.src = viewUrl(entry.filename);
        image.alt = entry.alias ?? entry.filename;
        image.loading = "lazy";
        thumb.appendChild(image);
      } else if (entry.kind === "video") {
        const video = el("video");
        video.src = viewUrl(entry.filename);
        video.muted = true;
        video.preload = "metadata";
        thumb.appendChild(video);
      } else {
        thumb.append(el("span", "", "♪"));
      }
      const name = el("p", "h3sd-pool-name", `@${entry.alias ?? ""}`);
      if (used) name.append(el("span", "h3sd-pool-used", used));
      // 刷新扫过之后：磁盘上已经没有的条目标出来（不删，删不归刷新管）。
      const gone =
        folderFiles.length > 0 &&
        !folderFiles.some((file) => String(file?.filename ?? "") === String(entry?.filename ?? ""));
      const meta = el("div", "h3sd-pool-meta", `${KIND_LABELS[entry.kind] ?? entry.kind} · ${entry.filename ?? ""}`);
      if (gone) {
        item.classList.add("gone");
        meta.append(el("span", "h3sd-pool-gone", "　文件已不在文件夹里"));
      }
      const owned = isProjectOwned(entry);
      const actions = el("div", "h3sd-pool-card-actions");
      if (target) {
        const useButton = button("h3sd-btn primary", "用于此槽位", () => applyToTarget(entry));
        const kindOk = !targetKind || (entry.kind ?? "image") === targetKind;
        if (kindOk) {
          useButton.title = `把这份素材放进${targetName}`;
        } else {
          useButton.disabled = true;
          useButton.title = `这个槽位只接受${KIND_LABELS[targetKind] ?? targetKind}素材`;
        }
        actions.append(useButton);
      }
      const removeButton = button(`h3sd-btn ${owned ? "danger" : ""}`, owned ? "删除" : "移出", () => {
        removeEntry(entry);
      });
      removeButton.title = owned
        ? "删除这个素材：磁盘文件、素材池条目与镜头引用一起清掉"
        : "从素材库移出：只清条目与引用，磁盘文件保持不动";
      actions.append(removeButton);
      item.append(thumb, name, meta, actions);
      grid.appendChild(item);
    }
    footNote.textContent = `本项目共 ${pool.length} 项｜当前显示 ${items.length} 项`;
  }

  card.append(head, tools, grid, foot);
  overlay.appendChild(card);
  overlay.addEventListener("pointerdown", (event) => {
    if (event.target === overlay) overlay.remove();
  });
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") overlay.remove();
  });
  document.body.appendChild(overlay);
  renderTabs();
  renderList();
  // 项目目录由后端给（input/<项目名>/），前端不复刻清洗规则。
  projectMaterialSubdir(state.project?.name ?? "")
    .then((subfolder) => {
      projectSubfolder = String(subfolder ?? "");
      renderList();
    })
    .catch(() => {
      projectSubfolder = "";
    });
  search.focus();
  return overlay;
}
