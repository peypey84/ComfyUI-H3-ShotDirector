/* ShotDirector / H3镜导台 · 主体参考素材（固定两行）
 *
 * 两行固定存在，不增不删：
 *
 *   参考人物 ── [素材引用输入框] ── [这一份素材的微调提示词框]
 *   参考背景 ── [素材引用输入框] ── [这一份素材的微调提示词框]
 *
 * 素材引用输入框点开后是一张素材清单（缩略图 + @别名 + 文件名），
 * 点一下选中、再点一下取消，**可以多选**。
 *
 * 选中的素材会**绑定并开启**到本镜的图片素材位：用途声明句与微调提示词
 * 只对**已开启**的素材生效——绑着不开的话，界面上看着有用途，
 * 提示词里却不会出现，那才是真的坏。
 *
 * 两个桶互斥：一份素材同一时刻只能是一行里的「参考人物」或「参考背景」，
 * 在另一行点它＝把它挪过来（素材本身仍然留在本镜）。
 *
 * 取消选择＝这份素材从本镜移除（素材位释放、用途与微调一并清掉），
 * 这跟左栏素材列表里的「关掉开关」是同一件事。
 */

import {
  aliasKey,
  aliasWithoutAt,
  button,
  el,
  enableMaterialSlot,
  hintIcon,
  overlayMenu,
  poolEntryById,
  promptBox,
  releaseMaterialSlot,
  viewUrl,
} from "./h3sd_common.js";

/** 两行固定的用途桶：顺序＝界面顺序。 */
const BUCKETS = [
  { key: "character", label: "参考人物" },
  { key: "background", label: "参考背景" },
];

/**
 * 取某一份素材在某一镜里的用途桶名（没有就是空）。
 *
 * @param {object} shot 当前分镜
 * @param {string} poolId 素材池 id
 * @returns {string} character / background / ""
 */
export function usageBucketOf(shot, poolId) {
  if ((shot?.usage?.character ?? []).includes(poolId)) return "character";
  if ((shot?.usage?.background ?? []).includes(poolId)) return "background";
  return "";
}

/**
 * 主体参考素材整块（编辑区里的一段）。
 *
 * @param {object} options
 * @param {object} options.state   当前总控台状态
 * @param {object} options.shot     当前分镜
 * @param {boolean} [options.muted] 本镜是否静音
 * @param {function} [options.onChange] 改动后的回调
 * @param {function} [options.onPick] 选中/取消素材后的回调（与改文字分开）
 * @param {function} [options.onCommit] 需要落盘时调用
 * @returns {HTMLElement} 面板
 */
