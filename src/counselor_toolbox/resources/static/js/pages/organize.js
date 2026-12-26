// 文件批量整理：选择文件夹 → 预览（识别、新文件名、缺交）→ 确认后复制到新文件夹。
import {
  api, busy, card, checkbox, clear, copyText, field, folderInput, h, openFolder, pageHeader, scopeSelector,
  t, table, toast,
} from "../core.js";

export async function render(root) {
  root.append(pageHeader("organize.title", "organize.desc"));
  const info = await api("/api/system/info");
  if (!info.student_count) {
    root.append(h("div", { class: "alert warn" }, t("errors.check_roster_empty"), " ", h("a", { href: "#/roster" }, t("home.import_now"))));
    return;
  }
  const settings = await api("/api/settings");
  const source = folderInput(t("organize.source_placeholder"));
  const target = folderInput(t("organize.target_placeholder"));
  const material = h("input", { type: "text", placeholder: t("organize.material_placeholder") });
  const pattern = h("input", { type: "text", value: settings.rename_pattern || "{学号}-{姓名}-{材料名}" });
  const archive = h("select", {}, ["none", "student", "class"].map((x) => h("option", { value: x }, t(`organize.archive.${x}`))));
  const recursive = checkbox(t("organize.recursive"));
  const scope = await scopeSelector();
  const result = h("div");
  root.append(card(null,
    field(t("organize.source"), source.el),
    h("div", { style: "height:12px" }),
    h("div", { class: "row" }, field(t("organize.material"), material), field(t("organize.pattern"), pattern, t("organize.pattern_hint"))),
    h("div", { class: "row", style: "margin-top:12px" }, field(t("organize.archive"), archive), scope.el),
    h("div", { style: "margin-top:10px" }, recursive.el),
    h("div", { style: "height:12px" }),
    field(t("organize.target"), target.el),
    h("div", { class: "row end", style: "margin-top:14px" }, h("button", { class: "btn btn-primary btn-big", onclick: preview }, "🔍 " + t("organize.preview")))));
  root.append(result);

  async function preview() {
    const s = scope.value();
    const r = await busy(api("/api/organize/preview", {
      method: "POST",
      body: {
        source_dir: source.input.value, target_dir: target.input.value, pattern: pattern.value,
        material: material.value, archive_mode: archive.value, recursive: recursive.input.checked, ...s,
      },
    }));
    if (r) show(r);
  }

  function show(r) {
    clear(result);
    const c = r.counts;
    const statusTag = { matched: "ok", ambiguous: "warn", unmatched: "danger" };
    const rows = r.files.map((f) => [
      f.source,
      h("span", { class: `tag ${statusTag[f.status]}` }, t(`organize.status.${f.status}`)),
      f.status === "matched" ? `${f.student_id} ${f.name}` : f.candidates.join(" / "),
      f.target,
    ]);
    const box = h("textarea", { class: "reminder-box" });
    box.value = r.reminder;
    const done = h("div");
    result.append(card(null,
      h("div", { class: "stats" },
        h("div", { class: "stat ok" }, h("div", { class: "num" }, c.matched), h("div", { class: "lbl" }, t("organize.status.matched"))),
        h("div", { class: "stat" }, h("div", { class: "num" }, c.ambiguous), h("div", { class: "lbl" }, t("organize.status.ambiguous"))),
        h("div", { class: "stat danger" }, h("div", { class: "num" }, c.unmatched), h("div", { class: "lbl" }, t("organize.status.unmatched")))),
      h("div", { class: "muted" }, t("organize.counts", c), "；", t("organize.students", { found: c.students_found, missing: c.students_missing })),
      c.unmatched + c.ambiguous ? h("div", { class: "alert warn" }, t("organize.unmatched_note")) : null,
      r.target_exists ? h("div", { class: "alert warn" }, t("organize.target_exists")) : null,
      h("div", { class: "alert info" }, t("organize.will_save_to", { path: r.target_dir })),
      table([t("organize.col_source"), "", t("organize.col_student"), t("organize.col_target")], rows,
        { rowClass: (i) => (r.files[i].status === "matched" ? "" : "warn") }),
      h("div", { class: "row end", style: "margin-top:14px" },
        h("button", {
          class: "btn btn-primary btn-big",
          onclick: async (e) => {
            const x = await busy(api("/api/organize/execute", { method: "POST", body: { plan_id: r.plan_id } }));
            if (!x) return;
            e.target.disabled = true;
            clear(done).append(h("div", { class: "alert ok" }, t("organize.done", { count: x.copied, path: x.target_dir }),
              h("div", { style: "margin-top:8px" }, h("button", { class: "btn btn-small", onclick: () => openFolder(x.folder_token) }, "📁 " + t("common.open_folder")))));
            toast(t("organize.done", { count: x.copied, path: x.target_dir }), "ok");
          },
        }, "✅ " + t("organize.execute"))),
      done,
      r.missing.length ? [
        h("h3", {}, `${t("organize.missing")}（${r.missing.length}）`),
        box,
        h("div", { class: "row", style: "margin-top:8px" }, h("button", { class: "btn", onclick: () => copyText(box.value) }, "📋 " + t("common.copy"))),
      ] : null));
    result.scrollIntoView({ behavior: "smooth" });
  }
}
