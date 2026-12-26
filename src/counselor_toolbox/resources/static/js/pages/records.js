// 学生记录：选择学生 → 时间线；新增/编辑/删除谈话、请假、考勤记录（加密存储）。
import { api, busy, card, clear, confirmDialog, field, h, modal, outputActions, pageHeader, t, toast } from "../core.js";

const KINDS = ["talk", "leave", "attendance", "other"];
const ICON = { talk: "💬", leave: "🏠", attendance: "🕘", other: "📌" };

function today() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
}

export async function render(root) {
  root.append(pageHeader("records.title", "records.desc"));
  const search = h("input", { type: "search", placeholder: t("records.search_student") });
  const suggestions = h("div", { class: "group-list", style: "margin-top:10px" });
  const timelineBox = h("div");
  root.append(card(t("records.select_student"), search, suggestions), timelineBox);

  let timer = null;
  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      clear(suggestions);
      const q = search.value.trim();
      if (!q) return;
      const r = await api(`/api/roster?${new URLSearchParams({ q, page_size: 12 })}`);
      for (const s of r.items) {
        suggestions.append(h("span", { class: "group-chip", onclick: () => showStudent(s.student_id) },
          `${s.student_id} ${s.name}（${s.class_name || "-"}）`));
      }
      if (!r.items.length) suggestions.append(h("span", { class: "muted" }, t("roster.no_result")));
    }, 250);
  });

  async function showRecent() {
    const list = await api("/api/records/recent");
    clear(timelineBox).append(card(t("records.recent"),
      list.length ? list.map((r) => h("div", { class: "task", style: "cursor:pointer", onclick: () => showStudent(r.student_id) },
        h("div", { class: "task-main" },
          h("div", { class: "task-title" }, `${ICON[r.kind]} ${r.student_name || r.student_id} · ${r.title || t(`records.kind.${r.kind}`)}`),
          h("div", { class: "task-meta" }, `${r.occurred_on} · ${t(`records.kind.${r.kind}`)} · ${r.class_name || ""}`))))
        : h("p", { class: "muted" }, t("records.no_recent"))));
  }

  async function showStudent(studentId, kind = "") {
    const data = await busy(api(`/api/records/student/${encodeURIComponent(studentId)}?${new URLSearchParams({ kind })}`));
    if (!data) return;
    const s = data.student;
    const filter = h("select", {}, h("option", { value: "" }, t("records.kind_all")), KINDS.map((k) => h("option", { value: k }, t(`records.kind.${k}`))));
    filter.value = kind;
    filter.addEventListener("change", () => showStudent(studentId, filter.value));
    const exportBox = h("div");
    clear(timelineBox).append(card(
      `${t("records.timeline", { name: s.name })}（${s.student_id} · ${s.class_name}）`,
      h("div", { class: "row", style: "margin-bottom:14px" },
        h("button", { class: "btn btn-primary", onclick: () => editRecord(null, s.student_id, () => showStudent(studentId, kind)) }, "➕ " + t("records.add")),
        h("label", { class: "row", style: "gap:6px" }, t("records.filter_kind"), filter),
        h("div", { class: "spacer" }),
        h("button", {
          class: "btn",
          onclick: async () => {
            const r = await busy(api(`/api/records/student/${encodeURIComponent(studentId)}/export`, { method: "POST" }));
            if (r) clear(exportBox).append(outputActions(r));
          },
        }, "📤 " + t("records.export"))),
      exportBox,
      data.records.length
        ? h("div", { class: "timeline" }, data.records.map((r) => h("div", { class: "tl-item" },
          h("div", { class: "tl-date" }, `${r.occurred_on}${r.end_on ? " ~ " + r.end_on : ""} · ${ICON[r.kind]} ${t(`records.kind.${r.kind}`)}`,
            " ", h("button", { class: "btn-link", onclick: () => editRecord(r, s.student_id, () => showStudent(studentId, kind)) }, t("common.edit")),
            h("button", {
              class: "btn-link", style: "color:var(--danger)",
              onclick: async () => {
                if (!(await confirmDialog(t("records.delete_confirm"), { danger: true, okLabel: t("common.delete") }))) return;
                if (await busy(api(`/api/records/${r.id}`, { method: "DELETE" }))) showStudent(studentId, kind);
              },
            }, t("common.delete"))),
          r.title ? h("div", { class: "tl-title" }, r.title) : null,
          h("div", { class: "tl-content" }, r.content))))
        : h("p", { class: "muted" }, t("records.empty"))));
  }

  await showRecent();
}

async function editRecord(record, studentId, onDone) {
  const kind = h("select", {}, KINDS.map((k) => h("option", { value: k }, t(`records.kind.${k}`))));
  kind.value = record?.kind || "talk";
  const date = h("input", { type: "date", value: record?.occurred_on || today() });
  const end = h("input", { type: "date", value: record?.end_on || "" });
  const title = h("input", { type: "text", value: record?.title || "" });
  const content = h("textarea", { style: "min-height:160px" }, record?.content || "");
  await modal({
    title: t(record ? "records.edit" : "records.add"), wide: true,
    body: h("div", { class: "grid" },
      h("div", { class: "row" }, field(t("records.kind"), kind), field(t("records.date"), date), field(t("records.end_date"), end)),
      field(t("records.record_title"), title), field(t("records.content"), content)),
    actions: [
      { label: t("common.cancel"), value: null },
      {
        label: t("common.save"), primary: true,
        onClick: async () => {
          const body = { student_id: studentId, kind: kind.value, occurred_on: date.value, end_on: end.value || null, title: title.value, content: content.value };
          const r = await busy(record ? api(`/api/records/${record.id}`, { method: "PUT", body }) : api("/api/records", { method: "POST", body }));
          if (!r) return false;
          toast(t("common.saved"), "ok");
          onDone();
          return true;
        },
      },
    ],
  });
}
