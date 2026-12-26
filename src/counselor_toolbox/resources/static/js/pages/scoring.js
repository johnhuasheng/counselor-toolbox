// 可配置评分计算器：编辑规则（评分项、权重、加扣分）→ 上传成绩表 → 计算排名、导出公示表。
import {
  api, busy, card, checkbox, clear, confirmDialog, dropzone, field, h, outputActions, pageHeader, stepTitle,
  t, table, toast,
} from "../core.js";

let current = { id: null, config: null };

export async function render(root) {
  current = { id: null, config: null };
  root.append(pageHeader("scoring.title", "scoring.desc"));
  const listBox = h("div", { class: "row", style: "margin-bottom:10px" });
  const editor = h("div");
  const runBox = h("div");
  root.append(card(stepTitle(1, "scoring.step_rules"),
    h("div", { class: "row", style: "margin-bottom:12px" },
      h("button", { class: "btn", onclick: () => openConfig(null, blankConfig()) }, "➕ " + t("scoring.new")),
      h("button", { class: "btn", onclick: loadExample }, "📋 " + t("scoring.load_example")),
      dropImport()),
    listBox, editor));
  root.append(runBox);

  async function loadList() {
    const configs = await api("/api/scoring/configs");
    clear(listBox);
    if (!configs.length) { listBox.append(h("span", { class: "muted" }, t("scoring.saved_configs_empty"))); return; }
    listBox.append(h("span", { class: "muted" }, t("scoring.configs") + "："));
    for (const c of configs) {
      listBox.append(h("span", {
        class: `group-chip ${current.id === c.id ? "active" : ""}`,
        onclick: async () => { const cfg = await busy(api(`/api/scoring/configs/${c.id}`)); if (cfg) openConfig(c.id, cfg); },
      }, c.name));
    }
  }

  function dropImport() {
    const input = h("input", { type: "file", accept: ".json", class: "hidden" });
    input.addEventListener("change", async () => {
      if (!input.files[0]) return;
      const form = new FormData();
      form.append("file", input.files[0]);
      input.value = "";
      const r = await busy(api("/api/scoring/import", { form }));
      if (r) { toast(t("scoring.saved"), "ok"); openConfig(r.id, r.config); }
    });
    return h("button", { class: "btn", onclick: () => input.click() }, "📥 " + t("scoring.import"), input);
  }

  async function loadExample() {
    const cfg = await busy(api("/api/scoring/example"));
    if (cfg) openConfig(null, cfg);
  }

  function openConfig(id, cfg) {
    current = { id, config: cfg };
    loadList();
    renderEditor();
    renderRun();
  }

  function renderEditor() {
    clear(editor);
    const c = current.config;
    const name = h("input", { type: "text", value: c.name });
    const idCol = h("input", { type: "text", value: c.id_column });
    const nameCol = h("input", { type: "text", value: c.name_column });
    const groupCol = h("input", { type: "text", value: c.group_column });

    // 评分项
    const itemRows = h("div", { class: "grid" });
    const weightSum = h("div", { class: "muted small" });
    const updateSum = () => {
      const sum = [...itemRows.querySelectorAll("input[data-w]")].reduce((s, el) => s + (Number(el.value) || 0), 0);
      weightSum.textContent = t("scoring.weights_sum", { sum: Math.round(sum * 1000) / 1000 });
    };
    const addItem = (item = { column: "", weight: 0 }) => {
      const col = h("input", { type: "text", value: item.column, placeholder: t("scoring.item_column") });
      const w = h("input", { type: "number", step: "0.01", value: item.weight, "data-w": "1", oninput: updateSum });
      const row = h("div", { class: "row", style: "flex-wrap:nowrap" }, col, w,
        h("button", { class: "btn btn-small btn-danger", onclick: () => { row.remove(); updateSum(); } }, "✕"));
      row.get = () => ({ column: col.value.trim(), weight: w.value });
      itemRows.append(row);
      updateSum();
    };
    (c.items || []).forEach(addItem);

    // 加扣分规则
    const ruleRows = h("div", { class: "grid" });
    const addRule = (rule = { description: "", column: "", type: "per_unit", points: 1, value: "", op: ">=", cap: null }) => {
      const desc = h("input", { type: "text", value: rule.description || "", placeholder: t("scoring.bonus_desc") });
      const col = h("input", { type: "text", value: rule.column, placeholder: t("scoring.item_column") });
      const type = h("select", {}, ["per_unit", "equals", "compare"].map((x) => h("option", { value: x }, t(`scoring.type.${x}`))));
      type.value = rule.type;
      const op = h("select", { title: t("scoring.op") }, [">=", ">", "<=", "<", "==", "!="].map((x) => h("option", { value: x }, x)));
      op.value = rule.op || ">=";
      const value = h("input", { type: "text", value: rule.value ?? "", placeholder: t("scoring.bonus_value") });
      const points = h("input", { type: "number", step: "0.1", value: rule.points, title: t("scoring.points") });
      const cap = h("input", { type: "number", step: "0.1", value: rule.cap ?? "", placeholder: t("scoring.cap") });
      const sync = () => {
        op.classList.toggle("hidden", type.value !== "compare");
        value.classList.toggle("hidden", type.value === "per_unit");
        cap.classList.toggle("hidden", type.value !== "per_unit");
      };
      type.addEventListener("change", sync);
      sync();
      const row = h("div", { class: "card", style: "padding:12px;margin:0" },
        h("div", { class: "row" }, field(t("scoring.bonus_desc"), desc), field(t("scoring.item_column"), col), field(t("scoring.bonus_type"), type)),
        h("div", { class: "row", style: "margin-top:8px" }, op, value, field(t("scoring.points"), points), field(t("scoring.cap"), cap),
          h("button", { class: "btn btn-small btn-danger", onclick: () => row.remove() }, "✕")));
      row.get = () => ({
        description: desc.value.trim(), column: col.value.trim(), type: type.value, op: op.value,
        value: value.value.trim(), points: points.value, cap: cap.value === "" ? null : cap.value,
      });
      ruleRows.append(row);
    };
    (c.bonus_rules || []).forEach(addRule);

    const bonusCap = h("input", { type: "number", step: "0.1", value: c.bonus_cap ?? "" });
    const decimals = h("input", { type: "number", min: "0", max: "6", value: c.decimals ?? 2 });
    const tie = h("input", { type: "text", value: (c.tie_break || []).join("，") });
    const scope = h("select", {}, h("option", { value: "all" }, t("scoring.rank_all")), h("option", { value: "group" }, t("scoring.rank_group")));
    scope.value = c.rank_scope || "all";
    const publish = h("input", { type: "text", value: (c.publish_columns || []).join("，") });
    const maskId = checkbox(t("scoring.mask_id"), c.mask_id);
    const maskName = checkbox(t("scoring.mask_name"), c.mask_name);

    const collect = () => ({
      name: name.value.trim(), id_column: idCol.value.trim(), name_column: nameCol.value.trim(), group_column: groupCol.value.trim(),
      items: [...itemRows.children].map((r) => r.get()).filter((x) => x.column),
      bonus_rules: [...ruleRows.children].map((r) => r.get()).filter((x) => x.column),
      bonus_cap: bonusCap.value === "" ? null : bonusCap.value, decimals: decimals.value, tie_break: tie.value,
      rank_scope: scope.value, publish_columns: publish.value, mask_id: maskId.input.checked, mask_name: maskName.input.checked,
    });

    editor.append(
      h("div", { class: "row" }, field(t("scoring.config_name"), name)),
      h("div", { class: "row", style: "margin-top:10px" }, field(t("scoring.id_column"), idCol), field(t("scoring.name_column"), nameCol), field(t("scoring.group_column"), groupCol)),
      h("h3", {}, t("scoring.items")), itemRows, weightSum,
      h("button", { class: "btn btn-small", style: "margin-top:6px", onclick: () => addItem() }, "➕ " + t("scoring.add_item")),
      h("h3", {}, t("scoring.bonus")), ruleRows,
      h("button", { class: "btn btn-small", style: "margin-top:6px", onclick: () => addRule() }, "➕ " + t("scoring.add_bonus")),
      h("div", { class: "row", style: "margin-top:14px" }, field(t("scoring.bonus_cap"), bonusCap), field(t("scoring.decimals"), decimals), field(t("scoring.rank_scope"), scope)),
      h("div", { class: "row", style: "margin-top:10px" }, field(t("scoring.tie_break"), tie), field(t("scoring.publish_columns"), publish)),
      h("div", { style: "margin-top:10px" }, maskId.el, maskName.el),
      h("div", { class: "row", style: "margin-top:14px" },
        h("button", {
          class: "btn btn-primary",
          onclick: async () => {
            const r = await busy(api("/api/scoring/configs", { method: "POST", body: { id: current.id, config: collect() } }));
            if (r) { toast(t("scoring.saved"), "ok"); current = { id: r.id, config: r.config }; loadList(); renderEditor(); renderRun(); }
          },
        }, "💾 " + t("scoring.save")),
        current.id ? h("button", {
          class: "btn",
          onclick: async () => {
            const r = await busy(api(`/api/scoring/configs/${current.id}/export`, { method: "POST" }));
            if (r) editor.append(outputActions(r));
          },
        }, "📤 " + t("scoring.export")) : null,
        h("div", { class: "spacer" }),
        current.id ? h("button", {
          class: "btn btn-danger",
          onclick: async () => {
            if (!(await confirmDialog(t("scoring.delete_confirm", { name: c.name }), { danger: true, okLabel: t("common.delete") }))) return;
            if (await busy(api(`/api/scoring/configs/${current.id}`, { method: "DELETE" }))) {
              current = { id: null, config: null }; clear(editor); clear(runBox); loadList();
            }
          },
        }, t("common.delete")) : null));
  }

  function renderRun() {
    clear(runBox);
    if (!current.id) return;
    let file = null;
    const result = h("div");
    runBox.append(card(stepTitle(2, "scoring.step_run"),
      dropzone({ accept: ".xlsx,.xls,.xlsm,.csv", label: t("scoring.upload"), onFiles: ([f]) => { file = f; } }),
      h("div", { class: "row end", style: "margin-top:14px" },
        h("button", {
          class: "btn btn-primary btn-big",
          onclick: async () => {
            if (!file) { toast(t("scoring.upload"), "error"); return; }
            const form = new FormData();
            form.append("config_id", current.id);
            form.append("file", file);
            const r = await busy(api("/api/scoring/run", { form }));
            if (!r) return;
            clear(result).append(
              h("h3", {}, `${t("scoring.result")}（${t("common.people", { count: r.count })}）`),
              r.sheet_notice ? h("div", { class: "alert info" }, r.sheet_notice) : null,
              r.warnings.length ? h("div", { class: "alert warn" }, h("strong", {}, t("scoring.warnings")), h("ul", {}, r.warnings.map((w) => h("li", {}, w)))) : null,
              outputActions(r.output),
              r.count > r.rows.length ? h("p", { class: "muted small" }, t("scoring.preview_limited", { shown: r.rows.length })) : null,
              table(r.headers, r.rows));
          },
        }, t("scoring.run"))),
      result));
  }

  await loadList();
}

function blankConfig() {
  return {
    name: t("scoring.unnamed"), id_column: "学号", name_column: "姓名", group_column: "班级",
    items: [{ column: "", weight: 1 }], bonus_rules: [], bonus_cap: null, decimals: 2, tie_break: [],
    rank_scope: "all", publish_columns: [], mask_id: false, mask_name: false,
  };
}
