// 多表格合并：选择文件 → 核对列对应（拿不准的标黄）→ 合并、去重、导出。
import { api, busy, card, clear, dropzone, field, h, outputActions, pageHeader, state, stepTitle, t, table, toast } from "../core.js";

const NEW = "__new__";
const IGNORE = "__ignore__";

export async function render(root) {
  root.append(pageHeader("merge.title", "merge.desc"));
  let files = [];
  const analyzeBtn = h("button", { class: "btn btn-primary btn-big", disabled: true, onclick: analyze }, t("merge.analyze"));
  root.append(card(stepTitle(1, "merge.step1"),
    dropzone({ multiple: true, accept: ".xlsx,.xls,.xlsm,.csv", onFiles: (list) => { files = list; analyzeBtn.disabled = false; } }),
    h("div", { class: "row end", style: "margin-top:14px" }, analyzeBtn)));
  const step2 = h("div");
  const step3 = h("div");
  root.append(step2, step3);

  async function analyze() {
    const form = new FormData();
    for (const f of files) form.append("files", f);
    form.append("mtimes", JSON.stringify(files.map((f) => f.lastModified || 0)));
    const data = await busy(api("/api/merge/analyze", { form }));
    if (!data) return;
    clear(step3);
    showMapping(data);
  }

  function showMapping(data) {
    clear(step2);
    const p = data.proposal;
    const targets = [...p.targets];
    const selects = [];
    let uncertain = 0;
    const blocks = data.files.map((file, fi) => {
      const fileSelects = {};
      const rows = p.files[fi].map((prop) => {
        if (prop.needs_confirm) uncertain++;
        const sel = h("select", {},
          targets.map((tg) => h("option", { value: tg }, tg)),
          h("option", { value: NEW }, t("merge.as_new")),
          h("option", { value: IGNORE }, t("merge.ignore")));
        // "新列"建议：目标名就是它自己（已在 targets 中）
        sel.value = prop.target;
        fileSelects[prop.source] = sel;
        const confClass = { exact: "ok", alias: "ok", similar: "warn", new: "info" }[prop.confidence];
        // 第一个文件是基准：它的列就是合并结果的列，显示"基准"而不是"新列"
        const conf = fi === 0 && prop.confidence === "new" ? "base" : prop.confidence;
        return [prop.source, sel, h("span", { class: `tag ${prop.needs_confirm ? "warn" : confClass}` }, t(`merge.conf.${conf}`))];
      });
      selects.push(fileSelects);
      const flagged = new Set(p.files[fi].map((x, i) => (x.needs_confirm ? i : -1)));
      return h("div", {},
        h("h3", {}, "📄 " + t("merge.file_info", { name: file.name, row: file.header_row, count: file.row_count })),
        table([t("merge.source_col"), t("merge.target_col"), ""], rows, { rowClass: (i) => (flagged.has(i) ? "warn" : "") }));
    });

    const dedupe = h("select", {}, h("option", { value: "" }, t("merge.no_dedupe")), targets.map((x) => h("option", { value: x }, x)));
    dedupe.value = p.dedupe_key || "";
    const timeCol = h("select", {}, h("option", { value: "" }, t("merge.time_by_file")), targets.map((x) => h("option", { value: x }, x)));
    timeCol.value = p.time_column || "";

    step2.append(card(stepTitle(2, "merge.step2"),
      h("div", { class: `alert ${uncertain ? "warn" : "ok"}` }, uncertain ? t("merge.need_confirm", { count: uncertain }) : t("merge.all_clear")),
      blocks,
      h("div", { class: "row", style: "margin-top:16px" }, field(t("merge.dedupe"), dedupe), field(t("merge.time_col"), timeCol)),
      h("div", { class: "row end", style: "margin-top:14px" },
        h("button", { class: "btn btn-primary btn-big", onclick: () => execute(data.job_id, selects, dedupe.value, timeCol.value) }, t("merge.run")))));
    step2.scrollIntoView({ behavior: "smooth" });
  }

  async function execute(jobId, selects, dedupeKey, timeColumn) {
    const mappings = selects.map((fileSelects) => Object.fromEntries(Object.entries(fileSelects).map(([src, sel]) => {
      if (sel.value === IGNORE) return [src, null];
      if (sel.value === NEW) return [src, src];
      return [src, sel.value];
    })));
    const r = await busy(api("/api/merge/execute", {
      method: "POST", body: { job_id: jobId, mappings, dedupe_key: dedupeKey || null, time_column: timeColumn || null },
    }));
    if (!r) return;
    state.mergedId = r.merged_id;
    clear(step3);
    const dupList = r.duplicates.slice(0, 20).map((d) => h("li", {}, t("merge.dup_line", { key: d.key, kept: d.kept, dropped: d.dropped.join("；") })));
    step3.append(card(stepTitle(3, "merge.step3"),
      h("div", { class: "alert ok" }, t("merge.done", { rows: r.row_count, input: r.input_rows })),
      r.duplicates.length ? h("div", { class: "alert warn" }, t("merge.dups", { count: r.duplicates.length }), h("ul", {}, dupList)) : null,
      outputActions(r.output),
      h("div", { class: "row", style: "margin:12px 0" },
        h("a", { class: "btn btn-primary", href: "#/check" }, "✅ " + t("merge.to_check"))),
      h("h3", {}, t("merge.preview")),
      table(r.headers, r.preview)));
    toast(t("merge.done", { rows: r.row_count, input: r.input_rows }), "ok");
    step3.scrollIntoView({ behavior: "smooth" });
  }
}
