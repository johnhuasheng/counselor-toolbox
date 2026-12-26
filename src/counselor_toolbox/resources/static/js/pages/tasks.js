// 截止日期看板：按紧急程度排列，可新增、编辑、完成、删除。
import { api, busy, card, checkbox, clear, confirmDialog, field, h, modal, nowLocalInput, pageHeader, t, toast } from "../core.js";

function humanTime(hours) {
  const abs = Math.abs(hours);
  if (abs >= 48) return t("tasks.time.days", { n: Math.floor(abs / 24) });
  if (abs >= 1) return t("tasks.time.hours", { n: Math.floor(abs) });
  return t("tasks.time.minutes", { n: Math.max(1, Math.round(abs * 60)) });
}

/** 单个任务条目（首页也复用）。onChange 为 null 时只读。 */
export function taskItem(task, onChange) {
  const left = task.done ? "" : task.hours_left < 0
    ? t("tasks.left.overdue", { time: humanTime(task.hours_left) })
    : t("tasks.left.remaining", { time: humanTime(task.hours_left) });
  const levelTag = { overdue: "danger", urgent: "danger", soon: "warn", upcoming: "warn", later: "ok", done: "" }[task.level];
  return h("div", { class: `task ${task.level}` },
    h("div", { class: "task-main" },
      h("div", { class: "task-title" }, task.title),
      h("div", { class: "task-meta" }, `📅 ${task.due_at}  `, h("span", { class: `tag ${levelTag}` }, t(`tasks.level.${task.level}`)), left ? `  ${left}` : ""),
      task.description ? h("div", { class: "task-meta" }, task.description) : null),
    onChange ? h("div", { class: "row", style: "flex-wrap:nowrap;gap:6px" },
      h("button", {
        class: "btn btn-small",
        onclick: async () => { if (await busy(api(`/api/tasks/${task.id}/done`, { method: "POST", body: { done: !task.done } }))) onChange(); },
      }, task.done ? t("tasks.mark_undone") : "✔ " + t("tasks.mark_done")),
      h("button", { class: "btn btn-small", onclick: () => editTask(task, onChange) }, t("common.edit")),
      h("button", {
        class: "btn btn-small btn-danger",
        onclick: async () => {
          if (!(await confirmDialog(t("tasks.delete_confirm", { title: task.title }), { danger: true, okLabel: t("common.delete") }))) return;
          if (await busy(api(`/api/tasks/${task.id}`, { method: "DELETE" }))) onChange();
        },
      }, t("common.delete"))) : null);
}

async function editTask(task, onDone) {
  const title = h("input", { type: "text", value: task?.title || "", placeholder: t("tasks.name_placeholder") });
  const due = h("input", { type: "datetime-local", value: task ? task.due_at.replace(" ", "T") : nowLocalInput(3) });
  const note = h("textarea", {}, task?.description || "");
  await modal({
    title: t(task ? "tasks.edit" : "tasks.add"),
    body: h("div", { class: "grid" }, field(t("tasks.name"), title), field(t("tasks.due"), due), field(t("tasks.note"), note)),
    actions: [
      { label: t("common.cancel"), value: null },
      {
        label: t("common.save"), primary: true,
        onClick: async () => {
          const body = { title: title.value, due_at: due.value.replace("T", " "), description: note.value };
          const r = await busy(task ? api(`/api/tasks/${task.id}`, { method: "PUT", body }) : api("/api/tasks", { method: "POST", body }));
          if (!r) return false;
          toast(t("common.saved"), "ok");
          onDone();
          return true;
        },
      },
    ],
  });
}

export async function render(root) {
  root.append(pageHeader("tasks.title", "tasks.desc"));
  const showDone = checkbox(t("tasks.show_done"));
  const list = h("div");
  root.append(h("div", { class: "row", style: "margin-bottom:14px" },
    h("button", { class: "btn btn-primary", onclick: () => editTask(null, load) }, "➕ " + t("tasks.add")),
    h("div", { class: "spacer" }), showDone.el));
  root.append(card(null, list));
  showDone.input.addEventListener("change", load);

  async function load() {
    const data = await api("/api/tasks");
    const { refreshBanner } = await import("../app.js");
    refreshBanner();
    clear(list);
    const tasks = data.tasks.filter((x) => showDone.input.checked || !x.done);
    if (!tasks.length) { list.append(h("p", { class: "muted" }, t("tasks.empty"))); return; }
    for (const task of tasks) list.append(taskItem(task, load));
  }
  await load();
}
