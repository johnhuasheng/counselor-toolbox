// 前端公共工具：翻译、接口调用、界面组件。全部原生 JS，不依赖任何外部库。

let messages = {};
export const state = { lang: "zh-CN", info: null, mergedId: null, groups: [] };

export function setMessages(m) { messages = m || {}; }

/** 翻译词条，支持 {name} 形式的参数。 */
export function t(key, params = {}) {
  let text = messages[key] ?? key;
  for (const [k, v] of Object.entries(params)) text = text.split(`{${k}}`).join(String(v));
  return text;
}

export function applyI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
}

/** 调用后端接口。出错时抛出带友好提示的 Error。 */
export async function api(path, { method = "GET", body = undefined, form = undefined } = {}) {
  const opts = { method, headers: {}, credentials: "same-origin" };
  if (form) {
    opts.body = form;
    if (method === "GET") opts.method = "POST";
  } else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
    if (method === "GET") opts.method = "POST";
  }
  let resp;
  try {
    resp = await fetch(path, opts);
  } catch (e) {
    throw new Error(t("app.exited"));
  }
  let data = null;
  try { data = await resp.json(); } catch (e) { data = null; }
  if (!resp.ok) {
    const msg = data?.error?.message || t("errors.unexpected");
    const err = new Error(msg);
    err.code = data?.error?.code;
    throw err;
  }
  return data;
}

/** 创建元素：h("div", {class: "x", onclick: fn}, "文字", childNode) */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

export function toast(msg, type = "") {
  const el = h("div", { class: `toast ${type}` }, msg);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), type === "error" ? 8000 : 4000);
}

export function showError(e) { toast(e?.message || String(e), "error"); }

/** 显示"正在处理"遮罩，执行异步任务。出错时自动提示并返回 null。 */
export async function busy(promise, text) {
  const el = document.getElementById("busy");
  document.getElementById("busy-text").textContent = text || t("common.processing");
  el.classList.remove("hidden");
  try { return await promise; }
  catch (e) { showError(e); return null; }
  finally { el.classList.add("hidden"); }
}

/** 弹窗。actions: [{label, primary, danger, onClick(close) → 返回 false 可阻止关闭}] */
export function modal({ title, body, actions = [], wide = false }) {
  return new Promise((resolve) => {
    const back = h("div", { class: "modal-back" });
    const close = (value) => { back.remove(); resolve(value); };
    const foot = h("div", { class: "modal-foot" });
    for (const a of actions) {
      foot.append(h("button", {
        class: `btn ${a.primary ? "btn-primary" : ""} ${a.danger ? "btn-danger" : ""}`,
        onclick: async () => {
          const r = a.onClick ? await a.onClick() : a.value;
          if (r !== false) close(r === undefined ? a.value : r);
        },
      }, a.label));
    }
    if (!actions.length) foot.append(h("button", { class: "btn", onclick: () => close(null) }, t("common.close")));
    back.append(h("div", { class: `modal ${wide ? "wide" : ""}` },
      h("div", { class: "modal-head" }, title || ""),
      h("div", { class: "modal-body" }, body),
      foot));
    back.addEventListener("mousedown", (e) => { if (e.target === back) close(null); });
    document.body.append(back);
    back.querySelector("input,select,textarea")?.focus();
  });
}

export function confirmDialog(message, { danger = false, okLabel } = {}) {
  return modal({
    title: t("common.confirm_title"),
    body: h("div", { style: "white-space:pre-wrap" }, message),
    actions: [
      { label: t("common.cancel"), value: false },
      { label: okLabel || t("common.ok"), primary: !danger, danger, value: true },
    ],
  });
}

/** 文件选择 + 拖放区域。 */
export function dropzone({ multiple = false, accept = "", onFiles, label }) {
  const input = h("input", { type: "file", class: "hidden", accept, multiple });
  const names = h("div", { class: "dz-files" });
  const zone = h("div", { class: "dropzone" },
    h("div", { class: "dz-icon" }, "📂"),
    h("div", {}, h("strong", {}, label || t(multiple ? "common.choose_files" : "common.choose_file"))),
    h("div", { class: "muted small" }, t("common.or_drop")),
    names, input);
  const handle = (files) => {
    const list = Array.from(files || []);
    if (!list.length) return;
    names.textContent = list.map((f) => f.name).join("、");
    onFiles(multiple ? list : [list[0]]);
  };
  zone.addEventListener("click", (e) => { if (e.target !== input) input.click(); });
  input.addEventListener("change", () => { handle(input.files); input.value = ""; });
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("drag"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("drag"));
  zone.addEventListener("drop", (e) => { e.preventDefault(); zone.classList.remove("drag"); handle(e.dataTransfer.files); });
  return zone;
}

