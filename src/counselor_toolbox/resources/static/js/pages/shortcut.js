// 快捷启动：创建桌面 / 菜单快捷方式（带图标），Windows 上可设置 Ctrl+Alt+字母 快捷键。
// 设置页显示完整卡片；首页在还没有快捷方式时显示一次性提示。
import { api, busy, card, checkbox, confirmDialog, field, h, t, toast } from "../core.js";

const keysLabel = (key) => `Ctrl + Alt + ${key}`;

function statusText(st) {
  const where = Object.entries(st.exists || {}).filter(([, v]) => v)
    .map(([k]) => (k === "desktop" ? t("shortcut.desktop") : t(`shortcut.menu_${st.platform}`)));
  if (!where.length) return t("shortcut.status_none");
  let text = t("shortcut.status_exists", { where: where.join("、") });
  if (st.hotkey) text += "；" + t("shortcut.status_hotkey", { keys: keysLabel(st.hotkey) });
  return text;
}

async function createShortcuts(body) {
  const r = await busy(api("/api/system/shortcut", { method: "POST", body }));
  if (r) toast(body.hotkey && r.hotkey_supported ? t("shortcut.created_hotkey", { keys: keysLabel(body.hotkey) }) : t("shortcut.created"), "ok");
  return r;
}

export async function shortcutCard() {
  const box = h("div");
  const st = await api("/api/system/shortcut");
  if (!st.supported) return box;

  const draw = (s) => {
    box.replaceChildren();
    const anyExists = Object.values(s.exists || {}).some(Boolean);
    // 还没创建过：默认两处都勾选；已创建：反映现状
    const desktop = checkbox(t("shortcut.desktop"), anyExists ? !!s.exists.desktop : true);
    const menu = checkbox(t(`shortcut.menu_${s.platform}`), anyExists ? !!s.exists.menu : true);
    let hotkey = null;
    if (s.hotkey_supported) {
      hotkey = h("select", {},
        h("option", { value: "" }, t("shortcut.hotkey_none")),
        s.keys.map((k) => h("option", { value: k }, keysLabel(k))));
      hotkey.value = anyExists ? (s.hotkey || "") : s.default_hotkey;
    }
    box.append(card(t("shortcut.title"),
      h("p", {}, t("shortcut.intro"), s.hotkey_supported ? " " + t("shortcut.intro_hotkey") : ""),
      h("div", { class: "row", style: "align-items:flex-end;gap:24px" },
        field(t("shortcut.where"), h("div", { class: "row" }, desktop.el, menu.el)),
        hotkey ? field(t("shortcut.hotkey"), hotkey) : null),
      h("p", { class: "muted small", style: "margin-top:10px" }, "📌 " + statusText(s)),
      h("div", { class: "row", style: "margin-top:6px" },
        h("button", {
          class: "btn btn-primary",
          onclick: async () => {
            const r = await createShortcuts({ desktop: desktop.input.checked, menu: menu.input.checked, hotkey: hotkey ? hotkey.value || null : null });
            if (r) draw(r);
          },
        }, "🚀 " + t(anyExists ? "shortcut.recreate" : "shortcut.create")),
        anyExists ? h("button", {
          class: "btn",
          onclick: async () => {
            if (!(await confirmDialog(t("shortcut.remove_confirm"), { okLabel: t("shortcut.remove") }))) return;
            const r = await busy(api("/api/system/shortcut", { method: "DELETE" }));
            if (r) { toast(t("shortcut.removed", { count: r.removed }), "ok"); draw(r); }
          },
        }, t("shortcut.remove")) : null),
      h("p", { class: "muted small", style: "margin-top:10px" },
        t("shortcut.move_note"), " ",
        s.hotkey_supported ? t("shortcut.hotkey_note") : t(`shortcut.note_${s.platform === "darwin" ? "darwin" : "linux"}`))));
  };
  draw(st);
  return box;
}

// 首页提示：还没有快捷方式、且用户没有点过"不再提示"时显示
export async function shortcutHint() {
  const [st, settings] = await Promise.all([api("/api/system/shortcut"), api("/api/settings")]);
  if (!st.supported || settings.shortcut_hint_dismissed || Object.values(st.exists || {}).some(Boolean)) return null;
  const el = h("div", { class: "alert info" });
  const dismiss = async () => {
    await api("/api/settings", { method: "PUT", body: { shortcut_hint_dismissed: true } });
    el.remove();
  };
  el.append(
    h("div", {}, "💡 " + (st.hotkey_supported ? t("shortcut.hint", { keys: keysLabel(st.default_hotkey) }) : t("shortcut.hint_plain"))),
    h("div", { class: "row", style: "margin-top:10px" },
      h("button", {
        class: "btn btn-primary",
        onclick: async () => {
          if (await createShortcuts({ desktop: true, menu: true, hotkey: st.hotkey_supported ? st.default_hotkey : null })) el.remove();
        },
      }, "🚀 " + t("shortcut.hint_create")),
      h("a", { class: "btn", href: "#/settings" }, t("shortcut.hint_settings")),
      h("button", { class: "btn-link", onclick: dismiss }, t("shortcut.hint_dismiss"))));
  return el;
}
