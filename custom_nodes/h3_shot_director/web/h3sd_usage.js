/* ShotDirector / H3镜导台 · 主体清单（逐条添加）
 *
 * 每一行 = 一个主体，四列：
 *
 *   主体N  [名称]  [类型▾]  [描述…]                       [×]
 *          参考图：[@主角][@侧面]  ＋选择参考图（可多选）
 *
 * 三件事说清楚：
 *
 * 1. **名称**＝提示词里的身份短语（官方 "what its label denotes"），
 *    会**直进英文正文**——写中文也会进去（官方要求正文全英文，
 *    界面会给出中文提醒，但不拦截）。
 *    它同时是 @ 引用键：提示词里写 @规范化名 就能引用这个主体。
 * 2. **类型**＝官方四类（人/动物/物、场景/背景/环境、服装/道具/界面/效果、
 *    风格/动作/表情/姿态）。类型决定定义句的连接词、保留标记与摘要角色短语。
 * 3. **描述**＝官方说的 "the main features to follow"：要跟随、要保持一致的
 *    特征，写 2–4 项英文名词短语。这里能用 @ 引用别的主体或素材。
 *
 * 绑定的参考图**决定这个主体的来源**：官方 §2.1 的定义句是
 * `<Subject 1> is the … in <Picture 1>, with …`，只当来源的图不另起一行。
 * 选中即绑定并开启本镜的图片素材位；取消绑定且没有别的主体用它时，
 * 释放这个素材位。
 *
 * 编号规则：只有**有效主体**（有描述或有绑定图）才占 `<Subject N>`，
 * 空行仍然留在界面上，但不进提示词、不占号。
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
  select,
  subjectCategoryLabel,
  subjectCategoryOptions,
  subjectMentions,
  viewUrl,
} from "./h3sd_common.js";

/** 官方默认类目：人 / 动物 / 物。 */
const DEFAULT_CATEGORY = "people_animals_objects";

/**
 * 主体清单（没有就补一个空数组）。
 *
 * @param {object} shot 当前分镜
 * @returns {Array<object>} 主体行
 */
export function subjectRows(shot) {
  if (!Array.isArray(shot?.subjects)) shot.subjects = [];
  return shot.subjects;
}

/**
 * 有效主体：有描述**或**有绑定图。
 *
 * 只有有效主体才占 `<Subject N>` 编号；空行留在界面上但不进提示词。
 *
 * @param {object} shot 当前分镜
 * @returns {Array<object>} 有效主体
 */
export function effectiveSubjects(shot) {
  return subjectRows(shot).filter(
    (subject) =>
      String(subject?.description ?? "").trim() || (subject?.pool_ids ?? []).length > 0,
  );
}

/**
 * 这张参考图被哪些主体引用（返回主体名）。
 *
 * @param {object} shot 当前分镜
 * @param {string} poolId 素材池 id
 * @returns {string[]} 主体名
 */
