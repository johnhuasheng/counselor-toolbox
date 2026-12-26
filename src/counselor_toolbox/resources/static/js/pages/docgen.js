// 批量生成文档：上传模板 → 选数据来源 → 检查占位符、补充固定值 → 生成（可转 PDF）。
import {
  api, busy, card, checkbox, clear, dropzone, field, h, modal, outputActions, pageHeader, scopeSelector,
  stepTitle, t, table, toast,
} from "../core.js";

export async function render(root) {
  const head = pageHeader("docgen.title", "docgen.desc");
  head.append(h("button", { class: "btn", onclick: showHelp }, "❓ " + t("docgen.help_title")));
  root.append(head);
  const settings = await api("/api/settings");
  const pdf = await api("/api/docgen/pdf-support");
  let template = null;
  let source = { source: "roster", source_id: "" };

  // ---- 第 1 步：模板
  const tplInfo = h("div");
  root.append(card(stepTitle(1, "docgen.step1"),
    dropzone({
      accept: ".docx",
      onFiles: async ([file]) => {
        const form = new FormData();
        form.append("file", file);
        const r = await busy(api("/api/docgen/template", { form }));
        if (!r) return;
        template = r;
        clear(tplInfo).append(r.placeholders.length
          ? h("div", { class: "alert ok" }, t("docgen.placeholders", { count: r.placeholders.length }), "： ",
            r.placeholders.map((p) => h("span", { class: "tag info", style: "margin:2px" }, `{{${p}}}`)))
          : h("div", { class: "alert warn" }, t("docgen.no_placeholders")));
        inspect();
      },
    }), tplInfo));

  // ---- 第 2 步：数据来源
  const srcRoster = h("input", { type: "radio", name: "src", checked: true });
  const srcFile = h("input", { type: "radio", name: "src" });
  const scope = await scopeSelector(() => inspect());
  const ids = h("textarea", { placeholder: t("docgen.select_hint"), style: "min-height:60px" });
  ids.addEventListener("change", () => inspect());
  const rosterBox = h("div", {}, scope.el, h("div", { style: "height:10px" }), field(t("docgen.select_students"), ids));
  const fileBox = h("div", { class: "hidden" }, dropzone({
    accept: ".xlsx,.xls,.xlsm,.csv",
    onFiles: async ([file]) => {
      const form = new FormData();
      form.append("file", file);
      const r = await busy(api("/api/docgen/source", { form }));
      if (r) { source.source_id = r.source_id; if (r.sheet_notice) toast(r.sheet_notice); inspect(); }
    },
  }));
  const switchSource = () => {
    source.source = srcFile.checked ? "file" : "roster";
    rosterBox.classList.toggle("hidden", srcFile.checked);
    fileBox.classList.toggle("hidden", !srcFile.checked);
    inspect();
  };
  srcRoster.addEventListener("change", switchSource);
  srcFile.addEventListener("change", switchSource);
  root.append(card(stepTitle(2, "docgen.step2"),
    h("div", { class: "row", style: "margin-bottom:12px" },
      h("label", { class: "check" }, srcRoster, t("docgen.source_roster")),
      h("label", { class: "check" }, srcFile, t("docgen.source_file"))),
    rosterBox, fileBox));

  // ---- 第 3 步：检查并生成
  const checkBox = h("div");
  const fixedInputs = {};
  const pattern = h("input", { type: "text", value: settings.docgen_filename_pattern || "{学号}-{姓名}" });
  const toPdf = checkbox(t("docgen.to_pdf"));
  if (!pdf.converter) toPdf.input.disabled = true;
  const resultBox = h("div");
  root.append(card(stepTitle(3, "docgen.step3"),
    checkBox,
    h("div", { class: "row", style: "margin-top:12px" }, field(t("docgen.filename"), pattern, t("docgen.filename_hint"))),
    h("div", { style: "margin-top:12px" }, toPdf.el,
      h("div", { class: "muted small", style: "margin-left:24px" },
        pdf.converter ? t("docgen.pdf_with", { tool: { word: "Microsoft Word", wps: "WPS", libreoffice: "LibreOffice" }[pdf.converter] || pdf.converter }) : t("docgen.pdf_unavailable"))),
    h("div", { class: "row end", style: "margin-top:14px" }, h("button", { class: "btn btn-primary btn-big", onclick: generate }, t("docgen.generate"))),
    resultBox));

  function body() {
    const s = scope.value();
    return {
      template_id: template?.template_id,
      source: source.source,
      source_id: source.source_id,
      grade: s.grade,
      class_name: s.class_name,
      student_ids: ids.value.split(/[\s,，、;；]+/).map((x) => x.trim()).filter(Boolean),
    };
  }

  async function inspect() {
    clear(checkBox);
    if (!template || (source.source === "file" && !source.source_id)) return;
    let r;
    try { r = await api("/api/docgen/inspect", { method: "POST", body: body() }); }
    catch (e) { checkBox.append(h("div", { class: "alert danger" }, e.message)); return; }
    const rows = r.placeholders.map((p) => {
      const cls = { column: "ok", builtin: "info", missing: "warn" }[p.status];
      let value = "";
      if (p.status === "missing") {
        fixedInputs[p.name] = fixedInputs[p.name] || h("input", { type: "text" });
        value = fixedInputs[p.name];
      }
      return [`{{${p.name}}}`, h("span", { class: `tag ${cls}` }, t(`docgen.status.${p.status}`)), value];
    });
    checkBox.append(h("div", { class: "alert info" }, t("docgen.records", { count: r.record_count })),
      table([t("docgen.col_placeholder"), t("docgen.col_status"), t("docgen.col_value")], rows));
  }

  async function generate() {
    if (!template) { toast(t("docgen.step1"), "error"); return; }
    const fixed = Object.fromEntries(Object.entries(fixedInputs).map(([k, el]) => [k, el.value]));
    const r = await busy(api("/api/docgen/generate", {
      method: "POST", body: { ...body(), fixed_values: fixed, filename_pattern: pattern.value, to_pdf: toPdf.input.checked },
    }));
    if (!r) return;
    clear(resultBox).append(
      h("div", { class: "alert ok", style: "margin-top:14px" }, t("docgen.done", { count: r.count }),
        r.pdf_count ? " " + t("docgen.pdf_done", { count: r.pdf_count }) : ""),
      r.pdf_error ? h("div", { class: "alert warn" }, r.pdf_error) : null,
      outputActions(r.output));
    toast(t("docgen.done", { count: r.count }), "ok");
  }
}

function showHelp() {
  modal({ title: t("docgen.help_title"), body: h("pre", { class: "help" }, t("docgen.help_body")) });
}
