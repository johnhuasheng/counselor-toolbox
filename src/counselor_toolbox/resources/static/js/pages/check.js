// 提交核对与催交：对照名单 → 未交名单 → 可复制的提醒文字。
import {
  api, busy, card, checkbox, clear, copyText, dropzone, field, h, outputActions, pageHeader, scopeSelector,
  state, t, table,
} from "../core.js";

export async function render(root) {
  root.append(pageHeader("check.title", "check.desc"));
  const info = await api("/api/system/info");
  if (!info.student_count) {
    root.append(h("div", { class: "alert warn" }, t("errors.check_roster_empty"), " ", h("a", { href: "#/roster" }, t("home.import_now"))));
    return;
  }
  let files = [];
  const useMerged = checkbox(t("check.use_merged"), !!state.mergedId);
  const scope = await scopeSelector();
  const task = h("input", { type: "text", placeholder: t("check.task_placeholder") });
  const deadline = h("input", { type: "text", placeholder: t("check.deadline_placeholder") });
  const result = h("div");
  root.append(card(null,
    h("h3", { style: "margin-top:0" }, t("check.source")),
    state.mergedId ? useMerged.el : null,
    h("div", { style: "height:8px" }),
    dropzone({ multiple: true, accept: ".xlsx,.xls,.xlsm,.csv", label: t("check.upload"), onFiles: (l) => { files = l; } }),
    h("div", { style: "height:14px" }),
    scope.el,
    h("div", { class: "row", style: "margin-top:12px" }, field(t("check.task"), task), field(t("check.deadline"), deadline)),
    h("div", { class: "row end", style: "margin-top:14px" }, h("button", { class: "btn btn-primary btn-big", onclick: run }, t("check.run")))));
  root.append(result);

  async function run() {
    const form = new FormData();
    if (state.mergedId && useMerged.input.checked) form.append("merged_id", state.mergedId);
    for (const f of files) form.append("files", f);
    const s = scope.value();
    form.append("grade", s.grade);
    form.append("class_name", s.class_name);
    form.append("task", task.value.trim());
    form.append("deadline", deadline.value.trim());
    const r = await busy(api("/api/check/run", { form }));
    if (r) show(r);
  }

  function show(r) {
    clear(result);
    const box = h("textarea", { class: "reminder-box" });
    box.value = r.reminder;
    const style = h("select", {},
      ["by_class", "at", "plain"].map((x) => h("option", { value: x }, t(`check.style.${x}`))));
    style.value = r.style;
    style.addEventListener("change", async () => {
      const x = await busy(api("/api/check/reminder", {
        method: "POST", body: { check_id: r.check_id, style: style.value, task: task.value.trim(), deadline: deadline.value.trim() },
      }));
      if (x) box.value = x.reminder;
    });
    const exportBox = h("div");
    const studentRows = (list) => list.map((s) => [s.student_id, s.name, s.grade, s.class_name]);
    const headers = [t("field.student_id"), t("field.name"), t("field.grade"), t("field.class_name")];
    result.append(card(null,
      h("div", { class: "stats" },
        h("div", { class: "stat" }, h("div", { class: "num" }, r.expected), h("div", { class: "lbl" }, t("check.expected"))),
        h("div", { class: "stat ok" }, h("div", { class: "num" }, r.submitted.length), h("div", { class: "lbl" }, t("check.submitted"))),
        h("div", { class: "stat danger" }, h("div", { class: "num" }, r.missing.length), h("div", { class: "lbl" }, t("check.missing")))),
      h("div", { class: "muted" }, t("check.summary", { expected: r.expected, submitted: r.submitted.length, missing: r.missing.length })),
      r.matched_by === "name" ? h("div", { class: "alert warn" }, t("check.matched_by_name")) : null,
      r.missing.length === 0 ? h("div", { class: "alert ok" }, "🎉 " + t("check.all_done")) : null,
      h("h3", {}, t("check.reminder")),
      box,
      h("div", { class: "row", style: "margin-top:8px" },
        h("button", { class: "btn btn-primary", onclick: () => copyText(box.value) }, "📋 " + t("common.copy")),
        field(t("check.style"), style),
        h("div", { class: "spacer" }),
        h("button", {
          class: "btn",
          onclick: async () => {
            const x = await busy(api("/api/check/export", { method: "POST", body: { check_id: r.check_id } }));
            if (x) clear(exportBox).append(outputActions(x));
          },
        }, "📤 " + t("check.export"))),
      exportBox,
      r.missing.length ? [h("h3", {}, `${t("check.missing")}（${r.missing.length}）`), table(headers, studentRows(r.missing))] : null,
      r.unknown.length ? [
        h("h3", {}, t("check.unknown", { count: r.unknown.length })),
        h("p", { class: "muted small" }, t("check.unknown_hint")),
        table([t("field.student_id"), t("field.name"), t("check.col_source"), ""],
          r.unknown.map((u) => [u.student_id, u.name, u.source, u.hint_student_id ? t("check.hint_id", { id: u.hint_student_id }) : ""])),
      ] : null,
      r.ambiguous.length ? [
        h("h3", {}, t("check.ambiguous", { count: r.ambiguous.length })),
        table([t("field.name"), t("check.col_source")], r.ambiguous.map((u) => [u.name, u.source])),
      ] : null));
    result.scrollIntoView({ behavior: "smooth" });
  }
}