export function subjectNamesOf(shot, poolId) {
  const names = [];
  for (const subject of subjectRows(shot)) {
    if ((subject?.pool_ids ?? []).includes(poolId)) {
      const name = String(subject?.name ?? "").trim();
      if (name) names.push(name);
    }
  }
  return names;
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
export function subjectPanel({ state, shot, muted = false, onChange, onPick, onCommit }) {
  const panel = el("div", "h3sd-usage-panel");
  const rows = subjectRows(shot);

  /* ---------------- 面板头 ---------------- */
  const head = el("div", "h3sd-usage-head");
  head.append(el("strong", "", "主体参考素材"));
  head.append(
    hintIcon(
      "逐条添加主体：一行一个主体。名称＝提示词里的身份短语（会直进英文正文，"
        + "写中文正文就会含中文，官方要求正文全英文）；名称同时是 @ 引用键。"
        + "类型决定保留标记与连接词；描述写要保持一致的特征（2–4 项英文名词短语）。",
    ),
  );
  const addButton = button("h3sd-mini", "＋ 添加主体", () => {
    let max = 0;
    for (const subject of rows) {
      const match = /^s(\d+)$/.exec(String(subject?.id ?? ""));
      if (match) max = Math.max(max, Number(match[1]));
    }
    const created = {
      id: `s${max + 1}`,
      name: "",
      category: DEFAULT_CATEGORY,
      description: "",
      pool_ids: [],
    };
    rows.push(created);
    /* 面板是**一次性构建**的 DOM：这里必须自己把新行插进去。
     *
     * 只往数组里 push 不会让界面出现新行——编辑器不会被整体重画
     * （调用点的 onChange 只做 renderAssets + save，重画会把刚展开的
     * 下拉清单关掉），所以增删行都得自己动 DOM。
     */
    const node = subjectRow(created);
    rowNodes.push(node);
    list.appendChild(node.wrap);
    refreshNumbers();
    node.nameInput.focus({ preventScroll: true });
    onChange?.();
    onPick?.();
  });
  head.append(addButton);
  panel.append(head);

  /* ---------------- 行内即时反馈 ---------------- */
  const note = el("p", "h3sd-usage-empty");
  note.hidden = true;
  const say = (text) => {
    note.textContent = text;
    note.hidden = !text;
  };

  /* ---------------- @ 作用域：主体 + 素材 ---------------- */
  const scopeMentions = () => [
    ...subjectMentions(state, shot),
    ...(state?.materials?.pool ?? []).map((entry) => ({
      ...entry,
      alias: `@${aliasKey(aliasWithoutAt(entry.alias))}`,
      kind: entry.kind ?? "image",
    })),
  ];

  /** 素材清单：只有图片能当主体的参考图。 */
  const candidates = () =>
    (state?.materials?.pool ?? []).filter((entry) => entry.kind === "image");

  /**
   * 绑定 / 解绑一张参考图。
   *
   * 绑定＝写进主体的 pool_ids 并**开启**本镜的图片素材位；
   * 解绑＝从所有主体里摘掉它，没有别的主体用它时释放素材位。
   *
   * @returns {boolean} 这次操作是否真的生效了
   */
  const togglePicture = (subject, entry) => {
    const ids = Array.isArray(subject.pool_ids) ? subject.pool_ids : [];
    if (ids.includes(entry.id)) {
      subject.pool_ids = ids.filter((id) => id !== entry.id);
      for (const other of rows) {
        if (other === subject) continue;
        other.pool_ids = (other.pool_ids ?? []).filter((id) => id !== entry.id);
      }
      const stillUsed = rows.some((other) => (other.pool_ids ?? []).includes(entry.id));
      if (!stillUsed) releaseMaterialSlot(shot, entry.id);
      say("");
      onPick?.();
      return true;
    }
    const result = enableMaterialSlot(shot, entry);
    if (!result.ok) {
      say(result.reason ?? "这个素材开不了：素材位已经满了。");
      return false;
    }
    subject.pool_ids = [...ids, entry.id];
    say("");
    onPick?.();
    return true;
  };

  /* ---------------- 主体行 ---------------- */
  const list = el("div", "h3sd-subject-list");
  /** 每一行的 DOM 引用：改编号时只改数字，不重建整行（否则光标会丢）。 */
  const rowNodes = [];

  const subjectRow = (subject) => {
    const row = el("div", "h3sd-subject-row");

    /* 第一列：编号 + 名称 */
    const nameCell = el("div", "h3sd-subject-name");
    const index = el("span", "h3sd-subject-index", "–");
    const nameInput = el("input", "h3sd-input");
    nameInput.type = "text";
    nameInput.value = subject.name ?? "";
    nameInput.title =
      "主体名称＝提示词里的身份短语（会直进英文正文）；同时是 @ 引用键。";
    nameInput.addEventListener("input", () => {
      subject.name = nameInput.value;
      warn.hidden = !/[\u3400-\u9fff]/.test(nameInput.value);
      onChange?.();
    });
    nameInput.addEventListener("blur", () => onCommit?.());
    nameCell.append(index, nameInput);

    /* 第二列：类型（官方四类） */
    const categorySelect = select(
      subjectCategoryOptions().map((item) => [item.value, item.label]),
      subject.category || DEFAULT_CATEGORY,
      (value) => {
        subject.category = value;
        onChange?.();
      },
    );

    /* 第三列：描述（官方 "the main features to follow"） */
    const descriptionBox = promptBox({
      value: subject.description ?? "",
      placeholder: "要保持一致的特征：身份 / 服装 / 颜色 / 关键物件 / 空间关系（英文，2–4 项名词短语）",
      mentions: scopeMentions,
      candidates: scopeMentions,
      onChange: (value) => {
        subject.description = value;
        onChange?.();
        refreshNumbers();
      },
      onCommit,
    });

    /* 第四列：删除 */
    const remove = button("h3sd-mini danger", "×", () => {
      const index2 = rows.indexOf(subject);
      if (index2 < 0) return;
      const released = new Set();
      for (const other of rows) {
        for (const poolId of other.pool_ids ?? []) released.add(poolId);
      }
      rows.splice(index2, 1);
      const stillUsed = new Set();
      for (const other of rows) {
        for (const poolId of other.pool_ids ?? []) stillUsed.add(poolId);
      }
      for (const poolId of released) {
        if (!stillUsed.has(poolId)) releaseMaterialSlot(shot, poolId);
      }
      /* 同样要把这一行从 DOM 里摘掉：面板不会整体重画。 */
      const node = rowNodes.find((item) => item.subject === subject);
      if (node) {
        node.wrap.remove();
        rowNodes.splice(rowNodes.indexOf(node), 1);
      }
      refreshNumbers();
      onChange?.();
      onPick?.();
    });
    remove.title = "删除这个主体（它绑定的参考图在没有别的主体用它时会被释放）";

    row.append(nameCell, categorySelect, descriptionBox.wrap, remove);

    /* 第二行：参考图选择器（占满整行） */
    const pickerRow = el("div", "h3sd-subject-pictures");
    const warn = el("span", "h3sd-subject-warn", "名称含中文：会直进提示词正文（官方要求正文全英文）。");
    warn.hidden = !/[\u3400-\u9fff]/.test(String(subject.name ?? ""));
    pickerRow.append(el("span", "h3sd-subject-pictures-label", "参考图："));
    const chips = el("div", "h3sd-subject-chips");
    pickerRow.append(chips);
    const fieldBox = el("div", "h3sd-picker h3sd-picker-inline");
    const field = el("div", "h3sd-picker-field");
    field.setAttribute("role", "button");
    field.setAttribute("tabindex", "0");
    field.append(el("span", "", "＋选择参考图（可多选）"));
    const menu = el("div", "h3sd-picker-menu");
    menu.hidden = true;
    const popup = overlayMenu(field, menu, { gap: 4, inset: 0, maxHeight: 260 });
    fieldBox.append(field);

    const closeMenu = () => {
      popup.hide();
      document.removeEventListener("pointerdown", onOutside, true);
    };
    const onOutside = (event) => {
      if (!fieldBox.contains(event.target) && !menu.contains(event.target)) closeMenu();
    };
    field.addEventListener("click", () => {
      if (menu.hidden) {
        renderMenu();
        popup.show();
        document.addEventListener("pointerdown", onOutside, true);
      } else {
        closeMenu();
      }
    });
    field.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        field.click();
      }
    });
    field.addEventListener("pointerdown", (event) => event.stopPropagation());

    /** 清单条目：过滤与勾选标记都靠它，不要每次筛选都重建 DOM。 */
    let items = [];
    let query = "";
    const refreshMarks = () => {
      const selected = new Set(subject.pool_ids ?? []);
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
          if (!togglePicture(subject, entry)) {
            refreshMarks();
            return;
          }
          renderChips();
          refreshMarks();
          refreshNumbers();
          onChange?.();
        });
        item.addEventListener("pointerdown", (event) => event.stopPropagation());
        items.push({ el: item, entry, mark });
        menu.appendChild(item);
      }
      refreshMarks();
      applyFilter();
    };

    /** 已绑定的参考图：小标签 + 「移除素材」。 */
    const renderChips = () => {
      chips.replaceChildren();
      const bound = (subject.pool_ids ?? [])
        .map((id) => poolEntryById(state, id))
        .filter(Boolean);
      if (!bound.length) {
        chips.append(el("span", "h3sd-usage-empty", "（空）"));
        return;
      }
      for (const entry of bound) {
        const chip = el("span", "h3sd-picker-chip");
        chip.append(el("span", "", `@${aliasKey(aliasWithoutAt(entry.alias))}`));
        const drop = button("h3sd-mini danger", "×", () => {
          togglePicture(subject, entry);
          renderChips();
          refreshMarks();
          refreshNumbers();
          onChange?.();
        });
        drop.title = `把 ${entry.filename} 从这个主体的参考图里移除（移除素材）`;
        chip.appendChild(drop);
        chips.appendChild(chip);
      }
    };

    pickerRow.append(fieldBox, warn);

    const wrap = el("div", "h3sd-subject-wrap");
    wrap.append(row, pickerRow);
    renderChips();
    return { wrap, index, nameInput, subject };
  };

  for (const subject of rows) {
    const node = subjectRow(subject);
    rowNodes.push(node);
    list.appendChild(node.wrap);
  }
  panel.append(list);

  /** 编号与占位文案：只改文字，不重建行（否则正在输入的焦点会丢）。 */
  const refreshNumbers = () => {
    const effective = effectiveSubjects(shot);
    const numbers = new Map();
    effective.forEach((subject, index2) => numbers.set(subject, index2 + 1));
    let fallback = 0;
    for (const node of rowNodes) {
      fallback += 1;
      const number = numbers.get(node.subject) ?? 0;
      node.index.textContent = number ? String(number) : "–";
      node.index.title = number
        ? `有效主体 ${number}（<Subject ${number}>）`
        : "未启用：没有描述也没有参考图，不进提示词、不占编号";
      if (!node.nameInput.value) {
        node.nameInput.placeholder = `主体${number || fallback}`;
      }
    }
    const count = effective.length;
    summary.textContent = count
      ? `本镜 ${count} 个主体；提示词里用 @主体名 引用（主体在前、素材在后）。`
      : "还没有有效主体：给主体写描述或绑定参考图，它才会进提示词。";
  };

  const summary = el("p", "h3sd-usage-empty");
  panel.append(summary, note);
  refreshNumbers();

  if (muted) {
    // 这是**状态**，不是说明：静音镜头里声音核心不加载，参考声音不参与生成。
    const muteNote = el("div", "h3sd-notice");
    muteNote.append(el("span", "", "本镜已静音：声音核心不会加载，参考声音不参与生成。"));
    panel.appendChild(muteNote);
  }

  return panel;
}

/** 主体类目文案（界面用）。 */
export { subjectCategoryLabel };
