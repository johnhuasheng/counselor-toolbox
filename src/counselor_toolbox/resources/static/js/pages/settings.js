// 设置：保存位置、提醒模板、命名规则、提醒阈值、列名别名、关于与隐私。
import { api, busy, card, checkbox, field, folderInput, h, pageHeader, t, toast } from "../core.js";
import { shortcutCard } from "./shortcut.js";

function aliasesToText(config) {
  return Object.values(config.groups || {})
    .map((g) => `${g.label}：${(g.aliases || []).filter((a) => a !== g.label).join("，")}`)
    .join("\n");
}

function textToAliases(text, original) {
  const byLabel = Object.fromEntries(Object.entries(original.groups || {}).map(([k, g]) => [g.label, k]));
  const groups = {};
  for (const line of text.split("\n")) {
    const m = line.match(/^\s*([^:：]+)[:：]\s*(.*)$/);
    if (!m) continue;
    const label = m[1].trim();
    const aliases = m[2].split(/[,，、;；]/).map((x) => x.trim()).filter(Boolean);
    const key = byLabel[label] || label;
    groups[key] = { label, aliases: [label, ...aliases.filter((a) => a !== label)] };
  }
  return { groups };
}

export async function render(root) {
  root.append(pageHeader("settings.title"));
  const s = await api("/api/settings");
  const info = await api("/api/system/info");

  const output = folderInput(t("settings.output_dir_hint", { path: s.effective_output_dir }));
  output.input.value = s.output_dir || "";
  const reminder = h("textarea", { class: "reminder-box", placeholder: s.default_reminder_template });
  reminder.value = s.reminder_template || "";
  const style = h("select", {}, ["by_class", "at", "plain"].map((x) => h("option", { value: x }, t(`check.style.${x}`))));
  style.value = s.reminder_style || "by_class";
  const rename = h("input", { type: "text", value: s.rename_pattern || "" });
  const docPattern = h("input", { type: "text", value: s.docgen_filename_pattern || "" });
  const num = (v) => h("input", { type: "number", min: "0", step: "1", value: v });
  const urgent = num(s.urgency?.urgent_hours ?? 24);
  const soon = num(s.urgency?.soon_days ?? 3);
  const upcoming = num(s.urgency?.upcoming_days ?? 7);
  const mask = checkbox(t("settings.export_mask_default"), s.export_mask_default !== false);
  const aliases = h("textarea", { style: "min-height:220px;font-size:13px" });
  aliases.value = aliasesToText(s.column_aliases);

  const save = async () => {
    const body = {
      output_dir: output.input.value.trim(),
      reminder_template: reminder.value.trim(),
      reminder_style: style.value,
      rename_pattern: rename.value.trim() || null,
      docgen_filename_pattern: docPattern.value.trim() || null,
      urgency: { urgent_hours: Number(urgent.value) || 24, soon_days: Number(soon.value) || 3, upcoming_days: Number(upcoming.value) || 7 },
      export_mask_default: mask.input.checked,
      column_aliases: textToAliases(aliases.value, s.column_aliases),
    };
    if (await busy(api("/api/settings", { method: "PUT", body }))) toast(t("settings.saved"), "ok");
  };

  root.append(
    await shortcutCard(),
    card(t("settings.general"),
      field(t("settings.output_dir"), output.el, t("settings.output_dir_hint", { path: s.effective_output_dir })),
      h("div", { style: "height:12px" }),
      field(t("settings.reminder"), reminder, t("settings.reminder_hint")),
      h("div", { class: "row", style: "margin-top:12px" },
        field(t("settings.reminder_style"), style),
        field(t("settings.rename_pattern"), rename, t("organize.pattern_hint")),
        field(t("settings.docgen_pattern"), docPattern)),
      h("div", { style: "margin-top:12px" }, mask.el)),
    card(t("settings.urgency"),
      h("div", { class: "row" }, field(t("settings.urgent_hours"), urgent), field(t("settings.soon_days"), soon), field(t("settings.upcoming_days"), upcoming))),
    card(t("settings.aliases"),
      h("p", { class: "muted small" }, t("settings.aliases_hint")),
      aliases,
      h("div", { class: "row", style: "margin-top:8px" },
        h("button", {
          class: "btn btn-small",
          onclick: async () => {
            const r = await busy(api("/api/settings/reset/column_aliases", { method: "POST" }));
            if (r) { aliases.value = aliasesToText(r.column_aliases); s.column_aliases = r.column_aliases; toast(t("settings.saved"), "ok"); }
          },
        }, t("settings.aliases_reset")))),
    h("div", { class: "row end", style: "margin-bottom:18px" }, h("button", { class: "btn btn-primary btn-big", onclick: save }, t("common.save"))),
    card(t("settings.about"),
      h("p", {}, t("settings.version", { version: info.version })),
      h("p", {}, t("backup.data_dir"), t("common.colon"), h("code", {}, info.data_dir), " ",
        h("button", { class: "btn btn-small", onclick: () => api("/api/system/open-data-folder", { method: "POST" }) }, "📁 " + t("backup.open_data_dir"))),
      h("div", { class: "alert info" }, "🔒 " + t("settings.privacy"))),
  );
}
