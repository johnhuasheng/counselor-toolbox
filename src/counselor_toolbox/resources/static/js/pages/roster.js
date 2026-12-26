// 学生名单：导入、搜索、按班级浏览、增删改、导出（可脱敏）、清空。
import {
  api, busy, card, checkbox, clear, confirmDialog, dropzone, field, h, modal, outputActions,
  pageHeader, scopeSelector, showError, state, t, table, toast,
} from "../core.js";

const PAGE_SIZE = 50;
let view = { q: "", grade: "", class_name: "", page: 1 };
let fields = [];

export async function render(root) {
  view = { q: "", grade: "", class_name: "", page: 1 };
  fields = await api("/api/roster/fields");
  root.append(pageHeader("roster.title", "roster.desc"));

  const toolbar = h("div", { class: "row", style: "margin-bottom:14px" },
    h("button", { class: "btn btn-primary", onclick: () => importDialog(refresh) }, "📥 " + t("roster.import")),
    h("button", { class: "btn", onclick: () => editDialog(null, refresh) }, "➕ " + t("roster.add")),
    h("button", { class: "btn", onclick: exportDialog }, "📤 " + t("roster.export")),
    h("div", { class: "spacer" }),
    h("button", { class: "btn btn-danger", onclick: () => clearDialog(refresh) }, t("roster.clear")));
  const search = h("input", { type: "search", placeholder: t("roster.search_placeholder") });
  let timer = null;
  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { view.q = search.value; view.page = 1; loadList(); }, 250);
  });
  const groupsBox = h("div", { class: "group-list" });
  const listBox = h("div");
  root.append(toolbar, card(null, search, h("div", { style: "height:12px" }), groupsBox, h("div", { style: "height:12px" }), listBox));

  async function loadGroups() {
    state.groups = await api("/api/roster/groups");
    clear(groupsBox);
    if (!state.groups.length) return;
    const chip = (label, grade, cls) => h("span", {
      class: `group-chip ${view.grade === grade && view.class_name === cls ? "active" : ""}`,
      onclick: () => { view.grade = grade; view.class_name = cls; view.page = 1; loadGroups(); loadList(); },
    }, label);
    groupsBox.append(chip(t("common.all"), "", ""));
    for (const g of state.groups) {
      for (const c of g.classes) groupsBox.append(chip(`${g.grade} ${c.class_name || "-"}（${c.count}）`, g.grade, c.class_name));
    }
  }

  async function loadList() {
    let data;
    try {
      data = await api(`/api/roster?${new URLSearchParams({ ...view, page_size: PAGE_SIZE })}`);
    } catch (e) { showError(e); return; }
    clear(listBox);
    if (data.total === 0) {
      listBox.append(h("p", { class: "muted" }, view.q || view.grade || view.class_name ? t("roster.no_result") : t("roster.empty")));
      return;
    }
    const keys = ["student_id", "name", "gender", "grade", "class_name", "major", "dormitory", "phone", "father_phone", "mother_phone", "id_number"];
    const labels = Object.fromEntries(fields.map((f) => [f.key, f.label]));
    listBox.append(h("div", { class: "muted small", style: "margin-bottom:8px" }, t("roster.total", { count: data.total })));
    listBox.append(table(
      ["", ...keys.map((k) => labels[k] || k)],
      data.items.map((s) => [h("span", { class: "row", style: "flex-wrap:nowrap;gap:4px" },
        h("button", { class: "btn btn-small", onclick: () => editDialog(s.student_id, refresh) }, t("common.edit")),
        h("button", { class: "btn btn-small btn-danger", onclick: () => removeStudent(s) }, t("common.delete"))), ...keys.map((k) => s[k])]),
    ));
    const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
    if (pages > 1) {
      listBox.append(h("div", { class: "pager" },
        h("button", { class: "btn btn-small", disabled: view.page <= 1, onclick: () => { view.page--; loadList(); } }, t("common.prev_page")),
        t("common.page", { page: view.page, pages, total: data.total }),
        h("button", { class: "btn btn-small", disabled: view.page >= pages, onclick: () => { view.page++; loadList(); } }, t("common.next_page"))));
    }
  }

  async function removeStudent(s) {
    if (!(await confirmDialog(t("roster.delete_confirm", { name: s.name, id: s.student_id }), { danger: true, okLabel: t("common.delete") }))) return;
    const r = await busy(api("/api/roster/delete", { method: "POST", body: { student_ids: [s.student_id] } }));
    if (r) { toast(t("roster.deleted"), "ok"); refresh(); }
  }

  async function refresh() { await loadGroups(); await loadList(); }
  await refresh();
}

