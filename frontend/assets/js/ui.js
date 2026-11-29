// DOM helpers. All user-supplied or server-supplied text goes through textContent,
// never innerHTML, so nothing a user types can become markup.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "html") node.innerHTML = value; // trusted static markup only (icons)
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "dataset") Object.assign(node.dataset, value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function clear(node) {
  while (node.firstChild) node.firstChild.remove();
  return node;
}

export function mount(node, ...children) {
  clear(node).append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
}

let zone;
export function toast(message, kind = "info") {
  if (!zone) {
    zone = el("div", { class: "toast-zone", role: "status", "aria-live": "polite" });
    document.body.append(zone);
  }
  const t = el("div", { class: `toast${kind === "error" ? " toast-error" : ""}`, text: message });
  zone.append(t);
  setTimeout(() => t.remove(), 4500);
}

export function busy(button, on, label) {
  if (!button) return;
  if (on) {
    button.dataset.label = button.textContent;
    button.setAttribute("aria-busy", "true");
    button.disabled = true;
    if (label) button.textContent = label;
  } else {
    button.removeAttribute("aria-busy");
    button.disabled = false;
    if (button.dataset.label) button.textContent = button.dataset.label;
  }
}

// Show API validation errors next to the matching inputs, plus a summary at the top.
export function showFormErrors(form, err) {
  clearFormErrors(form);
  let summary = $(".form-error", form);
  if (!summary) {
    summary = el("div", { class: "form-error", role: "alert", tabindex: "-1" });
    form.prepend(summary);
  }
  summary.hidden = false;
  summary.textContent = err.message || "Please check the form.";
  for (const [name, messages] of Object.entries(err.fields || {})) {
    const input = form.elements[name];
    if (!input || !input.closest) continue;
    input.setAttribute("aria-invalid", "true");
    const field = input.closest(".field") || input.parentElement;
    field.append(el("p", { class: "field-error", text: Array.isArray(messages) ? messages[0] : String(messages) }));
  }
  summary.focus();
  return summary;
}

export function clearFormErrors(form) {
  $$(".field-error", form).forEach((n) => n.remove());
  $$("[aria-invalid]", form).forEach((n) => n.removeAttribute("aria-invalid"));
  const summary = $(".form-error", form);
  if (summary) summary.hidden = true;
}

export function formData(form) {
  const data = {};
  for (const [key, value] of new FormData(form).entries()) data[key] = typeof value === "string" ? value.trim() : value;
  return data;
}

const dateFmt = new Intl.DateTimeFormat("en-NG", { day: "numeric", month: "short", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat("en-NG", { hour: "numeric", minute: "2-digit" });

export function formatDate(iso) {
  return iso ? dateFmt.format(new Date(iso)) : "";
}

export function formatDateTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${dateFmt.format(d)}, ${timeFmt.format(d)}`;
}

export function relative(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return "Just now";
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} h ago`;
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} days ago`;
  return formatDate(iso);
}

export function param(name) {
  return new URLSearchParams(location.search).get(name);
}

export const URGENCY = {
  emergency: { label: "Emergency: act now", short: "Emergency", hint: "Get emergency help now." },
  urgent: { label: "Get seen today", short: "Today", hint: "Get seen by a health worker today." },
  see_soon: { label: "See a health worker in 1 to 3 days", short: "Within 3 days", hint: "Plan to see a health worker soon." },
  self_care: { label: "Self-care at home", short: "Self-care", hint: "You can probably look after this at home for now." },
};

export function urgencyDot(urgency) {
  return el("span", { class: `urg urg-${urgency || "none"} urg-dot`, "aria-hidden": "true" });
}

export function confirmDialog({ title, body, confirm = "Confirm", danger = false, input }) {
  return new Promise((resolve) => {
    const field = input ? el("div", { class: "field", style: "margin-top:1rem" },
      el("label", { for: "dlg-input", text: input.label }),
      el("input", { id: "dlg-input", class: "input", type: input.type || "text", autocomplete: input.autocomplete || "off", value: input.value || "" })) : null;
    const ok = el("button", { class: `btn ${danger ? "btn-danger" : ""}`, type: "button", text: confirm });
    const cancel = el("button", { class: "btn btn-quiet", type: "button", text: "Cancel" });
    const dlg = el("dialog", { "aria-labelledby": "dlg-title" },
      el("div", { class: "dialog-body" }, el("h2", { id: "dlg-title", text: title, style: "font-size:var(--step-2)" }), el("p", { class: "muted", text: body }), field),
      el("div", { class: "dialog-actions" }, cancel, ok));
    document.body.append(dlg);
    const done = (value) => { dlg.close(); dlg.remove(); resolve(value); };
    cancel.addEventListener("click", () => done(null));
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); done(null); });
    ok.addEventListener("click", () => done(input ? $("#dlg-input", dlg).value : true));
    dlg.showModal();
    (input ? $("#dlg-input", dlg) : cancel).focus();
  });
}