export function usagePanel({ state, shot, muted = false, onChange, onPick, onCommit }) {
  const panel = el("div", "h3sd-usage-panel");
  const head = el("div", "h3sd-usage-head");
  head.append(el("strong", "", "主体参考素材"));
  head.append(
    hintIcon(
      "两行固定：参考人物、参考背景。点输入框展开素材清单，点选即选中（可多选）。"
        + "选中的素材会同时开启本镜的素材位；每份素材下面的微调提示词会追加进它自己的用途声明句。"
    ),
  );
  panel.append(head);

  /** 行内即时反馈：素材位满了之类的状态。 */
  const note = el("p", "h3sd-usage-empty");
  note.hidden = true;
  const say = (text) => {
    note.textContent = text;
    note.hidden = !text;
  };

  /** 本行（桶）当前选中的素材，按桶里的顺序。 */
  const bucketEntries = (bucket) =>
    (shot?.usage?.[bucket] ?? [])
      .map((id) => poolEntryById(state, id))
      .filter(Boolean);

  /** 素材清单：只有图片能当参考人物 / 参考背景。 */
  const candidates = () =>
    (state?.materials?.pool ?? []).filter((entry) => entry.kind === "image");

  /** @素材提及（微调提示词里可以 @ 别的素材）。 */
  const mentions = () =>
    (state?.materials?.pool ?? []).map((entry) => ({
      ...entry,
      alias: `@${aliasKey(aliasWithoutAt(entry.alias))}`,
    }));

  /**
   * 选中 / 取消一份素材。
   *
   * 选中＝绑定 + 开启 + 进桶；取消＝出桶 + 清微调 + 从本镜释放。
   *
   * @returns {boolean} 这次操作是否真的生效了
   */
  const toggleMaterial = (bucket, entry) => {
    // 旧状态可能压根没有 usage 字段：先补齐再动。
    shot.usage = shot.usage ?? { character: [], background: [] };
    const ids = shot.usage[bucket] ?? [];
    if (ids.includes(entry.id)) {
      shot.usage[bucket] = ids.filter((id) => id !== entry.id);
      if (shot.usage_tweaks) delete shot.usage_tweaks[entry.id];
      releaseMaterialSlot(shot, entry.id);
      say("");
      onPick?.();
      return true;
    }
    // 绑定并开启：素材位满了就开不了，这时要说清楚为什么。
    const result = enableMaterialSlot(shot, entry);
    if (!result.ok) {
      say(result.reason ?? "这个素材开不了：素材位已经满了。");
      return false;
    }
    // 两个桶互斥：在另一行点它＝挪过来。
    for (const other of BUCKETS) {
      if (other.key === bucket) continue;
      shot.usage[other.key] = (shot.usage[other.key] ?? []).filter((id) => id !== entry.id);
    }
    shot.usage = shot.usage ?? { character: [], background: [] };
    shot.usage[bucket] = [...(shot.usage[bucket] ?? []), entry.id];
    say("");
    onPick?.();
    return true;
  };

  /**
   * 一行：一个「素材引用输入框」＋ 每份素材的微调提示词框。
   *
   * @param {object} bucket 用途桶 {key,label}
   * @returns {HTMLElement} 行
   */
  const bucketRow = (bucket) => {
    const row = el("div", "h3sd-usage-bucket");
    const label = el("label", "h3sd-usage-bucket-label");
    label.append(document.createTextNode(bucket.label));
    label.appendChild(
      hintIcon(
        bucket.key === "character"
          ? "这一行的素材会生成 <Subject N> 主体定义，在提示词里当作出镜人物。"
          : "这一行的素材会生成背景参考声明：布局、道具、色调与光线方向以它为准。"
      ),
    );
    row.append(label);

    const body = el("div", "h3sd-usage-bucket-body");
    row.append(body);

    /* ---------------- 素材引用输入框 ---------------- */
    const picker = el("div", "h3sd-picker");
    const fieldBox = el("div", "h3sd-picker-field");
    fieldBox.setAttribute("role", "button");
    fieldBox.setAttribute("tabindex", "0");
    const menu = el("div", "h3sd-picker-menu");
    menu.hidden = true;
    /* 清单提到 body 上画：留在 picker 里会被编辑区的 overflow 裁掉，也会被后面的面板压住。 */
    const popup = overlayMenu(fieldBox, menu, { gap: 4, inset: 0, maxHeight: 260 });
    picker.append(fieldBox);

    const closeMenu = () => {
      popup.hide();
      document.removeEventListener("pointerdown", onOutside, true);
    };
    const onOutside = (event) => {
      /* 菜单已经提到 body 上了：点菜单内部**不算**点在外面。 */
      if (!picker.contains(event.target) && !menu.contains(event.target)) closeMenu();
    };
    const openMenu = () => {
      renderMenu();
      popup.show();
      document.addEventListener("pointerdown", onOutside, true);
    };
    fieldBox.addEventListener("click", () => {
      if (menu.hidden) openMenu();
      else closeMenu();
    });
    fieldBox.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        if (menu.hidden) openMenu();
        else closeMenu();
      }
    });
    fieldBox.addEventListener("pointerdown", (event) => event.stopPropagation());

    /** 输入框本体：已选的素材做成小标签，空的时候显示占位文案。 */
    const renderField = () => {
      fieldBox.replaceChildren();
      const entries = bucketEntries(bucket.key);
      if (!entries.length) {
        fieldBox.classList.add("empty");
        fieldBox.append(el("span", "", `点击选择${bucket.label}素材`));
        return;
      }
      fieldBox.classList.remove("empty");
      for (const entry of entries) {
        const chip = el("span", "h3sd-picker-chip");
        chip.append(el("span", "", `@${aliasKey(aliasWithoutAt(entry.alias))}`));
        const drop = button("h3sd-mini danger", "×", () => {
          toggleMaterial(bucket.key, entry);
          renderField();
          refreshMarks();
          renderTweaks();
          onChange?.();
        });
        drop.title = `把 ${entry.filename} 从「${bucket.label}」里去掉（同时从本镜移除这份素材）`;
        chip.appendChild(drop);
        fieldBox.appendChild(chip);
      }
    };

    /* ---------------- 下拉清单：可搜索、可点选（多选） ---------------- */
    let query = "";
    /** 清单条目：过滤与勾选标记都靠它，**不要**每次筛选都重建 DOM。 */
    let items = [];
    const refreshMarks = () => {
      const selected = new Set(shot.usage?.[bucket.key] ?? []);
      for (const item of items) {
        const on = selected.has(item.entry.id);
        item.el.classList.toggle("on", on);
        item.mark.textContent = on ? "已选" : "未选";
      }
    };
    const applyFilter = () => {
      const needle = query.trim().toLowerCase();
      for (const item of items) {
        const haystack = `${item.entry.alias ?? ""} ${item.entry.filename ?? ""}`.toLowerCase();
        item.el.hidden = Boolean(needle) && !haystack.includes(needle);
      }
    };
    const renderMenu = () => {
      menu.replaceChildren();
      items = [];
      const search = el("input", "h3sd-input");
      search.type = "search";
      search.placeholder = "按别名或文件名搜索…";
      search.value = query;
      search.addEventListener("input", () => {
        query = search.value;
        applyFilter();
      });
      search.addEventListener("pointerdown", (event) => event.stopPropagation());
      menu.appendChild(search);
      const pool = candidates();
      if (!pool.length) {
        menu.append(el("span", "h3sd-usage-empty", "素材池里没有可用的图片素材。"));
        return;
      }
      for (const entry of pool) {
        const item = el("button", "h3sd-picker-item");
        item.type = "button";
        const thumb = el("div", "h3sd-picker-thumb");
        const image = el("img");
        image.src = viewUrl(entry.filename);
        image.alt = entry.alias;
        image.loading = "lazy";
        thumb.appendChild(image);
        const copy = el("div", "h3sd-picker-copy");
        copy.append(el("strong", "", `@${aliasKey(aliasWithoutAt(entry.alias))}`));
        copy.append(el("small", "", entry.filename ?? ""));
        const mark = el("span", "h3sd-picker-mark", "未选");
        item.append(thumb, copy, mark);
        item.addEventListener("click", (event) => {
          event.stopPropagation();
          if (!toggleMaterial(bucket.key, entry)) {
            refreshMarks();
            return;
          }
          renderField();
          refreshMarks();
          renderTweaks();
          onChange?.();
        });
        item.addEventListener("pointerdown", (event) => event.stopPropagation());
        items.push({ el: item, entry, mark });
        menu.appendChild(item);
      }
      refreshMarks();
      applyFilter();
    };

    /* ---------------- 微调提示词框 ---------------- */
    const tweaks = el("div", "h3sd-usage-tweaks");
    const renderTweaks = () => {
      tweaks.replaceChildren();
      const entries = bucketEntries(bucket.key);
      if (!entries.length) {
        tweaks.append(el("span", "h3sd-usage-empty", "这一行还没选素材。"));
        return;
      }
      for (const entry of entries) {
        const tweakLabel = el("label", "h3sd-usage-tweak-label");
        tweakLabel.append(document.createTextNode("微调提示词 · "));
        tweakLabel.append(el("b", "", `@${aliasKey(aliasWithoutAt(entry.alias))}`));
        tweakLabel.appendChild(
          hintIcon("追加进这一份素材的用途声明句（Refine: …）。只影响这一份素材。"),
        );
        const box = promptBox({
          value: shot.usage_tweaks?.[entry.id] ?? "",
          placeholder: "对这一份素材的微调要求（保持侧脸、不要改动服装颜色…）",
          mentions,
          candidates: () => state?.materials?.pool ?? [],
          onChange: (value) => {
            shot.usage_tweaks = shot.usage_tweaks ?? {};
            if (String(value ?? "").trim()) shot.usage_tweaks[entry.id] = value;
            else delete shot.usage_tweaks[entry.id];
            onChange?.();
          },
          onCommit,
        });
        const wrap = el("div", "h3sd-usage-tweak");
        wrap.append(tweakLabel, box.wrap);
        tweaks.appendChild(wrap);
      }
    };

    body.append(picker, tweaks);
    renderField();
    renderTweaks();
    return row;
  };

  const rows = el("div", "h3sd-usage-buckets");
  for (const bucket of BUCKETS) rows.appendChild(bucketRow(bucket));
  panel.append(rows, note);

  if (muted) {
    // 这是**状态**，不是说明：静音镜头里声音核心不加载，参考声音不参与生成。
    const muteNote = el("div", "h3sd-notice");
    muteNote.append(el("span", "", "本镜已静音：声音核心不会加载，参考声音不参与生成。"));
    panel.appendChild(muteNote);
  }

  return panel;
}
