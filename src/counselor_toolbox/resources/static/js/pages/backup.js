// 备份与迁移：用密码加密导出全部数据；在新电脑上用同一密码恢复。
import { api, busy, card, clear, confirmDialog, dropzone, field, h, outputActions, pageHeader, t, toast } from "../core.js";

export async function render(root) {
  root.append(pageHeader("backup.title", "backup.desc"));
  const info = await api("/api/system/info");

  const pw1 = h("input", { type: "password", autocomplete: "new-password" });
  const pw2 = h("input", { type: "password", autocomplete: "new-password" });
  const exportResult = h("div");
  root.append(card("💾 " + t("backup.export_title"),
    h("div", { class: "row" }, field(t("backup.password"), pw1), field(t("backup.password2"), pw2)),
    h("div", { class: "alert warn" }, t("backup.password_hint")),
    h("div", { class: "row end" }, h("button", {
      class: "btn btn-primary btn-big",
      onclick: async () => {
        if (pw1.value !== pw2.value) { toast(t("backup.password_mismatch"), "error"); return; }
        const r = await busy(api("/api/backup/export", { method: "POST", body: { password: pw1.value } }));
        if (r) { pw1.value = ""; pw2.value = ""; clear(exportResult).append(outputActions(r)); toast(t("backup.exported", { path: r.path }), "ok"); }
      },
    }, t("backup.export_btn"))),
    exportResult));

  let file = null;
  const pw = h("input", { type: "password", autocomplete: "off" });
  root.append(card("♻️ " + t("backup.import_title"),
    h("div", { class: "alert info" }, t("backup.import_hint")),
    dropzone({ accept: ".ctbak", label: t("backup.choose"), onFiles: ([f]) => { file = f; } }),
    h("div", { class: "row", style: "margin-top:12px" }, field(t("backup.import_password"), pw)),
    h("div", { class: "row end", style: "margin-top:12px" }, h("button", {
      class: "btn btn-danger btn-big",
      onclick: async () => {
        if (!file) { toast(t("backup.choose_hint"), "error"); return; }
        if (!(await confirmDialog(t("backup.import_confirm"), { danger: true, okLabel: t("backup.import_btn") }))) return;
        const form = new FormData();
        form.append("file", file);
        form.append("password", pw.value);
        const r = await busy(api("/api/backup/import", { form }));
        if (r) { pw.value = ""; toast(t("backup.imported", r), "ok"); setTimeout(() => location.reload(), 1500); }
      },
    }, t("backup.import_btn")))));

  root.append(card(t("backup.data_dir"),
    h("p", {}, h("code", {}, info.data_dir)),
    h("button", { class: "btn", onclick: () => api("/api/system/open-data-folder", { method: "POST" }) }, "📁 " + t("backup.open_data_dir"))));
}