export function table(headers, rows, { rowClass } = {}) {
  return h("div", { class: "table-wrap" },
    h("table", { class: "data" },
      h("thead", {}, h("tr", {}, headers.map((x) => h("th", {}, x)))),
      h("tbody", {}, rows.map((r, i) => h("tr", { class: rowClass ? rowClass(i) : "" },
        r.map((c) => (c instanceof Node ? h("td", {}, c) : h("td", {}, c ?? ""))))))));
}

export function pageHeader(titleKey, descKey) {
  return h("div", { class: "page-header" }, h("h1", {}, t(titleKey)), descKey ? h("p", {}, t(descKey)) : null);
}

export function card(title, ...children) {
  return h("div", { class: "card" }, title ? h("h2", {}, title) : null, ...children);
}

export function stepTitle(n, key) {
  return h("span", {}, h("span", { class: "step-badge" }, t("common.step", { n })), " ", t(key));
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast(t("common.copied"), "ok");
  } catch (e) {
    const ta = h("textarea", { style: "position:fixed;left:-9999px" });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    toast(ok ? t("common.copied") : t("common.copy_failed"), ok ? "ok" : "error");
  }
}

/** 导出结果：下载按钮 + 打开所在文件夹 + 保存路径。 */
export function outputActions(output) {
  if (!output) return null;
  return h("div", { class: "alert ok" },
    h("div", {}, t("common.saved_to", { path: output.path })),
    h("div", { class: "row", style: "margin-top:8px" },
      output.file_token ? h("a", { class: "btn btn-primary btn-small", href: `/api/files/${output.file_token}`, download: output.file_name }, "⬇ " + t("common.download")) : null,
      output.folder_token ? h("button", { class: "btn btn-small", onclick: () => openFolder(output.folder_token) }, "📁 " + t("common.open_folder")) : null));
}

export async function openFolder(token) {
  try { await api("/api/system/open-folder", { method: "POST", body: { token } }); }
  catch (e) { showError(e); }
}

/** 年级 / 班级选择器。onChange({grade, class_name}) */
export async function scopeSelector(onChange) {
  try { state.groups = await api("/api/roster/groups"); } catch (e) { state.groups = []; }
  const grade = h("select", {}, h("option", { value: "" }, t("common.all_grades")),
    state.groups.map((g) => h("option", { value: g.grade }, `${g.grade || "-"}（${g.count}）`)));
  const cls = h("select", {});
  const fillClasses = () => {
    clear(cls).append(h("option", { value: "" }, t("common.all_classes")));
    for (const g of state.groups) {
      if (grade.value && g.grade !== grade.value) continue;
      for (const c of g.classes) cls.append(h("option", { value: c.class_name }, `${c.class_name || "-"}（${c.count}）`));
    }
  };
  fillClasses();
  const value = () => ({ grade: grade.value, class_name: cls.value });
  grade.addEventListener("change", () => { fillClasses(); onChange && onChange(value()); });
  cls.addEventListener("change", () => onChange && onChange(value()));
  const el = h("div", { class: "row" },
    h("label", { class: "field" }, t("common.scope"), h("div", { class: "row", style: "flex-wrap:nowrap" }, grade, cls)));
  return { el, value };
}

/** 文件夹路径输入框 + "选择文件夹…"按钮（调用系统对话框）。 */
export function folderInput(placeholder) {
  const input = h("input", { type: "text", placeholder });
  const btn = h("button", {
    class: "btn", type: "button",
    onclick: async () => {
      const r = await busy(api("/api/system/pick-folder", { method: "POST" }));
      if (r && r.path) input.value = r.path;
    },
  }, "📁 " + t("common.browse"));
  return { el: h("div", { class: "row", style: "flex-wrap:nowrap" }, input, btn), input };
}

export function field(label, control, hint) {
  return h("label", { class: "field" }, label, control, hint ? h("span", { class: "hint" }, hint) : null);
}

export function checkbox(label, checked = false) {
  const input = h("input", { type: "checkbox", checked });
  return { el: h("label", { class: "check" }, input, h("span", {}, label)), input };
}

export function nowLocalInput(daysAhead = 0) {
  const d = new Date(Date.now() + daysAhead * 86400000);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}