async function importDialog(onDone) {
  const body = h("div");
  let preview = null;
  const mappingBox = h("div");
  const replace = checkbox(t("roster.replace_all"));
  body.append(h("p", {}, t("roster.import_step1")),
    dropzone({
      accept: ".xlsx,.xls,.xlsm,.csv",
      onFiles: async ([file]) => {
        const form = new FormData();
        form.append("file", file);
        preview = await busy(api("/api/roster/preview", { form }));
        if (preview) showMapping();
      },
    }),
    mappingBox);

  function showMapping() {
    clear(mappingBox);
    if (preview.sheet_notice) mappingBox.append(h("div", { class: "alert info" }, preview.sheet_notice));
    const options = [
      ...preview.fields.map((f) => [f.key, f.label]),
      ["__extra__", t("roster.as_extra")],
      ["", t("roster.ignore")],
    ];
    const selects = {};
    const rows = preview.headers.map((col, i) => {
      const sel = h("select", {}, options.map(([v, l]) => h("option", { value: v }, l)));
      sel.value = preview.mapping[col] ?? "__extra__";
      selects[col] = sel;
      const sample = preview.preview.map((r) => r[i]).filter(Boolean).slice(0, 2).join("，");
      return [col, sel, h("span", { class: "muted small" }, sample)];
    });
    mappingBox.append(
      h("div", { class: "alert ok" }, t("roster.header_found", { row: preview.header_row, count: preview.row_count })),
      h("p", {}, t("roster.import_step2")),
      table([t("roster.column_in_file"), t("roster.maps_to"), t("roster.sample")], rows),
      h("div", { style: "height:10px" }),
      preview.existing_count > 0 ? replace.el : null);
    mappingBox.selects = selects;
  }

  await modal({
    title: t("roster.import_title"), wide: true, body,
    actions: [
      { label: t("common.cancel"), value: null },
      {
        label: t("roster.import_btn"), primary: true,
        onClick: async () => {
          if (!preview) { toast(t("roster.import_step1"), "error"); return false; }
          const mapping = Object.fromEntries(Object.entries(mappingBox.selects).map(([k, s]) => [k, s.value]));
          if (!Object.values(mapping).includes("student_id")) { toast(t("roster.mapping_required"), "error"); return false; }
          const r = await busy(api("/api/roster/import", {
            method: "POST", body: { job_id: preview.job_id, mapping, replace_all: replace.input.checked },
          }));
          if (!r) return false;
          let msg = t("roster.import_done", { added: r.added, updated: r.updated });
          if (r.skipped_no_id) msg += " " + t("roster.import_skipped", { count: r.skipped_no_id });
          if (r.duplicate_ids.length) msg += " " + t("roster.import_dups", { count: r.duplicate_ids.length });
          toast(msg, "ok");
          onDone();
          return true;
        },
      },
    ],
  });
}

async function editDialog(studentId, onDone) {
  let s = { student_id: "", name: "", gender: "", grade: "", class_name: "", major: "", dormitory: "", phone: "", father_phone: "", mother_phone: "", id_number: "", notes: "", extra: {} };
  if (studentId) {
    const r = await busy(api(`/api/roster/student/${encodeURIComponent(studentId)}`));
    if (!r) return;
    s = r;
  }
  const inputs = {};
  const grid = h("div", { class: "grid grid-2" });
  for (const f of fields) {
    if (f.key === "notes") continue;
    inputs[f.key] = h("input", { type: "text", value: s[f.key] || "" });
    grid.append(field(f.label, inputs[f.key]));
  }
  inputs.notes = h("textarea", {}, s.notes || "");
  const extra = h("textarea", {}, Object.entries(s.extra || {}).map(([k, v]) => `${k}：${v}`).join("\n"));
  const body = h("div", {}, grid, h("div", { style: "height:12px" }),
    field(fields.find((f) => f.key === "notes")?.label || "notes", inputs.notes),
    h("div", { style: "height:12px" }),
    field(t("roster.extra"), extra, t("roster.extra_hint")));
  await modal({
    title: t(studentId ? "roster.edit_title" : "roster.add_title"), wide: true, body,
    actions: [
      { label: t("common.cancel"), value: null },
      {
        label: t("common.save"), primary: true,
        onClick: async () => {
          const payload = Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value.trim()]));
          payload.extra = {};
          for (const line of extra.value.split("\n")) {
            const m = line.match(/^\s*([^:：]+)[:：]\s*(.*)$/);
            if (m && m[1].trim()) payload.extra[m[1].trim()] = m[2].trim();
          }
          const r = await busy(studentId
            ? api(`/api/roster/student/${encodeURIComponent(studentId)}`, { method: "PUT", body: payload })
            : api("/api/roster/student", { method: "POST", body: payload }));
          if (!r) return false;
          toast(t("common.saved"), "ok");
          onDone();
          return true;
        },
      },
    ],
  });
}

async function exportDialog() {
  const settings = await api("/api/settings");
  const mask = checkbox(t("roster.export_mask"), settings.export_mask_default !== false);
  const maskNames = checkbox(t("roster.export_mask_names"));
  const result = h("div");
  const scope = await scopeSelector();
  await modal({
    title: t("roster.export_title"),
    body: h("div", {}, scope.el, h("div", { style: "height:10px" }), mask.el, maskNames.el, result),
    actions: [
      { label: t("common.close"), value: null },
      {
        label: t("roster.export"), primary: true,
        onClick: async () => {
          const r = await busy(api("/api/roster/export", {
            method: "POST", body: { ...scope.value(), mask: mask.input.checked, mask_names: maskNames.input.checked },
          }));
          if (r) { clear(result).append(outputActions(r)); toast(t("roster.export_done"), "ok"); }
          return false;
        },
      },
    ],
  });
}

async function clearDialog(onDone) {
  const info = await api("/api/system/info");
  if (!info.student_count) { toast(t("roster.empty")); return; }
  const input = h("input", { type: "text" });
  await modal({
    title: t("roster.clear_title"),
    body: h("div", {}, h("p", {}, t("roster.clear_hint", { count: info.student_count })), input),
    actions: [
      { label: t("common.cancel"), value: null },
      {
        label: t("roster.clear"), danger: true,
        onClick: async () => {
          const r = await busy(api("/api/roster/clear", { method: "POST", body: { confirm: input.value } }));
          if (!r) return false;
          toast(t("roster.cleared"), "ok");
          onDone();
          return true;
        },
      },
    ],
  });
}
