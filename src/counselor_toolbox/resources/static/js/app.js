// 应用入口：加载词条、导航、路由、截止提醒横幅。
import { api, applyI18n, clear, confirmDialog, h, setMessages, showError, state, t } from "./core.js";
import * as home from "./pages/home.js";
import * as roster from "./pages/roster.js";
import * as merge from "./pages/merge.js";
import * as check from "./pages/check.js";
import * as docgen from "./pages/docgen.js";
import * as organize from "./pages/organize.js";
import * as tasks from "./pages/tasks.js";
import * as scoring from "./pages/scoring.js";
import * as records from "./pages/records.js";
import * as backup from "./pages/backup.js";
import * as settings from "./pages/settings.js";

export const PAGES = [
  { id: "home", icon: "🏠", nav: "nav.home", mod: home },
  { id: "roster", icon: "👥", nav: "nav.roster", mod: roster },
  { sep: true },
  { id: "merge", icon: "🧩", nav: "nav.merge", mod: merge },
  { id: "check", icon: "✅", nav: "nav.check", mod: check },
  { id: "docgen", icon: "📄", nav: "nav.docgen", mod: docgen },
  { id: "organize", icon: "🗂️", nav: "nav.organize", mod: organize },
  { id: "tasks", icon: "⏰", nav: "nav.tasks", mod: tasks },
  { sep: true },
  { id: "scoring", icon: "🏆", nav: "nav.scoring", mod: scoring },
  { id: "records", icon: "📝", nav: "nav.records", mod: records },
  { id: "backup", icon: "💾", nav: "nav.backup", mod: backup },
  { id: "settings", icon: "⚙️", nav: "nav.settings", mod: settings },
];

function renderNav() {
  const nav = clear(document.getElementById("nav"));
  for (const p of PAGES) {
    if (p.sep) { nav.append(h("div", { class: "nav-sep" })); continue; }
    nav.append(h("a", { href: `#/${p.id}`, "data-page": p.id }, h("span", { class: "nav-icon" }, p.icon), t(p.nav)));
  }
}

async function route() {
  const id = (location.hash.replace(/^#\/?/, "").split("?")[0]) || "home";
  const page = PAGES.find((p) => p.id === id) || PAGES[0];
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === page.id));
  const container = clear(document.getElementById("page"));
  document.title = `${t(page.nav)} - ${t("app.title")}`;
  try {
    await page.mod.render(container);
  } catch (e) {
    showError(e);
  }
  window.scrollTo(0, 0);
}

export async function refreshBanner() {
  const banner = document.getElementById("banner");
  try {
    const data = await api("/api/tasks");
    const s = data.summary;
    clear(banner);
    if (s.overdue > 0) {
      banner.className = "banner";
      banner.append(`⚠️ ${t("banner.overdue", { count: s.overdue })}`);
    } else if (s.urgent > 0) {
      banner.className = "banner warn";
      banner.append(`⏰ ${t("banner.urgent", { count: s.urgent })}`);
    } else {
      banner.className = "banner hidden";
      return;
    }
    banner.append(h("a", { href: "#/tasks" }, t("banner.view")));
  } catch (e) {
    banner.className = "banner hidden";
  }
}

async function loadLanguage(lang) {
  setMessages(await api(`/api/i18n/${lang}`));
  state.lang = lang;
  document.documentElement.lang = lang;
  applyI18n();
  renderNav();
}

async function init() {
  try {
    state.info = await api("/api/system/info");
  } catch (e) {
    document.getElementById("page").textContent = e.message;
    return;
  }
  await loadLanguage(state.info.language);
  const select = document.getElementById("lang-select");
  select.value = state.lang;
  select.addEventListener("change", async () => {
    try {
      await api("/api/settings", { method: "PUT", body: { language: select.value } });
      await loadLanguage(select.value);
      route();
      refreshBanner();
    } catch (e) { showError(e); }
  });
  document.getElementById("exit-btn").addEventListener("click", async () => {
    if (!(await confirmDialog(t("app.exit_confirm")))) return;
    try { await api("/api/system/shutdown", { method: "POST" }); } catch (e) { /* 服务已停止 */ }
    document.body.innerHTML = `<div style="padding:60px;font-size:18px;line-height:1.8">✅ ${t("app.exited")}</div>`;
  });
  window.addEventListener("hashchange", route);
  await route();
  refreshBanner();
  setInterval(refreshBanner, 60_000);
}

init();
