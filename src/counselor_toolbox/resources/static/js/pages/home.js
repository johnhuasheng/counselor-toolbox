// 首页：问候、名单状态、近期截止、功能入口。
import { api, busy, card, h, state, t, toast } from "../core.js";
import { shortcutHint } from "./shortcut.js";
import { taskItem } from "./tasks.js";

const FEATURES = [
  ["roster", "👥", "nav.roster", "home.card.roster"],
  ["merge", "🧩", "nav.merge", "home.card.merge"],
  ["check", "✅", "nav.check", "home.card.check"],
  ["docgen", "📄", "nav.docgen", "home.card.docgen"],
  ["organize", "🗂️", "nav.organize", "home.card.organize"],
  ["tasks", "⏰", "nav.tasks", "home.card.tasks"],
  ["scoring", "🏆", "nav.scoring", "home.card.scoring"],
  ["records", "📝", "nav.records", "home.card.records"],
  ["backup", "💾", "nav.backup", "home.card.backup"],
];

export async function render(root) {
  const info = await api("/api/system/info");
  state.info = info;
  root.append(h("div", { class: "page-header" }, h("h1", {}, t("home.welcome")), h("p", {}, t("home.intro"))));

  if (info.student_count === 0) {
    root.append(h("div", { class: "alert info" },
      h("div", {}, "👋 " + t("home.empty_roster")),
      h("div", { class: "row", style: "margin-top:10px" },
        h("a", { class: "btn btn-primary", href: "#/roster" }, t("home.import_now")),
        h("button", {
          class: "btn",
          onclick: async () => {
            const r = await busy(api("/api/system/load-demo", { method: "POST" }));
            if (r) { toast(t("home.demo_loaded", { count: r.added }), "ok"); location.hash = "#/roster"; }
          },
        }, t("home.try_demo")))));
  } else {
    root.append(h("p", { class: "muted" }, "👥 " + t("home.students", { count: info.student_count })));
    // 已经开始使用（名单不为空）后，再提示创建快捷方式，避免第一次打开时信息太多
    const hint = await shortcutHint();
    if (hint) root.append(hint);
  }

  const data = await api("/api/tasks");
  const pending = data.tasks.filter((x) => !x.done).slice(0, 5);
  root.append(card(
    h("span", {}, "⏰ " + t("home.upcoming"), " ", h("a", { href: "#/tasks", class: "small", style: "font-weight:normal" }, t("home.all_tasks"))),
    pending.length ? pending.map((task) => taskItem(task, null)) : h("p", { class: "muted" }, t("home.no_tasks")),
  ));

  root.append(h("div", { class: "grid grid-3" }, FEATURES.map(([id, icon, title, desc]) =>
    h("a", { class: "card feature-card", href: `#/${id}` },
      h("div", { class: "fc-icon" }, icon),
      h("div", { class: "fc-title" }, t(title)),
      h("div", { class: "fc-desc" }, t(desc))))));
}
